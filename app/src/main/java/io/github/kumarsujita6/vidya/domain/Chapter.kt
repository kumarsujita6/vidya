package io.github.kumarsujita6.vidya.domain

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

const val EN = "English"
const val OR = "ଓଡ଼ିଆ"
const val BOTH = "Bilingual"
val languages = listOf(EN, OR, BOTH)

val validBlockTypes = setOf(
    "heading",
    "paragraph",
    "definition",
    "example",
    "important_concept",
    "table",
    "common_mistake",
    "activity",
    "observation",
    "conclusion",
    "teacher_tip",
    "revision_point",
    "question",
    "answer",
    "expression",
    "figure_reference"
)

private val validIdPattern = Regex("^[a-z][a-z0-9_]*$")
private val strictJson = Json { ignoreUnknownKeys = false }

@Serializable
data class Copy(
    val text: String,
    val choices: List<String> = emptyList(),
    val rows: List<List<String>> = emptyList()
)

@Serializable
data class Block(
    val id: String,
    val order: Int,
    val type: String,
    val content: Map<String, Copy>,
    val correct: Int? = null,
    val shared: String? = null,
    val translationStatus: String,
    val sourceRevision: Int
) {
    fun hasLanguage(code: String): Boolean = code in content

    fun copyFor(code: String): Copy? = content[code]

    fun oppositeLanguage(language: String): Pair<String, Copy>? = when (language) {
        EN -> content["or"]?.let { "or" to it }
        OR -> content["en"]?.let { "en" to it }
        else -> null
    }

    fun copies(language: String): List<Copy> {
        val codes = when (language) {
            EN -> listOf("en")
            OR -> listOf("or")
            else -> listOf("en", "or")
        }
        if (codes.all { it in content }) return codes.map(content::getValue)
        val (key, value) = content.entries.first()
        val actual = if (key == "en") EN else OR
        return listOf(value.copy(text = "[Fallback · $actual] ${value.text}"))
    }

    fun title(language: String): String = copies(language).joinToString("\n") { it.text }

    fun searchableText(languageCode: String): String {
        val copy = content[languageCode] ?: return ""
        return (listOf(copy.text) + copy.choices + copy.rows.flatten() + listOfNotNull(shared))
            .joinToString(" ")
    }
}

