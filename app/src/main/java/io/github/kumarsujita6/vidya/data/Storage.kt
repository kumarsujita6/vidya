package io.github.kumarsujita6.vidya.data

import android.content.Context
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import androidx.room.*
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase
import io.github.kumarsujita6.vidya.domain.ChapterMetadata
import io.github.kumarsujita6.vidya.domain.EN
import io.github.kumarsujita6.vidya.domain.SourceType
import io.github.kumarsujita6.vidya.domain.stableSlug
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

@Entity(primaryKeys = ["chapter", "block"])
data class Bookmark(
    val chapter: String,
    val block: String,
    val created: Long = System.currentTimeMillis(),
    val isTeacherOnly: Boolean = false
)

@Entity
data class Position(
    @PrimaryKey val chapter: String,
    val block: String,
    val offset: Int,
    val percent: Int,
    val updated: Long = System.currentTimeMillis()
)

@Entity
data class Attempt(
    val chapter: String,
    val score: Int,
    val total: Int,
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val timestamp: Long = System.currentTimeMillis()
)

@Entity
data class ImportedChapter(
    @PrimaryKey val id: String,
    val revision: Int,
    val fileName: String,
    val importedAt: Long,
    val titleEn: String,
    val titleOr: String,
    val grade: Int,
    val subject: String,
    val book: String,
    val curricula: String,
    val languages: String,
    val blockCount: Int,
    val questionCount: Int,
    val isDemo: Boolean = false
) {
    fun toMetadata(): ChapterMetadata {
        val titles = buildMap {
            if (titleEn.isNotBlank()) put("en", titleEn)
            if (titleOr.isNotBlank()) put("or", titleOr)
        }
        val decodedCurricula = runCatching {
            Json.decodeFromString<List<String>>(curricula)
        }.getOrElse { listOf("CBSE", "Odisha") }
        val decodedLanguages = runCatching {
            Json.decodeFromString<List<String>>(languages)
        }.getOrElse { titles.keys.toList() }
        return ChapterMetadata(
            id = id,
            revision = revision,
            title = titles,
            summary = emptyMap(),
            grade = grade,
            subject = subject,
            subjectId = stableSlug(subject),
            book = book,
            bookId = stableSlug(book),
            edition = "imported-r$revision",
            chapterNumber = 1,
            curricula = decodedCurricula,
            languages = decodedLanguages,
            blockCount = blockCount,
            questionCount = questionCount,
            isDemo = isDemo,
            sourceType = SourceType.IMPORTED,
            location = fileName
        )
    }
}

val MIGRATION_1_2 = object : Migration(1, 2) {
    override fun migrate(db: SupportSQLiteDatabase) {
        db.execSQL("ALTER TABLE `Bookmark` ADD COLUMN `isTeacherOnly` INTEGER NOT NULL DEFAULT 0")
        db.execSQL("ALTER TABLE `Attempt` ADD COLUMN `timestamp` INTEGER NOT NULL DEFAULT 0")
        db.execSQL(
            "CREATE TABLE IF NOT EXISTS `ImportedChapter` (" +
                "`id` TEXT NOT NULL, " +
                "`revision` INTEGER NOT NULL, " +
                "`fileName` TEXT NOT NULL, " +
                "`importedAt` INTEGER NOT NULL, " +
                "`titleEn` TEXT NOT NULL, " +
                "`titleOr` TEXT NOT NULL, " +
                "`grade` INTEGER NOT NULL, " +
                "`subject` TEXT NOT NULL, " +
                "`book` TEXT NOT NULL, " +
                "`curricula` TEXT NOT NULL, " +
                "`languages` TEXT NOT NULL, " +
                "`blockCount` INTEGER NOT NULL, " +
                "`questionCount` INTEGER NOT NULL, " +
                "`isDemo` INTEGER NOT NULL, " +
                "PRIMARY KEY(`id`))"
        )
    }
}

@Dao
interface Ledger {
    @Query("SELECT * FROM Bookmark ORDER BY created DESC")
    fun bookmarks(): Flow<List<Bookmark>>

    @Query("SELECT * FROM Bookmark WHERE chapter = :chapter ORDER BY created DESC")
    fun bookmarksForChapter(chapter: String): Flow<List<Bookmark>>

    @Query("SELECT * FROM Position ORDER BY updated DESC")
    fun recent(): Flow<List<Position>>

    @Query("SELECT * FROM Attempt ORDER BY id DESC LIMIT 1")
    fun latest(): Flow<Attempt?>

    @Query("SELECT * FROM Attempt ORDER BY id DESC")
    fun attempts(): Flow<List<Attempt>>

    @Query("SELECT * FROM Attempt WHERE chapter = :chapter ORDER BY id DESC")
    fun attemptsForChapter(chapter: String): Flow<List<Attempt>>

    @Query("SELECT * FROM ImportedChapter ORDER BY importedAt DESC")
    fun importedChapters(): Flow<List<ImportedChapter>>

    @Upsert suspend fun save(position: Position)

    @Upsert suspend fun add(bookmark: Bookmark)

    @Delete suspend fun remove(bookmark: Bookmark)

    @Query("DELETE FROM Bookmark WHERE chapter = :chapter AND block = :block")
    suspend fun removeBookmark(chapter: String, block: String)

    @Insert suspend fun record(attempt: Attempt)

    @Upsert suspend fun upsertImported(entry: ImportedChapter)

    @Query("DELETE FROM ImportedChapter WHERE id = :id")
    suspend fun deleteImported(id: String)
}

@Database(
    entities = [Bookmark::class, Position::class, Attempt::class, ImportedChapter::class],
    version = 2,
    exportSchema = true
)
abstract class LibraryDb : RoomDatabase() {
    abstract fun ledger(): Ledger
}

@Serializable
data class Options(
    val ready: Boolean = false,
    val teacher: Boolean = false,
    val board: String = "CBSE",
    val grade: Int = 6,
    val language: String = EN,
    val theme: String = "System",
    val size: Int = 18,
    val awake: Boolean = false,
    val teacherGrades: Set<Int> = emptySet(),
    val lineSpacing: Float = 1.65f,
    val libraryBoard: String = "",
    val libraryGrade: Int = 0,
    val librarySubject: String = "",
    val lastChapterId: String = "",
    val hideTeacherNotes: Boolean = false,
    val reduceMotion: Boolean = false,
    val uiLocale: String = "System"
) {
    fun effectiveGrades(): Set<Int> =
        if (teacher && teacherGrades.isNotEmpty()) teacherGrades else setOf(grade)

    fun effectiveLibraryBoard(): String = libraryBoard.ifBlank { board }

    fun effectiveLibraryGrade(): Int = if (libraryGrade in 6..10) libraryGrade else grade
}

val optionsJson = Json {
    ignoreUnknownKeys = true
    coerceInputValues = true
}

private val Context.preferences by preferencesDataStore("preferences")
private val key = stringPreferencesKey("options")

class Repository(private val context: Context) {
    val ledger: Ledger = Room.databaseBuilder(context, LibraryDb::class.java, "library.db")
        .addMigrations(MIGRATION_1_2)
        .build()
        .ledger()

    val options: Flow<Options> = context.preferences.data.map { values ->
        values[key]?.let { optionsJson.decodeFromString<Options>(it) } ?: Options()
    }

    suspend fun change(transform: (Options) -> Options) {
        context.preferences.edit { values ->
            val old = values[key]?.let { optionsJson.decodeFromString<Options>(it) } ?: Options()
            values[key] = optionsJson.encodeToString(transform(old))
        }
    }
}
