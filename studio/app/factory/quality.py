import json
from collections import Counter

from .. import pipeline, profiles, quality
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
    for row in db.rows(
        """with ranked as (
            select l.task,l.blocks,l.state,l.missing,t.version,
              coalesce(json_extract(c.packet,'$.profile.resource'),'Core lesson') resource,
              row_number() over(partition by l.task,coalesce(json_extract(c.packet,'$.profile.resource'),'Core lesson') order by l.attempt desc) n
            from lesson_parts l join tasks t on t.id=l.task join plan_attempts a on a.id=l.attempt join plan_calls c on c.id=a.call_id
            where t.chapter=? and not t.archived and c.state not in ('Ambiguous','Running'))
            select * from ranked where n=1 and (version=0 or resource!='Core lesson')""",
        cid,
    ):
        notes.append(
            {
                "blocks": [
                    dict(
                        b,
                        category=profiles.category(b, row["resource"]),
                        content={k: v for k, v in b["content"].items() if v},
                    )
                    for b in json.loads(row["blocks"])
                ],
                "status": row["state"],
                "outstanding": json.loads(row["missing"])
                if row["resource"] == "Core lesson"
                else [],
            }
        )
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
    categories = Counter()
    for e in open_issues:
        categories[e["category"]] += e["n"]
    metrics.update(
        {
            "Uncertain exclusions": db.one(
                "select count(*) n from inventory where chapter=? and machine_status='AutoExcluded' and machine_confidence!='High'",
                cid,
            )["n"],
            "Reading order alerts": categories["Unresolved reading order"],
            "Unresolved headings": sum(
                s["kind"] in ("heading", "subheading") for s in unresolved
            ),
            "Cross-page issues": sum(
                "continu" in e["category"].lower() for e in open_issues
            ),
            "Incomplete activities": sum(
                "activity steps" in i for i in signals["issues"]
            ),
            "Numerical checks": sum("solution steps" in i for i in signals["issues"]),
            "Missing visual references": sum(
                "figure reference" in i for i in signals["issues"]
            ),
            "Incomplete tables": sum("table evidence" in i for i in signals["issues"])
            + categories["Ragged table"],
            "Applied source links": len(mapped),
            "Unmapped applied items": len(unresolved),
        }
    )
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
