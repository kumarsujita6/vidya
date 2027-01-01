# VIDYA Studio v0.4.2 Preparation Report

Date: 2027-01-01
Branch: `feature/vidya-automation-v0.4.2`
Studio version: `0.4.2` (SQLite schema v5)
Android version: `0.2.0` (`versionCode = 2`, unchanged)
Policy version: `v0.4.2-p1`

## 1. Dual-Track Review Architecture

VIDYA Studio v0.4.2 separates **machine preparation** from **human verification** via [eligibility.py](../studio/app/eligibility.py) so private drafts no longer require repetitive item-by-item approval while human-reviewed exports remain strictly protected.

- **Machine preparation statuses** (`items.machine_status`, `pages.machine_status`):
  `Unprocessed`, `AutoPrepared`, `AutoExcluded`, `Exception`, `RecoveryRequired`, `PreparationFailed`.
- **Human verification statuses** (unchanged, never set automatically):
  `Pending`, `Reviewed`, `Uncertain`, `Decorative`, `Excluded`, plus `pages.reviewed`, `tasks.academic`, `tasks.translated`, and `chapters.approved`.
- **Processing modes** (global default `AUTOMATIC`, overridable per textbook):
  - `AUTOMATIC`: private draft planning accepts `AutoPrepared` items and `Warning`-level exceptions (excluding `AutoExcluded` and `Critical` missing-evidence items).
  - `ASSISTED`: private draft planning accepts `AutoPrepared` items only; open exceptions must be acknowledged first.
  - `MANUAL`: preserves strict v0.4.0 behaviour requiring `pages.reviewed = 1` and `items.status = 'Reviewed'`.
- **Approved export gate**: `export(..., "approved")` strictly requires explicit teacher review across every item, page, academic draft, Odia translation, and rights check regardless of mode.

## 2. Reversible Automatic Exclusions & Reversal Workflow

Every automatic exclusion is stored in `auto_exclusions` with `doc`, `page`, `item_id`, `classification`, `reason`, `evidence`, `policy_version`, `created`, `reversed`, and `reversed_at`. Original `items` rows are never deleted.

- **Hard guards**: never auto-exclude repeated academic definitions (`DEFINITION_GUARD_RE`), body-zone headings/paragraphs, equations with operators/equals, body numbers, or any item with an explicit human decision (`status != 'Pending'`).
- **Reversal**: from **Needs Attention** (`/attention#exclusions`), teachers can click **Undo** on any single exclusion or **Restore all** per document. Reversed items set `reversed = 1` and remain protected across subsequent `prepare_document` re-runs.

## 3. Exception Handling & Needs Attention (`/attention`)

Covers 13 exception categories with `Critical`, `Warning`, and `Information` severities:
`Missing source text`, `OCR required`, `Low-confidence OCR`, `Corrupted Unicode`, `Ambiguous orientation`, `Broken mathematical expression`, `Uncertain diagram`, `Missing figure caption`, `Ragged table`, `Ambiguous chapter boundary`, `Unresolved reading order`, `Missing source evidence`, `Conflicting manual correction`.

- Systematic page-level coordinate defects (`>= 3` items sharing `x0 = x1 = 0` on a page) consolidate into a single page-level warning rather than flooding the queue.
- Teachers can **Open evidence**, **Keep item**, **Mark resolved**, **Defer**, **Exclude** (with required reason), **Save correction**, **Reclassify**, or **Reopen**. Resolved/dismissed exceptions persist across re-runs.
- Keyboard traversal: `Alt+Down` / `Alt+Up`.

## 4. Full-Book Processing & Simple Mode

- **One-click actions**: **Prepare Chapter** (`prepare_chapter`) and **Prepare Entire Book** (`prepare_book`).
- **Persistent resumable `book_jobs`**: checkpointed per chapter/doc, duplicate active-job guard, error isolation (continues independent chapters), `Pause` / `Resume` / `Cancel` / `Retry failed`, and automatic `Running`/`Queued` → `Paused` recovery on restart.
- **Interface modes**: `SIMPLE` (teacher default on `/`) and `ADVANCED` (full inspection & source quality dashboard), toggleable from the header or **Settings**.

