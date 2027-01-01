"""Consistent SQLite backups and versioned schema migrations for VIDYA Studio."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

SCHEMA_VERSION = 9


def script(conn, sql):
    # executescript implicitly commits open transactions on Python 3.12.
    statement = ""
    for char in sql:
        statement += char
        if char == ";" and sqlite3.complete_statement(statement):
            conn.execute(statement)
            statement = ""
    if statement.strip():
        conn.execute(statement)

BOOK_V5_COLS = [
    ("processing_mode", "text default ''"),
]

PAGE_V5_COLS = [
    ("machine_status", "text default 'Unprocessed'"),
    ("readiness_state", "text default 'Not processed'"),
]

ITEM_V5_COLS = [
    ("machine_status", "text default 'Unprocessed'"),
    ("machine_class", "text default ''"),
    ("machine_confidence", "text default ''"),
    ("policy_version", "text default ''"),
    ("virtual_group_id", "integer"),
    ("visual_group_id", "integer"),
]

FIGURE_V5_COLS = [
    ("visual_class", "text default 'unknown_visual'"),
    ("visual_group_id", "integer"),
    ("is_canonical", "integer default 1"),
    ("image_phash", "text default ''"),
    ("page_coverage", "real default 0"),
]

V5_TABLES_SQL = """
create table if not exists auto_exclusions(
 id integer primary key, doc integer references documents, page integer references pages,
 item_id integer references items, classification text, reason text, evidence text default '',
 policy_version text, created text default current_timestamp,
 reversed integer default 0, reversed_at text default ''
);
create index if not exists auto_excl_doc on auto_exclusions(doc, reversed);
create table if not exists exceptions(
 id integer primary key, doc integer references documents, page integer references pages,
 item_id integer references items, figure_id integer references figures,
 chapter text references chapters, category text, severity text,
 summary text, detail text default '', status text default 'Open',
 resolution_note text default '', created text default current_timestamp,
 resolved_at text default ''
);
create index if not exists exc_doc_status on exceptions(doc, status, severity);
create table if not exists virtual_groups(
 id integer primary key, doc integer references documents, page integer references pages,
 group_kind text default 'paragraph', label text default '',
 member_item_ids text default '[]', combined_text text default '',
 reading_order integer default 0, cross_page integer default 0,
 confidence text default 'Medium', policy_version text default ''
);
create table if not exists visual_groups(
 id integer primary key, doc integer references documents, page integer references pages,
 canonical_figure_id integer references figures, member_figure_ids text default '[]',
 visual_class text default 'unknown_visual', page_coverage real default 0,
 repeated_pages integer default 1, bbox text default '[]', caption text default '',
 confidence text default 'Medium', reason text default ''
);
create table if not exists chapter_readiness(
 chapter text primary key references chapters, readiness_state text default 'Not processed',
 total_items integer default 0, auto_prepared integer default 0,
 auto_excluded integer default 0, human_reviewed integer default 0,
 critical_exceptions integer default 0, warning_exceptions integer default 0,
 pages_processed integer default 0, total_pages integer default 0,
 ready_sections integer default 0, updated_at text default current_timestamp
);
create table if not exists evidence_packages(
 id integer primary key, chapter text references chapters, task_id integer references tasks,
 checksum text unique, token_estimate integer default 0,
 image_count integer default 0, image_bytes integer default 0,
 payload_json text default '{}', assets_json text default '{}',
 created text default current_timestamp
);
create table if not exists book_jobs(
 id integer primary key, book_id integer references books,
 catalogue_book_id integer references catalogue_books,
 state text default 'Queued', current_step text default '',
 total_chapters integer default 0, completed_chapters integer default 0,
 failed_chapters integer default 0, checkpoint text default '{}',
 error text default '', started_at text default '',
 updated_at text default '', completed_at text default ''
);
"""

DOCUMENT_NEW_COLS = [
    ("source_url", "text default ''"),
    ("source_provider", "text default ''"),
    ("book_code", "text default ''"),
    ("chapter_num", "integer"),
    ("extraction_version", "integer default 2"),
    ("source_checksum", "text default ''"),
    ("modified_flag", "integer default 0"),
]

PAGE_NEW_COLS = [
    ("layout_mode", "text default ''"),
    ("ocr_text", "text default ''"),
    ("ocr_engine", "text default ''"),
    ("ocr_lang", "text default ''"),
    ("ocr_confidence", "text default ''"),
    ("chapter_role", "text default 'chapter'"),
    ("raw_lines_json", "text default '[]'"),
    ("regions_json", "text default '[]'"),
    ("reconstruction_version", "integer default 0"),
]

ITEM_NEW_COLS = [
    ("raw_line_ids", "text default '[]'"),
    ("page_refs", "text default '[]'"),
    ("extraction_method", "text default 'pdfplumber'"),
    ("reconstruction_version", "integer default 0"),
    ("latex", "text default ''"),
    ("container_id", "integer"),
    ("header_footer_flag", "integer default 0"),
]

NEW_TABLES_SQL = """
create table if not exists catalogue_cache(
 id integer primary key, provider text unique, fetched_at text, source_url text,
 raw_sha256 text, book_count integer default 0, status text default 'Cached', notes text default ''
);
create table if not exists catalogue_books(
 id integer primary key, provider text, book_code text, curriculum text, grade integer,
 subject text, medium text default 'English', language text default 'en', title text,
 publisher text default 'NCERT', academic_year text default '', edition text default '',
 chapter_count integer default 0, official_url text default '', zip_url text default '',
 source_ref text default '', last_checked text default '', verification_status text default 'Discovered',
 rights_note text default '', unique(provider, book_code, edition)
);
create table if not exists catalogue_chapters(
 id integer primary key, catalogue_book integer references catalogue_books,
 chapter_num integer, title text, url text, is_prelims integer default 0,
 last_checked text default '', content_length integer default 0, etag text default '',
 sha256 text default '', status text default 'Discovered', local_doc integer references documents,
 unique(catalogue_book, chapter_num, is_prelims)
);
create table if not exists acquisition_jobs(
 id integer primary key, job_type text default 'pdf_download', state text default 'Queued',
 url text, target_book integer references books, catalogue_chapter integer references catalogue_chapters,
 chapter_num integer, label text default '', temp_path text default '',
 bytes_downloaded integer default 0, total_bytes integer default 0,
 sha256 text default '', etag text default '', retries integer default 0,
 error text default '', checkpoint text default '{}',
 started_at text default '', updated_at text default '', completed_at text default '',
 doc_id integer references documents, created text default current_timestamp
);
create table if not exists raw_lines(
 id integer primary key, page integer references pages, line_index integer, text text,
 x0 real, top real, x1 real, bottom real, font_name text default '', font_size real default 0,
 is_bold integer default 0, column_idx integer default 0,
 extraction_method text default 'pdfplumber', extraction_version integer default 2,
 created text default current_timestamp
);
create index if not exists raw_lines_page on raw_lines(page, line_index);
create table if not exists layout_regions(
 id integer primary key, page integer references pages, region_type text,
 x0 real, top real, x1 real, bottom real, reading_order integer default 0,
 confidence text default 'Estimated', meta text default '{}',
 extraction_version integer default 2
);
create index if not exists layout_regions_page on layout_regions(page, reading_order);
create table if not exists figures(
 id integer primary key, page integer references pages, item_id integer references items,
 figure_number text default '', caption text default '', caption_item integer references items,
 activity_item integer references items, x0 real default 0, top real default 0,
 x1 real default 0, bottom real default 0, image_file text default '',
 width integer default 0, height integer default 0, source_kind text default 'raster',
 rights_status text default 'restricted_source', verification_status text default 'Figure detected',
 related_item integer references items, notes text default ''
);
create table if not exists tables_structured(
 id integer primary key, page integer references pages, item_id integer references items,
 rows_json text default '[]', col_count integer default 0, row_count integer default 0,
 has_header integer default 1, uncertain_merges integer default 0,
 bbox text default '[]', image_file text default '', notes text default ''
);
create table if not exists containers(
 id integer primary key, chapter text references chapters, doc integer references documents,
 kind text, label text default '', title text default '', start_page integer, end_page integer,
 status text default 'Pending'
);
create table if not exists chapter_boundaries(
 id integer primary key, doc integer references documents, chapter_num integer,
 title text, role text default 'chapter', start_page integer, end_page integer,
 source text default 'heuristic', confidence text default 'Estimated',
 confirmed integer default 0
);
create table if not exists header_footer_candidates(
 id integer primary key, doc integer references documents, pattern text,
 position text default 'header', page_count integer default 0,
 item_ids text default '[]', status text default 'Proposed'
);
create table if not exists processing_jobs(
 id integer primary key, task_type text, state text default 'Queued',
 progress integer default 0, total integer default 0, retries integer default 0,
 error text default '', checkpoint text default '{}',
 book_id integer references books, doc_id integer references documents,
 chapter_id text references chapters, label text default '',
 started_at text default '', completed_at text default '',
 created text default current_timestamp
);
"""


def backup_sqlite(db_path: Path, reason: str = "manual") -> Path:
    """Create a consistent SQLite backup using SQLite's online backup API."""
    backup_dir = db_path.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    safe_reason = "".join(c if c.isalnum() or c in "-_" else "_" for c in reason)[:32]
    target = backup_dir / f"studio-{safe_reason}-{stamp}.sqlite3"
    suffix = 1
    while target.exists():
        target = backup_dir / f"studio-{safe_reason}-{stamp}-{suffix}.sqlite3"
        suffix += 1
    src = sqlite3.connect(db_path, timeout=30)
    dst = sqlite3.connect(target, timeout=30)
    try:
        with dst:
            src.backup(dst)
            if dst.execute("pragma foreign_key_check").fetchone():
                raise RuntimeError("Backup foreign key check failed")
            if dst.execute("pragma integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("Backup integrity check failed")
    finally:
        dst.close()
        src.close()
    return target


def _existing_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f"pragma table_info({table})").fetchall()}


