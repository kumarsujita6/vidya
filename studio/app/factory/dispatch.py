import json
from uuid import uuid4

from .. import plan_queue
from ..database import require
from . import state


def queue(db, w, ref, cfg, packet):
    require(
        not plan_queue.active(db)
        and not db.rows("select id from ai_units where state in ('Running','Queued')"),
        "Another generation session is active.",
    )
    for r in db.rows(
        "select packet from plan_calls where chapter=? and state='Ambiguous'",
        w["chapter"],
    ):
        require(
            not set(json.loads(r["packet"])["keys"]).intersection(packet["keys"]),
            "Reconcile the interrupted request in AI Workspace first.",
        )
    if db.rows(
        "select id from plan_calls where fingerprint=? and state='Failed' and detail like 'ChatGPT HTTP 401 %'",
        packet["fingerprint"],
    ):
        db.execute(
            "update plan_calls set state='Paused' where fingerprint=?",
            (packet["fingerprint"],),
        )
    key = plan_queue.save_plan(db, w["chapter"], ref, cfg, packet)
    call = db.get("plan_calls", key)
    require(
        call["account"] == ref
        and call["state"] in ("Not sent", "Prepared", "Rate limited", "Paused"),
        "Existing request needs review. Open Generated Content.",
    )
    require(
        not db.rows(
            "select id from production_attempts where request=? and state not in ('Rate limited','Abandoned','Reconciled','Authentication','Not sent')",
            key,
        ),
        "Request already attempted. Inspect history.",
    )
    plan_queue.sections_for(db, call)
    batch = "factory_" + uuid4().hex
    db.update_row("plan_calls", key, state="Queued", batch=batch)
    return key, batch


def run(worker, w, plan, key, batch, execution):
    from .authorisation import guard

    store = worker.store

    def boundary(aid, call):
        with store.transaction(True) as db:
            now = worker.now()
            grant = guard(db, worker, w, plan, now)
            from .budgets import usage

            counts = usage(db, w["job"], worker.owner, now, plan.schedule.zone)
            require(
                counts["requests"] <= grant["cap"]
                and counts["daily"] <= plan.budget.daily
                and counts["session"] <= plan.budget.session,
                "Budget reduced before dispatch.",
            )
            if w["stage"] == "Translate" or plan.task == "Translate":
                from .planning import packets

                available, _ = packets(
                    db, w["chapter"], plan.stage_plan(w["stage"]), call["account"]
                )
                require(
                    any(p["fingerprint"] == call["fingerprint"] for p in available),
                    "Translation prerequisites changed.",
                )
            plan_queue.sections_for(db, call)
            require(
                not worker.stop.is_set()
                and not worker.shutdown.is_set()
                and call["id"] == key
                and db.rows(
                    "select id from production_lease where work=? and owner=? and expires>?",
                    w["id"],
                    worker.owner,
                    now,
                ),
                "Dispatch halted.",
            )
            require(
                db.execute(
                    "update production_attempts set state='Dispatching',attempt=? where id=? and state='Reserved' and request=?",
                    (aid, execution, key),
                ).rowcount
                == 1,
                "Reservation expired.",
            )
            state.event(
                db,
                w["job"],
                "Reserved",
                "Dispatching",
                "Request may be sent",
                now,
                "request",
                w["id"],
                execution,
            )

    worker.sessions.run(batch, worker.stop, before_submit=boundary)
    with store.transaction(True) as db:
        row = db.get("production_attempts", execution)
        call = db.get("plan_calls", key)
        status = call["state"] if row["attempt"] else "Abandoned"
        if status in ("Queued", "Running"):
            status = "Ambiguous"
        if status == "Failed" and call["detail"].startswith("ChatGPT HTTP 401 "):
            status = "Authentication"
        provider_id = ""
        if row["attempt"]:
            for r in db.execute(
                "select event from stream_events where attempt=? order by id limit 5",
                (row["attempt"],),
            ):
                try:
                    value = json.loads(r["event"])["response"]["id"]
                    if isinstance(value, str):
                        provider_id = value[:160]
                        break
                except (KeyError, ValueError, TypeError):
                    pass
        db.update_row(
            "production_attempts", execution, state=status, provider_id=provider_id
        )
        state.event(
            db,
            w["job"],
            row["state"],
            status,
            "See Generated Content for validation and recovery",
            worker.now(),
            "request",
            w["id"],
            execution,
        )
        return status, call, row["attempt"]
