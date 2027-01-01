"""Synthetic direct responses only. No account, network or academic material."""

import json
from threading import Event

import pytest
from fastapi.testclient import TestClient
from test_plan_queue import execute, part

from app import academic, chatgpt, pipeline, responses
from app import plan_queue as queue
from app.database import dump
from app.main import create_app

pytest_plugins = ["test_plan_queue"]

URL = "http://127.0.0.1:8765"
HEADERS = {"Origin": URL, "X-Vidya": "studio"}


def client(s):
    return TestClient(create_app(s.store.root), base_url=URL)


def test_long_response_and_private_view(ready):
    s, f = ready
    first = part(1)
    first["blocks"][0]["content"]["en"]["text"] = (
        "<script>unsafe()</script>" + "Example. " * 12000
    )
    raw = dump({"sections": [first, part(2)]})

    def stream(ref, opts, stop):
        events = [
            {"type": "response.output_text.delta", "delta": raw[i : i + 9000]}
            for i in range(0, len(raw), 9000)
        ]
        events.append(
            {
                "type": "response.completed",
                "response": {
                    "model": chatgpt.ASTRA,
                    "status": "completed",
                    "usage": {"output_tokens": 123},
                },
            }
        )
        lines = [
            line for event in events for line in ("data: " + json.dumps(event), "")
        ]
        return chatgpt.collect(lines, stop, {}, opts["capture"])

    execute(s, f, stream)
    c = client(s)
    page = c.get("/results?call=1").text
    assert "123 output" in page and "Candidate ready" in page
    assert "<script>unsafe()" not in page and "&lt;script&gt;" in page
    assert "Source coverage 1 / 1" in page and "Review candidate" in page
    assert c.get("/response/1").text == raw
    for op in ("local_check", "local_recover", "local_recover"):
        assert (
            c.post("/action/" + op, headers=HEADERS, data={"attempt": "1"}).status_code
            == 200
        )
    with s.store.transaction() as db:
        assert len(db.rows("select * from stream_events")) > 10
        assert len(db.rows("select * from ai_units")) == 2
        assert not db.rows("select * from drafts")
        assert len(db.rows("select * from plan_attempts")) == 1
        with pytest.raises(ValueError):
            pipeline.export(db, f["chapter"], "approved")


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"sourceIds": [888]}, "sourceIds[0]"),
        ({"sourceIds": []}, "sourceIds"),
        ({"visualRefs": ["missing.png"]}, "visualRefs[0]"),
        ({"type": "answer"}, "orphan answer"),
        ({"type": "question"}, "matching answer"),
        ({"type": "unknown"}, "unsupported type"),
        ({"shared": " "}, "shared"),
        ({"content": {"or": None, "en": None}}, "content.en"),
        ({"id": "s1"}, "duplicate block ID"),
    ],
)
def test_bad_sibling(ready, changes, error):
    s, f = ready
    bad = part(2)
    bad["blocks"][0].update(changes)
    raw = dump({"sections": [part(1), bad]})
    execute(s, f, lambda *args: (raw, {}))
    with s.store.transaction() as db:
        assert db.get("responses", 1)["state"] == "Partially recovered"
        assert db.get("responses", 1)["raw"] == raw
        errors = db.get("response_checks", 1)["errors"]
        assert "$.sections[1].blocks[0]" in errors and error in errors
        assert [u["task"] for u in db.rows("select task from ai_units")] == [1]
        assert json.loads(db.get("plan_calls", 2)["packet"])["keys"] == [2]
    assert "Unverified output" in client(s).get("/results").text


def test_invalid_json_salvage(ready):
    s, f = ready
    raw = '{"sections":[' + dump(part(1)) + ',{"sectionId":2,"blocks":['
    execute(s, f, lambda *args: (raw, {}))
    c = client(s)
    assert "column" in c.get("/results").text
    assert c.post(
        "/action/local_check", data={"attempt": 1}, headers=HEADERS
    ).is_success
    with s.store.transaction() as db:
        assert not db.rows("select * from ai_units")
    assert c.post(
        "/action/local_recover", data={"attempt": 1}, headers=HEADERS
    ).is_success
    with s.store.transaction() as db:
        assert db.get("responses", 1)["raw"] == raw
        assert db.get("ai_units", 1)["state"] == "Candidate"
        assert json.loads(db.get("response_checks", 3)["recovered"]) == {
            "sections": [part(1)]
        }
        assert db.get("plan_calls", 1)["state"] == "Partial"


