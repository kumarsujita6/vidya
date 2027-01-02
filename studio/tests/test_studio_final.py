"""Synthetic production, safety boundaries and classroom workflows."""

import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen.canvas import Canvas
from test_factory import HEAD, Rig
from test_factory import rig as rig  # noqa: PLC0414
from test_factory_book import answer, fake_auth
from test_plan_queue import ready as ready  # noqa: PLC0414

from app import chatgpt, inventory, packages, pdf_service, pipeline, plan_queue
from app.database import Store, dump
from app.factory import backups, budgets, translation, worker
from app.main import create_app


def test_standalone_processing_import():
    # The layout worker can be imported before FastAPI has loaded its routes.
    subprocess.run(
        [sys.executable, "-c", "from app.processing import analyze"],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
        timeout=30,
    )


def classroom_book(s):
    with s.store.transaction(True) as db:
        book = inventory.book(
            db,
            {
                "title": "Garden measurements",
                "curriculum": "CBSE",
                "subject": "Science",
                "grade": 6,
                "language": "en",
            },
        )
        for n in range(1, 13):
            cid = inventory.chapter(
                db,
                {
                    "chapter": f"garden_{n}",
                    "book": book,
                    "number": n,
                    "en": f"Plot {n}",
                    "odia": "ବିଜ୍ଞାନ",
                },
            )
            buf = BytesIO()
            c = Canvas(buf, pagesize=(550, 760), invariant=1)
            for j in range(9):
                c.drawString(
                    40,
                    700 - 72 * j,
                    f"Plot {n}, trial {j + 1}. Compare growth after adding {n + j} mL of water.",
                )
            c.showPage()
            c.save()
            doc = pdf_service.register(db, book, f"plot{n}.pdf", buf.getvalue())
            inventory.assign(db, doc, 1, 1, cid)
            page = db.one("select id from pages where doc=?", doc)["id"]
            pdf_service.extract(db, page, 90)
            items = pipeline.eligible(db, cid)
            assert len(items) >= 9
            for row in items:
                db.update_row("items", row["id"], machine_status="AutoPrepared")
                pipeline.prepare(db, cid, row["id"], row["id"])
            packages.build_chapter_packages(db, cid)


def test_full_course(tmp_path):
    s = create_app(tmp_path).state.sessions
    fake_auth(s)
    start = time.monotonic()
    classroom_book(s)
    r = Rig(s)

    def respond(ref, opts, stop):
        payload = json.loads(opts["prompt"])
        r.calls.append(payload["chapterId"])
        return dump({"sections": answer(payload)}), {"total": 72}

    s.provider.submit = respond
    r.start(budget={"requests": 2, "daily": 120, "session": 120})
    assert r.drain() == "Quota" and len(r.calls) == 2
    with r.store.transaction() as db:
        first = db.one("select count(*) n from drafts")["n"]
        assert first > 0
    r.start(budget={"requests": 110, "daily": 120, "session": 120})
    for _ in range(230):
        if not r.w.tick():
            break
    with r.store.transaction() as db:
        results = db.rows(
            "select state,reason,count(*) n from production_work where job=? group by state,reason",
            r.j,
        )
        print(
            "Course",
            results,
            "first",
            first,
            "total calls",
            len(r.calls),
            "seconds",
            round(time.monotonic() - start, 2),
        )
        assert db.get("production_jobs", r.j)["state"] == "Completed", results
        assert (
            db.one("select count(*) n from tasks where version=1 and not academic")["n"]
            >= 108
        )
        assert not db.rows("select id from chapters where approved")
        assert not db.rows("pragma foreign_key_check")
    calls = len(r.calls)
    r.start()
    for _ in range(100):
        if not r.w.tick():
            break
    with r.store.transaction() as db:
        assert db.get("production_jobs", r.j)["state"] == "Completed"
    assert len(r.calls) == calls


def test_scope_rejects_missing_chapter(rig):
    with pytest.raises(ValueError, match="no longer belongs"):
        rig.preview(chapters=["ch_fixture_1", "missing"])


