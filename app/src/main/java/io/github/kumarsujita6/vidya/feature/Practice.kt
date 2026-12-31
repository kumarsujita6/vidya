package io.github.kumarsujita6.vidya.feature

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.kumarsujita6.vidya.LibraryModel
import io.github.kumarsujita6.vidya.R
import io.github.kumarsujita6.vidya.Shelf
import io.github.kumarsujita6.vidya.data.Attempt
import io.github.kumarsujita6.vidya.domain.*
import java.text.DateFormat
import java.util.Date

@Composable
fun Practice(
    s: Shelf,
    model: LibraryModel,
    initialChapterId: String?,
    onChapterSelected: (String) -> Unit,
    openLibrary: () -> Unit
) {
    val practiceList = remember(s.catalogue) { s.catalogue.practiceChapters() }
    val p = s.prefs
    val palette = MaterialTheme.vidya

    if (practiceList.isEmpty()) {
        Page {
            Title("Practice")
            Panel {
                Text("No practice quizzes available yet.", style = MaterialTheme.typography.titleMedium)
                Text(
                    "Open or import a chapter containing questions to practise here.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Button(onClick = openLibrary, shape = Style.radiusMd) { Text("Browse library") }
            }
        }
        return
    }

    val defaultId = initialChapterId?.takeIf { id -> practiceList.any { it.id == id } }
        ?: s.primaryChapterMeta()?.id?.takeIf { id -> practiceList.any { it.id == id } }
        ?: practiceList.first().id

    var activeChapterId by rememberSaveable(defaultId) { mutableStateOf(defaultId) }
    val activeMeta = practiceList.firstOrNull { it.id == activeChapterId } ?: practiceList.first()

    val chapter by produceState<Chapter?>(initialValue = null, activeMeta.id, activeMeta.revision) {
        value = model.loadChapter(activeMeta.id)
    }

    val chapterAttempts = remember(s.attempts, activeMeta.id) { s.attemptsFor(activeMeta.id) }
    var answers by rememberSaveable(activeMeta.id) { mutableStateOf(intArrayOf()) }
    var choice by rememberSaveable(activeMeta.id) { mutableIntStateOf(-1) }
    var showChapterPicker by remember { mutableStateOf(false) }

    Page(topPadding = Style.lg, verticalSpacing = Style.lg) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(Style.sm)
        ) {
            Title("Practice", Modifier.weight(1f))
            if (practiceList.size > 1) {
                Box {
                    OutlinedButton(
                        onClick = { showChapterPicker = true },
                        shape = Style.radiusMd,
                        modifier = Modifier.heightIn(min = 42.dp)
                    ) {
                        Text("Switch", style = MaterialTheme.typography.labelLarge)
                    }
                    DropdownMenu(
                        expanded = showChapterPicker,
                        onDismissRequest = { showChapterPicker = false }
                    ) {
                        practiceList.forEach { meta ->
                            DropdownMenuItem(
                                text = {
                                    Column {
                                        ScriptText(
                                            text = meta.name(p.language),
                                            fontSize = 14.sp,
                                            weight = if (meta.id == activeMeta.id) FontWeight.Bold else FontWeight.Medium,
                                            lineSpacingMultiplier = 1.25f,
                                            maxLines = 1
                                        )
                                        Text(
                                            "Class ${meta.grade} · ${meta.subject} · ${meta.questionCount} Qs",
                                            style = MaterialTheme.typography.labelSmall,
                                            color = MaterialTheme.colorScheme.onSurfaceVariant
                                        )
                                    }
                                },
                                onClick = {
                                    showChapterPicker = false
                                    activeChapterId = meta.id
                                    onChapterSelected(meta.id)
                                }
                            )
                        }
                    }
                }
            }
        }

        // Selected chapter badge row
        val (accent, container) = subjectAccent(activeMeta.subject, palette.isDark)
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(Style.sm)
        ) {
            MetaChip(text = activeMeta.subject, accent = accent, container = container)
            MetaChip(
                text = "Class ${activeMeta.grade}",
                accent = MaterialTheme.colorScheme.onSurfaceVariant,
                container = MaterialTheme.colorScheme.surfaceVariant
            )
            if (activeMeta.isDemo) {
                MetaChip(
                    text = "Demo",
                    accent = MaterialTheme.colorScheme.secondary,
                    container = MaterialTheme.colorScheme.secondaryContainer
                )
            }
        }

        val loadedChapter = chapter
        if (loadedChapter == null) {
            Box(Modifier.fillMaxWidth().padding(Style.xxl), contentAlignment = Alignment.Center) {
                CircularProgressIndicator()
            }
            return@Page
        }

        val questions = remember(loadedChapter) { loadedChapter.questions() }
        if (questions.isEmpty()) {
            Panel {
                Text("No questions available in this chapter.")
            }
            return@Page
        }

        if (answers.size >= questions.size) {
            val score = loadedChapter.score(answers.toList())
            val pct = (score * 100) / questions.size.coerceAtLeast(1)
            ScoreSummaryView(
                chapter = loadedChapter,
                questions = questions,
                answers = answers.toList(),
                score = score,
                percent = pct,
                language = p.language,
                attempts = chapterAttempts,
                onRetry = {
                    answers = intArrayOf()
                    choice = -1
                },
                onSwitchChapter = if (practiceList.size > 1) {
                    { showChapterPicker = true }
                } else null
            )
        } else {
            val currentIdx = answers.size
            val q = questions[currentIdx]
            val copies = q.copies(p.language)
            val optionCount = copies.first().choices.size
            val progress = (currentIdx.toFloat() / questions.size.coerceAtLeast(1)).coerceIn(0f, 1f)
            val reduceMotion = rememberReduceMotion(p.reduceMotion)

            // Progress header
            Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    ScriptText(
                        text = loadedChapter.name(p.language),
                        modifier = Modifier.weight(1f),
                        fontSize = 14.sp,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        lineSpacingMultiplier = 1.25f,
                        maxLines = 1
                    )
                    MetaChip(
                        text = "${currentIdx + 1} / ${questions.size}",
                        accent = MaterialTheme.colorScheme.primary,
                        container = MaterialTheme.colorScheme.primaryContainer
                    )
                }
                LinearProgressIndicator(
                    progress = { progress },
                    modifier = Modifier.fillMaxWidth().height(6.dp).clip(RoundedCornerShape(4.dp)),
                    trackColor = palette.border.copy(alpha = 0.6f)
                )
            }

            // Question Card
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = Style.radiusXl,
                color = MaterialTheme.colorScheme.surface,
                border = BorderStroke(1.dp, palette.border)
            ) {
                Column(
                    modifier = Modifier.padding(Style.xl),
                    verticalArrangement = Arrangement.spacedBy(Style.sm)
                ) {
                    Label(contentPhrase(p.language, "Question ${currentIdx + 1}", "ପ୍ରଶ୍ନ ${currentIdx + 1}"))
                    copies.forEachIndexed { idx, copy ->
                        if (idx > 0) HorizontalDivider(color = palette.border.copy(alpha = 0.6f))
                        val isOdia = when (p.language) {
                            OR -> true
                            BOTH -> idx == 1 || containsOdia(copy.text)
                            else -> containsOdia(copy.text)
                        }
                        Text(
                            text = copy.text,
                            style = readingTextStyle(
                                sizeSp = 19f,
                                lineSpacingMultiplier = if (isOdia) 1.7f else 1.45f,
                                isOdia = isOdia,
                                weight = FontWeight.SemiBold,
                                color = MaterialTheme.colorScheme.onSurface
                            )
                        )
                    }
                }
            }

            // Option Cards
            Column(verticalArrangement = Arrangement.spacedBy(Style.sm + 2.dp)) {
                for (optIdx in 0 until optionCount) {
                    val letter = ('A' + optIdx).toString()
                    val isAnswered = choice >= 0
                    val isSelected = choice == optIdx
                    val isCorrectOption = q.correct == optIdx

                    val borderColor = when {
                        !isAnswered -> palette.border
                        isCorrectOption -> palette.success
                        isSelected -> palette.danger
                        else -> palette.border.copy(alpha = 0.6f)
                    }
                    val bgColor = when {
                        !isAnswered -> MaterialTheme.colorScheme.surface
                        isCorrectOption -> palette.successSurface
                        isSelected -> palette.dangerSurface
                        else -> MaterialTheme.colorScheme.surface.copy(alpha = 0.7f)
                    }
                    val badgeBg = when {
                        !isAnswered -> MaterialTheme.colorScheme.surfaceVariant
                        isCorrectOption -> palette.success
                        isSelected -> palette.danger
                        else -> MaterialTheme.colorScheme.surfaceVariant
                    }
                    val badgeText = when {
                        isAnswered && (isCorrectOption || isSelected) -> MaterialTheme.colorScheme.surface
                        else -> MaterialTheme.colorScheme.onSurface
                    }

                    Surface(
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(min = 58.dp)
                            .clip(Style.radiusLg)
                            .semantics { selected = isSelected }
                            .clickable(enabled = !isAnswered) { choice = optIdx },
                        shape = Style.radiusLg,
                        color = bgColor,
                        border = BorderStroke(
                            if (isAnswered && (isCorrectOption || isSelected)) 2.dp else 1.dp,
                            borderColor
                        )
                    ) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = Style.lg, vertical = Style.md),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(Style.md)
                        ) {
                            Box(
                                modifier = Modifier
                                    .size(32.dp)
                                    .background(badgeBg, CircleShape),
                                contentAlignment = Alignment.Center
                            ) {
                                Text(
                                    text = letter,
                                    style = MaterialTheme.typography.labelLarge,
                                    fontWeight = FontWeight.Bold,
                                    color = badgeText
                                )
                            }
                            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                copies.forEachIndexed { cIdx, copy ->
                                    val optText = copy.choices.getOrElse(optIdx) { "" }
                                    val isOdia = when (p.language) {
                                        OR -> true
                                        BOTH -> cIdx == 1 || containsOdia(optText)
                                        else -> containsOdia(optText)
                                    }
                                    Text(
                                        text = optText,
                                        style = readingTextStyle(
                                            sizeSp = 15.5f,
                                            lineSpacingMultiplier = if (isOdia) 1.6f else 1.4f,
                                            isOdia = isOdia,
                                            weight = if (isAnswered && (isCorrectOption || isSelected)) FontWeight.SemiBold else FontWeight.Normal,
                                            color = MaterialTheme.colorScheme.onSurface
                                        )
                                    )
                                }
                                if (isAnswered && isCorrectOption) {
                                    Text(
                                        text = contentPhrase(p.language, "Correct answer", "ସଠିକ୍ ଉତ୍ତର"),
                                        style = MaterialTheme.typography.labelSmall.copy(
                                            fontFamily = if (p.language == OR) OdiaSans else VidyaSans,
                                            letterSpacing = 0.sp,
                                            fontWeight = FontWeight.Bold
                                        ),
                                        color = palette.success
                                    )
                                } else if (isAnswered && isSelected) {
                                    Text(
                                        text = contentPhrase(p.language, "Your choice", "ଆପଣଙ୍କ ଉତ୍ତର"),
                                        style = MaterialTheme.typography.labelSmall.copy(
                                            fontFamily = if (p.language == OR) OdiaSans else VidyaSans,
                                            letterSpacing = 0.sp,
                                            fontWeight = FontWeight.Bold
                                        ),
                                        color = palette.danger
                                    )
                                }
                            }
                            if (isAnswered && isCorrectOption) {
                                Icon(
                                    painter = painterResource(R.drawable.ic_check_circle),
                                    contentDescription = "Correct",
                                    modifier = Modifier.size(22.dp),
                                    tint = palette.success
                                )
                            } else if (isAnswered && isSelected) {
                                Icon(
                                    painter = painterResource(R.drawable.ic_cancel_circle),
                                    contentDescription = "Incorrect",
                                    modifier = Modifier.size(22.dp),
                                    tint = palette.danger
                                )
                            }
                        }
                    }
                }
            }

            // Explanation feedback panel
            AnimatedVisibility(
                visible = choice >= 0,
                enter = if (reduceMotion) fadeIn(tween(0)) else fadeIn(tween(Style.motion)) + expandVertically()
            ) {
                val isCorrect = choice == q.correct
                val answerBlock = loadedChapter.questionAnswer(q)
                Surface(
                    shape = Style.radiusLg,
                    color = if (isCorrect) palette.successSurface else palette.dangerSurface,
                    border = BorderStroke(1.dp, if (isCorrect) palette.success.copy(alpha = 0.5f) else palette.danger.copy(alpha = 0.5f)),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Column(
                        modifier = Modifier.padding(Style.lg),
                        verticalArrangement = Arrangement.spacedBy(Style.sm)
                    ) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(Style.sm)
                        ) {
                            Icon(
                                painter = painterResource(
                                    if (isCorrect) R.drawable.ic_check_circle else R.drawable.ic_cancel_circle
                                ),
                                contentDescription = null,
                                modifier = Modifier.size(20.dp),
                                tint = if (isCorrect) palette.success else palette.danger
                            )
                            Text(
                                text = if (isCorrect) contentPhrase(p.language, "Correct!", "ସଠିକ୍!")
                                else contentPhrase(p.language, "Not quite right", "ଭୁଲ ଉତ୍ତର"),
                                style = MaterialTheme.typography.titleSmall.copy(
                                    fontFamily = if (p.language == OR) OdiaSans else VidyaSans,
                                    letterSpacing = 0.sp,
                                    fontWeight = FontWeight.Bold
                                ),
                                color = if (isCorrect) palette.success else palette.danger
                            )
                        }
                        if (answerBlock != null) {
                            answerBlock.copies(p.language).forEachIndexed { idx, copy ->
                                if (idx > 0) HorizontalDivider(color = palette.border.copy(alpha = 0.5f))
                                val isOdia = when (p.language) {
                                    OR -> true
                                    BOTH -> idx == 1 || containsOdia(copy.text)
                                    else -> containsOdia(copy.text)
                                }
                                Text(
                                    text = copy.text,
                                    style = readingTextStyle(
                                        sizeSp = 15f,
                                        lineSpacingMultiplier = if (isOdia) 1.7f else 1.5f,
                                        isOdia = isOdia,
                                        color = MaterialTheme.colorScheme.onSurface
                                    )
                                )
                            }
                        }
                        Button(
                            onClick = {
                                val next = answers + choice
                                if (next.size == questions.size) {
                                    model.record(
                                        Attempt(
                                            chapter = loadedChapter.id,
                                            score = loadedChapter.score(next.toList()),
                                            total = questions.size,
                                            timestamp = System.currentTimeMillis()
                                        )
                                    )
                                }
                                answers = next
                                choice = -1
                            },
                            modifier = Modifier.fillMaxWidth().heightIn(min = Style.minTouch),
                            shape = Style.radiusMd
                        ) {
                            Text(
                                text = if (currentIdx + 1 == questions.size) {
                                    contentPhrase(p.language, "See score", "ସ୍କୋର ଦେଖନ୍ତୁ")
                                } else {
                                    contentPhrase(p.language, "Next question", "ପରବର୍ତ୍ତୀ ପ୍ରଶ୍ନ")
                                },
                                fontWeight = FontWeight.SemiBold
                            )
                        }
                    }
                }
            }

            if (chapterAttempts.isNotEmpty() && choice < 0) {
                AttemptHistorySection(chapterAttempts, limit = 2)
            }
        }
    }
}

