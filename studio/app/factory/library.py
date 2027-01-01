from .. import pipeline
from . import quality, sources, translation


def library(db, filters):
    groups = []
    query = filters.get("q", "").strip().casefold()[:160]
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
                and query
                not in " ".join(
                    str(x) for x in (book["title"], c["en"], c["odia"])
                ).casefold()
                and not db.rows(
                    """select 1 from inventory where chapter=? and instr(lower(coalesce(corrected,original)),?)
              union all select 1 from drafts d join tasks t on t.id=d.task where t.chapter=? and instr(lower(d.response),?) limit 1""",
                    cid,
                    query,
                    cid,
                    query,
                )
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
