"""Shared processing mode, dual-track eligibility, and chapter readiness rules."""

from __future__ import annotations

from datetime import UTC, datetime

PROCESSING_MODES = ("AUTOMATIC", "ASSISTED", "MANUAL")
UI_MODES = ("SIMPLE", "ADVANCED")
MACHINE_STATUSES = (
    "Unprocessed",
    "AutoPrepared",
    "AutoExcluded",
    "Exception",
    "RecoveryRequired",
    "PreparationFailed",
)
READINESS_STATES = (
    "Not processed",
    "Processing",
    "Automatically prepared",
    "Ready for draft generation",
    "Ready with warnings",
    "Blocked by missing evidence",
    "Draft generated",
    "Teacher reviewed",
    "Approved for export",
)


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _pref(db, name: str, default: str) -> str:
    rows = db.rows("select value from preferences where name=?", name)
    return rows[0]["value"] if rows else default


def set_pref(db, name: str, value: str) -> None:
    db.execute("insert or replace into preferences(name, value) values(?, ?)", (name, value))


def global_processing_mode(db) -> str:
    mode = _pref(db, "processing_mode", "AUTOMATIC").upper()
    return mode if mode in PROCESSING_MODES else "AUTOMATIC"


def set_global_processing_mode(db, mode: str) -> None:
    clean = mode.upper().strip()
    if clean not in PROCESSING_MODES:
        raise ValueError(f"Unsupported processing mode: {mode}")
    set_pref(db, "processing_mode", clean)


def ui_mode(db) -> str:
    val = _pref(db, "ui_mode", "SIMPLE").upper()
    return val if val in UI_MODES else "SIMPLE"


def set_ui_mode(db, mode: str) -> None:
    clean = mode.upper().strip()
    if clean not in UI_MODES:
        raise ValueError(f"Unsupported UI mode: {mode}")
    set_pref(db, "ui_mode", clean)


def effective_mode(db, book_id: int | None = None, chapter_id: str | None = None) -> str:
    """Resolve processing mode: textbook override -> global default -> AUTOMATIC."""
    if chapter_id and not book_id:
        rows = db.rows("select book from chapters where id=?", chapter_id)
        if rows:
            book_id = rows[0]["book"]
    if book_id:
        rows = db.rows("select processing_mode from books where id=?", book_id)
        if rows:
            override = (rows[0]["processing_mode"] or "").upper().strip()
            if override in PROCESSING_MODES:
                return override
    return global_processing_mode(db)


def is_excluded(item: dict, mode: str) -> bool:
    """True when an item is excluded from generation under the active processing mode."""
    human_status = item.get("status", "Pending")
    if human_status in ("Excluded", "Decorative"):
        return True
    if human_status == "Reviewed":
        return False
    if mode in ("AUTOMATIC", "ASSISTED"):
        return item.get("machine_status") == "AutoExcluded"
    return False


def is_item_eligible_for_draft(
    item: dict,
    mode: str,
    critical_item_ids: set[int] | None = None,
    has_page_image: bool = True,
) -> bool:
    """Single source of truth determining whether a source item can enter a draft task."""
    if is_excluded(item, mode):
        return False
    human_status = item.get("status", "Pending")
    machine_status = item.get("machine_status", "Unprocessed")
    page_reviewed = bool(item.get("reviewed", 0))
    critical = critical_item_ids or set()

    if mode == "MANUAL":
        return page_reviewed and human_status == "Reviewed"

    if not has_page_image:
        return False
    if item["id"] in critical:
        return False
    if human_status == "Reviewed":
        return True
    if mode == "ASSISTED":
        return machine_status == "AutoPrepared"
    # AUTOMATIC: allow AutoPrepared and Warning-level Exception items cleanly into drafts;
    # keep human review status completely untouched.
    return machine_status in ("AutoPrepared", "Exception")


def is_item_eligible_for_approval(item: dict) -> bool:
    """Strict human-only gate required for final approved exports."""
    if item.get("status") in ("Excluded", "Decorative"):
        return False
    return bool(item.get("reviewed", 0)) and item.get("status") == "Reviewed"


def open_exception_sets(db, doc_ids: list[int] | None = None, chapter_id: str | None = None) -> tuple[set[int], set[int], int, int]:
    """Return (critical_item_ids, warning_item_ids, critical_count, warning_count)."""
    if chapter_id:
        rows = db.rows(
            "select item_id, severity from exceptions where status='Open' and (chapter=? or page in (select id from pages where chapter=?))",
            chapter_id,
            chapter_id,
        )
    elif doc_ids:
        ph = ",".join("?" for _ in doc_ids)
        rows = db.rows(
            f"select item_id, severity from exceptions where status='Open' and doc in ({ph})",
            *doc_ids,
        )
    else:
        rows = db.rows("select item_id, severity from exceptions where status='Open'")
    crit_ids: set[int] = set()
    warn_ids: set[int] = set()
    crit_n = 0
    warn_n = 0
    for r in rows:
        if r["severity"] == "Critical":
            crit_n += 1
            if r["item_id"]:
                crit_ids.add(r["item_id"])
        elif r["severity"] == "Warning":
            warn_n += 1
            if r["item_id"]:
                warn_ids.add(r["item_id"])
    return crit_ids, warn_ids, crit_n, warn_n


