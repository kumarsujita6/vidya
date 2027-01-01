"""Append-only private teaching projections and bounded continuation planning."""

import json
from collections import Counter
from copy import deepcopy

from . import academic, ai_queue
from .database import dump, require
from .models import TYPES, validate_response


def part(db, attempt, task):
    return db.one(
        "select * from lesson_parts where attempt=? and task=?", attempt, task
    )


def inspect_original(row, ev, packet):
    """Validate against the immutable transmitted scope even after prompts change."""
    key = ev["sectionId"]
    scope = {
        "rows": [{"sourceId": s["id"]} for s in ev["sources"]],
        "assets": {s["img"] for s in ev["sources"] if s.get("img")},
    }
    data = academic.Section.model_validate(row)
    issues = academic.check_links(
        scope, row, packet["language"], "Academic Verification", f"section {key}"
    )
    if data.blocks:
        blocks = [
            b.model_dump(
                by_alias=True, exclude_none=True, exclude={"origin", "visualRefs"}
            )
            for b in data.blocks
        ]
        try:
            cid = json.loads(packet["prompt"])["chapterId"]
            validate_response(
                dump({"taskId": key, "chapterId": cid, "blocks": blocks}),
                {
                    "id": key,
                    "chapter": cid,
                    "sources": dump([s["id"] for s in ev["sources"]]),
                },
            )
        except ValueError as exc:
            issues.append(str(exc))
    return issues


def capture(db, call, aid, raw):
    packet = json.loads(call["packet"])
    if not packet.get("keys"):
        return
    evidence = json.loads(packet["prompt"])["sections"]
    try:
        rows, errors = academic.decode(raw, True)
    except (ValueError, RecursionError):
        return
    for ev in evidence:
        key = ev["sectionId"]
        matches = [
            s
            for s in rows
            if isinstance(s, dict)
            and type(s.get("sectionId")) is int
            and s["sectionId"] == key
        ]
        if len(matches) != 1:
            continue
        row = matches[0]
        ids = [r["id"] for r in ev["sources"]]
        blocks = []
        issues = list(errors)
        try:
            issues.extend(inspect_original(row, ev, packet))
        except ValueError:
            issues.append("Section schema incomplete")
        items = row.get("blocks")
        if not isinstance(items, list):
            continue
        counts = Counter(
            b["id"]
            for b in items
            if isinstance(b, dict) and isinstance(b.get("id"), str)
        )
        for i, b in enumerate(items):
            try:
                model = ai_queue.Generated.model_validate(b)
                require(
                    model.type in TYPES
                    and counts[model.id] == 1
                    and model.id != "resume",
                    "Invalid type or duplicate ID",
                )
                require(set(model.sourceIds) <= set(ids), "Outside primary sources")
                blocks.append(model.model_dump(by_alias=True))
            except ValueError:
                issues.append(
                    f"blocks[{i}] excluded from validated projection. Inspect original."
                )
        unresolved = row.get("unresolved")
        if not isinstance(unresolved, list) or not all(
            type(n) is int and n in ids for n in unresolved
        ):
            issues.append("Invalid unresolved IDs")
            unresolved = []
        mapped = {n for b in blocks if b["origin"] == "source" for n in b["sourceIds"]}
        missing = [n for n in ids if n in unresolved or n not in mapped]
        if packet.get("profile", {}).get("resource", "Core lesson") != "Core lesson":
            missing = list(unresolved)
        state = (
            "Needs review"
            if issues
            else "Partial draft"
            if row.get("continuation") or missing
            else "Structurally valid"
        )
        db.execute(
            """insert or ignore into lesson_parts(attempt,task,state,blocks,missing,issues,flag,parent)
            values(?,?,?,?,?,?,?,?)""",
            (
                aid,
                key,
                state,
                dump(blocks),
                dump(missing),
                dump(issues),
                int(row.get("continuation") is True),
                packet.get("parent"),
            ),
        )


def backfill(db):
    for row in db.rows("""select c.*,r.id aid,r.raw from responses r join plan_attempts a on a.id=r.id
       join plan_calls c on c.id=a.call_id where r.raw is not null and c.kind='Lesson'
       and not exists(select 1 from lesson_parts l where l.attempt=r.id)"""):
        capture(db, row, row["aid"], row["raw"])


