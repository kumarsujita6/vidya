"""Deterministic automatic source preparation, reversible print-metadata exclusions,
exception detection, conservative virtual grouping, and resumable full-book orchestration.

Never marks any item, page, draft, or chapter as human/teacher-reviewed.
Never permanently deletes any source item or discards raw evidence.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field

from . import eligibility, packages, planner, visual_intelligence
from .database import dump, require
from .eligibility import utc_now
from .inventory import KINDS
from .visual_intelligence import NON_ACADEMIC_VISUALS

POLICY_VERSION = "v0.4.2-p1"

EXCEPTION_CATEGORIES = (
    "Missing source text",
    "OCR required",
    "Low-confidence OCR",
    "Corrupted Unicode",
    "Ambiguous orientation",
    "Broken mathematical expression",
    "Uncertain diagram",
    "Missing figure caption",
    "Ragged table",
    "Ambiguous chapter boundary",
    "Unresolved reading order",
    "Missing source evidence",
    "Conflicting manual correction",
)

REPRINT_RE = re.compile(r"^reprint\s+\d{4}\s*[-–]\s*\d{2,4}$", re.IGNORECASE)
INDD_RE = re.compile(r"\.indd(?:\s+\d+)?$", re.IGNORECASE)
TIMESTAMP_RE = re.compile(
    r"^\d{1,2}/\d{1,2}/\d{4}\s+\d{1,2}:\d{2}(?::\d{2})?\s*(?:am|pm)$", re.IGNORECASE
)
PAGE_NUM_RE = re.compile(r"^\d{1,4}$")
CHAPTER_LABEL_RE = re.compile(r"^(?:chapter|unit)\s*\d*$", re.IGNORECASE)
MATH_OP_RE = re.compile(r"[=+\-×÷^√∑∫<>≤≥±%]")
DEFINITION_GUARD_RE = re.compile(
    r"\b(?:is\s+defined\s+as|are\s+defined\s+as|definition|refers\s+to|means\s+that|is\s+called)\b",
    re.IGNORECASE,
)
WINGDINGS_BULLET_RE = re.compile(r"^[\x80-\x9f•▪◦]+")
CORRUPT_UNICODE_RE = re.compile(r"[\ufffd\x00-\x08\x0b\x0c\x0e-\x1f]")
FAUX_BOLD_RE = re.compile(r"(?:([a-zA-Z])\1\s*){5,}")
SENTENCE_END_RE = re.compile(r"[.?!:।\"”’)]\s*$")
LIST_ITEM_RE = re.compile(r"^(?:\d+[.)]|[a-zA-Z][.)]|[-•▪◦*]|step\s+\d+)\s+")


def _parse_box(raw: str | None) -> tuple[float, float, float, float] | None:
    if not raw:
        return None
    try:
        vals = json.loads(raw)
        if isinstance(vals, list) and len(vals) == 4:
            return (float(vals[0]), float(vals[1]), float(vals[2]), float(vals[3]))
    except (TypeError, ValueError):
        pass
    return None


def _parse_font_size(font: str | None) -> float:
    if not font:
        return 0.0
    m = re.search(r"(\d+(?:\.\d+)?)\s*pt", font, re.IGNORECASE)
    if m:
        return float(m.group(1))
    try:
        data = json.loads(font)
        if isinstance(data, dict) and data.get("size"):
            return float(data["size"])
    except (TypeError, ValueError):
        pass
    return 0.0


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip()).lower()


def _is_in_top_margin(box: tuple[float, float, float, float] | None) -> bool:
    return bool(box and box[3] <= 14.0)


def _is_in_bottom_margin(box: tuple[float, float, float, float] | None) -> bool:
    return bool(box and box[1] >= 84.0)


def _is_in_side_margin(box: tuple[float, float, float, float] | None) -> bool:
    return bool(box and (box[2] <= 18.0 or box[0] >= 82.0))


def _is_in_body_zone(box: tuple[float, float, float, float] | None) -> bool:
    if not box:
        return True
    return 14.0 <= box[1] and box[3] <= 84.0 and 18.0 <= box[0] and box[2] <= 82.0


@dataclass
class PreparationPolicy:
    mode: str = "AUTOMATIC"
    exclude_print_metadata: bool = True
    exclude_rotated_margins: bool = True
    exclude_non_academic_visuals: bool = True
    group_fragments: bool = True
    build_packages: bool = True
    version: str = POLICY_VERSION


@dataclass
class PreparationReport:
    doc_id: int | None = None
    chapter_id: str | None = None
    mode: str = "AUTOMATIC"
    policy_version: str = POLICY_VERSION
    total_items: int = 0
    auto_prepared: int = 0
    auto_excluded: int = 0
    exceptions_critical: int = 0
    exceptions_warning: int = 0
    exceptions_info: int = 0
    human_preserved: int = 0
    virtual_groups: int = 0
    cross_page_links: int = 0
    total_figures: int = 0
    canonical_visual_groups: int = 0
    deduplicated_visuals: int = 0
    ready_sections: int = 0
    packages_built: int = 0
    readiness_state: str = "Not processed"
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class EvidenceEvaluator:
    """Checks physical evidence integrity and flags corrupted/broken items honestly."""

    @staticmethod
    def page_has_image(db, page: dict) -> bool:
        img = page.get("image")
        if not img:
            return False
        return (db.root / "page_images" / f"{img}.png").is_file()

    @staticmethod
    def is_degenerate_box(box: tuple[float, float, float, float] | None) -> bool:
        if not box:
            return False
        return (box[2] - box[0]) <= 0.05 or (box[3] - box[1]) <= 0.05

    @staticmethod
    def has_corrupted_unicode(text: str) -> bool:
        return bool(CORRUPT_UNICODE_RE.search(text))

    @staticmethod
    def is_wingdings_bullet(text: str, font: str = "") -> bool:
        if "wingdings" in (font or "").lower():
            return True
        return bool(WINGDINGS_BULLET_RE.match((text or "").strip()))

    @staticmethod
    def looks_like_broken_math(item: dict, text: str) -> bool:
        if item.get("kind") != "equation":
            return False
        if not text.strip():
            return True
        if EvidenceEvaluator.is_wingdings_bullet(text, item.get("font", "")):
            return False
        # Plain prose or dates misclassified as equations shouldn't be treated as broken math.
        if REPRINT_RE.match(text) or TIMESTAMP_RE.match(text) or INDD_RE.search(text):
            return False
        return bool(re.search(r"[\ufffd□■]|(?:\b\d+\s*/\s*$)|(?:=\s*$)", text))


class SourceClassifier:
    """Deterministic classification distinguishing print metadata from academic content."""

    def __init__(self, policy: PreparationPolicy):
        self.policy = policy

    def classify_item(
        self,
        item: dict,
        page_num: int,
        oriented_texts: set[str],
        oriented_words_reversed: set[str],
        hf_item_ids: set[int],
        body_text_counts: dict[str, int],
        fig_info: dict | None = None,
        duplicate_text_pages: dict[str, set[int]] | None = None,
    ) -> dict:
        """Return classification decision without mutating human review status."""
        text = (item.get("corrected") or item.get("original") or "").strip()
        norm_text = _norm(text)
        box = _parse_box(item.get("box"))
        font_size = _parse_font_size(item.get("font"))
        kind = item.get("kind", "paragraph")

        # Respect explicit human review decisions — machine classification never overrides them.
        if item.get("status", "Pending") != "Pending":
            return {
                "machine_status": "AutoPrepared" if item["status"] == "Reviewed" else "AutoExcluded" if item["status"] in ("Decorative", "Excluded") else "Exception",
                "machine_class": kind,
                "confidence": "Human",
                "exclude": False,
                "reason": "Human decision preserved.",
                "evidence": "",
                "preserve_human": True,
            }

        # Handle figure items via canonical visual intelligence.
        if kind == "figure" and fig_info is not None:
            vclass = fig_info.get("visual_class", "unknown_visual")
            is_canon = bool(fig_info.get("is_canonical", 1))
            if self.policy.exclude_non_academic_visuals and not is_canon:
                return {
                    "machine_status": "AutoExcluded",
                    "machine_class": f"duplicate_{vclass}",
                    "confidence": "High",
                    "exclude": True,
                    "reason": f"Grouped duplicate/tiled visual slice inside canonical visual group #{fig_info.get('visual_group_id')}",
                    "evidence": dump({"figure_id": fig_info["id"], "visual_group_id": fig_info.get("visual_group_id")}),
                }
            if self.policy.exclude_non_academic_visuals and vclass in NON_ACADEMIC_VISUALS:
                return {
                    "machine_status": "AutoExcluded",
                    "machine_class": vclass,
                    "confidence": "High" if vclass in ("full_page_background", "repeated_graphic") else "Medium",
                    "exclude": True,
                    "reason": f"Non-academic visual element ({vclass.replace('_', ' ')})",
                    "evidence": dump(
                        {
                            "figure_id": fig_info["id"],
                            "coverage_pct": fig_info.get("page_coverage", 0),
                            "visual_class": vclass,
                        }
                    ),
                }
            if vclass in ("text_image", "unknown_visual"):
                return {
                    "machine_status": "Exception",
                    "machine_class": vclass,
                    "confidence": "Low",
                    "exclude": False,
                    "reason": "Uncertain visual region requires teacher check.",
                    "evidence": dump({"figure_id": fig_info["id"]}),
                }
            return {
                "machine_status": "AutoPrepared",
                "machine_class": vclass,
                "confidence": "Medium" if fig_info.get("caption") else "Low",
                "exclude": False,
                "reason": "Canonical academic visual retained.",
                "evidence": "",
            }

        # Guard: never auto-exclude repeated academic definitions or body-zone headings/paragraphs.
        is_definition_like = kind == "definition" or bool(DEFINITION_GUARD_RE.search(text))
        if self.policy.exclude_print_metadata and not is_definition_like:
            if REPRINT_RE.match(text) and (_is_in_bottom_margin(box) or _is_in_top_margin(box) or (font_size and font_size <= 9.5)):
                return self._excl("reprint_notice", "Repeated publisher reprint notice in margin.", text, box)
            if INDD_RE.search(text) and (_is_in_bottom_margin(box) or _is_in_top_margin(box) or (font_size and font_size <= 8.5)):
                return self._excl("production_filename", "InDesign production filename in page margin.", text, box)
            if TIMESTAMP_RE.match(text) and (_is_in_bottom_margin(box) or _is_in_top_margin(box) or (font_size and font_size <= 8.5)):
                return self._excl("print_timestamp", "Production printing timestamp in page margin.", text, box)
            # Standalone physical page numbers ONLY in margin zone — never equations or body values.
            if (
                PAGE_NUM_RE.match(text)
                and not MATH_OP_RE.search(text)
                and kind not in ("table", "activity", "experiment", "definition", "example")
                and (_is_in_top_margin(box) or _is_in_bottom_margin(box))
            ):
                num_val = int(text)
                if num_val == page_num or abs(num_val - page_num) <= 2:
                    return self._excl(
                        "standalone_page_number",
                        f"Standalone physical page number ({text}) in page margin.",
                        text,
                        box,
                    )
            # Repeated header/footer candidate strictly in margin zones (never body zone!).
            if (
                item["id"] in hf_item_ids
                and not _is_in_body_zone(box)
                and (_is_in_top_margin(box) or _is_in_bottom_margin(box) or _is_in_side_margin(box))
                and kind not in ("definition", "example", "activity", "experiment")
                and body_text_counts.get(norm_text, 0) == 0
            ):
                return self._excl(
                    "repeated_header_footer",
                    "Repeated running header/footer confirmed in page margin.",
                    text,
                    box,
                )

        if self.policy.exclude_rotated_margins and not is_definition_like and _is_in_side_margin(box):
            if norm_text and norm_text in oriented_texts:
                return self._excl(
                    "rotated_margin_header",
                    "Rotated running textbook/chapter label in side margin.",
                    text,
                    box,
                )
            alpha_only = re.sub(r"[^a-zA-Z]", "", text)
            if len(alpha_only) >= 4 and alpha_only.lower() in oriented_words_reversed:
                return self._excl(
                    "reversed_margin_fragment",
                    f"Reversed glyph fragment of vertical margin label ('{alpha_only[::-1]}').",
                    text,
                    box,
                )
            if CHAPTER_LABEL_RE.match(alpha_only[::-1]) and len(alpha_only) >= 6:
                return self._excl(
                    "rotated_margin_header",
                    f"Rotated margin label ('{alpha_only[::-1]}').",
                    text,
                    box,
                )

        # Reclassify Wingdings bullet items away from 'equation' without losing content!
        if kind == "equation" and EvidenceEvaluator.is_wingdings_bullet(text, item.get("font", "")):
            cleaned = WINGDINGS_BULLET_RE.sub("", text).strip()
            new_kind = "in-text question" if cleaned.endswith("?") else "paragraph"
            if EvidenceEvaluator.is_degenerate_box(box):
                return {
                    "machine_status": "Exception",
                    "machine_class": new_kind,
                    "confidence": "Low",
                    "exclude": False,
                    "reason": "Bullet glyph misclassified as equation with degenerate bounding box.",
                    "evidence": dump({"original_kind": kind, "bbox": box}),
                }
            return {
                "machine_status": "AutoPrepared",
                "machine_class": new_kind,
                "confidence": "Medium",
                "exclude": False,
                "reason": "Wingdings bullet item reclassified from equation to readable text.",
                "evidence": "",
            }

        # Flag suspicious empty text or corrupted unicode.
        if not text:
            return {
                "machine_status": "Exception",
                "machine_class": kind,
                "confidence": "Low",
                "exclude": False,
                "reason": "Empty source text.",
                "evidence": "",
            }

        if EvidenceEvaluator.has_corrupted_unicode(text):
            return {
                "machine_status": "Exception",
                "machine_class": kind,
                "confidence": "Low",
                "exclude": False,
                "reason": "Contains corrupted/control Unicode characters.",
                "evidence": "",
            }

        # Catch duplicate identical Wingdings bullet text appearing with a zero-width box on another page.
        if (
            EvidenceEvaluator.is_degenerate_box(box)
            and duplicate_text_pages
            and len(duplicate_text_pages.get(norm_text, set())) >= 2
        ):
            return {
                "machine_status": "Exception",
                "machine_class": kind,
                "confidence": "Low",
                "exclude": False,
                "reason": "Degenerate bounding box duplicating text on another page.",
                "evidence": dump({"bbox": box, "pages": sorted(duplicate_text_pages[norm_text])}),
            }

        return {
            "machine_status": "AutoPrepared",
            "machine_class": kind,
            "confidence": "High" if len(text) >= 12 or kind in ("heading", "subheading") else "Medium",
            "exclude": False,
            "reason": "Eligible academic source item.",
            "evidence": "",
        }

    @staticmethod
    def _excl(classification: str, reason: str, text: str, box) -> dict:
        return {
            "machine_status": "AutoExcluded",
            "machine_class": classification,
            "confidence": "High",
            "exclude": True,
            "reason": reason,
            "evidence": dump({"text": text[:200], "bbox": list(box) if box else None}),
        }


class ExceptionDetector:
    """Populates honest review exceptions across all 13 categories without blocking unrelated pages."""

    @staticmethod
    def _add_if_new(
        db,
        existing_closed: set[tuple],
        *,
        doc: int,
        page: int | None,
        item_id: int | None,
        figure_id: int | None,
        chapter: str | None,
        category: str,
        severity: str,
        summary: str,
        detail: str = "",
    ) -> int:
        key = (doc, page, item_id, figure_id, category)
        if key in existing_closed:
            return 0
        db.add(
            "exceptions",
            doc=doc,
            page=page,
            item_id=item_id,
            figure_id=figure_id,
            chapter=chapter,
            category=category,
            severity=severity,
            summary=summary[:240],
            detail=detail[:800],
            status="Open",
        )
        return 1

    def detect_for_document(self, db, doc_id: int) -> tuple[int, int, int]:
        # Remember resolved/dismissed/kept exceptions so re-runs respect teacher decisions.
        closed_rows = db.rows(
            "select doc, page, item_id, figure_id, category from exceptions where doc=? and status!='Open'",
            doc_id,
        )
        existing_closed = {
            (r["doc"], r["page"], r["item_id"], r["figure_id"], r["category"])
            for r in closed_rows
        }
        db.execute("delete from exceptions where doc=? and status='Open'", (doc_id,))

        crit = warn = info = 0
        pages = db.rows("select * from pages where doc=? order by num", doc_id)
        for p in pages:
            pid = p["id"]
            ch = p.get("chapter")
            has_img = EvidenceEvaluator.page_has_image(db, p)
            if not p.get("image") or not has_img:
                added = self._add_if_new(
                    db,
                    existing_closed,
                    doc=doc_id,
                    page=pid,
                    item_id=None,
                    figure_id=None,
                    chapter=ch,
                    category="Missing source evidence",
                    severity="Critical",
                    summary=f"Page {p['num']} is missing its rendered source image.",
                    detail="Run page extraction before draft generation.",
                )
                crit += added
                continue

            if p.get("state") == "OCR REQUIRED":
                crit += self._add_if_new(
                    db,
                    existing_closed,
                    doc=doc_id,
                    page=pid,
                    item_id=None,
                    figure_id=None,
                    chapter=ch,
                    category="OCR required",
                    severity="Critical",
                    summary=f"Page {p['num']} requires OCR before text can be prepared.",
                    detail="Install Tesseract locally or enter transcription manually.",
                )
            elif p.get("ocr_text") and str(p.get("ocr_confidence", "")).lower() in ("low", "estimated"):
                warn += self._add_if_new(
                    db,
                    existing_closed,
                    doc=doc_id,
                    page=pid,
                    item_id=None,
                    figure_id=None,
                    chapter=ch,
                    category="Low-confidence OCR",
                    severity="Warning",
                    summary=f"Page {p['num']} relies on low/estimated OCR output.",
                )

            items = db.rows("select * from inventory where page=? order by seq", pid)
            if not items:
                crit += self._add_if_new(
                    db,
                    existing_closed,
                    doc=doc_id,
                    page=pid,
                    item_id=None,
                    figure_id=None,
                    chapter=ch,
                    category="Missing source text",
                    severity="Critical",
                    summary=f"Page {p['num']} has no extracted inventory items.",
                )

            degen_items: list[dict] = []
            for it in items:
                if it.get("machine_status") == "AutoExcluded" and it.get("status") == "Pending":
                    continue
                if it.get("status") in ("Excluded", "Decorative"):
                    continue
                text = (it.get("corrected") or it.get("original") or "").strip()
                box = _parse_box(it.get("box"))

                if not text and it["kind"] != "figure":
                    crit += self._add_if_new(
                        db,
                        existing_closed,
                        doc=doc_id,
                        page=pid,
                        item_id=it["id"],
                        figure_id=None,
                        chapter=ch,
                        category="Missing source text",
                        severity="Critical",
                        summary=f"#{it['id']} ({it['kind']}) has empty text.",
                    )
                elif EvidenceEvaluator.has_corrupted_unicode(text):
                    warn += self._add_if_new(
                        db,
                        existing_closed,
                        doc=doc_id,
                        page=pid,
                        item_id=it["id"],
                        figure_id=None,
                        chapter=ch,
                        category="Corrupted Unicode",
                        severity="Warning",
                        summary=f"#{it['id']} contains unusual control or replacement characters.",
                        detail=text[:180],
                    )
                elif FAUX_BOLD_RE.search(text):
                    warn += self._add_if_new(
                        db,
                        existing_closed,
                        doc=doc_id,
                        page=pid,
                        item_id=it["id"],
                        figure_id=None,
                        chapter=ch,
                        category="Corrupted Unicode",
                        severity="Warning",
                        summary=f"#{it['id']} on p.{p['num']} contains faux-bold doubled glyphs (e.g. 'ppeenn').",
                        detail=text[:180],
                    )

                if it["kind"] == "equation" and EvidenceEvaluator.looks_like_broken_math(it, text):
                    warn += self._add_if_new(
                        db,
                        existing_closed,
                        doc=doc_id,
                        page=pid,
                        item_id=it["id"],
                        figure_id=None,
                        chapter=ch,
                        category="Broken mathematical expression",
                        severity="Warning",
                        summary=f"#{it['id']} equation may need manual verification or LaTeX.",
                        detail=text[:180],
                    )

                if EvidenceEvaluator.is_degenerate_box(box) and it["kind"] != "figure":
                    degen_items.append(it)

                if it.get("corrected") and it.get("status") == "Uncertain":
                    warn += self._add_if_new(
                        db,
                        existing_closed,
                        doc=doc_id,
                        page=pid,
                        item_id=it["id"],
                        figure_id=None,
                        chapter=ch,
                        category="Conflicting manual correction",
                        severity="Warning",
                        summary=f"#{it['id']} has manual edits marked Uncertain.",
                    )

            # Consolidate systematic page-level coordinate defects (>=3 degenerate boxes) into one warning.
            if len(degen_items) >= 3:
                sample_ids = ", ".join(f"#{d['id']}" for d in degen_items[:6])
                warn += self._add_if_new(
                    db,
                    existing_closed,
                    doc=doc_id,
                    page=pid,
                    item_id=None,
                    figure_id=None,
                    chapter=ch,
                    category="Unresolved reading order",
                    severity="Warning",
                    summary=f"p.{p['num']} has missing horizontal coordinates on {len(degen_items)} items; verify reading order visually.",
                    detail=f"Affected items include: {sample_ids}",
                )
            else:
                for d_it in degen_items:
                    d_text = (d_it.get("corrected") or d_it.get("original") or "").strip()
                    warn += self._add_if_new(
                        db,
                        existing_closed,
                        doc=doc_id,
                        page=pid,
                        item_id=d_it["id"],
                        figure_id=None,
                        chapter=ch,
                        category="Unresolved reading order",
                        severity="Warning",
                        summary=f"#{d_it['id']} has a degenerate bounding box (check duplicate/order).",
                        detail=d_text[:140],
                    )

            # Check canonical figures for uncertain diagrams or missing captions.
            for f in db.rows("select * from figures where page=? and is_canonical=1", pid):
                vclass = f.get("visual_class", "unknown_visual")
                if vclass in NON_ACADEMIC_VISUALS:
                    continue
                if vclass in ("text_image", "unknown_visual"):
                    warn += self._add_if_new(
                        db,
                        existing_closed,
                        doc=doc_id,
                        page=pid,
                        item_id=f.get("item_id"),
                        figure_id=f["id"],
                        chapter=ch,
                        category="Uncertain diagram",
                        severity="Warning",
                        summary=f"Figure #{f['id']} on p.{p['num']} needs classification check ({vclass}).",
                        detail=f.get("notes") or f"{f['width']}x{f['height']} px",
                    )
                elif not (f.get("caption") or "").strip():
                    info += self._add_if_new(
                        db,
                        existing_closed,
                        doc=doc_id,
                        page=pid,
                        item_id=f.get("item_id"),
                        figure_id=f["id"],
                        chapter=ch,
                        category="Missing figure caption",
                        severity="Information",
                        summary=f"Academic figure #{f['id']} on p.{p['num']} has no linked caption.",
                    )

            # Check structured tables for ragged rows / uncertain merges.
            for tbl in db.rows("select * from tables_structured where page=?", pid):
                if tbl.get("uncertain_merges"):
                    warn += self._add_if_new(
                        db,
                        existing_closed,
                        doc=doc_id,
                        page=pid,
                        item_id=tbl.get("item_id"),
                        figure_id=None,
                        chapter=ch,
                        category="Ragged table",
                        severity="Warning",
                        summary=f"Table #{tbl['id']} on p.{p['num']} has uneven row lengths or merged cells.",
                    )

            # Inform when oriented text wasn't matched as a pure margin exclusion.
            for ol in db.rows("select * from oriented_lines where page=?", pid):
                txt = (ol.get("reconstructed") or ol.get("original") or "").strip()
                if ol.get("category") not in ("margin_header", "running_header") and len(txt) > 3:
                    box = _parse_box(ol.get("box"))
                    if not _is_in_side_margin(box):
                        warn += self._add_if_new(
                            db,
                            existing_closed,
                            doc=doc_id,
                            page=pid,
                            item_id=None,
                            figure_id=None,
                            chapter=ch,
                            category="Ambiguous orientation",
                            severity="Warning",
                            summary=f"Rotated non-margin text on p.{p['num']} ({ol['angle']}°): {txt[:60]}",
                        )

        # Check chapter boundaries once per document.
        unconfirmed = db.rows(
            "select * from chapter_boundaries where doc=? and confirmed=0 and source='document_fallback'",
            doc_id,
        )
        if unconfirmed and len(pages) > 1 and not db.rows("select id from chapter_boundaries where doc=? and confirmed=1", doc_id):
            info += self._add_if_new(
                db,
                existing_closed,
                doc=doc_id,
                page=pages[0]["id"],
                item_id=None,
                figure_id=None,
                chapter=pages[0].get("chapter"),
                category="Ambiguous chapter boundary",
                severity="Information",
                summary=f"Document #{doc_id} uses fallback chapter boundary ({len(pages)} pages).",
            )

        return crit, warn, info


class AutoPreparationService:
    """Orchestrates non-destructive automatic source preparation and full-book jobs."""

    def __init__(self, policy: PreparationPolicy | None = None):
        self.policy = policy or PreparationPolicy()

    @staticmethod
    def _collect_oriented_context(db, doc_id: int) -> tuple[set[str], set[str]]:
        oriented_texts: set[str] = set()
        reversed_words: set[str] = set()
        for row in db.rows(
            "select original, reconstructed from oriented_lines where page in (select id from pages where doc=?)",
            doc_id,
        ):
            for col in ("original", "reconstructed"):
                val = (row.get(col) or "").strip()
                if not val:
                    continue
                oriented_texts.add(_norm(val))
                for tok in re.findall(r"[A-Za-z]{4,}", val):
                    reversed_words.add(tok[::-1].lower())
        # Include standard vertical textbook header fragments if any oriented label exists.
        if oriented_texts:
            reversed_words.add("retpahc")
        return oriented_texts, reversed_words

    @staticmethod
    def _build_virtual_groups(db, doc_id: int, policy_version: str) -> tuple[int, int]:
        db.execute("delete from virtual_groups where doc=?", (doc_id,))
        db.execute(
            "update items set virtual_group_id=null where page in (select id from pages where doc=?)",
            (doc_id,),
        )
        pages = db.rows("select id, num from pages where doc=? order by num", doc_id)
        groups_created = 0
        cross_page_links = 0
        last_prose_of_prev: tuple[int, dict, str] | None = None

        PROSE_KINDS = {"paragraph", "observation", "conclusion", "information box", "other"}
        for p in pages:
            items = [
                it
                for it in db.rows("select * from inventory where page=? order by seq", p["id"])
                if not (it.get("machine_status") == "AutoExcluded" and it.get("status") == "Pending")
                and it.get("status") not in ("Excluded", "Decorative")
            ]
            current_run: list[dict] = []

            def flush_run(run: list[dict], page_id: int, page_num: int, order: int) -> None:
                nonlocal groups_created
                if len(run) < 2:
                    return
                combined = " ".join((r.get("corrected") or r.get("original") or "").strip() for r in run)
                gid = db.add(
                    "virtual_groups",
                    doc=doc_id,
                    page=page_id,
                    group_kind=run[0]["kind"],
                    label=f"p.{page_num} · {len(run)} fragments",
                    member_item_ids=dump([r["id"] for r in run]),
                    combined_text=combined[:1200],
                    reading_order=order,
                    cross_page=0,
                    confidence="Medium",
                    policy_version=policy_version,
                )
                for r in run:
                    db.update_row("items", r["id"], virtual_group_id=gid)
                groups_created += 1

            for idx, it in enumerate(items):
                txt = (it.get("corrected") or it.get("original") or "").strip()
                kind = it.get("kind", "paragraph")
                if not txt or kind not in PROSE_KINDS:
                    flush_run(current_run, p["id"], p["num"], idx)
                    current_run = []
                    continue
                if current_run:
                    prev = current_run[-1]
                    prev_txt = (prev.get("corrected") or prev.get("original") or "").strip()
                    prev_box = _parse_box(prev.get("box"))
                    cur_box = _parse_box(it.get("box"))
                    gap_ok = True
                    col_ok = True
                    if prev_box and cur_box:
                        gap = cur_box[1] - prev_box[3]
                        gap_ok = -1.5 <= gap <= 4.5
                        overlap = min(prev_box[2], cur_box[2]) - max(prev_box[0], cur_box[0])
                        col_ok = overlap >= 5.0 or abs(cur_box[0] - prev_box[0]) <= 8.0
                    continuation = (
                        not SENTENCE_END_RE.search(prev_txt)
                        and not LIST_ITEM_RE.match(txt)
                        and not LIST_ITEM_RE.match(prev_txt)
                        and (txt[0].islower() or len(prev_txt) < 42 or len(txt) < 28)
                        and gap_ok
                        and col_ok
                        and prev.get("kind") == kind
                    )
                    if continuation:
                        current_run.append(it)
                        continue
                    flush_run(current_run, p["id"], p["num"], idx)
                    current_run = [it]
                else:
                    current_run = [it]

            flush_run(current_run, p["id"], p["num"], len(items))

            # Conservative cross-page continuation link (does NOT merge item IDs).
            prose_items = [
                it
                for it in items
                if it.get("kind") in PROSE_KINDS
                and (it.get("corrected") or it.get("original") or "").strip()
            ]
            if prose_items:
                first_item = prose_items[0]
                first_txt = (first_item.get("corrected") or first_item.get("original") or "").strip()
                if (
                    last_prose_of_prev is not None
                    and not SENTENCE_END_RE.search(last_prose_of_prev[2])
                    and first_txt[0].islower()
                ):
                    prev_pid, prev_it, prev_txt = last_prose_of_prev
                    db.add(
                        "virtual_groups",
                        doc=doc_id,
                        page=prev_pid,
                        group_kind="cross_page_continuation",
                        label=f"Cross-page continuation -> p.{p['num']}",
                        member_item_ids=dump([prev_it["id"], first_item["id"]]),
                        combined_text=(prev_txt + " " + first_txt)[:1200],
                        reading_order=999,
                        cross_page=1,
                        confidence="Medium",
                        policy_version=policy_version,
                    )
                    cross_page_links += 1
                last_item = prose_items[-1]
                last_prose_of_prev = (
                    p["id"],
                    last_item,
                    (last_item.get("corrected") or last_item.get("original") or "").strip(),
                )
            else:
                last_prose_of_prev = None

        return groups_created, cross_page_links

    def prepare_document(self, db, doc_id: int, mode: str | None = None) -> PreparationReport:
        doc = db.get("documents", doc_id)
        active_mode = (mode or eligibility.effective_mode(db, book_id=doc["book"])).upper()
        policy = PreparationPolicy(mode=active_mode)
        classifier = SourceClassifier(policy)
        detector = ExceptionDetector()

        vis = visual_intelligence.analyze_document_visuals(db, doc_id)

        # Build lookup maps once per document.
        oriented_texts, reversed_words = self._collect_oriented_context(db, doc_id)
        hf_item_ids: set[int] = set()
        for hf in db.rows("select item_ids from header_footer_candidates where doc=?", doc_id):
            try:
                hf_item_ids.update(json.loads(hf["item_ids"]))
            except (TypeError, ValueError):
                pass

        # Respect user-reversed exclusions so re-running never silently re-excludes them!
        reversed_item_ids = {
            r["item_id"]
            for r in db.rows("select item_id from auto_exclusions where doc=? and reversed=1", doc_id)
        }
        # Clear only non-reversed prior auto-exclusions before re-evaluating deterministically.
        db.execute("delete from auto_exclusions where doc=? and reversed=0", (doc_id,))

        all_items = db.rows("select * from inventory where doc=? order by num, seq", doc_id)
        body_text_counts: dict[str, int] = {}
        duplicate_text_pages: dict[str, set[int]] = {}
        for it in all_items:
            t = _norm(it.get("corrected") or it.get("original") or "")
            if not t:
                continue
            duplicate_text_pages.setdefault(t, set()).add(it["num"])
            if _is_in_body_zone(_parse_box(it.get("box"))):
                body_text_counts[t] = body_text_counts.get(t, 0) + 1

        fig_by_item: dict[int, dict] = {}
        for f in db.rows(
            "select * from figures where page in (select id from pages where doc=?)", doc_id
        ):
            if f.get("item_id"):
                fig_by_item[f["item_id"]] = f

        report = PreparationReport(
            doc_id=doc_id,
            mode=active_mode,
            total_items=len(all_items),
            total_figures=vis["total_figures"],
            canonical_visual_groups=vis["canonical_groups"],
            deduplicated_visuals=vis.get("deduplicated_copies", 0),
        )

        for it in all_items:
            decision = classifier.classify_item(
                it,
                page_num=it["num"],
                oriented_texts=oriented_texts,
                oriented_words_reversed=reversed_words,
                hf_item_ids=hf_item_ids,
                body_text_counts=body_text_counts,
                fig_info=fig_by_item.get(it["id"]),
                duplicate_text_pages=duplicate_text_pages,
            )
            if decision.get("preserve_human"):
                report.human_preserved += 1
                db.update_row(
                    "items",
                    it["id"],
                    machine_status=decision["machine_status"],
                    machine_class=decision["machine_class"],
                    machine_confidence=decision["confidence"],
                    policy_version=policy.version,
                )
                continue

            if decision["exclude"] and it["id"] not in reversed_item_ids:
                db.update_row(
                    "items",
                    it["id"],
                    machine_status="AutoExcluded",
                    machine_class=decision["machine_class"],
                    machine_confidence=decision["confidence"],
                    policy_version=policy.version,
                )
                db.add(
                    "auto_exclusions",
                    doc=doc_id,
                    page=it["page"],
                    item_id=it["id"],
                    classification=decision["machine_class"],
                    reason=decision["reason"],
                    evidence=decision["evidence"],
                    policy_version=policy.version,
                    reversed=0,
                )
                report.auto_excluded += 1
            else:
                ms = "AutoPrepared" if decision["exclude"] else decision["machine_status"]
                db.update_row(
                    "items",
                    it["id"],
                    machine_status=ms,
                    machine_class=decision["machine_class"],
                    machine_confidence=decision["confidence"],
                    policy_version=policy.version,
                )
                if ms == "AutoPrepared":
                    report.auto_prepared += 1

        if policy.group_fragments:
            vg_n, cp_n = self._build_virtual_groups(db, doc_id, policy.version)
            report.virtual_groups = vg_n
            report.cross_page_links = cp_n

        crit, warn, info = detector.detect_for_document(db, doc_id)
        report.exceptions_critical = crit
        report.exceptions_warning = warn
        report.exceptions_info = info

        # Update per-page machine status & refresh chapter readiness.
        affected_chapters: set[str] = set()
        for p in db.rows("select id, image, chapter from pages where doc=?", doc_id):
            if p.get("chapter"):
                affected_chapters.add(p["chapter"])
            has_crit = db.rows(
                "select id from exceptions where page=? and status='Open' and severity='Critical'",
                p["id"],
            )
            has_warn = db.rows(
                "select id from exceptions where page=? and status='Open' and severity='Warning'",
                p["id"],
            )
            if not p.get("image"):
                pstate = "Unprocessed"
                rstate = "Not processed"
            elif has_crit:
                pstate = "Exception"
                rstate = "Blocked by missing evidence"
            elif has_warn:
                pstate = "Exception"
                rstate = "Ready with warnings"
            else:
                pstate = "AutoPrepared"
                rstate = "Automatically prepared"
            db.update_row("pages", p["id"], machine_status=pstate, readiness_state=rstate)

        for cid in affected_chapters:
            eligibility.compute_chapter_readiness(db, cid)

        db.event(
            "Auto-prepared document",
            doc_id,
            {
                "policy": policy.version,
                "mode": active_mode,
                "prepared": report.auto_prepared,
                "excluded": report.auto_excluded,
                "critical": crit,
                "warning": warn,
            },
        )
        return report

    def prepare_chapter(self, db, chapter_id: str, mode: str | None = None) -> PreparationReport:
        ch = db.get("chapters", chapter_id)
        active_mode = (mode or eligibility.effective_mode(db, book_id=ch["book"])).upper()
        doc_rows = db.rows(
            "select distinct doc from pages where chapter=? order by doc", chapter_id
        )
        require(doc_rows, "Assign extracted pages to this chapter first.")

        combined = PreparationReport(chapter_id=chapter_id, mode=active_mode)
        for row in doc_rows:
            sub = self.prepare_document(db, row["doc"], mode=active_mode)
            combined.total_items += sub.total_items
            combined.auto_prepared += sub.auto_prepared
            combined.auto_excluded += sub.auto_excluded
            combined.exceptions_critical += sub.exceptions_critical
            combined.exceptions_warning += sub.exceptions_warning
            combined.exceptions_info += sub.exceptions_info
            combined.human_preserved += sub.human_preserved
            combined.virtual_groups += sub.virtual_groups
            combined.cross_page_links += sub.cross_page_links
            combined.total_figures += sub.total_figures
            combined.canonical_visual_groups += sub.canonical_visual_groups
            combined.deduplicated_visuals += sub.deduplicated_visuals

        # Auto-plan sections in AUTOMATIC/ASSISTED modes when no active non-stale tasks exist yet.
        active_tasks = db.rows(
            "select id from tasks where chapter=? and archived=0 and stale=0", chapter_id
        )
        if active_mode in ("AUTOMATIC", "ASSISTED") and not active_tasks:
            starts = planner.plan(db, chapter_id)
            if starts.strip():
                planner.prepare(db, chapter_id, starts)
        elif active_mode == "MANUAL":
            combined.notes.append("Manual mode active: section planning waits for human review.")

        if self.policy.build_packages and active_mode in ("AUTOMATIC", "ASSISTED"):
            built = packages.build_chapter_packages(db, chapter_id)
            combined.packages_built = len(built)

        readiness = eligibility.compute_chapter_readiness(db, chapter_id)
        combined.ready_sections = readiness["ready_sections"]
        combined.readiness_state = readiness["readiness_state"]
        db.event(
            "Prepared chapter",
            chapter_id,
            {
                "mode": active_mode,
                "readiness": combined.readiness_state,
                "ready_sections": combined.ready_sections,
                "packages": combined.packages_built,
            },
        )
        return combined


# ---------------------------------------------------------------------------
# Reversal, reclassification, and exception resolution helpers
# ---------------------------------------------------------------------------

def undo_exclusion(db, exc_id: int) -> dict:
    row = db.get("auto_exclusions", exc_id)
    if not row["reversed"]:
        db.update_row("auto_exclusions", exc_id, reversed=1, reversed_at=utc_now())
        item = db.rows("select * from inventory where id=?", row["item_id"])
        if item and item[0]["status"] == "Pending" and item[0]["machine_status"] == "AutoExcluded":
            db.update_row("items", row["item_id"], machine_status="AutoPrepared")
            if item[0]["chapter"]:
                db.invalidate(item[0]["chapter"], [row["item_id"]])
                eligibility.compute_chapter_readiness(db, item[0]["chapter"])
        db.event("Reversed auto-exclusion", row["item_id"], {"exclusion_id": exc_id})
    return db.get("auto_exclusions", exc_id)


def restore_all_exclusions(db, doc_id: int) -> int:
    rows = db.rows("select id from auto_exclusions where doc=? and reversed=0", doc_id)
    for r in rows:
        undo_exclusion(db, r["id"])
    return len(rows)


def reclassify_item(db, item_id: int, new_kind: str, section: int | None = None) -> dict:
    require(new_kind in KINDS, f"Unknown item kind: {new_kind}")
    item = db.get("inventory", item_id)
    fields: dict = {"kind": new_kind, "machine_class": new_kind}
    if section is not None:
        fields["section"] = section or None
    if item["status"] == "Pending" and item["machine_status"] == "AutoExcluded":
        fields["machine_status"] = "AutoPrepared"
        db.execute(
            "update auto_exclusions set reversed=1, reversed_at=? where item_id=? and reversed=0",
            (utc_now(), item_id),
        )
    db.update_row("items", item_id, **fields)
    if item.get("chapter"):
        db.invalidate(item["chapter"], [item_id])
        eligibility.compute_chapter_readiness(db, item["chapter"])
    db.event("Reclassified item", item_id, {"kind": new_kind})
    return db.get("inventory", item_id)


def resolve_exception(
    db,
    exc_id: int,
    action: str,
    note: str = "",
    text: str | None = None,
    section: int | None = None,
) -> dict:
    exc = db.get("exceptions", exc_id)
    now = utc_now()
    if action == "resolve":
        db.update_row("exceptions", exc_id, status="Resolved", resolution_note=note, resolved_at=now)
    elif action == "keep":
        if exc["item_id"]:
            item = db.get("inventory", exc["item_id"])
            if item["status"] == "Pending":
                db.update_row("items", exc["item_id"], machine_status="AutoPrepared")
        db.update_row("exceptions", exc_id, status="Kept", resolution_note=note, resolved_at=now)
    elif action == "exclude":
        require(note.strip(), "Record an exclusion reason.")
        if exc["item_id"]:
            db.update_row(
                "items",
                exc["item_id"],
                status="Excluded",
                machine_status="AutoExcluded",
                notes=note.strip(),
            )
            if exc["chapter"]:
                db.invalidate(exc["chapter"], [exc["item_id"]])
        db.update_row("exceptions", exc_id, status="Excluded", resolution_note=note.strip(), resolved_at=now)
    elif action == "edit":
        require(exc["item_id"] and text is not None and text.strip(), "Provide corrected text.")
        item = db.get("inventory", exc["item_id"])
        db.update_row(
            "items",
            exc["item_id"],
            corrected=text.strip(),
            revision=item["revision"] + 1,
            machine_status="AutoPrepared",
        )
        if exc["chapter"]:
            db.invalidate(exc["chapter"], [exc["item_id"]])
        db.update_row("exceptions", exc_id, status="Resolved", resolution_note=note or "Edited", resolved_at=now)
    elif action == "assign":
        require(exc["item_id"] and section, "Choose a topic section.")
        db.update_row("items", exc["item_id"], section=section)
        db.update_row("exceptions", exc_id, status="Resolved", resolution_note=f"Assigned section #{section}", resolved_at=now)
    elif action == "later":
        db.update_row("exceptions", exc_id, status="Deferred", resolution_note=note, resolved_at=now)
    elif action == "reopen":
        db.update_row("exceptions", exc_id, status="Open", resolution_note=note, resolved_at="")
    else:
        raise ValueError(f"Unknown exception action: {action}")
    if exc.get("chapter"):
        eligibility.compute_chapter_readiness(db, exc["chapter"])
    db.event(f"Exception {action}", exc_id)
    return db.get("exceptions", exc_id)


# ---------------------------------------------------------------------------
# Full-book persistent resumable orchestration (book_jobs)
# ---------------------------------------------------------------------------

def recover_interrupted_book_jobs(db) -> int:
    rows = db.rows("select id from book_jobs where state in ('Queued','Running')")
    now = utc_now()
    for r in rows:
        db.update_row(
            "book_jobs",
            r["id"],
            state="Paused",
            current_step="Interrupted on restart · ready to resume",
            updated_at=now,
        )
    return len(rows)


def start_book_job(db, book_id: int, catalogue_book_id: int | None = None) -> int:
    db.get("books", book_id)
    active = db.rows(
        "select id from book_jobs where book_id=? and state in ('Queued','Running')", book_id
    )
    if active:
        return active[0]["id"]
    chapters = db.rows("select id from chapters where book=? order by number", book_id)
    docs = db.rows("select id from documents where book=? order by chapter_num, id", book_id)
    total = max(len(chapters), len(docs))
    require(total > 0, "No chapters or documents registered for this textbook yet.")
    now = utc_now()
    return db.add(
        "book_jobs",
        book_id=book_id,
        catalogue_book_id=catalogue_book_id,
        state="Queued",
        current_step="Queued",
        total_chapters=total,
        completed_chapters=0,
        failed_chapters=0,
        checkpoint=dump(
            {
                "chapter_ids": [c["id"] for c in chapters],
                "doc_ids": [d["id"] for d in docs],
                "done": [],
                "errors": {},
            }
        ),
        started_at=now,
        updated_at=now,
    )


def control_book_job(db, job_id: int, op: str) -> str:
    job = db.get("book_jobs", job_id)
    now = utc_now()
    if op == "pause":
        require(job["state"] in ("Queued", "Running"), "Job is not running.")
        db.update_row("book_jobs", job_id, state="Paused", current_step="Paused", updated_at=now)
        return "Paused"
    if op == "cancel":
        require(job["state"] in ("Queued", "Running", "Paused"), "Job already finished.")
        db.update_row("book_jobs", job_id, state="Cancelled", current_step="Cancelled", updated_at=now)
        return "Cancelled"
    if op == "resume":
        require(job["state"] in ("Paused", "Failed"), "Only paused or failed jobs can resume.")
        db.update_row("book_jobs", job_id, state="Queued", current_step="Resuming", error="", updated_at=now)
        return "Queued"
    if op == "retry":
        cp = json.loads(job["checkpoint"] or "{}")
        cp["errors"] = {}
        db.update_row(
            "book_jobs",
            job_id,
            state="Queued",
            failed_chapters=0,
            current_step="Retrying failed chapters",
            error="",
            checkpoint=dump(cp),
            updated_at=now,
        )
        return "Queued"
    raise ValueError(f"Unknown book job action: {op}")


def run_book_job(store, job_id: int, service: AutoPreparationService | None = None) -> None:
    """Process chapters/documents sequentially with checkpointing and recoverable error isolation."""
    svc = service or AutoPreparationService()
    with store.transaction(True) as db:
        job = db.get("book_jobs", job_id)
        if job["state"] != "Queued":
            return
        db.update_row("book_jobs", job_id, state="Running", updated_at=utc_now())
        cp = json.loads(job["checkpoint"] or "{}")
        targets = [("chapter", cid) for cid in cp.get("chapter_ids", [])]
        if not targets:
            targets = [("doc", did) for did in cp.get("doc_ids", [])]
        done_list: list[str] = list(cp.get("done", []))
        errors: dict[str, str] = dict(cp.get("errors", {}))

    for kind, ref in targets:
        token = f"{kind}:{ref}"
        if token in done_list:
            continue
        with store.transaction(True) as db:
            cur = db.get("book_jobs", job_id)
            if cur["state"] != "Running":
                return
            db.update_row("book_jobs", job_id, current_step=f"Preparing {kind} {ref}", updated_at=utc_now())
        try:
            with store.transaction(True) as db:
                if kind == "chapter":
                    svc.prepare_chapter(db, ref)
                else:
                    # Ensure every page without images is extracted lazily if requested externally.
                    svc.prepare_document(db, int(ref))
                done_list.append(token)
                errors.pop(token, None)
                cp["done"] = done_list
                cp["errors"] = errors
                db.update_row(
                    "book_jobs",
                    job_id,
                    completed_chapters=len(done_list),
                    failed_chapters=len(errors),
                    checkpoint=dump(cp),
                    updated_at=utc_now(),
                )
        except Exception as exc:  # noqa: BLE001
            with store.transaction(True) as db:
                errors[token] = str(exc)[:300]
                cp["done"] = done_list
                cp["errors"] = errors
                db.update_row(
                    "book_jobs",
                    job_id,
                    failed_chapters=len(errors),
                    checkpoint=dump(cp),
                    error=str(exc)[:300],
                    updated_at=utc_now(),
                )

    with store.transaction(True) as db:
        cur = db.get("book_jobs", job_id)
        if cur["state"] != "Running":
            return
        final_state = "Completed with warnings" if errors else "Completed"
        db.update_row(
            "book_jobs",
            job_id,
            state=final_state,
            current_step=f"{len(done_list)} prepared, {len(errors)} failed",
            completed_chapters=len(done_list),
            failed_chapters=len(errors),
            completed_at=utc_now(),
            updated_at=utc_now(),
        )
