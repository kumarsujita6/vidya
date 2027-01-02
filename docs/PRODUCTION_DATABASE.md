# Studio schema 9

Schema 8 data stays in its original tables. The migration first uses SQLite backup on populated stores and verifies integrity and foreign keys. DDL now uses a single explicit transaction with complete SQLite statements instead of implicit commits between scripts. A failed migration rolls back. Never open a newer store using an older build.

| Table | Purpose |
| --- | --- |
| production_jobs | Immutable JSON plan, fingerprint, counters, lifecycle and wake time |
| production_work | One row per job and chapter, immutable book and evidence preview, checkpoint, result and issue |
| production_grants | Local approval, digest, reduced cap, expiry and revocation |
| production_attempts | Reservation, day, session, estimates, request and direct attempt foreign keys |
| production_events | Ordered local transitions and human actions |
| production_lease | Singleton worker owner and deadline |
| production_glossary, production_pairs | Terminology revisions and counterpart references |
| production_changes | Local edition comparisons |
| production_backups | Verified managed backup metadata |

Daily usage is derived from attempts. Existing plan_calls, plan_attempts, responses, stream_events, response_checks, lesson_parts, ai_units, drafts and exports own their original data. No second raw response store. Never place credentials in the database.

Connections remain operation-local with foreign keys enabled and a 30-second busy timeout. The existing rollback journal avoids extra WAL sidecar management. Serialize writers and use SQLite backup even while idle. The OS lock remains necessary for safe startup recovery.