@pytest.mark.parametrize(
    "stage",
    [
        "planning",
        "acquisition",
        "verification",
        "extraction",
        "evidence",
        "reservation",
        "reserved",
        "dispatch",
        "stream",
        "persisted",
        "validation",
        "candidate",
        "translation",
        "assembly",
        "backup",
        "export",
    ],
)
def test_process_restart(tmp_path, stage):
    root = tmp_path / "isolated child"
    child = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).with_name("crash_worker.py")),
            str(root),
            stage,
        ],
        timeout=40,
        check=False,
    )
    assert child.returncode == 73
    s = create_app(root).state.sessions
    fake_auth(s)
    r = Rig(s)
    r.t += 120
    with s.store.transaction(True) as db:
        assert worker.recover(db, r.t)
        assert db.one("pragma integrity_check")["integrity_check"] == "ok"
        assert not db.rows("pragma foreign_key_check")
        assert not db.rows("select * from production_lease")
        if stage == "planning":
            assert not db.rows("select * from production_jobs")
        elif stage == "backup":
            assert not db.rows("select * from production_backups")
        elif stage == "export":
            assert not db.rows("select * from exports")
            pipeline.export(db, "ch_fixture_1", "draft")
            assert db.one("select revision from exports")["revision"] == 2
        elif stage in ("dispatch", "stream", "persisted", "validation", "translation"):
            assert db.rows("select id from production_attempts where state='Ambiguous'")
            if stage == "stream":
                assert db.rows("select id from stream_events")
            if stage in ("persisted", "validation"):
                assert db.rows(
                    "select id from responses where verified=1 and raw is not null"
                )
            if stage == "translation":
                assert len(db.rows("select * from drafts")) == 2
        elif stage == "reserved":
            assert (
                db.one("select state from production_attempts")["state"] == "Abandoned"
            )
        elif stage == "assembly":
            assert len(db.rows("select * from drafts")) == 2
        elif stage == "candidate":
            assert db.rows("select id from ai_units where state='Candidate'")
        if stage not in ("translation", "export"):
            assert not db.rows("select id from production_jobs where state='Completed'")
    assert not r.w.tick() and not r.calls


def test_two_starts(rig):
    rig.preview()

    def start(_):
        try:
            rig.control("start", confirm=True)
            return True
        except ValueError:
            return False

    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(start, [1, 2])) == 1
    assert rig.drain() == "Completed" and len(rig.calls) == 1


def test_day_shared_between_jobs_and_session_reset(rig):
    for k in (1, 2):
        rig.start(
            name=f"Unit {k}", chapters=["ch_fixture_1"], section=k, budget={"daily": 1}
        )
    for _ in range(40):
        if not rig.w.tick():
            break
    assert len(rig.calls) == 1
    with rig.store.transaction(True) as db:
        assert sorted(
            j["state"] for j in db.rows("select state from production_jobs")
        ) == ["Completed", "Quota"]
        plan_queue.start_new_session(db)
        for zone in ("UTC", "Asia/Kolkata"):
            assert budgets.usage(db, 1, "restarted", rig.t, zone)["daily"] == 1
            assert budgets.usage(db, 1, "restarted", rig.t + 86400, zone)["daily"] == 0


def test_unrelated_queue_restart(rig):
    rig.start()
    with rig.store.transaction(True) as db:
        assert rig.w.claim(db, rig.t)
    rig.start(name="Second")
    app = create_app(rig.store.root)
    app.state.production.clock = lambda: rig.t
    with TestClient(app, base_url="http://127.0.0.1"), rig.store.transaction() as db:
        assert db.get("production_jobs", 2)["state"] == "Paused"


def test_evidence_before_consent(rig):
    rig.preview()
    with rig.store.transaction(True) as db:
        db.update_row("items", 1, corrected="edited")
    with pytest.raises(ValueError, match="Evidence changed"):
        rig.control("start", confirm=True)
    assert not rig.w.tick()


def test_backup_requires_sources_and_reopens_history(rig, tmp_path):
    rig.start()
    assert rig.drain() == "Completed"
    source = next((tmp_path / "sources").glob("*.pdf"))
    (tmp_path / "exports" / "credentials.json").write_text("{}")
    key = backups.create(rig.store, "Workspace", rig.t)
    _, files = backups.preview(rig.store, key)
    assert "exports/credentials.json" not in files
    target = tmp_path / "restored"
    backups.restore_copy(rig.store, key, target, True)
    with Store(target).transaction() as db:
        assert len(db.rows("select * from drafts")) == 2
        assert "Teaching example" in db.get("responses", 1)["raw"]
    source.rename(tmp_path / "missing")
    with pytest.raises(ValueError, match="source PDF"):
        backups.create(rig.store, "Workspace", rig.t)
    assert backups.preview(rig.store, backups.create(rig.store, "Database", rig.t))


