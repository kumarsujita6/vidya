package io.github.kumarsujita6.vidya.domain

import kotlinx.serialization.Serializable

const val RESUME_TARGET = "resume"
const val MAX_IMPORT_BYTES = 2 * 1024 * 1024

@Serializable
enum class SourceType {
    BUNDLED,
    IMPORTED
}

@Serializable
data class CatalogFile(
    val schemaVersion: Int,
    val chapters: List<CatalogAssetEntry>
)

@Serializable
data class CatalogAssetEntry(
    val id: String,
    val revision: Int,
    val asset: String,
    val title: Map<String, String>,
    val summary: Map<String, String> = emptyMap(),
    val grade: Int,
    val subject: String,
    val subjectId: String = stableSlug(subject),
    val book: String,
    val bookId: String = stableSlug(book),
    val edition: String = "demo-v1",
    val chapterNumber: Int = 1,
    val curricula: List<String>,
    val languages: List<String>,
    val blockCount: Int,
    val questionCount: Int,
    val isDemo: Boolean = true
) {
    fun toMetadata(): ChapterMetadata = ChapterMetadata(
        id = id,
        revision = revision,
        title = title,
        summary = summary,
        grade = grade,
        subject = subject,
        subjectId = subjectId,
        book = book,
        bookId = bookId,
        edition = edition,
        chapterNumber = chapterNumber,
        curricula = curricula,
        languages = languages,
        blockCount = blockCount,
        questionCount = questionCount,
        isDemo = isDemo,
        sourceType = SourceType.BUNDLED,
        location = asset
    )
}

@Serializable
data class ChapterMetadata(
    val id: String,
    val revision: Int,
    val title: Map<String, String>,
    val summary: Map<String, String> = emptyMap(),
    val grade: Int,
    val subject: String,
    val subjectId: String,
    val book: String,
    val bookId: String,
    val edition: String,
    val chapterNumber: Int,
    val curricula: List<String>,
    val languages: List<String>,
    val blockCount: Int,
    val questionCount: Int,
    val isDemo: Boolean,
    val sourceType: SourceType,
    val location: String
) {
    fun name(language: String): String = resolveLocalized(title, language)

    fun shortSummary(language: String): String =
        if (summary.isEmpty()) "" else resolveLocalized(summary, language)

    fun supportsLanguage(language: String): Boolean = when (language) {
        EN -> "en" in languages
        OR -> "or" in languages
        else -> "en" in languages && "or" in languages
    }

    fun matchesCurriculumAndGrade(board: String?, gradeFilter: Int?): Boolean {
        val boardOk = board.isNullOrBlank() || board in curricula
        val gradeOk = gradeFilter == null || gradeFilter <= 0 || grade == gradeFilter
        return boardOk && gradeOk
    }
}

data class BookMetadata(
    val id: String,
    val title: String,
    val subject: String,
    val subjectId: String,
    val grade: Int,
    val edition: String,
    val curricula: List<String>,
    val chapters: List<ChapterMetadata>
)

data class ChapterCatalogue(
    val entries: List<ChapterMetadata> = emptyList()
) {
    fun find(chapterId: String): ChapterMetadata? = entries.firstOrNull { it.id == chapterId }

    fun forSelection(
        board: String?,
        grade: Int?,
        subject: String? = null
    ): List<ChapterMetadata> = entries.filter { meta ->
        meta.matchesCurriculumAndGrade(board, grade) &&
            (subject.isNullOrBlank() || meta.subject == subject)
    }.sortedWith(compareBy({ it.grade }, { it.subject }, { it.book }, { it.chapterNumber }, { it.id }))

    fun books(
        board: String?,
        grade: Int?,
        subject: String? = null
    ): List<BookMetadata> = forSelection(board, grade, subject)
        .groupBy { it.bookId }
        .values
        .map { chapters ->
            val first = chapters.first()
            BookMetadata(
                id = first.bookId,
                title = first.book,
                subject = first.subject,
                subjectId = first.subjectId,
                grade = first.grade,
                edition = first.edition,
                curricula = first.curricula,
                chapters = chapters.sortedWith(compareBy({ it.chapterNumber }, { it.id }))
            )
        }
        .sortedWith(compareBy({ it.grade }, { it.subject }, { it.title }))

    fun subjectCounts(board: String?, grade: Int?): Map<String, Int> =
        forSelection(board, grade).groupingBy { it.subject }.eachCount()

    fun availableGrades(board: String?): List<Int> =
        entries.filter { it.matchesCurriculumAndGrade(board, null) }
            .map { it.grade }.distinct().sorted()

    fun practiceChapters(): List<ChapterMetadata> =
        entries.filter { it.questionCount > 0 }
            .sortedWith(compareBy({ it.grade }, { it.subject }, { it.id }))
}

data class SearchResult(
    val chapterId: String,
    val chapterTitle: String,
    val grade: Int,
    val subject: String,
    val book: String,
    val blockId: String,
    val blockType: String,
    val excerpt: String,
    val matchLanguage: String,
    val isTeacherOnly: Boolean
)

data class ImportValidationResult(
    val chapter: Chapter?,
    val warnings: List<String>,
    val error: String?
)

enum class ImportConflict {
    NONE,
    BUNDLED_PROTECTED,
    DUPLICATE_REVISION,
    LOWER_REVISION,
    HIGHER_REVISION
}

data class ImportPreview(
    val chapter: Chapter,
    val metadata: ChapterMetadata,
    val rawJson: String,
    val warnings: List<String>,
    val conflict: ImportConflict,
    val existingRevision: Int?
)

interface ContentSource {
    val sourceType: SourceType
    fun readRaw(location: String): String
}

interface ChapterLoader {
    suspend fun load(metadata: ChapterMetadata): Chapter
}

interface ContentRepository {
    suspend fun loadBundledCatalogue(): List<ChapterMetadata>
    suspend fun loadChapter(chapterId: String, catalogue: ChapterCatalogue): Chapter
    suspend fun search(
        query: String,
        catalogue: ChapterCatalogue,
        teacher: Boolean,
        preferredLanguage: String
    ): List<SearchResult>
}

fun stableSlug(value: String): String =
    value.lowercase().replace(Regex("[^a-z0-9]+"), "_").trim('_').ifEmpty { "item" }

fun classifyImportConflict(
    incoming: Chapter,
    catalogue: ChapterCatalogue
): Pair<ImportConflict, Int?> {
    val existing = catalogue.find(incoming.id) ?: return ImportConflict.NONE to null
    if (existing.sourceType == SourceType.BUNDLED) {
        return ImportConflict.BUNDLED_PROTECTED to existing.revision
    }
    return when {
        incoming.revision == existing.revision -> ImportConflict.DUPLICATE_REVISION to existing.revision
        incoming.revision < existing.revision -> ImportConflict.LOWER_REVISION to existing.revision
        else -> ImportConflict.HIGHER_REVISION to existing.revision
    }
}

fun chapterToImportedMetadata(chapter: Chapter, fileName: String): ChapterMetadata = ChapterMetadata(
    id = chapter.id,
    revision = chapter.revision,
    title = chapter.title,
    summary = emptyMap(),
    grade = chapter.grade,
    subject = chapter.subject,
    subjectId = stableSlug(chapter.subject),
    book = chapter.book,
    bookId = stableSlug(chapter.book),
    edition = "imported-r${chapter.revision}",
    chapterNumber = 1,
    curricula = chapter.curricula,
    languages = chapter.availableLanguages().sorted(),
    blockCount = chapter.blocks.size,
    questionCount = chapter.questions().size,
    isDemo = false,
    sourceType = SourceType.IMPORTED,
    location = fileName
)
