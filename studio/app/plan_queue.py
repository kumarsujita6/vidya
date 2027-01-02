"""Bounded plan sessions sharing the teaching executor and candidate review path."""

import hashlib
import json
import threading
import time
from urllib.parse import urlencode
from uuid import uuid4

from . import (
    academic,
    ai_queue,
    batching,
    chat_auth,
    chatgpt,
    eligibility,
    partials,
    pipeline,
    planner,
    profiles,
    responses,
)
from . import compile_lesson as lesson
from .database import dump, require
from .processing import preference

READY = ("Not sent", "Prepared", "Paused", "Cancelled", "Rate limited", "Failed", "Incomplete")
PROVIDERS = {chatgpt.PROVIDER: "ChatGPT", "codex": "Codex CLI", "manual": "Manual only"}
SETTING_LABELS = {
    "mode": "Teaching mode",
    "language": "Language",
    "budget": "Input budget",
    "output": "Output target",
    "limit": "Requests per session",
    "repairs": "Format retries",
    "images": "Diagram evidence",
    "strategy": "Batching",
    "format": "JSON format",
    "effort": "Reasoning effort",
    "model": "Model",
}


def selected(db):
    return preference(db, "generation_provider", chatgpt.PROVIDER)


def active(db):
    return db.rows(
        "select id,state from plan_calls where state in ('Queued','Running')"
    )


def _max_attempt_id(db):
    row = db.one("select coalesce(max(id), 0) n from plan_attempts")
    return int(row["n"])


def _load_session(db):
    raw = preference(db, "direct_session", "")
    if raw:
        try:
            data = json.loads(raw)
            if isinstance(data, dict) and isinstance(data.get("batches"), list):
                return {
                    "id": str(data.get("id") or ""),
                    "started": str(data.get("started") or ""),
                    "after_attempt": int(data.get("after_attempt") or 0),
                    "batches": [str(b) for b in data["batches"]],
                }
        except (ValueError, TypeError):
            pass
    return None


def session_state(db, prefs):
    """Track explicit local generation session request budget (separate from ChatGPT plan limits)."""
    limit = int(prefs["limit"])
    data = _load_session(db)
    if not data:
        return {
            "id": "default",
            "started": "",
            "limit": limit,
            "used": 0,
            "remaining": limit,
            "exhausted": limit <= 0,
        }
    batches = data["batches"]
    if batches:
        ph = ",".join("?" for _ in batches)
        attempts = int(
            db.one(
                """select count(*) n from plan_attempts a
                   join plan_calls c on c.id=a.call_id
                   where c.kind='Lesson' and a.id>?""",
                data["after_attempt"],
            )["n"]
        )
        # Running calls already inserted a plan_attempts row in the same transaction; count only Queued rows separately.
        queued_unstarted = int(
            db.one(
                f"""select count(*) n from plan_calls
                    where kind='Lesson' and batch in ({ph}) and state='Queued'""",
                *batches,
            )["n"]
        )
        used = attempts + queued_unstarted
    else:
        used = 0
    remaining = max(0, limit - used)
    return {
        "id": data["id"],
        "started": data["started"],
        "limit": limit,
        "used": used,
        "remaining": remaining,
        "exhausted": remaining <= 0,
    }


def start_new_session(db):
    data = {
        "id": uuid4().hex,
        "started": eligibility.utc_now(),
        "after_attempt": _max_attempt_id(db),
        "batches": [],
    }
    eligibility.set_pref(db, "direct_session", dump(data))
    return data


def _changed_settings(cfg, prefs):
    diffs = []
    for k, label in SETTING_LABELS.items():
        old, new = str(cfg.get(k, "")), str(prefs.get(k, ""))
        if old != new:
            diffs.append(f"{label}: {old or 'unset'} → {new or 'unset'}")
    return diffs


def _blocker(code, reason, action="", href="", op=""):
    return {"code": code, "reason": reason, "action": action, "href": href, "op": op}


def recover(db):
    partials.backfill(db)
    for r in db.rows("""select r.id from responses r join plan_attempts a on a.id=r.id
                        where a.state='Running' and r.state in ('Receiving','Received','Parsing')"""):
        responses.interrupted(
            db, r["id"], "Interrupted before validation finished. Recover locally."
        )
    db.execute("update plan_calls set state='Paused' where state='Queued'")
    for table in ("plan_calls", "plan_attempts"):
        db.execute(
            f"update {table} set state='Ambiguous',detail='Interrupted. Reconcile usage before retry.' where state='Running'"
        )


def save_plan(db, cid, ref, prefs, p):
    fp = p["fingerprint"]
    match = db.rows("select id from plan_calls where fingerprint=?", fp)
    if match:
        key = match[0]["id"]
        if db.get("plan_calls", key)["state"] in READY:
            db.update_row("plan_calls", key, prefs=dump(prefs), packet=dump(p))
        return key
    return db.add(
        "plan_calls",
        chapter=cid,
        account=ref,
        prefs=dump(prefs),
        packet=dump(p),
        fingerprint=fp,
        kind="Lesson",
        state="Prepared",
    )


