import json

from ..database import dump, require
from . import state


def usage(db, job, session, now, zone):
    from .scheduler import local

    start = int(
        local(now, zone).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    )
    return db.one(
        """select coalesce(sum(w.job=?),0) requests,coalesce(sum(a.session=?),0) session,
        coalesce(sum(a.created>=?),0) daily from production_attempts a join production_work w on w.id=a.work where a.state not in ('Abandoned','Not sent')""",
        job,
        session,
        start,
    )


def exhausted(db, w, plan, worker, grant):
    counts = usage(db, w["job"], worker.owner, worker.now(), plan.schedule.zone)
    for name, used in counts.items():
        cap = grant["cap"] if name == "requests" else getattr(plan.budget, name)
        if used >= cap:
            return f"Local {name} limit reached ({used}/{cap})."
    return ""


def reserve(db, w, plan, worker, grant, key, p):
    from .scheduler import local

    now = worker.now()
    require(
        not exhausted(db, w, plan, worker, grant), "Local request budget exhausted."
    )
    require(
        p["estimated"] <= plan.budget.input_tokens
        and len(p["images"]) <= plan.budget.images,
        "Request exceeds the input or image cap. Split evidence.",
    )
    kind = "Continue" if p.get("parent") else plan.task
    if kind in ("Repair", "Continue"):
        limit = plan.budget.repairs if kind == "Repair" else plan.budget.continuations
        prior = db.rows(
            "select sections from production_attempts where work=? and kind=? and state not in ('Abandoned','Not sent')",
            w["id"],
            kind,
        )
        for section in p["keys"]:
            require(
                sum(section in json.loads(r["sections"]) for r in prior) < limit,
                "Section attempt limit reached.",
            )
    execution = db.add(
        "production_attempts",
        work=w["id"],
        consent=grant["id"],
        request=key,
        state="Reserved",
        kind=kind,
        sections=dump(p["keys"]),
        created=now,
        day=str(local(now, plan.schedule.zone).date()),
        session=worker.owner,
        estimate=p["estimated"],
        images=len(p["images"]),
    )
    state.event(
        db,
        w["job"],
        "Created",
        "Reserved",
        "Local budget reserved",
        now,
        "request",
        w["id"],
        execution,
    )
    return execution


def history(db, job=None):
    return db.rows(
        """select a.day,w.job,w.chapter,b.title,c.en,c.odia,a.kind,a.state,a.request,a.attempt,a.estimate,a.images,
        json_extract(j.config,'$.provider') provider,json_extract(j.config,'$.settings.model') model,
        case when a.kind='Translate' then 'both' else json_extract(j.config,'$.settings.language') end language,p.duration,p.usage
        from production_attempts a join production_work w on a.work=w.id join production_jobs j on w.job=j.id
        join books b on b.id=w.book join chapters c on c.id=w.chapter
        left join plan_attempts p on p.id=a.attempt where (? is null or w.job=?) order by a.id desc""",
        job,
        job,
    )


def report(rows, params):
    keys = ("day", "title", "chapter", "model", "language", "job")
    options = {k: sorted({str(r[k]) for r in rows if r[k] is not None}) for k in keys}
    filtered = [
        r
        for r in rows
        if all(not params.get(k) or str(r[k]) == params[k] for k in keys)
    ]
    usage = [json.loads(r["usage"] or "{}") for r in filtered]
    totals = {}
    for k in ("input", "cached", "output", "reasoning"):
        values = [u[k] for u in usage if type(u.get(k)) is int]
        totals[k.title()] = sum(values) if values else "—"
    return filtered, options, totals


def sanitized(rows):
    return [
        {
            **{
                k: r[k]
                for k in (
                    "day",
                    "job",
                    "model",
                    "language",
                    "kind",
                    "state",
                    "estimate",
                    "duration",
                )
            },
            "usage": {
                k: v
                for k, v in json.loads(r["usage"] or "{}").items()
                if k in ("input", "cached", "output", "reasoning", "total")
                and type(v) is int
            },
        }
        for r in rows
    ]
