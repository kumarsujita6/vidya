# VIDYA

**Learn deeply. Teach confidently.**

[Studio 0.5.0 Content Factory](docs/CONTENT_FACTORY.md) runs locally on Windows. [Teacher guide](docs/V050_TEACHER_GUIDE.md) · [Simulated verification](docs/V050_PRODUCTION_VERIFICATION.md) · [Release candidate limits](docs/V050_RELEASE_READINESS.md). Android remains 0.2.0.

VIDYA is a free, offline-first Android reader for teachers and students. The goal is to give teachers a complete, independently reviewed lesson they can teach from and students the same material for study, practice and revision.

## First build
- Optional setup for Teacher or Student, curriculum, class and reading language.
- Home with local progress, library filters and passage search, practice with scored retries, saved passages and settings.
- One original Class 6 Science demonstration, **Introduction to Mixtures**, accessible under CBSE and Odisha. English, Odia and paired reading share a common sequence. Other catalog slots are empty.
- Section navigation, reading size, focus view, answer reveal, teacher guidance, bookmarks, resume, screen-awake option and system, light and dark themes.

This demonstration is pending academic and translation review. It is not an official textbook chapter. The interface is in English.

## Build on Windows
Use JDK 17, Android SDK platform 36, build tools 36.0.0 and Python 3.12. Set JAVA_HOME and ANDROID_HOME to your installations. Accept SDK licenses using SDK Manager. The first Gradle build needs network access for dependencies. No global Gradle installation is required.

```powershell
Set-Location -LiteralPath 'C:\Apps Development\vidya'
python .\tools\validate.py
.\gradlew.bat testDebugUnitTest lintDebug assembleDebug
Get-Item '.\app\build\outputs\apk\debug\app-debug.apk'
```

Minimum Android 8.0 (API 26). The debug APK is for development. CI verifies the wrapper, validates content, tests, lints and uploads the debug artifact on successful runs. There is no automatic release.

## Architecture and privacy
The app uses Kotlin, Compose Material 3, Navigation, a ViewModel with StateFlow, Room for structured history and DataStore for preferences. The reader deserializes a chapter from bundled JSON. Studio is a future independent editorial workspace. See [architecture](docs/ARCHITECTURE.md) and [storage](docs/DATABASE_SCHEMA.md).

Reading requires no network, login, AI service, subscription or advertising. No analytics or tracking. Local data is excluded from app backups. Clearing app storage removes preferences and history.

## Contribute
Start with [CONTRIBUTING](CONTRIBUTING.md) and [AGENTS](AGENTS.md). Report vulnerabilities privately as described in [SECURITY](SECURITY.md). Code uses [Apache 2.0](LICENSE). [Content policy](docs/CONTENT_LICENSE.md) applies separately to educational material. Never submit private or unlicensed textbook files.

## Roadmap
Next are device verification, independent bilingual review, catalog and edition support, then reviewed content packages and Studio. See [roadmap](docs/ROADMAP.md), [status](docs/CURRENT_STATUS.md) and [task queue](docs/TASK_QUEUE.md).
