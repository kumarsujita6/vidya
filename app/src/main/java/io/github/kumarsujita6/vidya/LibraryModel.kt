package io.github.kumarsujita6.vidya

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import io.github.kumarsujita6.vidya.data.*
import io.github.kumarsujita6.vidya.domain.Chapter
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

data class Shelf(
    val prefs: Options,
    val chapter: Chapter,
    val saved: List<Bookmark>,
    val recent: List<Position>,
    val last: Attempt?
)

class LibraryModel(app: Application) : AndroidViewModel(app) {
    private val store = Repository(app)
    private val db = store.ledger
    private val chapter = flow { emit(withContext(Dispatchers.IO) { store.loadChapter() }) }
    val shelf = combine(store.options, chapter, db.bookmarks(), db.recent(), db.latest(), ::Shelf)
        .stateIn(viewModelScope, SharingStarted.Eagerly, null)

    fun edit(change: (Options) -> Options) {
        viewModelScope.launch { store.change(change) }
    }
    fun toggle(id: String) {
        val state = shelf.value ?: return
        val existing = state.saved.firstOrNull { it.chapter == state.chapter.id && it.block == id }
        viewModelScope.launch {
            if (existing == null) db.add(Bookmark(state.chapter.id, id)) else db.remove(existing)
        }
    }
    fun remember(position: Position) {
        viewModelScope.launch { db.save(position) }
    }
    fun record(attempt: Attempt) {
        viewModelScope.launch { db.record(attempt) }
    }
}
