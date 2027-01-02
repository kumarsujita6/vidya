import json

from .. import chatgpt, compile_lesson, eligibility, pipeline, plan_queue, planner
from ..database import dump, require
from . import preparation, sources, state
from .models import digest


def existing(db, cid, plan):
    tasks = [
        t
        for t in pipeline.active(db, cid)
        if not plan.section or t["id"] == plan.section
    ]
    if plan.section:
        require(tasks, "Choose an active section of this chapter.")
    candidates = {
        r["task"]
        for r in db.rows(
            """select u.task from ai_units u join tasks t on t.id=u.task where t.chapter=? and t.version=u.base and u.state='Candidate'""",
            cid,
        )
    }
    parts = {
        r["task"]: r
        for r in db.rows(
            """select l.task,l.attempt,l.state,l.missing,l.parent from lesson_parts l join tasks t on t.id=l.task where t.chapter=? and t.version=0 order by l.attempt""",
            cid,
        )
    }
    partial = [
        parts[t["id"]]
        for t in tasks
        if t["id"] in parts
        and t["id"] not in candidates
        and parts[t["id"]]["state"] == "Partial draft"
    ]
    return tasks, candidates, partial


def packets(db, cid, plan, ref):
    plan = plan.stage_plan("Generate")
    cfg = plan.settings()
    tasks, _candidates, parts = existing(db, cid, plan)
    if plan.task == "Translate":
        require(
            tasks
            and all(
                t["version"]
                and t["academic"]
                and not t["stale"]
                and all("en" in b["content"] for b in pipeline.latest(db, t))
                and set(json.loads(t["sources"]))
                <= {sid for b in pipeline.latest(db, t) for sid in b["sourceIds"]}
                for t in tasks
            ),
            "Complete and academically review English sections before translation.",
        )
    result = (
        []
        if plan.task == "Continue"
        else plan_queue.preview(db, cid, ref, plan.section, snapshot=cfg)
    )
    problems = []
    if (
        plan.task in ("Lesson", "Continue")
        and cfg["profile"]["resource"] == "Core lesson"
    ):
        for part in parts:
            try:
                if part["parent"]:
                    prev = db.one(
                        "select missing from lesson_parts where attempt=? and task=?",
                        part["parent"],
                        part["task"],
                    )
                    require(
                        set(json.loads(part["missing"]))
                        < set(json.loads(prev["missing"])),
                        "Continuation did not reduce missing evidence.",
                    )
                result.append(
                    plan_queue.continuation(
                        db,
                        part["attempt"],
                        part["task"],
                        ref,
                        plan.budget.continuations,
                        snapshot=cfg,
                    )
                )
            except ValueError as e:
                problems.append(str(e))
    return result, problems


def evidence(db, cid):
    return digest(
        db.rows(
            "select id,revision,kind,original,corrected,linked,section,merged,seq from items where page in (select id from pages where chapter=?) order by id",
            cid,
        )
    )


def summary(db, c, plan, ref):
    cid = c["id"]
    book = db.get("books", c["book"])
    docs = sources.documents(db, cid)
    cat = sources.catalogue_row(db, cid)
    r = eligibility.compute_chapter_readiness(db, cid, False)
    tasks, candidates, parts = existing(db, cid, plan)
    counts = {
        "reused": sum(bool(t["version"] or t["id"] in candidates) for t in tasks),
        "partial": len(parts),
        "missing_ids": sum(len(json.loads(p["missing"])) for p in parts),
    }
    estimates = []
    issue = ""
    if plan.task == "Translate" and not tasks:
        issue = "Prepare and review the English lesson before translation."
    elif not docs and not cat:
        issue = "Assign chapter pages in Inspector."
    elif r["critical_exceptions"]:
        issue = "Resolve critical evidence."
    elif plan.external and tasks:
        try:
            preparation.check(db, cid)
            planned, problems = packets(db, cid, plan, ref)
            issue = " ".join(problems)
            estimates = [
                {
                    "input": p["estimated"],
                    "output": p["depth"],
                    "images": len(p["images"]),
                    "keys": p["keys"],
                    "continuation": bool(p.get("parent")),
                    "fingerprint": p["fingerprint"],
                }
                for p in planned
            ]
        except ValueError as e:
            issue = str(e)[:250]
    return dict(
        chapter=cid,
        title=c["en"] or c["odia"],
        number=c["number"],
        book=c["book"],
        edition={
            k: book[k]
            for k in (
                "title",
                "curriculum",
                "grade",
                "subject",
                "year",
                "edition",
                "language",
                "reference",
            )
        },
        docs=docs,
        pinned=cat["sha256"] if cat and cat["status"] == "Downloaded" else "",
        url=cat["url"] if cat else "",
        mode=r["mode"],
        approved=c["approved"],
        pages=r["total_pages"],
        processed=r["pages_processed"],
        provisional=not tasks or not docs,
        source=evidence(db, cid) if tasks else "",
        ranges=db.rows(
            "select doc,num from pages where chapter=? order by doc,num", cid
        ),
        task_scope=[t["id"] for t in tasks],
        versions={str(t["id"]): t["version"] for t in tasks},
        outstanding=[
            {"task": p["task"], "sources": json.loads(p["missing"])} for p in parts
        ],
        estimates=estimates,
        issue=issue,
        **counts,
    )


