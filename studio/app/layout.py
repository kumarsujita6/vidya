"""Deterministic layout analysis, reading order, paragraph reconstruction, figures, tables, math & chapters."""

from __future__ import annotations

import itertools
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

from .database import dump

RECONSTRUCTION_VERSION = 3

FIGURE_STATUSES = (
    "Figure detected",
    "Figure extracted",
    "Caption linked",
    "Explanation pending",
    "Asset prepared",
    "Android rendering pending",
)

CHAPTER_ROLES = (
    "front_matter",
    "preface",
    "contents",
    "chapter",
    "exercise",
    "appendix",
    "glossary",
    "references",
    "answer_key",
)

MATH_SYMBOL_RE = re.compile(
    r"[±×÷√∑∏∫πθαβγΔλμΩ°≤≥≠≈∞→⇌↔∈∉∪∩∠⊥∥]|(?<!\w)[a-zA-Z0-9]\s*[=^]\s*[-+a-zA-Z0-9(\\]|\d/\d|\d+\s*[×÷+\-]\s*\d+|H2O|CO2|SO4|NaCl"
)
CAPTION_RE = re.compile(r"^(?:fig(?:ure)?\.?\s*\d+(?:\.\d+)*|diagram\s*\d+)", re.IGNORECASE)
ACTIVITY_START_RE = re.compile(
    r"^(?:activity|experiment|worked\s+example|example|did\s+you\s+know|information\s+box|additional\s+facts?|teacher(?:'s)?\s+note|note\s*:|remember\s*:|key\s+idea)\b[\s:.\-]*(\d+(?:\.\d+)*)?",
    re.IGNORECASE,
)
EXERCISE_RE = re.compile(r"^(?:exercises?|review\s+questions?|summary|what\s+you\s+have\s+learnt|let\s+us\s+practise)\b", re.IGNORECASE)
LIST_MARKER_RE = re.compile(r"^(?:\(\s*[a-zivx0-9]+\s*\)|[a-z0-9]+[.)]|[•▪◦\-–*])\s+", re.IGNORECASE)
QUESTION_NUM_RE = re.compile(r"^(?:q\.?\s*\d+|\d+[.)]\s+)", re.IGNORECASE)
CHAPTER_HEADING_RE = re.compile(
    r"^(?:chapter|unit|lesson)\s+(\d+|[ivx]+)\b[:.\-\s]*(.*)$",
    re.IGNORECASE,
)
SENTENCE_END_RE = re.compile(r"[.?!।:;\"')\]”’]$")


@dataclass
class RawLine:
    line_index: int
    text: str
    x0: float  # 0..100 normalized
    top: float
    x1: float
    bottom: float
    font_name: str
    font_size: float
    is_bold: bool
    column_idx: int = 0
    extraction_method: str = "pdfplumber"

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return max(0.5, self.bottom - self.top)

    @property
    def center_x(self) -> float:
        return (self.x0 + self.x1) / 2.0

    def box(self) -> list[float]:
        return [round(self.x0, 3), round(self.top, 3), round(self.x1, 3), round(self.bottom, 3)]


@dataclass
class ReconstructedBlock:
    kind: str
    text: str
    box: list[float]
    font: str
    confidence: str
    raw_line_indices: list[int] = field(default_factory=list)
    column_idx: int = 0
    page_refs: list[int] = field(default_factory=list)
    extraction_method: str = "reconstructed"
    has_math: bool = False
    activity_label: str = ""
    table_rows: list[list[str]] | None = None
    uncertain_merges: bool = False


def _norm_box(obj: dict[str, Any], page_w: float, page_h: float) -> tuple[float, float, float, float]:
    w = max(1.0, float(page_w))
    h = max(1.0, float(page_h))
    return (
        max(0.0, min(100.0, float(obj["x0"]) / w * 100.0)),
        max(0.0, min(100.0, float(obj["top"]) / h * 100.0)),
        max(0.0, min(100.0, float(obj["x1"]) / w * 100.0)),
        max(0.0, min(100.0, float(obj["bottom"]) / h * 100.0)),
    )


def _detect_sub_super_script(chars: list[dict[str, Any]]) -> bool:
    if len(chars) < 3:
        return False
    sizes = [float(c.get("size", 0)) for c in chars if str(c.get("text", "")).strip()]
    tops = [float(c.get("top", 0)) for c in chars if str(c.get("text", "")).strip()]
    if len(sizes) < 3:
        return False
    base_size = max(sizes)
    if base_size <= 0:
        return False
    base_top = min(t for t, s in zip(tops, sizes) if s >= base_size * 0.92)
    for t, s in zip(tops, sizes):
        if 0 < s <= base_size * 0.80 and abs(t - base_top) >= base_size * 0.14:
            return True
    return False


