package io.github.kumarsujita6.vidya.feature

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.kumarsujita6.vidya.LibraryModel
import io.github.kumarsujita6.vidya.R
import io.github.kumarsujita6.vidya.data.Options
import io.github.kumarsujita6.vidya.domain.*

val boards = listOf("CBSE", "Odisha")
val grades = listOf(6, 7, 8, 9, 10)
val subjects = listOf("Mathematics", "Science", "Social Science", "English", "Odia", "Computer Science")

@Composable
fun Welcome(p: Options, model: LibraryModel) {
    var step by rememberSaveable { mutableIntStateOf(0) }
    val reduceMotion = rememberReduceMotion(p.reduceMotion)
    BackHandler(step > 0) { step-- }
    fun finish() = model.edit {
        it.copy(
            ready = true,
            libraryBoard = it.board,
            libraryGrade = it.grade
        )
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background),
        contentAlignment = Alignment.TopCenter
    ) {
        Column(
            modifier = Modifier
                .widthIn(max = 560.dp)
                .fillMaxSize()
                .padding(horizontal = Style.gutter)
        ) {
            // Top bar: brand + step indicator + skip
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = Style.lg, bottom = Style.sm),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Brand(compact = true)
                Spacer(Modifier.weight(1f))
                TextButton(
                    onClick = ::finish,
                    modifier = Modifier.heightIn(min = Style.minTouch)
                ) {
                    Text(
                        stringResource(R.string.action_skip),
                        style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }

            // Segmented progress bar
            Row(
                modifier = Modifier.fillMaxWidth().padding(bottom = Style.md),
                horizontalArrangement = Arrangement.spacedBy(Style.sm)
            ) {
                repeat(3) { idx ->
                    Box(
                        modifier = Modifier
                            .weight(1f)
                            .height(4.dp)
                            .clip(RoundedCornerShape(4.dp))
                            .background(
                                if (idx <= step) MaterialTheme.colorScheme.primary
                                else MaterialTheme.vidya.border
                            )
                    )
                }
            }

            // Main content area (balanced, scrollable on short/landscape screens)
            AnimatedContent(
                targetState = step,
                modifier = Modifier.weight(1f).fillMaxWidth(),
                transitionSpec = {
                    if (reduceMotion) fadeIn(tween(0)) togetherWith fadeOut(tween(0))
                    else fadeIn(tween(Style.motion)) togetherWith fadeOut(tween(Style.motion))
                },
                label = "onboarding_step"
            ) { currentStep ->
                Column(
                    modifier = Modifier
                        .fillMaxSize()
                        .verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(Style.lg, Alignment.CenterVertically)
                ) {
                    when (currentStep) {
                        0 -> WelcomeIntroStep()
                        1 -> RoleSelectionStep(p, model)
                        else -> CurriculumSetupStep(p, model)
                    }
                    Spacer(Modifier.height(Style.sm))
                }
            }

            // Bottom thumb-reachable action bar
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = Style.lg),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(Style.md)
            ) {
                if (step > 0) {
                    OutlinedButton(
                        onClick = { step-- },
                        modifier = Modifier.heightIn(min = 52.dp),
                        shape = Style.radiusMd
                    ) {
                        Text(stringResource(R.string.action_back), fontWeight = FontWeight.SemiBold)
                    }
                }
                Button(
                    onClick = { if (step == 2) finish() else step++ },
                    modifier = Modifier.weight(1f).heightIn(min = 52.dp),
                    shape = Style.radiusMd
                ) {
                    Text(
                        text = when (step) {
                            0 -> stringResource(R.string.action_get_started)
                            1 -> stringResource(R.string.action_continue)
                            else -> stringResource(R.string.action_open_vidya)
                        },
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.SemiBold
                    )
                }
            }
        }
    }
}

@Composable
private fun WelcomeIntroStep() {
    Column(
        modifier = Modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(Style.lg),
        horizontalAlignment = Alignment.Start
    ) {
        Surface(
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 156.dp, max = 210.dp),
            shape = Style.radiusXl,
            color = MaterialTheme.colorScheme.surface,
            border = BorderStroke(1.dp, MaterialTheme.vidya.border)
        ) {
            Box(
                modifier = Modifier.fillMaxSize().padding(Style.lg),
                contentAlignment = Alignment.Center
            ) {
                Image(
                    painter = painterResource(R.drawable.illus_welcome),
                    contentDescription = "Open bilingual textbook illustration",
                    modifier = Modifier.fillMaxWidth(0.9f).heightIn(max = 172.dp),
                    contentScale = ContentScale.Fit
                )
            }
        }

        Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
            Title(stringResource(R.string.tagline))
            Text(
                text = "A calm, offline digital library and classroom reader built for detailed lessons in English and Odia.",
                style = MaterialTheme.typography.bodyLarge,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(Style.sm)
        ) {
            HighlightPill("Offline-first", Modifier.weight(1f))
            HighlightPill("English & ଓଡ଼ିଆ", Modifier.weight(1f))
            HighlightPill("Classes 6–10", Modifier.weight(1f))
        }
    }
}

