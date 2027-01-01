from collections import Counter

from .. import pipeline, quality
from .sources import documents


def chapter(db, cid):
    c = db.get("chapters", cid)
    r = pipeline.report(db, cid)
    tasks = pipeline.active(db, cid)
    ready = r["readiness"]
    notes = [
        {
            "blocks": [dict(b, category="Core lesson") for b in r["blocks"]],
            "status": "Applied",
            "outstanding": [],
        }
    ]
    signals = quality.report(db, cid, notes, db.get("books", c["book"])["grade"])
    metrics = signals["metrics"]
    by_page = Counter(
        p["state"] for p in db.rows("select state from pages where chapter=?", cid)
    )
    open_issues = db.rows(
        """select e.category,e.severity,p.num,count(*) n from exceptions e left join pages p on p.id=e.page
       where (e.chapter=? or p.chapter=?) and e.status='Open' group by e.category,e.severity,p.num order by e.severity,p.num""",
        cid,
        cid,
    )
    parts = db.one(
        """select count(distinct task) n from lesson_parts l join tasks t on l.task=t.id where t.chapter=? and t.version=0 and l.state='Partial draft' and not t.archived""",
        cid,
    )["n"]
    mapped = {sid for b in r["blocks"] for sid in b["sourceIds"]}
    unresolved = [s for s in pipeline.eligible(db, cid) if s["id"] not in mapped]
    metrics.update(
        {
            "Documents": len(documents(db, cid)),
            "Pages": r["pages"],
            "Processed": ready["pages_processed"],
            "OCR required": by_page["OCR REQUIRED"],
            "Manual inspection": by_page["MANUAL REVIEW REQUIRED"],
            "Planned sections": len(tasks),
            "Applied sections": ready["drafted_sections"],
            "Partial sections": parts,
            "Missing sections": len(tasks) - ready["drafted_sections"] - parts,
            "Academic checks": sum(t["academic"] for t in tasks),
            "Translation checks": sum(t["translated"] for t in tasks),
            "Missing questions": sum("question" in s["kind"] for s in unresolved),
            "Long paragraphs": sum(
                len(quality.words(b).split()) > 150 for b in r["blocks"]
            ),
            "Unanswered questions": sum(
                b["type"] == "question"
                and (
                    i + 1 == len(r["blocks"]) or r["blocks"][i + 1]["type"] != "answer"
                )
                for i, b in enumerate(r["blocks"])
            ),
        }
    )
    for s in pipeline.eligible(db, cid):
        if s["kind"] == "table" and not any(
            b["type"] == "table" and s["id"] in b["sourceIds"] for b in r["blocks"]
        ):
            signals["issues"].append(f"Check table evidence #{s['id']}")
    blocked = bool(
        ready["critical_exceptions"]
        or not ready["eligible_draft"]
        or ready["pages_processed"] != r["pages"]
    )
    complete = bool(
        tasks
        and r["blocks"]
        and not (unresolved or r["stale"] or blocked or r["disorder"] or r["orphan"])
    )
    status = (
        "Blocked"
        if blocked
        else "Approved"
        if r["approved"]
        else "Draft ready for review"
        if complete
        else "Draft incomplete"
        if r["blocks"] or parts
        else "Ready for draft"
    )
    return {
        "status": status,
        "complete": complete,
        "metrics": metrics,
        "issues": signals["issues"],
        "exceptions": open_issues,
    }


def aggregate(reports):
    totals = Counter()
    for r in reports:
        totals.update({k: v for k, v in r["metrics"].items() if isinstance(v, int)})
    return dict(totals)