def is_math_suspect(text: str, has_sub_super: bool = False) -> bool:
    if has_sub_super:
        return True
    return bool(MATH_SYMBOL_RE.search(text))


def classify_text(text: str, font_size: float, is_bold: bool = False, has_math: bool = False) -> str:
    stripped = text.strip()
    lower = stripped.lower()
    if re.match(r"^(?:let us (?:explore|investigate|try)|activity\s*\d)",lower):
        return "activity"
    if re.match(r"^(?:exercise|practice)\s*\d+[.:)]",lower):
        return "exercise question"
    if lower.startswith(("fun fact", "more to know", "think about")):
        return "information box"
    if CAPTION_RE.match(stripped):
        return "figure caption"
    if re.match(r"^(?:activity|experiment)\b", lower):
        return "activity" if lower.startswith("activity") else "experiment"
    if re.match(r"^(?:worked\s+example|example)\b", lower):
        return "example"
    if re.match(r"^observation\b", lower):
        return "observation"
    if re.match(r"^definition\b", lower):
        return "definition"
    if re.match(r"^conclusion\b", lower):
        return "conclusion"
    if re.match(r"^(?:summary|what\s+you\s+have\s+learnt)\b", lower):
        return "summary"
    if re.match(r"^table\s*\d*", lower):
        return "table"
    if re.match(r"^footnote\b", lower):
        return "footnote"
    if re.match(r"^equation\b", lower):
        return "equation"
    if re.match(r"^(?:remember|note\s*:|key\s+idea|did\s+you\s+know|information\s+box|teacher)", lower):
        return "information box"
    if EXERCISE_RE.match(stripped):
        return "heading"
    if stripped.endswith("?"):
        return "in-text question"
    if QUESTION_NUM_RE.match(stripped) and (
        "?" in stripped
        or any(
            kw in lower
            for kw in ("explain", "define", "find", "name ", "list ", "state ", "write ", "why ", "how ")
        )
    ):
        return "exercise question"
    if "|" in stripped or stripped.count("   ") > 1:
        return "table"
    if has_math or ("=" in stripped and len(stripped) < 90):
        return "equation"
    if font_size >= 16 or (is_bold and len(stripped) < 90 and not stripped.endswith(".")):
        return "heading"
    return "paragraph"


def _split_line_at_column_gutters(line: dict[str, Any], page_w: float) -> list[tuple[str, dict[str, Any], list[dict[str, Any]]]]:
    """Split a pdfplumber text line into separate segments wherever a wide column gutter appears."""
    chars = line.get("chars") or []
    non_space = [c for c in chars if str(c.get("text", "")).strip()]
    if len(non_space) < 2:
        t = line.get("text", "").strip()
        return [(t, line, chars)] if t else []

    max_size = max((float(c.get("size", 0)) for c in non_space), default=11.0)
    gutter_threshold = max(24.0, page_w * 0.042, max_size * 2.5)

    segments: list[list[dict[str, Any]]] = [[chars[0]]]
    prev_visible = chars[0] if str(chars[0].get("text", "")).strip() else None
    for ch in chars[1:]:
        is_vis = bool(str(ch.get("text", "")).strip())
        if is_vis and prev_visible is not None:
            gap = float(ch.get("x0", 0)) - float(prev_visible.get("x1", 0))
            if gap >= gutter_threshold:
                segments.append([ch])
                prev_visible = ch
                continue
        segments[-1].append(ch)
        if is_vis:
            prev_visible = ch

    if len(segments) == 1:
        t = line.get("text", "").strip()
        return [(t, line, chars)] if t else []

    result = []
    for seg_chars in segments:
        vis = [c for c in seg_chars if str(c.get("text", "")).strip()]
        if not vis:
            continue
        # Reconstruct text inserting spaces for ordinary word gaps.
        parts = [str(vis[0].get("text", ""))]
        for prev_c, curr_c in itertools.pairwise(vis):
            gap = float(curr_c.get("x0", 0)) - float(prev_c.get("x1", 0))
            if gap > max(1.2, float(prev_c.get("size", 10)) * 0.18):
                parts.append(" ")
            parts.append(str(curr_c.get("text", "")))
        seg_text = "".join(parts).strip()
        if not seg_text:
            continue
        seg_box = {
            "x0": min(float(c["x0"]) for c in vis),
            "top": min(float(c["top"]) for c in vis),
            "x1": max(float(c["x1"]) for c in vis),
            "bottom": max(float(c["bottom"]) for c in vis),
        }
        result.append((seg_text, seg_box, vis))
    return result


