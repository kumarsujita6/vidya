package io.github.kumarsujita6.vidya

import io.github.kumarsujita6.vidya.domain.*
import java.io.File
import org.junit.Assert.*
import org.junit.Test

class ChapterTest {
    private val raw = File("src/main/assets/mixtures.json").readText()
    private val chapter = parseChapter(raw)
    private val definition = chapter.find("meaning")!!

    @Test fun parsesProductionAsset() {
        assertEquals("Introduction to Mixtures", chapter.name(EN))
        assertEquals(3, chapter.questions().size)
        assertTrue(chapter.blocks.count { it.type == "heading" } >= 3)
    }
    @Test fun bilingualOrder() {
        assertEquals(listOf(definition.title(EN), definition.title(OR)), definition.copies(BOTH).map { it.text })
        assertTrue(definition.title(OR).contains("ମିଶ୍ରଣ"))
    }
    @Test fun missingTranslationIsExplicit() {
        val partial = definition.copy(content = definition.content - "or")
        assertTrue(partial.title(OR).startsWith("[Fallback · English]"))
        assertEquals(1, partial.copies(BOTH).size)
    }
    @Test fun stableAfterModeChange() {
        assertFalse(chapter.visible(false).any { it.id == "predict" })
        assertTrue(chapter.visible(true).any { it.id == "predict" })
        assertSame(chapter.find("review"), chapter.visible(false).first { it.id == "review" })
    }
    @Test fun scores() {
        assertEquals(3, chapter.score(listOf(1, 0, 2)))
        assertEquals(1, chapter.score(listOf(1, 1, 1)))
        assertEquals(0, chapter.score(emptyList()))
    }
    @Test fun rejectsInvalidContent() {
        listOf(raw.replace("\"meaning\"", "\"tray\""), raw.replace("\"order\": 2,", "\"order\": 8,"),
            raw.replace("\"correct\": 1", "\"correct\": 9")).forEach { invalid ->
            assertThrows(IllegalArgumentException::class.java) { parseChapter(invalid) }
        }
    }
}
