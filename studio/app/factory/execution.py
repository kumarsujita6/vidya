import json
from .. import ai_queue, plan_queue, profiles
from ..database import require
from . import (
    authorisation,
    budgets,
    dispatch,
    planning,
    preparation,
    scheduler,
    sources,
    state,
)
from .worker import Step


def execute(worker, w, plan):
    from . import quality, publication

    store = worker.store
    cid = w["chapter"]
    match w["stage"]:
        case "Acquire":
            sources.acquire(store, w)
            return Step("Extract", "Verified local PDF")
        case "Extract":
            preparation.extract(store, cid)
            return Step("Prepare", "Page processing finished")
        case "Prepare":
            ready = preparation.prepare(store, cid)
            return Step(
                "Plan",
                "Chapter prepared",
                "Done" if plan.task == "Prepare" else "Pending",
                ready,
            )
        case "Plan":
            with store.transaction() as db:
                preparation.check(db, cid)
                return Step(
                    "Generate",
                    "Evidence ready",
                    result={"source": planning.evidence(db, cid)},
                )
        case "Generate":
            return generate(worker, w, plan)
        case "Validate":
            with store.transaction() as db:
                report = quality.chapter(db, cid)
                if (
                    plan.external
                    and not plan.section
                    and plan.task == "Lesson"
                    and profiles.resource(plan.settings()) == "Core lesson"
                ):
                    require(
                        report["complete"],
                        "Incomplete draft. Compare source coverage and review candidates.",
                    )
                return Step(
                    "Review",
                    report["status"],
                    "Done" if report["status"] != "Blocked" else "Blocked",
                    report,
                )
        case "Export":
            with store.transaction(True) as db:
                return Step(
                    "Export", "Export ready", "Done", publication.build(db, cid)
                )
    raise ValueError("Unknown production stage.")


def generate(worker, w, plan):
    store = worker.store
    now = worker.now()
    cid = w["chapter"]
    with store.transaction() as db:
        docs = sources.documents(db, cid)
    for doc in docs:
        sources.verify(store.root, doc)
    with store.transaction(True) as db:
        j = db.get("production_jobs", w["job"])
        try:
            authorisation.account(db, worker, j)
        except ValueError as exc:
            return Step("Generate", str(exc), wait="Authentication")
        grant = authorisation.guard(db, worker, w, plan, now)
        ref = worker.sessions.auth.vault.selected
        packets, issues = planning.packets(db, cid, plan, ref)
        todo = [
            p
            for p in packets
            if not db.rows(
                "select id from plan_calls where fingerprint=? and state='Completed'",
                p["fingerprint"],
            )
        ]
        if not todo:
            require(not issues, " ".join(issues))
            if profiles.resource(plan.settings()) != "Core lesson":
                require(packets, "Apply a core lesson before creating resources.")
            return Step("Validate", "No more eligible requests. Checking coverage.")
        if plan_queue.active(db) or db.rows(
            "select id from ai_units where state in ('Running','Queued')"
        ):
            return Step(
                "Generate", "Another generation session is active.", wake=now + 15
            )
        reason = budgets.exhausted(db, w, plan, worker, grant)
        if reason:
            return Step("Generate", reason, wait="Quota")
        p = todo[0]
        key, batch = dispatch.queue(db, w, ref, plan.settings(), p)
        execution = budgets.reserve(db, w, plan, worker, grant, key, p)
    status, call, aid = dispatch.run(worker, w, plan, key, batch, execution)
    failures = j["failures"] + 1
    if status == "Ambiguous":
        return Step(
            "Generate",
            "Reconcile possible submission in AI Workspace. Recover locally first.",
            "Ambiguous",
            failures=failures,
        )
    if status == "Rate limited":
        seconds = scheduler.retry_after(call["detail"])
        wake = worker.now() + (seconds or 0)
        if (
            seconds
            and plan.schedule.resume
            and wake < grant["expires"]
            and failures < plan.budget.failures
        ):
            return Step(
                "Generate",
                "Rate limited. Waiting for provider retry time.",
                wait="Scheduled",
                wake=wake,
                failures=failures,
            )
        return Step(
            "Generate",
            "Provider limit. Check usage before resuming.",
            wait="Quota",
            failures=failures,
        )
    if status == "Authentication":
        return Step(
            "Generate",
            "Sign in to the same account and refresh models.",
            wait="Authentication",
            failures=failures,
        )
    if status not in ("Completed", "Incomplete", "Partial"):
        return Step(
            "Generate",
            "Check provider, evidence and request history.",
            "Blocked",
            failures=failures,
        )
    with store.transaction(True) as db:
        if status == "Incomplete" and db.get("responses", aid)["raw"]:
            plan_queue.local_check(db, aid, True)
            status = db.get("plan_calls", key)["state"]
            state.event(
                db,
                w["job"],
                "Incomplete",
                status,
                "Local recovery attempted",
                worker.now(),
                "recovery",
                w["id"],
                execution,
            )
        if status == "Incomplete":
            return Step(
                "Generate", "Review malformed output in Generated Content.", "Blocked"
            )
        if (
            plan.task in ("Lesson", "Continue")
            and not db.get("chapters", cid)["approved"]
        ):
            for u in db.rows(
                """select u.* from response_units r join ai_units u on u.id=r.unit
              where r.attempt=? and u.state='Candidate' and u.base=0""",
                aid,
            ):
                ai_queue.apply(db, u["id"], False)
        if status == "Partial":
            parts = db.rows(
                "select task from lesson_parts where attempt=? and state='Partial draft'",
                aid,
            )
            if not parts:
                return Step(
                    "Generate",
                    "Partial response retained. Review missing sections.",
                    "Blocked",
                )
    return Step(
        "Generate",
        "Partial response saved"
        if status == "Partial"
        else "Validated request saved for teacher review",
        failures=0,
    )
