# VIDYA Studio 0.5.0

[Content Factory](../docs/CONTENT_FACTORY.md) · [Teacher instructions](../docs/V050_TEACHER_GUIDE.md) · [Production checks](../docs/V050_PRODUCTION_VERIFICATION.md) · [Owner pilot](../docs/V050_LIVE_PILOT_GUIDE.md) · [Readiness](../docs/V050_RELEASE_READINESS.md)

Start with the Windows launcher and open [Content Factory](http://127.0.0.1:8765/factory). Review selected editions, evidence, limits and expiry before authorising a job. Use [Academic Library](http://127.0.0.1:8765/library) for private reading. Schema 9 adds the durable production queue. Live provider verification remains pending.

## Existing direct and manual workflows

[Teacher workflow](../docs/TEXTBOOK_MASTER.md) · [Chapter boundaries](../docs/CHAPTER_CONTINUITY.md) · [Recovery](../docs/GENERATION_RECOVERY.md) · [Verified limitations](../docs/V044_VERIFICATION_REPORT.md)

Daily workflow · Select a book and chapter, choose Teach a lesson and Textbook Master, save direct settings, prepare, preview, inspect and explicitly authorise. Use Generated Content to teach, compare, search and continue. Review before applying and exporting. The OS workspace lock prevents two launchers running workers on different ports. Never remove the lock file while Studio runs.

A single-user Windows workspace for acquiring authorized textbook PDFs, inspecting layout-aware source extractions, reconstructing paragraphs, and preparing versioned teaching chapters for Android. Studio runs locally on [127.0.0.1:8765](http://127.0.0.1:8765) and requires no AI account. The Android reader remains at **0.2.0**.

## Start on Windows

Install Python 3.12 on PATH. From the repository root in PowerShell run setup once, then launch daily with `start_studio.bat`:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\studio\setup_studio.ps1"
.\studio\start_studio.bat
```

To use an alternate port after stopping any running instance: `.\studio\start_studio.bat -Port 8877`. Close the console with Ctrl+C when done. Never run multiple Studio processes against the same `workspace/` directory.

The launcher checks the Studio version on the loopback health endpoint. If another version occupies the port, stop the older Studio from its console. Check the workspace owner before trying an alternate port. The launcher leaves unrelated processes alone.

## Process a chapter

1. In **Textbook Acquisition**, choose the curriculum, class, subject and medium, then Filter. The download queue refreshes active transfers. Speed and remaining time require sufficient samples and a known size for the estimate.
2. Single-chapter downloads start local processing by default. Change this in acquisition preferences. Automatic assignment is separately opt-in and requires a verified title and matching checksum. Confirm whole books manually.
3. In **PDF Inspector**, choose **Process remaining pages** for an existing file. Pause or cancel at page checkpoints, resume unfinished pages, retry failures and reanalyse document structure without overwriting reviewed corrections. Keep the server running until work completes.
4. Check **Proposed chapter boundaries**, title, number and page range before **Confirm & assign**. Check introductory and closing pages separately. Adjust assignments in Chapters.
5. Compare the image, raw lines and reconstructed text. Toggle layers to isolate labels. Matrix-based rotation evidence can supplement older inventories with reversed margins. Check each repeated group before excluding it. Square or logo-like regions are candidates only. Studio never follows QR links. Correct the inventory, give reasons for exclusions, review every eligible item and save page reviews.

## ChatGPT plan · version 0.4.3

[Connection, usage, smoke test and chapter instructions](../docs/V043_CHATGPT_INTEGRATION.md) cover the direct `openai_siwc` provider. Run setup again on an older environment to install OAuthlib and PyJWT. Open **AI Workspace → ChatGPT → Continue with ChatGPT** yourself. You can plan without signing in. Only an authorized account listing GPT-6.3 Astra can submit. No API keys or automatic provider fallback. Review credit settings before authorizing any calls.

Start with one request per session. Check Needs Attention and **Preview batches locally** before sharing. The direct queue groups adjacent compatible sections and preserves section IDs. A complete chapter may require several sessions. Review partial results and explicitly authorize any further work. Live sign-in, plan access and generation require owner testing.

## Prepare teaching material

Open [AI Workspace](http://127.0.0.1:8765/ai) and select your chapter. Local planning, manual validation and export work without an account.

1. Start with **Textbook Master** for new teaching. For the separate manual workflow select the teaching task, English (`en`) and crops. Save setup. Use Prompt management to version instructions privately. The base prompts live under `studio/prompts/`. Input estimates use UTF-8 length and exclude visual token cost. Requested output length is advisory.
2. Check proposed first source IDs against the source sequence, especially activities spanning pages. Choose **Prepare reviewed sections**. Existing ranges can be reused. Archive overlapping tasks before changing boundaries.
3. Select one section and **Preview packets locally**. Check the prompt, source IDs, previous context and every attachment. Full-page images expose other material on the page. Use crops where sufficient. Review unresolved visuals against the original.
4. For manual work use **Copy prompt**, **Download evidence ZIP** and **Response schema**. Share only authorized evidence. Paste or upload the JSON and choose **Validate response**. For Codex select one packet, read the consent text and choose **Generate selected / resume** only if authorized to transmit that material to OpenAI and use allowance.
5. Compare the validated candidate to the current draft. Choose **Apply as new draft** to adopt it. Approved material requires separate replacement confirmation. Use **Preview missing IDs only** to repair gaps or **Prepare alternative** for a new candidate. Recheck academic accuracy, depth, calculations and pictures independently of structural coverage.
6. Use **Conceptual Odia Translation** with an existing English draft. Check corresponding blocks and answer indices side by side. Review academic content and translations in Review Centre after edits. For approval, supply both titles, resolve coverage issues and confirm rights and accuracy in Coverage Reports.
7. In Exports choose a private testing draft or teacher-approved export and **Export Android JSON**. Transfer the file privately and use the Android Library import action. Split oversized chapters at section boundaries. Android v0.2.0 accepts at most 2 MiB of UTF-8 JSON. Figure files and advanced notation stay in Studio.

## Codex CLI provider and quota safeguards

- Discovery uses `codex --version`, `codex login status`, `agy --version` and `agy login --status`. Only the checked native Codex CLI 0.180.0 with ChatGPT login is enabled for execution. Other versions require compatibility review. Antigravity 1.6.7 supports print and schema options but a tool-free configuration remains unverified. Use manual packets for it.
- The [non-interactive Codex](https://developers.openai.com/codex/noninteractive/) adapter runs outside the repo in a temporary directory. The argument pattern is `codex exec --model gpt-6.3-astra --ignore-user-config --ephemeral --no-read-memories --no-subagents --skip-git-repo-check --web-search disabled --sandbox read-only --json --output-schema response.json --output-last-message answer.json [--disable FEATURE]... [--image FILE]... -`. See `app/generation.py` for the exact disabled tools. Input arrives on stdin. Timeout is 300 seconds per call. The optional live smoke test sends synthetic arithmetic only and consumes allowance.
- One active task, five per session and one malformed JSON retry by default. Set retries to zero for a single attempt. Pause after current, cancel or explicitly resume selected unfinished packets. A provider error or rate limit pauses remaining work. Check usage history before resuming after interruption. Cancellation cannot retract data already sent. Studio never switches to paid APIs or infers remaining allowance.
- Keep the workspace and downloaded packets private. Neither a successful login nor a mock test establishes successful generation. Teacher decisions remain necessary even with all IDs covered.

## Automatic preparation & Needs Attention (v0.4.2)

- **Simple Mode** (default on `/`) provides one-click **Prepare Chapter** and **Prepare Entire Book** actions; switch to **Advanced Mode** in the header or **Settings** for detailed inspection and the source quality dashboard.
- **Dual-track modes** (`AUTOMATIC` default, `ASSISTED`, `MANUAL` + per-book overrides): machine preparation (`AutoPrepared`, `AutoExcluded`, `Exception`) never sets human verification (`Reviewed`, `reviewed`, `academic`, `translated`, `approved`). `approved` Android exports remain strictly human-gated.
- **Needs Attention** (`/attention`): displays only actionable exceptions across 13 categories (`Critical`, `Warning`, `Information`), reversible **Automatic Exclusions** (`Undo` / `Restore all`, remembered across re-runs), and canonical **Visual Evidence Groups** (collapsing repeated backgrounds, QR codes, banners, overlapping duplicates, and touching raster tiles).
- **Compact local evidence packages** (`evidence_packages`): cached, checksummed per-section bundles excluding repeated watermarks and coding-agent instructions, visible inside `/ai`. Token counts are UTF-8 estimates only, separate from measured provider usage.

## Acquisition and layout foundations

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
- **Database safety**: consistent online SQLite backups (`workspace/database/backups/`) before versioned migrations (`PRAGMA user_version = 8`), plus manual backup in Settings and safe restart recovery for interrupted downloads/jobs.

## Original demonstration & synthetic test fixtures

- `.\.venv\Scripts\python.exe demo.py` reproduces the original 2-page `sand_and_salt` fixture (`studio/sand_and_salt.json`, byte-for-byte compatible with Android v0.2.0).
- `studio/fixtures.py` generates original synthetic PDFs A–I (single column, two columns, cross-page activity, 2/3/5-col multi-line tables, raster+vector diagrams with caption, scanned page, Odia Unicode, repeated headers/footers, and math expressions). ReportLab embeds Odia codepoints without HarfBuzz conjunct shaping; visually shaped Odia PDF verification requires HarfBuzz/browser-printed inputs.

## Verification

From `studio/`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check app demo.py fixtures.py launch.py tests
node tests/browser.cjs
```

From the repository root:

```powershell
node --check studio\app\static\studio.js
python tools/validate.py studio/sand_and_salt.json
```

If Windows reports a permission error on an existing `%TEMP%\pytest-of-*` folder, pass `--basetemp=<writable-dir> -o cache_dir=<writable-dir>`.

## Storage & backups

Local workspace data is stored under `studio/workspace/` (excluded from Git): `database/studio.sqlite3`, `database/backups/`, `sources/`, `sources/partial/`, `page_images/`, `page_images/figures/`, `page_images/tables/`, `exports/`, and `logs/`. Stop Studio before copying or restoring workspace data. Keep the encrypted account vault and host ID local to the original installation. Never share them or move them to a new host.

## Dependencies & limits

Uses the existing `studio/.venv` packages (FastAPI, Pydantic, Jinja2, Uvicorn, Starlette, ReportLab, pdfplumber, pypdfium2, Pillow, httpx, pytest, Ruff). The optional Codex adapter uses a separately installed CLI. Tesseract OCR is optional and never downloaded automatically. Rights verification remains mandatory before publishing any third-party textbook content or illustrations. See [ANDROID_CONTRACT.md](ANDROID_CONTRACT.md).

## Local assets and licences

This interface uses original inline SVG paths, CSS book covers and installed fonts. No font files, third-party image assets, remote scripts or icon libraries were added. The Studio source uses the repository licence. System fonts remain under their platform licences. Source PDFs and classroom files retain their own rights.

Existing Python environment licence inventory from installed distribution metadata follows. The virtual environment is excluded from Git. Check the exact wheel notices and bundled native libraries again before any binary redistribution.

- MIT applies to annotated-doc, annotated-types, anyio, charset-normalizer, FastAPI, h11, iniconfig, pdfminer.six, pdfplumber, pluggy, pydantic, pydantic_core, PyJWT, pytest and typing-inspection. cffi uses MIT-0 and Pillow uses MIT-CMU.
- BSD-3-Clause applies to click, httpcore, httpx, idna, MarkupSafe, oauthlib, pycparser, Starlette and uvicorn. colorama, Jinja2 and reportlab carry BSD licences. Pygments uses BSD-2-Clause.
- certifi uses MPL-2.0. opentelemetry-api and python-multipart use Apache-2.0. cryptography and packaging offer Apache-2.0 or BSD alternatives. typing_extensions uses PSF-2.0.
- pypdfium2 carries Apache-2.0 and BSD-3-Clause terms alongside PDFium dependency notices. Preserve those notices when redistributing binaries.