def preview(db, cid, ref, one=0, *, snapshot=None):
    prefs = snapshot or batching.settings(db)
    sections = []
    pending = set()
    for u in db.rows(
        "select u.task from ai_units u join tasks t on t.id=u.task where t.chapter=? and t.version=u.base and u.state='Candidate' and u.mode=?",
        cid,
        prefs["mode"],
    ):
        pending.add(u["task"])
    if (
        prefs["mode"] == planner.MODES[0]
        and prefs["profile"]["resource"] == "Core lesson"
        and (not one or snapshot)
    ):
        pending.update(
            r["task"]
            for r in db.rows(
                """select distinct l.task from lesson_parts l join tasks t on l.task=t.id
          where t.chapter=? and l.state='Partial draft' and t.version=0""",
                cid,
            )
        )
    extra = profiles.resource(prefs) != "Core lesson"
    tasks = pipeline.active(db, cid)
    for t in tasks:
        if one and t["id"] != one:
            continue
        if t["id"] in pending or t["stale"]:
            continue
        if extra and not t["version"]:
            continue
        if (
            not extra
            and t["version"]
            and prefs["mode"]
            not in (
                "Conceptual Odia Translation",
                "Academic Verification",
                "Missing Content Repair",
            )
        ):
            continue
        if not t["version"] and prefs["mode"] in (
            "Conceptual Odia Translation",
            "Academic Verification",
            "Missing Content Repair",
        ):
            continue
        if t["translated"] and prefs["mode"] == "Conceptual Odia Translation":
            continue
        if prefs["mode"] == "Missing Content Repair" and not set(
            json.loads(t["sources"])
        ) - {i for b in pipeline.latest(db, t) for i in b["sourceIds"]}:
            continue
        sections.append(lesson.load_section(db, t, prefs))
    if snapshot and not sections:
        return []
    require(
        sections,
        "No unfinished sections for this mode. Check drafts, candidates and preparation.",
    )
    sections.sort(key=lambda s: s["rows"][0]["order"])
    ids = [r["sourceId"] for s in sections for r in s["rows"]]
    require(len(ids) == len(set(ids)), "Duplicate source assignment.")
    if (
        not one
        and prefs["mode"] == planner.MODES[0]
        and not any(t["version"] or t["id"] in pending for t in tasks)
    ):
        require(
            ids == [r["id"] for r in pipeline.eligible(db, cid)],
            "Incomplete source assignment. Prepare chapter again.",
        )
    if snapshot:
        return batching.plan(db, sections, prefs, ref)
    keys = [
        save_plan(db, cid, ref, prefs, p)
        for p in batching.plan(db, sections, prefs, ref)
    ]
    eligibility.set_pref(db, "plan_view_" + cid, dump(keys))
    return keys


def sections_for(db, call):
    prefs = json.loads(call["prefs"])
    plan = json.loads(call["packet"])
    sections = [
        lesson.load_section(db, db.get("tasks", key), prefs) for key in plan["keys"]
    ]
    if plan.get("parent"):
        sections = [
            partials.target(
                db,
                sections[0],
                plan["parent"],
                json.loads(plan["prompt"])["sections"][0].get("missingIdea", ""),
            )
        ]
    check = batching.plan(db, sections, prefs, call["account"])
    require(
        len(check) == 1
        and check[0] == plan
        and check[0]["fingerprint"] == call["fingerprint"],
        "Evidence, instructions or draft changed. Preview again.",
    )
    return sections


