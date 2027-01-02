"""Private attempt journal. Only response data, never transport headers or auth."""

import json
from threading import Event

from . import academic, chatgpt
from .database import dump, require


def capture(store, aid, raw):
    # Commit each SSE payload independently of parsing, validation and adoption.
    with store.transaction(True) as db:
        db.add("stream_events", attempt=aid, event=raw)


def body(db, aid):
    row = db.get("responses", aid)
    if row["raw"] is not None:
        return row["raw"]
    parts = []
    final = []
    done = []
    for entry in db.execute(
        "select event from stream_events where attempt=? order by id", (aid,)
    ):
        try:
            event = json.loads(entry["event"])
        except (ValueError, RecursionError):
            continue
        if not isinstance(event, dict):
            continue
        kind = event.get("type")
        if kind == "response.output_text.delta" and isinstance(event.get("delta"), str):
            parts.append(event["delta"])
        if kind == "response.output_text.done" and isinstance(event.get("text"), str):
            done.append(event["text"])
        if kind in ("response.completed", "response.incomplete", "response.failed"):
            response = event.get("response")
            if isinstance(response, dict) and isinstance(response.get("output"), list):
                for item in response["output"]:
                    if isinstance(item, dict) and isinstance(item.get("content"), list):
                        final.extend(
                            p["text"]
                            for p in item["content"]
                            if isinstance(p, dict)
                            and p.get("type") == "output_text"
                            and isinstance(p.get("text"), str)
                        )
    return "".join(final or parts or done)


def interrupted(db, aid, detail):
    row = db.get("responses", aid)
    raw = body(db, aid)
    terminal = row["terminal"]
    last = db.rows(
        "select event from stream_events where attempt=? order by id desc limit 1", aid
    )
    if last:
        try:
            event = json.loads(last[0]["event"])
            terminal = event.get("type")
            usage = chatgpt.counters(event.get("response") or {})
            if usage:
                db.update_row("plan_attempts", aid, usage=dump(usage))
        except (ValueError, AttributeError, RecursionError):
            terminal = "Malformed event"
    if terminal == "response.completed" and not row["verified"]:
        # A crash can land between the terminal event commit and collector return.
        # Re-run the same model, status, output and delta checks without HTTP.
        lines = (
            line
            for item in db.execute(
                "select event from stream_events where attempt=? order by id", (aid,)
            )
            for line in ("data: " + item["event"], "")
        )
        try:
            raw, _ = chatgpt.collect(lines, Event(), {})
        except chatgpt.Issue:
            pass
        else:
            db.update_row("responses", aid, verified=1)
    db.update_row(
        "responses", aid, state="Validation failed", raw=raw, terminal=terminal
    )
    db.add(
        "response_checks", attempt=aid, operation="Interrupted", errors=dump([detail])
    )


def record(db, aid, operation, errors, recovered=None):
    links = db.rows("select task from response_units where attempt=?", aid)
    state = "Validation failed" if errors else "Received"
    if links:
        state = "Partially recovered" if errors else "Candidate ready"
    db.update_row("responses", aid, state=state)
    db.add(
        "response_checks",
        attempt=aid,
        operation=operation,
        errors=dump(errors),
        recovered=dump(recovered) if recovered is not None else None,
    )


def notes(raw, expected):
    """Render even invalid sections, projecting only known educational fields."""
    try:
        rows, _ = academic.decode(raw, True)
    except (ValueError, RecursionError):
        return []
    result = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = row.get("sectionId")
        blocks = []
        mapped = set()
        for b in row.get("blocks", []) if isinstance(row.get("blocks"), list) else []:
            if not isinstance(b, dict):
                continue
            copies = {}
            content = b.get("content")
            if isinstance(content, dict):
                for lang in ("en", "or"):
                    v = content.get(lang)
                    if isinstance(v, dict):
                        copies[lang] = {
                            "text": v.get("text", ""),
                            "choices": v.get("choices")
                            if isinstance(v.get("choices"), list)
                            else [],
                            "rows": [r for r in v["rows"] if isinstance(r, list)]
                            if isinstance(v.get("rows"), list)
                            else [],
                        }
            ids = b.get("sourceIds") if isinstance(b.get("sourceIds"), list) else []
            if b.get("origin") == "source":
                mapped.update(n for n in ids if type(n) is int)
            blocks.append(dict(b, content=copies, sourceIds=ids))
        ids = expected.get(key, []) if type(key) is int else []
        result.append(
            {
                "key": key,
                "blocks": blocks,
                "covered": len(mapped.intersection(ids)),
                "total": len(ids),
                "missing": [n for n in ids if n not in mapped],
                "unresolved": row.get("unresolved"),
                "findings": row.get("findings"),
            }
        )
    return result


def context(db, params):
    offset = int(params["offset"][:8]) if params.get("offset", "").isdecimal() else 0
    query = """select c.id,c.kind,c.chapter,c.state,c.detail,c.prefs,
        json_extract(c.packet,'$.keys') as sections, ch.en,ch.odia,
        a.id aid,a.state outcome,a.usage,a.duration,a.detail message,a.created,r.state phase,r.terminal,r.verified
        from plan_calls c left join plan_attempts a on a.call_id=c.id
        left join responses r on r.id=a.id left join chapters ch on ch.id=c.chapter
        """
    page = db.rows(query + " order by a.id desc,c.id limit 51 offset ?", offset)
    requests = page[:50]
    if params.get("call"):
        # An explicit deep link remains readable outside the current page.
        selected = db.rows(
            query + " where c.id=? order by a.id desc", int(params["call"])
        )
        requests = selected + [r for r in requests if r["id"] != int(params["call"])]

    if not requests:
        return {"requests": []}
    target = int(params.get("call") or requests[0]["id"])
    attempt = int(params.get("attempt") or 0)
    row = next(
        (
            r
            for r in requests
            if r["id"] == target and (not attempt or attempt == r["aid"])
        ),
        None,
    )
    require(row, "Unknown request.")
    aid = row["aid"]
    raw = body(db, aid) if row["phase"] else ""
    packet = json.loads(db.get("plan_calls", target)["packet"])
    expected = {
        s["sectionId"]: [x["id"] for x in s["sources"]]
        for s in json.loads(packet.get("prompt", "{}")).get("sections", [])
    }
    links = db.rows(
        """select l.task,l.unit,u.state,u.result_version,t.version,t.academic,t.translated,t.stale
        from response_units l join ai_units u on u.id=l.unit join tasks t on t.id=l.task where l.attempt=?""",
        aid,
    )
    for link in links:
        if (
            link["state"] == "Applied"
            and link["version"] == link["result_version"]
            and not link["stale"]
            and link["academic"]
            and link["translated"]
        ):
            link["state"] = "Approved"
    if (
        links
        and len(links) == len(expected)
        and all(l["state"] == "Approved" for l in links)
    ):
        row["phase"] = "Approved"
    return {
        "requests": requests,
        "history_offset": offset,
        "older": len(page) > 50,
        "selected": row,
        "usage": json.loads(row["usage"] or "{}"),
        "raw": raw,
        "expected": expected,
        "notes": notes(raw, expected) if raw and expected else [],
        "links": links,
        "checks": db.rows(
            "select * from response_checks where attempt=? order by id desc", aid
        ),
    }
