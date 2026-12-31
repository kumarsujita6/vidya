package io.github.kumarsujita6.vidya.feature

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import androidx.activity.compose.BackHandler
import androidx.compose.animation.*
import androidx.compose.animation.core.tween
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.kumarsujita6.vidya.LibraryModel
import io.github.kumarsujita6.vidya.R
import io.github.kumarsujita6.vidya.Shelf
import io.github.kumarsujita6.vidya.data.Bookmark
import io.github.kumarsujita6.vidya.data.Options
import io.github.kumarsujita6.vidya.data.Position
import io.github.kumarsujita6.vidya.domain.*
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.launch

private sealed interface ReaderEntry {
    val key: String
    val primaryBlock: Block

    data class Single(val block: Block, val connectedToPrevious: Boolean) : ReaderEntry {
        override val key: String get() = block.id
        override val primaryBlock: Block get() = block
    }

    data class QuestionPair(val question: Block, val answer: Block) : ReaderEntry {
        override val key: String get() = question.id
        override val primaryBlock: Block get() = question
    }
}

private fun buildReaderEntries(blocks: List<Block>): List<ReaderEntry> {
    val out = mutableListOf<ReaderEntry>()
    var i = 0
    while (i < blocks.size) {
        val current = blocks[i]
        val next = blocks.getOrNull(i + 1)
        if (current.type == "question" && next?.type == "answer") {
            out += ReaderEntry.QuestionPair(current, next)
            i += 2
        } else {
            val prevType = blocks.getOrNull(i - 1)?.type
            val connected = current.type in setOf("observation", "conclusion") &&
                prevType in setOf("activity", "observation")
            out += ReaderEntry.Single(current, connected)
            i += 1
        }
    }
    return out
}

