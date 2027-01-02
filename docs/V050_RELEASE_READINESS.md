# Studio 0.5.0 release candidate decision

**Local use and a supervised owner pilot only.** Phase B and simulated Phase C are integrated on feature/vidya-studio-v0.5.0-final. Android remains 0.2.0. SQLite remains schema 9. No release, push, merge, real generation, translation or publication was performed.

## Implemented

- B1–4. [Rendered audit](V050_UX_AUDIT.md), shared teacher shell, dashboard, mobile navigation, chapter context, global library search, light and dark themes.
- B5–7. Explicit book and chapter selection, teaching profiles, actual engine limits, local preparation, saved preview, separate confirmation, list filters, responsive chapter progress, job actions, polling and event history. Stage details follow saved events. Unknown durations remain unavailable.
- B8–11. Edition shelf, content search, chapter reading, teaching controls, bilingual display, missing-translation notices, comparison with source text and page images, review notes, revision checks and separate approval.
- B12–16. Individual provider controls, targeted continuation inspection, manual generation route, recovery, issue grouping, filtered usage, settings, private backup checks, gated export and responsive checks.
- C1–15. [Engineering audit](V050_ENGINE_AUDIT.md), [test record](V050_PRODUCTION_VERIFICATION.md), [performance](V050_PERFORMANCE_REPORT.md), [accessibility](V050_ACCESSIBILITY_REVIEW.md) and [Android compatibility](ANDROID_V06_HANDOFF.md). The local launch check validates the workspace and schema. No installed service or startup modification.
- C16. [Teacher guide](V050_TEACHER_GUIDE.md), [one-request pilot](V050_LIVE_PILOT_GUIDE.md) and [checkpoint ledger](V050_PHASE_BC_PROGRESS.md).

## Verification boundaries

The Studio suite covers 244 passing cases across the integration and follow-up runs. Isolated Edge exercised real controls in both themes. Mock providers established local dispatch, recovery and bilingual gates. These checks do not establish live provider access, semantic coverage, translation quality, teacher approval or distribution rights.

The public-diff review covered filenames, added text, checkpoint history and Git ignore rules. Changes use original interface paths and synthetic fixture content. Credentials, database files, real PDFs, response bodies and verification screenshots stay outside the tracked set. See [local dependency notices](../studio/README.md).

## Owner gates before broader use

1. Verify a private complete backup, account registration, model availability and transmission rights. Follow the controlled pilot. Do not start with a book-wide request.
2. Compare the actual response, missing material, diagrams and source order with the original. Review English and Odia independently, including terminology and equations. Record any rights decision separately from coverage.
3. Test normal shutdown, power loss precautions, battery, sleep, network recovery and restoration from private media on a safe copy. Verify screen reader, large text and touch behaviour. Test Android import and bookmarks on a real device.

## Deferred or constrained

- The full-book and mixed-failure tests use different fixtures. No continuous multi-day soak, physical power interruption, real quota experiment, exhaustive fault permutation or accessibility certification.
- The monitor uses stage history and observed counts. No predictive ETA. Some history and diagnostic views retain numeric references. Advanced table editing still uses structured data. Source links highlight text. Page preview lacks exact pixel highlighting for every block.
- Bilingual alignment compares applied revisions separately from the generated reader. Changes flag suspect blocks. Approval is task- and chapter-based. No automatic linguistic correction or per-block approval. Missing figures require verified source assets. Expressions remain plain text.
- Restore to a separate directory uses the offline command in Backup information. No in-place restore, persistent service, shortcut installation or automatic system changes. Large filtered usage sets and the job list still merit profiling.
- Next Helium work should exercise a longer mocked workload, quantify stream, log and asset growth, and check service recovery after repeated outages. The next Android step is an offline package prototype with versioned updates and bookmark preservation.
