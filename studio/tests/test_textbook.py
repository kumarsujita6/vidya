"""Offline authoring checks. Only fabricated fixtures and mock adapters."""

import json

import pytest
from fastapi.testclient import TestClient
from test_plan_queue import execute, part

from app import (
    ai_queue,
    batching,
    continuity,
    partials,
    pipeline,
    planner,
    profiles,
    quality,
)
from app import compile_lesson as lesson
from app import plan_queue as queue
from app.database import Store, dump
from app.main import create_app
from launch import workspace_lock

pytest_plugins = ["test_plan_queue"]


@pytest.mark.parametrize(
    ("subject", "phrase"),
    [
        ("Science", "cause and effect"),
        ("Mathematics", "theorems"),
        ("English", "stanza"),
        ("Computer Science", "screenshots"),
        ("Social Science", "chronology"),
        ("Music", "subject terminology"),
    ],
)
def test_selective_briefs(tmp_path, subject, phrase):
    with Store(tmp_path).transaction() as db:
        prefs = batching.settings(db)
        profile = profiles.resolve(prefs, {"grade": 7, "subject": subject}, "en")
        assert profile["profile_id"] == "Textbook Master"
        assert (
            not profile["include_generated_practice"]
            and profile["include_textbook_questions"]
        )
        prompt = lesson.teaching_brief(db, prefs, profile)
        assert (
            phrase in prompt and "PRIMARY" in prompt and "continuation=false" in prompt
        )
        if subject == "English":
            assert "theorems" not in prompt and "chronology" not in prompt


def test_profiles_and_prompt_history(ready):
    s, f = ready
    with s.store.transaction(True) as db:
        original = db.get("plan_calls", 1)
        profiles.save(
            db,
            {
                "profile": "Teacher Master",
                "resource": "Core lesson",
                "audience": "Teacher",
            },
        )
        key = queue.preview(db, f["chapter"], "acct")[0]
        assert key != 1
        assert (
            planner.template(db, "Teacher Master").strip()
            in json.loads(db.get("plan_calls", key)["packet"])["instructions"]
        )
        profiles.save(
            db,
            {
                "profile": "Textbook Master",
                "resource": "Core lesson",
                "audience": "Student",
                "generated_practice": 1,
            },
        )
        new = queue.preview(db, f["chapter"], "acct")[0]
        db.add("prompt_versions", mode="Textbook Master", body="Use simple vocabulary.")
        assert queue.preview(db, f["chapter"], "acct")[0] != new
        assert db.get("plan_calls", 1) == original


@pytest.mark.parametrize(
    ("a", "b", "x", "y"),
    [
        ("A word-", "part.", "paragraph", "paragraph"),
        ("What is", "?", "heading", "in-text question"),
        ("Data are", "recorded.", "definition", "paragraph"),
        ("Test", "Result", "experiment", "observation"),
        ("Plot", "Caption", "figure", "figure caption"),
        ("Statement", "Steps", "theorem", "proof"),
        ("Why?", "Because.", "in-text question", "answer"),
    ],
)
def test_boundaries(a, b, x, y):
    rows = [
        {"id": 1, "num": 1, "original": a, "kind": x},
        {"id": 2, "num": 2, "original": b, "kind": y},
    ]
    assert list(continuity.groups(rows, 1)) == [rows]


def test_margin_and_context():
    r = [
        {
            "id": i,
            "kind": "paragraph",
            "original": t,
            "box": "[60,1,75,4]",
            "font": "SemiBold",
        }
        for i, t in enumerate(["A heading", "?", "A phrase"], 1)
    ]
    d = continuity.describe(None, r, [2])
    assert d["lanes"][2] == ["", "?"]
    assert 2 not in d["context"] and d["context_after_ids"] == [3]
    assert r[1]["original"] == "?"


def incomplete():
    a = part(1)
    a.update(continuation=True, unresolved=[1], findings=["Missing final step."])
    return a


