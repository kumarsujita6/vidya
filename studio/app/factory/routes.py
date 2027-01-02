import json
import sqlite3
from contextlib import asynccontextmanager
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from .. import batching, chatgpt, plan_queue, profiles
from ..database import require
from . import (
    authorisation,
    budgets,
    library,
    planning,
    quality,
    scheduler,
    sources,
    translation,
)
from .models import PRESETS, Plan
from .worker import Worker, config, recover


@asynccontextmanager
async def lifespan(app):
    w = app.state.production
    with w.store.transaction(True) as db:
        # A prior process may still have an unexpired lease on a different job.
        # Restart consent for queued work must not depend on that lease expiring.
        recover(db, w.now())
        from .state import move

        for j in db.rows(
            "select * from production_jobs where state in ('Queued','Scheduled')"
        ):
            if not config(j).schedule.resume:
                move(db, j["id"], "Paused", "Restarted. Resume explicitly.", w.now())
    w.start()
    try:
        yield
    finally:
        await run_in_threadpool(w.close)


def details(db, worker, job):
    j = db.get("production_jobs", job)
    plan = config(j)
    work = db.rows(
        """select w.*,c.number,c.en,c.odia,c.approved,b.title,(select max(a.request) from production_attempts a where a.work=w.id) request
       from production_work w join chapters c on w.chapter=c.id join books b on b.id=w.book where job=? order by w.id""",
        job,
    )
    for w in work:
        w["snap"] = json.loads(w.pop("snapshot"))
        w["outcome"] = json.loads(w.pop("result"))
    estimates = [e for w in work for e in w["snap"]["estimates"]]
    grants = db.rows(
        "select cap,expires,revoked from production_grants where job=? order by id desc limit 1",
        job,
    )
    g = grants[0] if grants else {}
    reports = [w["outcome"] for w in work if "metrics" in w["outcome"]]
    return {
        "j": j,
        "plan": plan,
        "work": work,
        "grant": g,
        "used": budgets.usage(db, job, worker.owner, worker.now(), plan.schedule.zone),
        "estimates": estimates,
        "aggregate": quality.aggregate(reports),
        "done": sum(w["state"] == "Done" for w in work),
        "cap": g.get("cap", plan.budget.requests),
    }


