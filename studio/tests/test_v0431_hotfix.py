import json
from threading import Event

import pytest
from fastapi.testclient import TestClient
from test_v042 import _add_item, _seed_book_doc

from app import (
    STUDIO_VERSION,
    ai_queue,
    batching,
    chat_auth,
    chatgpt,
    eligibility,
    packages,
    pipeline,
)
from app import plan_queue as queue
from app.database import Store, dump
from app.main import create_app


def _make_part(section_id, source_id):
    return {
        "sectionId": section_id,
        "blocks": [
            {
                "id": f"s{section_id}_b1",
                "sourceIds": [source_id],
                "origin": "source",
                "shared": None,
                "visualRefs": [],
                "type": "paragraph",
                "correct": None,
                "content": {
                    "en": {"text": f"Explanation for source {source_id}.", "rows": [], "choices": []},
                    "or": None,
                },
            }
        ],
        "unresolved": [],
        "continuation": False,
        "findings": [],
    }


@pytest.fixture
def multi_batch_app(tmp_path, monkeypatch):
    """Create a disposable workspace with 3 separate prepared batches (no network calls)."""
    store = Store(tmp_path)
    doc_id, _, cid = _seed_book_doc(store)
    section_items = {}
    with store.transaction(True) as db:
        # Use headings/activities so batching keeps 3 distinct requests under Balanced.
        specs = [
            (1, "heading", "Chapter One Introduction"),
            (2, "activity", "Activity 1 Observe mixtures in water"),
            (3, "exercise question", "Question 1 Explain separation"),
        ]
        for seq, kind, text in specs:
            iid = _add_item(
                db, 1, seq, kind, text, [0, seq * 10, 50, seq * 10 + 8], machine_status="AutoPrepared"
            )
            tid = pipeline.prepare(db, cid, iid, iid)
            section_items[tid] = iid
        packages.build_chapter_packages(db, cid)
        keys = queue.preview(db, cid, "acct")
        assert len(keys) == 3

    app = create_app(tmp_path)
    s = app.state.sessions
    s.auth.vault.selected = "acct"
    s.auth.vault.accounts["acct"] = {
        "scope": "openid profile email offline_access resource.invoke " + chat_auth.DIRECT,
        "access": "synthetic-access",
        "label": "teacher@example.test",
    }
    s.auth.models = [{"slug": chatgpt.ASTRA, "name": "GPT-6.3 Astra"}]
    monkeypatch.setattr(ai_queue.executor, "submit", lambda *args: None)
    base_url = "http://127.0.0.1:8765"
    client = TestClient(app, base_url=base_url)
    with store.transaction() as db:
        ctx = s.context(db, cid)
    return {
        "app": app,
        "sessions": s,
        "store": store,
        "client": client,
        "base_url": base_url,
        "cid": cid,
        "doc_id": doc_id,
        "keys": keys,
        "section_items": section_items,
        "settings_hash": ctx["settings_hash"],
        "tmp_path": tmp_path,
    }


def _form(env, *call_ids, consent="on"):
    with env["store"].transaction() as db:
        ctx = env["sessions"].context(db, env["cid"])
    by_id = {c["id"]: c for c in ctx["plan_calls"]}
    data = {
        "chapter": env["cid"],
        "account": "acct",
        "settings": ctx["settings_hash"],
    }
    if consent:
        data["consent"] = consent
    for cid in call_ids:
        data[f"run_{cid}"] = by_id[cid]["fingerprint"]
    return data


def _mock_response(env, call_ids):
    def submit(ref, options, stop):
        prompt_obj = json.loads(options["prompt"])
        sec_ids = [sec["sectionId"] for sec in prompt_obj["sections"]]
        parts = [_make_part(sid, env["section_items"][sid]) for sid in sec_ids]
        return dump({"sections": parts}), {"input": 40, "output": 60, "total": 100}

    return submit


