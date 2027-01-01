"""Read-only layout overlays. Keep ownership and original evidence intact."""

import json
import re

from . import recovery


def text(row):
    return (row.get("corrected") or row.get("original") or "").strip()


def bounds(row):
    return json.loads(row["box"]) if row.get("box") else [0, 0, 100, 100]


def side(db, row):
    """Identify only exact subtitle suffixes supported by local font geometry."""
    value = text(row)
    font = row.get("font") or ""
    if row.get("corrected") or not row.get("box"):
        return ""
    if value == "?" or (value.endswith(" ?") and "Bold" in font and "," in font):
        return "?"
    x, y, z, t = bounds(row)
    if "Bold" not in font:
        return ""
    if x > 54 and z - x < 32:
        return value
    if "," not in font or not row.get("doc"):
        return ""
    digest = db.get("documents", row["doc"])["digest"]
    if not re.fullmatch("[a-f0-9]{64}", digest):
        return ""
    path = db.root / "sources" / (digest + ".pdf")
    if not path.is_file():
        return ""
    w, h, _, chars = recovery.glyphs(path, path.stat().st_mtime_ns, row["num"])
    suffix = " ".join(
        "".join(
            c["text"]
            for c in chars
            if "Bold" in c["fontname"]
            and x <= 50 * (c["x0"] + c["x1"]) / w <= z
            and y <= 50 * (c["top"] + c["bottom"]) / h <= t
        ).split()
    )
    return suffix if suffix and value.endswith(" " + suffix) else ""


def lanes(db, rows):
    result = {}
    for row in rows:
        label = side(db, row)
        if label:
            result[row["id"]] = [text(row)[: -len(label)].strip(), label]
    return result


def unfinished(value):
    return bool(value and not re.search(r"""[.!?।…]["'”’)]*$""", value))


def bound(a, b):
    x, y = a["kind"], b["kind"]
    left, right = text(a), text(b)
    if any(
        a.get(k) and a[k] == b.get(k)
        for k in ("container_id", "virtual_group_id", "visual_group_id")
    ):
        return True
    if b.get("linked") == a.get("id", -1) or a.get("linked") == b.get("id", -1):
        return True
    if x in (
        "heading",
        "subheading",
        "definition",
        "theorem",
        "example",
        "experiment",
        "activity",
        "equation",
        "numerical example",
    ) or y in (
        "answer",
        "solution",
        "proof",
        "observation",
        "conclusion",
        "figure caption",
    ):
        return True
    if left.endswith((" ?", "-")) or right == "?" or left == "?":
        return True
    if x == "figure" or y == "figure":
        return (x == "figure" and right[:1].islower()) or (
            y == "figure" and unfinished(left)
        )
    return unfinished(left) and (
        right[:1].islower()
        or y in ("heading", "subheading")
        or a.get("num") != b.get("num")
    )


def groups(rows, budget):
    run = []
    cost = 0
    for row in rows:
        size = 80 + len(text(row).encode()) // 3
        if run and not bound(run[-1], row):
            major = (
                row["kind"] == "paragraph" and len(text(row)) > 100 and cost > 1800
            ) or row["kind"] in (
                "heading",
                "subheading",
                "activity",
                "experiment",
                "exercise question",
            )
            if (
                major
                or cost + size > budget
                or (cost > budget * 0.65 and row.get("num") != run[-1].get("num"))
            ):
                yield run
                run = []
                cost = 0
        run.append(row)
        cost += size
    if run:
        yield run


def describe(db, inventory, ids):
    idx = {r["id"]: i for i, r in enumerate(inventory)}
    a, b = idx[ids[0]], idx[ids[-1]]
    primary = [inventory[idx[i]] for i in ids]
    overlay = lanes(db, inventory[max(a - 5, 0) : b + 6])
    before = inventory[max(a - 5, 0) : a]
    after = inventory[b + 1 : b + 6]
    left = bool(before and (bound(before[-1], primary[0]) or ids[0] in overlay))
    right = bool(after and (bound(primary[-1], after[0]) or ids[-1] in overlay))
    before = before if left else before[-1:]
    after = after if right else after[:1]
    warnings = []
    seen = set()
    for row in primary:
        i = row["id"]
        value = text(row)
        if i in overlay:
            warnings.append(f"{i} check margin label and body order")
        if value.endswith("-"):
            warnings.append(f"{i} possible split word")
        if row["kind"] == "figure caption" and value in seen:
            warnings.append(f"{i} repeated caption")
        if (
            row.get("machine_class") in ("rotated_margin_header", "reversed_text")
            or row.get("box")
            and bounds(row)[2] == 0
        ):
            warnings.append(f"{i} verify rotation or off-page text")
        if row.get("box") and bounds(row)[2] - bounds(row)[0] < 4 and len(value) > 4:
            warnings.append(f"{i} possible vertical text")
        seen.add(value)
    if right or left:
        warnings.append("Check linked fragments across section boundaries")
    if unfinished(text(primary[-1])) and primary[-1]["kind"] != "figure":
        warnings.append(f"{ids[-1]} check final punctuation")
    context = [r for r in before + after if text(r) and r["kind"] != "figure"]
    return {
        "primary_source_ids": ids,
        "context_before_ids": [r["id"] for r in before],
        "context_after_ids": [r["id"] for r in after],
        "related_visual_ids": [
            r["id"] for r in before + primary + after if r["kind"] == "figure"
        ],
        "continuation_group_ids": sorted(
            {r["virtual_group_id"] for r in primary if r.get("virtual_group_id")}
        ),
        "boundary_confidence": "review" if warnings else "likely complete",
        "boundary_warnings": warnings,
        "bind_left": left,
        "bind_right": right,
        "lanes": overlay,
        "context": {r["id"]: text(r)[:420] for r in context},
    }


def project(sections):
    ids = {r["sourceId"] for s in sections for r in s["rows"]}
    context = {}
    lanes = {}
    for section in sections:
        meta = section.get("boundary", {})
        context.update(
            {i: t for i, t in meta.get("context", {}).items() if i not in ids}
        )
        lanes.update(meta.get("lanes", {}))
    return {
        "CONTEXT": context,
        "body_margin_by_id": {
            i: v for i, v in lanes.items() if i in ids or i in context
        },
    }
