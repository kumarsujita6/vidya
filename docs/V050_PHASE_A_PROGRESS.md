# Studio 0.5 Phase A • checkpoint ledger

Branch feature/vidya-content-factory-v0.5.0 from 7c60b91. Local only. Entries identify commits by unique subject. Run git log --oneline 7c60b91..HEAD for hashes and git show --stat for exact files. Unless noted each step is implemented with verification tracked in W–Z, no separate test additions or schema change. Never infer live provider verification from fixture results.

## Integration map
The launcher owns the OS byte lock. Store opens per-operation connections (30 s busy timeout, BEGIN IMMEDIATE writers). Keep rollback journal for local backup compatibility. Add a bounded worker to FastAPI lifespan. Share plan_calls ownership with Sessions and the Codex exclusion check. Reuse the official downloader and processing job records, automatic preparation, eligibility, planner, batching, lesson compiler, Sessions.run, responses stream journal, partials and reader. Existing jobs are independent and the direct queue pauses on restart. No existing durable cross-book dependency, consent or daily cap. Preserve manual workflows, the DPAPI vault and publication checks.

### A · Audit workspace and record integration boundaries
Verified schema 8, 0.4.4 server on 8765 idle, both PDF digests, requests 11 and 18 with three retained parts, integrity ok, FK clean. SQLite backup and private counts in ignored workspace/database/backups/phase-a-8.*. No migration. Queue ownership recorded.

Local commit label `Studio 0.5 A - Audit workspace and record integration boundaries`. Next B.

### B · Define immutable factory plans and bounded presets
Added app/factory models for scope, teaching profile, schedule and budget. Fixed direct model comes from the existing adapter. No transport changes.

Local commit label `Studio 0.5 B - Define immutable factory plans and bounded presets`. Next C.

### C · Migrate to transactional schema nine
Changed migrations.py and factory/schema.sql. Jobs, chapter work/checkpoints, grants, attempts, events, lease, backups, glossary, pairs and changes. Verified fresh, private copy 8→9 and reopened 9, integrity OK, zero FK failures, 7,889 stream events retained.

Local commit label `Studio 0.5 C - Migrate to transactional schema nine`. Next D.

### D · Guard job and chapter transitions
Added factory/state.py with explicit transitions, checkpoint and attempt history. Separate job completion and teacher approval.

Local commit label `Studio 0.5 D - Guard job and chapter transitions`. Next E.

### E · Connect catalogue discovery and resumable acquisition
Added factory/sources.py. Cached edition registration is explicit. Reuse registered chapters and assigned documents. Unassigned local ranges require PDF Inspector. No network tests.

Local commit label `Studio 0.5 E - Connect catalogue discovery and resumable acquisition`. Next F.

### F · Prepare missing pages through existing layout worker
Added factory/preparation.py. Existing extraction retains per-page commits. Respect manual corrections and readiness. OCR and uncertain evidence remain gated.

Local commit label `Studio 0.5 F - Prepare missing pages through existing layout worker`. Next G.

### G · Plan ordered chapter pipelines and reuse existing candidates
Added factory/planning.py and pure snapshot path in plan_queue.py. Each chapter advances independently. Incompatible and stale work requires review. Estimates exclude unknown evidence.

Local commit label `Studio 0.5 G - Plan ordered chapter pipelines and reuse existing candidates`. Next H.

### H · Lease one durable chapter step per turn
Added factory/worker.py with claim, heartbeat, cooperative control, fair turns and expired lease recovery. Startup connection deferred to routes. Network work runs outside write transactions.

Local commit label `Studio 0.5 H - Lease one durable chapter step per turn`. Next I.

### I · Journal factory dispatch through the direct response collector
Added factory/dispatch.py and optional Sessions.run dispatch gate. Reuse existing stream and response journal, validate final ownership, refuse overlapping ambiguous tasks. No remote exactly-once assumption.

Local commit label `Studio 0.5 I - Journal factory dispatch through the direct response collector`. Next J.

