package io.github.kumarsujita6.vidya.feature

import android.content.Intent
import androidx.core.net.toUri
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.kumarsujita6.vidya.BuildConfig
import io.github.kumarsujita6.vidya.LibraryModel
import io.github.kumarsujita6.vidya.R
import io.github.kumarsujita6.vidya.data.Options
import io.github.kumarsujita6.vidya.domain.OR
import io.github.kumarsujita6.vidya.domain.languages
import kotlin.math.abs

@Composable
fun Settings(
    p: Options,
    model: LibraryModel,
    onRequestImport: () -> Unit
) {
    val context = LocalContext.current
    val selectedGrades = p.effectiveGrades()

    Page(topPadding = Style.lg, verticalSpacing = Style.xl) {
        Title("Settings")

        // 1. Learning preferences
        SettingsGroup(title = "Learning preferences") {
            SettingsRowHeader(
                iconRes = if (p.teacher) R.drawable.ic_role_teacher else R.drawable.ic_role_student,
                title = "Mode",
                subtitle = if (p.teacher) "Teacher tips and Teach Mode enabled" else "Student reading and practice view"
            )
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(Style.sm)) {
                listOf(true to "Teacher", false to "Student").forEach { (isTeacher, label) ->
                    FilterChip(
                        selected = p.teacher == isTeacher,
                        onClick = { model.edit { it.copy(teacher = isTeacher) } },
                        label = { Text(label) },
                        modifier = Modifier.weight(1f).heightIn(min = Style.minTouch)
                    )
                }
            }
            HorizontalDivider(color = MaterialTheme.vidya.border.copy(alpha = 0.7f))

            Text("Curriculum", style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.secondary)
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(Style.sm)) {
                boards.forEach { board ->
                    FilterChip(
                        selected = p.board == board,
                        onClick = { model.edit { it.copy(board = board) } },
                        label = { Text(board) },
                        modifier = Modifier.weight(1f).heightIn(min = Style.minTouch)
                    )
                }
            }
            HorizontalDivider(color = MaterialTheme.vidya.border.copy(alpha = 0.7f))

            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(
                    if (p.teacher) "Classes you teach" else "Class",
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.secondary
                )
                Spacer(Modifier.weight(1f))
                if (p.teacher) {
                    Text(
                        "${selectedGrades.size} selected",
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(Style.xs + 2.dp)) {
                grades.forEach { g ->
                    val active = g in selectedGrades
                    FilterChip(
                        selected = active,
                        onClick = {
                            if (p.teacher) {
                                val next = if (active && selectedGrades.size > 1) selectedGrades - g else selectedGrades + g
                                model.edit { it.copy(teacherGrades = next, grade = next.minOrNull() ?: g) }
                            } else {
                                model.edit { it.copy(grade = g, teacherGrades = emptySet()) }
                            }
                        },
                        label = { Text("$g") },
                        modifier = Modifier.weight(1f).heightIn(min = Style.minTouch)
                    )
                }
            }
        }

        // 2. Reading preferences
        SettingsGroup(title = "Reading preferences") {
            SettingsRowHeader(
                iconRes = R.drawable.ic_translate,
                title = "Content language",
                subtitle = "Default language for chapters and search"
            )
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(Style.sm)) {
                languages.forEach { lang ->
                    FilterChip(
                        selected = p.language == lang,
                        onClick = { model.edit { it.copy(language = lang) } },
                        label = {
                            Text(
                                lang,
                                style = MaterialTheme.typography.labelMedium.copy(
                                    fontFamily = if (lang == OR) OdiaSans else VidyaSans,
                                    letterSpacing = 0.sp
                                )
                            )
                        },
                        modifier = Modifier.weight(1f).heightIn(min = Style.minTouch)
                    )
                }
            }
            HorizontalDivider(color = MaterialTheme.vidya.border.copy(alpha = 0.7f))

            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text("Text size", style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f))
                OutlinedButton(
                    onClick = { model.edit { it.copy(size = (it.size - 1).coerceAtLeast(14)) } },
                    enabled = p.size > 14,
                    modifier = Modifier.heightIn(min = Style.minTouch),
                    contentPadding = PaddingValues(horizontal = 14.dp)
                ) { Text("A−", fontWeight = FontWeight.Bold) }
                Text(
                    " ${p.size} sp ",
                    style = MaterialTheme.typography.labelLarge,
                    modifier = Modifier.padding(horizontal = Style.xs)
                )
                OutlinedButton(
                    onClick = { model.edit { it.copy(size = (it.size + 1).coerceAtMost(28)) } },
                    enabled = p.size < 28,
                    modifier = Modifier.heightIn(min = Style.minTouch),
                    contentPadding = PaddingValues(horizontal = 14.dp)
                ) { Text("A+", fontWeight = FontWeight.Bold) }
            }

            Surface(
                shape = Style.radiusSm,
                color = MaterialTheme.colorScheme.background,
                modifier = Modifier.fillMaxWidth()
            ) {
                Text(
                    text = if (p.language == OR) "ମିଶ୍ରଣରେ ଉପାଦାନଗୁଡ଼ିକର ଅନୁପାତ ବଦଳିପାରେ।"
                    else "A mixture need not have one fixed recipe.",
                    modifier = Modifier.padding(Style.sm + 2.dp),
                    style = readingTextStyle(
                        sizeSp = p.size.toFloat(),
                        lineSpacingMultiplier = p.lineSpacing,
                        isOdia = p.language == OR,
                        color = MaterialTheme.colorScheme.onBackground
                    )
                )
            }

            HorizontalDivider(color = MaterialTheme.vidya.border.copy(alpha = 0.7f))
            Text("Line spacing", style = MaterialTheme.typography.titleSmall)
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(Style.sm)) {
                listOf(1.5f to "Compact", 1.65f to "Comfortable", 1.85f to "Relaxed").forEach { (v, label) ->
                    FilterChip(
                        selected = abs(p.lineSpacing - v) < 0.06f,
                        onClick = { model.edit { it.copy(lineSpacing = v) } },
                        label = { Text(label) },
                        modifier = Modifier.weight(1f).heightIn(min = Style.minTouch)
                    )
                }
            }
            HorizontalDivider(color = MaterialTheme.vidya.border.copy(alpha = 0.7f))

            SettingsSwitchRow(
                iconRes = R.drawable.ic_sun,
                title = "Keep screen awake",
                subtitle = "Prevent sleep while reading lessons",
                checked = p.awake,
                onCheckedChange = { v -> model.edit { it.copy(awake = v) } }
            )
        }

        // 3. Appearance
        SettingsGroup(title = "Appearance") {
            Text("Theme", style = MaterialTheme.typography.titleSmall)
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(Style.sm)) {
                listOf("System", "Light", "Dark").forEach { mode ->
                    FilterChip(
                        selected = p.theme == mode,
                        onClick = { model.edit { it.copy(theme = mode) } },
                        label = { Text(mode) },
                        modifier = Modifier.weight(1f).heightIn(min = Style.minTouch)
                    )
                }
            }
            HorizontalDivider(color = MaterialTheme.vidya.border.copy(alpha = 0.7f))
            SettingsSwitchRow(
                iconRes = R.drawable.ic_tune,
                title = "Reduce animations",
                subtitle = "Use simpler transitions across the app",
                checked = p.reduceMotion,
                onCheckedChange = { v -> model.edit { it.copy(reduceMotion = v) } }
            )
        }

        // 4. Teaching tools
        SettingsGroup(title = "Teaching tools") {
            SettingsSwitchRow(
                iconRes = R.drawable.ic_teach,
                title = "Start Teach Mode with notes hidden",
                subtitle = "Hide teacher tips by default when presenting",
                checked = p.hideTeacherNotes,
                onCheckedChange = { v -> model.edit { it.copy(hideTeacherNotes = v) } }
            )
            HorizontalDivider(color = MaterialTheme.vidya.border.copy(alpha = 0.7f))
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = Style.minTouch)
                    .clip(Style.radiusSm)
                    .clickable(onClick = onRequestImport)
                    .padding(vertical = Style.xs),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(Style.md)
            ) {
                Icon(
                    painter = painterResource(R.drawable.ic_import),
                    contentDescription = null,
                    modifier = Modifier.size(22.dp),
                    tint = MaterialTheme.colorScheme.primary
                )
                Column(Modifier.weight(1f)) {
                    Text("Import local chapter", style = MaterialTheme.typography.titleSmall)
                    Text(
                        "Load a validated schema-v1 JSON lesson offline",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                Icon(
                    painter = painterResource(R.drawable.ic_chevron_right),
                    contentDescription = null,
                    modifier = Modifier.size(18.dp),
                    tint = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }

        // 5. About VIDYA
        SettingsGroup(title = "About VIDYA") {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(Style.md)
            ) {
                Image(
                    painter = painterResource(R.drawable.book),
                    contentDescription = "VIDYA logo",
                    modifier = Modifier
                        .size(44.dp)
                        .background(Color(0xFF27246A), RoundedCornerShape(12.dp))
                        .padding(2.dp)
                )
                Column {
                    Text(
                        "VIDYA ${BuildConfig.VERSION_NAME}",
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.Bold
                    )
                    Text(
                        "Build ${BuildConfig.VERSION_CODE}  ·  Offline-first",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
            Text(
                "Learn deeply. Teach confidently. Open-source under Apache License 2.0. Bundled fonts (Plus Jakarta Sans, Noto Sans Oriya, Noto Serif Oriya) are SIL OFL 1.1 licensed.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Text(
                "Bundled lessons are original demonstrations awaiting independent academic and Odia review. All bookmarks, progress, and quiz attempts remain privately on this device.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            HorizontalDivider(color = MaterialTheme.vidya.border.copy(alpha = 0.7f))
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = Style.minTouch)
                    .clip(Style.radiusSm)
                    .clickable {
                        runCatching {
                            val url = context.getString(R.string.github_url)
                            context.startActivity(Intent(Intent.ACTION_VIEW, url.toUri()))
                        }
                    }
                    .padding(vertical = Style.xs),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(Style.md)
            ) {
                Icon(
                    painter = painterResource(R.drawable.ic_open_external),
                    contentDescription = null,
                    modifier = Modifier.size(20.dp),
                    tint = MaterialTheme.colorScheme.primary
                )
                Column(Modifier.weight(1f)) {
                    Text("Source repository on GitHub", style = MaterialTheme.typography.titleSmall)
                    Text(
                        "github.com/kumarsujita6/vidya",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.primary
                    )
                }
            }
        }
    }
}

@Composable
private fun SettingsGroup(
    title: String,
    content: @Composable ColumnScope.() -> Unit
) {
    Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
        Label(title)
        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = Style.radiusLg,
            color = MaterialTheme.colorScheme.surface,
            border = BorderStroke(1.dp, MaterialTheme.vidya.border)
        ) {
            Column(
                modifier = Modifier.padding(Style.lg),
                verticalArrangement = Arrangement.spacedBy(Style.md),
                content = content
            )
        }
    }
}

@Composable
private fun SettingsRowHeader(
    iconRes: Int,
    title: String,
    subtitle: String
) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(Style.md)
    ) {
        Icon(
            painter = painterResource(iconRes),
            contentDescription = null,
            modifier = Modifier.size(20.dp),
            tint = MaterialTheme.colorScheme.primary
        )
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.titleSmall)
            Text(subtitle, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
private fun SettingsSwitchRow(
    iconRes: Int,
    title: String,
    subtitle: String,
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit
) {
    Row(
        modifier = Modifier.fillMaxWidth().heightIn(min = Style.minTouch),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(Style.md)
    ) {
        Icon(
            painter = painterResource(iconRes),
            contentDescription = null,
            modifier = Modifier.size(20.dp),
            tint = MaterialTheme.colorScheme.primary
        )
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.titleSmall)
            Text(subtitle, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Switch(checked = checked, onCheckedChange = onCheckedChange)
    }
}