def test_visible_controls_when_authenticated_and_ready(multi_batch_app):
    env = multi_batch_app
    resp = env["client"].get(f"/ai?cid={env['cid']}")
    assert resp.status_code == 200
    html = resp.text
    for expected in [
        "Generation controls",
        "Select all eligible batches",
        "Clear selection",
        "Selected requests",
        "Est. combined input tokens",
        "Local session request budget",
        "1 / 1 remaining",
        "Start a new generation session",
        "Generate selected batches",
        "Generate this batch",
        "Pause",
        "Resume",
        "Cancel",
        "Batch #1",
        "Batch #2",
        "Batch #3",
        "Review prompt and evidence",
        'id="planConsent"',
        "gpt-6.3-astra · low",
    ]:
        assert expected in html, f"Missing UI element: {expected}"
    assert html.count('class="batch-generate-btn"') == 3
    assert html.count('class="batch-check"') == 3
    assert env["client"].get("/health").json()["studio"] == STUDIO_VERSION
    # Generation Queue cross-links to direct ChatGPT workflow while keeping manual workflow.
    q_html = env["client"].get(f"/queue?cid={env['cid']}").text
    assert "Open Direct ChatGPT generation" in q_html
    assert "Manual submission workflow" in q_html


def test_missing_auth_keeps_controls_visible_and_disabled(multi_batch_app):
    env = multi_batch_app
    s = env["sessions"]
    s.auth.vault.selected = ""
    s.auth.vault.accounts = {}
    s.auth.models = []
    html = env["client"].get(f"/ai?cid={env['cid']}").text
    assert "Generation controls" in html
    assert "ChatGPT account is not signed in." in html
    assert "Sign in again" in html
    assert 'id="planConsent"' in html
    assert 'id="planSubmit" disabled' in html
    assert html.count('class="batch-generate-btn"') == 3
    assert 'class="batch-check"' in html


def test_restart_clears_models_and_shows_refresh_reason(multi_batch_app, monkeypatch):
    env = multi_batch_app
    # Persist non-secret settings and a local session, then simulate Studio restart.
    s1 = env["sessions"]
    with env["store"].transaction(True) as db:
        batching.configure(
            db,
            {
                "model": chatgpt.ASTRA,
                "effort": "medium",
                "strategy": "Balanced",
                "images": "original",
                "limit": "2",
                "format": "native",
            },
        )
        queue.start_new_session(db)

    restarted_app = create_app(env["tmp_path"])
    s2 = restarted_app.state.sessions
    # Simulate persisted DPAPI account restored with empty in-memory model catalogue.
    s2.auth.vault.selected = "acct"
    s2.auth.vault.accounts["acct"] = s1.auth.vault.accounts["acct"]
    assert s2.auth.models == []

    client2 = TestClient(restarted_app, base_url=env["base_url"])
    html = client2.get(f"/ai?cid={env['cid']}").text
    assert "clears when Studio restarts" in html
    assert "Refresh available models" in html
    assert "2 / 2 remaining" in html
    assert "gpt-6.3-astra · medium" in html
    assert "Settings changed since preview" in html
    assert "Preview batches again" in html
    assert html.count('class="batch-generate-btn"') == 3
    assert 'id="planSubmit" disabled' in html


def test_missing_astra_model_refuses_substitution(multi_batch_app):
    env = multi_batch_app
    env["sessions"].auth.models = [{"slug": "other-model", "name": "Other Model"}]
    html = env["client"].get(f"/ai?cid={env['cid']}").text
    assert "GPT-6.3 Astra (gpt-6.3-astra) is not listed" in html
    assert "No automatic model substitution" in html
    assert 'id="planSubmit" disabled' in html


