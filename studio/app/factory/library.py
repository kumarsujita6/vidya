from .. import pipeline
from . import quality, sources, translation


def matches(db, query):
    """Search all three text sources so recovered teaching remains searchable offline."""
    if not query:
        return set()
    # Literal matches preserve Odia combining marks and work without FTS5.
    return {
        r["chapter"]
        for r in db.rows(
            """
        select chapter from inventory where instr(lower(coalesce(corrected,original)),?)
        union select t.chapter from drafts d join tasks t on t.id=d.task where instr(lower(d.response),?)
        union select t.chapter from lesson_parts l join tasks t on t.id=l.task where instr(lower(l.blocks),?)
        """,
            query,
            query,
            query,
        )
    }


def shelf(db, filters):
    """Cheap book summaries. Only open a full quality ledger on demand."""
    rows = db.rows("""
        with sections as (
          select t.chapter,count(*) n,sum(t.version>0) drafts,min(t.translated and not t.stale) translated,
          max(d.created) updated from tasks t left join drafts d on d.task=t.id and d.version=t.version
          where not t.archived group by t.chapter
        ), results as (
          select t.chapter,max(l.attempt) generated from lesson_parts l join tasks t on t.id=l.task
          where not t.archived group by t.chapter
        )
        select b.*,count(c.id) chapters,coalesce(sum(c.approved),0) approved,
        count(case when s.drafts>0 then 1 end) drafted,coalesce(sum(s.translated),0) translated,
        max(s.updated) updated,max(r.generated) generated,count(r.generated) notes
        from books b left join chapters c on c.book=b.id left join sections s on s.chapter=c.id
        left join results r on r.chapter=c.id group by b.id order by b.title,b.id""")
    query = filters.get("q", "").strip().casefold()[:160]
    if query:
        hit = matches(db, query)
        books = {
            c["book"]
            for c in db.rows("select id,book,en,odia from chapters")
            if c["id"] in hit or query in f"{c['en']} {c['odia']}".casefold()
        }
        rows = [r for r in rows if r["id"] in books or query in r["title"].casefold()]
    rows = [
        r
        for r in rows
        if all(
            not filters.get(k) or str(r[k]) == filters[k]
            for k in ("curriculum", "grade", "subject", "language", "edition")
        )
    ]
    sort = filters.get("sort")
    if sort in ("updated", "generated"):
        rows.sort(
            key=lambda r: r[sort] or (0 if sort == "generated" else ""), reverse=True
        )
    page = (
        max(1, int(filters.get("p", "1")[:6]))
        if filters.get("p", "").isdecimal()
        else 1
    )
    return {
        "shelf": rows[(page - 1) * 24 : page * 24],
        "page": page,
        "more": len(rows) > page * 24,
    }


def library(db, filters):
    groups = []
    query = filters.get("q", "").strip().casefold()[:160]
    full_text = matches(db, query)
    for book in db.rows(
        "select * from books order by curriculum,grade,subject,title,edition"
    ):
        if any(
            filters.get(k) and str(book[k]) != filters[k]
            for k in ("curriculum", "grade", "subject", "language", "edition", "id")
        ):
            continue
        items = []
        for c in db.rows(
            "select * from chapters where book=? order by number,id", book["id"]
        ):
            cid = c["id"]
            if (
                query
                and cid not in full_text
                and query
                not in " ".join(
                    str(x) for x in (book["title"], c["en"], c["odia"])
                ).casefold()
            ):
                continue
            summary = quality.chapter(db, cid)
            tasks = pipeline.active(db, cid)
            docs = sources.documents(db, cid)
            missing = not tasks or any(not t["translated"] for t in tasks)
            latest = db.one(
                """select max(c.id) id from plan_calls c join plan_attempts a on a.call_id=c.id where c.chapter=? and c.kind='Lesson'""",
                cid,
            )["id"]
            versions = db.rows(
                "select d.id,d.version,d.created,t.id task from drafts d join tasks t on d.task=t.id where t.chapter=? order by d.id desc",
                cid,
            )
            flags = {
                "Downloaded": bool(docs),
                "Prepared": bool(tasks) and not any(t["stale"] for t in tasks),
                "Drafts": summary["complete"],
                "Partial": summary["status"] == "Draft incomplete",
                "Ready for review": summary["complete"] and not c["approved"],
                "Reviewed": bool(tasks) and all(t["academic"] for t in tasks),
                "Approved": summary["status"] == "Approved",
                "Translated": not missing,
                "Translation pending": missing,
                "Attention": bool(
                    summary["issues"]
                    or summary["exceptions"]
                    or not summary["complete"]
                ),
            }
            if filters.get("status") and not flags.get(filters["status"]):
                continue
            items.append(
                dict(
                    **c,
                    flags=flags,
                    report=summary,
                    docs=docs,
                    latest=latest,
                    versions=versions,
                )
            )
        if items:
            groups.append(
                {
                    "book": book,
                    "metrics": quality.aggregate([i["report"] for i in items]),
                    "chapters": items,
                    "counts": {
                        k: sum(i["flags"][k] for i in items) for k in items[0]["flags"]
                    },
                    "updated": max(
                        (v["created"] for i in items for v in i["versions"]),
                        default=None,
                    ),
                }
            )
    return groups


def reading(db, cid):
    c = db.get("chapters", cid)
    return {
        "current": c,
        "alignment": translation.alignment(db, cid),
        "lesson": pipeline.report(db, cid),
        "report": quality.chapter(db, cid),
        "siblings": db.rows(
            "select * from chapters where book=? order by number,id", c["book"]
        ),
        "pairs": db.rows("select * from production_pairs where chapter=?", cid),
        "terms": translation.glossary(db, cid),
    }
