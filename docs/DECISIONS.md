# Decisions
- 001 · A single Android module with Kotlin packages and manual dependency creation keeps the first build small. Use AGP built-in Kotlin, Compose compiler and KSP for Room.
- 002 · Ship one original bilingual JSON chapter offline. Both curriculum filters expose the same independent demonstration. Alignment of real editions requires evidence.
- 003 · Persist stable block IDs and optional pixel offsets. Text changes can alter wrapping. Keep heading order and block identity independent of translated text.
- 004 · Use system script fallback to avoid font downloads. Require device checks before claiming Odia typography quality.
- 005 · Separate source licensing from academic publication rights. Studio stays outside the runtime.
- 006 · Bundle compact OFL-1.1 variable fonts (`Plus Jakarta Sans`, `Noto Sans Oriya`, `Noto Serif Oriya`, ~1.0 MB total) offline with licences in `assets/licenses/` so Latin and Odia typography remain crisp without network access. See `docs/FONT_LICENSES.md`.
- 007 · Use a compact `assets/catalog.json` metadata index plus Room `ImportedChapter` entries and a bounded 4-chapter LRU cache in `LocalContentRepository` so full curricula are never held in memory.
- 008 · Keep `MIGRATION_1_2` strictly additive (`DEFAULT 0` on new columns + `ImportedChapter` table) and decode DataStore `Options` with `ignoreUnknownKeys = true` to protect existing v0.1.0 users.
- 009 · Resolve educational block labels strictly in the active content language via `educationalBlockLabel` while using Android string resources (`values/`, `values-or/`) for core navigation and onboarding chrome as groundwork for full Odia app localization.