def test_smoke_does_not_exhaust_session_budget_and_session_lifecycle(multi_batch_app):
    env = multi_batch_app
    s = env["sessions"]
    # Run a completed Smoke request first (limit=1).
    f_smoke = {**_form(env), "once": "smoke-check-1"}
    s.action("plan_smoke", f_smoke)
    with env["store"].transaction() as db:
        smoke_call = db.one("select id, batch from plan_calls where kind='Smoke'")
    s.provider.submit = lambda ref, opts, stop: ('{"answer":5}', {"input": 53, "output": 13, "total": 66})
    s.run(smoke_call["batch"], Event())

    with env["store"].transaction() as db:
        ctx = s.context(db, env["cid"])
    assert ctx["session_budget"] == {
        **ctx["session_budget"],
        "limit": 1,
        "used": 0,
        "remaining": 1,
        "exhausted": False,
    }

    # Execute ONLY Batch #3 (keys[2]).
    target = env["keys"][2]
    f3 = _form(env, target)
    s.action("plan_send", f3)
    with env["store"].transaction() as db:
        ctx_running = s.context(db, env["cid"])
        assert ctx_running["session_budget"]["used"] == 1
        assert ctx_running["session_budget"]["remaining"] == 0
        batch = db.get("plan_calls", target)["batch"]
    s.provider.submit = _mock_response(env, [target])
    s.run(batch, Event())

    # After 1 lesson attempt, local session budget is exhausted.
    with env["store"].transaction() as db:
        assert db.get("plan_calls", target)["state"] == "Completed"
        assert db.get("plan_calls", env["keys"][0])["state"] == "Prepared"
        assert db.get("plan_calls", env["keys"][1])["state"] == "Prepared"
        ctx_after = s.context(db, env["cid"])
        assert ctx_after["session_budget"]["used"] == 1
        assert ctx_after["session_budget"]["remaining"] == 0
        assert ctx_after["session_budget"]["exhausted"] is True

    html = env["client"].get(f"/ai?cid={env['cid']}").text
    assert "Local session request budget exhausted (1 of 1 used)" in html
    assert "separate from your ChatGPT subscription limits" in html
    assert "Start a new generation session" in html

    # Attempting to send Batch #1 without starting a new session fails.
    with pytest.raises(ValueError, match="budget exhausted"):
        s.action("plan_send", _form(env, env["keys"][0]))

    # Starting a fresh local session resets budget while keeping usage history intact.
    s.action("plan_new_session", {"chapter": env["cid"]})
    with env["store"].transaction() as db:
        ctx_fresh = s.context(db, env["cid"])
        assert ctx_fresh["session_budget"]["used"] == 0
        assert ctx_fresh["session_budget"]["remaining"] == 1
        assert len(ctx_fresh["plan_usage"]) == 2  # Smoke + Batch #3 retained

    # Now Batch #1 can run.
    s.action("plan_send", _form(env, env["keys"][0]))
    with env["store"].transaction() as db:
        batch1 = db.get("plan_calls", env["keys"][0])["batch"]
    s.run(batch1, Event())
    with env["store"].transaction() as db:
        assert db.get("plan_calls", env["keys"][0])["state"] == "Completed"
        assert db.get("plan_calls", env["keys"][1])["state"] == "Prepared"


def test_running_call_not_double_counted_in_session_budget(multi_batch_app):
    env = multi_batch_app
    s = env["sessions"]
    with env["store"].transaction(True) as db:
        batching.configure(
            db,
            {
                "model": chatgpt.ASTRA,
                "effort": "low",
                "strategy": "Balanced",
                "images": "original",
                "limit": "2",
                "format": "native",
            },
        )
        queue.preview(db, env["cid"], "acct")
        queue.start_new_session(db)
    s.action("plan_send", _form(env, env["keys"][0]))
    with env["store"].transaction(True) as db:
        # Simulate run() atomically marking Running and inserting plan_attempts row.
        db.update_row("plan_calls", env["keys"][0], state="Running")
        db.add("plan_attempts", call_id=env["keys"][0], state="Running")
        sess = queue.session_state(db, batching.settings(db))
        assert sess["used"] == 1 and sess["remaining"] == 1


def test_warning_vs_critical_source_exceptions(multi_batch_app):
    env = multi_batch_app
    s = env["sessions"]
    with env["store"].transaction(True) as db:
        db.add(
            "exceptions",
            doc=env["doc_id"],
            page=1,
            chapter=env["cid"],
            item_id=1,
            severity="Warning",
            category="Uncertain diagram",
            summary="Warning test",
            detail="Non-blocking check",
            status="Open",
        )
    html_warn = env["client"].get(f"/ai?cid={env['cid']}").text
    assert "non-blocking" in html_warn.lower()
    assert "1 warning-level source check(s) open" in html_warn
    assert 'id="planSubmit" disabled' not in html_warn  # JS disables until selection+consent

    # Add a Critical exception -> must block UI and backend.
    with env["store"].transaction(True) as db:
        exc_id = db.add(
            "exceptions",
            doc=env["doc_id"],
            page=1,
            chapter=env["cid"],
            item_id=1,
            severity="Critical",
            category="Unreadable text",
            summary="Critical test",
            detail="Blocking issue",
            status="Open",
        )
    html_crit = env["client"].get(f"/ai?cid={env['cid']}").text
    assert "Resolve blocking source issues" in html_crit
    assert 'id="planSubmit" disabled' in html_crit
    with pytest.raises(ValueError, match="critical source exceptions"):
        s.action("plan_send", _form(env, env["keys"][0]))
    # Ensure no item was falsely marked human Reviewed.
    with env["store"].transaction() as db:
        assert all(i["status"] != "Reviewed" for i in db.rows("select status from items"))
        db.update_row("exceptions", exc_id, status="Resolved")


