import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from test_plan_queue import part
from test_plan_queue import ready as ready  # noqa: PLC0414

from app import chatgpt, migrations, pipeline
from app.database import Store, dump
from app.factory import authorisation as auth
from app.factory import (
    backups,
    budgets,
    editions,
    library,
    planning,
    publication,
    scheduler,
    translation,
    worker,
)
from app.factory.models import Plan, Schedule
from app.main import create_app

HEAD = {"Origin": "http://127.0.0.1", "X-Vidya": "studio"}


def seed(s):
    payload = b"fixture"
    h = hashlib.sha256(payload).hexdigest()
    (s.store.root / "sources" / (h + ".pdf")).write_bytes(payload)
    with s.store.transaction(True) as db:
        db.update_row("documents", 1, digest=h)


class Rig:
    def __init__(self, s):
        self.t = 1800000000
        self.s = s
        self.w = worker.Worker(s, lambda: self.t)
        self.store = s.store
        self.calls = []
        self.j = None
        s.provider.submit = self.send

    def send(self, ref, options, stop):
        assert ref == "acct"
        self.calls.append(options)
        return dump(
            {
                "sections": [
                    part(r["sectionId"])
                    for r in json.loads(options["prompt"])["sections"]
                ]
            }
        ), {"total": 93, "cached": 7}

    def preview(self, **kw):
        with self.store.transaction(True) as db:
            self.j = planning.create(db, Plan(books=[1], **kw), "acct", self.t)
            return self.j

    def control(self, op, **kw):
        with self.store.transaction(True) as db:
            auth.control(
                db,
                self.w,
                self.j,
                op,
                token=db.get("production_jobs", self.j)["fingerprint"],
                **kw,
            )

    def start(self, **kw):
        self.preview(**kw)
        self.control("start", confirm=True)

    def drain(self):
        for _ in range(40):
            if not self.w.tick():
                with self.store.transaction() as db:
                    return db.get("production_jobs", self.j)["state"]
        pytest.fail("Run did not settle")


@pytest.fixture
def rig(ready):
    s, _ = ready
    seed(s)
    return Rig(s)


def test_migration_rollback(tmp_path, monkeypatch):
    s = Store(tmp_path)
    with s.transaction(True) as db:
        db.execute("pragma user_version=8")
        db.execute("drop table production_pairs")
    original = migrations.script

    def fail(db, sql):
        original(db, sql)
        if "production_jobs" in sql:
            raise RuntimeError("interrupted")

    monkeypatch.setattr(migrations, "script", fail)
    with pytest.raises(RuntimeError):
        Store(tmp_path)
    with s.transaction() as db:
        assert db.one("pragma user_version")["user_version"] == 8
        assert not db.rows(
            "select name from sqlite_master where name='production_pairs'"
        )
    monkeypatch.setattr(migrations, "script", original)
    migrated = Store(tmp_path)
    assert migrated.last_backup.is_file() and migrated.schema_version == 9
    with Store(tmp_path).transaction() as db:
        assert not db.rows("pragma foreign_key_check")


def test_concurrent_previews_and_controls(rig):
    with ThreadPoolExecutor(2) as ex:
        assert list(ex.map(lambda _: rig.preview(), range(2))) == [1, 1]
    with pytest.raises(ValueError):
        rig.control("start")
    rig.control("start", confirm=True)
    with pytest.raises(ValueError):
        rig.control("start", confirm=True)
    rig.control("pause")
    assert rig.drain() == "Paused" and not rig.calls
    rig.control("resume")
    assert rig.drain() == "Completed"
    assert len(rig.calls) == 1
    rig.start(name="reuse")
    assert rig.drain() == "Completed" and len(rig.calls) == 1
    with rig.store.transaction() as db:
        assert len(db.rows("select * from drafts")) == 2
        assert not db.rows("select id from tasks where academic or translated")
        assert len(budgets.history(db)) == 1
        assert library.library(db, {"q": "Teaching example", "status": "Drafts"})
        assert not library.library(db, {"status": "Approved"})
        assert all(not r["reviewed"] for r in translation.alignment(db, "ch_fixture_1"))
        with pytest.raises(ValueError):
            pipeline.export(db, "ch_fixture_1", "approved")


