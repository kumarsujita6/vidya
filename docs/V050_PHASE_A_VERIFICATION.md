# Studio 0.5.0 Phase A verification

Local development branch feature/vidya-content-factory-v0.5.0, baseline 7c60b91. [Checkpoint ledger](V050_PHASE_A_PROGRESS.md). The implementation is available locally. Release and integrated production validation remain pending.

## Data preservation

An idle Studio 0.4.4 listener was still running with the 0.4.4.1 checkout. The running process, launcher path, TCP connections and acquisition, layout, direct and manual queues were checked before restart. The initial SQLite snapshot and the final pre-upgrade snapshot are private and ignored. The launcher created another automatic pre-v9 snapshot.

- The final backup is `studio/workspace/database/backups/phase-a-preupgrade.sqlite3`. The adjacent private metadata records table counts and hashes. The database alone omits external PDFs and images.
- Verified the fresh schema, an interrupted migration with rollback, a migrated fixture and copies of the actual schema 8 database. SQLite integrity returned ok, with no foreign-key violations. Compared prior rows after the live migration. 44 original tables, 15,704 rows preserved, including 7,889 stream events. Only the expected migration event was added to the prior tables.
- Both source PDF hashes, DPAPI vault bytes and local sign-in host identity matched. Lesson 11 Attempt 3 retains two partial sections and 32,871 characters. Lesson 18 retains the structurally valid Section 2 candidate and 2,306 characters. No historical response, chapter approval or translation was rewritten.
- On the private copy the existing Curiosity chapter preview reused the candidate and preserved the two partial sections. It identified four outstanding source links, five new batches and two possible targeted continuations. Explicit full cached catalogue registration on the copy exposed 12 chapters plus preliminary material. No live catalogue refresh, real textbook download or academic transfer occurred.
- The launcher was restarted with -NoBrowser. Health returned 0.5.0 and schema 9. Local GET checks passed for the dashboard, wizard, issue list, usage, library, chapter, PDF and historical results. Zero live production jobs. No live restore.

## Automated checks

| Check | Observed result |
| --- | --- |
| Studio Python 3.12 | 190 passed in 76.08 seconds including the 156 existing cases. No skipped tests. Upstream Starlette TestClient deprecation and a pytest cache permission warning |
| Quality checks | Ruff on Studio sources, Python compileall, JavaScript syntax on Studio, Factory and browser harness, existing Node handlers and git diff whitespace checks passed |
| Browser | Existing reader desktop and mobile script passed. The new Edge script drove real local controls with a synthetic book and seven mocked calls |
| Content | python tools/validate.py passed both bundled bilingual lessons. Studio draft and approved export gates exercised in synthetic tests |
| Android | Offline wrapper testDebugUnitTest lintDebug assembleDebug passed. 55 tasks, 1 executed and 54 up to date. No fresh device or live importer run |
| Backups | Managed database and academic directory snapshots, credential exclusion, checksum tampering, confirmation and restore to a new disposable directory tested |

Early attempts encountered inaccessible old recovery directories, a UTF-8 BOM regression in new assets, unavailable sandbox DPAPI and a Windows scratch-directory ACL conflict. New assets were corrected. pytest.ini restricts collection to tests. A new writable base directory in the normal Windows user context allowed the complete suite to run without changing system permissions or weakening existing checks.

## Synthetic benchmark

The offline simulations in tests/test_factory_book.py use controlled PDF registration, real extraction, preparation, eligibility, batching, direct response adoption and a fake provider. A separate mock HTTP transport test exercises the approved-host catalogue downloader and unchanged reuse. No paid or real provider calls.