def _has_user_tables(conn: sqlite3.Connection) -> bool:
    rows = conn.execute(
        "select name from sqlite_master where type='table' and name not like 'sqlite_%'"
    ).fetchall()
    return bool(rows)


def _add_columns(conn: sqlite3.Connection, table: str, specs: list[tuple[str, str]]) -> None:
    cols = _existing_columns(conn, table)
    for name, ddl in specs:
        if name not in cols:
            conn.execute(f"alter table {table} add column {name} {ddl}")


def migrate_database(db_path: Path, base_schema_sql: str) -> tuple[int, int, Path | None]:
    """Ensure base schema and run versioned migrations with automatic pre-migration backup.

    Returns (old_version, new_version, backup_path_or_none).
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    backup_path: Path | None = None

    # Inspect current schema version before altering an existing populated database.
    existed = db_path.exists() and db_path.stat().st_size > 0
    old_version = 0
    if existed:
        probe = sqlite3.connect(db_path, timeout=30)
        try:
            old_version = int(probe.execute("pragma user_version").fetchone()[0])
            populated = _has_user_tables(probe)
        finally:
            probe.close()
        if old_version > SCHEMA_VERSION:
            raise RuntimeError("Use a newer Studio version for this workspace")
        if old_version == SCHEMA_VERSION:
            return old_version, SCHEMA_VERSION, None
        if populated and old_version < SCHEMA_VERSION:
            backup_path = backup_sqlite(db_path, reason=f"pre-v{SCHEMA_VERSION}")

    conn = sqlite3.connect(db_path, timeout=30)
    try:
        conn.execute("pragma foreign_keys=off")
        with conn:
            conn.execute("begin immediate")
            script(conn, base_schema_sql)
            # v1 -> v2 additive migrations (safe to re-run idempotently).
            _add_columns(conn, "documents", DOCUMENT_NEW_COLS)
            _add_columns(conn, "pages", PAGE_NEW_COLS)
            _add_columns(conn, "items", ITEM_NEW_COLS)
            script(conn, NEW_TABLES_SQL)
            script(conn, """
              create table if not exists prompt_versions(id integer primary key,mode text,body text,created text default current_timestamp);
              create table if not exists ai_units(id integer primary key,task integer references tasks, mode text, version text, language text, prompt text, checksum text unique, assets text, selection text, base integer, state text default 'Prepared', provider text default 'Manual', error text default '', raw text, usage text, result_version integer, batch text, created text default current_timestamp);
              create table if not exists ai_history(id integer primary key,unit integer references ai_units,state text,detail text,created text default current_timestamp);
              create table if not exists preferences(name text primary key, value text);
              create table if not exists page_failures(page integer primary key references pages, error text);
              create table if not exists auto_process(job integer primary key references acquisition_jobs);
              create table if not exists oriented_lines(page integer references pages, angle integer, box text, original text, reconstructed text, category text, unique(page,box,original));
            """)
            # v4 -> v5 additive dual-track preparation, exceptions, visual groups & book automation.
            _add_columns(conn, "books", BOOK_V5_COLS)
            _add_columns(conn, "pages", PAGE_V5_COLS)
            _add_columns(conn, "items", ITEM_V5_COLS)
            _add_columns(conn, "figures", FIGURE_V5_COLS)
            script(conn, V5_TABLES_SQL)
            script(conn, """
              create table if not exists plan_calls(
                id integer primary key, chapter text, account text, fingerprint text unique,
                prefs text, packet text, kind text, state text, batch text, detail text default '',
                created text default current_timestamp);
              create table if not exists plan_attempts(
                id integer primary key, call_id integer references plan_calls,
                state text, usage text default '{}', duration real, detail text default '',
                created text default current_timestamp);
              create table if not exists responses(
                id integer primary key references plan_attempts, state text not null,
                raw text, terminal text, verified integer default 0);
              create table if not exists stream_events(
                id integer primary key, attempt integer references responses,
                event text not null);
              create index if not exists stream_by_attempt on stream_events(attempt,id);
              create table if not exists response_checks(
                id integer primary key, attempt integer references responses,
                operation text, errors text, recovered text, created text default current_timestamp);
              create table if not exists lesson_parts(
                attempt integer references responses, task integer references tasks,
                state text, blocks text, missing text, issues text, flag integer,
                parent integer references responses, primary key(attempt,task));
              create table if not exists response_units(
                attempt integer references responses, task integer references tasks,
                unit integer unique references ai_units, primary key(attempt,task));
            """)
            # Rebuild inventory view so it exposes newly added item columns cleanly.
            conn.execute("drop view if exists inventory")
            conn.execute(
                """create view inventory as
                   select i.*, p.doc, p.num, p.printed, p.relative, p.chapter, p.reviewed, d.book
                   from items i
                   join pages p on p.id = i.page
                   join documents d on d.id = p.doc
                   where i.merged is null"""
            )
            script(conn, (Path(__file__).parent/"factory/schema.sql").read_text("utf8"))
            if conn.execute("pragma foreign_key_check").fetchone():
                raise RuntimeError("Migration failed referential checks")
            conn.execute(f"pragma user_version = {SCHEMA_VERSION}")
            if backup_path is not None:
                conn.execute(
                    "insert into events(action, ref, evidence) values (?, ?, ?)",
                    (
                        f"Migrated schema v{old_version} -> v{SCHEMA_VERSION}",
                        str(SCHEMA_VERSION),
                        f'{{"backup": "{backup_path.name}"}}',
                    ),
                )
        conn.execute("pragma foreign_keys=on")
    finally:
        conn.close()
    return old_version, SCHEMA_VERSION, backup_path