def adopt(db, call, sections, text, aid, operation="Validate"):
    p = json.loads(call["packet"])
    partials.capture(db, call, aid, text)
    rows, errors = academic.decode(text, operation == "Recover")
    if operation == "Recover":
        # Restore whole sections only when their identities are unambiguous.
        keys = [r.get("sectionId") for r in rows if isinstance(r, dict)]
        if (
            len(keys) == len(rows)
            and all(type(k) is int for k in keys)
            and sorted(keys) == sorted(p["keys"])
        ):
            rows.sort(key=lambda r: p["keys"].index(r["sectionId"]))
    valid = academic.inspect_rows(rows, p["keys"], errors)
    if not db.get("responses", aid)["verified"]:
        errors.append(
            "$: stream completion unconfirmed. Verify recovered material against the sources."
        )
    if p.get("profile", {}).get("resource", "Core lesson") != "Core lesson":
        for s in sections:
            if s["key"] in valid:
                path, row = valid[s["key"]]
                errors.extend(
                    academic.check_links(
                        s, row, p["language"], "Academic Verification", path
                    )
                )
                if not row["blocks"] and not row["findings"]:
                    errors.append(f"{path}: Empty resource.")
        responses.record(db, aid, operation, errors)
        if errors:
            return "Incomplete", "Inspect private resource findings."
        db.update_row("responses", aid, state="Needs review")
        return "Completed", "Separate private resource ready for review."
    saved = {
        r["task"]: r["unit"]
        for r in db.rows("select task,unit from response_units where attempt=?", aid)
    }
    occupied = {
        b["id"]: t["id"]
        for t in pipeline.active(db, call["chapter"])
        for b in pipeline.latest(db, t)
    }
    for u in db.rows(
        """select u.raw,u.task from ai_units u join tasks t on t.id=u.task where t.chapter=?
        and u.base=t.version and u.state='Candidate'""",
        call["chapter"],
    ):
        occupied.update({b["id"]: u["task"] for b in json.loads(u["raw"])["blocks"]})
    missing = []
    for s in sections:
        key = s["key"]
        if key not in valid:
            missing.append(key)
            continue
        path, section = valid[key]
        if section["unresolved"] and p["mode"] != "Academic Verification":
            errors.append(
                f"{path}.unresolved: review outstanding IDs {section['unresolved']}"
            )
            missing.append(key)
            continue
        issues = academic.check_links(s, section, p["language"], p["mode"], path)
        for j, b in enumerate(section["blocks"]):
            if occupied.get(b["id"], key) != key:
                issues.append(
                    f"{path}.blocks[{j}].id: {b['id']} already belongs to another section."
                )
        if issues:
            errors.extend(issues)
            missing.append(key)
            continue
        if p.get("parent"):
            # An explicit repair can only add material. Recheck the entire assembled
            # lesson under the unchanged application and Android constraints.
            s = lesson.load_section(db, db.get("tasks", key), json.loads(call["prefs"]))
            try:
                history = partials.chain(db, aid, key)
                section["blocks"] = partials.merged(
                    history, [r["sourceId"] for r in s["rows"]]
                )
                issues = academic.check_links(
                    s, section, p["language"], p["mode"], path
                )
                require(not issues, " ".join(issues))
                section["findings"].append(
                    "Continuation combined. Compare earlier findings and confirm the missing ideas before applying."
                )
            except ValueError as exc:
                errors.append(f"{path}.blocks: {exc}")
                missing.append(key)
                continue
        # Never let a bad section invalidate its siblings.
        db.execute("savepoint candidate")
        try:
            data = {
                **section,
                "taskId": key,
                "chapterId": call["chapter"],
                "language": p["language"],
                "sourceRevision": max(r["revision"] for r in s["rows"]),
                "promptVersion": p["version"],
            }
            if key in saved:
                ai_queue.validate(db, db.get("ai_units", saved[key]), dump(data))
                continue
            require(
                not db.rows(
                    "select id from ai_units where task=? and mode=? and base=? and state='Candidate'",
                    key,
                    p["mode"],
                    s["base"],
                ),
                "blocks: another candidate awaits review.",
            )
            data["findings"].extend(academic.audit(s["data"], data["blocks"]))
            uid = db.add(
                "ai_units",
                task=key,
                mode=p["mode"],
                version=p["version"],
                language=p["language"],
                prompt=p["instructions"] + "\n" + p["prompt"],
                checksum=planner.digest(call["fingerprint"] + ":" + str(key)),
                assets=dump(s["assets"]),
                selection=dump(
                    [
                        {k: v for k, v in row.items() if k not in ("notes", "evidence")}
                        for row in s["rows"]
                    ]
                ),
                base=s["base"],
                provider="ChatGPT",
            )
            ai_queue.receive(db, db.get("ai_units", uid), dump(data))
            db.add("response_units", attempt=aid, task=key, unit=uid)
        except (ValueError, TypeError, KeyError) as exc:
            errors.append(f"{path}.{exc}")
            db.execute("rollback to candidate")
            missing.append(key)
        finally:
            db.execute("release candidate")
    responses.record(
        db,
        aid,
        operation,
        errors,
        {"sections": rows} if operation == "Recover" else None,
    )
    unfinished = db.rows(
        "select task from lesson_parts where attempt=? and state='Partial draft'", aid
    )
    if unfinished and p["mode"] != "Academic Verification":
        db.update_row("responses", aid, state="Partial draft")
        return "Partial", "Some source material requires continuation or review."
    if missing:
        if len(missing) == len(sections):
            return (
                "Incomplete",
                "No complete valid sections. See Generated Content for field errors.",
            )
        if operation != "Validate" or p.get("parent"):
            return "Partial", f"Review recovered sections. Missing {missing}."
        remaining = [s for s in sections if s["key"] in missing]
        prefs = json.loads(call["prefs"])
        new = [
            save_plan(db, call["chapter"], call["account"], prefs, x)
            for x in batching.plan(db, remaining, prefs, call["account"])
        ]
        view = "plan_view_" + call["chapter"]
        eligibility.set_pref(
            db, view, dump(json.loads(preference(db, view, "[]")) + new)
        )
        return (
            "Partial",
            f"Valid candidates retained. Preview remaining sections {missing}.",
        )
    if errors:
        return "Partial", "Review additional response errors in Generated Content."
    return "Completed", "Review candidates below."


def local_check(db, aid, repair):
    attempt = db.get("plan_attempts", aid)
    call = db.get("plan_calls", attempt["call_id"])
    response = db.get("responses", aid)
    require(
        not active(db) and call["kind"] == "Lesson", "Finish current generation first."
    )
    raw = responses.body(db, aid)
    require(raw, "No retained response.")
    require(
        response["verified"]
        or response["terminal"]
        in (
            None,
            "response.incomplete",
            "response.output_text.delta",
            "response.output_text.done",
            "response.content_part.done",
            "response.output_item.done",
        ),
        "Unverified provider completion or protocol error. Inspect raw output.",
    )
    operation = "Recover" if repair else "Revalidate"
    packet = json.loads(call["packet"])
    if "profile" not in packet and response["verified"]:
        # Legacy instructions are intentionally immutable. Never adopt against a
        # newly compiled scope or overwrite the historical attempt state.
        partials.capture(db, call, aid, raw)
        checks = []
        for key in packet["keys"]:
            entries = db.rows(
                "select * from lesson_parts where attempt=? and task=?", aid, key
            )
            if not entries:
                checks.append(f"Section {key} missing or ambiguous.")
                continue
            part = entries[0]
            checks.extend(json.loads(part["issues"]))
            if part["flag"] or json.loads(part["missing"]):
                checks.append(
                    f"Section {key} needs review. Outstanding IDs {json.loads(part['missing'])}."
                )
        db.add(
            "response_checks",
            attempt=aid,
            operation=operation + " against historical evidence only",
            errors=dump(checks),
        )
        return f"/results?call={call['id']}&attempt={aid}"
    db.execute("savepoint offline")
    try:
        state, detail = adopt(db, call, sections_for(db, call), raw, aid, operation)
    except (ValueError, RecursionError) as exc:
        db.execute("rollback to offline")
        responses.record(db, aid, operation, [f"$: {exc}"])
    else:
        if not repair:
            errors = json.loads(
                db.one(
                    "select errors from response_checks where attempt=? order by id desc limit 1",
                    aid,
                )["errors"]
            )
            db.execute("rollback to offline")
            responses.record(db, aid, operation, errors)
        elif (
            call["state"] != "Ambiguous"
            and state in ("Completed", "Partial")
            and aid
            == db.one(
                "select max(id) n from plan_attempts where call_id=?", call["id"]
            )["n"]
        ):
            db.update_row("plan_calls", call["id"], state=state, detail=detail)
    finally:
        db.execute("release offline")
    return f"/results?call={call['id']}&attempt={aid}"


