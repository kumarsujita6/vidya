"""Persistent processing job queue with safe restart recovery."""

from __future__ import annotations

import json

from .providers import utc_now_iso

JOB_TYPES = (
    "catalogue_refresh",
    "pdf_download",
    "document_register",
    "page_extract",
    "layout_analysis",
    "paragraph_reconstruct",
    "ocr",
    "figure_extract",
    "inventory_prepare",
)


def create_job(
    db,
    task_type: str,
    label: str = "",
    total: int = 0,
    book_id: int | None = None,
    doc_id: int | None = None,
    chapter_id: str | None = None,
    checkpoint: dict | None = None,
) -> int:
    if task_type not in JOB_TYPES:
        raise ValueError(f"Unsupported task type: {task_type}")
    return db.add(
        "processing_jobs",
        task_type=task_type,
        state="Queued",
        progress=0,
        total=total,
        label=label,
        book_id=book_id,
        doc_id=doc_id,
        chapter_id=chapter_id,
        checkpoint=json.dumps(checkpoint or {}),
    )


def update_job(
    db,
    job_id: int,
    state: str | None = None,
    progress: int | None = None,
    total: int | None = None,
    error: str | None = None,
    checkpoint: dict | None = None,
) -> None:
    fields: dict = {}
    if state is not None:
        fields["state"] = state
        if state == "Running":
            fields["started_at"] = utc_now_iso()
        elif state in ("Completed", "Failed", "Cancelled"):
            fields["completed_at"] = utc_now_iso()
    if progress is not None:
        fields["progress"] = progress
    if total is not None:
        fields["total"] = total
    if error is not None:
        fields["error"] = error[:400]
    if checkpoint is not None:
        fields["checkpoint"] = json.dumps(checkpoint)
    if fields:
        db.update_row("processing_jobs", job_id, **fields)


def recover_interrupted_jobs(db) -> int:
    """Safely mark any Running jobs interrupted by restart as Paused without losing checkpoints."""
    rows = db.rows("select id from processing_jobs where state='Running'")
    for r in rows:
        db.update_row(
            "processing_jobs",
            r["id"],
            state="Paused",
            error="Paused after Studio restart; safe to resume.",
        )
    return len(rows)


def list_jobs(db, limit: int = 40) -> list[dict]:
    return db.rows(
        "select * from processing_jobs order by id desc limit ?",
        limit,
    )