## 5. Real NCERT Pilot Verification (`fecu1-01.pdf`)

Document: NCERT *Curiosity*, Class 6 Science, Chapter 1 — *The Wonderful World of Science* (`doc=2`, `ch_1_2`, 8 pages). Executed first on a temporary workspace copy, then migrated and prepared on the live local workspace (no external AI calls, no content submitted externally).

### Before vs After (Measured)

| Metric | v0.4.0 (Before) | v0.4.2 (After) |
|---|---:|---:|
| Total source inventory items | 213 | 213 (all preserved) |
| Per-page Pending items (p.1–p.8) | 24, 30, 25, 12, 32, 20, 48, 22 | 213 human `Pending` (0 false approvals) |
| `AutoPrepared` academic items | 0 | **135** |
| Reversible `AutoExcluded` items | 0 | **75** |
| Eligible for private draft (`AUTOMATIC`) | 0 | **138** (135 `AutoPrepared` + 3 Warning items) |
| Raw figure crops | 45 | 45 (all raw rows preserved) |
| Canonical visual groups | 45 (ungrouped) | **34** total (**16** academic/unknown sent to AI packages, **-64.4%**) |
| Duplicate/tiled raster slices collapsed | 0 | **11** (26 raw tiles → 15 academic illustrations) |
| Critical exceptions | — | **0** |
| Warning exceptions (human attention) | 213 items | **3** warnings (**-98.6%** reduction) |
| Informational notes | — | **14** (`Missing figure caption`) |
| Virtual fragment groups / cross-page links | 0 / 0 | **12** / **2** |
| Generation-ready sections | 0 | **14** |
| Compact evidence packages built | 0 | **14** |
| Chapter readiness state | — | `Ready with warnings` |

### Breakdown of 75 Reversible Automatic Exclusions

- `full_page_background`: 16 (2 repeated full-page backdrops across 8 pages)
- `repeated_header_footer`: 14 (running margin labels on pp. 2–8, incl. reversed fragments `edarG`, `ecneicS`, `koobtxeT`, `ytisoiruC`)
- `duplicate_academic_illustration`: 11 (seamlessly touching raster tile slices merged into canonical visual groups)
- `reprint_notice`: 8 (`Reprint 2026-27`)
- `production_filename`: 8 (`Chapter 1.indd 1..8`)
- `print_timestamp`: 8 (`10/4/2024 ...` / `10/18/2024 ...`)
- `standalone_page_number`: 7 (margin page numbers `2..8`)
- `rotated_margin_header`: 1 (`retpahC` on p.1)
- `qr_code`: 1 (p.1 QR matrix)
- `decorative_artwork`: 1 (p.1 top chapter banner)

Spot-check of all text exclusions >= 25 characters confirmed zero academic body lines excluded (only `"The Wonderful World of Science"` on pp. 3, 5, 7 and `"Curiosity | Textbook of Science | Grade 6"` on pp. 4, 6, 8 side margins).

### Remaining 3 Warning Exceptions (Genuine Signal)

1. `Uncertain diagram`: Figure #14 on p.3 (`unknown_visual`) — needs teacher classification check.
2. `Corrupted Unicode`: item #126 on p.5 — genuine faux-bold doubled glyphs (`'ppeenn aanndd cchheecckkiinngg...'`).
3. `Unresolved reading order`: p.7 has missing horizontal coordinates (`x0 = 0, x1 = 0`) across 20 items — consolidated into 1 page-level warning.

### Compact Local Evidence Package Estimates

- Total across 14 section tasks: **~13,978 estimated input tokens** (~998 avg/section; UTF-8 byte estimate + prompt brief, **not** measured provider usage).
- Attached canonical images: **16 files** (**2,308,302 bytes / ~2.20 MiB** total), excluding repeated watermarks, QR code, and chapter banner.
- Compare with the prior v0.4.0 Codex CLI synthetic smoke test for `"2 plus 3"` which consumed **8,961 measured input tokens** (~99.4% harness overhead).