def test_consent_required_via_http(multi_batch_app):
    env = multi_batch_app
    resp = env["client"].post(
        "/action/plan_send",
        data=_form(env, env["keys"][0], consent=""),
        headers={"Origin": env["base_url"], "X-Vidya": "studio"},
    )
    assert resp.status_code == 422
    assert "Confirm the selected transfer" in resp.json()["error"]


def test_multiple_selection_and_duplicate_prevention(multi_batch_app):
    env = multi_batch_app
    s = env["sessions"]
    with env["store"].transaction(True) as db:
        batching.configure(
            db,
            {
                "model": chatgpt.ASTRA,
                "effort": "low",
                "strategy": "Balanced",
                "images": "original",
                "limit": "2",
                "format": "native",
            },
        )
        queue.preview(db, env["cid"], "acct")

    # Selecting 3 exceeds limit=2.
    with pytest.raises(ValueError, match="between 1 and 2"):
        s.action("plan_send", _form(env, *env["keys"]))

    # Select exactly 2 batches (#1 and #3); #2 stays untouched.
    s.action("plan_send", _form(env, env["keys"][0], env["keys"][2]))
    with env["store"].transaction() as db:
        batch = db.get("plan_calls", env["keys"][0])["batch"]
    s.provider.submit = _mock_response(env, [env["keys"][0], env["keys"][2]])
    s.run(batch, Event())

    with env["store"].transaction() as db:
        assert db.get("plan_calls", env["keys"][0])["state"] == "Completed"
        assert db.get("plan_calls", env["keys"][1])["state"] == "Prepared"
        assert db.get("plan_calls", env["keys"][2])["state"] == "Completed"
        assert len(db.rows("select * from ai_units where state='Candidate'")) == 2

    # Start a new session, then verify duplicate/completed/pending candidate prevention holds.
    s.action("plan_new_session", {"chapter": env["cid"]})
    with pytest.raises(ValueError):
        s.action("plan_send", _form(env, env["keys"][0]))
    html = env["client"].get(f"/ai?cid={env['cid']}").text
    assert "Batch already completed." in html
    # Batch #2 still eligible and shows no pending candidate blocker.
    assert 'data-batch-id="' + str(env["keys"][1]) + '"' in html


def test_rate_limit_pauses_remaining_and_preserves_provider_isolation(multi_batch_app):
    env = multi_batch_app
    s = env["sessions"]
    with env["store"].transaction(True) as db:
        batching.configure(
            db,
            {
                "model": chatgpt.ASTRA,
                "effort": "low",
                "strategy": "Balanced",
                "images": "original",
                "limit": "2",
                "format": "native",
            },
        )
        queue.preview(db, env["cid"], "acct")

    s.action("plan_send", _form(env, env["keys"][0], env["keys"][1]))
    with env["store"].transaction() as db:
        batch = db.get("plan_calls", env["keys"][0])["batch"]

    def rate_limited(ref, options, stop):
        raise chatgpt.problem(429, {"error": {"code": "subscription_sharing_usage_limit_exceeded"}}, {"retry-after": "30"})

    s.provider.submit = rate_limited
    s.run(batch, Event())

    with env["store"].transaction() as db:
        first = db.get("plan_calls", env["keys"][0])
        second = db.get("plan_calls", env["keys"][1])
        assert first["state"] == "Rate limited" and "30" in first["detail"]
        assert second["state"] == "Paused"
        assert queue.selected(db) == chatgpt.PROVIDER  # Never silently switches provider
        assert eligibility.global_processing_mode(db) == "AUTOMATIC"
        ctx = s.context(db, env["cid"])
        assert ctx["paused_count"] == 1
