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

import androidx.activity.compose.BackHandler
import java.time.LocalTime

val boards = listOf("CBSE", "Odisha")
val grades = (6..10).map { it.toString() }
val subjects = listOf("Mathematics", "Science", "Social Science", "English", "Odia", "Computer Science")

@Composable
private fun Preferences(p: Options, model: LibraryModel, mode: Boolean) {
    if (mode) {
        Choices("Mode", listOf("Teacher", "Student"), if (p.teacher) "Teacher" else "Student") { v ->
            model.edit { it.copy(teacher = v == "Teacher") }
        }
    } else {
        Choices("Curriculum", boards, p.board) { v -> model.edit { it.copy(board = v) } }
        Choices("Reading language", languages, p.language) { v -> model.edit { it.copy(language = v) } }
        Choices("Class", grades, p.grade.toString()) { v -> model.edit { it.copy(grade = v.toInt()) } }
    }
}

@Composable
fun Welcome(p: Options, model: LibraryModel) {
    var step by rememberSaveable { mutableIntStateOf(0) }
    BackHandler(step > 0) { step-- }
    fun finish() = model.edit { it.copy(ready = true) }
    Page {
        Brand()
        Spacer(Modifier.height(24.dp))
        when (step) {
            0 -> {
                Title("Learn deeply.\nTeach confidently.")
                Text("Explore a science lesson in English and Odia, save a passage and check your understanding. Everything works offline.",
                    style = MaterialTheme.typography.bodyLarge)
            }
            1 -> {
                Title("How will you use VIDYA?")
                Preferences(p, model, true)
                Text(if (p.teacher) "Teaching tips appear alongside the lesson." else "Read at your own pace and uncover answers as you go.")
            }
            else -> {
                Title("Set up your library")
                Preferences(p, model, false)
                Text("You can change these choices in Settings.")
            }
        }
        Button({ if (step == 2) finish() else step++ }, Modifier.fillMaxWidth().heightIn(min = 54.dp)) {
            Text(listOf("Get started", "Continue", "Open VIDYA")[step])
        }
        Row {
            if (step > 0) TextButton({ step-- }) { Text("Back") }
            Spacer(Modifier.weight(1f))
            TextButton(::finish) { Text("Skip") }
        }
    }
}

@Composable
fun Settings(p: Options, model: LibraryModel) = Page {
    Title("Settings")
    Preferences(p, model, true)
    Preferences(p, model, false)
    HorizontalDivider()
    Choices("Theme", listOf("System", "Light", "Dark"), p.theme) { v -> model.edit { it.copy(theme = v) } }
    FontSize(p, model)
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text("Keep screen awake while reading", Modifier.weight(1f))
        Switch(p.awake, { v -> model.edit { it.copy(awake = v) } })
    }
    Panel {
        Label("About VIDYA  ·  ${BuildConfig.VERSION_NAME}")
        Text("Learn deeply. Teach confidently.")
        Text("Open-source Android app · Apache License 2.0\ngithub.com/kumarsujita6/vidya")
        Text("Original demonstration only. Academic and Odia review pending. All reading data stays on this device.")
    }
}