def chain(db, aid, key):
    history = []
    while aid:
        entry = part(db, aid, key)
        history.append(entry)
        aid = entry["parent"]
    return history[::-1]


def merged(history, order):
    """No fuzzy rewriting. Do not conflate a revised answer with a new block."""
    blocks = []
    seen = set()
    content = set()
    for entry in history:
        for b in json.loads(entry["blocks"]):
            signature = " ".join(dump(b["content"]).casefold().split())
            require(
                b["id"] not in seen and signature not in content,
                "Repeated ID or explanation. Compare attempts manually.",
            )
            blocks.append(b)
            seen.add(b["id"])
            content.add(signature)
    return sorted(blocks, key=lambda b: order.index(b["sourceIds"][0]))


def check_limit(db, aid, key, limit=2):
    parents = [row["attempt"] for row in chain(db, aid, key)]
    placeholders = ",".join("?" for _ in parents)
    count = db.one(
        f"""select count(*) n from plan_attempts a join plan_calls c on c.id=a.call_id
        where json_extract(c.packet,'$.parent') in ({placeholders}) and json_extract(c.packet,'$.keys[0]')=?""",
        *parents,
        key,
    )["n"]
    require(count < limit, "Continuation limit reached.")


def target(db, section, aid, idea=""):
    key = section["key"]
    history = chain(db, aid, key)
    last = history[-1]
    require(not json.loads(last["issues"]), "Review malformed evidence first.")
    require(
        db.get("responses", aid)["verified"],
        "Reconcile interrupted output before continuing.",
    )
    require(
        not db.rows("select 1 from lesson_parts where parent=? and task=?", aid, key),
        "Already continued. Use the latest attempt.",
    )
    ids = json.loads(last["missing"])
    require(
        isinstance(idea, str) and len(idea) <= 700,
        "Describe the missing idea in at most 700 characters.",
    )
    require(ids, "No specific missing source IDs. Review the findings.")
    order = [r["sourceId"] for r in section["rows"]]
    require(set(ids) <= set(order), "Source selection changed.")
    blocks = merged(history, order)
    original = db.one(
        """select c.packet from plan_calls c join plan_attempts a on a.call_id=c.id where a.id=?""",
        history[0]["attempt"],
    )
    original = json.loads(original["packet"])
    prior = next(
        s for s in json.loads(original["prompt"])["sections"] if s["sectionId"] == key
    )
    require(
        prior["sources"] == section["data"]["sources"] and section["base"] == 0,
        "Original evidence or applied draft changed.",
    )
    narrowed = deepcopy(section)
    # Keep relevant out-of-task fragments even if the requested ID lies at an edge.
    narrowed["boundary"]["context"] = dict(section["boundary"]["context"])
    narrowed["parent"] = aid
    narrowed["rows"] = [r for r in section["rows"] if r["sourceId"] in ids]
    data = narrowed["data"]
    data["sources"] = [s for s in data["sources"] if s["id"] in ids]
    data["unseen"] = [i for i in data.get("unseen", []) if i in ids]
    context = narrowed["boundary"]["context"]
    for i in ids:
        j = order.index(i)
        for s in section["data"]["sources"][max(0, j - 2) : j + 3]:
            if s["id"] not in ids and s.get("txt"):
                context[s["id"]] = s["txt"][:420]
    data["continueAttempt"] = aid
    if idea:
        data["missingIdea"] = idea
    data["existingIds"] = [b["id"] for b in blocks]
    data["precedingContext"] = [
        b
        for b in blocks
        if set(b["sourceIds"])
        & set(ids + order[max(0, order.index(ids[0]) - 2) : order.index(ids[0])])
    ][-4:]
    rows, _ = academic.decode(db.get("responses", aid)["raw"], True)
    data["review"] = next(
        (
            s.get("findings", [])
            for s in rows
            if isinstance(s, dict) and s.get("sectionId") == key
        ),
        [],
    )
    names = {s.get("img") for s in data["sources"]}
    names.update(n for b in data["precedingContext"] for n in b["visualRefs"])
    narrowed["assets"] = {n: v for n, v in section["assets"].items() if n in names}
    narrowed["boundary"]["primary_source_ids"] = ids
    return narrowed