| Measurement | Result |
| --- | --- |
| Local textbook | 12 chapters processed in 4.36 seconds to the terminal job state, including fixture setup |
| Finished | 10 chapters including one pre-approved chapter, nine structurally assembled private drafts |
| Unfinished | One OCR-required scan and one ambiguous stream. Independent later chapters proceeded. Job stayed in Attention |
| Provider activity | 14 mock submissions including 3 continuation attempts and one simulated rate-limit rejection. One grant, simulated scheduled hold, pause, resume, timed retry and worker restart |
| Recovery | One interrupted request inspected using offline recovery. It was submitted once. No redundant submission of the approved chapter or the completed part of the retained partial |
| Export and language | Approved and private chapter preparation passed. Unreviewed English blocked translation. Separate test verified English then Odia under one grant, retaining human review |
| Preparation stress | 100 synthetic chapters in 16.78 seconds excluding fixture registration. 99 prepared and one OCR block. No provider requests |
| Resource measurements | One generation lane and existing single layout executor. Peak RSS, battery drain and real throughput were not instrumented |

The recovery simulation restarts the worker object, not Windows. The suite also tests expired leases, cancellation during a stream, revoked consent after reservation, a rejected duplicate start, a repeated preview, network retry, unknown quota reset and durable request caps. There is no remote exactly-once guarantee.

## Browser evidence

Desktop 1440×950, laptop 1366×768, tablet 768×1024 and mobile 390×844 passed page-width and theme checks on dashboard, wizard, job, usage, library, reading and storage. Confirmed visible focus on the name input. The desktop workflow exercised preset change, whole-book selection, Textbook Master, review and consent, live updates, pause, resume, OCR retry, comparison, draft export and cancellation of a scheduled job. The library exposed missing Odia correctly. Existing reader checks exercised zoom, focus, search and comparison. Seventeen private screenshots are under `studio/workspace/verification/factory`. A collision between the image-count input and diagram mode was fixed during testing.

## Limits and handoff

- **Implemented and mock verified** Bounded worker, claims, request journal, recovery, local limits, machine preparation, targeted continuations, private drafts and review-gated bilingual candidates. Unknown or unpinned source evidence requires a new preview. Incompatible current sections and rejected or ambiguous submissions require human decisions. Targeted Repair uses the existing missing-ID mode. No autonomous free-form academic rewriting.
- **Implemented with conservative limits** Pairing records counterpart chapters and unmatched sections. It does not infer equivalence or transfer reviewed content between different edition IDs. Edition comparison is teacher-triggered. The glossary flags conflicts for review. Fully automatic cross-edition reuse, precise invalidation across every downstream block and semantic equivalence detection remain deferred.
- **Operational limits** Local counters cover Factory jobs. Existing direct and manual sessions retain separate limits. Safe retries use explicit positive Retry-After seconds, with no subscription telemetry. Model discovery clears at restart. Storage recovery is side-by-side. Source extraction retains the existing page-level writer. The opt-in Windows power request and physical low-battery transitions require a laptop trial.
- **Browser limits** No exhaustive keyboard, screen-reader, disabled network, authentication failure or translated-candidate matrix across every viewport. Browser checks cover missing translation, with bilingual candidate generation verified by automation. Grade-level accuracy, language shaping and text fidelity require native teacher review.
- **Live provider unverified** No OAuth initiation, live inference, live translation, model discovery, actual rate-limit trial or new source-provider fetch. Phase C starts with one owner-authorised rights-cleared request. Verify actual provider schema, streaming, accounting, restart and failure recovery, independent subject and Odia review, export rights and physical Android import before widening use. No device installation, push, publication or release.

## Reproduce

From studio with the existing virtual environment active, use a new disposable pytest base directory. Run the two Edge scripts sequentially with loopback port 18942 free.

```powershell
python -m pytest tests -q
ruff check --exclude workspace .
python -m compileall -q app tests launch.py restore.py
node --check app/static/studio.js
node --check app/static/factory.js
node tests/browser.cjs
python tests/reader_browser.py
python tests/factory_browser.py
```

From the repository root run `python tools/validate.py` and `.\gradlew.bat --offline testDebugUnitTest lintDebug assembleDebug`. See [Phase B](V050_HELIUM_HANDOFF.md) and the [teacher guide](V050_TEACHER_GUIDE.md).
