"""Bulk local PDF import helpers with numeric chapter ordering and duplicate checks."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from . import inventory, pdf_service
from .database import require


def detect_chapter_number(filename: str) -> tuple[int, str]:
    """Infer likely chapter number and role from a filename without relying on alphabetic sorting.

    Returns (sort_number, role). Prelims use 0; appendix/answers use 900+.
    """
    stem = Path(filename).stem.lower()
    if re.search(r"(prelim|preface|front|cover|toc|contents|ps$)", stem):
        return 0, "front_matter"
    if re.search(r"(glossary|gl$)", stem):
        return 950, "glossary"
    if re.search(r"(answer|ans$|key$)", stem):
        return 960, "answer_key"
    if re.search(r"(appendix|app)", stem):
        return 940, "appendix"
    # Match explicit chapter/unit/lesson numbers: "ch_02", "chapter-10", "leph102" -> last 2 digits
    m = re.search(r"(?:chapter|chap|ch|unit|lesson)[_\-\s]*0*(\d{1,3})", stem)
    if m:
        return int(m.group(1)), "chapter"
    # Match NCERT-style file codes like "fesc103.pdf" (digits ending in 2-digit chapter index)
    m_ncert = re.match(r"^[a-z]{3,6}\d(\d{2})$", stem)
    if m_ncert:
        return int(m_ncert.group(1)), "chapter"
    # Match leading or standalone numeric tokens ("10_motion", "2.pdf", "part 3")
    m_num = re.search(r"(?:^|[^a-z0-9])0*(\d{1,3})(?:[^0-9]|$)", stem)
    if m_num:
        return int(m_num.group(1)), "chapter"
    return 999, "chapter"


def natural_chapter_sort_key(filename: str) -> tuple[int, list]:
    """Sort filenames numerically so 1, 2, ... 9, 10, 11 never becomes 1, 10, 11, 2."""
    num, _ = detect_chapter_number(filename)
    parts = [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", filename)]
    return (num, parts)


def preview_bulk_files(db, files: list[tuple[str, bytes]]) -> list[dict]:
    """Validate and order uploaded chapter PDFs for preview before registration."""
    existing_digests = {
        r["digest"]: r["name"] for r in db.rows("select digest, name from documents")
    }
    seen_batch: set[str] = set()
    entries = []
    for name, data in files:
        digest = hashlib.sha256(data).hexdigest() if data else ""
        ch_num, role = detect_chapter_number(name)
        valid_pdf = name.lower().endswith(".pdf") and data.startswith(b"%PDF-")
        duplicate_of = existing_digests.get(digest, "")
        if not duplicate_of and digest in seen_batch:
            duplicate_of = "another file in this batch"
        if digest:
            seen_batch.add(digest)
        clean_title = re.sub(r"[_\-]+", " ", Path(name).stem).strip().title()
        entries.append(
            {
                "filename": name,
                "chapter_num": ch_num if ch_num < 900 else 0,
                "role": role,
                "title": clean_title,
                "size": len(data),
                "sha256": digest,
                "valid_pdf": valid_pdf,
                "duplicate_of": duplicate_of,
                "sort_key": natural_chapter_sort_key(name),
            }
        )
    entries.sort(key=lambda e: e["sort_key"])
    for e in entries:
        e.pop("sort_key", None)
    return entries


def register_bulk(
    db,
    book_id: int,
    items: list[dict],
) -> list[dict]:
    """Register validated bulk PDFs in user-confirmed numeric order for one textbook.

    Each item dict contains: filename, data, chapter_num, title, role.
    """
    db.get("books", book_id)
    require(items, "Select at least one PDF file.")
    ordered_items = sorted(
        items,
        key=lambda x: (int(x.get("chapter_num") or 999), natural_chapter_sort_key(x["filename"])),
    )
    results = []
    for entry in ordered_items:
        name = entry["filename"]
        data = entry["data"]
        ch_num = int(entry.get("chapter_num") or 0)
        try:
            doc_id = pdf_service.register(db, book_id, name, data)
            digest = hashlib.sha256(data).hexdigest()
            db.update_row(
                "documents",
                doc_id,
                source_provider="bulk_local",
                chapter_num=ch_num if ch_num > 0 else None,
                source_checksum=digest,
            )
            if entry.get("create_chapter") and ch_num > 0:
                slug = re.sub(r"[^a-z0-9]+", "_", f"ch_{ch_num}_{entry.get('title', '')}".lower()).strip("_")[:60]
                if not slug or not slug[0].isalpha():
                    slug = f"ch_{ch_num}_{doc_id}"
                if not db.rows("select id from chapters where id=?", slug):
                    inventory.chapter(
                        db,
                        {
                            "chapter": slug,
                            "book": book_id,
                            "number": ch_num,
                            "en": entry.get("title") or f"Chapter {ch_num}",
                        },
                    )
                    pages_n = db.get("documents", doc_id)["pages"]
                    inventory.assign(db, doc_id, 1, pages_n, slug)
            results.append({"filename": name, "doc_id": doc_id, "status": "Imported", "chapter_num": ch_num})
        except ValueError as exc:
            results.append({"filename": name, "doc_id": None, "status": "Skipped", "error": str(exc)})
    db.event("Bulk PDF import", f"{sum(1 for r in results if r['doc_id'])}/{len(results)} imported")
    return results
