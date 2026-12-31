package io.github.kumarsujita6.vidya

import io.github.kumarsujita6.vidya.domain.*
import java.io.File
import org.junit.Assert.*
import org.junit.Test

class StudioImportTest {
    @Test fun studioDraftPassesProductionImporter() {
        val raw = File("../studio/sand_and_salt.json").readText()
        val result = parseChapterForImport(raw)
        assertNull(result.error)
        assertTrue(result.warnings.isEmpty())
        val chapter = requireNotNull(result.chapter)
        validateChapterStructure(chapter, requireBothLanguages = true)
        assertEquals("sand_and_salt", chapter.id)
        assertEquals(3, chapter.questions().size)
        assertTrue(chapter.blocks.all { it.content.keys == setOf("en", "or") })
        assertTrue(chapter.blocks.any { it.type == "table" })
        assertTrue(chapter.questions().all { chapter.questionAnswer(it) != null })
    }
}