### J · Reserve and measure job session and daily requests
Added factory/budgets.py. Count retained reservations across restarts. Session is worker lifetime. Daily is Factory-wide, direct/manual sessions retain their existing controls. Provider allowance unavailable.

Local commit label `Studio 0.5 J - Reserve and measure job session and daily requests`. Next K.

### K · Enforce local windows retry hints and Windows power policy
Added factory/scheduler.py. Windows Python lacks IANA data here, so Asia/Kolkata uses UTC+05:30. UTC supported, other zones require installed data. Only positive confirmed Retry-After seconds permit bounded resumption.

Local commit label `Studio 0.5 K - Enforce local windows retry hints and Windows power policy`. Next L.

### L · Bind consent to the immutable plan and final send
Added factory/authorisation.py. Check account, scope, expiry, compiler, prompt, edition, readiness, lease and schedule. Explicit revoke and smaller cap. Separate publication approval.

Local commit label `Studio 0.5 L - Bind consent to the immutable plan and final send`. Next M.

### M · Execute evidence generation and targeted continuations
Added factory/execution.py. Dynamic re-planning excludes existing candidates, applies only new compatible first drafts, keeps translations and replacements for review. Local recovery first, unresolved output cannot finish as complete.

Local commit label `Studio 0.5 M - Execute evidence generation and targeted continuations`. Next N.

### N · Consolidate structural quality and human review signals
Added factory/quality.py. Existing reader heuristics plus applied draft metrics and open exception groups. No academic score or automatic approval.

Local commit label `Studio 0.5 N - Consolidate structural quality and human review signals`. Next O.

### O · Version Odia terminology and audit aligned lesson blocks
Added factory/translation.py and translation-only compiler glossary. Explicit chapter pairing with unmatched sections. Reviewed revisions retained. Number and unit signals require bilingual human review.

Local commit label `Studio 0.5 O - Version Odia terminology and audit aligned lesson blocks`. Next P.

### P · Project the academic library from source and draft history
Added factory/library.py. Search registered chapters, source items and draft revisions via SQLite text matching. Filter live readiness and approval independently. No duplicated text index.

Local commit label `Studio 0.5 P - Project the academic library from source and draft history`. Next Q.

### Q · Open the factory and library in the Studio interface
Integrated main.py, factory/routes.py, Jinja templates, factory.js and CSS. Node syntax and TestClient dashboard, wizard, private copy preview, job, issues, history, usage, library and reading passed. Browser checks pending Y. Storage connection follows R.

Local commit label `Studio 0.5 Q - Open the factory and library in the Studio interface`. Next R.

### R · Verify private snapshots and restore into isolated directories
Added factory/backups.py, storage UI, routes and restore.py. Daily retention affects only configured managed daily database copies. Restores require an idle OS lock, confirmation and new target. No in-place restore.

Local commit label `Studio 0.5 R - Verify private snapshots and restore into isolated directories`. Next S.

### S · Compare editions using ordered academic evidence
Added factory/editions.py and local comparison in Library. Conservative flags preserve prior editions, with manual confirmation for transfer across different chapter IDs.

Local commit label `Studio 0.5 S - Compare editions using ordered academic evidence`. Next T.

### T · Prepare Android chapter files and private manifests
Added factory/publication.py. Inspected production Kotlin importer. Single-language private drafts supported, strict approval and UTF-8 limit retained, package metadata separate. No source assets copied.

Local commit label `Studio 0.5 T - Prepare Android chapter files and private manifests`. Next U.

### U · Group in-app notifications and provide sanitised diagnostics
Updated factory/routes.py and factory.html. Timestamped grouped activity, filter and download of state counters and actions only. No native notification service.

Local commit label `Studio 0.5 U - Group in-app notifications and provide sanitised diagnostics`. Next V.

### V · Recheck evidence and budgets at dispatch and bound operational warnings
Hardened factory, migration backup FK checks, reconciliation and UI. Connected notification rendering missed by U template edit. Ruff clean. Initial disposable mock smoke: two teaching sections applied, no approvals. Session records isolated from diagnostics.

Local commit label `Studio 0.5 V - Recheck evidence and budgets at dispatch and bound operational warnings`. Next W.

