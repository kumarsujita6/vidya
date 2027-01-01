"""Compact, checksummed local evidence package builder for future direct AI generation.

Never contacts any external provider and never includes duplicate decorative images,
full-page backgrounds, repeated glossary bloat, or coding-agent instructions.
"""

from __future__ import annotations

import hashlib
import json

from . import eligibility, planner
from .database import dump
from .visual_intelligence import NON_ACADEMIC_VISUALS


def _estimate_tokens(text: str) -> int:
    return (len(text.encode("utf-8")) + 3) // 4


def build_compact_package(db, chapter_id: str, task_id: int) -> dict:
    """Build or retrieve a cached compact package for one chapter section task."""
    chapter = db.get("chapters", chapter_id)
    book = db.get("books", chapter["book"])
    task = db.get("tasks", task_id)
    mode = eligibility.effective_mode(db, book_id=chapter["book"])
    source_ids = json.loads(task["sources"])
    if not source_ids:
        return {"skipped": True, "reason": "No sources in task."}

    ph = ",".join("?" for _ in source_ids)
    items = db.rows(
        f"select * from inventory where id in ({ph}) order by doc, num, seq",
        *source_ids,
    )
    items = [it for it in items if not eligibility.is_excluded(it, mode)]

    # Deduplicate visuals: attach only canonical non-background academic figures.
    canonical_assets: dict[str, dict] = {}
    seen_visual_groups: set[int] = set()
    compact_sources: list[dict] = []
    fig_dir = db.root / "page_images/figures"

    for it in items:
        if it["kind"] == "figure":
            vgid = it.get("visual_group_id")
            if vgid and vgid in seen_visual_groups:
                continue
            figs = db.rows("select * from figures where item_id=?", it["id"])
            if figs:
                f = figs[0]
                if f.get("visual_class") in NON_ACADEMIC_VISUALS:
                    continue
                if vgid:
                    seen_visual_groups.add(vgid)
                img_name = f.get("image_file") or ""
                if img_name and (fig_dir / img_name).is_file():
                    canonical_assets[img_name] = {
                        "figure_id": f["id"],
                        "path": f"figures/{img_name}",
                        "bytes": (fig_dir / img_name).stat().st_size,
                        "visual_class": f.get("visual_class", "unknown_visual"),
                    }
                    compact_sources.append(
                        {
                            "id": it["id"],
                            "p": it["num"],
                            "t": "figure",
                            "img": img_name,
                            "cap": f.get("caption", ""),
                        }
                    )
                    continue
        compact_sources.append(
            {
                "id": it["id"],
                "p": it["num"],
                "t": it["kind"],
                "txt": (it["corrected"] or it["original"]).strip(),
            }
        )

    # Compact teaching instruction reference (hash + concise directive, not coding-agent preamble).
    prefs = planner.settings(db)
    brief = planner.template(db, prefs["mode"]).strip()
    brief_hash = hashlib.sha256(brief.encode("utf-8")).hexdigest()[:12]

    payload = {
        "schema": "vidya-compact-pkg-v1",
        "chapterId": chapter_id,
        "taskId": task_id,
        "book": book["title"],
        "grade": book["grade"],
        "subject": book["subject"],
        "mode": prefs["mode"],
        "briefRef": brief_hash,
        "sources": compact_sources,
    }
    serialized = dump(payload)
    # Minimal context checksum includes prompt version, sources, and attached image filenames/sizes.
    checksum_input = serialized + dump(canonical_assets) + brief_hash
    checksum = hashlib.sha256(checksum_input.encode("utf-8")).hexdigest()

    existing = db.rows("select * from evidence_packages where checksum=?", checksum)
    if existing:
        row = existing[0]
        return {
            "id": row["id"],
            "checksum": checksum,
            "cached": True,
            "token_estimate": row["token_estimate"],
            "image_count": row["image_count"],
            "image_bytes": row["image_bytes"],
        }

    total_img_bytes = sum(a["bytes"] for a in canonical_assets.values())
    # Estimate includes compact instructions (~brief tokens) + serialized sources.
    est_tokens = _estimate_tokens(serialized) + _estimate_tokens(brief)
    pkg_id = db.add(
        "evidence_packages",
        chapter=chapter_id,
        task_id=task_id,
        checksum=checksum,
        token_estimate=est_tokens,
        image_count=len(canonical_assets),
        image_bytes=total_img_bytes,
        payload_json=serialized,
        assets_json=dump(canonical_assets),
    )
    return {
        "id": pkg_id,
        "checksum": checksum,
        "cached": False,
        "token_estimate": est_tokens,
        "image_count": len(canonical_assets),
        "image_bytes": total_img_bytes,
    }


def build_chapter_packages(db, chapter_id: str) -> list[dict]:
    """Build cached compact evidence packages for every active non-stale section task."""
    tasks = db.rows(
        "select id from tasks where chapter=? and archived=0 and stale=0 order by id",
        chapter_id,
    )
    return [build_compact_package(db, chapter_id, t["id"]) for t in tasks]
