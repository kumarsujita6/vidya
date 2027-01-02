# Studio 0.5.0 · Local release candidate

Phase B and simulated Phase C integrated on feature/vidya-studio-v0.5.0-final from 7a2ddb5. Schema 9 unchanged, 244 Studio tests passed across two runs, both headless workflows passed, offline Android checks completed. Local launcher verified. No live model call or academic approval. [Checkpoints](V050_PHASE_BC_PROGRESS.md) · [Verification](V050_PRODUCTION_VERIFICATION.md) · [Remaining gates](V050_RELEASE_READINESS.md) · [Owner pilot](V050_LIVE_PILOT_GUIDE.md).

# Studio 0.5.0 · Content Factory Phase A

Local branch feature/vidya-content-factory-v0.5.0 from 7c60b91. [Guide](V050_TEACHER_GUIDE.md) · [Implementation](CONTENT_FACTORY.md) · [Test evidence and limitations](V050_PHASE_A_VERIFICATION.md) · [Checkpoints](V050_PHASE_A_PROGRESS.md).

The launcher serves Studio on 127.0.0.1:8765. Schema 9 migrated after an idle check, backup, copy tests and simulations. All 15,704 existing rows and both PDFs matched. No live production or authentication request. Android remains 0.2.0. 190 Studio tests passed. Isolated Edge workflows passed across four screen sizes and both themes. Release remains pending Phase B interface work and Phase C production, academic and device verification.

# Studio 0.4.4.1 - Unicode, encoding, and badge hotfix

Branch `hotfix/vidya-studio-v0.4.4.1` from `2df5452` (`feature/vidya-textbook-master-v0.4.4`). Android remains 0.2.0 and untouched.

- Root cause: `studio/app/templates/results.html` (created with a UTF-8 BOM in `af4eed9`) was decoded as Windows-1252/Latin-1 and re-saved as UTF-8 in commit `5a2ad03`, baking literal `ï»¿`, 19× `Â·`, and 4× `â€”` into the template source. Also found Windows Python defaults to `cp1252` when `PYTHONUTF8` is unset, `.nav-badge` inherited `overflow-wrap:anywhere` without `white-space:nowrap`/`flex:none` (wrapping `17` vertically on narrow screens, plus low dark-mode contrast), and `GET /package/{key}` in `studio/app/main.py` passed `"application/zip"` positionally into `headers` (HTTP 500).
- Repair: restored `results.html` to clean UTF-8 without BOM (`·`, `—`), bumped `STUDIO_VERSION` to `0.4.4.1`, enabled UTF-8 mode in `start_studio.ps1` (`PYTHONUTF8=1` and `-X utf8`), added explicit `encoding="utf-8"` in `reader_browser.py`, fixed `media_type="application/zip"` on `/package/{key}`, updated `base.html` and `studio.css` (non-wrapping `.nav-badge`, dark-mode contrast, `flex:0 0 auto` mobile nav items, `'Nirmala UI'` fallback font for Odia), and added `studio/tests/test_unicode_encoding.py`.
- Verification: `studio/workspace/database/studio.sqlite3` confirmed UTF-8 (`integrity_check = ok`, 0 mojibake hits; untouched) and `sand_and_salt-r1-draft.json` clean without BOM. `156/156` pytest passed (152 existing + 4 new; 1 upstream Starlette warning), Ruff clean, `node --check app/static/studio.js`, `node tests/browser.cjs`, `tests/reader_browser.py`, `python tools/validate.py`, and headless Edge QA across 15 desktop / 6 tablet / 6 mobile routes, dark/light themes, 5 download endpoints, Odia conjuncts (`ବିଜ୍ଞାନ`, `ଶିକ୍ଷା`, `ପୃଥିବୀ`, `ପର୍ଯ୍ୟବେକ୍ଷଣ`, `ଜ୍ଞାନ`, `କ୍ଷେତ୍ରଫଳ`), and math symbols (`× ÷ ± √ π θ α β Δ ° ≤ ≥ ≠ → ² ³`) all passed. No OAuth, live generation, or Android edits.
- Next action: Restart any running Studio server so `v0.4.4.1` templates/assets load, then reload Generated Content. Do not push or merge until owner review.

# Studio 0.4.4 - Textbook Master

Branch `feature/vidya-textbook-master-v0.4.4` from af4eed9. Android remains 0.2.0. [Teacher guide](TEXTBOOK_MASTER.md), [recovery](GENERATION_RECOVERY.md), [checkpoint log](V044_PROGRESS.md) and [verification](V044_VERIFICATION_REPORT.md).

- Studio now defaults to textbook-focused teaching. Local profile snapshots, subject rules, semantic planning, evidence overlays, a partial draft journal, a continuous reader and quality signals live under `studio/app`. The Windows launcher holds an OS workspace lock.
- Private pilot recovered both partial sections. No approval, generation or account exchange. The old incomplete attempt without output remains unavailable. Schema 8 migration and preservation checked against the private backup.
- Next action - Compare uncertain PDF margins and off-page text in Generated Content and PDF Inspector before deciding whether to authorise missing material. Re-preview old plans under the new profile. No unattended sends.

# Studio 0.4.3.2 - Direct response recovery

- The legacy incomplete attempt reached the completed collector and passed envelope parsing. The old code skipped invalid sections and rolled back candidate rows without retaining output or errors. Exact failing fields cannot be established. No original teaching blocks were recovered. No provider request, authentication flow or Android edit.
- Studio schema 7 adds a private attempt journal and check history in `app/responses.py`. The direct queue stores events and assembled text before validation. Generated Content at `/results` supports offline checks, explicit recovery, raw download and candidate review. Earlier prompts require fresh local previews because the contract changed.
- Verified all prior live rows against an ignored SQLite backup, integrity and foreign keys, all nine request pages on a copy and the failed attempt on loopback port 8766. 124 pytest passes including 107 existing tests, one upstream TestClient warning. Ruff, JS syntax, Node handler checks, headless Edge desktop/mobile synthetic results, portable validation and offline Gradle unit, lint and assembly passed.
- Handoff - Use the new server only. Retire the previous server before further generation. Live provider acceptance and streaming latency remain untested. Do not resend the failed batch.

