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
    chatgpt,
    eligibility,
    pipeline,
    planner,
)
from . import compile_lesson as lesson
from .database import dump, require
from .processing import preference

READY = ("Prepared", "Paused", "Cancelled", "Rate limited", "Failed", "Incomplete")
PROVIDERS = {chatgpt.PROVIDER: "ChatGPT", "codex": "Codex CLI", "manual": "Manual only"}


def selected(db):
    return preference(db, "generation_provider", chatgpt.PROVIDER)


def active(db):
    return db.rows(
        "select id,state from plan_calls where state in ('Queued','Running')"
    )


def recover(db):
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


def preview(db, cid, ref, one=0):
    prefs = batching.settings(db)
    sections = []
    pending = set()
    for u in db.rows(
        "select u.task from ai_units u join tasks t on t.id=u.task where t.chapter=? and t.version=u.base and u.state='Candidate' and u.mode=?",
        cid,
        prefs["mode"],
    ):
        pending.add(u["task"])
    tasks = pipeline.active(db, cid)
    for t in tasks:
        if one and t["id"] != one:
            continue
        if t["id"] in pending or t["stale"]:
            continue
        if t["version"] and prefs["mode"] not in (
            "Conceptual Odia Translation",
            "Academic Verification",
            "Missing Content Repair",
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
    check = batching.plan(db, sections, prefs, call["account"])
    require(
        len(check) == 1
        and check[0] == plan
        and check[0]["fingerprint"] == call["fingerprint"],
        "Evidence, instructions or draft changed. Preview again.",
    )
    return sections


def adopt(db, call, sections, text):
    p = json.loads(call["packet"])
    valid = academic.unpack(text, p["keys"])
    missing = []
    for s in sections:
        key = s["key"]
        if key not in valid:
            missing.append(key)
            continue
        # Never let a bad section invalidate its siblings.
        db.execute("savepoint candidate")
        try:
            data = {
                **valid[key],
                "taskId": key,
                "chapterId": call["chapter"],
                "language": p["language"],
                "sourceRevision": max(r["revision"] for r in s["rows"]),
                "promptVersion": p["version"],
            }
            mapped = {
                i
                for block in data["blocks"]
                if block["origin"] == "source"
                for i in block["sourceIds"]
            }
            expected = {r["sourceId"] for r in s["rows"]}
            if p["mode"] != "Academic Verification":
                require(mapped == expected, "Missing sources")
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
        except (ValueError, TypeError, KeyError):
            db.execute("rollback to candidate")
            missing.append(key)
        finally:
            db.execute("release candidate")
    if missing:
        if len(missing) == len(sections):
            return "Incomplete", "No complete valid sections. Check schema and sources."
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
    return "Completed", "Review candidates below."


class Sessions:
    def __init__(self, store, auth):
        self.store = store
        self.auth = auth
        self.provider = chatgpt.OpenAIChatGPTProvider(auth)
        self.stop = threading.Event()

    def context(self, db, cid):
        v = self.auth.vault
        ref = v.selected
        a = v.accounts.get(ref, {})
        calls = []
        prefs = batching.settings(db)
        for key in dict.fromkeys(json.loads(preference(db, "plan_view_" + cid, "[]"))):
            row = db.get("plan_calls", key)
            p = json.loads(row["packet"])
            cfg = json.loads(row["prefs"])
            calls.append(
                {
                    **row,
                    "plan": p,
                    "config": cfg,
                    "can_send": bool(
                        ref
                        and row["account"] == ref
                        and cfg == prefs
                        and row["state"] in READY
                        and not p["over"]
                    ),
                }
            )
        usage = db.rows("""select a.*,c.kind,c.prefs,c.fingerprint,json_extract(c.packet,'$.estimated') estimate,
        (select count(*) from plan_attempts b where b.call_id=a.call_id and b.id<a.id) retry
        from plan_attempts a join plan_calls c on c.id=a.call_id order by a.id desc limit 50""")
        connected = self.auth.enabled(a)
        return {
            "settings_hash": planner.digest(dump(prefs)),
            "once": uuid4().hex,
            "direct": prefs,
            "account": ref,
            "registrations": {k: r["label"] for k, r in v.accounts.items()},
            "connected": connected,
            "persistent": v.persistent,
            "welcome": connected and not v.welcomed,
            "auth_notice": self.auth.message + " " + v.message,
            "authorizing": bool(self.auth.pending),
            "catalogue": self.auth.models,
            "astra": chatgpt.ASTRA,
            "efforts": chatgpt.EFFORTS,
            "available": connected
            and any(m["slug"] == chatgpt.ASTRA for m in self.auth.models),
            "plan_calls": calls,
            "unsettled": db.rows(
                "select id from plan_calls where state='Ambiguous' and account=? and chapter in (?, '')",
                ref,
                cid,
            ),
            "plan_busy": active(db),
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
            require(
                0 < len(keys) <= int(prefs["limit"]),
                "Select requests within the session maximum.",
            )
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
        self.stop = threading.Event()
        ai_queue.executor.submit(self.run, batch, self.stop)

    def action(self, op, f):
        cid = f.get("chapter", "")
        ref = f.get("ref", "")
        url = "/ai?" + urlencode({"cid": cid})
        with self.store.transaction(True) as db:
            if op in ("plan_pause", "plan_cancel"):
                cancel = op == "plan_cancel"
                db.execute(
                    "update plan_calls set state=? where state='Queued'",
                    ("Cancelled" if cancel else "Paused",),
                )
                if cancel:
                    self.stop.set()
                return url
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
            elif op == "plan_preview":
                preview(db, cid, self.auth.vault.selected, int(f.get("one") or 0))
            elif op in ("plan_send", "plan_smoke"):
                self.enqueue(db, f, cid, op == "plan_smoke")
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

    def run(self, batch, stop):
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
                        sections_for(db, call)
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
                    else academic.SCHEMA
                    if cfg["format"] == "native"
                    else None,
                }
                submitted = True
                text, usage = self.provider.submit(call["account"], opts, stop)
                submitted = False
                with self.store.transaction(True) as db:
                    if smoke:
                        require(
                            json.loads(text) == {"answer": 5},
                            "Unexpected smoke result.",
                        )
                        state, detail = "Completed", "2 plus 3 verified."
                    else:
                        state, detail = adopt(db, call, sections_for(db, call), text)
            except chatgpt.Issue as exc:
                state, detail, usage = exc.state, str(exc), exc.usage
            except ValueError:
                state, detail = (
                    "Failed",
                    "Check connection, current evidence, account and response structure.",
                )
            except Exception:  # noqa: BLE001 - never propagate raw responses or credential errors
                state, detail = (
                    "Ambiguous" if submitted else "Failed",
                    "Processing interrupted. Check usage and evidence.",
                )
            with self.store.transaction(True) as db:
                db.update_row("plan_calls", key, state=state, detail=detail)
                db.update_row(
                    "plan_attempts",
                    aid,
                    state=state,
                    detail=detail,
                    duration=round(time.monotonic() - start, 2),
                    usage=dump(usage),
                )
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
