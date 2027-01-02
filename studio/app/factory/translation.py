import json
import re

from .. import pipeline
from ..database import dump, require
from .models import digest


def pair(db, cid, other):
    a, b = [db.get("chapters", k) for k in (cid, other)]
    require(a["book"] != b["book"], "Choose separate editions.")
    sections = [[t["id"] for t in pipeline.active(db, k)] for k in (cid, other)]
    data = {
        "english": sections[0],
        "odia": sections[1],
        "status": "Review unmatched sections",
    }
    db.execute(
        "insert or replace into production_pairs values(?,?,?)",
        (cid, other, dump(data)),
    )
    return data


def term(db, book, en, odia, definition, notes, source, reviewed=False):
    require(
        en.strip() and odia.strip() and (not reviewed or source.strip()),
        "Add a source before marking terminology reviewed.",
    )
    rev = db.one(
        "select coalesce(max(version),0)+1 v from production_glossary where book=? and en=?",
        book,
        en.strip(),
    )["v"]
    return db.add(
        "production_glossary",
        book=book,
        en=en.strip(),
        odia=odia.strip(),
        definition=definition,
        notes=notes,
        source=source,
        reviewed=int(reviewed),
        version=rev,
    )


def glossary(db, cid):
    return db.rows(
        """select g.en,g.odia,g.definition meaning,g.version from production_glossary g join chapters c on c.book=g.book
     where c.id=? and g.reviewed=1 and g.version=(select max(version) from production_glossary h where h.book=g.book and h.en=g.en and h.reviewed=1) order by g.en""",
        cid,
    )


def prose(copy):
    return " ".join(
        [
            copy.get("text", ""),
            *copy.get("choices", []),
            *(v for row in copy.get("rows", []) for v in row),
        ]
    )


def signals(en, odia, terms):
    if not odia:
        return ["Missing translation"]
    issues = []
    pattern = r"\d+(?:[.,]\d+)?|[±=<>≤≥√×÷²³°%+−]|(?<![A-Za-z])(?:cm|mm|m|kg|g|km|s|mol|K|Hz|mL|L)\b"
    if re.findall(pattern, en) != re.findall(pattern, odia):
        issues.append("Check numbers, units and expressions")
    if not re.search(r"[\u0b00-\u0b7f]", odia) and re.search("[a-zA-Z]", en):
        issues.append("Check untranslated English")
    for t in terms:
        if t["en"].casefold() in en.casefold() and t["odia"] not in odia:
            issues.append("Check glossary term " + t["en"])
    return issues


def alignment(db, cid):
    rows = []
    terms = glossary(db, cid)
    for task in pipeline.active(db, cid):
        previous = {}
        if task["version"] > 1:
            prior = db.one(
                "select response from drafts where task=? and version=?",
                task["id"],
                task["version"] - 1,
            )
            previous = {b["id"]: b for b in json.loads(prior["response"])["blocks"]}
        for block in pipeline.latest(db, task):
            en, odia = [prose(block["content"].get(k, {})) for k in ("en", "or")]
            issues = signals(en, odia, terms)
            old = previous.get(block["id"])
            left, right = (block["content"].get(k, {}) for k in ("en", "or"))
            if [len(r) for r in left.get("rows", [])] != [
                len(r) for r in right.get("rows", [])
            ]:
                issues.append("Check table shape and row alignment")
            if len(left.get("choices", [])) != len(right.get("choices", [])):
                issues.append("Check question choices")
            if task["stale"] or (
                old
                and not task["translated"]
                and (
                    old["content"].get("en") != block["content"].get("en")
                    or any(
                        old.get(k) != block.get(k)
                        for k in ("shared", "correct", "sourceIds", "type")
                    )
                )
                and old["content"].get("or") == block["content"].get("or")
            ):
                issues.append("Source changed. Check retained translation.")
            rows.append(
                {
                    "section": task["id"],
                    "block": block["id"],
                    "en": en,
                    "odia": odia,
                    "shared": block.get("shared"),
                    "version": task["version"],
                    "revision": digest(block["content"].get("en")),
                    "issues": issues,
                    "reviewed": task["translated"],
                }
            )
    return rows