@pytest.mark.parametrize(
    "change", ["expiry", "account", "source", "model", "revoke", "scope", "provider"]
)
def test_no_dispatch_after_change(rig, change):
    rig.start()
    for _ in range(4):
        assert rig.w.tick()
    with rig.store.transaction(True) as db:
        if change == "expiry":
            rig.t += 90000
        elif change == "source":
            db.update_row("items", 1, corrected="changed")
        elif change == "scope":
            db.update_row("production_work", 1, snapshot="{}")
        elif change == "account":
            rig.s.auth.vault.selected = "different"
        elif change == "model":
            rig.s.auth.models = []
        elif change == "provider":
            db.execute(
                "insert or replace into preferences values('generation_provider','codex')"
            )
    if change == "revoke":
        rig.control("revoke")
    assert rig.drain() in ("Attention", "Authentication", "Cancelled")
    assert not rig.calls


def test_expiry_and_lease(rig):
    rig.start()
    with rig.store.transaction(True) as db:
        assert rig.w.claim(db, rig.t)
    assert not worker.Worker(rig.s, lambda: rig.t).tick()
    rig.t += 91
    assert rig.drain() == "Paused"
    rig.control("resume")
    assert rig.drain() == "Completed"


@pytest.mark.parametrize("hint,expected", [("", "Quota"), ("15", "Scheduled")])
def test_retry_after(rig, hint, expected):
    def once(*args):
        rig.s.provider.submit = rig.send
        raise chatgpt.problem(429, {}, {"retry-after": hint})

    rig.s.provider.submit = once
    rig.start(schedule={"resume": True})
    assert rig.drain() == expected
    assert not rig.calls
    rig.t += 16
    assert rig.drain() == ("Completed" if hint else "Quota")
    with rig.store.transaction() as db:
        assert len(budgets.history(db)) == 1 + bool(hint)


@pytest.mark.parametrize("limit", ["daily", "session", "requests"])
def test_persistent_limit(rig, limit):
    def limited(*args):
        rig.s.provider.submit = rig.send
        raise chatgpt.problem(429, {}, {"retry-after": "1"})

    rig.s.provider.submit = limited
    rig.start(schedule={"resume": True}, budget={limit: 1})
    assert rig.drain() == "Scheduled"
    rig.t += 2
    if limit != "session":
        rig.w = worker.Worker(rig.s, lambda: rig.t)
    assert rig.drain() == "Quota" and not rig.calls
    if limit == "daily":
        rig.t += 86400
        with rig.store.transaction() as db:
            assert (
                budgets.usage(db, rig.j, rig.w.owner, rig.t, "Asia/Kolkata")["daily"]
                == 0
            )


def test_cancel_stream_and_recovery(rig):
    def interrupt(ref, opts, stop):
        opts["capture"](
            dump({"type": "response.output_text.delta", "delta": "retained"})
        )
        rig.control("cancel")
        assert stop.is_set()
        raise chatgpt.Issue("Unknown", "Ambiguous")

    rig.s.provider.submit = interrupt
    rig.start()
    assert rig.drain() == "Cancelled"
    rig.s.provider.submit = rig.send
    rig.start(name="second")
    assert rig.drain() == "Attention"
    assert not rig.calls
    with rig.store.transaction() as db:
        assert db.get("responses", 1)["raw"] == "retained"
        assert db.get("production_attempts", 1)["state"] == "Ambiguous"


def test_malformed_keeps_usage(rig):
    rig.s.provider.submit = lambda *a: ("not JSON", {"output": 10694})
    rig.start()
    assert rig.drain() == "Attention"
    with rig.store.transaction() as db:
        assert db.get("responses", 1)["raw"] == "not JSON"
        assert json.loads(budgets.history(db)[0]["usage"])["output"] == 10694
        assert db.rows("select * from response_checks where operation='Recover'")


def test_pause_during_local(rig, monkeypatch):
    from app.factory import sources

    monkeypatch.setattr(sources, "acquire", lambda *_: rig.control("cancel"))
    rig.start()
    assert rig.drain() == "Cancelled" and not rig.calls


def test_schedule():
    s = Schedule(begin=1320, end=120)

    def stamp(hour):
        return int(datetime(2026, 1, 1, hour, tzinfo=UTC).timestamp())

    assert not scheduler.due(s, stamp(18))
    assert scheduler.due(s, stamp(21)) > stamp(21)
    assert scheduler.due(s, stamp(1)) == stamp(16) + 1800
    assert not scheduler.due(Schedule(zone="UTC", begin=60, end=120), stamp(1))
    assert scheduler.retry_after("limit unknown") is None


