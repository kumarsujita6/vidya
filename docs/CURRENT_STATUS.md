# Phase 1 · 2026-12-31

VIDYA 0.1.0 debug is built locally. First-run setup, five destinations, bilingual lesson, teacher tips, bookmark and progress persistence, MCQs, preferences and the original identity are implemented. The only content is the 22-block Class 6 Science demonstration. Studio is a proposal.

Windows verification with JDK 17 and Android SDK 36
- python tools/validate.py passed for both languages.
- Gradle testDebugUnitTest, lintDebug and assembleDebug passed, including offline verification after dependency resolution. Six JVM tests passed. Lint reported zero errors and 15 SDK or dependency version advisories.
- app/build/outputs/apk/debug/app-debug.apk is 12,677,732 bytes. apksigner verified v2. aapt confirmed io.github.kumarsujita6.vidya, min 26, target 36 and no internet permission.
- No ADB devices. No installation, runtime UI checks or remote CI execution. Device behavior, Odia shaping and independent academic review remain open.

Use docs/TASK_QUEUE.md for the next handoff. Do not publish this build.
