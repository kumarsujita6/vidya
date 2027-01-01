import json
from threading import Event

import pytest
from fastapi.testclient import TestClient
from test_v042 import _add_item, _seed_book_doc

from app import ai_queue, chatgpt, packages, pipeline
from app import plan_queue as queue
from app.database import Store, dump
from app.main import create_app


@pytest.fixture
def ready(tmp_path, monkeypatch):
    store = Store(tmp_path)
    _, _, cid = _seed_book_doc(store)
    with store.transaction(True) as db:
        for n, text in enumerate(["Solar energy", "and its uses"], 1):
            i = _add_item(
                db, 1, n, "paragraph", text, [0, 0, 5, 5], machine_status="AutoPrepared"
            )
            pipeline.prepare(db, cid, i, i)
        packages.build_chapter_packages(db, cid)
        keys = queue.preview(db, cid, "acct")
        assert keys == queue.preview(db, cid, "acct") == [1]
    s = create_app(tmp_path).state.sessions
    s.auth.vault.selected = "acct"
    s.auth.vault.accounts["acct"] = {
        "scope": "chatgpt.tokens.use.direct",
        "access": "private",
        "label": "example",
    }
    s.auth.models = [{"slug": chatgpt.ASTRA, "name": "Astra"}]
    monkeypatch.setattr(ai_queue.executor, "submit", lambda *args: None)
    with store.transaction() as db:
        cfg = s.context(db, cid)
        f = {
            "account": "acct",
            "chapter": cid,
            "consent": "on",
            "settings": cfg["settings_hash"],
            "run_1": cfg["plan_calls"][0]["fingerprint"],
        }
    return s, f


def part(n):
    block = {
        "id": "s" + str(n),
        "sourceIds": [n],
        "origin": "source",
        "shared": None,
        "visualRefs": [],
        "type": "paragraph",
        "correct": None,
        "content": {
            "en": {"text": "Teaching example.", "rows": [], "choices": []},
            "or": None,
        },
    }
    return {
        "sectionId": n,
        "blocks": [block],
        "unresolved": [],
        "continuation": False,
        "findings": [],
    }


def execute(s, f, response):
    s.action("plan_send", f)
    with s.store.transaction() as db:
        batch = db.get("plan_calls", 1)["batch"]
    s.provider.submit = response
    s.run(batch, Event())


def test_real_queue_synthetic(ready):
    s, f = ready
    with pytest.raises(ValueError):
        s.action("plan_send", {**f, "consent": ""})

    def synthetic(ref, options, stop):
        assert ref == "acct" and "AGENTS.md" not in options["prompt"]
        assert len(json.loads(options["prompt"])["sections"]) == 2
        return dump({"sections": [part(1), part(2)]}), {
            "input": 50,
            "output": 80,
            "total": 130,
        }

    execute(s, f, synthetic)
    with s.store.transaction(True) as db:
        assert db.get("plan_calls", 1)["state"] == "Completed"
        assert len(db.rows("select * from ai_units where state='Candidate'")) == 2
        for n in (1, 2):
            ai_queue.apply(db, n, False)
        assert pipeline.export(db, f["chapter"], "draft")
        assert json.loads(db.get("plan_attempts", 1)["usage"])["total"] == 130
    with pytest.raises(ValueError):
        s.action("plan_send", f)


def test_partial_recovery(ready):
    s, f = ready
    execute(s, f, lambda *a: (dump({"sections": [part(1)]}), {}))
    with s.store.transaction() as db:
        assert db.get("plan_calls", 1)["state"] == "Partial"
        assert json.loads(db.get("plan_calls", 2)["packet"])["keys"] == [2]
        assert db.get("ai_units", 1)["task"] == 1


def test_quota_reconcile(ready):
    s, f = ready

    def limit(*a):
        raise chatgpt.problem(429, {}, {"retry-after": "12"})

    execute(s, f, limit)
    with s.store.transaction(True) as db:
        job = db.get("plan_calls", 1)
        assert job["state"] == "Rate limited" and "12" in job["detail"]
        db.update_row("plan_calls", 1, state="Running")
        queue.recover(db)
    with pytest.raises(ValueError):
        s.action("plan_send", f)
    s.action("plan_reconcile", {**f, "checked": "on", "key": "1"})
    # Reconciling confirms OpenAI usage check; local session budget stays enforced until a new session starts.
    with pytest.raises(ValueError, match="budget exhausted"):
        s.action("plan_send", f)
    s.action("plan_new_session", f)
    s.action("plan_send", f)
    s.action("plan_cancel", f)
    assert s.stop.is_set()


def test_routes(ready, monkeypatch):
    s, f = ready
    url = "http://127.0.0.1:8765"
    app = create_app(s.store.root)
    app.state.sessions.auth.vault = s.auth.vault
    app.state.sessions.auth.models = s.auth.models
    client = TestClient(app, base_url=url)
    page = client.get("/ai")
    assert (
        "Generate selected batches" in page.text
        and "Resume" in page.text
        and "Refresh available models" in page.text
    )
    assert (
        client.post(
            "/action/plan_smoke",
            data=f,
            headers={"Origin": "http://evil.test", "X-Vidya": "studio"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/action/ai_send", data=f, headers={"Origin": url, "X-Vidya": "studio"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/action/plan_preview", data=f, headers={"Origin": url, "X-Vidya": "studio"}
        ).status_code
        == 200
    )


def test_smoke_mock(ready):
    s, f = ready
    s.action("plan_smoke", {**f, "once": "unique"})
    with s.store.transaction() as db:
        batch = db.get("plan_calls", 2)["batch"]

    def mock(ref, options, stop):
        assert options["prompt"] == chatgpt.SMOKE and not options["images"]
        return '{"answer":5}', {"input": 32}

    s.provider.submit = mock
    s.run(batch, Event())
    with s.store.transaction() as db:
        assert db.get("plan_calls", 2)["state"] == "Completed"
