"""Local signals for teacher review. Never confer verification or remove content."""

import re
from collections import Counter, defaultdict

from . import pipeline
from .processing import preference


def words(block):
    return " ".join(
        v["text"] for v in block["content"].values() if isinstance(v.get("text"), str)
    )


def report(db, cid, notes, grade):
    inventory = db.rows("select * from inventory where chapter=?", cid)
    eligible = {s["id"]: s for s in pipeline.eligible(db, cid)}
    mapped = defaultdict(list)
    issues = []
    seen = Counter()
    partial = set()
    unresolved = set()
    core = extra = 0
    wpm = int(preference(db, "reader_wpm", "130"))
    threshold = int(preference(db, "sentence_limit", str(grade * 2 + 12)))
    for n in notes:
        unresolved.update(n["outstanding"])
        for b in n["blocks"]:
            text = words(b)
            size = len(text.split())
            if b.get("category") != "Core lesson":
                extra += size
                continue
            core += size
            if size >= 10:
                seen[" ".join(text.lower().split())] += 1
            if any(len(s.split()) > threshold for s in re.split("[.!?।]", text)):
                issues.append(
                    f"Check sentence complexity in {b.get('id', 'unnamed block')}"
                )
            for sid in b["sourceIds"]:
                if sid in eligible:
                    mapped[sid].append(b)
                    if n["status"] not in ("Applied", "Approved", "Candidate"):
                        partial.add(sid)
    source_words = 0
    for sid, row in eligible.items():
        text = row["corrected"] or row["original"] or ""
        kind = row["kind"]
        if kind != "figure":
            source_words += len(text.split())
        if sid not in mapped:
            continue
        blocks = mapped[sid]
        types = {b.get("type") for b in blocks}
        copy = " ".join(words(b) for b in blocks)
        if (
            "definition" in kind or re.search(r"\bis (called|defined as)\b", text, re.IGNORECASE)
        ) and "definition" not in types:
            issues.append(f"#{sid} check definition")
        if (
            ("question" in kind or "?" in text)
            and "question" not in types
            and "?" not in copy
        ):
            issues.append(f"#{sid} check textbook question and answer")
        if (
            kind in ("experiment", "activity")
            and not {"activity", "observation", "conclusion"} <= types
        ):
            issues.append(f"#{sid} check activity steps and observations")
        if kind in ("equation", "numerical example") and (
            set(re.findall(r"\d+", text)) - set(re.findall(r"\d+", copy))
            or len(copy.split()) < 8
        ):
            issues.append(f"#{sid} check solution steps and values")
        if kind == "figure" and not any(b.get("visualRefs") for b in blocks):
            issues.append(f"#{sid} check missing figure reference")
    duplicates = sum(n - 1 for n in seen.values() if n > 1)
    unverified = db.one(
        """select count(*) n from figures f join inventory i on i.id=f.item_id
        where i.chapter=? and coalesce(f.verification_status,'')!='Verified'""",
        cid,
    )["n"]
    missing = sorted(eligible.keys() - mapped.keys())
    return {
        "metrics": {
            "Total items": len(inventory),
            "Eligible": len(eligible),
            "Auto-excluded": sum(
                r["machine_status"] == "AutoExcluded"
                and r["status"] not in ("Reviewed", "Excluded", "Decorative")
                for r in inventory
            ),
            "Confirmed exclusions": sum(
                r["status"] in ("Excluded", "Decorative") for r in inventory
            ),
            "Mapped": len(mapped),
            "Unmapped": len(missing),
            "Partial mappings": len(partial),
            "Unresolved": len(unresolved),
            "Human-reviewed items": sum(r["status"] == "Reviewed" for r in inventory),
            "Unverified illustrations": unverified,
            "Duplicate paragraphs": duplicates,
            "Source words": source_words,
            "Core words": core,
            "Supplementary words": extra,
            "Core / mapped prose": round(
                core
                / max(
                    1,
                    sum(
                        len(
                            (
                                eligible[i]["corrected"]
                                or eligible[i]["original"]
                                or ""
                            ).split()
                        )
                        for i in mapped
                        if eligible[i]["kind"] != "figure"
                    ),
                ),
                2,
            )
            if mapped
            else "—",
            "Core minutes": round(core / wpm, 1),
        },
        "missing": missing,
        "unresolved": sorted(unresolved),
        "issues": issues,
        "speed": wpm,
        "threshold": threshold,
    }