def extract_raw_lines(page) -> tuple[list[RawLine], dict[int, bool], str]:
    """Extract immutable raw line objects (splitting wide multi-column gutters) plus math flags."""
    pdf_lines = page.extract_text_lines() or []
    raw_lines: list[RawLine] = []
    math_flags: dict[int, bool] = {}
    suspect_encoding = False
    idx = 0
    for line in pdf_lines:
        for text, seg_box, chars in _split_line_at_column_gutters(line, float(page.width)):
            x0, top, x1, bottom = _norm_box(seg_box, page.width, page.height)
            size = max((float(c["size"]) for c in chars if c.get("size")), default=0.0)
            fonts = sorted({str(c["fontname"]) for c in chars if c.get("fontname")})
            bold = any("bold" in f.lower() or "bd" in f.lower() or "black" in f.lower() for f in fonts)
            if any(re.search(r"legacy|akruti|shree|kruti|sambad", f, re.IGNORECASE) for f in fonts):
                suspect_encoding = True
            math_flags[idx] = _detect_sub_super_script(chars)
            raw_lines.append(
                RawLine(
                    line_index=idx,
                    text=text,
                    x0=x0,
                    top=top,
                    x1=x1,
                    bottom=bottom,
                    font_name=", ".join(fonts),
                    font_size=round(size, 2),
                    is_bold=bold,
                )
            )
            idx += 1
    full_text = "\n".join(ln.text for ln in raw_lines)
    if re.search(r"\(cid:|[\ufffd\ue000-\uf8ff\x00-\x08]", full_text):
        suspect_encoding = True
    if not full_text.strip():
        state = "OCR REQUIRED"
    elif suspect_encoding or len(full_text.strip()) < 12:
        state = "MANUAL REVIEW REQUIRED"
    else:
        state = "Text available"
    return raw_lines, math_flags, state


def _box_inside(inner: tuple[float, float, float, float], outer: tuple[float, float, float, float], pad: float = 0.8) -> bool:
    cx = (inner[0] + inner[2]) / 2.0
    cy = (inner[1] + inner[3]) / 2.0
    return (outer[0] - pad <= cx <= outer[2] + pad) and (outer[1] - pad <= cy <= outer[3] + pad)


def detect_layout_and_order(lines: list[RawLine]) -> tuple[list[RawLine], str, list[dict[str, Any]]]:
    """Group lines into full-width and two-column vertical bands and assign reading order.

    Prevents alternating left/right line extraction on multi-column textbook pages.
    """
    if not lines:
        return [], "blank", []

    # Check whether a genuine two-column gutter exists (roughly x=43..57%).
    narrow_left = [ln for ln in lines if ln.x1 <= 52.5 and ln.width < 46.0]
    narrow_right = [ln for ln in lines if ln.x0 >= 47.5 and ln.width < 46.0]
    has_two_columns = len(narrow_left) >= 2 and len(narrow_right) >= 2

    if not has_two_columns:
        ordered = sorted(lines, key=lambda ln: (round(ln.top, 2), ln.x0))
        for ln in ordered:
            ln.column_idx = 0
        region = {
            "region_type": "column",
            "x0": round(min(ln.x0 for ln in ordered), 2),
            "top": round(min(ln.top for ln in ordered), 2),
            "x1": round(max(ln.x1 for ln in ordered), 2),
            "bottom": round(max(ln.bottom for ln in ordered), 2),
            "reading_order": 1,
            "confidence": "High",
            "meta": {"column": 0, "lines": len(ordered)},
        }
        return ordered, "single_column", [region]

    # Separate wide spans (headings, banners, full-width boxes) from column lines.
    # Compute midpoint split from actual left-column max x1 and right-column min x0.
    left_edge = max(ln.x1 for ln in narrow_left)
    right_edge = min(ln.x0 for ln in narrow_right)
    split_x = (left_edge + right_edge) / 2.0

    # Tag each line as wide (0), left (1), or right (2).
    tagged: list[tuple[int, RawLine]] = []
    for ln in lines:
        crosses_gutter = ln.x0 < split_x - 2.0 and ln.x1 > split_x + 2.0
        if crosses_gutter or ln.width >= 54.0:
            tagged.append((0, ln))
        elif ln.center_x < split_x:
            tagged.append((1, ln))
        else:
            tagged.append((2, ln))

    # Partition vertically into bands separated by full-width lines.
    tagged.sort(key=lambda pair: (pair[1].top, pair[1].x0))
    bands: list[tuple[str, list[tuple[int, RawLine]]]] = []
    col_buf: list[tuple[int, RawLine]] = []
    for tag, ln in tagged:
        if tag == 0:
            if col_buf:
                bands.append(("cols", col_buf))
                col_buf = []
            bands.append(("wide", [(0, ln)]))
        else:
            col_buf.append((tag, ln))
    if col_buf:
        bands.append(("cols", col_buf))

    ordered_lines: list[RawLine] = []
    regions: list[dict[str, Any]] = []
    has_wide = any(kind == "wide" for kind, _ in bands)
    layout_mode = "mixed" if has_wide else "two_column"
    order_num = 1
    for kind, items in bands:
        if kind == "wide":
            ln = items[0][1]
            ln.column_idx = 0
            ordered_lines.append(ln)
            regions.append(
                {
                    "region_type": "full_width",
                    "x0": round(ln.x0, 2),
                    "top": round(ln.top, 2),
                    "x1": round(ln.x1, 2),
                    "bottom": round(ln.bottom, 2),
                    "reading_order": order_num,
                    "confidence": "High",
                    "meta": {"lines": 1},
                }
            )
            order_num += 1
        else:
            left_group = sorted([ln for t, ln in items if t == 1], key=lambda x: (x.top, x.x0))
            right_group = sorted([ln for t, ln in items if t == 2], key=lambda x: (x.top, x.x0))
            for col_i, grp in ((1, left_group), (2, right_group)):
                if not grp:
                    continue
                for ln in grp:
                    ln.column_idx = col_i
                    ordered_lines.append(ln)
                regions.append(
                    {
                        "region_type": "column",
                        "x0": round(min(x.x0 for x in grp), 2),
                        "top": round(min(x.top for x in grp), 2),
                        "x1": round(max(x.x1 for x in grp), 2),
                        "bottom": round(max(x.bottom for x in grp), 2),
                        "reading_order": order_num,
                        "confidence": "Estimated",
                        "meta": {"column": col_i, "lines": len(grp), "split_x": round(split_x, 2)},
                    }
                )
                order_num += 1
    return ordered_lines, layout_mode, regions


