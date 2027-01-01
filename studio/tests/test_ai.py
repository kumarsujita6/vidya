import json

import pytest

import demo
from app import ai_queue as q
from app import generation as g
from app import planner
from app.database import Store, dump


@pytest.fixture
def ready(tmp_path):
    store = Store(tmp_path)
    demo.run(store)
    with store.transaction(True) as db:
        key = q.packet(db, 1)
        assert q.packet(db, 1) == key
    return store


def response(u):
    rows = json.loads(u["selection"])
    return {
        "taskId": 1,
        "sectionId": 1,
        "chapterId": demo.CID,
        "promptVersion": u["version"],
        "sourceRevision": max(r["revision"] for r in rows),
        "language": "en",
        "unresolved": [],
        "findings": [],
        "continuation": False,
        "blocks": [
            {
                "id": "section_one",
                "sourceIds": [rows[0]["sourceId"]],
                "type": "paragraph",
                "correct": None,
                "shared": None,
                "origin": "source",
                "visualRefs": [],
                "content": {
                    "en": {"text": "A synthetic passage.", "rows": [], "choices": []},
                    "or": None,
                },
            }
        ],
    }


def test_generation(ready):
    with ready.transaction(True) as db:
        token = q.schedule(db, [1, 1])
        u = db.get("ai_units", 1)
        with pytest.raises(ValueError):
            q.schedule(db, [1])
        assert q.package(db, 1).startswith(b"PK")

    def mock(prompt, assets, schema, stop):
        assert "UNTRUSTED EVIDENCE" in prompt and assets
        return g.GenerationResult(
            "```json\n" + dump(response(u)) + "\n```", {"input_tokens": 12}
        )

    q.run(ready, token, mock)
    with ready.transaction(True) as db:
        assert db.get("ai_units", 1)["state"] == "Candidate"
        with pytest.raises(ValueError):
            q.schedule(db, [1])


def test_quota_and_restart(ready):
    with ready.transaction(True) as db:
        token = q.schedule(db, [1])

    def limited(*args):
        raise g.RateLimited("quota exhausted")

    q.run(ready, token, limited)
    with ready.transaction(True) as db:
        assert db.get("ai_units", 1)["state"] == "Rate limited"
        q.schedule(db, [1])
    from app.main import create_app

    create_app(ready.root)
    with ready.transaction(True) as db:
        assert db.get("ai_units", 1)["state"] == "Paused"
        q.schedule(db, [1])
        q.pause(db, True)
        assert db.get("ai_units", 1)["state"] == "Cancelled"


def test_structured(ready):
    with ready.transaction() as db:
        u = db.get("ai_units", 1)
        for raw in [
            "{bad",
            dump(response(u))[:-3],
            "prefix" + dump(response(u)),
            dump({**response(u), "sectionId": 2}),
        ]:
            with pytest.raises(ValueError):
                q.validate(db, u, raw)
        assert (
            q.validate(db, u, dump(response(u)))[1]["blocks"][0]["id"] == "section_one"
        )


def test_command():
    command = g.command("codex", ["img.png"])
    assert (
        "read-only" in command
        and "--ignore-user-config" in command
        and "--no-subagents" in command
    )
    assert "--image" in command and "--output-schema" in command
    assert "OPENAI_API_KEY" not in g.environment()


def test_repair(ready):
    with ready.transaction(True) as db:
        old = json.loads(db.get("drafts", 1)["response"])
        old["blocks"][1]["sourceIds"] = [1]
        q.pipeline.accept(db, 1, dump(old))
        db.get("tasks", 1)
        key = q.packet(db, 1, mode="Missing Content Repair")
        u = db.get("ai_units", key)
        assert [r["sourceId"] for r in json.loads(u["selection"])] == [2]
        q.receive(db, u, dump(response(u)))
        q.pipeline.review(db, 1, "academic")
        with pytest.raises(ValueError):
            q.apply(db, key, False)
        q.apply(db, key, True)
        assert q.pipeline.report(db, demo.CID)["structural"]
        assert len(q.pipeline.latest(db, db.get("tasks", 1))) == 21
        assert db.get("drafts", 2)["response"] == dump(old)
        assert not db.get("tasks", 1)["academic"]


def test_quality(ready):
    with ready.transaction() as db:
        u = db.get("ai_units", 1)
        flags = q.assess(u, response(u))
        assert any("missing" in s for s in flags)
        assert any("visual" in s for s in flags)


def test_generated_android_export(ready):
    with ready.transaction(True) as db:
        planner.save(db, {**planner.settings(db), "language": "both"})
        key = q.packet(db, 1)
        u = db.get("ai_units", key)
        data = response(u)
        data.update(
            language="both",
            blocks=json.loads(db.get("drafts", 1)["response"])["blocks"],
        )
        for b in data["blocks"]:
            b.update(origin="source", visualRefs=[])
            b.setdefault("correct", None)
            b.setdefault("shared", None)
            for copy in b["content"].values():
                copy.setdefault("choices", [])
                copy.setdefault("rows", [])
        q.receive(db, u, dump(data))
        q.apply(db, key, False)
        eid = q.pipeline.export(db, demo.CID, "draft")
        exported = json.loads(
            (db.root / "exports" / db.get("exports", eid)["filename"]).read_text(
                encoding="utf8"
            )
        )
        original = json.loads(
            (planner.ROOT / "sand_and_salt.json").read_text(encoding="utf8")
        )
        original["revision"] += 1
        for block in original["blocks"]:
            block["sourceRevision"] += 1
        assert exported == original


def test_packet_roundtrip(ready, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import create_app

    monkeypatch.setattr(g, "providers", list)
    url = "http://127.0.0.1:8765"
    client = TestClient(
        create_app(ready.root),
        base_url=url,
        headers={"Origin": url, "X-Vidya": "studio"},
    )
    with ready.transaction() as db:
        data = dump(response(db.get("ai_units", 1)))
    assert client.get("/ai-packet/1").content.startswith(b"PK")
    assert client.get("/ai-schema").json()["additionalProperties"] is False
    assert (
        client.post(
            "/action/ai_manual", data={"chapter": demo.CID, "key": 1, "response": data}
        ).status_code
        == 200
    )
    assert "Compare current" in client.get("/ai").text
    assert client.get("/ai-state").json() == []


def test_rehearse_v3_to_v4(tmp_path):
    import sqlite3

    s = Store(tmp_path)
    with s.transaction(True) as db:
        db.execute("pragma user_version=3")
        db.add("preferences", name="automatic", value="0")
    from app.migrations import SCHEMA_VERSION

    upgraded = Store(tmp_path)
    assert upgraded.schema_version == SCHEMA_VERSION
    with sqlite3.connect(upgraded.last_backup) as backup:
        assert backup.execute("pragma integrity_check").fetchone()[0] == "ok"
    with upgraded.transaction() as db:
        assert (
            db.one("select value from preferences where name='automatic'")["value"]
            == "0"
        )
