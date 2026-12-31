package io.github.kumarsujita6.vidya.domain

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

const val EN = "English"
const val OR = "ଓଡ଼ିଆ"
const val BOTH = "Bilingual"
val languages = listOf(EN, OR, BOTH)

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
    fun title(language: String) = copies(language).joinToString("\n") { it.text }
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
    fun name(language: String) = when (language) {
        EN -> title.getValue("en")
        OR -> title.getValue("or")
        else -> title.values.joinToString("\n")
    }
    fun visible(teacher: Boolean) = blocks.filter { teacher || it.type != "teacher_tip" }
    fun questions() = blocks.filter { it.type == "question" }
    fun score(answers: List<Int>) = questions().zip(answers).count { (q, answer) -> q.correct == answer }
    fun find(id: String) = blocks.firstOrNull { it.id == id }
}

fun parseChapter(raw: String): Chapter = Json.decodeFromString<Chapter>(raw).apply {
    require(schemaVersion == 1 && id.isNotBlank() && blocks.isNotEmpty())
    require(listOf("en", "or").all { !title[it].isNullOrBlank() })
    require(blocks.distinctBy { it.id }.size == blocks.size)
    blocks.forEachIndexed { i, b ->
        require(b.id.isNotBlank() && b.order == i + 1 && b.type.isNotBlank())
        require(b.content.isNotEmpty() && b.content.all { (key, c) ->
            key in listOf("en", "or") && c.text.isNotBlank()
        })
        if (b.type == "question") {
            require(blocks.getOrNull(i + 1)?.type == "answer")
            val size = b.content.values.first().choices.size
            require(size >= 2 && b.content.values.all { it.choices.size == size })
            require(b.correct in 0 until size)
        }
    }
}
