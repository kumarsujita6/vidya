# Studio 0.5.0 engineering audit

Local review against Phase A 7a2ddb5. The evidence below comes from code inspection, synthetic workers, a fake clock, process interruptions and read-only checks. No live provider or rights verdict.

## Findings and disposition

| Priority | Finding | Correction and evidence |
| --- | --- | --- |
| P0 | A surviving lease made startup skip the restart policy for other queued jobs. | Lifespan now pauses every queued or scheduled job without restart permission even if another lease is still valid. Tested with a second queue and unexpired lease. |
| P0 | An old review form could apply its decision to a replacement task revision. | Review, archive and note actions bind the displayed revision. A stale form receives 422. Accepting a replacement clears task reviews and chapter approval. |
| P0 | A packet rebuilt after preview could incorporate different context even with identical primary item rows. | Check the preview source digest before issuing a grant. For prepared initial packets require membership in the saved estimates before queueing. Continuations use the retained chain and narrowed evidence. A later English-to-Odia stage must pass fresh English eligibility checks. |
| P1 | A stale chapter ID could disappear in a mixed selection. Clearing a subset could broaden the book. | Reject out-of-book or missing chapter IDs. Explicitly select whole books and block empty selections in the wizard. Test mixed scope and browser clear/back/edit. |
| P1 | A delayed heartbeat could renew expired ownership. | Renewal and final checkpoint require a live lease. The final send checks owner, work, deadline, grant, job state, stop signal and all request counters. |
| P1 | A workspace backup could verify its files despite a missing registered PDF or page image. | Compare the copied database with PDF checksums and page images. Test missing source, corrupt manifest, simulated disk full, recovery of drafts and response history. |
| P1 | Process exit after file creation could permanently obstruct export at that revision. | Allocate the next free revision while leaving the interrupted file intact. Verified with a killed exporter. Treat unregistered files as incomplete. |
| P1 | Diagram choice and numeric image cap shared a field name. Returning after editing a draft could reopen a blank wizard. | Separate the fields and clear the transient form once preview is durable. Reopen the immutable plan explicitly and never restore the consent checkbox. |
| P2 | Processing as the first Python import exposed a dependency cycle. | Delay the automatic preparation import until document processing needs it. Standalone import plus nine focused tests passed. |
| P2 | Dashboard and shelf did repeated per-chapter work. | Bound readiness queries, aggregate shelf counts, group chapters once and page history. See [measurements](V050_PERFORMANCE_REPORT.md). |
| P3 | The launcher recognised version alone. | Compare schema and a local workspace/build marker, reject redirects and retain the exclusive OS lock. Old builds sharing a version must be closed before reuse. |

## Boundaries inspected

- Schema 9 retains the SQLite rollback journal, explicit migrations, foreign keys, immediate writers and backup before populated upgrades. The migration rollback test injects a DDL failure before retry. No milestone migration was needed.
- Planning freezes the provider registration, configuration, settings, teaching brief, edition, item revisions, ranges, version map and task list in a fingerprint. Start requires an explicit confirmation and matching token. Server state changes require a same-origin POST with the Studio header. A second start cannot issue a second grant.
- A single worker claims a chapter step under a database write lock. Busy direct work prevents Factory acquisition of the provider. The heartbeat runs every ten seconds for a 90-second lease. Reservation and queueing commit together. Validation, partial response storage and approval remain independent.
- Daily counts use the schedule zone and durable attempts. Session counts follow the worker. Decreasing the cap never enlarges a grant. Separate direct controls have their own session counter. No counter measures the provider subscription.
- Known pre-send failures can retry only within bounds. Uncertain transmission stays blocked, retained deltas survive and local recovery never resubmits. Disconnecting a browser does not retract a request. Exactly-once delivery cannot be inferred from SQLite.
- English-to-Odia requires applied, complete, academically reviewed English. Task revisions and stale evidence reopen reviews. Per-block comparison flags changed English, units, choices, source IDs, expressions and retained translations. It does not automatically rewrite or reapprove blocks.
- A draft and approved output have separate gates. The strict Android export strips source mappings and omits private assets. A complete backup is private and the restore command requires the lock, confirmation and a fresh target. Restored grants are revoked.

## Residual risk

An evidence check is a point-in-time check. A local process or external filesystem change during transmission cannot be rolled back. Prepared estimates exclude subsequent repairs and unknown evidence. Automatic repair is conservative. Unresolved material can require a teacher to start a separate repair. Historical backups must be tested independently. Per-file checksum checks cannot establish semantic completeness of every crop or academic fact. Test physical interruption, actual provider rate limits, long runs and assistive technology separately.