@pytest.mark.parametrize(
    ("budget", "authorize", "expected"), [(1, True, 1), (3, False, 1), (3, True, 3)]
)
def test_followup_limits(ready, budget, authorize, expected):
    s, f = ready
    with s.store.transaction(True) as db:
        db.execute(
            "insert or replace into preferences values('direct_limit',?)",
            (str(budget),),
        )
        queue.preview(db, f["chapter"], "acct")
        f["settings"] = s.context(db, f["chapter"])["settings_hash"]
    if authorize:
        f["allow_continue"] = "on"
    calls = []

    def fake(ref, options, stop):
        sec = json.loads(options["prompt"])["sections"]
        a = incomplete()
        if calls:
            assert [r["id"] for r in sec[0]["sources"]] == [1]
            assert sec[0]["precedingContext"] and len(sec) == 1
            a["blocks"][0]["id"] = "step" + str(len(calls))
            a["blocks"][0]["content"]["en"]["text"] = "Extra step " + str(len(calls))
        calls.append(sec)
        return dump({"sections": [a, part(2)] if len(calls) == 1 else [a]}), {}

    execute(s, f, fake)
    assert len(calls) == expected
    with s.store.transaction() as db:
        assert len(db.rows("select * from ai_units")) == 1
        assert partials.part(db, 1, 1)["flag"] == 1
        assert not db.rows("select * from drafts")


def test_partial_restart_and_merge(ready):
    s, f = ready
    raw = dump({"sections": [incomplete(), part(2)]})
    execute(s, f, lambda *args: (raw, {}))
    app = create_app(s.store.root)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    for suffix in ("", "&view=chapter"):
        page = client.get("/results?call=1" + suffix).text
        assert "Partial draft pending review" in page and "Teaching example." in page
    with s.store.transaction(True) as db:
        k = queue.continuation(db, 1, 1, "acct")
        call = db.get("plan_calls", k)
        section = queue.sections_for(db, call)
        follow = part(1)
        follow["blocks"][0].update(id="s1_extra")
        follow["blocks"][0]["content"]["en"]["text"] = "Last step."
        text = dump({"sections": [follow]})
        aid = db.add("plan_attempts", call_id=k, state="Completed")
        db.add("responses", id=aid, state="Received", raw=text, verified=1)
        state, _ = queue.adopt(db, call, section, text, aid)
        assert state == "Completed"
        u = db.one("select * from ai_units where task=1")
        assert len(json.loads(u["raw"])["blocks"]) == 2 and u["state"] == "Candidate"
        assert db.get("responses", 1)["raw"] == raw
        with pytest.raises(ValueError):
            pipeline.export(db, f["chapter"], "approved")
        with pytest.raises(ValueError):
            queue.continuation(db, 1, 1, "acct")


def test_duplicate_merge():
    b = part(1)["blocks"]
    with pytest.raises(ValueError):
        partials.merged([{"blocks": dump(b)}] * 2, [1])


def test_malformed_sibling(ready):
    s, f = ready
    row = incomplete()
    row["blocks"].append({"type": "invented"})
    execute(s, f, lambda *args: (dump({"sections": [row]}), {}))
    with s.store.transaction() as db:
        saved = partials.part(db, 1, 1)
        assert (
            len(json.loads(saved["blocks"])) == 1 and saved["state"] == "Needs review"
        )


def test_resource_isolation(ready):
    s, f = ready
    execute(s, f, lambda *args: (dump({"sections": [part(1), part(2)]}), {}))
    with s.store.transaction(True) as db:
        for i in (1, 2):
            ai_queue.apply(db, i, False)
        profiles.save(
            db,
            {
                "profile": "Quick Revision",
                "resource": "Core lesson",
                "audience": "Student",
            },
        )
        k = queue.preview(db, f["chapter"], "acct")[0]
        c = db.get("plan_calls", k)
        p = json.loads(c["packet"])
        assert p["profile"]["resource"] == "Revision"
        assert json.loads(p["prompt"])["sections"][0]["existing"]
        assert "No claim" in p["instructions"]
        aid = db.add("plan_attempts", call_id=k, state="Completed")
        raw = dump({"sections": [part(i) for i in p["keys"]]})
        db.add("responses", id=aid, state="Received", raw=raw, verified=1)
        queue.adopt(db, c, queue.sections_for(db, c), raw, aid)
        assert not db.rows("select * from response_units where attempt=?", aid)
        assert pipeline.export(db, f["chapter"], "draft")
        assert len(db.rows("select * from drafts")) == 2


