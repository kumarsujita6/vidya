"""Private projections only. No writes to evidence, responses or applied drafts."""

import json
import re

from . import partials, pipeline, profiles, quality, responses
from .database import dump


def section_view(db, note, call, aid, packet):
    key = note["key"]
    profile = packet.get("profile", {})
    resource = profile.get("resource", "Core lesson")
    note.update(
        call=call,
        aid=aid,
        resource=resource,
        profile=profile.get("profile_id", packet["mode"]),
        language=packet["language"],
        status="Unverified output",
        outstanding=[],
        can_continue=False,
        issues=[],
    )
    if type(key) is not int or key not in packet["keys"]:
        note["evidence"] = []
        return note
    parts = db.rows("select * from lesson_parts where attempt=? and task=?", aid, key)
    if parts:
        part = parts[0]
        note.update(
            status=part["state"],
            outstanding=json.loads(part["missing"]),
            issues=json.loads(part["issues"]),
        )
        if (
            part["state"] == "Partial draft"
            and note["outstanding"]
            and resource == "Core lesson"
        ):
            note["can_continue"] = not db.rows(
                "select 1 from lesson_parts where parent=? and task=?", aid, key
            )
        links = db.rows(
            """select u.state,u.result_version,t.version,t.academic,t.translated,t.stale,u.raw
             from response_units l join ai_units u on u.id=l.unit join tasks t on t.id=l.task
             where l.attempt=? and l.task=?""",
            aid,
            key,
        )
        if links:
            link = links[0]
            note["status"] = link["state"]
            if (
                link["state"] == "Applied"
                and link["result_version"] == link["version"]
                and link["academic"]
                and link["translated"]
                and not link["stale"]
            ):
                note["status"] = "Approved"
        if part["parent"]:
            history = partials.chain(db, aid, key)
            first = db.get("plan_attempts", history[0]["attempt"])["call_id"]
            base = json.loads(db.get("plan_calls", first)["packet"])
            order = json.loads(db.get("tasks", key)["sources"])
            try:
                blocks = partials.merged(history, order)
                note.update(
                    responses.notes(
                        dump({"sections": [{"sectionId": key, "blocks": blocks}]}),
                        {key: order},
                    )[0]
                )
                packet = base
                note["call"] = first
            except ValueError as exc:
                note["issues"].append(str(exc))
    evidence = next(
        s["sources"]
        for s in json.loads(packet["prompt"])["sections"]
        if s["sectionId"] == key
    )
    note["evidence"] = evidence
    mapped = {
        i
        for b in note["blocks"]
        if b.get("origin") == "source"
        for i in b["sourceIds"]
        if type(i) is int
    }
    displayed = set()
    for b in note["blocks"]:
        b["category"] = profiles.category(b, resource)
        if (
            resource == "Core lesson"
            and b.get("origin") == "enrichment"
            and any(type(i) is int and i not in mapped for i in b["sourceIds"])
        ):
            # Keep the only explanation of a source visible, without granting
            # it source coverage or changing the original classification.
            b["category"] = "Core lesson"
            note["issues"].append(
                "Only supplementary text links to this evidence. Check the original."
            )
        b["pictures"] = []
        b["missing_picture"] = False
        for name in (
            b.get("visualRefs") if isinstance(b.get("visualRefs"), list) else []
        ):
            if (
                isinstance(name, str)
                and re.fullmatch(r"figure-[0-9a-f]{16}\.png", name)
                and name in packet["images"]
                and name not in displayed
                and any(s.get("img") == name for s in evidence)
            ):
                b["pictures"].append(name)
                displayed.add(name)
            elif not isinstance(name, str) or name not in displayed:
                b["missing_picture"] = True
        b["sourceIds"] = [i for i in b["sourceIds"] if type(i) is int]
    return note


def context(db, result, params):
    if not result.get("selected"):
        return {}
    row = result["selected"]
    cid = row["chapter"]
    if not cid:
        return {}
    book = db.get("books", db.get("chapters", cid)["book"])
    packet = json.loads(db.get("plan_calls", row["id"])["packet"])
    current = [
        section_view(db, n, row["id"], row["aid"], packet) for n in result["notes"]
    ]
    sections = {}
    tasks = pipeline.active(db, cid)
    for item in db.rows(
        """select l.task,l.attempt,c.id,c.packet,l.blocks
         from lesson_parts l join plan_attempts a on l.attempt=a.id join plan_calls c on c.id=a.call_id
         where c.chapter=? and l.blocks!='[]' order by l.attempt desc""",
        cid,
    ):
        key = item["task"]
        if key in sections:
            continue
        p = json.loads(item["packet"])
        if p.get("profile", {}).get("resource", "Core lesson") != "Core lesson" or p[
            "mode"
        ] in ("Academic Verification", "Missing Content Repair"):
            continue
        ids = json.loads(db.get("tasks", key)["sources"])
        n = responses.notes(
            dump(
                {"sections": [{"sectionId": key, "blocks": json.loads(item["blocks"])}]}
            ),
            {key: ids},
        )[0]
        sections[key] = section_view(db, n, item["id"], item["attempt"], p)
    full = params.get("view") == "chapter"
    ordered = sorted(tasks, key=lambda t: json.loads(t["snapshot"])[0]["order"])
    notes = (
        [sections[t["id"]] for t in ordered if t["id"] in sections] if full else current
    )
    siblings = db.rows(
        """select c.id,c.number,c.en,c.odia,max(a.call_id) latest
        from chapters c left join tasks t on t.chapter=c.id and not t.archived
        left join lesson_parts l on l.task=t.id left join plan_attempts a on a.id=l.attempt
        where c.book=? group by c.id order by c.number,c.id""",
        book["id"],
    )
    pos = next(i for i, c in enumerate(siblings) if c["id"] == cid)
    return {
        "neighbors": [
            ("Previous", siblings[pos - 1] if pos else None),
            ("Next", siblings[pos + 1] if pos + 1 < len(siblings) else None),
        ],
        "reader_pages": db.rows(
            "select id,num,doc,image is not null ready from pages where chapter=? order by doc,num",
            cid,
        ),
        "quality_report": quality.report(
            db,
            cid,
            [sections[t["id"]] for t in ordered if t["id"] in sections],
            book["grade"],
        ),
        "reading": notes,
        "full": full,
        "reader_book": book,
        "available_count": sum(t["id"] in sections for t in tasks),
        "chapter_total": len(tasks),
        "incomplete": any(
            n["status"] not in ("Candidate", "Applied", "Approved") or n["issues"]
            for n in notes
        ),
        "chapter_notes": [sections[t["id"]] for t in ordered if t["id"] in sections],
    }