@Composable
fun Reader(
    s: Shelf,
    model: LibraryModel,
    chapterId: String,
    target: String,
    back: () -> Unit
) {
    val chapterState by produceState<Chapter?>(initialValue = null, chapterId) {
        value = model.loadChapter(chapterId)
    }
    val chapterMeta = s.catalogue.find(chapterId)
    val chapter = chapterState

    if (chapter == null) {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            if (chapterMeta == null) {
                Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(Style.md)) {
                    Text("Lesson not found", style = MaterialTheme.typography.titleLarge)
                    Button(onClick = back) { Text("Go back") }
                }
            } else {
                CircularProgressIndicator(color = MaterialTheme.colorScheme.primary)
            }
        }
        return
    }

    ReaderContent(s, model, chapter, chapterMeta, target, back)
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun ReaderContent(
    s: Shelf,
    model: LibraryModel,
    chapter: Chapter,
    meta: ChapterMetadata?,
    target: String,
    back: () -> Unit
) {
    val p = s.prefs
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val snackbarHostState = remember { SnackbarHostState() }
    val reduceMotion = rememberReduceMotion(p.reduceMotion)

    var teachMode by rememberSaveable(chapter.id) { mutableStateOf(false) }
    var hideNotesInTeach by rememberSaveable(chapter.id) { mutableStateOf(p.hideTeacherNotes) }
    var focusMode by rememberSaveable(chapter.id) { mutableStateOf(false) }
    var overflowOpen by remember { mutableStateOf(false) }
    var showContents by rememberSaveable { mutableStateOf(false) }
    var showAppearance by rememberSaveable { mutableStateOf(false) }
    var actionBlockId by rememberSaveable { mutableStateOf<String?>(null) }
    var selectedInlineBlockId by rememberSaveable(chapter.id) { mutableStateOf<String?>(null) }

    // Per-chapter answer reveal state (keyed by chapterId:answerId so it never leaks)
    var revealedAnswers by rememberSaveable(chapter.id) {
        mutableStateOf<Array<String>>(
            if (target != RESUME_TARGET && chapter.find(target)?.type == "answer") {
                arrayOf("${chapter.id}:$target")
            } else emptyArray()
        )
    }
    // Per-paragraph translation peek state
    var peekedTranslations by rememberSaveable(chapter.id) { mutableStateOf<Array<String>>(emptyArray()) }

    val effectiveTeacherNotesVisible = p.teacher && !(teachMode && hideNotesInTeach)
    val blocks = remember(chapter, effectiveTeacherNotesVisible) {
        chapter.visible(effectiveTeacherNotesVisible)
    }
    val entries = remember(blocks) { buildReaderEntries(blocks) }
    val headingPositions = remember(entries) {
        entries.mapIndexedNotNull { index, entry ->
            if (entry.primaryBlock.type == "heading") index to entry.primaryBlock else null
        }
    }

    val previous = s.positionFor(chapter.id)
    val anchorBlockId = when {
        target == RESUME_TARGET -> previous?.block.orEmpty()
        else -> target
    }
    val anchorBlock = chapter.find(anchorBlockId)
    val initialIndex = remember(chapter.id, target) {
        val idx = entries.indexOfFirst { entry ->
            when (entry) {
                is ReaderEntry.Single -> entry.block.id == anchorBlock?.id ||
                    entry.block.order >= (anchorBlock?.order ?: 1)
                is ReaderEntry.QuestionPair -> entry.question.id == anchorBlock?.id ||
                    entry.answer.id == anchorBlock?.id ||
                    entry.question.order >= (anchorBlock?.order ?: 1)
            }
        }
        idx.coerceAtLeast(0)
    }
    val initialOffset = if (target == RESUME_TARGET &&
        entries.getOrNull(initialIndex)?.primaryBlock?.id == previous?.block
    ) previous?.offset ?: 0 else 0

    val listState = rememberLazyListState(initialIndex, initialOffset)

    // Keep screen awake while reading if enabled or in Teach Mode; restore original on dispose
    val keepAwake = p.awake || teachMode
    val view = LocalView.current
    DisposableEffect(view, keepAwake) {
        val original = view.keepScreenOn
        view.keepScreenOn = keepAwake
        onDispose { view.keepScreenOn = original }
    }

    // Preserve reader's exact block anchor on language or font size change
    var lastStableBlockId by rememberSaveable(chapter.id) {
        mutableStateOf(entries.getOrNull(initialIndex)?.primaryBlock?.id ?: "")
    }
    val lastLayoutSignature = remember { mutableStateOf(Triple(p.language, p.size, effectiveTeacherNotesVisible)) }
    LaunchedEffect(p.language, p.size, effectiveTeacherNotesVisible) {
        val currentSig = Triple(p.language, p.size, effectiveTeacherNotesVisible)
        if (currentSig != lastLayoutSignature.value) {
            lastLayoutSignature.value = currentSig
            val targetIdx = entries.indexOfFirst {
                it.primaryBlock.id == lastStableBlockId ||
                    (it is ReaderEntry.QuestionPair && it.answer.id == lastStableBlockId)
            }
            if (targetIdx >= 0) {
                listState.scrollToItem(targetIdx)
            }
        }
    }

    val percent by remember(listState, entries) {
        derivedStateOf {
            if (entries.isEmpty()) 0
            else if (!listState.canScrollForward && listState.layoutInfo.totalItemsCount > 0) 100
            else ((listState.firstVisibleItemIndex * 100) / entries.size.coerceAtLeast(1)).coerceIn(0, 99)
        }
    }

    val currentSection by remember(listState, entries, headingPositions) {
        derivedStateOf {
            val idx = listState.firstVisibleItemIndex
            headingPositions.lastOrNull { it.first <= idx }?.second ?: headingPositions.firstOrNull()?.second
        }
    }

    // Persist reading position after scroll settles
    LaunchedEffect(listState, entries, chapter.id) {
        snapshotFlow {
            if (listState.isScrollInProgress || listState.layoutInfo.totalItemsCount == 0 || entries.isEmpty()) null
            else {
                val safeIndex = listState.firstVisibleItemIndex.coerceIn(0, entries.lastIndex)
                val blockId = entries[safeIndex].primaryBlock.id
                Triple(blockId, listState.firstVisibleItemScrollOffset, percent)
            }
        }.distinctUntilChanged().collect { point ->
            point?.let {
                lastStableBlockId = it.first
                model.remember(Position(chapter.id, it.first, it.second, it.third))
            }
        }
    }

    // System back restores controls if focus mode is hiding them
    BackHandler(enabled = focusMode) { focusMode = false }

    val effectiveReadingSize = if (teachMode) (p.size + 1).coerceAtMost(28) else p.size
    val chapterBookmarks = remember(s.saved, chapter.id) {
        s.saved.filter { it.chapter == chapter.id }.associateBy { it.block }
    }

    fun handleToggleBookmark(block: Block) {
        val existing = chapterBookmarks[block.id]
        val added = model.toggleBookmark(chapter.id, block.id, block.type == "teacher_tip")
        scope.launch {
            snackbarHostState.currentSnackbarData?.dismiss()
            if (added) {
                snackbarHostState.showSnackbar(contentPhrase(p.language, "Saved to bookmarks", "ସଂରକ୍ଷିତ ହେଲା"))
            } else {
                val result = snackbarHostState.showSnackbar(
                    message = contentPhrase(p.language, "Bookmark removed", "ସଂରକ୍ଷଣ ହଟାଗଲା"),
                    actionLabel = contentPhrase(p.language, "Undo", "ଫେରାନ୍ତୁ"),
                    duration = SnackbarDuration.Short
                )
                if (result == SnackbarResult.ActionPerformed && existing != null) {
                    model.restoreBookmark(existing)
                }
            }
        }
    }

    fun handleCopy(block: Block) {
        val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        clipboard.setPrimaryClip(ClipData.newPlainText(chapter.name(p.language), block.title(p.language)))
        scope.launch {
            snackbarHostState.currentSnackbarData?.dismiss()
            snackbarHostState.showSnackbar(contentPhrase(p.language, "Copied to clipboard", "କପି ହୋଇଗଲା"))
        }
    }

    fun handleTogglePeek(blockId: String) {
        peekedTranslations = if (blockId in peekedTranslations) {
            peekedTranslations.filterNot { it == blockId }.toTypedArray()
        } else {
            peekedTranslations + blockId
        }
    }

    val isScrolledPastHeader by remember(listState) {
        derivedStateOf { listState.firstVisibleItemIndex > 0 || listState.firstVisibleItemScrollOffset > 140 }
    }
    val toolbarTitle = if (isScrolledPastHeader && currentSection != null) {
        currentSection!!.title(p.language)
    } else chapter.name(p.language)

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        snackbarHost = { SnackbarHost(snackbarHostState) },
        topBar = {
            AnimatedVisibility(
                visible = !focusMode,
                enter = if (reduceMotion) EnterTransition.None else expandVertically(tween(Style.motion)) + fadeIn(tween(Style.motion)),
                exit = if (reduceMotion) ExitTransition.None else shrinkVertically(tween(Style.motion)) + fadeOut(tween(Style.motion))
            ) {
                Column(
                    Modifier
                        .fillMaxWidth()
                        .background(MaterialTheme.colorScheme.background)
                        .statusBarsPadding()
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(min = 56.dp)
                            .padding(horizontal = Style.xs),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        IconButton(onClick = back, modifier = Modifier.size(Style.minTouch)) {
                            Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back")
                        }
                        Column(
                            modifier = Modifier
                                .weight(1f)
                                .padding(horizontal = 4.dp)
                        ) {
                            ScriptText(
                                text = toolbarTitle,
                                fontSize = if (isScrolledPastHeader) 14.sp else 15.sp,
                                weight = FontWeight.SemiBold,
                                color = MaterialTheme.colorScheme.onBackground,
                                lineSpacingMultiplier = 1.25f,
                                maxLines = 1
                            )
                            if (teachMode) {
                                Text(
                                    text = contentPhrase(p.language, "Teach Mode · $percent%", "ଶିକ୍ଷଣ ମୋଡ୍ · $percent%"),
                                    style = MaterialTheme.typography.labelSmall.copy(
                                        fontFamily = if (p.language == OR) OdiaSans else VidyaSans,
                                        letterSpacing = 0.sp
                                    ),
                                    color = MaterialTheme.colorScheme.secondary,
                                    maxLines = 1
                                )
                            }
                        }
                        IconButton(
                            onClick = { showContents = true },
                            modifier = Modifier.size(Style.minTouch)
                        ) {
                            Icon(
                                painter = painterResource(R.drawable.ic_toc),
                                contentDescription = contentPhrase(p.language, "Contents", "ସୂଚୀପତ୍ର"),
                                modifier = Modifier.size(21.dp)
                            )
                        }
                        Surface(
                            modifier = Modifier
                                .padding(horizontal = 2.dp)
                                .clip(RoundedCornerShape(8.dp))
                                .clickable { model.edit { it.copy(language = nextLanguageMode(it.language)) } },
                            shape = RoundedCornerShape(8.dp),
                            color = MaterialTheme.colorScheme.primaryContainer
                        ) {
                            Box(
                                modifier = Modifier
                                    .heightIn(min = 34.dp)
                                    .padding(horizontal = 8.dp),
                                contentAlignment = Alignment.Center
                            ) {
                                Text(
                                    text = shortLanguageBadge(p.language),
                                    style = MaterialTheme.typography.labelMedium.copy(
                                        fontFamily = if (p.language == OR) OdiaSans else VidyaSans,
                                        letterSpacing = 0.sp,
                                        fontWeight = FontWeight.Bold
                                    ),
                                    color = MaterialTheme.colorScheme.onPrimaryContainer
                                )
                            }
                        }
                        IconButton(
                            onClick = { showAppearance = true },
                            modifier = Modifier.size(Style.minTouch)
                        ) {
                            Text(
                                text = "Aa",
                                fontFamily = FontFamily.Serif,
                                fontWeight = FontWeight.Bold,
                                fontSize = 16.sp,
                                color = MaterialTheme.colorScheme.onBackground
                            )
                        }
                        Box {
                            IconButton(
                                onClick = { overflowOpen = true },
                                modifier = Modifier.size(Style.minTouch)
                            ) {
                                Icon(Icons.Default.MoreVert, contentDescription = "More options")
                            }
                            DropdownMenu(
                                expanded = overflowOpen,
                                onDismissRequest = { overflowOpen = false }
                            ) {
                                if (p.teacher) {
                                    DropdownMenuItem(
                                        text = {
                                            Text(
                                                if (teachMode) contentPhrase(p.language, "Exit Teach Mode", "ଶିକ୍ଷଣ ମୋଡ୍ ବନ୍ଦ କରନ୍ତୁ")
                                                else contentPhrase(p.language, "Start Teach Mode", "ଶିକ୍ଷଣ ମୋଡ୍ ଆରମ୍ଭ କରନ୍ତୁ")
                                            )
                                        },
                                        leadingIcon = {
                                            Icon(
                                                painter = painterResource(R.drawable.ic_teach),
                                                contentDescription = null,
                                                modifier = Modifier.size(20.dp)
                                            )
                                        },
                                        onClick = {
                                            overflowOpen = false
                                            teachMode = !teachMode
                                        }
                                    )
                                }
                                DropdownMenuItem(
                                    text = { Text(contentPhrase(p.language, "Focus mode", "ଏକାଗ୍ର ମୋଡ୍")) },
                                    leadingIcon = {
                                        Icon(
                                            painter = painterResource(R.drawable.ic_visibility_off),
                                            contentDescription = null,
                                            modifier = Modifier.size(20.dp)
                                        )
                                    },
                                    onClick = {
                                        overflowOpen = false
                                        focusMode = true
                                    }
                                )
                                DropdownMenuItem(
                                    text = { Text(contentPhrase(p.language, "Reading appearance", "ପଠନ ରୂପରେଖା")) },
                                    leadingIcon = {
                                        Icon(
                                            painter = painterResource(R.drawable.ic_tune),
                                            contentDescription = null,
                                            modifier = Modifier.size(20.dp)
                                        )
                                    },
                                    onClick = {
                                        overflowOpen = false
                                        showAppearance = true
                                    }
                                )
                                DropdownMenuItem(
                                    text = {
                                        Text(
                                            if (p.awake) contentPhrase(p.language, "Allow screen sleep", "ସ୍କ୍ରିନ୍ ବନ୍ଦ ହେବାକୁ ଦିଅନ୍ତୁ")
                                            else contentPhrase(p.language, "Keep screen awake", "ସ୍କ୍ରିନ୍ ଖୋଲା ରଖନ୍ତୁ")
                                        )
                                    },
                                    leadingIcon = {
                                        Icon(
                                            painter = painterResource(R.drawable.ic_sun),
                                            contentDescription = null,
                                            modifier = Modifier.size(20.dp)
                                        )
                                    },
                                    onClick = {
                                        overflowOpen = false
                                        model.edit { it.copy(awake = !it.awake) }
                                    }
                                )
                            }
                        }
                    }
                    LinearProgressIndicator(
                        progress = { (percent / 100f).coerceIn(0f, 1f) },
                        modifier = Modifier.fillMaxWidth().height(3.dp),
                        trackColor = MaterialTheme.vidya.border.copy(alpha = 0.5f),
                        color = if (teachMode) MaterialTheme.colorScheme.secondary else MaterialTheme.colorScheme.primary
                    )
                }
            }
        },
        bottomBar = {
            if (teachMode && !focusMode) {
                TeachModeBar(
                    language = p.language,
                    notesHidden = hideNotesInTeach,
                    hasPrev = headingPositions.indexOfFirst { it.second.id == currentSection?.id } > 0,
                    hasNext = headingPositions.indexOfFirst { it.second.id == currentSection?.id }
                        .let { it >= 0 && it < headingPositions.lastIndex },
                    currentBookmarked = currentSection?.id?.let { it in chapterBookmarks } == true,
                    onPrev = {
                        val curIdx = headingPositions.indexOfFirst { it.second.id == currentSection?.id }
                        if (curIdx > 0) scope.launch {
                            listState.animateScrollToItem(headingPositions[curIdx - 1].first)
                        }
                    },
                    onNext = {
                        val curIdx = headingPositions.indexOfFirst { it.second.id == currentSection?.id }
                        if (curIdx >= 0 && curIdx < headingPositions.lastIndex) scope.launch {
                            listState.animateScrollToItem(headingPositions[curIdx + 1].first)
                        }
                    },
                    onToggleLanguage = {
                        model.edit { it.copy(language = nextLanguageMode(it.language)) }
                    },
                    onOpenContents = { showContents = true },
                    onToggleNotes = { hideNotesInTeach = !hideNotesInTeach },
                    onBookmarkSection = {
                        currentSection?.let { handleToggleBookmark(it) }
                    }
                )
            }
        }
    ) { padding ->
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .consumeWindowInsets(padding),
            contentAlignment = Alignment.TopCenter
        ) {
            BoxWithConstraints(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
                val horizontalGutter = if (maxWidth >= 600.dp) Style.xxxl else Style.xl
                val wideBilingual = maxWidth >= 660.dp && p.language == BOTH

                LazyColumn(
                    modifier = Modifier
                        .widthIn(max = if (wideBilingual) 880.dp else Style.maxReadingWidth)
                        .fillMaxSize(),
                    state = listState,
                    contentPadding = PaddingValues(
                        start = horizontalGutter,
                        end = horizontalGutter,
                        top = if (focusMode) Style.xxxl else Style.xl,
                        bottom = Style.xxxl + 24.dp
                    ),
                    verticalArrangement = Arrangement.spacedBy(Style.xs)
                ) {
                    itemsIndexed(entries, key = { _, item -> item.key }) { index, entry ->
                        Column {
                            if (index == 0) {
                                ChapterMasthead(
                                    chapter = chapter,
                                    meta = meta,
                                    language = p.language,
                                    showTip = !focusMode && s.saved.isEmpty()
                                )
                                Spacer(Modifier.height(Style.md))
                            }
                            when (entry) {
                                is ReaderEntry.Single -> {
                                    val b = entry.block
                                    val topSpace = when {
                                        index == 0 -> 0.dp
                                        b.type == "heading" -> Style.xxl
                                        entry.connectedToPrevious -> Style.xs
                                        b.type == "paragraph" -> Style.md
                                        else -> Style.md + 2.dp
                                    }
                                    if (topSpace > 0.dp) Spacer(Modifier.height(topSpace))
                                    SingleBlockView(
                                        block = b,
                                        language = p.language,
                                        fontSize = effectiveReadingSize,
                                        lineSpacing = p.lineSpacing,
                                        wideBilingual = wideBilingual,
                                        isFirstHeading = index == 0,
                                        connectedToActivity = entry.connectedToPrevious,
                                        isBookmarked = b.id in chapterBookmarks,
                                        isTranslationPeeked = b.id in peekedTranslations,
                                        inlineActionsVisible = selectedInlineBlockId == b.id && !focusMode,
                                        reduceMotion = reduceMotion,
                                        onTap = {
                                            selectedInlineBlockId = if (selectedInlineBlockId == b.id) null else b.id
                                        },
                                        onLongPress = { actionBlockId = b.id },
                                        onToggleBookmark = { handleToggleBookmark(b) },
                                        onTogglePeek = { handleTogglePeek(b.id) },
                                        onCopy = { handleCopy(b) }
                                    )
                                }
                                is ReaderEntry.QuestionPair -> {
                                    Spacer(Modifier.height(Style.lg))
                                    val ansKey = "${chapter.id}:${entry.answer.id}"
                                    val revealed = ansKey in revealedAnswers
                                    QuestionAnswerView(
                                        question = entry.question,
                                        answer = entry.answer,
                                        language = p.language,
                                        fontSize = effectiveReadingSize,
                                        lineSpacing = p.lineSpacing,
                                        wideBilingual = wideBilingual,
                                        isRevealed = revealed,
                                        isBookmarked = entry.question.id in chapterBookmarks || entry.answer.id in chapterBookmarks,
                                        isTranslationPeeked = entry.question.id in peekedTranslations,
                                        reduceMotion = reduceMotion,
                                        onToggleReveal = {
                                            revealedAnswers = if (revealed) {
                                                revealedAnswers.filterNot { it == ansKey }.toTypedArray()
                                            } else {
                                                revealedAnswers + ansKey
                                            }
                                        },
                                        onLongPress = { actionBlockId = entry.question.id },
                                        onTogglePeek = { handleTogglePeek(entry.question.id) }
                                    )
                                }
                            }
                        }
                    }
                }
            }

            // Accessible pill to restore hidden controls in Focus mode
            if (focusMode) {
                Surface(
                    modifier = Modifier
                        .align(Alignment.BottomCenter)
                        .navigationBarsPadding()
                        .padding(bottom = Style.lg)
                        .clip(RoundedCornerShape(24.dp))
                        .clickable { focusMode = false },
                    shape = RoundedCornerShape(24.dp),
                    color = MaterialTheme.colorScheme.inverseSurface,
                    shadowElevation = 2.dp
                ) {
                    Row(
                        modifier = Modifier
                            .heightIn(min = 44.dp)
                            .padding(horizontal = Style.lg),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(Style.sm)
                    ) {
                        Icon(
                            painter = painterResource(R.drawable.ic_visibility),
                            contentDescription = null,
                            modifier = Modifier.size(18.dp),
                            tint = MaterialTheme.colorScheme.inverseOnSurface
                        )
                        Text(
                            text = contentPhrase(p.language, "Show controls", "ନିୟନ୍ତ୍ରଣ ଦେଖାନ୍ତୁ"),
                            style = MaterialTheme.typography.labelLarge.copy(
                                fontFamily = if (p.language == OR) OdiaSans else VidyaSans,
                                letterSpacing = 0.sp
                            ),
                            color = MaterialTheme.colorScheme.inverseOnSurface
                        )
                    }
                }
            }
        }
    }

    if (showContents) {
        ContentsBottomSheet(
            chapter = chapter,
            headings = headingPositions,
            currentSectionId = currentSection?.id,
            percent = percent,
            language = p.language,
            onJump = { idx ->
                showContents = false
                scope.launch { listState.animateScrollToItem(idx) }
            },
            onDismiss = { showContents = false }
        )
    }

    if (showAppearance) {
        AppearanceBottomSheet(
            prefs = p,
            model = model,
            focus = focusMode,
            onToggleFocus = { focusMode = it },
            onDismiss = { showAppearance = false }
        )
    }

    actionBlockId?.let { id ->
        val block = chapter.find(id)
        if (block != null) {
            BlockActionsBottomSheet(
                block = block,
                chapterTitle = chapter.name(p.language),
                language = p.language,
                isBookmarked = block.id in chapterBookmarks,
                isTranslationRevealed = block.id in peekedTranslations,
                hasOppositeLanguage = block.oppositeLanguage(p.language) != null,
                onToggleBookmark = { handleToggleBookmark(block) },
                onCopy = { handleCopy(block) },
                onToggleTranslation = { handleTogglePeek(block.id) },
                onOpenOptions = { showAppearance = true },
                onDismiss = { actionBlockId = null }
            )
        }
    }
}

