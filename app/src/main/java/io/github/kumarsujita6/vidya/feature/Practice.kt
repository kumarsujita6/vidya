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

@Composable
fun Practice(s: Shelf, model: LibraryModel) = Page {
    val c = s.chapter
    val lang = s.prefs.language
    val questions = c.questions()
    var answers by rememberSaveable { mutableStateOf(intArrayOf()) }
    var choice by rememberSaveable { mutableIntStateOf(-1) }
    Title("Practice")
    Text(c.name(lang) + " · Demo")
    if (questions.isEmpty()) {
        Text("No questions available.")
    } else if (answers.size == questions.size) {
        Title("Score  ${c.score(answers.toList())} / ${questions.size}")
        Button({ answers = intArrayOf() }) { Text("Retry") }
    } else {
        val q = questions[answers.size]
        Label("Question ${answers.size + 1} of ${questions.size}")
        Text(q.title(lang), style = MaterialTheme.typography.titleLarge)
        val copies = q.copies(lang)
        copies.first().choices.indices.forEach { index ->
            OutlinedButton({ choice = index }, Modifier.fillMaxWidth(), enabled = choice == -1 || choice == index,
                shape = Style.radius) {
                Text(copies.joinToString("\n") { it.choices[index] }, Modifier.padding(8.dp))
            }
        }
        if (choice >= 0) {
            Panel {
                Label(if (choice == q.correct) "Correct" else "Incorrect")
                Text(c.blocks[q.order].title(lang))
                Button({
                    val next = answers + choice
                    if (next.size == questions.size) model.record(Attempt(c.id, c.score(next.toList()), next.size))
                    answers = next
                    choice = -1
                }) { Text(if (answers.size + 1 == questions.size) "See score" else "Next question") }
            }
        }
        s.last?.let { Text("Last score  ·  ${it.score} / ${it.total}") }
    }
}