### W · Exercise production safeguards with fixtures and fake clocks
Added tests/test_factory.py. 23 new tests and 4 existing Unicode tests passed, then 4 further tests passed, including continuation and revocation after reservation. Initial UTF-8 check caught BOMs on new assets, fixed and reran. Use pytest tests to avoid private recovery directories.

Local commit label `Studio 0.5 W - Exercise production safeguards with fixtures and fake clocks`. Next X.

### X · Simulate a textbook and stress a hundred chapter queue
Added tests/test_factory_book.py. Both simulations passed in 22.95 s. 12 chapters, 10 done including prior approval, 1 OCR block and 1 ambiguous with local recovery. Attention after 14 mock requests including 3 continuation attempts and rate retry. No resend of interrupted work. 99 of 100 prepared, one scan blocked. Local fixture acquisition only.

Local commit label `Studio 0.5 X - Simulate a textbook and stress a hundred chapter queue`. Next Y.

### Y · Exercise isolated Edge job controls and responsive layouts
Shared headless runner in tests/reader_browser.py, added factory_browser.py and .cjs. Fixed diagram field collision, table and focus styles. 7 mock calls. New job, presets, consent, pause, resume, live progress, retry, OCR issue, comparison, missing Odia, export and cancellation. Four sizes × two themes, no page overflow. 17 private PNGs in workspace/verification/factory. No device or live provider.

Local commit label `Studio 0.5 Y - Exercise isolated Edge job controls and responsive layouts`. Next Z.

### Z · Integrate Studio 0.5.0 and record verification

Implementation and verification complete to the limits in [the verification report](V050_PHASE_A_VERIFICATION.md). A–Y are committed through f76e650. The local Z commit is identified by the subject `Studio 0.5 Z - Integrate Studio 0.5.0 and record verification`. No push, merge or publication.

- Final changes cover studio/app/factory, plan_queue.py, chatgpt.py, version, factory and library templates, tests/test_factory.py, tests/factory_browser.cjs, pytest.ini, both READMEs and the Phase A documentation. Added English then Odia with a human review gate, confirmed non-send retries, expiry handling, source scope checks, temporary SQLite full-text search, usage and quality reporting. Added tests for bilingual production, grant expiry, catalogue reuse, network and authentication.
- Verified 190 Studio tests, Ruff, compileall, JavaScript, handler and isolated Edge scripts, portable validation and offline Gradle. 54 of 55 Gradle tasks were up to date. Browser evidence and logs are private under studio/workspace/verification. No real academic call or OAuth initiation.
- Schema 8 → 9 already applied by the launcher after successful copy tests. Verified 15,704 original rows across 44 tables, both PDFs, vault and host identity, Lesson 11 Attempt 3 and Lesson 18. No live jobs created. Preserve studio/workspace/database/backups/phase-a-preupgrade.sqlite3 and the automatic pre-v9 copy. Never rerun this migration or restore as a resume step.

#### Resume exactly here

1. From the repository root run `git status -sb`, `git log -3 --oneline` and `git log --oneline --reverse 7c60b91..HEAD`. Stay on feature/vidya-content-factory-v0.5.0. Read AGENTS.md, CURRENT_STATUS.md, TASK_QUEUE.md and V050_PHASE_A_VERIFICATION.md.
2. If HEAD is still f76e650, inspect the Z changes listed above, exclude workspace contents and Android files, run `git diff --cached --check` after staging and make the named Z commit locally. If Z is present, keep it and do not repeat completed checks.
3. Check `Invoke-RestMethod http://127.0.0.1:8765/health`. Expect 0.5.0 and schema 9. If Studio is stopped and no worker owns the workspace, run `.\studio\start_studio.bat -NoBrowser`. Open /factory and /library. Do not start a real job or refresh provider access during development.
4. Pending work includes conservative edition and section alignment, manual review of stale translations, resource measurements and the remaining browser accessibility matrix. See V050_HELIUM_HANDOFF.md for Phase B. Phase C requires separate owner-authorised provider verification, academic and rights review, physical restart and device import checks. Release remains pending.
