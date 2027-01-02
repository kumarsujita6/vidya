from .. import ai_queue, packages, plan_queue, profiles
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
    from . import publication, quality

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
            if plan.external:
                with store.transaction(True) as db:
                    if db.rows(
                        "select t.id from tasks t where t.chapter=? and not t.archived and not exists (select 1 from evidence_packages p where p.task_id=t.id)",
                        cid,
                    ):
                        packages.build_chapter_packages(db, cid)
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
        case "Generate" | "Translate":
            return generate(worker, w, plan)
        case "Validate":
            with store.transaction() as db:
                report = quality.chapter(db, cid)
                if (
                    plan.external
                    and not plan.section
                    and plan.task in ("Lesson", "English then Odia")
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
    stage = w["stage"]
    operation = plan.stage_plan(stage)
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
            return Step(stage, str(exc), wait="Authentication")
        grant = authorisation.guard(db, worker, w, plan, now)
        ref = worker.sessions.auth.vault.selected
        packets, issues = planning.packets(db, cid, operation, ref)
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
            if plan.task == "English then Odia" and stage == "Generate":
                return Step(
                    "Translate", "Review the English draft before Odia production."
                )
            return Step("Validate", "No more eligible requests. Checking coverage.")
        if plan_queue.active(db) or db.rows(
            "select id from ai_units where state in ('Running','Queued')"
        ):
            return Step(stage, "Another generation session is active.", wake=now + 15)
        reason = budgets.exhausted(db, w, plan, worker, grant)
        if reason:
            return Step(stage, reason, wait="Quota")
        p = todo[0]
        # Rebuilding a request may pick up changed glossary entries, context,
        # image associations or applied text even when the item rows match.
        import json

        snapshot = json.loads(w["snapshot"])
        if snapshot["task_scope"] and stage != "Translate" and not p.get("parent"):
            require(
                any(e["fingerprint"] == p["fingerprint"] for e in snapshot["estimates"]),
                "Planned evidence or teaching scope changed. Preview again.",
            )
        key, batch = dispatch.queue(db, w, ref, operation.settings(), p)
        execution = budgets.reserve(db, w, operation, worker, grant, key, p)
    status, call, aid = dispatch.run(worker, w, plan, key, batch, execution)
    failures = j["failures"] + 1
    if status == "Ambiguous":
        return Step(
            stage,
            "Reconcile possible submission in AI Workspace. Recover locally first.",
            "Ambiguous",
            failures=failures,
        )
    if status == "Not sent":
        retry = (
            plan.schedule.resume
            and w["retries"] < 2
            and failures < plan.budget.failures
        )
        return Step(
            stage,
            "Network unavailable before submission.",
            wait="Scheduled" if retry else "Network",
            wake=worker.now() + scheduler.backoff(w["retries"]) if retry else 0,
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
                stage,
                "Rate limited. Waiting for provider retry time.",
                wait="Scheduled",
                wake=wake,
                failures=failures,
            )
        return Step(
            stage,
            "Provider limit. Check usage before resuming.",
            wait="Quota",
            failures=failures,
        )
    if status == "Authentication":
        return Step(
            stage,
            "Sign in to the same account and refresh models.",
            wait="Authentication",
            failures=failures,
        )
    if status not in ("Completed", "Incomplete", "Partial"):
        return Step(
            stage,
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
                stage, "Review malformed output in Generated Content.", "Blocked"
            )
        if (
            operation.task in ("Lesson", "Continue")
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
                    stage,
                    "Partial response retained. Review missing sections.",
                    "Blocked",
                )
    return Step(
        stage,
        "Partial response saved"
        if status == "Partial"
        else "Validated request saved for teacher review",
        failures=0,
    )
