package io.github.kumarsujita6.vidya

import io.github.kumarsujita6.vidya.data.Bookmark
import io.github.kumarsujita6.vidya.data.Options
import io.github.kumarsujita6.vidya.data.Position
import io.github.kumarsujita6.vidya.data.optionsJson
import io.github.kumarsujita6.vidya.domain.*
import io.github.kumarsujita6.vidya.feature.educationalBlockLabel
import kotlinx.serialization.json.Json
import org.junit.Assert.*
import org.junit.Test
import java.io.File

class CatalogAndReaderTest {
    private val catalogRaw = File("src/main/assets/catalog.json").readText()
    private val catalogFile = Json.decodeFromString<CatalogFile>(catalogRaw)
    private val catalogue = ChapterCatalogue(catalogFile.chapters.map { it.toMetadata() })
    private val mixtures = parseChapter(File("src/main/assets/mixtures.json").readText())
    private val factors = parseChapter(File("src/main/assets/factors_multiples.json").readText())

    @Test fun loadsMultipleChaptersFromCatalog() {
        assertEquals(2, catalogue.entries.size)
        assertNotNull(catalogue.find("mixtures"))
        assertNotNull(catalogue.find("factors_multiples"))
        assertEquals(2, catalogue.books("CBSE", 6).size)
        assertEquals(1, catalogue.subjectCounts("CBSE", 6)["Science"])
        assertEquals(1, catalogue.subjectCounts("Odisha", 6)["Mathematics"])
        assertEquals(0, catalogue.forSelection("CBSE", 9).size)
        assertEquals(listOf(6), catalogue.availableGrades("CBSE"))
        assertEquals(2, catalogue.practiceChapters().size)
    }

    @Test fun secondDemoChapterStructureAndTables() {
        assertEquals("Understanding Factors and Multiples", factors.name(EN))
        assertTrue(factors.name(OR).contains("ଗୁଣନୀୟକ"))
        assertEquals(3, factors.questions().size)
        val twoCol = factors.find("two_col_compare")!!
        val fiveCol = factors.find("five_col_table")!!
        assertEquals(2, twoCol.copies(EN).first().rows.first().size)
        assertEquals(5, fiveCol.copies(EN).first().rows.first().size)
        assertEquals(5, fiveCol.copies(OR).first().rows.first().size)
        assertEquals(3, factors.score(listOf(1, 0, 2)))
        assertEquals(2, factors.scoreByMap(mapOf("q_factor_18" to 1, "q_mult_5" to 0, "q_prime_7" to 0)))
    }

    @Test fun questionAnswerPairingIsSafe() {
        mixtures.questions().forEach { q ->
            val ans = mixtures.questionAnswer(q)
            assertNotNull(ans)
            assertEquals("answer", ans!!.type)
        }
        factors.questions().forEach { q ->
            val ans = factors.questionAnswer(q)
            assertNotNull(ans)
            assertEquals("answer", ans!!.type)
        }
    }

    @Test fun sectionLookupTracksReadingPosition() {
        assertEquals("start", mixtures.sectionFor("meaning")?.id)
        assertEquals("look", mixtures.sectionFor("compare")?.id)
        assertEquals("test", mixtures.sectionFor("recover")?.id)
        assertEquals("activity_heading", factors.sectionFor("pebble_conc")?.id)
    }

    @Test fun odiaLabelsDoNotLeakEnglish() {
        val types = listOf(
            "definition", "example", "activity", "observation", "conclusion",
            "important_concept", "common_mistake", "teacher_tip", "revision_point",
            "question", "answer", "table"
        )
        types.forEach { t ->
            val orLabel = educationalBlockLabel(t, OR)
            assertTrue("Expected Odia chars in $t -> $orLabel", orLabel.any { it in '\u0B00'..'\u0B7F' })
            assertFalse("Unexpected ASCII letters in $t -> $orLabel", orLabel.any { it in 'a'..'z' || it in 'A'..'Z' })
        }
        assertEquals("", educationalBlockLabel("heading", EN))
        assertEquals("", educationalBlockLabel("paragraph", EN))
        assertEquals("", educationalBlockLabel("heading", OR))
        assertEquals("", educationalBlockLabel("paragraph", OR))
    }

    @Test fun paragraphTranslationPeekWorksBothWays() {
        val meaning = mixtures.find("meaning")!!
        val peekOr = meaning.oppositeLanguage(EN)
        val peekEn = meaning.oppositeLanguage(OR)
        assertEquals("or", peekOr?.first)
        assertTrue(peekOr!!.second.text.contains("ମିଶ୍ରଣ"))
        assertEquals("en", peekEn?.first)
        assertTrue(peekEn!!.second.text.contains("mixture"))
        assertNull(meaning.oppositeLanguage(BOTH))
    }

    @Test fun searchRespectsLanguageAndTeacherVisibility() {
        val enHits = mixtures.search("homogeneous", teacher = false, preferredLanguage = EN)
        assertTrue(enHits.any { it.blockId == "contrast" })

        val orHits = factors.search("ଗୁଣନୀୟକ", teacher = false, preferredLanguage = OR)
        assertTrue(orHits.any { it.blockId == "factor_def" })

        // Teacher-only tip must never appear in student search
        val studentTipHits = mixtures.search("Cover the labels", teacher = false, preferredLanguage = EN)
        assertTrue(studentTipHits.isEmpty())
        val teacherTipHits = mixtures.search("Cover the labels", teacher = true, preferredLanguage = EN)
        assertEquals(listOf("predict"), teacherTipHits.map { it.blockId })
    }