def _cannot_merge(prev: RawLine, curr: RawLine, prev_kind: str, curr_kind: str, avg_height: float) -> bool:
    """Hard semantic and geometric guards preventing unrelated lines from merging."""
    if prev.column_idx != curr.column_idx:
        return True
    # Heading never merges with body text or another heading of different size.
    if prev_kind == "heading" or curr_kind == "heading":
        return True
    if prev_kind == "figure caption" or curr_kind == "figure caption":
        return True
    if prev_kind == "table" or curr_kind == "table":
        return True
    if prev_kind == "equation" or curr_kind == "equation":
        return True
    # Separate activity headers/labels, questions, and list items.
    if ACTIVITY_START_RE.match(curr.text) or EXERCISE_RE.match(curr.text):
        return True
    if LIST_MARKER_RE.match(curr.text) or QUESTION_NUM_RE.match(curr.text):
        return True
    if prev.text.rstrip().endswith("?") and curr.text.strip():
        return True
    # Font size/weight change signals distinct block.
    if prev.font_size > 0 and curr.font_size > 0 and abs(prev.font_size - curr.font_size) >= 1.5:
        return True
    if prev.is_bold != curr.is_bold and (len(prev.text) < 48 or len(curr.text) < 48):
        return True
    # Vertical gap check: wrapped lines sit within ~1.65x line height.
    line_h = max(avg_height, prev.height, curr.height, 1.2)
    vgap = curr.top - prev.bottom
    if vgap < -line_h * 0.5 or vgap > line_h * 1.15:
        return True
    # Strong sentence end + large vertical space or new indent starts a new paragraph.
    if SENTENCE_END_RE.search(prev.text.strip()):
        if vgap > line_h * 0.45:
            return True
        if curr.x0 - prev.x0 > 2.2:
            return True
    # Opposite horizontal columns/margins far apart should not merge.
    return abs(curr.x0 - prev.x0) > 8.0