def continuation(db, aid, key, ref, limit=2, idea="", *, snapshot=None):
    history = partials.chain(db, aid, key)
    require(len(history) <= limit, "Continuation limit reached.")
    partials.check_limit(db, aid, key, limit)
    require(
        not db.rows(
            "select id from ai_units where task=? and state='Candidate' and base=(select version from tasks where id=?)",
            key,
            key,
        ),
        "Review the existing candidate first.",
    )
    prefs = snapshot or batching.settings(db)
    task = db.get("tasks", key)
    call = db.get("plan_calls", db.get("plan_attempts", aid)["call_id"])
    require(
        call["account"] == ref and call["chapter"] == task["chapter"],
        "Check chapter and selected account.",
    )
    prior = json.loads(call["packet"])
    require(
        prior["mode"] == prefs["mode"] == planner.MODES[0]
        and prior["language"] == prefs["language"]
        and prefs["profile"]["resource"] == "Core lesson",
        "Match the original teaching task and language.",
    )
    full = lesson.load_section(db, task, prefs)
    section = partials.target(db, full, aid, idea)
    plan = batching.plan(db, [section], prefs, ref)[0]
    require(not plan["over"], "Continuation exceeds input budget.")
    if snapshot:
        return plan
    return save_plan(db, task["chapter"], ref, prefs, plan)