@Composable
private fun HighlightPill(text: String, modifier: Modifier = Modifier) {
    Surface(
        modifier = modifier,
        shape = Style.radiusMd,
        color = MaterialTheme.colorScheme.surfaceVariant
    ) {
        Box(
            modifier = Modifier.padding(horizontal = Style.sm, vertical = Style.sm + 2.dp),
            contentAlignment = Alignment.Center
        ) {
            Text(
                text = text,
                style = MaterialTheme.typography.labelMedium.copy(
                    fontFamily = if (containsOdia(text)) OdiaSans else VidyaSans,
                    letterSpacing = 0.sp,
                    fontWeight = FontWeight.SemiBold
                ),
                color = MaterialTheme.colorScheme.onSurface,
                maxLines = 1
            )
        }
    }
}

@Composable
private fun RoleSelectionStep(p: Options, model: LibraryModel) {
    Column(verticalArrangement = Arrangement.spacedBy(Style.lg)) {
        Column(verticalArrangement = Arrangement.spacedBy(Style.xs)) {
            Label("Step 2 of 3")
            Title("How will you use VIDYA?")
            Text(
                "Choose your default workspace. You can switch anytime in Settings.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }

        RoleCard(
            title = "Teacher",
            description = "Teach Mode controls, teacher tips, multi-class setup, and quick bilingual peeks.",
            iconRes = R.drawable.ic_role_teacher,
            selected = p.teacher,
            onClick = { model.edit { it.copy(teacher = true) } }
        )
        RoleCard(
            title = "Student",
            description = "Distraction-free reading, step-by-step answer reveals, bookmarks, and practice quizzes.",
            iconRes = R.drawable.ic_role_student,
            selected = !p.teacher,
            onClick = { model.edit { it.copy(teacher = false) } }
        )
    }
}

@Composable
private fun RoleCard(
    title: String,
    description: String,
    iconRes: Int,
    selected: Boolean,
    onClick: () -> Unit
) {
    val borderColor = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.vidya.border
    val bgColor = if (selected) MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.45f)
    else MaterialTheme.colorScheme.surface
    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 104.dp)
            .clip(Style.radiusLg)
            .semantics { this.selected = selected }
            .clickable(onClick = onClick),
        shape = Style.radiusLg,
        color = bgColor,
        border = BorderStroke(if (selected) 2.dp else 1.dp, borderColor)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(Style.lg),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(Style.lg)
        ) {
            Box(
                modifier = Modifier
                    .size(52.dp)
                    .background(
                        if (selected) MaterialTheme.colorScheme.primary
                        else MaterialTheme.colorScheme.surfaceVariant,
                        Style.radiusMd
                    ),
                contentAlignment = Alignment.Center
            ) {
                Icon(
                    painter = painterResource(iconRes),
                    contentDescription = null,
                    modifier = Modifier.size(28.dp),
                    tint = if (selected) MaterialTheme.colorScheme.onPrimary
                    else MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            Column(
                modifier = Modifier.weight(1f),
                verticalArrangement = Arrangement.spacedBy(Style.xs)
            ) {
                Text(
                    text = title,
                    style = MaterialTheme.typography.titleLarge,
                    color = MaterialTheme.colorScheme.onSurface
                )
                Text(
                    text = description,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            Box(
                modifier = Modifier
                    .size(24.dp)
                    .background(
                        if (selected) MaterialTheme.colorScheme.primary
                        else MaterialTheme.colorScheme.surfaceVariant,
                        CircleShape
                    ),
                contentAlignment = Alignment.Center
            ) {
                if (selected) {
                    Icon(
                        painter = painterResource(R.drawable.ic_check_circle),
                        contentDescription = "Selected",
                        modifier = Modifier.size(22.dp),
                        tint = MaterialTheme.colorScheme.onPrimary
                    )
                }
            }
        }
    }
}

@Composable
private fun CurriculumSetupStep(p: Options, model: LibraryModel) {
    val selectedGrades = p.effectiveGrades()
    Column(verticalArrangement = Arrangement.spacedBy(Style.xl)) {
        Column(verticalArrangement = Arrangement.spacedBy(Style.xs)) {
            Label("Step 3 of 3")
            Title("Set up your library")
            Text(
                if (p.teacher) "Pick your board, every class you teach, and preferred reading language."
                else "Pick your board, class, and preferred reading language.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }

        // Curriculum board selector (large 52dp cards)
        Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
            Label("Curriculum board")
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(Style.md)) {
                boards.forEach { board ->
                    LargeOptionTile(
                        title = board,
                        subtitle = if (board == "CBSE") "NCERT aligned" else "Odisha state board",
                        selected = p.board == board,
                        modifier = Modifier.weight(1f),
                        onClick = { model.edit { it.copy(board = board) } }
                    )
                }
            }
        }

        // Class selector (multi-select for teachers!)
        Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Label(if (p.teacher) "Classes you teach" else "Your class")
                Spacer(Modifier.weight(1f))
                if (p.teacher) {
                    Text(
                        "${selectedGrades.size} selected",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(Style.sm)) {
                grades.forEach { g ->
                    val isSelected = g in selectedGrades
                    Surface(
                        modifier = Modifier
                            .weight(1f)
                            .heightIn(min = 54.dp)
                            .clip(Style.radiusMd)
                            .semantics { this.selected = isSelected }
                            .clickable {
                                if (p.teacher) {
                                    val updated = if (isSelected && selectedGrades.size > 1) {
                                        selectedGrades - g
                                    } else {
                                        selectedGrades + g
                                    }
                                    model.edit {
                                        it.copy(
                                            teacherGrades = updated,
                                            grade = updated.minOrNull() ?: g
                                        )
                                    }
                                } else {
                                    model.edit { it.copy(grade = g, teacherGrades = emptySet()) }
                                }
                            },
                        shape = Style.radiusMd,
                        color = if (isSelected) MaterialTheme.colorScheme.primary
                        else MaterialTheme.colorScheme.surface,
                        border = if (isSelected) null else BorderStroke(1.dp, MaterialTheme.vidya.border)
                    ) {
                        Column(
                            modifier = Modifier.fillMaxWidth().padding(vertical = Style.sm),
                            horizontalAlignment = Alignment.CenterHorizontally,
                            verticalArrangement = Arrangement.Center
                        ) {
                            Text(
                                text = "Class",
                                style = MaterialTheme.typography.labelSmall,
                                color = if (isSelected) MaterialTheme.colorScheme.onPrimary.copy(alpha = 0.85f)
                                else MaterialTheme.colorScheme.onSurfaceVariant
                            )
                            Text(
                                text = "$g",
                                style = MaterialTheme.typography.titleMedium,
                                fontWeight = FontWeight.Bold,
                                color = if (isSelected) MaterialTheme.colorScheme.onPrimary
                                else MaterialTheme.colorScheme.onSurface
                            )
                        }
                    }
                }
            }
        }

        // Reading language selector
        Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
            Label("Reading language")
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(Style.sm)) {
                languages.forEach { lang ->
                    val sub = when (lang) {
                        EN -> "English only"
                        OR -> "ଓଡ଼ିଆ only"
                        else -> "Side by side"
                    }
                    LargeOptionTile(
                        title = lang,
                        subtitle = sub,
                        selected = p.language == lang,
                        modifier = Modifier.weight(1f),
                        onClick = { model.edit { it.copy(language = lang) } }
                    )
                }
            }
        }
    }
}

