# Studio 0.5.0 • Phase B and simulated C

Baseline 7a2ddb51d888c148756990508137580dede82ad8 on feature/vidya-studio-v0.5.0-final. Local commits only. Hashes recorded in the following checkpoint.

## B1 • Baseline inspected
Changed TASK_QUEUE and [UX audit](V050_UX_AUDIT.md). Disposable six-chapter Edge sweep, 40 route/size observations and scheduled validation preview in ignored verification/v050-final/baseline. No new automated tests yet. Schema 9 quick check OK, two responses and three parts. Existing listener on 8765. Next B2–4 shell and dashboard.

B1 commit 5565ae5.

## B2–4 • Shell integrated
main, factory/routes, base, home and static assets. Grouped navigation, responsive drawer, chapter cookie, search, status and real dashboard summaries. Readiness limited to six displayed chapters. studio.js syntax and 36 existing Unicode/Factory tests passed. New workflow checks and visual verification follow integration. Next B5–7.

B2–4 commit 9ff1215.

## B5–7 • Guided Factory and monitoring
factory templates, routes, planning, CSS, JS and factory_browser.cjs. Three input steps, saved review and confirmation, editable drafts, filters, mobile chapter labels and stage history. Reject mixed invalid chapter selection. Headless Edge passed seven fake calls, pause/resume, retry, scheduled cancellation, usage, review and four sizes in both themes. OCR fixture correctly held two jobs at Attention. Next library and reader.

B5–7 commit c010bef.

## B8–15 • Integrated, further QA in progress
Factory library, usage, routes, reader projections, main actions, profiles, templates and static scripts. Added paged shelf and Unicode search, classroom controls, comparison, revision editor and notes, revision-bound approval, recovery routes, settings, backup verification and sanitised usage. Reader Edge passed. Initial regression 189/190 under sandbox with vault unavailable. Made signed-out state explicit alongside vault diagnostics and failing test passed alone. Ruff clean. Separate restore stays offline under workspace lock. Next B16 browser matrix and C engine checks.

B8–15 commit a2122cd.

## B16 and C1–5 • Recovery and safety
Worker, routes, execution, dispatch, authorisation and pipeline. Restart consent checked independently of a lease. Expired lease renewal and late completion rejected. Added request fingerprint check for previewed primary packets and immediate evidence check on consent. Interrupted export revisions preserved. New test_studio_final.py and crash_worker.py include 16 forced exits, provider failure, replay, two starts, day cap and restoration. Fixture imports initially removed by lint, restored. Corrected test to require Studio's 422 stale approval response. Targeted reruns passed. Integrated regression running. Next C6–13 verification and interaction follow-up.

B16 and C1–5 commit aea2c40.

## C6–13 • Integrated verification
Reader, responses, translation, templates, Factory scripts, Edge tests and studio_benchmark.py. Retained section history and inspected both targeted continuations offline. Private audit in ignored verification directory. Corrected missing chapter metadata, diagram/budget field collision on re-edit, accidental broadening on clear, stale wizard step after returning from edit, and prevented hiding sole source links. Literal Odia search and translation shape checks. Paged results. Grouping chapter selections once reduced wizard median from 330 to 38 ms on synthetic scale data. Edge 23 routes, ten CSS sizes and two themes passed. 228 pytest cases passed including all 190 prior tests. Offline Gradle succeeded, Kotlin importer ran against synthetic v1 variations. No device or provider trial. Next C13 listener restart, C14–16 audit, evidence and handoff.

C6–13 commit 19e0dad.

## C13–15 • Windows and evidence
Updated app/processing.py and tests/test_studio_final.py. Standalone import is covered in a fresh process. The test and nine focused checks passed after the import fix. Updated listener started on the preferred port. Daily launcher reused it. Verified 21 GETs and unchanged key table and PDF fingerprints. No startup registration or new service. Added engineering, performance and accessibility reports. Next check the owner pilot path and public diff, then finish C16.

C13–15 commit c2a6760.

## B9, B12 and C15 • Owner pilot walkthrough
Updated chatgpt and reader templates, classroom CSS, Studio, Factory and reading scripts, reader and Factory browser checks. Exposed primary passages and nearby context without JSON, moved request numbers into inspection, guarded repeated submission, cleared consent on restored forms and followed full-screen scroll. Skipped identical adjacent headings only with matching source links. The reader fixture already contains a prepared batch, so the empty-plan assertion now runs against the fresh Factory fixture. Isolated Edge passed both scripts including repeated click, single mock dispatch, continuation inspection, unchecked consent and the two-theme matrix. Python syntax, Ruff, JS checks and 229 pytest passed in 129.14 s with one Starlette warning. No new provider activity. Next C14 public diff and C16 handoff.

B9, B12 and C15 follow-up commit 88e8a7c.

## C2–5 and C8 • Additional boundary cases
Added tests/test_production_boundaries.py. Exercised the direct adapter with HTTPX mock transport and no network, including DNS, timeout, response interruption, invalid reasoning, 400/401/429/503 and no fallback. Tested changed teaching instructions, zero repair cap on incomplete mapping, supplementary revision, validation-only and translation-only jobs. All 15 passed with Ruff clean. Collection now totals 244 cases. No application changes since the 229-case full run. Next public file audit and release candidate documentation.

C2–5 and C8 additional tests commit e829769.

## C14–16 • Local release candidate
Reviewed the public change set and ignore rules. Project documentation, both READMEs, teacher instructions, pilot procedure, Android handoff and readiness reports updated. Checked for unexpected binaries, personal paths and token patterns. No private workspace or verification files tracked. No dependency or Android source changes. Schema 9, 18 table fingerprints and both PDF digests matched at handoff. See [verification](V050_PRODUCTION_VERIFICATION.md), [accessibility](V050_ACCESSIBILITY_REVIEW.md), [performance](V050_PERFORMANCE_REPORT.md) and [open gates](V050_RELEASE_READINESS.md). No further automated suite needed for this documentation-only checkpoint.

Final documentation commit is identified by subject `Studio C14-C16 - Record verification and owner pilot handoff`. Resolve its hash with `git log -1 --format=%H -- docs/V050_RELEASE_READINESS.md`. Next is the owner-controlled pilot and independent academic checks. Live operation, physical recovery and long-duration reliability remain unverified.