def test_report_private_and_review_version(rig):
    rig.start()
    assert rig.drain() == "Completed"
    c = TestClient(create_app(rig.store.root), base_url="http://127.0.0.1")
    report = c.get("/factory/usage.json?job=1").json()
    assert report[0]["usage"] == {"total": 93, "cached": 7}
    assert not any(
        text in str(report)
        for text in ("acct", "Teaching example", "Solar energy", "chapter")
    )
    assert not c.get("/factory/usage.json?job=99").json()
    assert (
        c.post(
            "/action/academic", headers=HEAD, data={"key": "1", "version": "0"}
        ).status_code
        == 422
    )
    assert (
        c.post(
            "/action/review_note",
            headers=HEAD,
            data={"key": "1", "version": "1", "note": "Check the unit."},
        ).status_code
        == 200
    )
    assert "Check the unit." in c.get("/review?task=1").text


@pytest.mark.parametrize(
    "value",
    ["", "{", "null", "{}", "not structured", '{"sections":[{"sectionId":900}]}'],
)
def test_provider_invalid(rig, value):
    def invalid(*args):
        rig.calls.append(1)
        return value, {"total": 20}

    rig.s.provider.submit = invalid
    rig.start()
    assert rig.drain() == "Attention" and len(rig.calls) == 1
    with rig.store.transaction() as db:
        assert not db.rows("select * from drafts")
        assert db.get("responses", 1)["raw"] == value


def test_rate_circuit(rig):
    def denied(*args):
        rig.calls.append(1)
        raise chatgpt.Issue("Offline before dispatch", "Not sent")

    rig.s.provider.submit = denied
    rig.start(schedule={"resume": True}, budget={"failures": 2})
    assert rig.drain() == "Scheduled"
    rig.t += 50
    assert rig.drain() == "Network"
    rig.t += 500
    assert rig.drain() == "Network" and len(rig.calls) == 2


def test_alignment_alerts():
    for changed in ("ବିଜ୍ଞାନ 5 kg", "ବିଜ୍ଞାନ 4 m", "ବିଜ୍ଞାନ 4 kg²"):
        assert translation.signals("4 kg", changed, [])


def test_health_workspace_identity(tmp_path, monkeypatch):
    import launch

    client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1")
    health = client.get("/health")
    response = BytesIO(health.content)
    response.headers = health.headers
    assert str(tmp_path) not in str(health.headers)
    monkeypatch.setattr(launch, "WORK", tmp_path)
    assert launch.check_listener(response)
    response.seek(0)
    monkeypatch.setattr(launch, "WORK", tmp_path / "other")
    with pytest.raises(SystemExit, match="Different workspace"):
        launch.check_listener(response)


def test_reduction_between_calls(rig):
    def first(ref, opts, stop):
        rig.control("reduce", cap=1)
        return rig.send(ref, opts, stop)

    rig.s.provider.submit = first
    rig.start()
    assert rig.drain() == "Completed"
    with rig.store.transaction() as db:
        assert db.get("production_grants", 1)["cap"] == 1
    with pytest.raises(ValueError):
        rig.control("reduce", cap=2)


def test_provider_ownership(rig, ready):
    s, form = ready
    s.action("plan_send", form)
    rig.start(name="Competing factory")
    assert rig.drain() == "Scheduled"
    with rig.store.transaction() as db:
        assert not budgets.history(db)
        assert db.get("plan_calls", 1)["state"] == "Queued"
    assert not rig.calls


def test_edition_mismatch(rig):
    rig.start()
    with rig.store.transaction(True) as db:
        db.update_row("books", 1, edition="Changed")
    assert rig.drain() == "Attention" and not rig.calls


def test_disk_full_unregistered(rig, monkeypatch):
    import errno

    def full(*args):
        raise OSError(errno.ENOSPC, "Full")

    monkeypatch.setattr(backups.shutil, "copyfile", full)
    with pytest.raises(OSError):
        backups.create(rig.store, "Workspace", rig.t)
    with rig.store.transaction() as db:
        assert not db.rows("select id from production_backups")
        assert db.one("pragma integrity_check")["integrity_check"] == "ok"


def test_textbook_origin_classification():
    from app import profiles

    for kind in (
        "activity",
        "example",
        "question",
        "answer",
        "definition",
        "figure_reference",
        "expression",
        "table",
        "important_concept",
    ):
        assert profiles.category({"origin": "source", "type": kind}) == "Core lesson"
