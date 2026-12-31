package io.github.kumarsujita6.vidya.feature

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.kumarsujita6.vidya.LibraryModel
import io.github.kumarsujita6.vidya.R
import io.github.kumarsujita6.vidya.Shelf
import io.github.kumarsujita6.vidya.domain.*
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Library(
    s: Shelf,
    model: LibraryModel,
    initialFocusSearch: Boolean,
    onSearchFocusConsumed: () -> Unit,
    openChapter: (chapterId: String, blockId: String) -> Unit,
    openPractice: (chapterId: String) -> Unit,
    onRequestImport: () -> Unit
) {
    val p = s.prefs
    val palette = MaterialTheme.vidya
    val scope = rememberCoroutineScope()
    val snackbarHost = remember { SnackbarHostState() }

    val selectedBoard = p.effectiveLibraryBoard()
    val selectedGrade = p.effectiveLibraryGrade()
    val selectedSubject = p.librarySubject

    var query by rememberSaveable { mutableStateOf("") }
    var searchResults by remember { mutableStateOf<List<SearchResult>>(emptyList()) }
    var isSearching by remember { mutableStateOf(false) }
    var showBoardClassSheet by rememberSaveable { mutableStateOf(false) }
    var deleteCandidate by remember { mutableStateOf<ChapterMetadata?>(null) }

    val focusRequester = remember { FocusRequester() }
    LaunchedEffect(initialFocusSearch) {
        if (initialFocusSearch) {
            focusRequester.requestFocus()
            onSearchFocusConsumed()
        }
    }

    LaunchedEffect(query, s.catalogue.entries, p.teacher, p.language) {
        val term = query.trim()
        if (term.isEmpty()) {
            searchResults = emptyList()
            isSearching = false
            return@LaunchedEffect
        }
        isSearching = true
        delay(180)
        searchResults = model.search(term)
        isSearching = false
    }

    val subjectCounts = remember(s.catalogue, selectedBoard, selectedGrade) {
        s.catalogue.subjectCounts(selectedBoard, selectedGrade)
    }
    val books = remember(s.catalogue, selectedBoard, selectedGrade, selectedSubject) {
        s.catalogue.books(selectedBoard, selectedGrade, selectedSubject.ifBlank { null })
    }
    val availableGrades = remember(s.catalogue, selectedBoard) {
        s.catalogue.availableGrades(selectedBoard)
    }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        snackbarHost = { SnackbarHost(snackbarHost) }
    ) { innerPadding ->
        Box(Modifier.padding(innerPadding).fillMaxSize()) {
            Page(topPadding = Style.lg, verticalSpacing = Style.lg) {
                // Header row: Title + Import action
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(Style.sm)
                ) {
                    Title("Library", Modifier.weight(1f))
                    OutlinedButton(
                        onClick = onRequestImport,
                        shape = Style.radiusMd,
                        contentPadding = PaddingValues(horizontal = Style.md, vertical = Style.xs),
                        modifier = Modifier.heightIn(min = 42.dp)
                    ) {
                        Icon(
                            painter = painterResource(R.drawable.ic_import),
                            contentDescription = null,
                            modifier = Modifier.size(18.dp)
                        )
                        Spacer(Modifier.width(6.dp))
                        Text("Import", style = MaterialTheme.typography.labelLarge)
                    }
                }

                // Compact selector row: Board · Class + Reading language indicator
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(Style.sm)
                ) {
                    Surface(
                        modifier = Modifier
                            .clip(Style.radiusMd)
                            .clickable { showBoardClassSheet = true },
                        shape = Style.radiusMd,
                        color = MaterialTheme.colorScheme.primaryContainer
                    ) {
                        Row(
                            modifier = Modifier
                                .heightIn(min = 44.dp)
                                .padding(horizontal = Style.md),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(Style.sm)
                        ) {
                            Text(
                                text = "$selectedBoard  ·  Class $selectedGrade",
                                style = MaterialTheme.typography.labelLarge,
                                color = MaterialTheme.colorScheme.onPrimaryContainer
                            )
                            Icon(
                                painter = painterResource(R.drawable.ic_chevron_right),
                                contentDescription = "Change curriculum or class",
                                modifier = Modifier.size(16.dp),
                                tint = MaterialTheme.colorScheme.onPrimaryContainer
                            )
                        }
                    }
                    Spacer(Modifier.weight(1f))
                    Text(
                        text = shortLanguageBadge(p.language),
                        style = MaterialTheme.typography.labelMedium.copy(
                            fontFamily = if (p.language == OR) OdiaSans else VidyaSans,
                            letterSpacing = 0.sp,
                            fontWeight = FontWeight.Bold
                        ),
                        color = MaterialTheme.colorScheme.secondary
                    )
                }

                // Catalogue Search
                OutlinedTextField(
                    value = query,
                    onValueChange = { query = it },
                    modifier = Modifier
                        .fillMaxWidth()
                        .focusRequester(focusRequester),
                    placeholder = { Text("Search titles, concepts, English or ଓଡ଼ିଆ") },
                    leadingIcon = { Icon(Icons.Default.Search, contentDescription = null) },
                    trailingIcon = {
                        if (query.isNotEmpty()) {
                            IconButton(onClick = { query = "" }) {
                                Icon(Icons.Default.Close, contentDescription = "Clear search")
                            }
                        }
                    },
                    singleLine = true,
                    shape = Style.radiusLg
                )

                if (query.isNotBlank()) {
                    // Search Results view
                    Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            Label(
                                if (isSearching) "Searching…"
                                else "${searchResults.size} result${if (searchResults.size == 1) "" else "s"}"
                            )
                        }
                        if (!isSearching && searchResults.isEmpty()) {
                            Panel(containerColor = MaterialTheme.colorScheme.surface) {
                                Text(
                                    "No matching passages found in available lessons.",
                                    style = MaterialTheme.typography.titleSmall
                                )
                                Text(
                                    "Try another English or Odia keyword, or clear the search bar.",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                            }
                        } else {
                            searchResults.forEach { hit ->
                                SearchResultCard(hit, p.language) {
                                    openChapter(hit.chapterId, hit.blockId)
                                }
                            }
                        }
                    }
                } else {
                    // Responsive Subject Grid
                    Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            Label("Subjects · Class $selectedGrade")
                            Spacer(Modifier.weight(1f))
                            if (selectedSubject.isNotBlank()) {
                                TextButton(onClick = { model.edit { it.copy(librarySubject = "") } }) {
                                    Text("Show all")
                                }
                            }
                        }
                        BoxWithConstraints(Modifier.fillMaxWidth()) {
                            val cols = if (maxWidth >= 560.dp) 3 else 2
                            Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
                                subjects.chunked(cols).forEach { row ->
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        horizontalArrangement = Arrangement.spacedBy(Style.sm)
                                    ) {
                                        row.forEach { subj ->
                                            val isSelected = selectedSubject == subj
                                            SubjectTile(
                                                subject = subj,
                                                count = subjectCounts[subj] ?: 0,
                                                isDark = palette.isDark,
                                                selected = isSelected,
                                                modifier = Modifier.weight(1f),
                                                onClick = {
                                                    model.edit {
                                                        it.copy(librarySubject = if (isSelected) "" else subj)
                                                    }
                                                }
                                            )
                                        }
                                        repeat(cols - row.size) { Spacer(Modifier.weight(1f)) }
                                    }
                                }
                            }
                        }
                    }

                    HorizontalDivider(color = palette.border)

                    // Books -> Chapters hierarchy
                    if (books.isEmpty()) {
                        Panel(containerColor = MaterialTheme.colorScheme.surface) {
                            Text(
                                text = if (selectedSubject.isNotBlank()) {
                                    "No $selectedSubject lessons yet for $selectedBoard Class $selectedGrade."
                                } else {
                                    "No lessons available yet for $selectedBoard Class $selectedGrade."
                                },
                                style = MaterialTheme.typography.titleMedium
                            )
                            Text(
                                text = "You can browse available classes or import a validated chapter JSON file.",
                                style = MaterialTheme.typography.bodyMedium,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                            Row(horizontalArrangement = Arrangement.spacedBy(Style.sm)) {
                                if (availableGrades.isNotEmpty() && selectedGrade !in availableGrades) {
                                    Button(
                                        onClick = {
                                            model.edit {
                                                it.copy(
                                                    libraryGrade = availableGrades.first(),
                                                    librarySubject = ""
                                                )
                                            }
                                        },
                                        shape = Style.radiusMd
                                    ) {
                                        Text("Show Class ${availableGrades.first()}")
                                    }
                                } else if (selectedSubject.isNotBlank()) {
                                    Button(
                                        onClick = { model.edit { it.copy(librarySubject = "") } },
                                        shape = Style.radiusMd
                                    ) {
                                        Text("All subjects")
                                    }
                                }
                                OutlinedButton(onClick = onRequestImport, shape = Style.radiusMd) {
                                    Text("Import JSON")
                                }
                            }
                        }
                    } else {
                        books.forEach { book ->
                            Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Column(Modifier.weight(1f)) {
                                        Label("${book.subject}  ·  ${book.edition}")
                                        Text(
                                            text = book.title,
                                            style = MaterialTheme.typography.titleLarge,
                                            color = MaterialTheme.colorScheme.onBackground
                                        )
                                    }
                                    MetaChip(
                                        text = "${book.chapters.size} ch",
                                        accent = MaterialTheme.colorScheme.onSurfaceVariant,
                                        container = MaterialTheme.colorScheme.surfaceVariant
                                    )
                                }
                                book.chapters.forEach { chapter ->
                                    val pos = s.positionFor(chapter.id)
                                    ChapterCard(
                                        meta = chapter,
                                        language = p.language,
                                        percent = pos?.percent,
                                        onOpen = { openChapter(chapter.id, RESUME_TARGET) },
                                        onPractice = { openPractice(chapter.id) },
                                        onDelete = if (chapter.sourceType == SourceType.IMPORTED) {
                                            { deleteCandidate = chapter }
                                        } else null
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    if (showBoardClassSheet) {
        ModalBottomSheet(
            onDismissRequest = { showBoardClassSheet = false },
            containerColor = MaterialTheme.colorScheme.surface
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = Style.xl)
                    .padding(bottom = Style.xxl),
                verticalArrangement = Arrangement.spacedBy(Style.lg)
            ) {
                Text("Select curriculum and class", style = MaterialTheme.typography.titleLarge)
                Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
                    Label("Curriculum")
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(Style.sm)) {
                        boards.forEach { board ->
                            FilterChip(
                                selected = selectedBoard == board,
                                onClick = { model.edit { it.copy(libraryBoard = board) } },
                                label = { Text(board) },
                                modifier = Modifier.weight(1f).heightIn(min = Style.minTouch)
                            )
                        }
                    }
                }
                Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
                    Label("Class")
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(Style.sm)) {
                        grades.forEach { g ->
                            val hasContent = s.catalogue.forSelection(selectedBoard, g).isNotEmpty()
                            FilterChip(
                                selected = selectedGrade == g,
                                onClick = {
                                    model.edit { it.copy(libraryGrade = g, librarySubject = "") }
                                    showBoardClassSheet = false
                                },
                                label = { Text(if (hasContent) "$g •" else "$g") },
                                modifier = Modifier.weight(1f).heightIn(min = Style.minTouch)
                            )
                        }
                    }
                    Text(
                        "• indicates classes with available lessons.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
        }
    }

    deleteCandidate?.let { target ->
        AlertDialog(
            onDismissRequest = { deleteCandidate = null },
            title = { Text("Remove imported chapter?") },
            text = { Text("Remove \"${target.name(p.language)}\" from this device? Your reading history for bundled lessons will not be affected.") },
            confirmButton = {
                TextButton(onClick = {
                    val toDelete = target
                    deleteCandidate = null
                    scope.launch {
                        val res = model.deleteImported(toDelete)
                        snackbarHost.showSnackbar(
                            if (res.isSuccess) "Imported chapter removed."
                            else (res.exceptionOrNull()?.message ?: "Could not remove chapter.")
                        )
                    }
                }) { Text("Remove", color = MaterialTheme.colorScheme.error) }
            },
            dismissButton = {
                TextButton(onClick = { deleteCandidate = null }) { Text("Cancel") }
            }
        )
    }
}

