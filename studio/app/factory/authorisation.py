import json

from .. import chatgpt, compile_lesson, plan_queue, planner
from ..database import require
from . import planning, preparation, scheduler, sources, state
from .models import digest
from .worker import config


def scope(db, j):
    snapshots = [
        json.loads(r["snapshot"])
        for r in db.rows(
            "select snapshot from production_work where job=? order by id", j["id"]
        )
    ]
    require(
        digest([json.loads(j["config"]), snapshots]) == j["fingerprint"],
        "Plan changed. Preview again.",
    )
    return digest([j["id"], j["fingerprint"]])


def account(db, worker, j):
    cfg = json.loads(j["config"])
    require(
        plan_queue.selected(db) == cfg["provider"] == chatgpt.PROVIDER,
        "Select Direct ChatGPT in AI Workspace.",
    )
    issue = worker.sessions.auth_blocker()
    require(not issue, issue["reason"] if issue else "")
    require(
        worker.sessions.auth.vault.selected == cfg["account"],
        "Account changed. Preview and authorise again.",
    )


def grant(db, j, now):
    record = db.one(
        "select * from production_grants where job=? and revoked is null", j["id"]
    )
    require(
        record["expires"] > now and record["scope"] == scope(db, j),
        "Authorisation expired or changed. Create a new plan.",
    )
    return record


def guard(db, worker, w, plan, now):
    j = db.get("production_jobs", w["job"])
    require(
        j["state"] == "Running" and not scheduler.due(plan.schedule, now),
        "Outside authorised execution window.",
    )
    account(db, worker, j)
    cfg = json.loads(j["config"])
    require(
        cfg["settings"] == plan.settings()
        and cfg["compiler"] == compile_lesson.VERSION
        and cfg["brief"]
        == digest(planner.template(db, planner.brief_name(cfg["settings"]))),
        "Generation contract changed. Re-plan.",
    )
    if w["stage"] == "Translate":
        require(
            plan.task == "English then Odia"
            and cfg["translation_brief"]
            == digest(planner.template(db, planner.MODES[4])),
            "Translation scope changed. Preview again.",
        )
    cid = w["chapter"]
    snap = json.loads(w["snapshot"])
    require(snap["chapter"] == cid and snap["book"] == w["book"], "Scope mismatch.")
    book = db.get("books", w["book"])
    require(
        all(book[k] == v for k, v in snap["edition"].items())
        and db.get("chapters", cid)["book"] == w["book"],
        "Edition changed. Re-plan.",
    )
    ready = preparation.check(db, cid)
    require(ready["mode"] == snap["mode"], "Processing mode changed. Re-plan.")
    docs = sources.documents(db, cid)
    ranges = db.rows("select doc,num from pages where chapter=? order by doc,num", cid)
    if snap["docs"]:
        require(
            snap["docs"] == docs and snap["ranges"] == ranges,
            "PDF or page range changed. Re-plan.",
        )
    else:
        cat = sources.catalogue_row(db, cid)
        require(
            len(docs) == 1
            and cat
            and cat["url"] == snap["url"]
            and cat["local_doc"] == docs[0]["id"]
            and snap["pinned"] == docs[0]["digest"]
            and len(ranges) == docs[0]["pages"],
            "New PDF acquired. Preview verified evidence before transmission.",
        )
    if snap["task_scope"]:
        tasks, _, _ = planning.existing(db, cid, plan)
        require(
            [t["id"] for t in tasks] == snap["task_scope"],
            "Section scope changed. Re-plan.",
        )
        if plan.task in (
            "Translate",
            "Repair",
            "Practice",
            "Revision",
            "Teacher resources",
            "Academic audit",
        ):
            require(
                all(snap["versions"][str(t["id"])] == t["version"] for t in tasks),
                "Applied revision changed. Preview again.",
            )
    source = snap["source"] or json.loads(
        db.get("production_work", w["id"])["result"]
    ).get("source")
    require(source == planning.evidence(db, cid), "Academic evidence changed. Re-plan.")
    return grant(db, j, now)


def control(db, worker, job, op, *, confirm=False, token="", work=0, cap=0):
    now = worker.now()
    j = db.get("production_jobs", job)
    plan = config(j)
    current = j["state"]
    if op == "start":
        require(
            current == "Draft" and confirm is True and token == j["fingerprint"],
            "Review the saved plan and confirm its scope.",
        )
        if plan.external:
            account(db, worker, j)
            for row in db.rows("select snapshot from production_work where job=?", job):
                snap = json.loads(row["snapshot"])
                if snap["source"]:
                    require(
                        snap["source"] == planning.evidence(db, snap["chapter"]),
                        "Evidence changed since preview. Create a fresh plan.",
                    )
        scheduler.local(now, plan.schedule.zone)
        wake = scheduler.due(plan.schedule, now)
        require(
            not plan.external or wake < now + plan.hours * 3600,
            "Schedule starts after expiry. Extend the authorisation or choose an earlier start.",
        )
        db.add(
            "production_grants",
            job=job,
            issued=now,
            expires=now + plan.hours * 3600,
            scope=scope(db, j),
            cap=plan.budget.requests,
        )
        state.move(
            db,
            job,
            "Scheduled" if wake else "Queued",
            "Authorised bounded job",
            now,
            op,
            wake=wake,
        )
    elif op == "reduce":
        g = grant(db, j, now)
        require(0 < cap < g["cap"], "Only a smaller cap is allowed.")
        db.update_row("production_grants", g["id"], cap=cap)
        state.event(db, job, current, current, f"Reduced cap to {cap}", now, op)
    elif op in ("cancel", "revoke"):
        db.execute(
            "update production_grants set revoked=? where job=? and revoked is null",
            (now, job),
        )
        state.move(
            db,
            job,
            "Cancelling" if current in ("Running", "Pausing") else "Cancelled",
            "No further sends. A request may already have been transmitted."
            if plan.external and j["started"]
            else "Production stopped.",
            now,
            op,
        )
        if worker.current == job:
            worker.stop.set()
    elif op == "pause":
        require(current in state.ACTIVE, "Job is not running.")
        state.move(
            db,
            job,
            "Pausing" if current == "Running" else "Paused",
            "Pause after the current step.",
            now,
            op,
        )
    elif op in ("resume", "retry"):
        require(current in state.WAIT, "Check the job state.")
        grant(db, j, now)
        if op == "retry":
            item = db.get("production_work", work)
            require(
                item["job"] == job and item["state"] == "Blocked",
                "Choose a blocked chapter. Reconcile unknown sends separately.",
            )
            state.checkpoint(
                db, work, "Pending", "Retry requested", now, retries=0, wake=0
            )
        else:
            require(
                db.rows(
                    "select id from production_work where job=? and state='Pending'",
                    job,
                ),
                "Retry an affected chapter first.",
            )
        state.move(
            db,
            job,
            "Queued",
            "Teacher requested continuation",
            now,
            op,
            wake=0,
            failures=0,
            run_seconds=0,
        )
    else:
        raise ValueError("Unknown factory action.")
