package io.github.kumarsujita6.vidya.feature

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.kumarsujita6.vidya.*
import io.github.kumarsujita6.vidya.data.*
import io.github.kumarsujita6.vidya.domain.*

import androidx.compose.foundation.lazy.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.*
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontFamily
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.launch

@Composable
fun Reader(s: Shelf, model: LibraryModel, target: String, back: () -> Unit) {
    val p = s.prefs
    val chapter = s.chapter
    val blocks = remember(chapter, p.teacher) { chapter.visible(p.teacher) }
    val previous = s.recent.firstOrNull { it.chapter == chapter.id }
    val anchor = chapter.find(if (target == "resume") previous?.block.orEmpty() else target)
    val initial = blocks.indexOfFirst { it.order >= (anchor?.order ?: 1) }.coerceAtLeast(0)
    val list = rememberLazyListState(initial,
        if (target == "resume" && anchor == blocks[initial]) previous?.offset ?: 0 else 0)
    var menu by rememberSaveable { mutableStateOf("") }
    var focus by rememberSaveable { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val view = LocalView.current
    DisposableEffect(view, p.awake) {
        val original = view.keepScreenOn
        view.keepScreenOn = p.awake
        onDispose { view.keepScreenOn = original }
    }
    val percent by remember(list, blocks) {
        derivedStateOf {
            if (!list.canScrollForward && list.layoutInfo.totalItemsCount > 0) 100
            else list.firstVisibleItemIndex * 100 / blocks.size
        }
    }
    LaunchedEffect(list, blocks) {
        snapshotFlow {
            if (list.isScrollInProgress || list.layoutInfo.totalItemsCount == 0) null
            else Triple(blocks[list.firstVisibleItemIndex].id, list.firstVisibleItemScrollOffset, percent)
        }.distinctUntilChanged().collect { point ->
            point?.let { model.remember(Position(chapter.id, it.first, it.second, it.third)) }
        }
    }
    Column(Modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally) {
        Row(Modifier.fillMaxWidth().padding(horizontal = 6.dp), verticalAlignment = Alignment.CenterVertically) {
            IconButton(back) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") }
            if (!focus) {
                Text(chapter.name(p.language), Modifier.weight(1f), maxLines = 2, style = MaterialTheme.typography.titleSmall)
                IconButton({ menu = "Contents" }) { Icon(Icons.Default.Menu, "Contents") }
            } else Spacer(Modifier.weight(1f))
            TextButton({ menu = "Reading" }) { Text("Aa") }
        }
        LinearProgressIndicator({ percent / 100f }, Modifier.fillMaxWidth())
        LazyColumn(Modifier.widthIn(max = 720.dp).fillMaxSize(), state = list,
            contentPadding = PaddingValues(horizontal = Style.gutter, vertical = 18.dp),
            verticalArrangement = Arrangement.spacedBy(18.dp)) {
            items(blocks, key = { it.id }) { b ->
                Column {
                    if (b == blocks.first()) {
                        Label("CLASS ${chapter.grade}    /    SCIENCE    /    DEMO")
                        Title(chapter.name(p.language))
                        Spacer(Modifier.height(18.dp))
                    }
                    Passage(b, p, focus, s.saved.any { it.block == b.id }, target == b.id) {
                        model.toggle(b.id)
                    }
                }
            }
        }
    }
    if (menu.isNotEmpty()) {
        AlertDialog(
            onDismissRequest = { menu = "" },
            title = { Text(menu) },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    if (menu == "Contents") {
                        blocks.forEachIndexed { index, b ->
                            if (b.type == "heading") TextButton({
                                menu = ""
                                scope.launch { list.scrollToItem(index) }
                            }) { Text(b.title(p.language)) }
                        }
                    } else {
                        Choices("Language", languages, p.language) { v -> model.edit { it.copy(language = v) } }
                        FontSize(p, model)
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text("Hide labels and controls", Modifier.weight(1f))
                            Switch(focus, { focus = it })
                        }
                        Text("Demonstration  ·  $percent%")
                    }
                }
            },
            confirmButton = { TextButton({ menu = "" }) { Text("Done") } }
        )
    }
}

private val plain = setOf("heading", "paragraph", "question", "answer", "table", "expression", "figure_reference")
private val notes = setOf("definition", "example", "activity", "observation", "conclusion",
    "important_concept", "common_mistake", "teacher_tip", "revision_point")

@Composable
private fun Passage(b: Block, p: Options, focus: Boolean, saved: Boolean, targeted: Boolean, toggle: () -> Unit) {
    var revealed by rememberSaveable { mutableStateOf(targeted) }
    val colors = MaterialTheme.colorScheme
    val note = b.type in notes
    val background = when (b.type) {
        "common_mistake" -> colors.errorContainer
        "definition", "important_concept" -> colors.primaryContainer
        "teacher_tip", "revision_point" -> colors.secondaryContainer
        else -> if (note) colors.surface else colors.background
    }
    Surface(color = background, shape = Style.radius, modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(if (note) 16.dp else 4.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            if (!focus) Row(verticalAlignment = Alignment.CenterVertically) {
                Text(b.type.replace('_', ' ').replaceFirstChar { it.uppercase() },
                    Modifier.weight(1f), style = MaterialTheme.typography.labelLarge)
                IconButton(toggle) {
                    Icon(if (saved) Icons.Default.Favorite else Icons.Default.FavoriteBorder,
                        if (saved) "Remove bookmark" else "Bookmark passage", tint = LocalContentColor.current)
                }
            }
            if (b.type == "answer") {
                OutlinedButton({ revealed = !revealed }) { Text(if (revealed) "Hide answer" else "Reveal answer") }
            }
            if (b.type != "answer" || revealed) {
                if (!note && b.type !in plain) Text("Unsupported format · Text preview")
                if (b.type == "figure_reference") Text("Figure reference only · No image supplied")
                if (b.type == "expression") Text(b.shared ?: "Expression unavailable", fontFamily = FontFamily.Monospace, fontSize = p.size.sp)
                b.copies(p.language).forEachIndexed { i, copy ->
                    if (i > 0) HorizontalDivider()
                    val heading = b.type == "heading"
                    val size = p.size + if (heading) 7 else 0
                    Text(copy.text, fontSize = size.sp, lineHeight = (size * 1.6f).sp,
                        fontFamily = if (heading) FontFamily.Serif else FontFamily.Default,
                        fontWeight = if (heading) FontWeight.Bold else FontWeight.Normal)
                    copy.choices.forEachIndexed { index, value ->
                        Text("${index + 1}.  $value", fontSize = p.size.sp, lineHeight = (p.size * 1.5f).sp)
                    }
                    if (b.type == "table") Comparison(copy.rows, p.size)
                }
            }
        }
    }
}

@Composable
private fun Comparison(rows: List<List<String>>, size: Int) {
    if (rows.isEmpty()) Text("Table unavailable")
    Column(Modifier.horizontalScroll(rememberScrollState())) {
        rows.forEachIndexed { index, cells ->
            Row(Modifier.background(if (index == 0) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surface)) {
                cells.forEach { cell ->
                    Text(cell, Modifier.width(158.dp).padding(12.dp), fontSize = size.sp,
                        lineHeight = (size * 1.5f).sp, fontWeight = if (index == 0) FontWeight.Bold else FontWeight.Normal)
                }
            }
            HorizontalDivider()
        }
    }
}