def test_quality(ready):
    s, f = ready
    with s.store.transaction() as db:
        b = part(1)["blocks"][0]
        b["content"].pop("or")
        b["category"] = profiles.category(b)
        report = quality.report(
            db,
            f["chapter"],
            [{"blocks": [b], "status": "Partial draft", "outstanding": [1]}],
            6,
        )
        assert (
            report["metrics"]["Core words"] == 2 and report["metrics"]["Unmapped"] == 1
        )
        assert report["metrics"]["Partial mappings"] == 1
        assert (
            profiles.category({"type": "activity", "origin": "source"}) == "Core lesson"
        )


def test_lease(tmp_path):
    with (
        workspace_lock(tmp_path, 8765),
        pytest.raises(SystemExit),
        workspace_lock(tmp_path, 8766),
    ):
        pytest.fail("Two workers")
    with workspace_lock(tmp_path, 8765):
        pass


def test_v7_backfill(ready):
    s, f = ready
    raw = dump({"sections": [incomplete(), part(2)]})
    execute(s, f, lambda *args: (raw, {}))
    with s.store.transaction(True) as db:
        db.execute("drop table lesson_parts")
        db.execute("pragma user_version=7")
    app = create_app(s.store.root)
    store = app.state.sessions.store
    assert store.last_backup.is_file()
    with store.transaction() as db:
        assert db.get("responses", 1)["raw"] == raw
        assert partials.part(db, 1, 1)["state"] == "Partial draft"
        assert not db.rows("pragma foreign_key_check")


def test_private_figure_and_historical_recheck(ready):
    import hashlib

    from PIL import Image

    s, _ = ready
    path = s.store.root / "page_images" / "synthetic.png"
    Image.new("RGB", (20, 10), "purple").save(path)
    descriptor = {"path": path.name, "bytes": path.stat().st_size, "efficient": False}
    with s.store.transaction(True) as db:
        png = lesson.asset(db, descriptor)
        descriptor["sha"] = hashlib.sha256(png).hexdigest()
        name = "figure-" + descriptor["sha"][:16] + ".png"
        packet = json.loads(db.get("plan_calls", 1)["packet"])
        packet.pop("profile")
        packet["images"] = {name: descriptor}
        prompt = json.loads(packet["prompt"])
        prompt["sections"][0]["sources"][0]["img"] = name
        packet["prompt"] = dump(prompt)
        db.update_row("plan_calls", 1, packet=dump(packet))
        row = incomplete()
        row["blocks"][0]["visualRefs"] = [name]
        raw = dump({"sections": [row, part(2)]})
        db.add("plan_attempts", call_id=1, state="Incomplete")
        db.add("responses", id=1, state="Validation failed", raw=raw, verified=1)
        queue.local_check(db, 1, False)
        assert db.get("responses", 1)["raw"] == raw
        assert "historical" in db.get("response_checks", 1)["operation"]
    client = TestClient(create_app(s.store.root), base_url="http://127.0.0.1:8765")
    url = "/plan-image/1/" + name
    assert url in client.get("/results?call=1").text
    assert client.get(url).content == png


def test_local_targeted_idea(ready):
    s, f = ready
    execute(s, f, lambda *a: (dump({"sections": [incomplete(), part(2)]}), {}))
    with s.store.transaction(True) as db:
        k = queue.continuation(db, 1, 1, "acct", idea="Check final comparison")
        sec = queue.sections_for(db, db.get("plan_calls", k))[0]
        assert sec["data"]["missingIdea"] == "Check final comparison"
        assert len(db.rows("select id from plan_attempts")) == 1


def test_partial_is_not_complete(ready):
    s, f = ready
    bad = incomplete()
    bad["blocks"][0]["visualRefs"] = ["unseen"]
    execute(s, f, lambda *a: (dump({"sections": [bad, part(2)]}), {}))
    with s.store.transaction(True) as db:
        assert "unknown attachment" in partials.part(db, 1, 1)["issues"]
        with pytest.raises(ValueError):
            queue.continuation(db, 1, 1, "acct")