@Composable
private fun ChapterCard(
    meta: ChapterMetadata,
    language: String,
    percent: Int?,
    onOpen: () -> Unit,
    onPractice: () -> Unit,
    onDelete: (() -> Unit)?
) {
    val palette = MaterialTheme.vidya
    val (accent, container) = subjectAccent(meta.subject, palette.isDark)
    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .clip(Style.radiusLg)
            .clickable(onClick = onOpen),
        shape = Style.radiusLg,
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, palette.border)
    ) {
        Column(
            modifier = Modifier.padding(Style.lg),
            verticalArrangement = Arrangement.spacedBy(Style.sm + 2.dp)
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(Style.sm)
            ) {
                MetaChip(text = "Class ${meta.grade}", accent = accent, container = container)
                if (meta.isDemo) {
                    MetaChip(
                        text = "Demo",
                        accent = MaterialTheme.colorScheme.secondary,
                        container = MaterialTheme.colorScheme.secondaryContainer
                    )
                } else {
                    MetaChip(
                        text = "Imported · r${meta.revision}",
                        accent = MaterialTheme.colorScheme.primary,
                        container = MaterialTheme.colorScheme.primaryContainer
                    )
                }
                Spacer(Modifier.weight(1f))
                Text(
                    text = meta.languages.joinToString(" · ") { if (it == "en") "EN" else "ଓଡ଼ି" },
                    style = MaterialTheme.typography.labelSmall.copy(
                        fontFamily = OdiaSans,
                        letterSpacing = 0.sp
                    ),
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            Column(verticalArrangement = Arrangement.spacedBy(Style.xs)) {
                ScriptText(
                    text = meta.name(language),
                    fontSize = 18.sp,
                    isHeading = true,
                    lineSpacingMultiplier = 1.35f
                )
                val summary = meta.shortSummary(language)
                if (summary.isNotBlank()) {
                    ScriptText(
                        text = summary,
                        fontSize = 14.sp,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        lineSpacingMultiplier = 1.45f,
                        maxLines = 2
                    )
                }
            }
            if (!meta.supportsLanguage(language)) {
                Text(
                    text = "Fallback shown for missing language copy.",
                    style = MaterialTheme.typography.labelSmall,
                    color = palette.warning
                )
            }
            if (percent != null) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(Style.sm)
                ) {
                    LinearProgressIndicator(
                        progress = { (percent / 100f).coerceIn(0f, 1f) },
                        modifier = Modifier.weight(1f).height(5.dp).clip(RoundedCornerShape(4.dp)),
                        trackColor = palette.border.copy(alpha = 0.6f)
                    )
                    Text(
                        text = "$percent%",
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.primary
                    )
                }
            }
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(Style.sm)
            ) {
                Button(
                    onClick = onOpen,
                    shape = Style.radiusMd,
                    modifier = Modifier.heightIn(min = 44.dp)
                ) {
                    Text(if (percent != null && percent > 0) "Resume" else "Open lesson")
                }
                if (meta.questionCount > 0) {
                    OutlinedButton(
                        onClick = onPractice,
                        shape = Style.radiusMd,
                        modifier = Modifier.heightIn(min = 44.dp)
                    ) {
                        Text("Practice (${meta.questionCount})")
                    }
                }
                Spacer(Modifier.weight(1f))
                if (onDelete != null) {
                    IconButton(onClick = onDelete, modifier = Modifier.size(Style.minTouch)) {
                        Icon(
                            Icons.Default.Delete,
                            contentDescription = "Remove imported chapter",
                            tint = MaterialTheme.colorScheme.error
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun SearchResultCard(hit: SearchResult, language: String, onClick: () -> Unit) {
    val palette = MaterialTheme.vidya
    val (accent, container) = subjectAccent(hit.subject, palette.isDark)
    val label = educationalBlockLabel(hit.blockType, language)
    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .clip(Style.radiusMd)
            .clickable(onClick = onClick),
        shape = Style.radiusMd,
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, palette.border)
    ) {
        Column(
            modifier = Modifier.padding(Style.md),
            verticalArrangement = Arrangement.spacedBy(Style.xs + 2.dp)
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(Style.sm)
            ) {
                MetaChip(text = "${hit.subject} · ${hit.grade}", accent = accent, container = container)
                if (label.isNotEmpty()) {
                    Text(
                        text = label,
                        style = MaterialTheme.typography.labelSmall.copy(
                            fontFamily = if (containsOdia(label)) OdiaSans else VidyaSans,
                            letterSpacing = 0.sp
                        ),
                        color = MaterialTheme.colorScheme.secondary
                    )
                }
                Spacer(Modifier.weight(1f))
                Text(
                    text = if (hit.matchLanguage == "or") "ଓଡ଼ିଆ" else "EN",
                    style = MaterialTheme.typography.labelSmall.copy(
                        fontFamily = if (hit.matchLanguage == "or") OdiaSans else VidyaSans,
                        letterSpacing = 0.sp
                    ),
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            ScriptText(
                text = hit.chapterTitle,
                fontSize = 14.sp,
                weight = FontWeight.SemiBold,
                lineSpacingMultiplier = 1.3f,
                maxLines = 1
            )
            ScriptText(
                text = hit.excerpt,
                fontSize = 14.sp,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                lineSpacingMultiplier = 1.45f,
                maxLines = 3
            )
        }
    }
}