@Serializable
data class Chapter(
    val schemaVersion: Int,
    val id: String,
    val revision: Int,
    val title: Map<String, String>,
    val grade: Int,
    val subject: String,
    val book: String,
    val curricula: List<String>,
    val blocks: List<Block>
) {
    fun name(language: String): String = resolveLocalized(title, language)

    fun availableLanguages(): Set<String> = buildSet {
        if (title.containsKey("en") || blocks.any { "en" in it.content }) add("en")
        if (title.containsKey("or") || blocks.any { "or" in it.content }) add("or")
    }

    fun visible(teacher: Boolean): List<Block> =
        blocks.filter { teacher || it.type != "teacher_tip" }

    fun headings(teacher: Boolean): List<Block> =
        visible(teacher).filter { it.type == "heading" }

    fun sectionFor(blockId: String): Block? {
        val targetOrder = find(blockId)?.order ?: return headings(true).firstOrNull()
        return blocks.lastOrNull { it.type == "heading" && it.order <= targetOrder }
            ?: headings(true).firstOrNull()
    }

    fun questions(): List<Block> = blocks.filter { it.type == "question" }

    fun questionAnswer(question: Block): Block? {
        val idx = blocks.indexOfFirst { it.id == question.id }
        if (idx < 0) return null
        return blocks.getOrNull(idx + 1)?.takeIf { it.type == "answer" }
    }

    fun score(answers: List<Int>): Int =
        questions().zip(answers).count { (q, answer) -> q.correct == answer }

    fun scoreByMap(answers: Map<String, Int>): Int =
        questions().count { q -> answers[q.id] == q.correct }

    fun find(id: String): Block? = blocks.firstOrNull { it.id == id }

    fun isTeacherOnly(blockId: String): Boolean = find(blockId)?.type == "teacher_tip"

    fun search(query: String, teacher: Boolean, preferredLanguage: String): List<SearchResult> {
        val term = query.trim()
        if (term.isEmpty()) return emptyList()
        val langOrder = when (preferredLanguage) {
            OR -> listOf("or", "en")
            else -> listOf("en", "or")
        }
        val chapterTitleHit = title.entries.firstOrNull { (_, value) ->
            value.contains(term, ignoreCase = true)
        }
        val blockHits = visible(teacher).mapNotNull { block ->
            val matchedEntry = langOrder.firstNotNullOfOrNull { code ->
                val text = block.searchableText(code)
                if (text.contains(term, ignoreCase = true)) code to text else null
            } ?: return@mapNotNull null
            val snippet = buildExcerpt(matchedEntry.second, term, maxLen = 140)
            SearchResult(
                chapterId = id,
                chapterTitle = name(preferredLanguage),
                grade = grade,
                subject = subject,
                book = book,
                blockId = block.id,
                blockType = block.type,
                excerpt = snippet,
                matchLanguage = matchedEntry.first,
                isTeacherOnly = block.type == "teacher_tip"
            )
        }
        if (blockHits.isNotEmpty()) return blockHits
        if (chapterTitleHit != null || book.contains(term, ignoreCase = true) ||
            subject.contains(term, ignoreCase = true)
        ) {
            val firstBlock = visible(teacher).firstOrNull() ?: return emptyList()
            return listOf(
                SearchResult(
                    chapterId = id,
                    chapterTitle = name(preferredLanguage),
                    grade = grade,
                    subject = subject,
                    book = book,
                    blockId = firstBlock.id,
                    blockType = firstBlock.type,
                    excerpt = firstBlock.title(preferredLanguage).take(140),
                    matchLanguage = chapterTitleHit?.key ?: langOrder.first(),
                    isTeacherOnly = false
                )
            )
        }
        return emptyList()
    }
}

fun resolveLocalized(map: Map<String, String>, language: String): String {
    if (map.isEmpty()) return ""
    return when (language) {
        EN -> map["en"] ?: map.entries.first().let { "[Fallback · ${if (it.key == "or") OR else it.key}] ${it.value}" }
        OR -> map["or"] ?: map.entries.first().let { "[Fallback · ${if (it.key == "en") EN else it.key}] ${it.value}" }
        else -> {
            val parts = listOfNotNull(map["en"], map["or"])
            if (parts.isNotEmpty()) parts.joinToString("\n") else map.values.first()
        }
    }
}

private fun buildExcerpt(text: String, term: String, maxLen: Int): String {
    val clean = text.replace(Regex("\\s+"), " ").trim()
    if (clean.length <= maxLen) return clean
    val idx = clean.indexOf(term, ignoreCase = true).coerceAtLeast(0)
    val start = (idx - 32).coerceAtLeast(0)
    val end = (start + maxLen).coerceAtMost(clean.length)
    val prefix = if (start > 0) "…" else ""
    val suffix = if (end < clean.length) "…" else ""
    return prefix + clean.substring(start, end).trim() + suffix
}

fun parseChapter(raw: String): Chapter = strictJson.decodeFromString<Chapter>(raw).apply {
    validateChapterStructure(this, requireBothLanguages = false)
}