def reconstruct_paragraphs(
    ordered_lines: list[RawLine],
    math_flags: dict[int, bool],
    page_num: int,
    skip_line_indices: set[int] | None = None,
) -> list[ReconstructedBlock]:
    """Deterministically group related lines into coherent paragraphs preserving raw line IDs."""
    skip = skip_line_indices or set()
    active = [ln for ln in ordered_lines if ln.line_index not in skip]
    if not active:
        return []

    heights = sorted(ln.height for ln in active)
    avg_h = heights[len(heights) // 2] if heights else 2.0

    groups: list[list[RawLine]] = [[active[0]]]
    prev_kind = classify_text(
        active[0].text,
        active[0].font_size,
        active[0].is_bold,
        is_math_suspect(active[0].text, math_flags.get(active[0].line_index, False)),
    )
    for ln in active[1:]:
        curr_math = is_math_suspect(ln.text, math_flags.get(ln.line_index, False))
        curr_kind = classify_text(ln.text, ln.font_size, ln.is_bold, curr_math)
        prev_ln = groups[-1][-1]
        if _cannot_merge(prev_ln, ln, prev_kind, curr_kind, avg_h):
            groups.append([ln])
            prev_kind = curr_kind
        else:
            groups[-1].append(ln)
            # Keep activity/example/definition/info-box kind sticky across wrapped body lines.
            if prev_kind == "paragraph":
                prev_kind = curr_kind

    blocks: list[ReconstructedBlock] = []
    for grp in groups:
        # Join hyphenated line breaks cleanly without destroying legitimate hyphens.
        parts: list[str] = []
        for idx, ln in enumerate(grp):
            t = ln.text.strip()
            if idx > 0 and parts[-1].endswith("-") and t and t[0].islower():
                parts[-1] = parts[-1][:-1] + t
            else:
                parts.append(t)
        joined = " ".join(parts)
        first = grp[0]
        has_math = any(
            is_math_suspect(ln.text, math_flags.get(ln.line_index, False)) for ln in grp
        )
        kind = classify_text(first.text, first.font_size, first.is_bold, has_math and len(joined) < 100)
        act_match = ACTIVITY_START_RE.match(joined)
        act_label = act_match.group(0).strip() if act_match else ""
        x0 = min(ln.x0 for ln in grp)
        top = min(ln.top for ln in grp)
        x1 = max(ln.x1 for ln in grp)
        bottom = max(ln.bottom for ln in grp)
        fonts = sorted({ln.font_name for ln in grp if ln.font_name})
        max_size = max((ln.font_size for ln in grp), default=0.0)
        blocks.append(
            ReconstructedBlock(
                kind=kind,
                text=joined,
                box=[round(x0, 3), round(top, 3), round(x1, 3), round(bottom, 3)],
                font=(", ".join(fonts) + f" · {max_size:.1f} pt").strip(" ·"),
                confidence="Low" if has_math else "Estimated",
                raw_line_indices=[ln.line_index for ln in grp],
                column_idx=first.column_idx,
                page_refs=[page_num],
                has_math=has_math,
                activity_label=act_label,
            )
        )
    return blocks


def extract_structured_tables(page, raw_lines: list[RawLine]) -> tuple[list[dict[str, Any]], set[int]]:
    """Detect structured tables, rows, columns, uncertain merges, and mark consumed raw lines."""
    extracted: list[dict[str, Any]] = []
    consumed_indices: set[int] = set()
    try:
        found = page.find_tables() or []
    except Exception:  # noqa: BLE001
        return [], set()

    for table in found:
        x0, top, x1, bottom = _norm_box(
            {"x0": table.bbox[0], "top": table.bbox[1], "x1": table.bbox[2], "bottom": table.bbox[3]},
            page.width,
            page.height,
        )
        raw_rows = table.extract() or []
        clean_rows: list[list[str]] = []
        uncertain_merges = False
        for row in raw_rows:
            if not row:
                continue
            cells = []
            for cell in row:
                if cell is None:
                    uncertain_merges = True
                    cells.append("")
                else:
                    cells.append(re.sub(r"[ \t]+", " ", str(cell).replace("\r\n", "\n")).strip())
            if any(cells):
                clean_rows.append(cells)
        if not clean_rows:
            continue
        col_counts = {len(r) for r in clean_rows}
        if len(col_counts) > 1:
            uncertain_merges = True
        for ln in raw_lines:
            if _box_inside((ln.x0, ln.top, ln.x1, ln.bottom), (x0, top, x1, bottom), pad=0.6):
                consumed_indices.add(ln.line_index)
        extracted.append(
            {
                "bbox": [round(x0, 3), round(top, 3), round(x1, 3), round(bottom, 3)],
                "rows": clean_rows,
                "row_count": len(clean_rows),
                "col_count": max(col_counts, default=0),
                "uncertain_merges": uncertain_merges,
            }
        )
    return extracted, consumed_indices


def detect_vector_figure_regions(page, table_bboxes: list[list[float]], raster_bboxes: list[list[float]]) -> list[list[float]]:
    """Cluster non-table vector drawing primitives to detect likely vector diagrams."""
    shapes: list[tuple[float, float, float, float]] = []
    for coll in (getattr(page, "curves", None) or [], getattr(page, "rects", None) or []):
        for obj in coll:
            try:
                b = _norm_box(obj, page.width, page.height)
            except (KeyError, TypeError, ValueError):
                b = None
            if b is None:
                continue
            w = b[2] - b[0]
            h = b[3] - b[1]
            # Skip full-page frames/backgrounds and tiny decorative ticks.
            if w > 88 and h > 80:
                continue
            if w < 1.2 and h < 1.2:
                continue
            # Skip header/footer bars near top/bottom edges.
            if b[3] < 9.0 or b[1] > 91.0:
                continue
            if any(_box_inside(b, tuple(tb), pad=1.0) for tb in table_bboxes):
                continue
            if any(_box_inside(b, tuple(rb), pad=1.0) for rb in raster_bboxes):
                continue
            # Skip wide flat text highlight rectangles (height < 6% & width > 50%).
            if w > 45 and h < 8.5:
                continue
            shapes.append(b)

    if len(shapes) < 2:
        return []

    # Connected-component clustering by expanded bounding boxes.
    clusters: list[list[float]] = []
    for s in shapes:
        merged = False
        for c in clusters:
            if not (s[2] < c[0] - 4.0 or s[0] > c[2] + 4.0 or s[3] < c[1] - 4.0 or s[1] > c[3] + 4.0):
                c[0] = min(c[0], s[0])
                c[1] = min(c[1], s[1])
                c[2] = max(c[2], s[2])
                c[3] = max(c[3], s[3])
                merged = True
                break
        if not merged:
            clusters.append([s[0], s[1], s[2], s[3]])

    # Keep substantial clusters only (avoiding decorative dividers/small icons).
    return [
        [round(c[0], 3), round(c[1], 3), round(c[2], 3), round(c[3], 3)]
        for c in clusters
        if (c[2] - c[0]) >= 10.0 and (c[3] - c[1]) >= 8.0
    ]


def extract_raster_figures(page) -> list[dict[str, Any]]:
    """Detect embedded raster images, filtering tiny decorative icons."""
    figs = []
    for img in getattr(page, "images", None) or []:
        b = _norm_box(img, page.width, page.height)
        w_pt = abs(float(img.get("x1", 0)) - float(img.get("x0", 0)))
        h_pt = abs(float(img.get("bottom", 0)) - float(img.get("top", 0)))
        if w_pt < 28 or h_pt < 28:
            continue
        figs.append(
            {
                "bbox": [round(v, 3) for v in b],
                "source_kind": "raster",
                "w_pt": round(w_pt, 1),
                "h_pt": round(h_pt, 1),
            }
        )
    return figs


def crop_region_png(page_png_path: Path, bbox_pct: list[float], out_path: Path) -> tuple[int, int]:
    """Crop normalized [x0, top, x1, bottom] percentage region locally from a rendered page PNG."""
    from PIL import Image

    with Image.open(page_png_path) as img:
        w, h = img.size
        left = max(0, min(w - 1, int(bbox_pct[0] / 100.0 * w)))
        top = max(0, min(h - 1, int(bbox_pct[1] / 100.0 * h)))
        right = max(left + 1, min(w, int(bbox_pct[2] / 100.0 * w)))
        bottom = max(top + 1, min(h, int(bbox_pct[3] / 100.0 * h)))
        cropped = img.crop((left, top, right, bottom))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        cropped.save(out_path)
        return cropped.size


def detect_headers_and_footers(db, doc_id: int) -> list[dict[str, Any]]:
    """Detect repeated headers/footers across multiple pages and propose (never auto-delete) exclusions."""
    pages = db.rows("select id, num from pages where doc=? order by num", doc_id)
    if len(pages) < 2:
        return []

    def norm_pattern(text: str) -> str:
        return re.sub(r"\d+", "#", text.strip().lower())

    occurrences: dict[tuple[str, str], list[tuple[int, int]]] = {}
    sample_text: dict[tuple[str, str], str] = {}
    for p in pages:
        for item in db.rows("select id, original, corrected, box from inventory where page=?", p["id"]):
            if not item["box"]:
                continue
            try:
                _, top, _, bottom = json.loads(item["box"])
            except (TypeError, ValueError):
                top = bottom = None
            if top is None or bottom is None:
                continue
            txt = (item["corrected"] or item["original"]).strip()
            if not txt or len(txt) > 95:
                continue
            if bottom <= 12.0:
                pos = "header"
            elif top >= 88.0:
                pos = "footer"
            else:
                continue
            key = (pos, norm_pattern(txt))
            occurrences.setdefault(key, []).append((p["id"], item["id"]))
            sample_text.setdefault(key, txt)

    db.execute("delete from header_footer_candidates where doc=? and status='Proposed'", (doc_id,))
    created = []
    for (pos, pat), hits in occurrences.items():
        distinct_pages = len({pid for pid, _ in hits})
        if distinct_pages >= 2 or (pos == "footer" and re.fullmatch(r"(?:page\s*)?#", pat)):
            item_ids = [iid for _, iid in hits]
            cid = db.add(
                "header_footer_candidates",
                doc=doc_id,
                pattern=sample_text[(pos, pat)],
                position=pos,
                page_count=distinct_pages,
                item_ids=dump(item_ids),
                status="Proposed",
            )
            created.append(
                {
                    "id": cid,
                    "pattern": sample_text[(pos, pat)],
                    "position": pos,
                    "page_count": distinct_pages,
                    "item_ids": item_ids,
                }
            )
    return created


def link_figure_captions(db, page_id: int) -> int:
    """Associate figure captions with the nearest figure on the same page by vertical proximity."""
    figs = db.rows("select * from figures where page=?", page_id)
    captions = db.rows(
        "select id, original, corrected, box from inventory where page=? and kind='figure caption'",
        page_id,
    )
    linked_count = 0
    for fig in figs:
        if fig["caption_item"]:
            continue
        f_mid_y = (fig["top"] + fig["bottom"]) / 2.0
        best = None
        best_dist = 999.0
        for cap in captions:
            if not cap["box"]:
                continue
            _, ctop, _, cbot = json.loads(cap["box"])
            dist = min(abs(ctop - fig["bottom"]), abs(fig["top"] - cbot), abs((ctop + cbot) / 2.0 - f_mid_y))
            if dist < best_dist and dist <= 22.0:
                best_dist = dist
                best = cap
        if best is not None:
            cap_text = (best["corrected"] or best["original"]).strip()
            m_num = re.search(r"fig(?:ure)?\.?\s*(\d+(?:\.\d+)*)", cap_text, re.IGNORECASE)
            fig_num = m_num.group(1) if m_num else ""
            db.update_row(
                "figures",
                fig["id"],
                caption=cap_text,
                caption_item=best["id"],
                figure_number=fig_num,
                verification_status="Caption linked",
            )
            if fig["item_id"]:
                db.update_row("items", best["id"], linked=fig["item_id"])
            linked_count += 1
    return linked_count


def detect_cross_page_continuations(db, doc_id: int) -> dict[str, int]:
    """Detect conservative cross-page paragraph continuations and cross-page activity containers."""
    pages = db.rows("select id, num, chapter from pages where doc=? order by num", doc_id)
    para_flags = 0
    activity_containers = 0
    open_activity_id: int | None = None
    open_activity_kind = ""

    for idx, p in enumerate(pages):
        items = db.rows("select * from inventory where page=? order by seq", p["id"])
        # Cross-page paragraph continuation check with previous page.
        if idx > 0 and items:
            prev_items = db.rows("select * from inventory where page=? order by seq desc limit 1", pages[idx - 1]["id"])
            if prev_items:
                prev_it = prev_items[0]
                first_it = items[0]
                prev_txt = (prev_it["corrected"] or prev_it["original"]).strip()
                first_txt = (first_it["corrected"] or first_it["original"]).strip()
                if (
                    prev_it["kind"] == "paragraph"
                    and first_it["kind"] == "paragraph"
                    and prev_txt
                    and first_txt
                    and not SENTENCE_END_RE.search(prev_txt)
                    and first_txt[0].islower()
                ):
                    refs = sorted({pages[idx - 1]["num"], p["num"]})
                    db.update_row("items", prev_it["id"], page_refs=dump(refs), confidence="Uncertain")
                    db.update_row("items", first_it["id"], page_refs=dump(refs), confidence="Uncertain")
                    para_flags += 1

        # Activity container tracking across pages.
        for it in items:
            txt = (it["corrected"] or it["original"]).strip()
            if it["kind"] in ("activity", "experiment", "example", "information box") and ACTIVITY_START_RE.match(txt):
                m = ACTIVITY_START_RE.match(txt)
                open_activity_id = db.add(
                    "containers",
                    chapter=p["chapter"],
                    doc=doc_id,
                    kind=it["kind"],
                    label=m.group(0).strip() if m else it["kind"],
                    title=txt[:120],
                    start_page=p["num"],
                    end_page=p["num"],
                    status="Pending",
                )
                open_activity_kind = it["kind"]
                db.update_row("items", it["id"], container_id=open_activity_id)
                activity_containers += 1
            elif open_activity_id is not None:
                if it["kind"] == "heading" or EXERCISE_RE.match(txt):
                    open_activity_id = None
                    open_activity_kind = ""
                elif it["kind"] in (open_activity_kind, "observation", "conclusion", "paragraph") and (
                    it["kind"] != "paragraph" or re.match(r"^(?:step\s*\d|\d+[.)]|note|take|pour|stir|observe|record|leave)", txt, re.IGNORECASE)
                ):
                    db.update_row("items", it["id"], container_id=open_activity_id)
                    db.update_row("containers", open_activity_id, end_page=p["num"])
                else:
                    open_activity_id = None
                    open_activity_kind = ""

    return {"cross_page_paragraphs": para_flags, "containers": activity_containers}


def detect_chapter_boundaries(db, doc_id: int, outline_entries: list[tuple[int, str]] | None = None) -> list[dict[str, Any]]:
    """Propose chapter/front-matter/appendix ranges from PDF outline, headings, and catalogue metadata."""
    pages = db.rows("select id, num, raw, corrected from pages where doc=? order by num", doc_id)
    if not pages:
        return []
    total_pages = pages[-1]["num"]
    markers: list[tuple[int, int, str, str, str, str]] = []  # (start_page, num, title, role, source, confidence)

    if outline_entries:
        for page_num, title in outline_entries:
            if 1 <= page_num <= total_pages:
                role, ch_num = _classify_boundary_title(title)
                markers.append((page_num, ch_num, title.strip(), role, "pdf_outline", "High"))

    if not markers:
        for p in pages:
            text = (p["corrected"] or p["raw"] or "").strip()
            first_lines = [ln.strip() for ln in text.splitlines()[:5] if ln.strip()]
            for ln in first_lines:
                role, ch_num = _classify_boundary_title(ln)
                if role != "chapter" or CHAPTER_HEADING_RE.match(ln):
                    markers.append((p["num"], ch_num, ln[:120], role, "heading_pattern", "Estimated"))
                    break

    if not markers:
        doc = db.get("documents", doc_id)
        ch_num = doc["chapter_num"] or 1
        markers.append((1, ch_num, doc["name"], "chapter", "document_fallback", "Low"))

    # Deduplicate by start_page keeping highest priority marker.
    dedup: dict[int, tuple[int, int, str, str, str, str]] = {}
    for m in markers:
        dedup.setdefault(m[0], m)
    ordered = sorted(dedup.values(), key=lambda m: m[0])

    db.execute("delete from chapter_boundaries where doc=? and confirmed=0", (doc_id,))
    proposals = []
    for idx, (start_p, ch_num, title, role, src, conf) in enumerate(ordered):
        end_p = max((ordered[idx + 1][0] - 1) if idx + 1 < len(ordered) else total_pages, start_p)
        bid = db.add(
            "chapter_boundaries",
            doc=doc_id,
            chapter_num=ch_num,
            title=title,
            role=role,
            start_page=start_p,
            end_page=end_p,
            source=src,
            confidence=conf,
            confirmed=0,
        )
        proposals.append(
            {
                "id": bid,
                "chapter_num": ch_num,
                "title": title,
                "role": role,
                "start_page": start_p,
                "end_page": end_p,
                "source": src,
                "confidence": conf,
            }
        )
    return proposals


def _classify_boundary_title(title: str) -> tuple[str, int]:
    lower = title.strip().lower()
    if re.match(r"^preface\b|^foreword\b", lower):
        return "preface", 0
    if re.match(r"^(?:table\s+of\s+)?contents\b", lower):
        return "contents", 0
    if re.match(r"^appendix\b", lower):
        return "appendix", 0
    if re.match(r"^glossary\b", lower):
        return "glossary", 0
    if re.match(r"^references\b|^bibliography\b", lower):
        return "references", 0
    if re.match(r"^answers?\b|^answer\s+key\b", lower):
        return "answer_key", 0
    if re.match(r"^exercises?\b", lower):
        return "exercise", 0
    if re.match(r"^acknowledg|^cover\b|^prelim", lower):
        return "front_matter", 0
    m = CHAPTER_HEADING_RE.match(title.strip())
    if m:
        token = m.group(1)
        num = int(token) if token.isdigit() else 1
        return "chapter", num
    return "chapter", 1


def summarize_regions_for_storage(regions: list[dict[str, Any]], blocks: list[ReconstructedBlock], figures: list[dict[str, Any]], tables: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build compact reading-order overlay metadata for the PDF Inspector UI."""
    overlays: list[dict[str, Any]] = []
    for idx, b in enumerate(blocks, 1):
        overlays.append(
            {
                "order": idx,
                "kind": b.kind,
                "box": b.box,
                "column": b.column_idx,
                "math": b.has_math,
                "label": b.activity_label,
                "unresolved": b.confidence in ("Low","Uncertain"),
                "decorative": b.text.strip().isdigit() and (b.box[1]>88 or b.box[3]<12),
            }
        )
    for fig in figures:
        overlays.append({"order": 0, "kind": "figure", "box": fig["bbox"], "source_kind": fig["source_kind"]})
    for tbl in tables:
        overlays.append({"order": 0, "kind": "table", "box": tbl["bbox"], "cols": tbl["col_count"], "rows": tbl["row_count"]})
    return overlays


def format_table_text(rows: list[list[str]]) -> str:
    """Render structured table rows cleanly as readable pipe-delimited text."""
    return "\n".join(" | ".join(cell.replace("\n", " ") for cell in row) for row in rows)


def validate_item_counts(items: list[dict[str, Any]]) -> dict[str, int]:
    counts = Counter(it["kind"] for it in items)
    return dict(counts)


def read_pdf_outline(pdf_doc) -> list[tuple[int, str]]:
    """Best-effort PDFium bookmark/outline extraction (1-based page numbers)."""
    results: list[tuple[int, str]] = []
    try:
        for item in pdf_doc.get_toc():
            title = getattr(item, "title", "") or ""
            idx = getattr(item, "page_index", None)
            if title.strip() and idx is not None and idx >= 0:
                results.append((idx + 1, title.strip()))
    except Exception:  # noqa: BLE001
        return []
    return results


def make_figure_crop_id() -> str:
    return "fig_" + uuid4().hex[:10]