@Composable
private fun ChapterMasthead(
    chapter: Chapter,
    meta: ChapterMetadata?,
    language: String,
    showTip: Boolean
) {
    val palette = MaterialTheme.vidya
    val (accent, container) = subjectAccent(chapter.subject, palette.isDark)
    Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
        Row(
            horizontalArrangement = Arrangement.spacedBy(Style.sm),
            verticalAlignment = Alignment.CenterVertically
        ) {
            MetaChip(text = chapter.subject, accent = accent, container = container)
            MetaChip(
                text = formatClassBadge(chapter.grade, language),
                accent = MaterialTheme.colorScheme.onSurfaceVariant,
                container = MaterialTheme.colorScheme.surfaceVariant
            )
            if (meta?.isDemo != false) {
                MetaChip(
                    text = contentPhrase(language, "Demo", "ନମୁନା"),
                    accent = MaterialTheme.colorScheme.secondary,
                    container = MaterialTheme.colorScheme.secondaryContainer
                )
            }
        }
        ScriptText(
            text = chapter.name(language),
            fontSize = 27.sp,
            isHeading = true,
            lineSpacingMultiplier = 1.35f,
            color = MaterialTheme.colorScheme.onBackground
        )
        if (showTip) {
            Text(
                text = contentPhrase(
                    language,
                    "Tap or press-and-hold any passage to bookmark, copy, or peek translation.",
                    "ସଂରକ୍ଷଣ, କପି ବା ଅନୁବାଦ ଦେଖିବା ପାଇଁ ଯେକୌଣସି ଅନୁଚ୍ଛେଦକୁ ଛୁଅନ୍ତୁ ବା ଦବାଇ ରଖନ୍ତୁ।"
                ),
                style = MaterialTheme.typography.bodySmall.copy(
                    fontFamily = if (language == OR) OdiaSans else VidyaSans,
                    letterSpacing = 0.sp
                ),
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
        HorizontalDivider(color = palette.border)
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun SingleBlockView(
    block: Block,
    language: String,
    fontSize: Int,
    lineSpacing: Float,
    wideBilingual: Boolean,
    isFirstHeading: Boolean,
    connectedToActivity: Boolean,
    isBookmarked: Boolean,
    isTranslationPeeked: Boolean,
    inlineActionsVisible: Boolean,
    reduceMotion: Boolean,
    onTap: () -> Unit,
    onLongPress: () -> Unit,
    onToggleBookmark: () -> Unit,
    onTogglePeek: () -> Unit,
    onCopy: () -> Unit
) {
    val palette = MaterialTheme.vidya
    val interactiveModifier = Modifier
        .fillMaxWidth()
        .clip(Style.radiusSm)
        .combinedClickable(
            onClick = onTap,
            onLongClick = onLongPress,
            onLongClickLabel = "Passage actions"
        )
        .semantics {
            customActions = listOf(
                CustomAccessibilityAction("Passage actions") { onLongPress(); true },
                CustomAccessibilityAction(if (isBookmarked) "Remove bookmark" else "Bookmark passage") {
                    onToggleBookmark(); true
                }
            )
        }

    when (block.type) {
        "heading" -> {
            Column(interactiveModifier.padding(vertical = Style.xs)) {
                if (!isFirstHeading) {
                    Spacer(Modifier.height(Style.xs))
                }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.Top,
                    horizontalArrangement = Arrangement.spacedBy(Style.sm)
                ) {
                    Box(Modifier.weight(1f)) {
                        LocalizedBlockBody(
                            block = block,
                            language = language,
                            fontSize = (fontSize + 4).coerceAtLeast(21),
                            lineSpacing = 1.38f,
                            isHeading = true,
                            wideBilingual = wideBilingual
                        )
                    }
                    if (isBookmarked) {
                        BookmarkIndicator()
                    }
                }
                if (inlineActionsVisible) {
                    InlineActionStrip(block, language, isBookmarked, isTranslationPeeked, onToggleBookmark, onTogglePeek, onCopy)
                }
            }
        }
        "paragraph" -> {
            Column(interactiveModifier.padding(vertical = 2.dp)) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.Top) {
                    Box(Modifier.weight(1f)) {
                        LocalizedBlockBody(
                            block = block,
                            language = language,
                            fontSize = fontSize,
                            lineSpacing = lineSpacing,
                            isHeading = false,
                            wideBilingual = wideBilingual
                        )
                    }
                    if (isBookmarked) {
                        Spacer(Modifier.width(Style.xs))
                        BookmarkIndicator()
                    }
                }
                AnimatedVisibility(
                    visible = isTranslationPeeked && block.oppositeLanguage(language) != null,
                    enter = if (reduceMotion) EnterTransition.None else fadeIn(tween(Style.motion)) + expandVertically(),
                    exit = if (reduceMotion) ExitTransition.None else fadeOut(tween(Style.motion)) + shrinkVertically()
                ) {
                    OppositeLanguagePeek(block, language, fontSize, lineSpacing)
                }
                if (inlineActionsVisible) {
                    InlineActionStrip(block, language, isBookmarked, isTranslationPeeked, onToggleBookmark, onTogglePeek, onCopy)
                }
            }
        }
        "table" -> {
            Column(
                modifier = interactiveModifier
                    .padding(vertical = Style.xs),
                verticalArrangement = Arrangement.spacedBy(Style.sm)
            ) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Label(
                        value = educationalBlockLabel("table", language),
                        color = MaterialTheme.colorScheme.secondary
                    )
                    Spacer(Modifier.weight(1f))
                    if (isBookmarked) BookmarkIndicator()
                }
                block.copies(language).forEachIndexed { idx, copy ->
                    if (idx > 0) Spacer(Modifier.height(Style.sm))
                    val isOdiaCopy = when (language) {
                        OR -> true
                        BOTH -> idx == 1
                        else -> containsOdia(copy.text)
                    }
                    ResponsiveComparisonTable(
                        caption = copy.text,
                        rows = copy.rows,
                        fontSize = fontSize,
                        lineSpacing = lineSpacing,
                        language = language,
                        isOdia = isOdiaCopy
                    )
                }
                if (inlineActionsVisible) {
                    InlineActionStrip(block, language, isBookmarked, isTranslationPeeked, onToggleBookmark, onTogglePeek, onCopy)
                }
            }
        }
        "expression" -> {
            val callout = palette.definition
            CalloutFrame(
                accent = callout.accent,
                surface = callout.surface,
                label = educationalBlockLabel("expression", language),
                isBookmarked = isBookmarked,
                connectedToPrevious = false,
                modifier = interactiveModifier
            ) {
                Surface(
                    shape = Style.radiusSm,
                    color = MaterialTheme.colorScheme.surface,
                    border = BorderStroke(1.dp, palette.border),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text(
                        text = block.shared ?: "Expression unavailable",
                        modifier = Modifier
                            .horizontalScroll(rememberScrollState())
                            .padding(horizontal = Style.md, vertical = Style.sm + 2.dp),
                        fontFamily = FontFamily.Monospace,
                        fontSize = (fontSize - 1).coerceAtLeast(14).sp,
                        lineHeight = (fontSize * 1.45f).sp,
                        color = MaterialTheme.colorScheme.onSurface
                    )
                }
                LocalizedBlockBody(block, language, fontSize, lineSpacing, isHeading = false, wideBilingual = wideBilingual)
                AnimatedVisibility(visible = isTranslationPeeked && block.oppositeLanguage(language) != null) {
                    OppositeLanguagePeek(block, language, fontSize, lineSpacing)
                }
                if (inlineActionsVisible) {
                    InlineActionStrip(block, language, isBookmarked, isTranslationPeeked, onToggleBookmark, onTogglePeek, onCopy)
                }
            }
        }
        "figure_reference" -> {
            CalloutFrame(
                accent = palette.example.accent,
                surface = palette.example.surface,
                label = educationalBlockLabel("figure_reference", language),
                isBookmarked = isBookmarked,
                connectedToPrevious = false,
                modifier = interactiveModifier
            ) {
                Text(
                    text = contentPhrase(
                        language,
                        "Figure reference only — no illustration bundled.",
                        "କେବଳ ଚିତ୍ର ସୂଚନା — ଚିତ୍ର ସଂଲଗ୍ନ ନାହିଁ।"
                    ),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                LocalizedBlockBody(block, language, fontSize, lineSpacing, isHeading = false, wideBilingual = wideBilingual)
            }
        }
        else -> {
            val callout = when (block.type) {
                "definition" -> palette.definition
                "example" -> palette.example
                "activity" -> palette.activity
                "observation", "conclusion" -> palette.observation
                "important_concept" -> palette.important
                "common_mistake" -> palette.mistake
                "teacher_tip" -> palette.teacherTip
                "revision_point" -> palette.revision
                else -> palette.example
            }
            val label = educationalBlockLabel(block.type, language)
            CalloutFrame(
                accent = callout.accent,
                surface = callout.surface,
                label = if (block.type in validBlockTypes) label else contentPhrase(language, "Text preview", "ପାଠ୍ୟ"),
                isBookmarked = isBookmarked,
                connectedToPrevious = connectedToActivity,
                modifier = interactiveModifier
            ) {
                LocalizedBlockBody(
                    block = block,
                    language = language,
                    fontSize = fontSize,
                    lineSpacing = lineSpacing,
                    isHeading = false,
                    wideBilingual = wideBilingual
                )
                AnimatedVisibility(
                    visible = isTranslationPeeked && block.oppositeLanguage(language) != null,
                    enter = if (reduceMotion) EnterTransition.None else fadeIn(tween(Style.motion)) + expandVertically(),
                    exit = if (reduceMotion) ExitTransition.None else fadeOut(tween(Style.motion)) + shrinkVertically()
                ) {
                    OppositeLanguagePeek(block, language, fontSize, lineSpacing)
                }
                if (inlineActionsVisible) {
                    InlineActionStrip(block, language, isBookmarked, isTranslationPeeked, onToggleBookmark, onTogglePeek, onCopy)
                }
            }
        }
    }
}

