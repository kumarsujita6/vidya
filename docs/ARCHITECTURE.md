# Studio 0.5
Studio 0.5.0 keeps schema 9. The teacher shell remembers chapter context locally. Browser storage holds display preferences and wizard inputs. Explicit consent belongs to a saved server plan. The wizard saves a preview before authorisation. The worker checks evidence, packet scope, account, expiry and ceilings at the relevant transitions. Recovery preserves uncertain attempts for reconciliation. See [engine audit](V050_ENGINE_AUDIT.md).

The bookshelf groups editions and separates generated material from applied revisions. The reader projects saved parts in source order, keeps unresolved source links visible and loads local images on demand. Editing creates a revision and invalidates affected review claims. The Android boundary remains a strict single chapter. See [handoff](ANDROID_V06_HANDOFF.md).

[Content Factory](CONTENT_FACTORY.md) runs through the existing local FastAPI application. A [single durable worker](PRODUCTION_ENGINE.md) coordinates source preparation, the direct session, review and private exports. Separate services own consent, limits, recovery, scheduling and local backup. No Android network or runtime dependency.

# Android architecture
One application module with manual construction in LibraryModel. MainActivity hosts the splash, system bars, theme and Navigation Compose graph. Each main tab saves and restores state. The reader is a separate route taking a block ID or the reserved resume key.

- domain/Chapter.kt holds serializable models, checks, visibility, language selection and scoring. It has no Android dependency.
- data/Storage.kt owns Room, Preferences DataStore and the bundled asset reader. A single chapter is decoded on an IO dispatcher. No whole book is parsed.
- LibraryModel combines preference, chapter, history, attempt and bookmark flows into a lifecycle-collected StateFlow. Writes use viewModelScope.
- feature/Design.kt centralizes styling. Screens.kt and Practice.kt implement the destinations. Reader.kt uses stable LazyColumn keys and records settled viewport positions. Normal text, callouts, answers and tables share localized copies. Shared expressions render as plain text. Figure references and unknown formats carry explicit fallback messages.

For more chapters, load a compact catalog first, pass chapter and block IDs to destinations, scope queries per chapter and decode only the selected chapter. Keep edition mappings separate from translations. Introduce additional modules only when dependency boundaries or build costs justify them.

# Studio architecture (v0.4.3)
Studio is a separate local Python/FastAPI single-user workspace (`studio/app/`) backed by private SQLite (`PRAGMA user_version = 6`) with consistent online backups (`migrations.py`). Optional generation is isolated from Android. Studio preserves strict Android v0.2.0 export compatibility (`studio/ANDROID_CONTRACT.md`).

- `providers.py` defines `TextbookProvider`, `SourceRegistry`, `EditionResolver`, `CatalogueService`, and live official `NcertProvider` discovery (OS TLS verification, 24h SQLite cache).
- `downloader.py` implements `DownloadService` with HTTPS/host allowlist, hop-by-hop redirect & SSRF validation, rate limiting, concurrency cap, HTTP `Range` pause/resume, PDF/HTML checks, SHA-256 deduplication, atomic completion, and restart recovery.
- `bulk_import.py` and `jobs.py` handle natural numeric multi-PDF/folder imports and persistent recoverable `processing_jobs`.
- `layout.py` and `pdf_service.py` separate immutable `raw_lines` from reconstructed paragraphs, split wide multi-column gutters for column-major reading order, detect repeated headers/footers, cross-page activity containers, raster/vector figures (cropped to `page_images/figures/`), structured tables (`tables_structured`), math/superscript regions (Studio-only `latex`), and chapter boundaries.
- `ocr.py` detects optional local Tesseract (`eng`/`ori`) offline and stores OCR text separately from PDF extraction.
- `pipeline.py` retains traceability checks, approvals, gated v1 JSON export, and honest 6-stage `quality_dashboard` metrics.
- `processing.py` checkpoints sequential document jobs. `orientation.py` separates rotated evidence and exclusion suggestions from raw extraction and reviewed corrections.
- `planner.py` groups reviewed source ranges and versions prompts. `generation.py` probes CLI capabilities and executes only the supported, consented Codex path. `ai_queue.py` persists packets, candidates and history, validates manual and CLI responses together and requires explicit adoption before a draft changes.

## Studio v0.4.2 dual-track preparation architecture

- `eligibility.py`: single source of truth for `PROCESSING_MODES` (`AUTOMATIC`, `ASSISTED`, `MANUAL`), `UI_MODES` (`SIMPLE`, `ADVANCED`), dual-track eligibility (`is_item_eligible_for_draft` vs human-only `is_item_eligible_for_approval`), exception blocking sets, and honest `chapter_readiness` states (`persist=False` for read-only views).
- `visual_intelligence.py`: bbox IoU/containment, Pillow 64-bit perceptual average hash, QR detection, cross-page background/watermark detection, and seamless raster tile grouping (`<= 0.35%` edge gap) into canonical `visual_groups` without removing raw `figures` rows.
- `auto_prep.py`: `POLICY_VERSION = "v0.4.2-p1"` deterministic `SourceClassifier` (reversible print-metadata exclusions with hard definition/body guards), `EvidenceEvaluator`, `ExceptionDetector` (13 categories, page-level coordinate defect consolidation, faux-bold doubled-glyph warning), conservative `virtual_groups` (within-page + cross-page continuations preserving original item IDs), one-click `prepare_chapter`, and checkpointed resumable `book_jobs`.
- `packages.py`: deterministic checksummed compact local evidence packages (`evidence_packages`) excluding repeated watermarks, non-academic visuals, and coding-agent instructions.

## Direct generation

- `chat_auth.py` owns host identity, per-registration sessions, callback verification, protected storage and refresh. `chatgpt.py` owns the account catalogue, bounded HTTP stream and reported counters. Its only inference path is the OAuth plan route.
- `compile_lesson.py` and `recovery.py` validate current source revisions and derive text suggestions and group crops without overwriting private evidence. `batching.py` estimates compatible groups. `academic.py` expands compact section responses for validation through `ai_queue.py`.
- `plan_queue.py` shares the single teaching executor and human review workflow. SQLite v6 adds `plan_calls` for checksummed previews, selection and states and `plan_attempts` for private submission diagnostics. On restart queued calls pause and running calls require owner reconciliation. No token enters SQLite.

## Studio 0.4.4

`profiles.py` resolves operation, depth, subject, grade, resource, language and preferences into an immutable packet snapshot. `compile_lesson.py` hashes the instructions, subject module, concrete schema and settings. The batch fingerprint also covers evidence, section revisions, image digests, model, reasoning and account reference. `continuity.py` derives bounded projections without changing ownership.

Schema 7 journals stream payloads, raw output, checks and candidate links. Schema 8 adds `lesson_parts`, keyed by attempt and task with an optional parent attempt. `partials.py` projects complete blocks independently of approval. `reader.py` and `quality.py` derive presentation and advisory metrics. Human application and Android conversion still go through the existing teaching validator, review and export path. Private figures, annotations and separate resources stay in Studio. All applied blocks remain in the v1 export regardless of the classroom filter.

The supported launcher holds a file lock for the lifetime of the worker and checks the legacy ports. The single teaching executor serialises provider calls. Never point a second development server directly at a live workspace.
