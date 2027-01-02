"""Additional isolated checks at the provider and academic workflow boundaries."""

import json
from threading import Event
from types import SimpleNamespace

import httpx
import pytest
from test_factory import rig as rig  # noqa: PLC0414
from test_plan_queue import part
from test_plan_queue import ready as ready  # noqa: PLC0414

from app import chatgpt, pipeline, planner
from app.database import dump
from app.factory import budgets


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (httpx.ConnectError("DNS lookup failed"), "Not sent"),
        (httpx.ConnectError("Offline"), "Not sent"),
        (httpx.ConnectTimeout("Connection timeout"), "Not sent"),
        (httpx.PoolTimeout("Pool timeout"), "Not sent"),
        (httpx.WriteError("Interrupted send"), "Ambiguous"),
        (httpx.ReadTimeout("Interrupted response"), "Ambiguous"),
        (httpx.RemoteProtocolError("Disconnected"), "Ambiguous"),
        (503, "Failed"),
        (400, "Failed"),
        (401, "Failed"),
        (429, "Rate limited"),
    ],
)
def test_offline_transport(failure, expected):
    attempts = []

    def respond(request):
        attempts.append(request.method)
        if isinstance(failure, Exception):
            raise failure
        return httpx.Response(failure, json={"error": {"message": "private detail"}})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        auth = SimpleNamespace(
            vault=SimpleNamespace(selected="test"),
            models=[{"slug": chatgpt.ASTRA}],
            http=client,
            token=lambda ref: "synthetic",
        )
        provider = chatgpt.OpenAIChatGPTProvider(auth)
        options = {
            "model": chatgpt.ASTRA,
            "effort": "low",
            "instructions": "fixture",
            "prompt": "fixture",
            "images": {},
            "schema": None,
        }
        with pytest.raises(chatgpt.Issue) as issue:
            provider.submit("test", options, Event())
        assert issue.value.state == expected
        assert "private detail" not in str(issue.value)
        with pytest.raises(ValueError, match="Unsupported reasoning"):
            provider.submit("test", dict(options, effort="invalid"), Event())
        assert attempts == ["POST"]


def test_profile_drift_before_send(rig, monkeypatch):
    rig.start()
    original = planner.template
    monkeypatch.setattr(
        planner, "template", lambda db, name: original(db, name) + " changed"
    )
    assert rig.drain() == "Attention"
    assert not rig.calls


def test_repair_disabled_keeps_original(rig):
    rig.start()
    assert rig.drain() == "Completed"
    with rig.store.transaction(True) as db:
        row = db.one("select id,response from drafts where task=1")
        old = json.loads(row["response"])
        # An imported legacy revision with an incomplete source mapping.
        old["blocks"][0]["sourceIds"] = []
        db.update_row("drafts", row["id"], response=dump(old))
    rig.start(task="Repair", budget={"repairs": 0})
    assert rig.drain() == "Attention"
    with rig.store.transaction() as db:
        assert (
            "Section attempt limit"
            in db.one("select reason from production_work where job=?", rig.j)["reason"]
        )
        assert not budgets.history(db, rig.j)
        assert json.loads(db.get("drafts", row["id"])["response"]) == old
    assert len(rig.calls) == 1


def test_supplement_and_validate_preserve_core(rig):
    rig.start()
    assert rig.drain() == "Completed"
    with rig.store.transaction() as db:
        core = db.rows("select * from drafts order by id")
    rig.start(task="Revision")
    assert rig.drain() == "Completed"
    assert len(rig.calls) == 2
    rig.start(task="Validate")
    assert rig.drain() == "Completed"
    assert len(rig.calls) == 2
    with rig.store.transaction() as db:
        assert core == db.rows("select * from drafts order by id")
        assert not db.rows("select id from chapters where approved")


def test_translation_only_keeps_reviewed_english(rig):
    rig.start()
    assert rig.drain() == "Completed"
    with rig.store.transaction(True) as db:
        for key in (1, 2):
            pipeline.review(db, key, "academic")
        core = db.rows("select * from drafts order by id")

    def translated(ref, opts, stop):
        rows = [part(x["sectionId"]) for x in json.loads(opts["prompt"])["sections"]]
        for row in rows:
            row["blocks"][0]["content"]["or"] = {
                "text": "ବିଜ୍ଞାନ",
                "choices": [],
                "rows": [],
            }
        return dump({"sections": rows}), {"total": 54}

    rig.s.provider.submit = translated
    rig.start(task="Translate")
    assert rig.drain() == "Completed"
    with rig.store.transaction() as db:
        assert core == db.rows("select * from drafts order by id")
        assert (
            len(
                db.rows(
                    "select id from ai_units where state='Candidate' and language='both'"
                )
            )
            == 2
        )
        assert not db.rows("select id from tasks where translated=1")
        assert len(budgets.history(db, rig.j)) == 1