@Composable
private fun CalloutFrame(
    accent: Color,
    surface: Color,
    label: String,
    isBookmarked: Boolean,
    connectedToPrevious: Boolean,
    modifier: Modifier = Modifier,
    content: @Composable ColumnScope.() -> Unit
) {
    Row(modifier = modifier.fillMaxWidth()) {
        if (connectedToPrevious) {
            Box(
                modifier = Modifier
                    .padding(start = Style.md, end = Style.sm)
                    .width(2.dp)
                    .defaultMinSize(minHeight = 40.dp)
                    .background(accent.copy(alpha = 0.45f))
            )
        }
        Surface(
            modifier = Modifier
                .weight(1f)
                .clip(Style.radiusMd),
            shape = Style.radiusMd,
            color = surface
        ) {
            Row(Modifier.height(IntrinsicSize.Min)) {
                Box(
                    Modifier
                        .width(3.5.dp)
                        .fillMaxHeight()
                        .background(accent)
                )
                Column(
                    modifier = Modifier
                        .weight(1f)
                        .padding(horizontal = Style.md + 2.dp, vertical = Style.md),
                    verticalArrangement = Arrangement.spacedBy(Style.sm)
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = label,
                            style = MaterialTheme.typography.labelMedium.copy(
                                fontFamily = if (containsOdia(label)) OdiaSans else VidyaSans,
                                fontWeight = FontWeight.Bold,
                                letterSpacing = if (containsOdia(label)) 0.sp else 0.4.sp
                            ),
                            color = accent,
                            modifier = Modifier.weight(1f)
                        )
                        if (isBookmarked) BookmarkIndicator()
                    }
                    content()
                }
            }
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun QuestionAnswerView(
    question: Block,
    answer: Block,
    language: String,
    fontSize: Int,
    lineSpacing: Float,
    wideBilingual: Boolean,
    isRevealed: Boolean,
    isBookmarked: Boolean,
    isTranslationPeeked: Boolean,
    reduceMotion: Boolean,
    onToggleReveal: () -> Unit,
    onLongPress: () -> Unit,
    onTogglePeek: () -> Unit
) {
    val palette = MaterialTheme.vidya
    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .clip(Style.radiusLg)
            .combinedClickable(onClick = {}, onLongClick = onLongPress),
        shape = Style.radiusLg,
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, palette.border)
    ) {
        Column(
            modifier = Modifier.padding(Style.lg),
            verticalArrangement = Arrangement.spacedBy(Style.sm + 2.dp)
        ) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Label(
                    value = educationalBlockLabel("question", language),
                    color = MaterialTheme.colorScheme.primary
                )
                Spacer(Modifier.weight(1f))
                if (question.oppositeLanguage(language) != null) {
                    TextButton(
                        onClick = onTogglePeek,
                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 2.dp),
                        modifier = Modifier.heightIn(min = 32.dp)
                    ) {
                        Text(
                            text = if (isTranslationPeeked) {
                                if (language == EN) "ଓଡ଼ିଆ ▴" else "EN ▴"
                            } else {
                                if (language == EN) "ଓଡ଼ିଆ ▾" else "EN ▾"
                            },
                            style = MaterialTheme.typography.labelSmall.copy(
                                fontFamily = if (language == EN) OdiaSans else VidyaSans,
                                letterSpacing = 0.sp
                            )
                        )
                    }
                }
                if (isBookmarked) BookmarkIndicator()
            }

            LocalizedBlockBody(
                block = question,
                language = language,
                fontSize = fontSize,
                lineSpacing = lineSpacing,
                isHeading = false,
                wideBilingual = wideBilingual,
                showChoices = true,
                weight = FontWeight.SemiBold
            )

            AnimatedVisibility(visible = isTranslationPeeked && question.oppositeLanguage(language) != null) {
                OppositeLanguagePeek(question, language, fontSize, lineSpacing)
            }

            OutlinedButton(
                onClick = onToggleReveal,
                shape = Style.radiusMd,
                modifier = Modifier.heightIn(min = 44.dp),
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.5f))
            ) {
                Icon(
                    painter = painterResource(
                        if (isRevealed) R.drawable.ic_visibility_off else R.drawable.ic_visibility
                    ),
                    contentDescription = null,
                    modifier = Modifier.size(18.dp)
                )
                Spacer(Modifier.width(Style.sm))
                Text(
                    text = if (isRevealed) {
                        contentPhrase(language, "Hide answer", "ଉତ୍ତର ଲୁଚାନ୍ତୁ")
                    } else {
                        contentPhrase(language, "Reveal answer", "ଉତ୍ତର ଦେଖନ୍ତୁ")
                    },
                    style = MaterialTheme.typography.labelLarge.copy(
                        fontFamily = if (language == OR) OdiaSans else VidyaSans,
                        letterSpacing = 0.sp
                    )
                )
            }

            AnimatedVisibility(
                visible = isRevealed,
                enter = if (reduceMotion) EnterTransition.None else fadeIn(tween(Style.motion)) + expandVertically(tween(Style.motion)),
                exit = if (reduceMotion) ExitTransition.None else fadeOut(tween(Style.motion)) + shrinkVertically(tween(Style.motion))
            ) {
                Surface(
                    shape = Style.radiusMd,
                    color = palette.successSurface,
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Row(Modifier.height(IntrinsicSize.Min)) {
                        Box(
                            Modifier
                                .width(3.dp)
                                .fillMaxHeight()
                                .background(palette.success)
                        )
                        Column(
                            modifier = Modifier.padding(Style.md),
                            verticalArrangement = Arrangement.spacedBy(Style.xs)
                        ) {
                            LocalizedBlockBody(
                                block = answer,
                                language = language,
                                fontSize = fontSize,
                                lineSpacing = lineSpacing,
                                isHeading = false,
                                wideBilingual = wideBilingual
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun LocalizedBlockBody(
    block: Block,
    language: String,
    fontSize: Int,
    lineSpacing: Float,
    isHeading: Boolean,
    wideBilingual: Boolean,
    showChoices: Boolean = true,
    weight: FontWeight = if (isHeading) FontWeight.Bold else FontWeight.Normal
) {
    val copies = block.copies(language)
    val palette = MaterialTheme.vidya
    if (language == BOTH && copies.size == 2 && wideBilingual) {
        Row(
            modifier = Modifier.fillMaxWidth().height(IntrinsicSize.Min),
            horizontalArrangement = Arrangement.spacedBy(Style.lg)
        ) {
            CopyColumn(copies[0], isOdia = false, fontSize, lineSpacing, isHeading, showChoices, weight, Modifier.weight(1f))
            VerticalDivider(color = palette.border)
            CopyColumn(copies[1], isOdia = true, fontSize, lineSpacing, isHeading, showChoices, weight, Modifier.weight(1f))
        }
    } else {
        Column(verticalArrangement = Arrangement.spacedBy(if (copies.size > 1) Style.sm + 2.dp else 0.dp)) {
            copies.forEachIndexed { idx, copy ->
                val isOdia = when (language) {
                    OR -> true
                    BOTH -> idx == 1 || containsOdia(copy.text)
                    else -> containsOdia(copy.text)
                }
                if (idx > 0) {
                    HorizontalDivider(
                        color = palette.border.copy(alpha = 0.65f),
                        modifier = Modifier.padding(vertical = 2.dp)
                    )
                }
                CopyColumn(copy, isOdia, fontSize, lineSpacing, isHeading, showChoices, weight, Modifier.fillMaxWidth())
            }
        }
    }
}

@Composable
private fun CopyColumn(
    copy: Copy,
    isOdia: Boolean,
    fontSize: Int,
    lineSpacing: Float,
    isHeading: Boolean,
    showChoices: Boolean,
    weight: FontWeight,
    modifier: Modifier = Modifier
) {
    Column(modifier = modifier, verticalArrangement = Arrangement.spacedBy(Style.xs + 2.dp)) {
        Text(
            text = copy.text,
            style = readingTextStyle(
                sizeSp = fontSize.toFloat(),
                lineSpacingMultiplier = lineSpacing,
                isOdia = isOdia,
                isHeading = isHeading,
                weight = weight,
                color = MaterialTheme.colorScheme.onSurface
            )
        )
        if (showChoices && copy.choices.isNotEmpty()) {
            Spacer(Modifier.height(2.dp))
            copy.choices.forEachIndexed { idx, choice ->
                val letter = ('A' + idx).toString()
                Row(
                    verticalAlignment = Alignment.Top,
                    horizontalArrangement = Arrangement.spacedBy(Style.sm),
                    modifier = Modifier.padding(start = Style.xs)
                ) {
                    Text(
                        text = "$letter.",
                        style = readingTextStyle(
                            sizeSp = (fontSize - 1).coerceAtLeast(14).toFloat(),
                            lineSpacingMultiplier = 1.45f,
                            isOdia = false,
                            weight = FontWeight.SemiBold,
                            color = MaterialTheme.colorScheme.secondary
                        )
                    )
                    Text(
                        text = choice,
                        style = readingTextStyle(
                            sizeSp = (fontSize - 1).coerceAtLeast(14).toFloat(),
                            lineSpacingMultiplier = if (isOdia) 1.65f else 1.45f,
                            isOdia = isOdia || containsOdia(choice),
                            color = MaterialTheme.colorScheme.onSurface
                        )
                    )
                }
            }
        }
    }
}

@Composable
private fun OppositeLanguagePeek(
    block: Block,
    language: String,
    fontSize: Int,
    lineSpacing: Float
) {
    val opposite = block.oppositeLanguage(language) ?: return
    val isOdia = opposite.first == "or"
    Surface(
        shape = Style.radiusSm,
        color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.65f),
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = Style.xs + 2.dp)
    ) {
        Column(
            modifier = Modifier.padding(horizontal = Style.md, vertical = Style.sm),
            verticalArrangement = Arrangement.spacedBy(2.dp)
        ) {
            Text(
                text = if (isOdia) "ଓଡ଼ିଆ" else "English",
                style = MaterialTheme.typography.labelSmall.copy(
                    fontFamily = if (isOdia) OdiaSans else VidyaSans,
                    letterSpacing = 0.sp,
                    fontWeight = FontWeight.SemiBold
                ),
                color = MaterialTheme.colorScheme.secondary
            )
            Text(
                text = opposite.second.text,
                style = readingTextStyle(
                    sizeSp = (fontSize - 1).coerceAtLeast(14).toFloat(),
                    lineSpacingMultiplier = if (isOdia) 1.75f else lineSpacing,
                    isOdia = isOdia,
                    color = MaterialTheme.colorScheme.onSurface
                )
            )
        }
    }
}

@Composable
private fun InlineActionStrip(
    block: Block,
    language: String,
    isBookmarked: Boolean,
    isTranslationPeeked: Boolean,
    onToggleBookmark: () -> Unit,
    onTogglePeek: () -> Unit,
    onCopy: () -> Unit
) {
    Row(
        modifier = Modifier
            .padding(top = Style.xs)
            .fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(Style.xs),
        verticalAlignment = Alignment.CenterVertically
    ) {
        AssistChip(
            onClick = onToggleBookmark,
            label = {
                Text(
                    if (isBookmarked) contentPhrase(language, "Saved", "ସଂରକ୍ଷିତ")
                    else contentPhrase(language, "Save", "ସଂରକ୍ଷଣ"),
                    style = MaterialTheme.typography.labelSmall.copy(
                        fontFamily = if (language == OR) OdiaSans else VidyaSans,
                        letterSpacing = 0.sp
                    )
                )
            },
            leadingIcon = {
                Icon(
                    painter = painterResource(
                        if (isBookmarked) R.drawable.ic_bookmark_filled else R.drawable.ic_bookmark
                    ),
                    contentDescription = null,
                    modifier = Modifier.size(16.dp)
                )
            }
        )
        if (block.oppositeLanguage(language) != null) {
            AssistChip(
                onClick = onTogglePeek,
                label = {
                    Text(
                        if (language == EN) "ଓଡ଼ିଆ" else "EN",
                        style = MaterialTheme.typography.labelSmall.copy(
                            fontFamily = if (language == EN) OdiaSans else VidyaSans,
                            letterSpacing = 0.sp
                        )
                    )
                },
                leadingIcon = {
                    Icon(
                        painter = painterResource(R.drawable.ic_translate),
                        contentDescription = null,
                        modifier = Modifier.size(16.dp)
                    )
                }
            )
        }
        AssistChip(
            onClick = onCopy,
            label = {
                Text(
                    contentPhrase(language, "Copy", "କପି"),
                    style = MaterialTheme.typography.labelSmall.copy(
                        fontFamily = if (language == OR) OdiaSans else VidyaSans,
                        letterSpacing = 0.sp
                    )
                )
            },
            leadingIcon = {
                Icon(
                    painter = painterResource(R.drawable.ic_copy),
                    contentDescription = null,
                    modifier = Modifier.size(16.dp)
                )
            }
        )
    }
}

@Composable
private fun BookmarkIndicator() {
    Icon(
        painter = painterResource(R.drawable.ic_bookmark_filled),
        contentDescription = "Bookmarked",
        modifier = Modifier.size(16.dp),
        tint = MaterialTheme.colorScheme.primary
    )
}

@Composable
private fun TeachModeBar(
    language: String,
    notesHidden: Boolean,
    hasPrev: Boolean,
    hasNext: Boolean,
    currentBookmarked: Boolean,
    onPrev: () -> Unit,
    onNext: () -> Unit,
    onToggleLanguage: () -> Unit,
    onOpenContents: () -> Unit,
    onToggleNotes: () -> Unit,
    onBookmarkSection: () -> Unit
) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        tonalElevation = 0.dp,
        border = BorderStroke(1.dp, MaterialTheme.vidya.border),
        modifier = Modifier.fillMaxWidth()
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .navigationBarsPadding()
                .heightIn(min = 56.dp)
                .padding(horizontal = Style.sm, vertical = Style.xs),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            IconButton(onClick = onPrev, enabled = hasPrev, modifier = Modifier.size(Style.minTouch)) {
                Icon(
                    painter = painterResource(R.drawable.ic_chevron_left),
                    contentDescription = contentPhrase(language, "Previous section", "ପୂର୍ବ ବିଭାଗ")
                )
            }
            TextButton(onClick = onToggleLanguage, modifier = Modifier.heightIn(min = Style.minTouch)) {
                Text(
                    shortLanguageBadge(language),
                    style = MaterialTheme.typography.labelLarge.copy(
                        fontFamily = if (language == OR) OdiaSans else VidyaSans,
                        letterSpacing = 0.sp,
                        fontWeight = FontWeight.Bold
                    )
                )
            }
            IconButton(onClick = onOpenContents, modifier = Modifier.size(Style.minTouch)) {
                Icon(
                    painter = painterResource(R.drawable.ic_toc),
                    contentDescription = contentPhrase(language, "Contents", "ସୂଚୀପତ୍ର"),
                    modifier = Modifier.size(20.dp)
                )
            }
            TextButton(onClick = onToggleNotes, modifier = Modifier.heightIn(min = Style.minTouch)) {
                Text(
                    if (notesHidden) contentPhrase(language, "Notes off", "ଟିପ୍ପଣୀ ବନ୍ଦ")
                    else contentPhrase(language, "Notes", "ଟିପ୍ପଣୀ"),
                    style = MaterialTheme.typography.labelMedium.copy(
                        fontFamily = if (language == OR) OdiaSans else VidyaSans,
                        letterSpacing = 0.sp
                    ),
                    color = if (notesHidden) MaterialTheme.colorScheme.onSurfaceVariant
                    else MaterialTheme.colorScheme.secondary,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            }
            IconButton(onClick = onBookmarkSection, modifier = Modifier.size(Style.minTouch)) {
                Icon(
                    painter = painterResource(
                        if (currentBookmarked) R.drawable.ic_bookmark_filled else R.drawable.ic_bookmark
                    ),
                    contentDescription = contentPhrase(language, "Bookmark section", "ବିଭାଗ ସଂରକ୍ଷଣ"),
                    modifier = Modifier.size(20.dp),
                    tint = if (currentBookmarked) MaterialTheme.colorScheme.primary
                    else MaterialTheme.colorScheme.onSurface
                )
            }
            IconButton(onClick = onNext, enabled = hasNext, modifier = Modifier.size(Style.minTouch)) {
                Icon(
                    painter = painterResource(R.drawable.ic_chevron_right),
                    contentDescription = contentPhrase(language, "Next section", "ପରବର୍ତ୍ତୀ ବିଭାଗ")
                )
            }
        }
    }
}