fun validateChapterStructure(chapter: Chapter, requireBothLanguages: Boolean = false) {
    require(chapter.schemaVersion == 1) { "Unsupported schema version: ${chapter.schemaVersion}. Expected 1." }
    require(chapter.id.isNotBlank() && chapter.id != RESUME_TARGET) { "Invalid or reserved chapter ID." }
    require(chapter.revision >= 1) { "Revision must be at least 1." }
    require(chapter.grade in 1..12) { "Class/grade must be between 1 and 12." }
    require(chapter.subject.isNotBlank()) { "Subject cannot be blank." }
    require(chapter.book.isNotBlank()) { "Book cannot be blank." }
    require(chapter.curricula.isNotEmpty() && chapter.curricula.all { it.isNotBlank() }) {
        "At least one curriculum is required."
    }
    require(chapter.blocks.isNotEmpty()) { "Chapter must contain at least one block." }
    if (requireBothLanguages) {
        require(listOf("en", "or").all { !chapter.title[it].isNullOrBlank() }) {
            "Both English and Odia titles are required."
        }
    } else {
        require(chapter.title.isNotEmpty() && chapter.title.all { (k, v) ->
            k in listOf("en", "or") && v.isNotBlank()
        }) { "Chapter title must have non-blank 'en' and/or 'or' entries." }
    }
    val seen = mutableSetOf(RESUME_TARGET)
    chapter.blocks.forEachIndexed { i, b ->
        require(b.id.isNotBlank() && validIdPattern.matches(b.id)) {
            "Block ID '${b.id}' must match lowercase letters, digits and underscores."
        }
        require(seen.add(b.id)) { "Duplicate or reserved block ID: ${b.id}" }
        require(b.order == i + 1) { "Block '${b.id}' has order ${b.order}, expected ${i + 1}." }
        require(b.type.isNotBlank()) { "Block '${b.id}' has blank type." }
        require(b.sourceRevision >= 1) { "Block '${b.id}' has invalid sourceRevision." }
        require(b.content.isNotEmpty() && b.content.all { (key, c) ->
            key in listOf("en", "or") && c.text.isNotBlank()
        }) { "Block '${b.id}' must contain non-blank content." }
        if (b.type == "question") {
            require(chapter.blocks.getOrNull(i + 1)?.type == "answer") {
                "Question '${b.id}' must be followed immediately by an answer block."
            }
            val size = b.content.values.first().choices.size
            require(size >= 2 && b.content.values.all { it.choices.size == size }) {
                "Question '${b.id}' must have at least 2 matching choices across languages."
            }
            require(b.correct in 0 until size) {
                "Question '${b.id}' has out-of-range correct choice index."
            }
        }
        if (b.type == "table") {
            b.content.forEach { (lang, copy) ->
                require(copy.rows.isNotEmpty() && copy.rows.map { it.size }.distinct().size == 1 &&
                    copy.rows.first().isNotEmpty()
                ) { "Table '${b.id}' ($lang) has inconsistent or empty rows." }
            }
        }
    }
}

fun parseChapterForImport(raw: String, maxBytes: Int = MAX_IMPORT_BYTES): ImportValidationResult {
    val byteLength = raw.encodeToByteArray().size
    if (byteLength > maxBytes) {
        return ImportValidationResult(
            chapter = null,
            warnings = emptyList(),
            error = "File exceeds the ${maxBytes / (1024 * 1024)} MB import limit."
        )
    }
    if (raw.isBlank()) {
        return ImportValidationResult(null, emptyList(), "The selected file is empty.")
    }
    return try {
        val chapter = strictJson.decodeFromString<Chapter>(raw)
        validateChapterStructure(chapter, requireBothLanguages = false)
        if (!validIdPattern.matches(chapter.id)) {
            return ImportValidationResult(
                null, emptyList(),
                "Chapter ID '${chapter.id}' must use lowercase letters, digits and underscores."
            )
        }
        val warnings = mutableListOf<String>()
        val langs = chapter.availableLanguages()
        if ("en" !in langs) warnings += "English copy is missing; Odia fallback will be shown."
        if ("or" !in langs) warnings += "Odia copy is missing; English fallback will be shown."
        val unknownTypes = chapter.blocks.map { it.type }.distinct().filterNot { it in validBlockTypes }
        if (unknownTypes.isNotEmpty()) {
            warnings += "Unrecognised block types will display as plain text: ${unknownTypes.joinToString()}."
        }
        val partialBlocks = chapter.blocks.count { it.content.size < langs.size }
        if (partialBlocks > 0) {
            warnings += "$partialBlocks block(s) do not have translations for all chapter languages."
        }
        ImportValidationResult(chapter, warnings, null)
    } catch (e: Exception) {
        ImportValidationResult(
            chapter = null,
            warnings = emptyList(),
            error = e.message?.take(240) ?: "Invalid chapter JSON."
        )
    }
}