def create(db, plan, ref, now):
    rows = []
    if plan.chapters:
        selected = set(plan.chapters)
        valid = {
            row["id"]
            for book in set(plan.books)
            for row in db.rows("select id from chapters where book=?", book)
        }
        require(selected <= valid, "A selected chapter no longer belongs to these books. Check your selection.")
    for book in sorted(set(plan.books)):
        chapters = db.rows(
            "select * from chapters where book=? order by number,id", book
        )
        require(chapters, "Register catalogue chapters or assign local PDFs first.")
        for c in chapters:
            cid = c["id"]
            if plan.chapters and cid not in plan.chapters:
                continue
            if plan.scope == "Failed" and not db.rows(
                "select 1 from production_work where chapter=? and state='Blocked'", cid
            ):
                continue
            if plan.scope == "Changed" and not db.rows(
                "select 1 from tasks where chapter=? and stale=1 union select 1 from production_changes where current=? and status not in ('UNCHANGED','PRINT_METADATA_ONLY')",
                cid,
                cid,
            ):
                continue
            row = summary(db, c, plan, ref)
            if plan.scope == "Missing" and (
                row["approved"]
                or (
                    not row["provisional"]
                    and not row["estimates"]
                    and not row["issue"]
                    and not row["partial"]
                )
            ):
                continue
            rows.append(row)
    require(rows, "No matching chapter work. Check the scope.")
    cfg = plan.settings()
    config = {
        "plan": plan.model_dump(mode="json"),
        "account": ref,
        "provider": chatgpt.PROVIDER,
        "settings": cfg,
        "compiler": compile_lesson.VERSION,
        "translation_brief": digest(planner.template(db, planner.MODES[4]))
        if plan.task == "English then Odia"
        else None,
        "brief": digest(planner.template(db, planner.brief_name(cfg))),
    }
    fp = digest([config, rows])
    match = db.rows(
        "select id from production_jobs where fingerprint=? and state not in ('Cancelled','Completed','Attention')",
        fp,
    )
    if match and db.rows(
        "select id from production_grants where job=? and expires<=? and revoked is null",
        match[0]["id"],
        now,
    ):
        prior = db.get("production_jobs", match[0]["id"])
        if prior["state"] not in ("Running", "Pausing", "Cancelling"):
            db.execute(
                "update production_grants set revoked=? where job=?", (now, prior["id"])
            )
            state.move(
                db,
                prior["id"],
                "Cancelled",
                "Expired grant superseded by new preview",
                now,
                "preview",
            )
            match = []
    if match:
        job = match[0]["id"]
        state.event(
            db, job, "Preview", "Reused", "Duplicate preview avoided", now, "preview"
        )
        return job
    job = db.add(
        "production_jobs",
        name=plan.name,
        config=dump(config),
        fingerprint=fp,
        state="Draft",
        created=now,
        updated=now,
        priority=plan.priority,
    )
    for r in rows:
        db.add(
            "production_work",
            job=job,
            book=r["book"],
            chapter=r["chapter"],
            snapshot=dump(r),
            stage={"Validate": "Validate", "Export": "Export"}.get(
                plan.task, "Acquire"
            ),
        )
    state.event(db, job, None, "Draft", "Plan saved locally", now, "preview")
    return job