def compute_chapter_readiness(db, chapter_id: str, persist: bool = True) -> dict:
    """Compute honest dual-track readiness counts without conflating machine prep and teacher review."""
    ch = db.get("chapters", chapter_id)
    mode = effective_mode(db, book_id=ch["book"])
    pages = db.rows("select id, num, image, state, reviewed, machine_status from pages where chapter=? order by doc, num", chapter_id)
    items = db.rows("select * from inventory where chapter=? order by doc, num, seq", chapter_id)
    crit_ids, _warn_ids, crit_n, warn_n = open_exception_sets(db, chapter_id=chapter_id)

    total_pages = len(pages)
    processed_pages = sum(1 for p in pages if p["image"])
    active_book_jobs = db.rows(
        "select id from book_jobs where book_id=? and state in ('Queued','Running')", ch["book"]
    )
    active_proc_jobs = db.rows(
        "select id from processing_jobs where doc_id in (select distinct doc from pages where chapter=?) and state in ('Queued','Running')",
        chapter_id,
    )

    total_items = len(items)
    auto_prepared = sum(1 for i in items if i.get("machine_status") == "AutoPrepared")
    auto_excluded = sum(1 for i in items if i.get("machine_status") == "AutoExcluded" and i.get("status") != "Reviewed")
    human_reviewed = sum(1 for i in items if i.get("status") == "Reviewed")
    eligible_draft = sum(1 for i in items if is_item_eligible_for_draft(i, mode, crit_ids, has_page_image=True))

    tasks = db.rows("select * from tasks where chapter=? and archived=0", chapter_id)
    ready_sections = sum(1 for t in tasks if not t["stale"])
    drafted_tasks = sum(1 for t in tasks if t["version"] > 0 and not t["stale"])
    approved_tasks = sum(1 for t in tasks if t["academic"] and t["translated"] and not t["stale"])

    all_pages_reviewed = bool(pages) and all(p["reviewed"] for p in pages)
    all_items_human = bool(items) and all(
        i["status"] in ("Reviewed", "Excluded", "Decorative") for i in items
    )

    if active_book_jobs or active_proc_jobs:
        state = "Processing"
    elif total_pages == 0 or processed_pages == 0:
        state = "Not processed"
    elif ch["approved"] and all_pages_reviewed and approved_tasks == len(tasks) and tasks:
        state = "Approved for export"
    elif all_pages_reviewed and all_items_human and (not tasks or approved_tasks == len(tasks)):
        state = "Teacher reviewed"
    elif drafted_tasks > 0:
        state = "Draft generated"
    elif eligible_draft == 0 and (crit_n > 0 or processed_pages < total_pages):
        state = "Blocked by missing evidence"
    elif mode == "MANUAL" and not all_items_human:
        state = "Automatically prepared" if auto_prepared > 0 else "Processing"
    elif crit_n > 0 or warn_n > 0:
        state = "Ready with warnings"
    elif eligible_draft > 0:
        state = "Ready for draft generation"
    else:
        state = "Automatically prepared"

    summary = {
        "chapter": chapter_id,
        "mode": mode,
        "readiness_state": state,
        "total_items": total_items,
        "auto_prepared": auto_prepared,
        "auto_excluded": auto_excluded,
        "human_reviewed": human_reviewed,
        "eligible_draft": eligible_draft,
        "critical_exceptions": crit_n,
        "warning_exceptions": warn_n,
        "pages_processed": processed_pages,
        "total_pages": total_pages,
        "ready_sections": ready_sections,
        "drafted_sections": drafted_tasks,
        "updated_at": utc_now(),
    }
    if persist:
        db.execute(
            """insert or replace into chapter_readiness(
               chapter, readiness_state, total_items, auto_prepared, auto_excluded,
               human_reviewed, critical_exceptions, warning_exceptions,
               pages_processed, total_pages, ready_sections, updated_at
            ) values (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                chapter_id,
                state,
                total_items,
                auto_prepared,
                auto_excluded,
                human_reviewed,
                crit_n,
                warn_n,
                processed_pages,
                total_pages,
                ready_sections,
                summary["updated_at"],
            ),
        )
    return summary
