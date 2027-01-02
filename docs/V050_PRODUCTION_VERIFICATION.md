# Studio 0.5.0 verification record

This is local release candidate evidence against Phase A 7a2ddb5. No live academic or translation request, account sign-in, paid fallback, device installation or publication. Test material is synthetic. Private workspace checks used read-only queries and local file digests.

## Test accounting

| Check | Result |
| --- | --- |
| Studio pytest | 229 passed in 129.14 s after integration, including all original 190. The final test-only addition passed 15/15 in 3.50 s. Collection confirmed 244 distinct tests, 54 added. One Starlette warning about the httpx TestClient dependency. |
| Static and JavaScript | Python compileall, Ruff, node --check on static scripts and browser tests, and node tests/browser.cjs passed. |
| Interactive Edge | Isolated reader and Factory scripts passed. One mock reader dispatch despite repeated click and seven Factory submissions. No real account or default browser profile. See [accessibility](V050_ACCESSIBILITY_REVIEW.md). |
| Content and Android | python tools/validate.py accepted both examples. Offline wrapper testDebugUnitTest lintDebug assembleDebug succeeded, 55 tasks with 54 reused. Cached XML covers 19 unit tests. Independent JVM importer runs used synthetic Studio output. See [compatibility](ANDROID_V06_HANDOFF.md). |
| Local operation | The updated launcher served schema 9 on the preferred loopback port. Daily launcher reused that instance. Twenty-one GET checks included both historical lesson views. Standalone processing import verified in a new process. |

Use the existing virtual environment from the studio directory. For a clean rerun use a fresh writable temporary path for pytest. Edge tests use a disposable server on port 18942. Run them sequentially. The benchmark is opt-in.

```powershell
.\.venv\Scripts\python.exe -m compileall -q app tests
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q tests
foreach ($file in Get-ChildItem app/static/*.js,tests/*.cjs) { node --check $file.FullName }
node tests/browser.cjs
.\.venv\Scripts\python.exe tests/reader_browser.py
.\.venv\Scripts\python.exe tests/factory_browser.py
.\.venv\Scripts\python.exe tests/studio_benchmark.py
```

## Book simulations

The scenarios use complementary fixtures. The high-section-count course and the mixed-layout failure course are separate. Scripted answers test orchestration and persistence. They cannot establish teaching quality or real model speed.

| Scenario | Observed result |
| --- | --- |
| Sufficient budget | A 12-chapter course with nine prepared sections per chapter reached 12 Done and 108 private version-one drafts after a larger remaining-work plan. The independent benchmark also ran a sufficient-budget course. No approvals. |
| Insufficient budget | The first plan stopped at Quota after two requests. Eighteen drafts persisted. The remaining-work plan brought the combined count to 12 requests. |
| Blocked chapter | A separate 12-chapter course included cross-page material, figures, tables, maths, an approved chapter and partial history. Ten finished, one scan was blocked by OCR and one request was ambiguous. Other work progressed. Overall status remained Attention. A separate preparation test completed 99 of 100 chapters. |
| Restart and interruption | The mixed course exercised delayed start, pause, resume, a timed rate limit, incomplete output, three continuations and a disconnected stream across 14 mock attempts. Recovery retained the output and the ambiguous chapter was sent just once. |
| English and Odia | English then Odia stopped at human review. A simulated reviewer decision allowed two unapproved bilingual candidates within the same grant. A separate translation-only job preserved reviewed English, produced two candidates and used one mock attempt. |
| Reuse | Replanning the finished course used zero further requests. The approved chapter in the mixed run was skipped. Revision resource and validation-only jobs kept the underlying lessons intact. |

Additional tests cover catalogue acquisition with a substituted downloader, existing PDFs, explicit selection, invalid chapter IDs, changed edition, glossary and edition comparison, structural failures, coverage and draft-versus-approved export. Missing evidence, unsupported scans, unconfirmed scope, stale chapters and unresolved responses stay actionable. Newly downloaded unpinned PDFs require a separate verified generation preview. A source-preparation job can process the whole book before the first AI decision.

## Authorisation, quota and interruption

- Two start actions on the same plan produce one grant. A direct request already occupying the provider prevents Factory dispatch. Two jobs share the last daily allowance. Session changes leave the daily ledger intact. Daily counts use the selected time zone. Limits cover job, day, session, images, text estimate, continuation, repair, runtime, concurrency and consecutive failures. A reduced cap cannot be raised. Settings, provider, selected account, available model, teaching brief, edition, changed evidence, scope, expiry and revocation affect eligibility.
- Cautious allows 1 job request, 1 per day and 1 per session, zero continuations and repairs, 15 active minutes and one consecutive failure. Balanced allows 12, 20 and 12 respectively, two continuations and two repairs per section, 120 active minutes and three consecutive failures. Both start at 12,000 estimated input tokens and six images per request with one concurrent request. Only provider-reported totals measure actual usage. Cached input and reasoning are subsets.
- The HTTPX mock transport separated connection and pool failures before submission from write, read and protocol failures with uncertain transmission. It also tested 400, 401, 429 and 503, suppression of private error detail and unsupported reasoning. Other tests cover refusal, malformed output, missing IDs, invalid academic fields, delayed retries and missing retry hints. Two consecutive known pre-send failures stopped the configured retry loop. No silent fallback. A reserved or abandoned action differs from a potentially sent request. A completed but rejected response retains its recorded usage. Local recovery does not call the provider.
- Sixteen independent child exits simulated planning, local acquisition, PDF verification, extraction, evidence, reservation inside and after commit, dispatch, streaming, persisted response, validation, candidate creation, translation, assembly, backup and export. Each test reopened disposable storage. Confirmed output survived. Uncertain sends require reconciliation. A forced application exit cannot simulate physical storage failure or every possible network timing.
- Schema 9 migration failure and retry, primary and foreign key integrity, backup tampering, missing registered PDF, disk-full error, copy interruption, database-only and full workspace copies, separate restore and historical draft recovery were checked. Managed backups are directories with a manifest. Invalid third-party archive import is outside this format. Restore stays offline with confirmation, a fresh target and grants revoked.

## Academic and private checks

Textbook Master instructs the model to follow original paragraphs, concepts, definitions, activities, examples, questions, diagrams, tables, formulae and calculations. Optional resources use separate profiles. Inspect any block whose sole link is marked supplementary. Source links cannot establish accuracy, reading order or completeness. Translation checks compare identity, values, scientific units, table and choice shapes, glossary and changes against prior revisions. The teacher checks meaning and alignment across editions. No automatic approval.

Checked the existing workspace before and after relaunch. Integrity and foreign keys passed. All 18 selected table fingerprints and both registered source digests matched. No schema change. The private audit identifies remaining passages, contextual evidence, visual links and the recommended first continuation. It and all screenshots remain under ignored local verification storage.

See [audit](V050_ENGINE_AUDIT.md), [measurements](V050_PERFORMANCE_REPORT.md), [pilot](V050_LIVE_PILOT_GUIDE.md) and [remaining gates](V050_RELEASE_READINESS.md).