@Composable
private fun LargeOptionTile(
    title: String,
    subtitle: String,
    selected: Boolean,
    modifier: Modifier = Modifier,
    onClick: () -> Unit
) {
    val isOdia = containsOdia(title)
    Surface(
        modifier = modifier
            .heightIn(min = 58.dp)
            .clip(Style.radiusMd)
            .semantics { this.selected = selected }
            .clickable(onClick = onClick),
        shape = Style.radiusMd,
        color = if (selected) MaterialTheme.colorScheme.primaryContainer
        else MaterialTheme.colorScheme.surface,
        border = BorderStroke(
            if (selected) 1.5.dp else 1.dp,
            if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.vidya.border
        )
    ) {
        Column(
            modifier = Modifier.padding(horizontal = Style.md, vertical = Style.sm + 2.dp),
            verticalArrangement = Arrangement.spacedBy(2.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Text(
                text = title,
                style = MaterialTheme.typography.titleSmall.copy(
                    fontFamily = if (isOdia) OdiaSans else VidyaSans,
                    letterSpacing = 0.sp,
                    fontWeight = FontWeight.Bold
                ),
                color = if (selected) MaterialTheme.colorScheme.onPrimaryContainer
                else MaterialTheme.colorScheme.onSurface,
                maxLines = 1
            )
            Text(
                text = subtitle,
                style = MaterialTheme.typography.labelSmall.copy(
                    fontFamily = if (containsOdia(subtitle)) OdiaSans else VidyaSans,
                    letterSpacing = 0.sp
                ),
                color = if (selected) MaterialTheme.colorScheme.onPrimaryContainer.copy(alpha = 0.85f)
                else MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1
            )
        }
    }
}
