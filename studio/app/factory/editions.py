from ..database import dump, require
from .models import digest
from .sources import documents


def signature(db, cid):
    c = db.get("chapters", cid)
    items = db.rows(
        "select kind,coalesce(corrected,original,'') body from inventory where chapter=? order by relative,seq,id",
        cid,
    )
    figs = db.rows(
        "select f.caption,f.image_phash from figures f join pages p on f.page=p.id where p.chapter=? order by p.relative,f.id",
        cid,
    )
    tables = db.rows(
        "select t.rows_json from tables_structured t join pages p on t.page=p.id where p.chapter=? order by p.relative,t.id",
        cid,
    )
    return {
        "title": (c["en"], c["odia"]),
        "pdf": [d["digest"] for d in documents(db, cid)],
        "tokens": [(r["kind"], r["body"].split()) for r in items],
        "text": digest(items),
        "figs": figs,
        "tables": tables,
    }


def classify(a, b):
    if not a or not b:
        return "NEW_CHAPTER" if b else "REMOVED_CHAPTER"
    if not a["tokens"] or not b["tokens"] or a["title"] != b["title"]:
        return "REVIEW_REQUIRED"
    if len(a["tokens"]) != len(b["tokens"]):
        return "UNMATCHED_SECTION"
    if any(a[k] != b[k] for k in ("tokens", "figs", "tables")):
        return "ACADEMIC_CONTENT_CHANGED"
    if a["text"] != b["text"]:
        return "MINOR_SOURCE_CHANGE"
    if a["pdf"] != b["pdf"]:
        return (
            "REVIEW_REQUIRED"
            if any(not f["image_phash"] for f in a["figs"])
            else "PRINT_METADATA_ONLY"
        )
    return "UNCHANGED"


def compare(db, old, new):
    a, b = [db.get("books", i) for i in (old, new)]
    require(
        old != new
        and all(a[k] == b[k] for k in ("subject", "grade", "language", "curriculum")),
        "Choose comparable editions of the same course.",
    )

    def chapters(key):
        rows = db.rows("select id,number from chapters where book=?", key)
        result = {r["number"]: r["id"] for r in rows}
        require(result and len(result) == len(rows), "Confirm chapter numbering first.")
        return result

    before, after = chapters(old), chapters(new)
    for n in sorted(before.keys() | after.keys()):
        prior, current = before.get(n), after.get(n)
        status = classify(
            signature(db, prior) if prior else None,
            signature(db, current) if current else None,
        )
        action = (
            "Review reuse against previous edition"
            if status in ("UNCHANGED", "PRINT_METADATA_ONLY")
            else "Check changed sources, drafts and translations"
        )
        db.execute(
            "delete from production_changes where prior is ? and current is ?",
            (prior, current),
        )
        db.add(
            "production_changes",
            prior=prior,
            current=current,
            status=status,
            details=dump({"action": action}),
        )
