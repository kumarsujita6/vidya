# Studio 0.4.0 · H verified

Six focused export tests passed. All three existing JSON fixtures validated. Android Gradle offline build passed, lint 0 errors / 18 advisories. Fresh JVM run 19 passed including production importer. Android runtime unchanged.

Next · I · full regression, code quality, migration and dashboard checks, documentation

# Studio 0.4.0 · G verified

Six focused coverage, repair, approval and route tests passed. Quality warnings are advisory. Replacing approved content requires separate confirmation.

Next · H · Android import contract and export regression checks

# Studio 0.4.0 · F verified

Five focused provider and queue checks passed. Synthetic generation, rate limit pause, restart and cancellation tested. No live calls. Codex native CLI pinned to detected version; manual fallback for agy.

Next · G · quality dimensions, candidate comparison, targeted repair and conscious adoption

# Studio 0.4.0 · E verified

Planner, discovery and upgrade tests passed. Setup defaults to Teacher Master, 5 tasks and 1 format retry. Schema 4 additive tables tested in temporary workspace.

Next · F · explicit generation queue, structured results and usage

# Studio 0.4.0 · D verified

Discovery route test passed. Installed Codex CLI 0.180.0 signed in with ChatGPT. agy 1.6.7 status succeeded, manual only. No live generation attempted.

Next · E · versioned prompts and section planner

# Studio 0.4.0 · C verified

11 focused tests passed plus rotation and processing rerun. Live pre-v3 backup studio-pre-v3-20261231T192003Z.sqlite3. Doc 2 processed 6 remaining pages, original 2 retained. 8/8 text, no OCR or failures, all await review. One chapter label and two proposed side-margin groups (4 + 3). Original geometry and extracted text retained.

Next · D · subscription CLI discovery and AI workspace

# Studio 0.4.0 · B verified

Temporary backup copy migrated to schema 3. Real document 2 resumed pages 3–8 with 8 processed, 0 failures, 8 awaiting review. Integrity OK. Four focused tests passed. No live changes yet.

Next · C · orientation and layout evidence, run live remaining pages only after testing

# Studio 0.4.0 · A verified

Five focused tests and Node GET/progress checks passed. SQLite backup workspace/database/backups/studio-v040-start-20261231T191359Z.sqlite3 verified before changes.

Next · B · resumable whole-document processing

# Studio v0.3.1 · Android v0.2.0

Studio runs locally on Windows at http://127.0.0.1:8765. See [installation and workflow](../studio/README.md) and [Android compatibility](../studio/ANDROID_CONTRACT.md). Android runtime, schema, and version (`0.2.0`, `versionCode 2`) are unchanged in this milestone.

## Studio v0.3.1 · 2027-01-01 (branch `feature/vidya-studio-v0.3.1`)

Completed
- **Safe database migration v0 → v2** (`studio/app/migrations.py`): online SQLite backup (`studio/workspace/database/backups/studio-pre-v2-20261231T184404Z.sqlite3` manual + automatic pre-migration `studio-pre-v2-20261231T184909Z.sqlite3`), tested on a temporary copy before migrating live workspace. All existing rows preserved (`books:1, chapters:1, documents:1, pages:2, items:20, tasks:1, drafts:1, exports:1, events:54`).
- **Textbook Acquisition & Official NCERT Discovery** (`providers.py`, `/acquire`): live read-only discovery against `https://ncert.nic.in/textbook.php` using OS TLS store (`ssl.create_default_context()`, full cert verification, never `verify=False`). Discovered **555 active Class 6–10 books** (55 English-medium incl. `Gujrati` typo now filtered, 21 Odia-medium incl. `forcu1` Science Curiosity & `forgp1` Math Ganita Prakash). Verified chapter URL `https://ncert.nic.in/textbook/pdf/fecu101.pdf` (`2,844,408` bytes, HTTP 200 `application/pdf`). 24-hour SQLite catalogue cache with manual refresh.
- **Resumable HTTPS Download Engine** (`downloader.py`): strict HTTPS + approved-host allowlist + hop-by-hop redirect validation + private/loopback IP SSRF blocking, rate limiting, concurrency cap (2), HTTP `Range` pause/resume, cancel/retry, HTML error-page detection, `%PDF-` + PDFium validation, SHA-256 deduplication, atomic completion, upstream change flagging, and restart recovery.
- **Bulk Local PDF Import & Job Queue** (`bulk_import.py`, `jobs.py`): multi-file / folder import with natural numeric ordering (`1, 2, ... 9, 10, 11`), duplicate checks, preview editing, and persistent `processing_jobs` with restart recovery.
- **Layout-Aware PDF Processing** (`layout.py`, `pdf_service.py`): immutable `raw_lines` layer, wide-gutter splitting & two-column reading order, deterministic paragraph reconstruction with hard guards, cross-page continuation & activity containers, repeated header/footer proposed exclusions, raster & vector figure cropping + caption linking + rights tracking, structured 2/3/5-column & multi-line cell table extraction, equation/superscript flagging + Studio-only LaTeX field (excluded from Android v1 JSON), and chapter boundary detection. Classic `demo.py` compatibility preserved (`sand_and_salt.json` byte-for-byte identical).
- **Optional Local OCR** (`ocr.py`): detects local Tesseract (`eng`/`ori`) offline; currently **not installed** on this Windows host, so manual transcription stays active with clear setup guidance.
- **Improved UI**: new `/acquire` section (5 tabs), upgraded PDF Inspector (collapsible sidebar, sticky toolbar, Fit W/P/zoom, reading-order/figure/table/math overlays, keyboard navigation, manual figure crop, table editor, LaTeX input), Settings OCR/backup/jobs panels, and honest 6-stage Source Quality Dashboard on `/`.

Verification on Windows
- **51/51 pytest tests passed** (29 baseline `test_studio.py` + 22 new `test_v031.py` covering Fixtures A–I, catalogue, caching, SSRF, HTTP Range resume, timeouts, HTML rejection, duplicates, bulk numeric sorting, migrations, backups, restart recovery, and routes). One upstream Starlette `httpx` deprecation warning.
- **Ruff**: all checks passed (0 errors).
- **JS syntax**: `node --check studio/app/static/studio.js` passed (0 errors).
- **Android contract**: `python tools/validate.py studio/sand_and_salt.json` passed (`20 blocks, en + or`).
- **Live routes**: all 11 routes returned HTTP 200 on the migrated workspace.
- Pending: interactive browser visual QA of the new overlays/bulk folder picker, optional Tesseract OCR testing when installed, real-world downloaded NCERT chapter extraction QA, and independent academic/Odia review.

## Android baseline v0.2.0 · 2026-12-31

VIDYA 0.2.0 (`versionCode 2`, `io.github.kumarsujita6.vidya`) debug APK (`13,283,304` bytes) built locally on `feature/vidya-v0.2.0` (`dcc99fa`). Unchanged by Studio v0.3.1. See [task queue](TASK_QUEUE.md) for pending device QA.
