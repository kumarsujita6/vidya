"""Read PDF text baselines in glyph space. Preserve the original extractor order."""

import json
import math
from collections import defaultdict

from .database import dump


def angle(char):
    a, b, c, d, *_ = char.get("matrix", (1, 0, 0, 1))
    degrees = math.degrees(math.atan2(b, a)) % 360
    nearest = round(degrees / 90) * 90
    if abs(degrees - nearest) > 2 or a * d - b * c <= 0:
        return -1
    return nearest % 360


def runs(page):
    groups = defaultdict(list)
    for ch in page.chars:
        rotation = angle(ch)
        if rotation:
            baseline = ch["matrix"][4 if rotation in (90, 270) else 5]
            groups[rotation, round(baseline)].append(ch)
    for (rotation, _), chars in groups.items():
        vertical = rotation in (90, 270)
        axis = "top" if vertical else "x0"
        end = "bottom" if vertical else "x1"
        chars.sort(key=lambda x: x[axis])
        segments = [[]]
        for ch in chars:
            if segments[-1] and ch[axis] - segments[-1][-1][end] > 18:
                segments.append([])
            segments[-1].append(ch)
        for group in segments:
            box = [
                round(f(c[k] for c in group) / dim * 100, 3)
                for k, f, dim in [
                    ("x0", min, page.width),
                    ("top", min, page.height),
                    ("x1", max, page.width),
                    ("bottom", max, page.height),
                ]
            ]
            original = "".join(c["text"] for c in group)
            if not original.strip():
                continue
            uncertain = rotation < 0 or any(
                "(cid:" in c["text"] or "\ufffd" in c["text"] for c in group
            )
            reverse = rotation in (90, 180)
            ordered = group[::-1] if reverse else group
            words = []
            for i, ch in enumerate(ordered):
                if i:
                    prev = ordered[i - 1]
                    gap = prev[axis] - ch[end] if reverse else ch[axis] - prev[end]
                    if gap > 2 and not ch["text"].isspace():
                        words.append(" ")
                words.append(ch["text"])
            category = (
                "vertical margin"
                if vertical and (box[2] < 18 or box[0] > 82)
                else "rotated label"
            )
            if "".join(words).strip().lower() == "chapter":
                category = "chapter title label"
            yield {
                "angle": rotation,
                "original": original,
                "box": dump(box),
                "reconstructed": original if uncertain else "".join(words).strip(),
                "category": "uncertain orientation" if uncertain else category,
            }


def capture(db, key, page):
    records = list(runs(page))
    for r in records:
        db.execute(
            "insert or ignore into oriented_lines(page,angle,box,original,reconstructed,category) values(?,?,?,?,?,?)",
            (
                key,
                r["angle"],
                r["box"],
                r["original"],
                r["reconstructed"],
                r["category"],
            ),
        )
    return records


def backfill(db, doc, path):
    import pdfplumber

    missing = db.rows(
        """select id,num from pages where doc=? and image is not null and reconstruction_version<3
                      and not exists(select 1 from oriented_lines where page=pages.id)""",
        doc,
    )
    if missing:
        with pdfplumber.open(path, pages=[p["num"] for p in missing]) as pdf:
            ids = {r["num"]: r["id"] for r in missing}
            for page in pdf.pages:
                capture(db, ids[page.page_number], page)
                page.close()
    groups = defaultdict(dict)
    for row in db.rows(
        "select o.* from oriented_lines o join pages p on p.id=o.page where p.doc=? and category='vertical margin'",
        doc,
    ):
        x, y, r, b = json.loads(row["box"])
        matched = []
        for item in db.rows(
            "select id,box from inventory where page=? and box is not null", row["page"]
        ):
            a, t, c, d = json.loads(item["box"])
            if x - 0.5 <= a and c <= r + 0.5 and y - 0.5 <= t and d <= b + 0.5:
                matched.append(item["id"])
        if matched:
            groups[row["reconstructed"]][row["page"]] = matched
    for pattern, hits in groups.items():
        if len(hits) >= 2 and not db.rows(
            "select id from header_footer_candidates where doc=? and pattern=?",
            doc,
            pattern,
        ):
            db.add(
                "header_footer_candidates",
                doc=doc,
                pattern=pattern,
                position="side margin",
                page_count=len(hits),
                item_ids=dump([i for ids in hits.values() for i in ids]),
                status="Proposed",
            )


def figure_hint(box, number):
    x, y, r, b = box
    w, h = r - x, b - y
    if w * h > 6500:
        return "Possible decorative background"
    if number == 1 and b < 35 and w > 25:
        return "Possible chapter title artwork"
    if max(w, h) < 17 and 0.7 * h < w < 1.8 * h:
        return "Possible QR or logo · inspect manually"
    return "Scientific or mathematical illustration · verify labels"