### Existing Demo Preservation

- `sand_and_salt` demo chapter remained untouched: **20 `Reviewed` items**, Android v1 JSON contract validated cleanly (`tools/validate.py`).

## 6. Database Migration & Backups

- Pre-work manual SQLite backup: `studio/workspace/database/backups/studio-v042-start-20270101T062517Z.sqlite3` (`1,789,952` bytes, `integrity_check = ok`).
- Automatic pre-v5 migration backup: `studio/workspace/database/backups/studio-pre-v5-20270101T062943Z.sqlite3`.
- Schema migrated `v4 → v5` additively (`books.processing_mode`, `pages.{machine_status,readiness_state}`, `items.{machine_status,machine_class,machine_confidence,policy_version,virtual_group_id,visual_group_id}`, `figures.{visual_class,visual_group_id,is_canonical,image_phash,page_coverage}`, new tables `auto_exclusions`, `exceptions`, `virtual_groups`, `visual_groups`, `chapter_readiness`, `evidence_packages`, `book_jobs`, rebuilt `inventory` view). Live `pragma integrity_check = ok`.

## 7. Verification Summary

- `pytest`: **75 passed, 0 failed** (67 existing + 8 new regression tests in `studio/tests/test_v042.py`). 1 upstream Starlette `TestClient` `httpx` deprecation warning.
- `ruff check app demo.py fixtures.py tests`: **All checks passed** (0 errors).
- `node --check studio/app/static/studio.js`: **0 errors**.
- `python tools/validate.py studio/sand_and_salt.json`: **passed** (`20 blocks, en + or`).
- Live route smoke test against migrated DB: **18/18 routes HTTP 200** (`/health` returns `{"studio": "0.4.2", "schema_version": 5}`).

## 8. Known Limitations

- Upstream `fecu1-01.pdf` p.7 horizontal coordinates (`x0 = x1 = 0`) originate from PDFium/pdfplumber extraction in v0.4.0; flagged as 1 consolidated warning for visual check.
- `unknown_visual` Figure #14 on p.3 and faux-bold doubled text `#126` on p.5 require human spot-checks or future OCR fallback.
- Tesseract OCR (`eng`/`ori`) is not installed on this Windows host.
- Interactive live browser clicking QA for `/attention` and Simple Mode toggle has not been executed yet; route rendering was verified via FastAPI `TestClient`.
- Compact package token figures are local UTF-8 estimates, not measured model token counts.
- No live AI generation calls were executed in v0.4.2.

## 9. Handoff for Next Milestone: VIDYA Studio v0.4.3 (Direct ChatGPT Plan Integration / Codex Astra)

1. **Consume cached packages directly**: load `evidence_packages` rows (`payload_json`, `assets_json`, `checksum`) for each section task in `tasks` where `stale = 0` — do not send coding-agent preambles or duplicate watermarks/tiles.
2. **Respect `eligibility.py` gates**: read `eligibility.effective_mode(db, chapter_id=cid)` and `open_exception_sets()` before scheduling; never send `Critical`-blocked sections and never set `items.status = 'Reviewed'` or `tasks.academic = 1` automatically.
3. **Provider implementation scope (v0.4.3)**: follow [AI_PROVIDER_AUDIT.md](AI_PROVIDER_AUDIT.md) (`SIWC` OAuth PKCE localhost callback for open-source local apps, `GET /v1/models` post-login discovery for `gpt-6.3-astra` eligibility, Responses API with structured JSON schema + canonical figure crops, explicit user consent, no automatic fallback to paid APIs or Helium for academic content).
4. **Record measured vs estimated usage**: store actual provider `usage` in `ai_history` alongside the `evidence_packages.token_estimate` checksum reference so token savings over the Codex CLI harness (`8,961` tokens for `"2+3"`) can be verified empirically.
5. **Preserve Android v0.2.0 boundary**: keep `pipeline.export(..., "approved")` strictly human-gated and strip all Studio-only metadata (`machine_status`, `virtual_group_id`, `visual_group_id`, `latex`) via `validate_export`.