def test_restore_and_tampering(rig, tmp_path):
    root = rig.store.root
    (root / "chatgpt.dpapi").write_bytes(b"synthetic")
    key = backups.create(rig.store, "Workspace", rig.t)
    folder, files = backups.preview(rig.store, key)
    assert all("dpapi" not in f for f in files)
    target = tmp_path / "new copy"
    with pytest.raises(ValueError):
        backups.restore_copy(rig.store, key, target)
    backups.restore_copy(rig.store, key, target, True)
    assert not (target / "chatgpt.dpapi").exists()
    assert list((target / "sources").glob("*.pdf"))
    with Store(target).transaction() as db:
        assert not db.rows("pragma foreign_key_check")
    (folder / "manifest.json").write_text("{}")
    with pytest.raises(ValueError):
        backups.preview(rig.store, key)


def test_draft_package_translation_and_glossary(rig):
    rig.start()
    assert rig.drain() == "Completed"
    cid = "ch_fixture_1"
    with rig.store.transaction(True) as db:
        assert publication.build(db, cid)["mode"] == "draft"
        assert db.get("chapters", cid)["approved"] == 0
        translation.term(db, 1, "Water", "ଜଳ", "liquid", "science", "fixture", True)
        translation.term(db, 1, "Water", "ପାଣି", "liquid", "pending", "fixture")
        terms = translation.glossary(db, cid)
        assert terms[0]["odia"] == "ଜଳ"
        assert translation.signals("Water 5 kg", "ଜଳ 5 kg", terms) == []
        assert translation.signals("Water 5 kg", "Water 4 kg", terms)
        with pytest.raises(ValueError):
            planning.packets(db, cid, Plan(books=[1], task="Translate"), "acct")
        assert planning.packets(db, cid, Plan(books=[1], task="Practice"), "acct")[0]
        for i in (1, 2):
            pipeline.review(db, i, "academic")
        assert (
            planning.packets(db, cid, Plan(books=[1], task="Translate"), "acct")[0][0][
                "language"
            ]
            == "both"
        )


def test_editions(rig):
    with rig.store.transaction() as db:
        a = editions.signature(db, "ch_fixture_1")
    assert editions.classify(a, a) == "UNCHANGED"
    assert editions.classify(a, {**a, "pdf": ["diff"]}) == "PRINT_METADATA_ONLY"
    assert editions.classify(a, {**a, "tables": ["diff"]}) == "ACADEMIC_CONTENT_CHANGED"
    assert editions.classify(None, a) == "NEW_CHAPTER"
    assert editions.classify(a, None) == "REMOVED_CHAPTER"
    assert editions.classify(a, {**a, "tokens": a["tokens"][:1]}) == "UNMATCHED_SECTION"


def test_http(rig):
    app = create_app(rig.store.root)
    c = TestClient(app, base_url="http://127.0.0.1")
    path = "/factory/action/preview"
    data = {"books": [1], "name": "<script>alert(1)</script>"}
    assert c.get(path).status_code in (404, 405)
    assert (
        c.post(
            path, headers={**HEAD, "Origin": "https://elsewhere.invalid"}, json=data
        ).status_code
        == 403
    )
    for _ in range(2):
        assert c.post(path, headers=HEAD, json=data).json()["url"] == "/factory/jobs/1"
    assert "<script>alert(1)" not in c.get("/factory").text
    assert "Teaching example" not in c.get("/factory/diagnostics.json").text
    assert (
        c.post("/factory/action/start", headers=HEAD, json={"job": 1}).status_code
        == 400
    )
    assert not rig.calls


@pytest.mark.parametrize("limit,expected", [(0, "Attention"), (1, "Completed")])
def test_bounded_targeted_continuation(rig, limit, expected):
    from test_textbook import incomplete

    raw = dump({"sections": [incomplete(), part(2)]})

    def submit(ref, opts, stop):
        rig.calls.append(opts)
        if len(rig.calls) == 1:
            return raw, {}
        sec = json.loads(opts["prompt"])["sections"]
        assert len(sec) == 1 and sec[0]["precedingContext"]
        follow = part(1)
        follow["blocks"][0]["id"] = "s1_extra"
        follow["blocks"][0]["content"]["en"]["text"] = "A distinct final step."
        return dump({"sections": [follow]}), {}

    rig.s.provider.submit = submit
    rig.start(budget={"continuations": limit})
    assert rig.drain() == expected
    assert len(rig.calls) == 1 + limit
    with rig.store.transaction() as db:
        assert db.get("responses", 1)["raw"] == raw
        assert db.get("tasks", 2)["version"] == 1
        if limit:
            assert len(pipeline.latest(db, db.get("tasks", 1))) == 2


