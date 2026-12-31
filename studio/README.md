# VIDYA Studio 0.3.1

A single-user Windows workspace for acquiring authorized textbook PDFs, inspecting layout-aware source extractions, reconstructing paragraphs, and preparing versioned teaching chapters for Android. Studio runs locally on [127.0.0.1:8765](http://127.0.0.1:8765) and requires no AI account. The Android reader remains at **0.2.0**.

## Start on Windows

Install Python 3.12 on PATH. From the repository root in PowerShell run setup once, then launch daily with `start_studio.bat`:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\studio\setup_studio.ps1"
.\studio\start_studio.bat
```

To use an alternate port after stopping any running instance: `.\studio\start_studio.bat -Port 8877`. Close the console with Ctrl+C when done. Never run multiple Studio processes against the same `workspace/` directory.

## What's new in 0.3.1

- **Textbook Acquisition (`/acquire`)**:
  - **Official NCERT catalogue** discovery (`https://ncert.nic.in/textbook.php`, Classes 6–10, English/Odia/Hindi mediums) using the OS TLS certificate store, active-entry parsing (ignoring commented-out books), and a 24-hour SQLite cache with manual refresh.
  - **Resumable HTTPS downloader**: host allowlist, hop-by-hop redirect validation, loopback/private-IP SSRF blocking, conservative rate limiting, bounded concurrency (2), HTTP `Range` pause/resume, cancel/retry, HTML error-page detection, `%PDF-` + PDFium validation, SHA-256 deduplication, atomic completion, and upstream change flagging.
  - **Bulk local PDF import**: multi-file or folder selection with natural numeric chapter sorting (`1, 2, ... 9, 10, 11`), editable chapter numbers/titles, duplicate checks, and optional auto-chapter creation.
- **Layout-aware PDF processing**:
  - Immutable raw line capture (`raw_lines`) preserved independently from reconstructed items (`raw_line_ids`).
  - Multi-column reading order (splits wide gutters between left/right columns, avoids line-by-line interleaving).
  - Deterministic paragraph reconstruction (never merges headings, separate questions, table cells, figure captions, or distinct list items) + conservative cross-page continuation flagging.
  - Repeated header/footer detection across pages (proposed exclusions only — never auto-deleted).
  - Cross-page activity/information box containers (`containers`), figure raster & vector region cropping (`page_images/figures/`), caption linking, separate figure rights & verification statuses, structured 2/3/5-column & multi-line cell table extraction (`tables_structured`), equation/superscript flagging + Studio-only LaTeX field (excluded from Android v1 JSON), and chapter boundary proposals (PDF outline + headings).
- **Optional local OCR (`ocr.py`)**: detects local Tesseract (`eng`/`ori`) offline without installing system software; stores OCR output separately from original extraction.
- **Improved PDF Inspector & Quality Dashboard**: collapsible sidebar, sticky toolbar, Fit W / Fit P / zoom, reading-order/figure/table/math overlays, keyboard navigation (`[`/`]` pages, `Alt+Up`/`Alt+Down` unresolved items), manual figure cropping, structured table editor, and separate Dashboard metrics across extraction, inventory, generation, academic review, translation review, and Android rendering readiness.
- **Database safety**: consistent online SQLite backups (`workspace/database/backups/`) before versioned migrations (`PRAGMA user_version = 2`), plus manual backup in Settings and safe restart recovery for interrupted downloads/jobs.

## Original demonstration & synthetic test fixtures

- `.\.venv\Scripts\python.exe demo.py` reproduces the original 2-page `sand_and_salt` fixture (`studio/sand_and_salt.json`, byte-for-byte compatible with Android v0.2.0).
- `studio/fixtures.py` generates original synthetic PDFs A–I (single column, two columns, cross-page activity, 2/3/5-col multi-line tables, raster+vector diagrams with caption, scanned page, Odia Unicode, repeated headers/footers, and math expressions). ReportLab embeds Odia codepoints without HarfBuzz conjunct shaping; visually shaped Odia PDF verification requires HarfBuzz/browser-printed inputs.

## Verification

From `studio/`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check app demo.py fixtures.py tests
```

From the repository root:

```powershell
node --check studio\app\static\studio.js
python tools/validate.py studio/sand_and_salt.json
```

If Windows reports a permission error on an existing `%TEMP%\pytest-of-*` folder, pass `--basetemp=<writable-dir> -o cache_dir=<writable-dir>`.

## Storage & backups

All user data stays private under `studio/workspace/` (excluded from Git): `database/studio.sqlite3`, `database/backups/`, `sources/`, `sources/partial/`, `page_images/`, `page_images/figures/`, `page_images/tables/`, `exports/`, and `logs/`. Stop Studio before copying or restoring the full workspace directory.

## Dependencies & limits

Uses the existing `studio/.venv` packages (FastAPI, Pydantic, Jinja2, Uvicorn, Starlette, ReportLab, pdfplumber, pypdfium2, Pillow, httpx, pytest, Ruff). No extra runtime dependencies or AI calls were added. Tesseract OCR is optional and never downloaded automatically. Rights verification remains mandatory before publishing any third-party textbook content or illustrations. See [ANDROID_CONTRACT.md](ANDROID_CONTRACT.md).
