"""Read-only suggestions. Never edit an inventory, a warning or a teacher decision."""

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import pdfplumber
from pdfplumber.utils import extract_text

from .database import require


@lru_cache(maxsize=64)
def geometry(path, stamp, num):
    with pdfplumber.open(path, pages=[num]) as pdf:
        p = pdf.pages[0]
        return p.width, p.height, p.cropbox or p.bbox


def project(box, width, height, crop):
    left, top, right, bottom = crop
    return [
        max(0, min(100, (n * dim - 100 * origin) / span))
        for n, dim, origin, span in zip(
            box,
            [width, height] * 2,
            [left, top] * 2,
            [right - left, bottom - top] * 2,
            strict=True,
        )
    ]


def union_image(db, figure, descriptor, item):
    if not figure["visual_group_id"]:
        return descriptor
    group = db.get("visual_groups", figure["visual_group_id"])
    ids = json.loads(group["member_figure_ids"])
    digest = db.get("documents", item["doc"])["digest"]
    pdf = db.root / "sources" / (digest + ".pdf")
    geo = (
        geometry(pdf, pdf.stat().st_mtime_ns, item["num"])
        if re.fullmatch("[a-f0-9]{64}", digest) and pdf.is_file()
        else None
    )
    if len(ids) < 2 and (
        not geo or figure["source_kind"] != "raster" or geo[2] == (0, 0, *geo[:2])
    ):
        return descriptor
    require(
        group["page"] == item["page"] and group["canonical_figure_id"] == figure["id"],
        "Check duplicate visual assignment.",
    )
    name = item["image"] + ".png"
    require(Path(name).name == name, "Unexpected image name.")
    path = db.root / "page_images" / name
    box = json.loads(group["bbox"])
    require(
        0 <= box[0] < box[2] <= 100 and 0 <= box[1] < box[3] <= 100,
        "Check tiled visual bounds.",
    )
    for key in ids:
        f = db.get("figures", key)
        require(
            f["page"] == item["page"]
            and f["x0"] >= box[0] - 0.002
            and f["x1"] <= box[2] + 0.002
            and f["top"] >= box[1] - 0.002
            and f["bottom"] <= box[3] + 0.002,
            "Incomplete tiled image.",
        )
    return {
        **descriptor,
        "path": name,
        "bytes": path.stat().st_size,
        "union": project(box, *geo) if geo else box,
        "tiles": ids,
    }


def norm(text):
    return re.sub(r"\s", "", unicodedata.normalize("NFKC", text))


@lru_cache(maxsize=16)
def glyphs(path, stamp, num):
    with pdfplumber.open(path, pages=[num]) as pdf:
        p = pdf.pages[0]
        unique = p.dedupe_chars(tolerance=0.35, extra_attrs=("fontname", "size"))
        return p.width, p.height, p.chars, unique.chars


def suggestion(db, it):
    if not it.get("box") or it["corrected"] or it["status"] == "Reviewed":
        return None
    box = json.loads(it["box"])
    off = box[0] == box[2] == 0
    if not off and len(re.findall(r"([a-zA-Z])\1", it["original"])) < 6:
        return None
    doc = db.get("documents", it["doc"])
    if not re.fullmatch("[a-f0-9]{64}", doc["digest"]):
        return None
    path = db.root / "sources" / (doc["digest"] + ".pdf")
    if not path.is_file():
        return None
    w, h, chars, unique = glyphs(path, path.stat().st_mtime_ns, it["num"])

    def inside(c):
        x = 100 * (c["x0"] + c["x1"]) / 2 / w
        y = 100 * (c["top"] + c["bottom"]) / 2 / h
        return box[1] <= y <= box[3] and (c["x1"] < 0 if off else box[0] <= x <= box[2])

    kept = [c for c in unique if inside(c)]
    if not kept:
        return None
    if off:
        matches = [
            r
            for r in db.rows(
                "select id,original,box from inventory where chapter=? and doc=? and num=? and box is not null",
                it["chapter"],
                it["doc"],
                it["num"] - 1,
            )
            if norm(it["original"]) in norm(r["original"])
            and json.loads(r["box"])[0] > 0
        ]
        return {
            "offPage": True,
            "previousPageMatch": matches[0]["id"] if len(matches) == 1 else None,
            "verify": True,
        }
    removed = sum(inside(c) for c in chars) - len(kept)
    if removed < 6:
        return None
    # Subset fonts sometimes place a space inside a ligature's advance.
    ligatures = {
        (round(c["top"], 1), round(c["x0"], 1), round(c["x1"], 1))
        for c in kept
        if len(c["text"]) > 1
    }
    clean = [
        c
        for c in kept
        if not (
            c["text"] == " "
            and any(
                round(c["top"], 1) == y and x < c["x0"] < end - 0.5
                for y, x, end in ligatures
            )
        )
    ]
    text = " ".join(extract_text(clean).split())
    if len(text) < len(it["original"]) * 0.4:
        return None
    return {"coincidentGlyphs": removed, "verify": True, "text": text}