class Sessions:
    def __init__(self, store, auth):
        self.store = store
        self.auth = auth
        self.provider = chatgpt.OpenAIChatGPTProvider(auth)
        self.stop = threading.Event()

    def auth_blocker(self):
        v = self.auth.vault
        ref = v.selected
        a = v.accounts.get(ref, {})
        if self.auth.pending:
            return _blocker(
                "authorizing",
                "Sign-in is currently in progress in your browser.",
                "Finish sign-in or click Cancel sign-in.",
                href="#chatgpt-auth",
            )
        if not ref or not a.get("access"):
            if not v.persistent and v.message:
                return _blocker(
                    "vault_unavailable",
                    "Stored session could not be loaded because encrypted storage is unavailable.",
                    "Sign in again",
                    href="#chatgpt-auth",
                )
            return _blocker(
                "signed_out",
                "ChatGPT account is not signed in.",
                "Sign in again",
                href="#chatgpt-auth",
            )
        if chat_auth.DIRECT not in a.get("scope", "").split():
            return _blocker(
                "missing_scope",
                "Signed in, but direct ChatGPT plan permission is missing.",
                "Sign in again",
                href="#chatgpt-auth",
            )
        if "expires" in a and a["expires"] <= time.time() and not a.get("refresh"):
            return _blocker(
                "expired",
                "Your local ChatGPT session has expired and cannot be renewed automatically.",
                "Sign in again",
                href="#chatgpt-auth",
            )
        if not self.auth.models:
            msg_low = (self.auth.message or "").lower()
            if "failed" in msg_low or "could not read" in msg_low:
                reason = "Model discovery failed. Refresh available models to confirm GPT-6.3 Astra access."
            else:
                reason = (
                    "Signed in, but available models are not loaded in this Studio session "
                    "(the model catalogue is kept in memory and clears when Studio restarts)."
                )
            return _blocker(
                "models_unloaded",
                reason,
                "Refresh available models",
                op="plan_refresh",
            )
        if not any(m["slug"] == chatgpt.ASTRA for m in self.auth.models):
            return _blocker(
                "astra_unavailable",
                f"Account models loaded ({len(self.auth.models)}), but GPT-6.3 Astra ({chatgpt.ASTRA}) is not listed for this account. No automatic model substitution is performed.",
                "Refresh available models",
                op="plan_refresh",
            )
        return None

    def context(self, db, cid):
        v = self.auth.vault
        ref = v.selected
        a = v.accounts.get(ref, {})
        prefs = batching.settings(db)
        sess = session_state(db, prefs)
        connected = self.auth.enabled(a)
        auth_issue = self.auth_blocker()
        plan_busy = active(db)
        ai_busy = db.rows(
            "select id,state from ai_units where state in ('Queued','Running')"
        )
        busy = bool(plan_busy or ai_busy)
        _crit_ids, warn_ids, crit_n, warn_n = (
            eligibility.open_exception_sets(db, chapter_id=cid)
            if cid
            else (set(), set(), 0, 0)
        )
        unsettled = (
            db.rows(
                "select id, account, chapter, kind from plan_calls where state='Ambiguous' and (chapter=? or (chapter='' and account=?)) order by id",
                cid,
                ref,
            )
            if cid
            else db.rows(
                "select id, account, chapter, kind from plan_calls where state='Ambiguous' and account=? and chapter='' order by id",
                ref,
            )
        )
        ambiguous_tasks = set()
        for pending in db.rows(
            "select packet from plan_calls where state='Ambiguous' and chapter=?",
            cid,
        ):
            ambiguous_tasks.update(json.loads(pending["packet"]).get("keys", []))
        pending_candidates = set()
        if cid:
            for u in db.rows(
                "select u.task from ai_units u join tasks t on t.id=u.task where t.chapter=? and t.version=u.base and u.state='Candidate' and u.mode=?",
                cid,
                prefs["mode"],
            ):
                pending_candidates.add(u["task"])

        panel_blockers = []
        if auth_issue:
            panel_blockers.append(auth_issue)
        if busy:
            panel_blockers.append(
                _blocker(
                    "busy",
                    "A generation session is currently running.",
                    "Pause or cancel the active run, or wait for it to finish.",
                    href="#planControlPanel",
                )
            )
        if crit_n > 0:
            panel_blockers.append(
                _blocker(
                    "critical_exceptions",
                    f"{crit_n} critical source exception(s) block draft generation.",
                    "Resolve blocking source issues",
                    href="/attention?severity=Critical",
                )
            )
        if unsettled:
            panel_blockers.append(
                _blocker(
                    "unsettled",
                    f"Interrupted request(s) {', '.join('#' + str(u['id']) for u in unsettled)} require usage reconciliation first.",
                    "Reconcile interrupted request",
                    href="#reconcile-requests",
                )
            )
        if sess["exhausted"] and not busy:
            panel_blockers.append(
                _blocker(
                    "session_exhausted",
                    f"Local session request budget exhausted ({sess['used']} of {sess['limit']} used). This is a local Studio cap, separate from your ChatGPT subscription limits.",
                    "Start a new generation session",
                    op="plan_new_session",
                )
            )

        calls = []
        view_ids = (
            list(dict.fromkeys(json.loads(preference(db, "plan_view_" + cid, "[]"))))
            if cid
            else []
        )
        for batch_num, key in enumerate(view_ids, 1):
            row = db.get("plan_calls", key)
            p = json.loads(row["packet"])
            cfg = json.loads(row["prefs"])
            b_blockers = []
            b_warnings = []
            state = row["state"]
            if state == "Completed":
                b_blockers.append(
                    _blocker(
                        "completed",
                        "Batch already completed.",
                        "Review results",
                        href=f"/review?cid={cid}",
                    )
                )
            elif state == "Running":
                b_blockers.append(_blocker("running", "Batch is currently generating."))
            elif state == "Queued":
                b_blockers.append(
                    _blocker("queued", "Batch is queued in the active session.")
                )
            elif state == "Ambiguous":
                b_blockers.append(
                    _blocker(
                        "ambiguous",
                        "Interrupted after submission. Check ChatGPT usage before allowing retry.",
                        "Reconcile interrupted request",
                        href="#reconcile-requests",
                    )
                )
            elif state == "Partial":
                b_blockers.append(
                    _blocker(
                        "partial",
                        "Valid sections were retained; preview remaining unfinished sections.",
                        "Preview batches again",
                        href="#batch-preview",
                    )
                )
            elif state not in READY:
                b_blockers.append(_blocker("not_ready", f"Batch is in state {state}."))

            if state in READY:
                if row["account"] != ref:
                    if not row["account"]:
                        reason = "Previewed while signed out. Preview again under your active account."
                    elif ref:
                        reason = "Previewed under a different ChatGPT account."
                    else:
                        reason = "Sign in and preview batches again."
                    b_blockers.append(
                        _blocker(
                            "account_changed",
                            reason,
                            "Preview batches again",
                            href="#batch-preview",
                        )
                    )
                if cfg != prefs:
                    diffs = _changed_settings(cfg, prefs)
                    b_blockers.append(
                        _blocker(
                            "settings_changed",
                            "Settings changed since preview"
                            + (f" ({'; '.join(diffs)})." if diffs else "."),
                            "Preview batches again",
                            href="#batch-preview",
                        )
                    )
                if p.get("over"):
                    b_blockers.append(
                        _blocker(
                            "over_budget",
                            f"Estimated input tokens ({p['estimated']}) exceed input budget ({prefs['budget']}).",
                            "Save changed settings",
                            href="#direct-settings",
                        )
                    )
                overlap_cand = sorted(set(p["keys"]) & pending_candidates)
                if overlap_cand:
                    b_blockers.append(
                        _blocker(
                            "pending_candidate",
                            f"Pending candidate awaiting review for section(s) {', '.join(map(str, overlap_cand))}.",
                            "Review results",
                            href=f"/review?cid={cid}",
                        )
                    )
                overlap_amb = sorted(set(p["keys"]) & ambiguous_tasks)
                if overlap_amb:
                    b_blockers.append(
                        _blocker(
                            "ambiguous_overlap",
                            f"Overlaps interrupted request for section(s) {', '.join(map(str, overlap_amb))}.",
                            "Reconcile interrupted request",
                            href="#reconcile-requests",
                        )
                    )
                if (
                    row["account"] == ref
                    and cfg == prefs
                    and not p.get("over")
                    and not crit_n
                ):
                    try:
                        sections_for(db, row)
                    except ValueError as exc:
                        msg = str(exc)
                        is_stale = any(
                            w in msg.lower()
                            for w in (
                                "evidence",
                                "stale",
                                "rebuild",
                                "revision",
                                "corrupt",
                                "source",
                            )
                        )
                        b_blockers.append(
                            _blocker(
                                "stale_evidence",
                                msg,
                                "Review stale evidence"
                                if "exception" in msg.lower()
                                else "Preview batches again",
                                href="/attention"
                                if "exception" in msg.lower()
                                else "#batch-preview",
                            )
                            if is_stale
                            else _blocker(
                                "eligibility",
                                msg,
                                "Preview batches again",
                                href="#batch-preview",
                            )
                        )
                elif crit_n > 0:
                    b_blockers.append(
                        _blocker(
                            "critical_exceptions",
                            f"{crit_n} critical source exception(s) block generation.",
                            "Resolve blocking source issues",
                            href="/attention?severity=Critical",
                        )
                    )

            if p.get("large"):
                b_warnings.append(
                    "Estimated output complexity exceeds target output tokens; check completeness after generation."
                )
            if p.get("unseen"):
                b_warnings.append(
                    f"No image attached for item(s) {', '.join(map(str, p['unseen']))} (non-blocking — verify against the source page)."
                )
            if warn_ids:
                batch_source_ids = set()
                try:
                    for section in json.loads(p["prompt"]).get("sections", []):
                        for src in section.get("sources", []):
                            batch_source_ids.add(src.get("id"))
                except (ValueError, TypeError, AttributeError):
                    pass
                matched_warn = sorted(batch_source_ids & warn_ids)
                if matched_warn:
                    b_warnings.append(
                        f"Warning-level source check(s) on item(s) {', '.join(map(str, matched_warn))} (non-blocking — review before final approval)."
                    )

            batch_eligible = bool(not b_blockers and not crit_n)
            effective_blockers = b_blockers + [
                b
                for b in panel_blockers
                if b["code"] not in {x["code"] for x in b_blockers}
            ]
            can_send = bool(batch_eligible and not panel_blockers)
            calls.append(
                {
                    **row,
                    "batch_num": batch_num,
                    "plan": p,
                    "config": cfg,
                    "batch_eligible": batch_eligible,
                    "batch_blockers": b_blockers,
                    "batch_warnings": b_warnings,
                    "effective_blockers": effective_blockers,
                    "can_send": can_send,
                }
            )

        usage = db.rows("""select a.*,c.kind,c.prefs,c.fingerprint,json_extract(c.packet,'$.estimated') estimate,
        (select count(*) from plan_attempts b where b.call_id=a.call_id and b.id<a.id) retry
        from plan_attempts a join plan_calls c on c.id=a.call_id order by a.id desc limit 50""")
        paused_count = sum(
            1 for r in calls if r["state"] == "Paused" and r["batch_eligible"]
        )
        eligible_count = sum(1 for r in calls if r["batch_eligible"])
        return {
            "settings_hash": planner.digest(dump(prefs)),
            "once": uuid4().hex,
            "direct": prefs,
            "account": ref,
            "registrations": {k: r["label"] for k, r in v.accounts.items()},
            "connected": connected,
            "persistent": v.persistent,
            "welcome": connected and not v.welcomed,
            "auth_notice": (self.auth.message + " " + v.message).strip(),
            "authorizing": bool(self.auth.pending),
            "catalogue": self.auth.models,
            "astra": chatgpt.ASTRA,
            "efforts": chatgpt.EFFORTS,
            "available": auth_issue is None,
            "auth_blocker": auth_issue,
            "panel_blockers": panel_blockers,
            "session_budget": sess,
            "eligible_count": eligible_count,
            "paused_count": paused_count,
            "chapter_warnings": warn_n,
            "chapter_critical": crit_n,
            "ai_busy": bool(ai_busy),
            "plan_calls": calls,
            "unsettled": unsettled,
            "plan_busy": plan_busy,
            "plan_usage": usage,
            "provider": selected(db),
            "provider_choices": PROVIDERS,
            "previous_smokes": db.rows(
                "select detail from ai_history where state='Live smoke verified'"
            ),
        }

    def enqueue(self, db, f, cid, smoke):
        require(not self.auth.pending, "Finish or cancel sign-in first.")
        require(f.get("consent"), "Confirm the selected transfer.")
        ref = self.auth.vault.selected
        prefs = batching.settings(db)
        require(
            ref
            and f.get("account") == ref
            and f.get("settings") == planner.digest(dump(prefs)),
            "Account or settings changed. Refresh.",
        )
        require(
            any(m["slug"] == chatgpt.ASTRA for m in self.auth.models),
            "Refresh available models first.",
        )
        batch = uuid4().hex
        if smoke:
            require(
                not db.rows(
                    "select id from plan_calls where kind='Smoke' and state='Ambiguous' and account=?",
                    ref,
                ),
                "Check interrupted smoke test usage first.",
            )
            fp = planner.digest("smoke" + ref + f["once"])
            require(
                not db.rows("select id from plan_calls where fingerprint=?", fp),
                "Smoke test already submitted.",
            )
            db.add(
                "plan_calls",
                chapter="",
                account=ref,
                fingerprint=fp,
                prefs=dump(prefs),
                packet="{}",
                kind="Smoke",
                state="Queued",
                batch=batch,
            )
        else:
            keys = [int(k[4:]) for k in f if k.startswith("run_")]
            sess = session_state(db, prefs)
            require(
                sess["remaining"] > 0,
                "Local session request budget exhausted. Start a new generation session to continue.",
            )
            require(
                0 < len(keys) <= sess["remaining"],
                f"Select between 1 and {sess['remaining']} request(s) for the remaining local session budget.",
            )
            _, _, crit_n, _ = eligibility.open_exception_sets(db, chapter_id=cid)
            require(not crit_n, "Resolve critical source exceptions first.")
            seen = set()
            ambiguous = set()
            for pending in db.rows(
                "select packet from plan_calls where state='Ambiguous' and chapter=?",
                cid,
            ):
                ambiguous.update(json.loads(pending["packet"])["keys"])
            for key in keys:
                call = db.get("plan_calls", key)
                p = json.loads(call["packet"])
                require(
                    call["kind"] == "Lesson"
                    and call["chapter"] == cid
                    and call["account"] == ref
                    and call["state"] in READY
                    and call["fingerprint"] == f[f"run_{key}"]
                    and json.loads(call["prefs"]) == prefs
                    and not p["over"],
                    "Refresh plan. Request stale, completed or over budget.",
                )
                require(
                    not ambiguous.intersection(p["keys"]),
                    "Reconcile earlier interrupted requests first.",
                )
                sections_for(db, call)
                if p.get("parent"):
                    partials.check_limit(db, p["parent"], p["keys"][0])
                for task in p["keys"]:
                    require(
                        task not in seen
                        and not db.rows(
                            "select id from ai_units where task=? and mode=? and state='Candidate' and base=(select version from tasks where id=?)",
                            task,
                            p["mode"],
                            task,
                        ),
                        "Duplicate or pending candidate. Review it first.",
                    )
                    seen.add(task)
                db.update_row("plan_calls", key, state="Queued", batch=batch, detail="")
            sess_data = _load_session(db) or {
                "id": uuid4().hex,
                "started": eligibility.utc_now(),
                "after_attempt": _max_attempt_id(db),
                "batches": [],
            }
            sess_data["batches"].append(batch)
            eligibility.set_pref(db, "direct_session", dump(sess_data))
        self.continuation_limit = (
            0
            if smoke or not f.get("allow_continue")
            else int(f.get("continuations", "2"))
        )
        require(
            0 <= self.continuation_limit <= 2, "Maximum two continuations per section."
        )
        self.stop = threading.Event()
        ai_queue.executor.submit(self.run, batch, self.stop)

    def action(self, op, f):
        cid = f.get("chapter", "")
        ref = f.get("ref", "")
        url = "/ai?" + urlencode({"cid": cid})
        with self.store.transaction(True) as db:
            if op in ("plan_pause", "plan_cancel"):
                cancel = op == "plan_cancel"
                for run in db.rows(
                    "select batch from plan_calls where state='Running'"
                ):
                    eligibility.set_pref(db, "halt_" + run["batch"], "1")
                db.execute(
                    "update plan_calls set state=? where state='Queued'",
                    ("Cancelled" if cancel else "Paused",),
                )
                if cancel:
                    self.stop.set()
                return url + "#chapter-generation"
            require(
                not active(db)
                and not db.rows(
                    "select id from ai_units where state in ('Queued','Running')"
                ),
                "Pause or finish the current run first.",
            )
            if op == "plan_provider":
                require(f["provider"] in PROVIDERS, "Unknown provider")
                eligibility.set_pref(db, "generation_provider", f["provider"])
                return url
            require(selected(db) == chatgpt.PROVIDER, "Select ChatGPT first.")
            if op == "plan_config":
                batching.configure(db, f)
            elif op == "plan_continue":
                key = int(f["task"])
                require(db.get("tasks", key)["chapter"] == cid, "Wrong chapter.")
                next_id = continuation(
                    db,
                    int(f["attempt"]),
                    key,
                    self.auth.vault.selected,
                    idea=f.get("idea", "").strip(),
                )
                eligibility.set_pref(db, "plan_view_" + cid, dump([next_id]))
                return url + "#chapter-generation"
            elif op == "plan_preview":
                preview(db, cid, self.auth.vault.selected, int(f.get("one") or 0))
                return url + "#chapter-generation"
            elif op == "plan_new_session":
                start_new_session(db)
                return url + "#chapter-generation"
            elif op in ("plan_send", "plan_smoke"):
                self.enqueue(db, f, cid, op == "plan_smoke")
                return url + "#chapter-generation" if op == "plan_send" else url
            elif op == "plan_reconcile":
                call = db.get("plan_calls", int(f["key"]))
                require(
                    call["state"] == "Ambiguous"
                    and f.get("checked")
                    and call["account"] == self.auth.vault.selected,
                    "Check usage before retrying.",
                )
                db.update_row(
                    "plan_calls",
                    call["id"],
                    state="Paused",
                    detail="Reviewed by owner. Requires new consent.",
                )
                db.execute("update production_attempts set state='Reconciled' where request=? and state='Ambiguous'", (call["id"],))
            elif op == "plan_welcome":
                self.auth.vault.welcomed = True
                self.auth.vault.save()
            elif op not in (
                "plan_connect",
                "plan_disconnect",
                "plan_refresh",
                "plan_abort",
            ):
                raise ValueError("Unknown plan action")
        if op == "plan_connect":
            self.auth.begin(ref)
        elif op == "plan_disconnect":
            self.auth.disconnect(ref)
        elif op == "plan_refresh":
            self.provider.discover()
        elif op == "plan_abort":
            self.auth.cancel()
        return url

    def run(self, batch, stop, *, before_submit=None):
        while True:
            with self.store.transaction(True) as db:
                jobs = db.rows(
                    "select * from plan_calls where state='Queued' and batch=? order by id",
                    batch,
                )
                if not jobs:
                    return
                call = jobs[0]
                key = call["id"]
                db.update_row("plan_calls", key, state="Running")
                aid = db.add("plan_attempts", call_id=key, state="Running")
                db.add("responses", id=aid, state="Receiving")
            start = time.monotonic()
            usage = {}
            submitted = False
            try:
                cfg = json.loads(call["prefs"])
                p = json.loads(call["packet"])
                smoke = call["kind"] == "Smoke"
                images = {}
                if not smoke:
                    with self.store.transaction() as db:
                        sections = sections_for(db, call)
                        for name, d in p["images"].items():
                            raw = lesson.asset(db, d, cfg["images"] == "efficient")
                            require(
                                hashlib.sha256(raw).hexdigest() == d["sha"],
                                "Evidence changed.",
                            )
                            images[name] = raw
                        require(
                            sum(map(len, images.values())) <= 30 * 1024 * 1024,
                            "Visual request too large.",
                        )
                opts = {
                    "model": cfg["model"],
                    "effort": cfg["effort"],
                    "images": images,
                    "instructions": "Return the requested integer in JSON."
                    if smoke
                    else p["instructions"],
                    "prompt": chatgpt.SMOKE if smoke else p["prompt"],
                    "schema": chatgpt.SMOKE_SCHEMA
                    if smoke
                    else academic.request_schema(sections, p["language"])
                    if cfg["format"] == "native"
                    else None,
                }
                opts["capture"] = lambda raw, aid=aid: responses.capture(
                    self.store, aid, raw
                )
                if before_submit:
                    before_submit(aid, call)
                submitted = True
                text, usage = self.provider.submit(call["account"], opts, stop)
                submitted = False
                with self.store.transaction(True) as db:
                    db.update_row(
                        "responses",
                        aid,
                        state="Received",
                        raw=text,
                        terminal="response.completed",
                        verified=1,
                    )
                    db.update_row(
                        "plan_attempts",
                        aid,
                        usage=dump(usage),
                        duration=round(time.monotonic() - start, 2),
                    )
                with self.store.transaction(True) as db:
                    db.update_row("responses", aid, state="Parsing")
                with self.store.transaction(True) as db:
                    if smoke:
                        db.update_row("responses", aid, state="Received")
                        require(
                            json.loads(text) == {"answer": 5},
                            "Unexpected smoke result.",
                        )
                        state, detail = "Completed", "2 plus 3 verified."
                    else:
                        state, detail = adopt(
                            db, call, sections_for(db, call), text, aid
                        )
            except chatgpt.Issue as exc:
                state, detail, usage = exc.state, str(exc), exc.usage
            except ValueError:
                state, detail = (
                    "Ambiguous" if submitted else "Failed",
                    "Check connection, current evidence, account and response structure.",
                )
            except Exception:  # noqa: BLE001 - never propagate raw responses or credential errors
                state, detail = (
                    "Ambiguous" if submitted else "Failed",
                    "Processing interrupted. Check usage and evidence.",
                )
            with self.store.transaction(True) as db:
                db.update_row("plan_calls", key, state=state, detail=detail)
                if state != "Completed" and db.get("responses", aid)["state"] in (
                    "Receiving",
                    "Received",
                    "Parsing",
                ):
                    responses.interrupted(db, aid, detail)
                    usage = usage or json.loads(db.get("plan_attempts", aid)["usage"])
                db.update_row(
                    "plan_attempts",
                    aid,
                    state=state,
                    detail=detail,
                    duration=round(time.monotonic() - start, 2),
                    usage=dump(usage),
                )
                if (
                    not before_submit
                    and state == "Partial"
                    and not stop.is_set()
                    and getattr(self, "continuation_limit", 0)
                    and db.get("responses", aid)["verified"]
                    and not preference(db, "halt_" + batch, "")
                ):
                    pending = db.rows(
                        "select task from lesson_parts where attempt=? and state='Partial draft'",
                        aid,
                    )
                    if (
                        pending
                        and cfg == batching.settings(db)
                        and self.auth.vault.selected == call["account"]
                    ):
                        queued = False
                        for item in pending:
                            if not session_state(db, cfg)["remaining"]:
                                break
                            try:
                                follow = continuation(
                                    db,
                                    aid,
                                    item["task"],
                                    call["account"],
                                    self.continuation_limit,
                                )
                            except ValueError:
                                break
                            if db.get("plan_calls", follow)["state"] != "Prepared":
                                break
                            db.update_row(
                                "plan_calls", follow, state="Queued", batch=batch
                            )
                            queued = True
                        if queued:
                            continue
                if state != "Completed" or stop.is_set():
                    db.execute(
                        "update plan_calls set state='Paused' where state='Queued' and batch=?",
                        (batch,),
                    )
                    return


def preview_image(db, key, name):
    packet = json.loads(db.get("plan_calls", key)["packet"])
    desc = packet.get("images", {}).get(name)
    if not desc:
        return b""
    raw = lesson.asset(db, desc, desc["efficient"])
    return raw if hashlib.sha256(raw).hexdigest() == desc["sha"] else b""