@Composable
fun Home(s: Shelf, select: (String) -> Unit, open: (String) -> Unit) = Page {
    val p = s.prefs
    val chapter = s.chapter
    val recent = s.recent.firstOrNull { it.chapter == chapter.id }
    Brand()
    Spacer(Modifier.height(4.dp))
    val greeting = when (LocalTime.now().hour) {
        in 5..11 -> "morning"
        in 12..16 -> "afternoon"
        else -> "evening"
    }
    Title("Good $greeting")
    Label("${if (p.teacher) "Teacher" else "Student"}   /   ${p.board}   /   Class ${p.grade}")
    Panel {
        Label(if (recent == null) "Try a demonstration" else if (p.teacher) "Continue teaching" else "Continue reading")
        Text(chapter.name(p.language), style = MaterialTheme.typography.titleLarge)
        Text("Class ${chapter.grade}  ·  ${chapter.subject}  ·  Demo")
        if (recent != null) {
            LinearProgressIndicator({ recent.percent / 100f }, Modifier.fillMaxWidth())
            Text("${recent.percent}%  ·  Block ${chapter.find(recent.block)?.order} of ${chapter.blocks.size}")
        }
        Button({ open("resume") }) { Text(if (recent == null) "Start reading" else "Resume") }
    }
    OutlinedButton({ select("Library") }, Modifier.fillMaxWidth()) { Text("Browse library") }
    if (recent != null) {
        Label("Recently opened")
        TextButton({ open(chapter.blocks.first().id) }) { Text(chapter.name(p.language) + " · From start") }
    }
    HorizontalDivider()
    TextButton({ select("Saved") }) { Text("Saved bookmarks (${s.saved.size})") }
}

@Composable
fun Library(s: Shelf, model: LibraryModel, open: (String) -> Unit) = Page {
    val p = s.prefs
    val c = s.chapter
    var board by rememberSaveable(p.board) { mutableStateOf(p.board) }
    var grade by rememberSaveable(p.grade) { mutableStateOf(p.grade.toString()) }
    var subject by rememberSaveable { mutableStateOf("Science") }
    val lang = p.language
    var query by rememberSaveable { mutableStateOf("") }
    Title("Library")
    OutlinedTextField(query, { query = it }, Modifier.fillMaxWidth(), label = { Text("Search lessons and passages") }, singleLine = true)
    Choices("Curriculum", boards, board) { board = it }
    Choices("Class", grades, grade) { grade = it }
    Choices("Subject", subjects, subject) { subject = it }
    Choices("Reading language", languages, lang) { v -> model.edit { it.copy(language = v) } }
    HorizontalDivider()
    val term = query.trim()
    val matches = c.visible(p.teacher).filter { block ->
        block.copies(lang).any { copy ->
            (listOf(copy.text) + copy.choices + copy.rows.flatten()).any { it.contains(term, true) }
        }
    }
    val available = when (lang) {
        EN -> "en" in c.title
        OR -> "or" in c.title
        else -> c.title.keys.containsAll(listOf("en", "or"))
    }
    if (!available || board !in c.curricula || grade != c.grade.toString() || subject != c.subject) {
        Text("No lessons here yet. The demonstration is in Class 6 Science.")
        TextButton({ grade = "6"; subject = "Science"; query = "" }) { Text("Show Class 6 Science") }
    } else if (matches.isEmpty() && !c.name(lang).contains(term, true) && !c.book.contains(term, true)) {
        Text("No matching lessons in this selection.")
    } else {
        Label("Book  /  ${c.book}")
        Panel {
            Text(c.name(lang), style = MaterialTheme.typography.titleLarge)
            Text("Demonstration  ·  English & ଓଡ଼ିଆ")
            Button({ open("resume") }) { Text("Open lesson") }
            if (term.isNotEmpty()) matches.forEach { b ->
                TextButton({ open(b.id) }) { Text(b.title(lang), maxLines = 3) }
            }
        }
    }
}

@Composable
fun Saved(s: Shelf, model: LibraryModel, open: (String) -> Unit) = Page {
    Title("Saved")
    if (s.saved.isEmpty()) Text("Tap the heart beside a passage to keep it here.")
    s.saved.forEach { mark ->
        val b = s.chapter.find(mark.block) ?: return@forEach
        val hidden = b.type == "teacher_tip" && !s.prefs.teacher
        Panel {
            Label("${s.chapter.name(s.prefs.language)}  ·  ${b.order}")
            Text(if (hidden) "Switch to Teacher mode to read this tip." else b.title(s.prefs.language), maxLines = 4)
            Row {
                if (!hidden) TextButton({ open(b.id) }) { Text("Open") }
                TextButton({ model.toggle(b.id) }) { Text("Remove") }
            }
        }
    }
}
