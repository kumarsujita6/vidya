# v0.2.0 · 2026-12-31

VIDYA 0.2.0 (`versionCode 2`) debug is built locally on branch `feature/vidya-v0.2.0`. The application keeps the original `io.github.kumarsujita6.vidya` ID, local debug signing key, Room/DataStore offline-first stack, and zero internet permissions.

Completed in v0.2.0
- Multi-chapter architecture: `catalog.json`, `ChapterMetadata`, `BookMetadata`, `ChapterCatalogue`, `ContentSource`, `ChapterLoader`, `ContentRepository` (`LocalContentRepository` with bounded 4-chapter LRU cache), chapter-scoped routes `read/{chapterId}/{blockId}`, and SAF JSON local chapter importer with validation, size cap (2 MB), revision conflict protection, preview dialog, and atomic app-private storage.
- Second original bilingual demonstration: Class 6 Mathematics `factors_multiples.json` (23 blocks, 3 MCQs, 2-column and 5-column tables, `translationStatus: "review_required"`). `mixtures.json` preserved unchanged.
- Room schema v2 (`MIGRATION_1_2`, exported `app/schemas/.../2.json`): preserves `Bookmark`, `Position`, and `Attempt`, adds `Bookmark.isTeacherOnly`, `Attempt.timestamp`, and `ImportedChapter`. No destructive fallback. DataStore `Options` uses `ignoreUnknownKeys = true` for backward compatibility with v0.1.0 preferences.
- Design system & offline typography: warmer reading canvas, indigo/teal identity, 4–32 dp spacing scale, 30 original vector drawables (replacing emoji/heart clutter), bundled SIL OFL 1.1 variable fonts (`Plus Jakarta Sans`, `Noto Sans Oriya`, `Noto Serif Oriya`; see `docs/FONT_LICENSES.md`), zero Odia tracking, `Trim.None` line height protection, and reduced-motion support.
- Experience redesign: balanced 3-step Onboarding with multi-class teacher selection, Home with persisted Continue card and subject grid, Library with `Curriculum -> Class -> Subject -> Book -> Chapter` hierarchy and bilingual catalogue search, continuous Reader with no generic `Heading`/`Paragraph` labels, contextual long-press/tap bookmarking with Undo snackbars, Teach Mode bar with keep-awake restoration and notes toggle, paragraph-level translation peek, wide side-by-side bilingual layout, responsive Tables (fit/scroll/cards/expand), bottom sheets for Contents and Appearance (live preview), paired Question/Answer inline reveals, Practice redesign with attempt history, grouped Saved view, and grouped Settings with live GitHub link.

Windows verification with JDK 17 and Android SDK 36
- `python tools/validate.py` passed for both `mixtures` (22 blocks, 3 questions) and `factors_multiples` (23 blocks, 3 questions).
- `.\gradlew.bat testDebugUnitTest lintDebug assembleDebug compileDebugAndroidTestKotlin --no-daemon` passed.
- 18 JVM tests passed (`ChapterTest`: 6, `CatalogAndReaderTest`: 12). `VidyaSmokeTest.kt` compiled cleanly for `androidTest`.
- Lint passed with 0 errors and 18 warnings (version advisories).
- `app/build/outputs/apk/debug/app-debug.apk` is 13,283,304 bytes. `apksigner` verified using the existing Android Debug certificate. `aapt` confirmed `io.github.kumarsujita6.vidya`, `versionCode 2`, `versionName 0.2.0`, minSdk 26, targetSdk 36, and no internet permission.
- No ADB devices connected; no installation, device UI checks, or remote instrumentation execution performed.

Use `docs/TASK_QUEUE.md` for the next handoff. Do not publish or push without review.