def install(app, sessions, templates, context):
    worker = app.state.production = Worker(sessions)
    store = worker.store
    templates.env.globals.update(
        localtime=lambda t, z="Asia/Kolkata": (
            scheduler.local(t, z).strftime("%d %b %Y · %H:%M:%S") if t else "—"
        )
    )

    @app.get("/factory/usage.json")
    def usage_download(request: Request):
        with store.transaction() as db:
            rows, _, _ = budgets.report(budgets.history(db), request.query_params)
        return JSONResponse(
            budgets.sanitized(rows),
            headers={"Content-Disposition": "attachment; filename=factory-usage.json"},
        )

    @app.get("/factory/status")
    def status():
        with store.transaction() as db:
            return db.one(
                "select count(*) running from production_jobs where state='Running'"
            )

    @app.get("/factory/diagnostics.json")
    def diagnostics():
        with store.transaction() as db:
            return JSONResponse(
                {
                    "schema": store.schema_version,
                    "jobs": db.rows(
                        "select state,count(*) n from production_jobs group by state"
                    ),
                    "requests": db.rows(
                        "select state,count(*) n from production_attempts group by state"
                    ),
                    "activity": db.rows(
                        "select created,action,state from production_events order by id desc limit 100"
                    ),
                },
                headers={
                    "Content-Disposition": "attachment; filename=studio-diagnostics.json"
                },
            )

    @app.get("/factory/pdf/{doc}")
    def pdf(doc: int):
        try:
            with store.transaction() as db:
                d = db.get("documents", doc)
                sources.verify(store.root, d)
            return FileResponse(
                store.root / "sources" / (d["digest"] + ".pdf"),
                media_type="application/pdf",
            )
        except (OSError, ValueError):
            return Response(status_code=404)

    @app.post("/factory/action/{op}")
    def action(op: str, data: dict):
        try:
            require(
                len(json.dumps(data)) < 100000, "Shorten the production configuration."
            )
            job = int(data.get("job", 0))
            url = "/factory/jobs/" + str(job)
            if op == "verify":
                from .backups import preview

                _, files = preview(store, int(data["key"]))
                return {
                    "message": f"Verified {len(files)} files and database integrity."
                }
            if op in ("backup", "retention"):
                from . import backups

                if op == "backup":
                    backups.create(store, data["kind"], worker.now())
                else:
                    backups.configure(
                        store, int(data["keep"]), data.get("enabled") is True
                    )
                return {"url": "/factory/storage"}
            if op == "start":
                with store.transaction() as db:
                    j = db.get("production_jobs", job)
                    require(
                        j["state"] == "Draft" and data.get("confirm") is True,
                        "Confirm the plan first.",
                    )
                if config(j).external and config(j).budget.requests > 1:
                    from .backups import create

                    create(store, "Before production", worker.now())
            with store.transaction(True) as db:
                if op == "preview":
                    plan = Plan.model_validate(data)
                    scheduler.local(worker.now(), plan.schedule.zone)
                    job = planning.create(
                        db,
                        plan,
                        sessions.auth.vault.selected if plan.external else "",
                        worker.now(),
                    )
                    url = f"/factory/jobs/{job}"
                elif op == "compare":
                    from .editions import compare

                    compare(db, int(data["old"]), int(data["new"]))
                    url = "/library"
                elif op == "register":
                    book = sources.register(db, int(data["catalogue"]))
                    url = f"/factory/new?book={book}"
                elif op in ("term", "pair"):
                    cid = data["cid"]
                    book = db.get("chapters", cid)["book"]
                    if op == "term":
                        translation.term(
                            db,
                            book,
                            *(
                                str(data.get(k, ""))[:500]
                                for k in ("en", "odia", "definition", "notes", "source")
                            ),
                            data.get("reviewed") is True,
                        )
                    else:
                        translation.pair(db, cid, data["other"])
                    url = "/library?" + urlencode({"read": cid})
                else:
                    authorisation.control(
                        db,
                        worker,
                        job,
                        op,
                        confirm=data.get("confirm"),
                        token=data.get("token", ""),
                        work=int(data.get("work", 0)),
                        cap=int(data.get("cap", 0)),
                    )
            worker.signal.set()
            return {"url": url}
        except ValidationError as exc:
            err = exc.errors()[0]
            return JSONResponse(
                {
                    "error": "Check "
                    + " ".join(map(str, err["loc"]))
                    + ". "
                    + err["msg"]
                },
                400,
            )
        except (ValueError, TypeError, KeyError, sqlite3.Error, OSError) as exc:
            return JSONResponse(
                {
                    "error": str(exc)[:240]
                    if type(exc) is ValueError
                    else "Check the selection, storage and current job state."
                },
                400,
            )

    @app.get("/factory")
    @app.get("/factory/jobs/{job}")
    @app.get("/factory/jobs/{job}/{tab}")
    @app.get("/factory/{tab}")
    @app.get("/library")
    def page(request: Request, job: int = 0, tab: str = "dashboard"):
        if tab not in (
            "dashboard",
            "new",
            "chapters",
            "history",
            "usage",
            "issues",
            "schedules",
            "storage",
        ):
            return Response(status_code=404)
        params = dict(request.query_params)
        view = "library" if request.url.path == "/library" else "factory"
        try:
            with store.transaction() as db:
                ctx = context(
                    db,
                    view,
                    "",
                    0,
                    0,
                    0,
                    {"_last": request.cookies.get("studioChapter")},
                )
                ctx.update(tab=tab, params=params, now=worker.now(), job=job)
                if view == "library":
                    if params.get("read"):
                        ctx.update(library.reading(db, params["read"]))
                        ctx["cid"] = params["read"]
                    else:
                        ctx.update(
                            groups=library.library(db, params)
                            if params.get("id") or params.get("status")
                            else [],
                            **(
                                {}
                                if params.get("id") or params.get("status")
                                else library.shelf(db, params)
                            ),
                            changes=db.rows(
                                "select * from production_changes order by rowid desc limit 200"
                            ),
                        )
                elif tab == "new":
                    book_chapters = {}
                    for ch in sorted(ctx["chapters"], key=lambda c: c["number"]):
                        book_chapters.setdefault(ch["book"], []).append(ch)
                    ctx.update(
                        book_chapters=book_chapters,
                        saved=config(
                            db.get("production_jobs", int(params["edit"]))
                        ).model_dump(mode="json")
                        if params.get("edit", "").isdigit()
                        else None,
                        readiness={
                            r["id"]: r
                            for r in db.rows("""
                            select c.id, count(t.id) sections, sum(t.version>0) applied,
                            sum(t.stale) changed, count(l.task) partial
                            from chapters c left join tasks t on t.chapter=c.id and not t.archived
                            left join (select distinct task from lesson_parts) l on l.task=t.id
                            group by c.id""")
                        },
                        depths=profiles.DEPTHS,
                        options=profiles.OPTIONS,
                        strategies=batching.STRATEGIES,
                        efforts=chatgpt.EFFORTS,
                        presets={k: v.model_dump() for k, v in PRESETS.items()},
                        catalogue=db.rows(
                            "select * from catalogue_books order by curriculum,grade,subject,title"
                        ),
                        sections=db.rows(
                            "select t.id,t.chapter,c.number,c.en,c.odia from tasks t join chapters c on c.id=t.chapter where not t.archived order by t.id"
                        ),
                    )
                elif tab == "storage":
                    from .backups import overview

                    ctx.update(overview(store, db))
                else:
                    jobs = db.rows(
                        """select j.id,j.name,j.state,j.reason,j.updated,j.wake,count(w.id) total,sum(w.state='Done') done,
                        group_concat(distinct b.title) titles,group_concat(distinct 'Class '||b.grade||' · '||b.subject||' · '||b.language||' '||b.edition) editions,
                        json_extract(j.config,'$.plan.depth') depth,json_extract(j.config,'$.plan.task') task,
                        sum(w.state in ('Blocked','Ambiguous')) blocked,
                        max(case when w.state='Running' then w.stage||' · '||json_extract(w.snapshot,'$.title') end) current
                        from production_jobs j join production_work w on j.id=w.job join books b on b.id=w.book group by j.id order by j.updated desc,j.id desc"""
                    )
                    ctx.update(
                        jobs=jobs,
                        notices=db.rows(
                            """select job,state,reason,max(created) stamp,count(*) n from production_events
                          where (?=0 or job=?) and (state in ('Quota','Paused','Attention','Authentication','Provider','Completed','Partial','Ambiguous','Scheduled')
                          or state like '%Blocked' or state like '%Done' or reason in ('Chapter prepared','Local recovery attempted','Partial response saved','Network unavailable. Check acquisition.'))
                          group by job,state,reason order by stamp desc,max(id) desc limit 8""",
                            job,
                            job,
                        ),
                        events=db.rows(
                            """select e.*,j.name,c.en,c.odia from production_events e join production_jobs j on e.job=j.id left join production_work w on w.id=e.work left join chapters c on c.id=w.chapter where (?=0 or e.job=?) and (?='' or e.action=?) order by e.id desc limit 100""",
                            job,
                            job,
                            params.get("filter", ""),
                            params.get("filter", ""),
                        ),
                    )
                    if job:
                        ctx.update(details(db, worker, job))
                    if tab == "issues":
                        ctx.update(
                            exceptions=db.rows(
                                """select b.title,c.en,c.odia,c.id,p.num,e.severity,e.category,count(distinct e.id) n from exceptions e
                          left join pages p on p.id=e.page join chapters c on c.id=coalesce(e.chapter,p.chapter)
                          join books b on b.id=c.book where e.status='Open' and (?=0 or exists(select 1 from production_work w where w.chapter=c.id and w.job=?))
                          group by c.id,p.id,e.severity,e.category order by case lower(e.severity) when 'critical' then 0 when 'warning' then 1 else 2 end,c.book,c.number,p.num""",
                                job,
                                job,
                            )
                        )
                    if tab == "issues":
                        ctx.update(
                            issues=db.rows(
                                """select w.*,c.en,c.odia,b.title from production_work w join chapters c on c.id=w.chapter join books b on b.id=w.book where (?=0 or w.job=?) and w.state in ('Blocked','Ambiguous') order by w.state,w.book,c.number""",
                                job,
                                job,
                            )
                        )
                    if job or tab == "usage":
                        history, options, totals = budgets.report(
                            budgets.history(db, job or None),
                            params if tab == "usage" else {},
                        )
                        offset = (
                            int(params["offset"][:8])
                            if params.get("offset", "").isdecimal()
                            else 0
                        )
                        ctx.update(
                            options=options,
                            offset=offset,
                            local_counts=budgets.usage(
                                db, job, worker.owner, worker.now(), "Asia/Kolkata"
                            ),
                        )

                        durations = [
                            h["duration"] for h in history if h["duration"] is not None
                        ]
                        reported = [
                            json.loads(h["usage"] or "{}").get("total") for h in history
                        ]
                        measured = [v for v in reported if type(v) is int]
                        ctx.update(
                            history=history,
                            usage_totals={
                                **totals,
                                "Reported tokens": sum(measured) if measured else "—",
                                "Reports with total": len(measured),
                                "Mean seconds": round(
                                    sum(durations) / len(durations), 2
                                )
                                if durations
                                else "—",
                                "Continuation attempts": sum(
                                    h["kind"] == "Continue" for h in history
                                ),
                                "Unsuccessful attempts": sum(
                                    h["state"]
                                    in (
                                        "Incomplete",
                                        "Rate limited",
                                        "Failed",
                                        "Authentication",
                                        "Not sent",
                                        "Ambiguous",
                                    )
                                    for h in history
                                ),
                                "Duplicate previews": db.one(
                                    "select count(*) n from production_events where state='Reused' and (?=0 or job=?)",
                                    job,
                                    job,
                                )["n"],
                            },
                        )
                    if tab == "dashboard" and not job:
                        ctx.update(
                            remaining=db.rows(
                                """select j.id,j.name, max(0,g.cap-sum(case when a.id is not null and a.state not in ('Abandoned','Not sent') then 1 else 0 end)) n from production_jobs j join production_grants g on g.job=j.id left join production_attempts a on a.consent=g.id where g.revoked is null and g.expires>? and j.state not in ('Completed','Cancelled') and json_extract(j.config,'$.plan.task') not in ('Validate','Prepare','Export') group by j.id""",
                                worker.now(),
                            )
                        )
                    if not job:
                        ctx.update(
                            stats=db.one("""select count(distinct case when w.state in ('Blocked','Ambiguous') then w.chapter end) attention,
                          count(distinct case when w.stage='Review' and w.state='Done' and not c.approved then w.chapter end) review,
                          (select count(distinct chapter) from tasks where version>0 and not archived) drafted,
                          (select count(*) from (select book from chapters group by book having min(approved)=1)) books from production_work w join chapters c on c.id=w.chapter""")
                        )
                ctx.update(
                    auth=sessions.auth_blocker(),
                    provider=plan_queue.selected(db),
                    registration=sessions.auth.vault.selected or "",
                    direct=chatgpt.PROVIDER,
                )
            return templates.TemplateResponse(
                request=request, name="base.html", context=ctx
            )
        except ValueError:
            return Response("Record unavailable. Return to Content Factory.", 404)