def test_guard_after_reservation(rig, monkeypatch):
    original = rig.s.run

    def revoked(*args, **kwargs):
        rig.control("revoke")
        return original(*args, **kwargs)

    monkeypatch.setattr(rig.s, "run", revoked)
    rig.start()
    assert rig.drain() == "Cancelled"
    assert not rig.calls


def test_invalid_transition_and_section(rig):
    from app.factory.state import move

    rig.preview(chapters=["ch_fixture_1"], section=1)
    with rig.store.transaction(True) as db:
        with pytest.raises(ValueError):
            move(db, rig.j, "Completed", "invalid", rig.t)
        assert json.loads(db.get("production_work", 1)["snapshot"])["task_scope"] == [1]


def test_english_then_odia_waits_for_review(rig):
    rig.start(task="English then Odia")
    assert rig.drain() == "Attention"
    with rig.store.transaction(True) as db:
        assert db.get("production_work", 1)["stage"] == "Translate"
        for i in (1, 2):
            pipeline.review(db, i, "academic")

    def translate(ref, opts, stop):
        rows = []
        for s in json.loads(opts["prompt"])["sections"]:
            p = part(s["sectionId"])
            p["blocks"][0]["content"]["or"] = {
                "text": "ବିଜ୍ଞାନ",
                "choices": [],
                "rows": [],
            }
            rows.append(p)
        return dump({"sections": rows}), {"total": 42}

    rig.s.provider.submit = translate
    rig.control("retry", work=1)
    assert rig.drain() == "Completed"
    with rig.store.transaction() as db:
        assert (
            len(
                db.rows(
                    "select * from ai_units where state='Candidate' and language='both'"
                )
            )
            == 2
        )
        assert not db.rows("select * from tasks where translated=1 or academic=0")
        assert len(db.rows("select * from production_grants")) == 1
        assert budgets.history(db, 1)[0]["kind"] == "Translate"


def test_repreview_expired(rig):
    rig.start()
    rig.t += 90000
    assert rig.preview() == 2
    with rig.store.transaction() as db:
        assert db.get("production_jobs", 1)["state"] == "Cancelled"


def test_catalogue_mock_download(tmp_path, monkeypatch):
    import httpx

    import fixtures
    from app import downloader
    from app.factory import sources

    s = create_app(tmp_path).state.sessions
    rig = Rig(s)
    with rig.store.transaction(True) as db:
        key = db.add(
            "catalogue_books",
            provider="ncert",
            book_code="fixture",
            title="Field Notes",
            grade=6,
            curriculum="CBSE",
            subject="Science",
            edition="1",
            academic_year="2026",
        )
        db.add(
            "catalogue_chapters",
            catalogue_book=key,
            chapter_num=1,
            title="Observation",
            url="https://ncert.nic.in/textbook/pdf/fixture.pdf",
        )
        assert sources.register(db, key) == sources.register(db, key) == 1
    monkeypatch.setattr(downloader.socket, "getaddrinfo", lambda *a, **kw: [])
    requests = []

    def mock(r):
        requests.append(r.url.path)
        return httpx.Response(
            200,
            headers={"Content-Type": "application/pdf"},
            content=fixtures.fixture_a_single_column(),
        )

    with httpx.Client(transport=httpx.MockTransport(mock)) as client:
        original = downloader.DownloadService.run_job
        monkeypatch.setattr(
            downloader.DownloadService,
            "run_job",
            lambda self, store, job: original(self, store, job, client=client),
        )
        rig.start(task="Prepare")
        assert rig.drain() == "Completed"
        rig.start(task="Prepare", name="Use local PDF")
        assert rig.drain() == "Completed" and len(requests) == 1


def test_pre_send_network_retry(rig):
    def fail(*args):
        rig.s.provider.submit = rig.send
        raise chatgpt.Issue("Connection unavailable before submission.", "Not sent")

    rig.s.provider.submit = fail
    rig.start(schedule={"resume": True}, budget={"requests": 1})
    assert rig.drain() == "Scheduled"
    rig.t += 30
    assert rig.drain() == "Completed"
    with rig.store.transaction() as db:
        assert budgets.usage(db, rig.j, rig.w.owner, rig.t, "UTC")["requests"] == 1


def test_authentication_interruption(rig):
    def fail(*args):
        rig.s.provider.submit = rig.send
        raise chatgpt.problem(401, {}, {})

    rig.s.provider.submit = fail
    rig.start()
    assert rig.drain() == "Authentication"
    rig.control("resume")
    assert rig.drain() == "Completed"
