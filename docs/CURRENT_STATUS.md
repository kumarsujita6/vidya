# Studio 0.4.3 · H

Schema 6 temporary migration preserved all counts. Direct plan UI, usage, bounded sessions, review and private export passed 5 synthetic queue tests plus 17 existing AI/preparation regressions. CLI separate and Astra pinned. No live inference.

Next · I · verify real migration, regression, dashboard, guides and handoff

# Studio 0.4.3 · G

Four compiler/recovery tests passed. All 11 secondary tiles recovered in four projected group crops. Two repeated masks on eight pages. Figure 14 shows a caterpillar on a leaf. Item 126 has 267 coincident glyphs. Page 7 has 20 off-page runs, 19 unique page-6 matches and one ligature mismatch. All warnings retained.

Next · H · persistent direct queue, explicit consent, usage and UI

# Studio 0.4.3 · F

Planner and fingerprint test passed. Read-only pilot preview maps 14 sections to 8 Balanced requests before recovery. Estimates only.

Next · G · verify tile unions, backgrounds and extraction warnings locally

# Studio 0.4.3 · E

Checksum, source eligibility, compact prompt and image checks passed on two synthetic tests. Recheck canonical tiles in G.

Next · F · adaptive grouping and fingerprints

# Studio 0.4.3 · D

Six focused stream and partial validation tests passed. Terminal completion with the selected model is mandatory. No provider reasoning stored.

Next · E · compact prompt compiler and validated evidence

# Studio 0.4.3 · C

Account-scoped /models discovery, Astra-only builder and explicit request allowlist. Mock catalogue, model and effort checks passed.

Next · D · streamed completion and structured validation

# Studio 0.4.3 · B

Dedicated loopback listener, OAuthlib PKCE, PyJWT verification, DPAPI with memory fallback and account lifecycle. 3 mock tests and Ruff passed.

Next · C · account catalogue and allowlisted direct client

# Studio 0.4.3 · A

Official SIWC contract checked. Python dependency check passed. Schema 5 integrity OK, backup studio-v043-start-20270101T064028Z.sqlite3. No live sign-in or generation.

Next · B · local OAuth and protected credentials

# Studio 0.4.2 · Dual-track automatic preparation & Needs Attention

Branch `feature/vidya-automation-v0.4.2`. Android remains 0.2.0 (`versionCode 2`). See [preparation report](V042_PREPARATION_REPORT.md) and [workflow](../studio/README.md).

- Completed dual-track review architecture (`eligibility.py`), deterministic auto-preparation (`auto_prep.py`, `POLICY_VERSION = "v0.4.2-p1"`), canonical visual deduplication (`visual_intelligence.py`), compact checksummed local evidence packages (`packages.py`), dedicated **Needs Attention** queue (`/attention`), **Simple Mode** default teacher workflow with one-click **Prepare Chapter** / **Prepare Entire Book**, and checkpointed resumable `book_jobs` (schema v5).
- Live DB migrated `v4 → v5` with verified backups (`studio-v042-start-20270101T062517Z.sqlite3` manual + `studio-pre-v5-20270101T062943Z.sqlite3` automatic; `pragma integrity_check = ok`). Real NCERT `fecu1-01.pdf` pilot: **213** items preserved with **0** false human approvals, **135** `AutoPrepared`, **75** reversible `AutoExcluded`, **45 → 16** canonical academic/unknown visuals (`-64.4%`), **3** Warning exceptions (`-98.6%` manual review load), **0** Critical, **14** ready sections, **14** compact packages (`~13,978` estimated tokens / `2.20 MiB` images). `sand_and_salt` untouched (`20` `Reviewed`).
- Verification: **75/75 pytest passed**, Ruff clean (0 errors), `node --check studio/app/static/studio.js` clean, `tools/validate.py studio/sand_and_salt.json` passed, **18/18** live routes HTTP 200 (`/health` → `0.4.2`, schema `5`). One upstream Starlette `TestClient` `httpx` deprecation warning. No live AI calls, external textbook uploads, or device installs.
- Next · Studio v0.4.3 direct ChatGPT plan integration (SIWC) consuming cached `evidence_packages`; interactive browser QA on `/attention` and Simple Mode. See [queue](TASK_QUEUE.md).

# Studio 0.4.0 · Checkpoints A–I verified locally

Branch `feature/vidya-ai-v0.4.0`. Android remains 0.2.0. See the [workflow and safeguards](../studio/README.md). Changes cover the launcher, Studio services, prompts, templates, static assets, tests and docs.

- I · 67 Studio tests passed with one Starlette TestClient deprecation warning. Ruff, Node syntax and GET/progress checks passed. The loopback launcher reused the current listener. All 12 routes returned HTTP 200. Class 6 CBSE Science English returned Curiosity. Edge opened Dashboard and navigated to Acquisition. Competing user input interrupted browser filter interaction.
- SQLite schema 4 migration tested on a copy first. Integrity and counts matched the live pre-v4 backup `studio/workspace/database/backups/studio-pre-v4-20270101T014040Z.sqlite3`. The initial backup is listed under A.
- Provider tests used synthetic data and simulated responses. No live model calls, external textbook transfers or device installs. The Codex execution path still needs an owner-triggered synthetic smoke test. QR and layout classifications are proposals. Review older margin fragments against the new orientation evidence.
- Next · Teacher checks the chapter title and pages 1–8 in Inspector, then reviews source items and pages before preparing one local packet. Antigravity can independently exercise the manual browser workflow on synthetic data. See [queue](TASK_QUEUE.md).

## Checkpoint evidence

- A · Five focused tests and Node GET/progress checks passed. SQLite backup workspace/database/backups/studio-v040-start-20261231T191359Z.sqlite3 verified before changes.
- B · Temporary backup copy migrated to schema 3. Real document 2 resumed pages 3–8 with 8 processed, 0 failures, 8 awaiting review. Integrity OK. Four focused tests passed.
- C · 11 focused tests passed plus rotation and processing rerun. Live pre-v3 backup studio-pre-v3-20261231T192003Z.sqlite3. Doc 2 processed 6 remaining pages, original 2 retained. 8/8 text, no OCR or failures, all await review. One chapter label and two proposed side-margin groups (4 + 3). Original geometry and extracted text retained.
- D · Discovery route test passed. Installed Codex CLI 0.180.0 signed in with ChatGPT. agy 1.6.7 status succeeded, manual only. No live generation attempted.
- E · Planner, discovery and upgrade tests passed. Setup defaults to Teacher Master, 5 tasks and 1 format retry. Schema 4 additive tables tested in temporary workspace.
- F · Five focused provider and queue checks passed. Synthetic generation, rate limit pause, restart and cancellation tested. No live calls. Codex native CLI pinned to detected version; manual fallback for agy.
- G · Six focused coverage, repair, approval and route tests passed. Quality warnings are advisory. Replacing approved content requires separate confirmation.
- H · Six focused export tests passed. All three existing JSON fixtures validated. Android Gradle offline build passed, lint 0 errors / 18 advisories. Fresh JVM run 19 passed including production importer. Android runtime unchanged.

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