    @Test fun chapterBookmarksAndProgressStayIsolated() {
        val shelf = Shelf(
            prefs = Options(ready = true, teacher = false),
            catalogue = catalogue,
            saved = listOf(
                Bookmark("mixtures", "meaning", 1L, isTeacherOnly = false),
                Bookmark("mixtures", "predict", 2L, isTeacherOnly = true),
                Bookmark("factors_multiples", "factor_def", 3L, isTeacherOnly = false)
            ),
            recent = listOf(
                Position("factors_multiples", "multiple_def", 40, 35, 200L),
                Position("mixtures", "compare", 12, 50, 100L)
            ),
            attempts = emptyList()
        )
        assertEquals(2, shelf.visibleBookmarks().size)
        assertFalse(shelf.visibleBookmarks().any { it.block == "predict" })
        assertEquals("factors_multiples", shelf.primaryChapterMeta()?.id)
        assertEquals(35, shelf.positionFor("factors_multiples")?.percent)
        assertEquals(50, shelf.positionFor("mixtures")?.percent)
    }

    @Test fun v1OptionsJsonDecodesWithoutDataLoss() {
        val v1Json = """{"ready":true,"teacher":true,"board":"Odisha","grade":8,"language":"ଓଡ଼ିଆ","theme":"Dark","size":20,"awake":true}"""
        val decoded = optionsJson.decodeFromString<Options>(v1Json)
        assertTrue(decoded.ready)
        assertTrue(decoded.teacher)
        assertEquals("Odisha", decoded.board)
        assertEquals(8, decoded.grade)
        assertEquals(OR, decoded.language)
        assertEquals("Dark", decoded.theme)
        assertEquals(20, decoded.size)
        assertTrue(decoded.awake)
        assertEquals(setOf(8), decoded.effectiveGrades())
        assertEquals(1.65f, decoded.lineSpacing, 0.001f)
    }

    @Test fun importValidationAndConflictsWork() {
        val validSingleLang = """
        {
          "schemaVersion": 1,
          "id": "custom_demo",
          "revision": 1,
          "title": { "en": "Custom Demo Lesson" },
          "grade": 7,
          "subject": "Science",
          "book": "Custom Book",
          "curricula": ["CBSE"],
          "blocks": [
            {
              "id": "intro",
              "type": "paragraph",
              "order": 1,
              "sourceRevision": 1,
              "translationStatus": "missing",
              "content": { "en": { "text": "Hello offline learner." } }
            }
          ]
        }
        """.trimIndent()
        val ok = parseChapterForImport(validSingleLang)
        assertNotNull(ok.chapter)
        assertNull(ok.error)
        assertTrue(ok.warnings.any { it.contains("Odia") })

        val oversized = parseChapterForImport("x".repeat(64), maxBytes = 32)
        assertNull(oversized.chapter)
        assertNotNull(oversized.error)

        val badResumeId = validSingleLang.replace("\"intro\"", "\"resume\"")
        assertNotNull(parseChapterForImport(badResumeId).error)

        val badSchema = validSingleLang.replace("\"schemaVersion\": 1", "\"schemaVersion\": 2")
        assertNotNull(parseChapterForImport(badSchema).error)

        // Bundled protection
        val (bundledConflict, bundledRev) = classifyImportConflict(mixtures, catalogue)
        assertEquals(ImportConflict.BUNDLED_PROTECTED, bundledConflict)
        assertEquals(1, bundledRev)

        // Duplicate / lower / higher imported revision
        val importedCat = ChapterCatalogue(
            listOf(chapterToImportedMetadata(ok.chapter!!.copy(revision = 2), "custom_demo.json"))
        )
        assertEquals(ImportConflict.LOWER_REVISION, classifyImportConflict(ok.chapter!!.copy(revision = 1), importedCat).first)
        assertEquals(ImportConflict.DUPLICATE_REVISION, classifyImportConflict(ok.chapter!!.copy(revision = 2), importedCat).first)
        assertEquals(ImportConflict.HIGHER_REVISION, classifyImportConflict(ok.chapter!!.copy(revision = 3), importedCat).first)
    }

    @Test fun translationFallbackRemainsExplicit() {
        val singleEn = mixtures.copy(title = mapOf("en" to "Only English"))
        assertTrue(singleEn.name(OR).startsWith("[Fallback · English]"))
    }

    @Test fun roomSchemaV2PreservesV1TablesAndAddsExpectedColumns() {
        val v1 = File("schemas/io.github.kumarsujita6.vidya.data.LibraryDb/1.json").readText()
        val v2 = File("schemas/io.github.kumarsujita6.vidya.data.LibraryDb/2.json").readText()
        assertTrue(v1.contains("\"version\": 1"))
        assertTrue(v2.contains("\"version\": 2"))
        // V1 tables and primary keys remain intact
        listOf("Bookmark", "Position", "Attempt").forEach { table ->
            assertTrue("Missing table $table in v1", v1.contains("\"tableName\": \"$table\""))
            assertTrue("Missing table $table in v2", v2.contains("\"tableName\": \"$table\""))
        }
        assertTrue(v2.contains("\"columnName\": \"isTeacherOnly\""))
        assertTrue(v2.contains("\"columnName\": \"timestamp\""))
        assertTrue(v2.contains("\"tableName\": \"ImportedChapter\""))
    }
}
