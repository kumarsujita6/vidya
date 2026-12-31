package io.github.kumarsujita6.vidya.feature

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.kumarsujita6.vidya.LibraryModel
import io.github.kumarsujita6.vidya.R
import io.github.kumarsujita6.vidya.data.Options
import io.github.kumarsujita6.vidya.domain.*
import kotlin.math.roundToInt

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ContentsBottomSheet(
    chapter: Chapter,
    headings: List<Pair<Int, Block>>,
    currentSectionId: String?,
    percent: Int,
    language: String,
    onJump: (Int) -> Unit,
    onDismiss: () -> Unit
) {
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        containerColor = MaterialTheme.colorScheme.surface,
        dragHandle = { BottomSheetDefaults.DragHandle() }
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = Style.xl)
                .padding(bottom = Style.xxl)
                .verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(Style.md)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(Style.md)
            ) {
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Label(contentPhrase(language, "Contents", "ସୂଚୀପତ୍ର"))
                    ScriptText(
                        text = chapter.name(language),
                        fontSize = 19.sp,
                        isHeading = true,
                        maxLines = 2
                    )
                }
                MetaChip(
                    text = "$percent%",
                    accent = MaterialTheme.colorScheme.primary,
                    container = MaterialTheme.colorScheme.primaryContainer
                )
            }
            LinearProgressIndicator(
                progress = { (percent / 100f).coerceIn(0f, 1f) },
                modifier = Modifier.fillMaxWidth().height(5.dp).clip(RoundedCornerShape(4.dp))
            )
            HorizontalDivider(color = MaterialTheme.vidya.border)
            if (headings.isEmpty()) {
                ScriptText(
                    text = contentPhrase(language, "No section headings in this chapter.", "ଏହି ଅଧ୍ୟାୟରେ କୌଣସି ଶୀର୍ଷକ ନାହିଁ।"),
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            } else {
                headings.forEachIndexed { number, (listIndex, heading) ->
                    val isCurrent = heading.id == currentSectionId
                    Surface(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(Style.radiusMd)
                            .clickable { onJump(listIndex) },
                        shape = Style.radiusMd,
                        color = if (isCurrent) MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.7f)
                        else MaterialTheme.colorScheme.surface
                    ) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .heightIn(min = Style.minTouch)
                                .padding(horizontal = Style.md, vertical = Style.sm + 2.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(Style.md)
                        ) {
                            Box(
                                modifier = Modifier
                                    .size(28.dp)
                                    .background(
                                        if (isCurrent) MaterialTheme.colorScheme.primary
                                        else MaterialTheme.colorScheme.surfaceVariant,
                                        CircleShape
                                    ),
                                contentAlignment = Alignment.Center
                            ) {
                                Text(
                                    text = "${number + 1}",
                                    style = MaterialTheme.typography.labelMedium,
                                    color = if (isCurrent) MaterialTheme.colorScheme.onPrimary
                                    else MaterialTheme.colorScheme.onSurfaceVariant,
                                    fontWeight = FontWeight.Bold
                                )
                            }
                            ScriptText(
                                text = heading.title(language),
                                modifier = Modifier.weight(1f),
                                fontSize = 15.sp,
                                weight = if (isCurrent) FontWeight.Bold else FontWeight.Medium,
                                color = if (isCurrent) MaterialTheme.colorScheme.onPrimaryContainer
                                else MaterialTheme.colorScheme.onSurface,
                                lineSpacingMultiplier = 1.45f
                            )
                            if (isCurrent) {
                                MetaChip(
                                    text = contentPhrase(language, "Now", "ବର୍ତ୍ତମାନ"),
                                    accent = MaterialTheme.colorScheme.onPrimary,
                                    container = MaterialTheme.colorScheme.primary
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AppearanceBottomSheet(
    prefs: Options,
    model: LibraryModel,
    focus: Boolean,
    onToggleFocus: (Boolean) -> Unit,
    onDismiss: () -> Unit
) {
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        containerColor = MaterialTheme.colorScheme.surface,
        dragHandle = { BottomSheetDefaults.DragHandle() }
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = Style.xl)
                .padding(bottom = Style.xxl)
                .verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(Style.lg)
        ) {
            Text(
                text = contentPhrase(prefs.language, "Reading appearance", "ପଠନ ରୂପରେଖା"),
                style = MaterialTheme.typography.titleLarge
            )

            // Live reading preview
            Surface(
                shape = Style.radiusMd,
                color = MaterialTheme.colorScheme.background,
                border = BorderStroke(1.dp, MaterialTheme.vidya.border),
                modifier = Modifier.fillMaxWidth()
            ) {
                Column(
                    Modifier.padding(Style.md),
                    verticalArrangement = Arrangement.spacedBy(Style.xs)
                ) {
                    if (prefs.language == EN || prefs.language == BOTH) {
                        Text(
                            text = "Clear water is not always pure.",
                            style = readingTextStyle(
                                sizeSp = prefs.size.toFloat(),
                                lineSpacingMultiplier = prefs.lineSpacing,
                                isOdia = false,
                                color = MaterialTheme.colorScheme.onBackground
                            )
                        )
                    }
                    if (prefs.language == OR || prefs.language == BOTH) {
                        Text(
                            text = "ସ୍ୱଚ୍ଛ ପାଣି ସବୁବେଳେ ଶୁଦ୍ଧ ହୋଇ ନ ଥାଏ।",
                            style = readingTextStyle(
                                sizeSp = prefs.size.toFloat(),
                                lineSpacingMultiplier = prefs.lineSpacing,
                                isOdia = true,
                                color = MaterialTheme.colorScheme.onBackground
                            )
                        )
                    }
                }
            }

            // Language selector
            Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
                Label("Language")
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(Style.sm)
                ) {
                    languages.forEach { lang ->
                        val selected = prefs.language == lang
                        Surface(
                            modifier = Modifier
                                .weight(1f)
                                .heightIn(min = Style.minTouch)
                                .clip(Style.radiusMd)
                                .clickable { model.edit { it.copy(language = lang) } },
                            shape = Style.radiusMd,
                            color = if (selected) MaterialTheme.colorScheme.primaryContainer
                            else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.6f),
                            border = if (selected) BorderStroke(1.5.dp, MaterialTheme.colorScheme.primary)
                            else null
                        ) {
                            Box(contentAlignment = Alignment.Center, modifier = Modifier.padding(horizontal = 8.dp)) {
                                Text(
                                    text = lang,
                                    style = MaterialTheme.typography.labelLarge.copy(
                                        fontFamily = if (lang == OR) OdiaSans else VidyaSans,
                                        letterSpacing = 0.sp
                                    ),
                                    color = if (selected) MaterialTheme.colorScheme.onPrimaryContainer
                                    else MaterialTheme.colorScheme.onSurface
                                )
                            }
                        }
                    }
                }
            }

            // Font size slider + steppers
            Column(verticalArrangement = Arrangement.spacedBy(Style.xs)) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Label("Text size")
                    Spacer(Modifier.weight(1f))
                    Text(
                        text = if (prefs.language == OR) "Odia ${prefs.size + 1} sp"
                        else if (prefs.language == BOTH) "EN ${prefs.size} · OR ${prefs.size + 1} sp"
                        else "${prefs.size} sp",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(Style.sm)
                ) {
                    OutlinedButton(
                        onClick = { model.edit { it.copy(size = (it.size - 1).coerceAtLeast(14)) } },
                        enabled = prefs.size > 14,
                        modifier = Modifier.heightIn(min = Style.minTouch),
                        contentPadding = PaddingValues(horizontal = 14.dp)
                    ) { Text("A−", fontWeight = FontWeight.Bold) }
                    Slider(
                        value = prefs.size.toFloat(),
                        onValueChange = { v -> model.edit { it.copy(size = v.roundToInt().coerceIn(14, 28)) } },
                        valueRange = 14f..28f,
                        steps = 13,
                        modifier = Modifier.weight(1f)
                    )
                    OutlinedButton(
                        onClick = { model.edit { it.copy(size = (it.size + 1).coerceAtMost(28)) } },
                        enabled = prefs.size < 28,
                        modifier = Modifier.heightIn(min = Style.minTouch),
                        contentPadding = PaddingValues(horizontal = 14.dp)
                    ) { Text("A+", fontWeight = FontWeight.Bold) }
                }
            }

            // Line spacing presets
            Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
                Label("Line spacing")
                val presets = listOf(
                    1.5f to "Compact",
                    1.65f to "Comfortable",
                    1.85f to "Relaxed"
                )
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(Style.sm)) {
                    presets.forEach { (value, label) ->
                        val selected = kotlin.math.abs(prefs.lineSpacing - value) < 0.06f
                        FilterChip(
                            selected = selected,
                            onClick = { model.edit { it.copy(lineSpacing = value) } },
                            label = { Text(label) },
                            modifier = Modifier.weight(1f).heightIn(min = Style.minTouch)
                        )
                    }
                }
            }

            // Theme
            Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
                Label("Theme")
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(Style.sm)) {
                    listOf("System", "Light", "Dark").forEach { mode ->
                        FilterChip(
                            selected = prefs.theme == mode,
                            onClick = { model.edit { it.copy(theme = mode) } },
                            label = { Text(mode) },
                            modifier = Modifier.weight(1f).heightIn(min = Style.minTouch)
                        )
                    }
                }
            }

            HorizontalDivider(color = MaterialTheme.vidya.border)

            SheetToggleRow(
                title = "Focus mode",
                subtitle = "Hide toolbar while reading",
                checked = focus,
                onCheckedChange = onToggleFocus
            )
            SheetToggleRow(
                title = "Keep screen awake",
                subtitle = "Prevent screen sleep in the reader",
                checked = prefs.awake,
                onCheckedChange = { v -> model.edit { it.copy(awake = v) } }
            )
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun BlockActionsBottomSheet(
    block: Block,
    chapterTitle: String,
    language: String,
    isBookmarked: Boolean,
    isTranslationRevealed: Boolean,
    hasOppositeLanguage: Boolean,
    onToggleBookmark: () -> Unit,
    onCopy: () -> Unit,
    onToggleTranslation: () -> Unit,
    onOpenOptions: () -> Unit,
    onDismiss: () -> Unit
) {
    val label = educationalBlockLabel(block.type, language)
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        containerColor = MaterialTheme.colorScheme.surface,
        dragHandle = { BottomSheetDefaults.DragHandle() }
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = Style.xl)
                .padding(bottom = Style.xxl),
            verticalArrangement = Arrangement.spacedBy(Style.xs)
        ) {
            if (label.isNotEmpty()) Label(label)
            else Label(chapterTitle)
            ScriptText(
                text = block.title(language),
                fontSize = 14.sp,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 2
            )
            Spacer(Modifier.height(Style.sm))
            ActionSheetItem(
                iconRes = if (isBookmarked) R.drawable.ic_bookmark_filled else R.drawable.ic_bookmark,
                title = if (isBookmarked) {
                    contentPhrase(language, "Remove bookmark", "ସଂରକ୍ଷଣ ହଟାନ୍ତୁ")
                } else {
                    contentPhrase(language, "Bookmark passage", "ସଂରକ୍ଷଣ କରନ୍ତୁ")
                },
                onClick = { onToggleBookmark(); onDismiss() }
            )
            ActionSheetItem(
                iconRes = R.drawable.ic_copy,
                title = contentPhrase(language, "Copy text", "ଲେଖା କପି କରନ୍ତୁ"),
                onClick = { onCopy(); onDismiss() }
            )
            if (hasOppositeLanguage) {
                val otherName = if (language == EN) "ଓଡ଼ିଆ" else "English"
                ActionSheetItem(
                    iconRes = R.drawable.ic_translate,
                    title = if (isTranslationRevealed) "Hide $otherName" else "Show $otherName",
                    onClick = { onToggleTranslation(); onDismiss() }
                )
            }
            ActionSheetItem(
                iconRes = R.drawable.ic_tune,
                title = contentPhrase(language, "Reading options", "ପଠନ ବିକଳ୍ପ"),
                onClick = { onDismiss(); onOpenOptions() }
            )
        }
    }
}

@Composable
private fun ActionSheetItem(
    iconRes: Int,
    title: String,
    onClick: () -> Unit
) {
    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .clip(Style.radiusMd)
            .clickable(onClick = onClick),
        shape = Style.radiusMd,
        color = MaterialTheme.colorScheme.surface
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = Style.minTouch)
                .padding(horizontal = Style.md, vertical = Style.sm),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(Style.md)
        ) {
            Icon(
                painter = painterResource(iconRes),
                contentDescription = null,
                modifier = Modifier.size(20.dp),
                tint = MaterialTheme.colorScheme.primary
            )
            ScriptText(
                text = title,
                fontSize = 15.sp,
                weight = FontWeight.Medium,
                color = MaterialTheme.colorScheme.onSurface
            )
        }
    }
}

@Composable
private fun SheetToggleRow(
    title: String,
    subtitle: String,
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = Style.minTouch),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(Style.md)
    ) {
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.titleSmall)
            Text(subtitle, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Switch(checked = checked, onCheckedChange = onCheckedChange)
    }
}
