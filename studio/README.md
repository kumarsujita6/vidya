# VIDYA Studio 0.3.0

A single-user Windows workspace for preparing teaching chapters from authorized PDFs. Studio runs locally and does not need an AI account. The Android reader stays at 0.2.0.

## Start on Windows

Install Python 3.12 on PATH. From the repository root in PowerShell run the setup once, then the launcher.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\studio\setup_studio.ps1"
.\studio\start_studio.bat
```

The setup command uses a process-only execution policy and installs the tested packages in studio/.venv. Daily use is a double-click on **start_studio.bat**. The launcher checks imports, binds only to [127.0.0.1:8765](http://127.0.0.1:8765), waits for readiness and opens the browser. A second launch reuses that port. Close the server console with Ctrl+C when finished. To change ports, stop the original and use `start_studio.bat -Port 8877`. Avoid running multiple copies against one workspace.

The service accepts local Host headers and same-origin dashboard writes with a custom request header. It has no user authentication. Other processes on the computer can access the service. Use a private OS account and trusted, licensed PDFs. No external scripts, analytics exporters, provider connections or source directory browsing are configured.

## Original demonstration

From studio run `.\.venv\Scripts\python.exe demo.py` once to populate the workspace. The deterministic fixture uses ReportLab to draw an original lesson and diagram. It follows the processing services, applies fixture inventory corrections, builds a manual task and imports an original bilingual answer. Repeating it resumes the existing demonstration. Inventory checks in this example are simulated. No official textbook alignment, translation sign-off or academic approval is implied.

- Original document in workspace/sand-and-salt.pdf
- Response in Review Centre → Task → Import or edit structured response
- Private draft in workspace/exports/sand_and_salt-r1-draft.json
- Identical repository test fixture in sand_and_salt.json. The original Studio demo and generator may be redistributed with this project's Apache-2.0 test fixtures. No third-party textbook rights are granted.

## Editorial workflow

1. **Textbooks** — register the board, class, language, edition, source and rights. Link corresponding editions manually. A link records a judgement without combining their contents. Attach a complete PDF or separate chapter PDFs in source order. SHA-256 identifies duplicates. Each file is stored byte-for-byte. The request limit is 120 MiB including form overhead and the page limit is 3,000.
2. Keep the import tab open during extraction. Closing it pauses after in-flight work. **Resume** processes pending pages. Each page has its own transaction. Set preview DPI under Settings (72–240, longest side capped at 4,600 pixels). Retry in PDF Inspector preserves edited items and prior evidence.
3. **Chapters** — create a unique ID, titles and number. Assign inclusive one-based PDF page ranges. Moving a boundary transfers page membership without copying items. Within a chapter the source order is document import order, PDF page, then corrected sequence. A page belongs to at most one chapter. Add topic sections and select them in inventory. Use the same section for a passage continuing across pages.
4. **PDF Inspector** — compare the original image, zero-based index, printed page and chapter-relative number. Correct the page transcript as a reference. Text extraction and geometric table and image candidates are heuristic. Verify reading order, legacy fonts, scanned pages, diagrams and Odia conjuncts manually. The OCR flag is retained even after manual verification.
5. **Content Inventory** — expand an item to see its highlighted coordinates where available. Correct the item text used for generation separately from the whole-page transcription. Save edits before moving, splitting at a character offset or merging with the next item on that page. Merged records remain as evidence. Add omitted diagrams or paragraphs, assign topics, and link caption or question by numeric source ID. Exclusions require reasons. Check all items and sign off each assigned page in PDF Inspector. For an intentionally blank page add an explanatory item and exclude it with a reason.
6. **Settings** — maintain subject/class glossary entries and their verification status. **Generation Queue** — select a reviewed topic or contiguous range. Edit and save the prompt. Copy it or download a ZIP containing generation_prompt.txt, source_items.json and task_manifest.json. Optional page images include **entire pages**. Check permissions and privacy before manually sharing anything with an approved provider. Mark submitted manually. Existing ranges resume their original task. Editable templates live in prompts/.
7. **Review Centre** — paste or upload UTF-8 JSON matching the prompt. Use the displayed numeric taskId, chapterId and ordered sourceIds. Extra fields and malformed blocks are rejected. Correct the rejected text and resubmit. Previous accepted drafts are preserved. Compare languages side by side, edit the structured JSON and save versions. Revisions retain existing IDs. Archive a task for replacement of just that range. Review the source again after edits. Task-level academic and translation approvals are separate. A source change invalidates dependent work.
8. **Coverage Reports** — coverage equals distinct mapped eligible IDs divided by active eligible IDs. Empty inventory gives 0%. Reasoned exclusions and retired merged rows are outside the denominator. Inspect repeated mappings (a question and its answer can share a source), missing items, stale references and order. Missing links open the page and item. Check academic completeness and rights separately. Only the teacher should confirm final approval.
9. **Exports** — export a private draft for testing or a bilingual approved version after all gates pass. Revision numbers increment for both. Copy the JSON to your device. In Android VIDYA choose Library → Import, select the file with the document picker and confirm its preview. Higher revisions can replace earlier local imports. Keep the original Studio backup. See [compatibility](ANDROID_CONTRACT.md).

## Storage, recovery and verification

Stop Studio and back up **all of workspace/** together to a private location. Restore the entire folder with Studio stopped. Close other running copies first. The SQLite file database/studio.sqlite3 holds inventory, review history, corrections, drafts, source snapshots, processing checkpoints and export metadata. Original PDFs live under sources/, renders under page_images/ and results under exports/. Preserve old renders for audit. Settings → Audit log provides the latest 100 events as JSON. Use /audit?before=ID for older events. Theme and preview resolution are browser-local. Downloaded copies outside the workspace need separate protection.

From studio run `.\.venv\Scripts\python.exe -m pytest -q`. From the repository root run `python tools/validate.py studio/sand_and_salt.json` and `.\gradlew.bat testDebugUnitTest lintDebug assembleDebug`. Tests use isolated temporary workspaces. No private PDFs are required.

## Dependencies and limits

FastAPI and Pydantic use MIT terms. Jinja2, Uvicorn, Starlette and ReportLab use BSD-family terms. [pdfplumber](https://github.com/jsvine/pdfplumber) uses MIT and extracts text, coordinates, font hints and candidate tables. [pypdfium2](https://pypi.org/project/pypdfium2/) offers Apache-2.0 or BSD-3-Clause terms. Its PDFium binaries include separate BSD-style and third-party notices. Pillow has its own permissive license. No dependency binaries are vendored here. If distributing a bundled runtime, retain the applicable licenses and notices for each wheel, PDFium and its third-party components. The FastAPI dependency tree includes telemetry API interfaces. Studio configures no exporter or remote telemetry.

Line-based candidates need human reconciliation for multi-column pages, vector drawings and complex scripts. Large or malformed files can be slow or fail in native decoders. This local tool has no sandbox for hostile documents. Browser-driven extraction is sequential. The current unit of reassignment is a page. The chapter preview approximates the reading structure without reproducing Android typography. No textbook downloader, OCR engine or autonomous agent runs here. Future authorized acquisition can feed pdf_service.register. OCR and TaskAdapter protocols leave room for reviewed local OCR, Codex CLI, Antigravity CLI or manual ChatGPT and Gemini adapters. Keep all submissions explicit and preserve checkpoints.