def test_restart_from_deltas(ready):
    s, _f = ready
    raw = dump({"sections": [part(1)]})
    with s.store.transaction(True) as db:
        db.update_row("plan_calls", 1, state="Running")
        db.add("plan_attempts", call_id=1, state="Running")
        db.add("responses", id=1, state="Receiving")
    event = {"type": "response.output_text.delta", "delta": raw}
    with pytest.raises(chatgpt.Issue):
        chatgpt.collect(
            ["data: " + json.dumps(event), ""],
            Event(),
            {},
            lambda data: responses.capture(s.store, 1, data),
        )
    c = client(s)
    assert c.get("/response/1").text == raw
    assert c.post(
        "/action/local_recover", headers=HEADERS, data={"attempt": 1}
    ).is_success
    with s.store.transaction() as db:
        assert db.get("plan_calls", 1)["state"] == "Ambiguous"
        assert db.get("ai_units", 1)["state"] == "Candidate"
        assert db.get("tasks", 1)["academic"] == 0


def test_schema():
    assert (
        academic.SCHEMA["$defs"]["Generated"]["properties"]["sourceIds"]["minItems"]
        == 1
    )


def test_interrupted_block_projection():
    raw = (
        '{"sections":[{"sectionId":1,"blocks":['
        + dump(part(1)["blocks"][0])
        + ',{"id":"partial'
    )
    rows, errors = academic.decode(raw, True)
    assert responses.notes(raw, {1: [1]})[0]["covered"] == 1
    assert not academic.inspect_rows(rows, [1], errors)
    assert "inspection only" in errors[0]


@pytest.mark.parametrize("mismatch", [False, True])
def test_crash_after_final_event(ready, mismatch):
    s, _ = ready
    raw = dump({"sections": [part(1), part(2)]})
    with s.store.transaction(True) as db:
        db.update_row("plan_calls", 1, state="Running")
        db.add("plan_attempts", call_id=1, state="Running")
        db.add("responses", id=1, state="Receiving")
    responses.capture(
        s.store,
        1,
        dump(
            {
                "type": "response.output_text.delta",
                "delta": "wrong" if mismatch else raw,
            }
        ),
    )
    responses.capture(
        s.store,
        1,
        dump(
            {
                "type": "response.completed",
                "response": {
                    "status": "completed",
                    "model": chatgpt.ASTRA,
                    "output": [
                        {
                            "type": "message",
                            "content": [{"type": "output_text", "text": raw}],
                        }
                    ],
                },
            }
        ),
    )
    c = client(s)
    assert (
        c.post("/action/local_recover", headers=HEADERS, data={"attempt": 1}).is_success
        != mismatch
    )
    with s.store.transaction() as db:
        assert len(db.rows("select * from ai_units")) == (0 if mismatch else 2)


def test_reorder_only_whole_sections(ready):
    s, f = ready
    raw = dump({"sections": [part(2), part(1)]})

    def provider(ref, opts, stop):
        defs = opts["schema"]["$defs"]
        assert defs["Pair"]["properties"]["or"] == {"type": "null"}
        assert defs["Generated"]["properties"]["sourceIds"]["items"]["enum"] == [1, 2]
        assert defs["Section"]["properties"]["sectionId"]["enum"] == [1, 2]
        return raw, {}

    execute(s, f, provider)
    with s.store.transaction(True) as db:
        assert "reordered" in db.get("response_checks", 1)["errors"]
        queue.local_check(db, 1, True)
        assert db.get("responses", 1)["raw"] == raw
        assert json.loads(db.get("response_checks", 2)["recovered"]) == {
            "sections": [part(1), part(2)]
        }
        assert len(db.rows("select * from ai_units where state='Candidate'")) == 2