# Studio 0.4.3.1 · Direct ChatGPT UI audit and hotfix

Branch `hotfix/vidya-studio-v0.4.3.1` from `bc61c74` (`feature/vidya-chatgpt-v0.4.3`). Android remains 0.2.0.

- Root cause: `chat_auth.ChatGPTAuthService.models` is in-memory only and clears on every Studio/Windows restart (`chat_auth.py:186`), setting `available = False` (`plan_queue.py:259-260`) even while DPAPI keeps `connected = True`. `chatgpt.html:54,56` silently hid all batch checkboxes, consent, and submission controls whenever `not available` (and hid individual checkboxes when `not r.can_send`), and had no per-batch `Generate this batch` button, `Clear selection`, `Resume`, or persistent local session budget counter. Backend execution was already complete.
- Hotfix: bumped `STUDIO_VERSION` to `0.4.3.1`; added persistent local generation session tracking in `preferences` (`direct_session`, schema stays v6, smoke tests excluded), explicit `plan_new_session` action, `auth_blocker` / `panel_blockers` / per-batch `batch_blockers` and non-blocking `batch_warnings` in `plan_queue.py`; kept every control visible (disabled with exact reason and corrective action) in `chatgpt.html`; added workflow stepper, per-batch `Generate this batch`, `Select all eligible batches`, `Clear selection`, `Pause`/`Resume`/`Cancel`, unsaved-settings guard, `/queue` cross-link, and responsive CSS + AI Usage table wrapping fixes (`studio.js`, `studio.css`, `main.py`, `pipeline.html`).
- Verification: `107/107` pytest passed (97 existing + 10 new in `test_v0431_hotfix.py`; one upstream Starlette `TestClient` deprecation warning), Ruff clean, `node --check app/static/studio.js` clean, `node tests/browser.cjs` passed, and 11/11 headless Edge CDP checks passed on a disposable mocked workspace (desktop light/dark, 390×844 mobile zero overflow, mocked Batch #3 execution, budget exhaustion/reset, restart model-refresh recovery, signed-out state, `/queue` cross-link). Zero live AI calls, OAuth flows, or real textbook submissions.
- Next · Owner reloads `http://127.0.0.1:8765/ai?cid=ch_1_2`, clicks **Refresh available models**, selects **Batch #3** (`Request #4`), checks consent, and clicks **Generate this batch** once ready.

# Studio 0.4.3 · I

Verified branch `feature/vidya-chatgpt-v0.4.3` from `527bb63`. Android stays 0.2.0. [Connection guide, audit and limitations](V043_CHATGPT_INTEGRATION.md).

- Added isolated ChatGPT plan authorization and inference, direct request planning, recovery evidence, bounded queue, usage, UI and tests under `studio/`. No live authentication, inference, textbook submission or billing. No private files committed.
- 97 pytest passes including 75 existing tests, one upstream TestClient deprecation warning. Ruff, Node syntax and browser handler tests passed. Three original exports validated. Offline Gradle unit, lint and debug assembly succeeded with cached Android tasks (19 JVM results, 0 lint errors, 18 warnings).
- Verified SQLite 5 to 6 on disposable and live copies. Integrity and existing counts match `studio/workspace/database/backups/studio-pre-v6-20270101T065613Z.sqlite3`. Local server on port 8765. HTTP 200 for 21 routes and HTTP 403 on cross-origin mutation. Edge confirmed the disconnected UI on disposable data. Input contention blocked the preview click. The preview route and rendered pilot plan were checked separately.
- Measured offline planning only. 14 sections yield 8 Balanced calls with 16 attachments. Live Astra availability, supported plan options and token usage remain unverified.

Next · Owner initiates first sign-in and one direct smoke test after reviewing app credit settings. Resolve flagged evidence and rights before one teaching request.

## 0.4.3 checkpoint evidence

- A · Official SIWC contract checked. Python dependency check passed. Schema 5 integrity OK, backup studio-v043-start-20270101T064028Z.sqlite3. No live sign-in or generation.
- B · Dedicated loopback listener, OAuthlib PKCE, PyJWT verification, DPAPI with memory fallback and account lifecycle. 3 mock tests and Ruff passed.
- C · Account-scoped /models discovery, Astra-only builder and explicit request allowlist. Mock catalogue, model and effort checks passed.
- D · Six focused stream and partial validation tests passed. Terminal completion with the selected model is mandatory. No provider reasoning stored.
- E · Checksum, source eligibility, compact prompt and image checks passed on two synthetic tests. Recheck canonical tiles in G.
- F · Planner and fingerprint test passed. Read-only pilot preview maps 14 sections to 8 Balanced requests before recovery. Estimates only.
- G · Four compiler/recovery tests passed. All 11 secondary tiles recovered in four projected group crops. Two repeated masks on eight pages. Figure 14 shows a caterpillar on a leaf. Item 126 has 267 coincident glyphs. Page 7 has 20 off-page runs, 19 unique page-6 matches and one ligature mismatch. All warnings retained.
- H · Schema 6 temporary migration preserved all counts. Direct plan UI, usage, bounded sessions, review and private export passed 5 synthetic queue tests plus 17 existing AI/preparation regressions. CLI separate and Astra pinned. No live inference.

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
