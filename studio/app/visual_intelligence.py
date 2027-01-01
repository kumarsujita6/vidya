"""Canonical visual evidence classification, perceptual hashing, and deduplication."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

from PIL import Image

from .database import dump

VISUAL_CLASSES = (
    "full_page_background",
    "decorative_artwork",
    "academic_illustration",
    "instructional_diagram",
    "text_image",
    "qr_code",
    "publisher_logo",
    "repeated_graphic",
    "caption",
    "unknown_visual",
)

NON_ACADEMIC_VISUALS = {
    "full_page_background",
    "decorative_artwork",
    "qr_code",
    "publisher_logo",
    "repeated_graphic",
}


def bbox_area(box: tuple[float, float, float, float]) -> float:
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def bbox_intersection(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    x0 = max(a[0], b[0])
    y0 = max(a[1], b[1])
    x1 = min(a[2], b[2])
    y1 = min(a[3], b[3])
    return max(0.0, x1 - x0) * max(0.0, y1 - y0)


def bbox_iou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    inter = bbox_intersection(a, b)
    if inter <= 0:
        return 0.0
    union = bbox_area(a) + bbox_area(b) - inter
    return inter / union if union > 0 else 0.0


def bbox_containment(inner: tuple[float, float, float, float], outer: tuple[float, float, float, float]) -> float:
    area = bbox_area(inner)
    if area <= 0:
        return 0.0
    return bbox_intersection(inner, outer) / area


def average_hash(image_path: Path, size: int = 8) -> str:
    """Compute a compact perceptual average hash (64-bit hex) using Pillow."""
    if not image_path.is_file():
        return ""
    try:
        with Image.open(image_path) as img:
            gray = img.convert("L").resize((size, size))
            pixels = list(gray.get_flattened_data())
            mean = sum(pixels) / len(pixels)
            bits = "".join("1" if p >= mean else "0" for p in pixels)
            return f"{int(bits, 2):0{size * size // 4}x}"
    except OSError:
        return ""


def hamming_distance(a: str, b: str) -> int:
    if not a or not b or len(a) != len(b):
        return 999
    return (int(a, 16) ^ int(b, 16)).bit_count()


def _looks_like_qr(image_path: Path, w_pct: float, h_pct: float) -> bool:
    if w_pct <= 0 or h_pct <= 0:
        return False
    ratio = w_pct / h_pct
    if not (0.76 <= ratio <= 1.32) or max(w_pct, h_pct) > 18.5:
        return False
    if not image_path.is_file():
        return False
    try:
        with Image.open(image_path) as img:
            gray = img.convert("L").resize((48, 48))
            pixels = list(gray.get_flattened_data())
            dark = sum(1 for p in pixels if p < 120) / len(pixels)
            bright = sum(1 for p in pixels if p > 210) / len(pixels)
            # QR codes are crisp bimodal black-and-white matrices.
            if dark >= 0.18 and bright >= 0.35 and (dark + bright) >= 0.72:
                transitions = 0
                for y in range(48):
                    row = pixels[y * 48 : (y + 1) * 48]
                    for x in range(47):
                        if (row[x] < 128) != (row[x + 1] < 128):
                            transitions += 1
                return transitions >= 240
    except OSError:
        return False
    return False


def _has_text_overlap(box: tuple[float, float, float, float], text_boxes: list[tuple[float, float, float, float]]) -> int:
    return sum(1 for tb in text_boxes if bbox_containment(tb, box) >= 0.5)


def _find_nearby_caption(fig_box: tuple[float, float, float, float], caption_items: list[dict]) -> str:
    best = ""
    best_dist = 18.0
    for cap in caption_items:
        if not cap.get("box"):
            continue
        try:
            cx0, ctop, cx1, cbot = json.loads(cap["box"])
        except (TypeError, ValueError):
            continue
        horiz_overlap = min(fig_box[2], cx1) - max(fig_box[0], cx0)
        if horiz_overlap < -12.0:
            continue
        dist = min(abs(ctop - fig_box[3]), abs(fig_box[1] - cbot))
        if dist <= best_dist:
            best_dist = dist
            best = (cap.get("corrected") or cap.get("original") or "").strip()
    return best


def _are_touching_tiles(a: tuple[float, float, float, float], b: tuple[float, float, float, float], tol: float = 0.35) -> bool:
    """True when two raster image slices touch seamlessly (edge gap <= tol%) sharing an axis span."""
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    # Horizontally adjacent tiles with vertical overlap >= 60% of the shorter tile.
    h_gap = max(bx0 - ax1, ax0 - bx1)
    v_overlap = min(ay1, by1) - max(ay0, by0)
    min_h = max(0.1, min(ay1 - ay0, by1 - by0))
    if -0.8 <= h_gap <= tol and v_overlap / min_h >= 0.60:
        return True
    # Vertically stacked tiles with horizontal overlap >= 60% of the narrower tile.
    v_gap = max(by0 - ay1, ay0 - by1)
    h_overlap = min(ax1, bx1) - max(ax0, bx0)
    min_w = max(0.1, min(ax1 - ax0, bx1 - bx0))
    return -0.8 <= v_gap <= tol and h_overlap / min_w >= 0.60


def _union_box(boxes: list[tuple[float, float, float, float]]) -> tuple[float, float, float, float]:
    return (
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    )


def analyze_document_visuals(db, doc_id: int) -> dict:
    """Classify all figures in a document, deduplicate repeated backgrounds and nested overlaps."""
    pages = db.rows("select id, num from pages where doc=? order by num", doc_id)
    if not pages:
        return {"total_figures": 0, "canonical_groups": 0, "non_academic": 0, "academic": 0, "uncertain": 0}

    fig_dir = db.root / "page_images/figures"
    all_figs: list[dict] = []
    page_text_boxes: dict[int, list[tuple[float, float, float, float]]] = {}
    page_captions: dict[int, list[dict]] = {}

    for p in pages:
        pid = p["id"]
        tboxes = []
        caps = []
        for it in db.rows("select id, kind, original, corrected, box from inventory where page=?", pid):
            if it["kind"] == "figure" or not it["box"]:
                continue
            try:
                tb = tuple(json.loads(it["box"]))
            except (TypeError, ValueError):
                continue
            if len(tb) == 4:
                tboxes.append(tb)
            txt = (it["corrected"] or it["original"] or "").strip()
            if it["kind"] == "figure caption" or re.match(r"^(?:fig(?:ure)?\.?\s*\d|a\s+\w+\s+region|diagram)", txt, re.IGNORECASE):
                caps.append(it)
        page_text_boxes[pid] = tboxes
        page_captions[pid] = caps

        for f in db.rows("select * from figures where page=? order by id", pid):
            box = (float(f["x0"]), float(f["top"]), float(f["x1"]), float(f["bottom"]))
            coverage = round(bbox_area(box) / 100.0, 2)  # percentage of page area (0..100)
            phash = f.get("image_phash") or (average_hash(fig_dir / f["image_file"]) if f.get("image_file") else "")
            all_figs.append({**f, "box": box, "coverage": coverage, "phash": phash, "page_num": p["num"]})

    if not all_figs:
        return {"total_figures": 0, "canonical_groups": 0, "non_academic": 0, "academic": 0, "uncertain": 0}

    # Detect cross-page repetition by rounded bbox+dimensions OR perceptual hash similarity.
    bbox_pages: dict[tuple, set[int]] = defaultdict(set)
    for f in all_figs:
        sig = (
            round(f["x0"], 0),
            round(f["top"], 0),
            round(f["x1"], 0),
            round(f["bottom"], 0),
            f["width"] // 8,
            f["height"] // 8,
        )
        bbox_pages[sig].add(f["page"])
        f["bbox_sig"] = sig

    # Map perceptual hash clusters across distinct pages.
    phash_pages: dict[int, set[int]] = {}
    for f in all_figs:
        pages_hit = {f["page"]}
        if f["phash"]:
            for other in all_figs:
                if other["page"] != f["page"] and other["phash"] and hamming_distance(f["phash"], other["phash"]) <= 4:
                    pages_hit.add(other["page"])
        phash_pages[f["id"]] = pages_hit

    db.execute("delete from visual_groups where doc=?", (doc_id,))
    classified_by_page: dict[int, list[dict]] = defaultdict(list)

    for f in all_figs:
        box = f["box"]
        w_pct = box[2] - box[0]
        h_pct = box[3] - box[1]
        coverage = f["coverage"]
        rep_pages = max(len(bbox_pages[f["bbox_sig"]]), len(phash_pages[f["id"]]))
        f["repeated_pages"] = rep_pages
        caption = (f.get("caption") or "").strip() or _find_nearby_caption(box, page_captions[f["page"]])
        f["detected_caption"] = caption
        text_hits = _has_text_overlap(box, page_text_boxes[f["page"]])
        img_path = fig_dir / f["image_file"] if f.get("image_file") else Path("__missing__")

        if coverage >= 62.0 or (w_pct >= 84.0 and h_pct >= 75.0):
            vclass = "full_page_background"
            reason = f"Covers {coverage:.0f}% of page area"
            conf = "High"
        elif rep_pages >= 2 and coverage >= 35.0:
            vclass = "full_page_background"
            reason = f"Identical background/watermark repeated across {rep_pages} pages ({coverage:.0f}%)"
            conf = "High"
        elif rep_pages >= 2 and w_pct <= 16.0 and h_pct <= 12.0:
            vclass = "publisher_logo"
            reason = f"Small graphic repeated across {rep_pages} pages"
            conf = "Medium"
        elif rep_pages >= 2:
            vclass = "repeated_graphic"
            reason = f"Repeated visual element across {rep_pages} pages"
            conf = "High"
        elif f["page_num"] == 1 and box[3] <= 29.0 and w_pct >= 78.0:
            vclass = "decorative_artwork"
            reason = "Full-width chapter opening banner artwork"
            conf = "High"
        elif _looks_like_qr(img_path, w_pct, h_pct):
            vclass = "qr_code"
            reason = "Square high-contrast bimodal matrix resembling a QR code"
            conf = "Medium"
        elif w_pct <= 10.0 and h_pct <= 8.0 and not caption:
            vclass = "decorative_artwork"
            reason = "Small uncaptioned ornament/icon"
            conf = "Medium"
        elif f["source_kind"] == "vector" and text_hits >= 1:
            vclass = "instructional_diagram"
            reason = f"Vector diagram containing {text_hits} text label(s)"
            conf = "Medium"
        elif text_hits >= 4 and coverage >= 20.0 and not caption:
            vclass = "text_image"
            reason = f"Large region overlapping {text_hits} text items; inspect for diagram vs background"
            conf = "Low"
        elif caption or (w_pct >= 14.0 and h_pct >= 10.0):
            vclass = "academic_illustration"
            reason = "Caption linked" if caption else "Distinct academic-sized visual region"
            conf = "Medium" if caption else "Low"
        else:
            vclass = "unknown_visual"
            reason = "Ambiguous visual region"
            conf = "Low"

        f["visual_class"] = vclass
        f["reason"] = reason
        f["conf"] = conf
        classified_by_page[f["page"]].append(f)

    # Group overlapping/nested AND seamlessly touching tiled strips per page into canonical visual groups.
    groups_created = 0
    academic_count = 0
    non_academic_count = 0
    uncertain_count = 0

    for pid, page_figs in classified_by_page.items():
        used: set[int] = set()
        for f in page_figs:
            if f["id"] in used:
                continue
            members = [f]
            used.add(f["id"])
            if f["visual_class"] not in ("full_page_background", "repeated_graphic", "qr_code"):
                # Flood-fill touching tiles and overlapping duplicates on the same page.
                changed = True
                while changed:
                    changed = False
                    for other in page_figs:
                        if other["id"] in used or other["visual_class"] in ("full_page_background", "repeated_graphic", "qr_code"):
                            continue
                        for m in list(members):
                            iou = bbox_iou(m["box"], other["box"])
                            contain_a = bbox_containment(other["box"], m["box"])
                            contain_b = bbox_containment(m["box"], other["box"])
                            overlap_dup = iou >= 0.55 or (max(contain_a, contain_b) >= 0.85 and abs(m["coverage"] - other["coverage"]) <= 25.0)
                            tiled_strip = m["source_kind"] == other["source_kind"] == "raster" and _are_touching_tiles(m["box"], other["box"])
                            if overlap_dup or tiled_strip:
                                members.append(other)
                                used.add(other["id"])
                                changed = True
                                break
            union_b = _union_box([m["box"] for m in members])
            union_cov = round(bbox_area(union_b) / 100.0, 2)
            # If tiled slices together form an academic-sized illustration, upgrade unknown tiles honestly.
            has_academic_member = any(m["visual_class"] in ("academic_illustration", "instructional_diagram") for m in members)
            group_caption = next((m["detected_caption"] for m in members if m["detected_caption"]), "")
            # Pick canonical member: prefer captioned or largest non-background figure.
            canonical = max(
                members,
                key=lambda m: (bool(m["detected_caption"]), m["coverage"] if m["visual_class"] not in NON_ACADEMIC_VISUALS else -1.0, m["width"] * m["height"]),
            )
            group_class = canonical["visual_class"]
            group_reason = canonical["reason"]
            if len(members) > 1:
                if has_academic_member or union_cov >= 5.0:
                    group_class = "academic_illustration"
                group_reason = f"Merged {len(members)} overlapping/tiled raster slices ({union_cov:.1f}% page)"
            group_id = db.add(
                "visual_groups",
                doc=doc_id,
                page=pid,
                canonical_figure_id=canonical["id"],
                member_figure_ids=dump([m["id"] for m in members]),
                visual_class=group_class,
                page_coverage=union_cov if len(members) > 1 else canonical["coverage"],
                repeated_pages=canonical["repeated_pages"],
                bbox=dump([round(v, 3) for v in union_b]),
                caption=group_caption,
                confidence=canonical["conf"],
                reason=group_reason,
            )
            groups_created += 1
            if group_class in NON_ACADEMIC_VISUALS:
                non_academic_count += 1
            elif group_class in ("academic_illustration", "instructional_diagram"):
                academic_count += 1
            else:
                uncertain_count += 1

            for m in members:
                is_canon = 1 if m["id"] == canonical["id"] else 0
                db.update_row(
                    "figures",
                    m["id"],
                    visual_class=group_class if len(members) > 1 and m["visual_class"] == "unknown_visual" else m["visual_class"],
                    visual_group_id=group_id,
                    is_canonical=is_canon,
                    image_phash=m["phash"],
                    page_coverage=m["coverage"],
                    caption=m["caption"] or group_caption,
                )
                if m.get("item_id"):
                    db.update_row("items", m["item_id"], visual_group_id=group_id)

    return {
        "total_figures": len(all_figs),
        "canonical_groups": groups_created,
        "academic": academic_count,
        "non_academic": non_academic_count,
        "uncertain": uncertain_count,
        "deduplicated_copies": len(all_figs) - groups_created,
    }
