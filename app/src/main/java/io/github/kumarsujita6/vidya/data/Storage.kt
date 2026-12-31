package io.github.kumarsujita6.vidya.data

import android.content.Context
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import androidx.room.*
import io.github.kumarsujita6.vidya.domain.EN
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

@Entity(primaryKeys = ["chapter", "block"])
data class Bookmark(val chapter: String, val block: String, val created: Long = System.currentTimeMillis())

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
    @PrimaryKey(autoGenerate = true) val id: Long = 0
)

@Dao
interface Ledger {
    @Query("SELECT * FROM Bookmark ORDER BY created DESC")
    fun bookmarks(): Flow<List<Bookmark>>
    @Query("SELECT * FROM Position ORDER BY updated DESC")
    fun recent(): Flow<List<Position>>
    @Query("SELECT * FROM Attempt ORDER BY id DESC LIMIT 1")
    fun latest(): Flow<Attempt?>
    @Upsert suspend fun save(position: Position)
    @Upsert suspend fun add(bookmark: Bookmark)
    @Delete suspend fun remove(bookmark: Bookmark)
    @Insert suspend fun record(attempt: Attempt)
}

@Database(entities = [Bookmark::class, Position::class, Attempt::class], version = 1)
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
    val awake: Boolean = false
)

private val Context.preferences by preferencesDataStore("preferences")
private val key = stringPreferencesKey("options")

class Repository(private val context: Context) {
    val ledger = Room.databaseBuilder(context, LibraryDb::class.java, "library.db").build().ledger()
    val options = context.preferences.data.map { values ->
        values[key]?.let { Json.decodeFromString<Options>(it) } ?: Options()
    }
    suspend fun change(transform: (Options) -> Options) {
        context.preferences.edit { values ->
            val old = values[key]?.let { Json.decodeFromString<Options>(it) } ?: Options()
            values[key] = Json.encodeToString(transform(old))
        }
    }
    fun loadChapter() = context.assets.open("mixtures.json").bufferedReader().use {
        io.github.kumarsujita6.vidya.domain.parseChapter(it.readText())
    }
}