@Composable
private fun ScoreSummaryView(
    chapter: Chapter,
    questions: List<Block>,
    answers: List<Int>,
    score: Int,
    percent: Int,
    language: String,
    attempts: List<Attempt>,
    onRetry: () -> Unit,
    onSwitchChapter: (() -> Unit)?
) {
    val palette = MaterialTheme.vidya
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = Style.radiusXl,
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, palette.border)
    ) {
        Column(
            modifier = Modifier.padding(Style.xl),
            verticalArrangement = Arrangement.spacedBy(Style.md),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Label(contentPhrase(language, "Practice complete", "ଅଭ୍ୟାସ ସମାପ୍ତ"))
            Text(
                text = "$score / ${questions.size}",
                style = MaterialTheme.typography.displaySmall,
                color = MaterialTheme.colorScheme.primary
            )
            Text(
                text = "$percent% accurate",
                style = MaterialTheme.typography.titleMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            LinearProgressIndicator(
                progress = { (percent / 100f).coerceIn(0f, 1f) },
                modifier = Modifier.fillMaxWidth().height(8.dp).clip(RoundedCornerShape(4.dp)),
                color = if (percent >= 70) palette.success else MaterialTheme.colorScheme.primary
            )
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(Style.sm)) {
                Button(
                    onClick = onRetry,
                    modifier = Modifier.weight(1f).heightIn(min = Style.minTouch),
                    shape = Style.radiusMd
                ) {
                    Text(contentPhrase(language, "Retry", "ପୁଣି ଚେଷ୍ଟା"))
                }
                if (onSwitchChapter != null) {
                    OutlinedButton(
                        onClick = onSwitchChapter,
                        modifier = Modifier.weight(1f).heightIn(min = Style.minTouch),
                        shape = Style.radiusMd
                    ) {
                        Text("Other chapter")
                    }
                }
            }
        }
    }

    Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
        Label("Question breakdown")
        questions.forEachIndexed { idx, q ->
            val ok = answers.getOrNull(idx) == q.correct
            Surface(
                shape = Style.radiusMd,
                color = if (ok) palette.successSurface else palette.dangerSurface,
                modifier = Modifier.fillMaxWidth()
            ) {
                Row(
                    modifier = Modifier.padding(Style.md),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(Style.md)
                ) {
                    Icon(
                        painter = painterResource(
                            if (ok) R.drawable.ic_check_circle else R.drawable.ic_cancel_circle
                        ),
                        contentDescription = if (ok) "Correct" else "Incorrect",
                        modifier = Modifier.size(20.dp),
                        tint = if (ok) palette.success else palette.danger
                    )
                    Column(Modifier.weight(1f)) {
                        ScriptText(
                            text = q.title(language),
                            fontSize = 14.sp,
                            weight = FontWeight.SemiBold,
                            lineSpacingMultiplier = 1.3f,
                            maxLines = 2
                        )
                        Text(
                            text = if (ok) "Correct" else "Review this concept",
                            style = MaterialTheme.typography.labelSmall,
                            color = if (ok) palette.success else palette.danger
                        )
                    }
                }
            }
        }
    }

    if (attempts.isNotEmpty()) {
        AttemptHistorySection(attempts, limit = 5)
    }
}

@Composable
private fun AttemptHistorySection(attempts: List<Attempt>, limit: Int) {
    val formatter = remember { DateFormat.getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT) }
    Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
        Label("Recent attempts")
        attempts.take(limit).forEach { attempt ->
            Surface(
                shape = Style.radiusMd,
                color = MaterialTheme.colorScheme.surface,
                border = BorderStroke(1.dp, MaterialTheme.vidya.border),
                modifier = Modifier.fillMaxWidth()
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = Style.md, vertical = Style.sm + 2.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column(Modifier.weight(1f)) {
                        Text(
                            text = if (attempt.timestamp > 0L) formatter.format(Date(attempt.timestamp))
                            else "Earlier attempt",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                    MetaChip(
                        text = "${attempt.score} / ${attempt.total}",
                        accent = MaterialTheme.colorScheme.primary,
                        container = MaterialTheme.colorScheme.primaryContainer
                    )
                }
            }
        }
    }
}
