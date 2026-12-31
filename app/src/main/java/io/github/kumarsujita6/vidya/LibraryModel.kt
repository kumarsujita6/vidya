package io.github.kumarsujita6.vidya

import android.app.Application
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import io.github.kumarsujita6.vidya.data.*
import io.github.kumarsujita6.vidya.domain.*
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch

data class BookmarkDetail(
    val excerpt: String,
    val blockType: String,
    val isTeacherOnly: Boolean
)

data class Shelf(
    val prefs: Options,
    val catalogue: ChapterCatalogue,
    val saved: List<Bookmark>,
    val recent: List<Position>,
    val attempts: List<Attempt>,
    val activeSectionTitles: Map<String, Map<String, String>> = emptyMap(),
    val bookmarkDetails: Map<String, BookmarkDetail> = emptyMap()
) {
    val last: Attempt? get() = attempts.firstOrNull()

    fun primaryPosition(): Position? = recent.firstOrNull { catalogue.find(it.chapter) != null }

    fun primaryChapterMeta(): ChapterMetadata? {
        val fromRecent = primaryPosition()?.let { catalogue.find(it.chapter) }
        if (fromRecent != null) return fromRecent
        val fromLast = prefs.lastChapterId.takeIf { it.isNotBlank() }?.let { catalogue.find(it) }
        if (fromLast != null) return fromLast
        return catalogue.forSelection(prefs.board, prefs.grade).firstOrNull()
            ?: catalogue.entries.firstOrNull()
    }

    fun visibleBookmarks(): List<Bookmark> = saved.filter { mark ->
        if (prefs.teacher) true
        else {
            if (mark.isTeacherOnly) return@filter false
            val key = "${mark.chapter}:${mark.block}"
            bookmarkDetails[key]?.isTeacherOnly != true
        }
    }

    fun attemptsFor(chapterId: String): List<Attempt> = attempts.filter { it.chapter == chapterId }

    fun positionFor(chapterId: String): Position? = recent.firstOrNull { it.chapter == chapterId }
}

class LibraryModel(app: Application) : AndroidViewModel(app) {
    private val store = Repository(app)
    private val db = store.ledger
    private val contentRepo = LocalContentRepository(app, db)

    private val bundledCatalogue = flow {
        emit(contentRepo.loadBundledCatalogue())
    }

    private val catalogueFlow = combine(bundledCatalogue, db.importedChapters()) { bundled, imported ->
        val bundledIds = bundled.map { it.id }.toSet()
        val merged = bundled + imported.filterNot { it.id in bundledIds }.map { it.toMetadata() }
        ChapterCatalogue(merged)
    }

    private data class BaseShelf(
        val prefs: Options,
        val catalogue: ChapterCatalogue,
        val saved: List<Bookmark>,
        val recent: List<Position>,
        val attempts: List<Attempt>
    )

    private val baseShelf = combine(
        store.options,
        catalogueFlow,
        db.bookmarks(),
        db.recent(),
        db.attempts(),
        ::BaseShelf
    )

    private val enrichedState = MutableStateFlow<Pair<Map<String, Map<String, String>>, Map<String, BookmarkDetail>>>(
        emptyMap<String, Map<String, String>>() to emptyMap()
    )

    val shelf: StateFlow<Shelf?> = combine(baseShelf, enrichedState) { base, enriched ->
        Shelf(
            prefs = base.prefs,
            catalogue = base.catalogue,
            saved = base.saved,
            recent = base.recent,
            attempts = base.attempts,
            activeSectionTitles = enriched.first,
            bookmarkDetails = enriched.second
        )
    }.stateIn(viewModelScope, SharingStarted.Eagerly, null)

    init {
        viewModelScope.launch {
            baseShelf.collect { base ->
                val sections = mutableMapOf<String, Map<String, String>>()
                val bookmarkInfo = mutableMapOf<String, BookmarkDetail>()
                val neededChapterIds = buildSet {
                    base.recent.take(5).forEach { add(it.chapter) }
                    base.saved.forEach { add(it.chapter) }
                }
                neededChapterIds.forEach { chapterId ->
                    val meta = base.catalogue.find(chapterId) ?: return@forEach
                    val chapter = runCatching { contentRepo.load(meta) }.getOrNull() ?: return@forEach
                    base.recent.firstOrNull { it.chapter == chapterId }?.let { pos ->
                        chapter.sectionFor(pos.block)?.let { heading ->
                            sections[chapterId] = heading.content.mapValues { it.value.text }
                        }
                    }
                    base.saved.filter { it.chapter == chapterId }.forEach { mark ->
                        val block = chapter.find(mark.block) ?: return@forEach
                        bookmarkInfo["${mark.chapter}:${mark.block}"] = BookmarkDetail(
                            excerpt = block.title(base.prefs.language),
                            blockType = block.type,
                            isTeacherOnly = block.type == "teacher_tip"
                        )
                    }
                }
                enrichedState.value = sections to bookmarkInfo
            }
        }
    }

    fun edit(change: (Options) -> Options) {
        viewModelScope.launch { store.change(change) }
    }

    suspend fun loadChapter(chapterId: String): Chapter? {
        val catalogue = shelf.value?.catalogue ?: return null
        return runCatching { contentRepo.loadChapter(chapterId, catalogue) }.getOrNull()
    }

    suspend fun search(query: String): List<SearchResult> {
        val state = shelf.value ?: return emptyList()
        return contentRepo.search(query, state.catalogue, state.prefs.teacher, state.prefs.language)
    }

    fun toggleBookmark(chapterId: String, blockId: String, isTeacherOnly: Boolean): Boolean {
        val state = shelf.value ?: return false
        val existing = state.saved.firstOrNull { it.chapter == chapterId && it.block == blockId }
        viewModelScope.launch {
            if (existing == null) {
                db.add(Bookmark(chapterId, blockId, System.currentTimeMillis(), isTeacherOnly))
            } else {
                db.remove(existing)
            }
        }
        return existing == null
    }

    fun removeBookmark(bookmark: Bookmark) {
        viewModelScope.launch { db.remove(bookmark) }
    }

    fun restoreBookmark(bookmark: Bookmark) {
        viewModelScope.launch { db.add(bookmark) }
    }

    fun remember(position: Position) {
        val updateLastChapter = shelf.value?.prefs?.lastChapterId != position.chapter
        viewModelScope.launch {
            db.save(position)
            if (updateLastChapter) {
                store.change { it.copy(lastChapterId = position.chapter) }
            }
        }
    }

    fun record(attempt: Attempt) {
        viewModelScope.launch { db.record(attempt) }
    }

    suspend fun previewImport(uri: Uri): Result<ImportPreview> {
        val catalogue = shelf.value?.catalogue ?: return Result.failure(IllegalStateException("Library not ready."))
        return contentRepo.previewImportFromUri(uri, catalogue)
    }

    suspend fun commitImport(preview: ImportPreview): Result<ChapterMetadata> =
        contentRepo.commitImport(preview)

    suspend fun deleteImported(metadata: ChapterMetadata): Result<Unit> =
        contentRepo.deleteImported(metadata)
}
