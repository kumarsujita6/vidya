# Android architecture
One application module with manual construction in LibraryModel. MainActivity hosts the splash, system bars, theme and Navigation Compose graph. Each main tab saves and restores state. The reader is a separate route taking a block ID or the reserved resume key.

- domain/Chapter.kt holds serializable models, checks, visibility, language selection and scoring. It has no Android dependency.
- data/Storage.kt owns Room, Preferences DataStore and the bundled asset reader. A single chapter is decoded on an IO dispatcher. No whole book is parsed.
- LibraryModel combines preference, chapter, history, attempt and bookmark flows into a lifecycle-collected StateFlow. Writes use viewModelScope.
- feature/Design.kt centralizes styling. Screens.kt and Practice.kt implement the destinations. Reader.kt uses stable LazyColumn keys and records settled viewport positions. Normal text, callouts, answers and tables share localized copies. Shared expressions render as plain text. Figure references and unknown formats carry explicit fallback messages.

For more chapters, load a compact catalog first, pass chapter and block IDs to destinations, scope queries per chapter and decode only the selected chapter. Keep edition mappings separate from translations. Introduce additional modules only when dependency boundaries or build costs justify them.
