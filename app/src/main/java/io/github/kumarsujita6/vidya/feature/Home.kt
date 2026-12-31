package io.github.kumarsujita6.vidya.feature

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.kumarsujita6.vidya.R
import io.github.kumarsujita6.vidya.Shelf
import io.github.kumarsujita6.vidya.domain.ChapterMetadata
import io.github.kumarsujita6.vidya.domain.OR
import io.github.kumarsujita6.vidya.domain.RESUME_TARGET
import io.github.kumarsujita6.vidya.domain.resolveLocalized
import java.time.LocalTime

@Composable
fun Home(
    s: Shelf,
    selectTab: (String) -> Unit,
    openChapter: (chapterId: String, blockId: String) -> Unit,
    openSubjectInLibrary: (String) -> Unit,
    openSearchInLibrary: () -> Unit
) {
    val p = s.prefs
    val palette = MaterialTheme.vidya
    val primaryPos = s.primaryPosition()
    val primaryMeta = s.primaryChapterMeta()
    val visibleBookmarks = s.visibleBookmarks()

    val greeting = when (LocalTime.now().hour) {
        in 5..11 -> "Good morning"
        in 12..16 -> "Good afternoon"
        else -> "Good evening"
    }

    val classSummary = if (p.teacher && p.effectiveGrades().size > 1) {
        "Classes ${p.effectiveGrades().sorted().joinToString(", ")}"
    } else {
        "Class ${p.grade}"
    }

    val totalSubjectCounts = s.catalogue.entries.groupingBy { it.subject }.eachCount()
    val frequentSubjects = s.recent
        .mapNotNull { pos -> s.catalogue.find(pos.chapter)?.subject }
        .distinct()

    Page(topPadding = Style.lg, verticalSpacing = Style.xl) {
        // Compact header bar
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(Style.sm)
        ) {
            Brand(compact = true)
            Spacer(Modifier.weight(1f))
            MetaChip(
                text = if (p.teacher) "Teacher" else "Student",
                accent = if (p.teacher) MaterialTheme.colorScheme.secondary else MaterialTheme.colorScheme.primary,
                container = if (p.teacher) MaterialTheme.colorScheme.secondaryContainer else MaterialTheme.colorScheme.primaryContainer
            )
            Surface(
                modifier = Modifier
                    .size(Style.minTouch)
                    .clip(CircleShape)
                    .clickable(onClick = openSearchInLibrary),
                shape = CircleShape,
                color = MaterialTheme.colorScheme.surface,
                border = BorderStroke(1.dp, palette.border)
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Icon(
                        Icons.Default.Search,
                        contentDescription = "Search library",
                        modifier = Modifier.size(21.dp),
                        tint = MaterialTheme.colorScheme.onSurface
                    )
                }
            }
        }

        // Greeting
        Column(verticalArrangement = Arrangement.spacedBy(Style.xs)) {
            Title(greeting)
            Text(
                text = "${p.board}  ·  $classSummary  ·  ${p.language}",
                style = MaterialTheme.typography.bodyMedium.copy(
                    fontFamily = if (p.language == OR) OdiaSans else VidyaSans,
                    letterSpacing = 0.sp
                ),
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }

        // Primary Continue / First-Run Card
        if (primaryMeta != null && primaryPos != null) {
            val sectionMap = s.activeSectionTitles[primaryMeta.id].orEmpty()
            val currentTopic = if (sectionMap.isNotEmpty()) resolveLocalized(sectionMap, p.language) else ""
            ContinueCard(
                meta = primaryMeta,
                language = p.language,
                percent = primaryPos.percent,
                currentTopic = currentTopic,
                isTeacher = p.teacher,
                onResume = { openChapter(primaryMeta.id, RESUME_TARGET) }
            )
        } else if (primaryMeta != null) {
            FirstRunHeroCard(
                catalogueCount = s.catalogue.entries.size,
                featured = primaryMeta,
                language = p.language,
                onStart = { openChapter(primaryMeta.id, RESUME_TARGET) },
                onBrowse = { selectTab("Library") }
            )
        }

        // Quick access row
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(Style.sm + 2.dp)
        ) {
            QuickActionCard(
                title = "Library",
                subtitle = "${s.catalogue.entries.size} ready",
                iconRes = R.drawable.ic_nav_library,
                modifier = Modifier.weight(1f),
                onClick = { selectTab("Library") }
            )
            QuickActionCard(
                title = "Practice",
                subtitle = "${s.catalogue.practiceChapters().size} quizzes",
                iconRes = R.drawable.ic_nav_practice,
                modifier = Modifier.weight(1f),
                onClick = { selectTab("Practice") }
            )
            QuickActionCard(
                title = "Saved",
                subtitle = if (visibleBookmarks.isEmpty()) "Empty" else "${visibleBookmarks.size} saved",
                iconRes = R.drawable.ic_bookmark,
                modifier = Modifier.weight(1f),
                onClick = { selectTab("Saved") }
            )
        }

        // Frequently used subjects (only when actual reading history exists)
        if (frequentSubjects.isNotEmpty()) {
            Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
                Label("Frequently used")
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(Style.sm)
                ) {
                    frequentSubjects.take(3).forEach { subj ->
                        val (accent, container) = subjectAccent(subj, palette.isDark)
                        Surface(
                            modifier = Modifier
                                .clip(Style.radiusMd)
                                .clickable { openSubjectInLibrary(subj) },
                            shape = Style.radiusMd,
                            color = container
                        ) {
                            Row(
                                modifier = Modifier
                                    .heightIn(min = 40.dp)
                                    .padding(horizontal = Style.md, vertical = Style.xs + 2.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(Style.sm)
                            ) {
                                Icon(
                                    painter = painterResource(subjectIconRes(subj)),
                                    contentDescription = null,
                                    modifier = Modifier.size(16.dp),
                                    tint = accent
                                )
                                Text(
                                    subj,
                                    style = MaterialTheme.typography.labelLarge,
                                    color = accent
                                )
                            }
                        }
                    }
                }
            }
        }

        // Recently accessed lessons (only when actual reading history exists)
        val recentEntries = s.recent.mapNotNull { pos ->
            s.catalogue.find(pos.chapter)?.let { pos to it }
        }.take(3)
        if (recentEntries.isNotEmpty()) {
            Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
                Label("Recently accessed")
                recentEntries.forEach { (pos, meta) ->
                    val (accent, container) = subjectAccent(meta.subject, palette.isDark)
                    Surface(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(Style.radiusMd)
                            .clickable { openChapter(meta.id, RESUME_TARGET) },
                        shape = Style.radiusMd,
                        color = MaterialTheme.colorScheme.surface,
                        border = BorderStroke(1.dp, palette.border)
                    ) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(Style.md),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(Style.md)
                        ) {
                            Box(
                                modifier = Modifier
                                    .size(40.dp)
                                    .background(container, Style.radiusSm),
                                contentAlignment = Alignment.Center
                            ) {
                                Icon(
                                    painter = painterResource(subjectIconRes(meta.subject)),
                                    contentDescription = null,
                                    modifier = Modifier.size(20.dp),
                                    tint = accent
                                )
                            }
                            Column(
                                modifier = Modifier.weight(1f),
                                verticalArrangement = Arrangement.spacedBy(2.dp)
                            ) {
                                ScriptText(
                                    text = meta.name(p.language),
                                    fontSize = 15.sp,
                                    weight = FontWeight.SemiBold,
                                    lineSpacingMultiplier = 1.3f,
                                    maxLines = 1
                                )
                                Text(
                                    text = "Class ${meta.grade} · ${meta.subject} · ${pos.percent}%",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis
                                )
                            }
                            Icon(
                                painter = painterResource(R.drawable.ic_chevron_right),
                                contentDescription = "Open",
                                modifier = Modifier.size(18.dp),
                                tint = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                    }
                }
            }
        }

        // Responsive Subject Grid
        Column(verticalArrangement = Arrangement.spacedBy(Style.sm + 2.dp)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Label("Subjects")
                Spacer(Modifier.weight(1f))
                TextButton(onClick = { selectTab("Library") }) {
                    Text("View all")
                }
            }
            BoxWithConstraints(Modifier.fillMaxWidth()) {
                val columns = if (maxWidth >= 560.dp) 3 else 2
                Column(verticalArrangement = Arrangement.spacedBy(Style.sm + 2.dp)) {
                    subjects.chunked(columns).forEach { rowSubjects ->
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(Style.sm + 2.dp)
                        ) {
                            rowSubjects.forEach { subj ->
                                val count = totalSubjectCounts[subj] ?: 0
                                SubjectTile(
                                    subject = subj,
                                    count = count,
                                    isDark = palette.isDark,
                                    modifier = Modifier.weight(1f),
                                    onClick = { openSubjectInLibrary(subj) }
                                )
                            }
                            repeat(columns - rowSubjects.size) {
                                Spacer(Modifier.weight(1f))
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ContinueCard(
    meta: ChapterMetadata,
    language: String,
    percent: Int,
    currentTopic: String,
    isTeacher: Boolean,
    onResume: () -> Unit
) {
    val palette = MaterialTheme.vidya
    val (accent, container) = subjectAccent(meta.subject, palette.isDark)
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = Style.radiusXl,
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, palette.border)
    ) {
        Column(
            modifier = Modifier.padding(Style.xl),
            verticalArrangement = Arrangement.spacedBy(Style.md)
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(Style.sm)
            ) {
                MetaChip(text = meta.subject, accent = accent, container = container)
                MetaChip(
                    text = "Class ${meta.grade}",
                    accent = MaterialTheme.colorScheme.onSurfaceVariant,
                    container = MaterialTheme.colorScheme.surfaceVariant
                )
                Spacer(Modifier.weight(1f))
                Text(
                    text = "$percent%",
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.primary
                )
            }
            Column(verticalArrangement = Arrangement.spacedBy(Style.xs)) {
                Text(
                    text = if (isTeacher) "Continue teaching" else "Continue reading",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.secondary
                )
                ScriptText(
                    text = meta.name(language),
                    fontSize = 21.sp,
                    isHeading = true,
                    lineSpacingMultiplier = 1.32f,
                    color = MaterialTheme.colorScheme.onSurface
                )
                if (currentTopic.isNotBlank()) {
                    ScriptText(
                        text = currentTopic,
                        fontSize = 14.sp,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        lineSpacingMultiplier = 1.35f,
                        maxLines = 1
                    )
                }
            }
            LinearProgressIndicator(
                progress = { (percent / 100f).coerceIn(0f, 1f) },
                modifier = Modifier.fillMaxWidth().height(6.dp).clip(RoundedCornerShape(4.dp)),
                trackColor = palette.border.copy(alpha = 0.6f)
            )
            Button(
                onClick = onResume,
                modifier = Modifier.fillMaxWidth().heightIn(min = Style.minTouch),
                shape = Style.radiusMd
            ) {
                Text("Resume lesson", fontWeight = FontWeight.SemiBold)
            }
        }
    }
}

@Composable
private fun FirstRunHeroCard(
    catalogueCount: Int,
    featured: ChapterMetadata,
    language: String,
    onStart: () -> Unit,
    onBrowse: () -> Unit
) {
    val palette = MaterialTheme.vidya
    val (accent, container) = subjectAccent(featured.subject, palette.isDark)
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = Style.radiusXl,
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, palette.border)
    ) {
        Column(
            modifier = Modifier.padding(Style.xl),
            verticalArrangement = Arrangement.spacedBy(Style.md)
        ) {
            Row(horizontalArrangement = Arrangement.spacedBy(Style.sm)) {
                MetaChip(text = featured.subject, accent = accent, container = container)
                MetaChip(
                    text = "Class ${featured.grade}",
                    accent = MaterialTheme.colorScheme.onSurfaceVariant,
                    container = MaterialTheme.colorScheme.surfaceVariant
                )
                if (featured.isDemo) {
                    MetaChip(
                        text = "Demo",
                        accent = MaterialTheme.colorScheme.secondary,
                        container = MaterialTheme.colorScheme.secondaryContainer
                    )
                }
            }
            Column(verticalArrangement = Arrangement.spacedBy(Style.xs)) {
                Text(
                    text = "Begin your first lesson",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.secondary
                )
                ScriptText(
                    text = featured.name(language),
                    fontSize = 21.sp,
                    isHeading = true,
                    lineSpacingMultiplier = 1.32f
                )
                val summary = featured.shortSummary(language)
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
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(Style.sm)) {
                Button(
                    onClick = onStart,
                    modifier = Modifier.weight(1f).heightIn(min = Style.minTouch),
                    shape = Style.radiusMd
                ) {
                    Text("Start reading", fontWeight = FontWeight.SemiBold)
                }
                if (catalogueCount > 1) {
                    OutlinedButton(
                        onClick = onBrowse,
                        modifier = Modifier.heightIn(min = Style.minTouch),
                        shape = Style.radiusMd
                    ) {
                        Text("All ($catalogueCount)")
                    }
                }
            }
        }
    }
}

@Composable
private fun QuickActionCard(
    title: String,
    subtitle: String,
    iconRes: Int,
    modifier: Modifier = Modifier,
    onClick: () -> Unit
) {
    Surface(
        modifier = modifier
            .heightIn(min = 82.dp)
            .clip(Style.radiusLg)
            .clickable(onClick = onClick),
        shape = Style.radiusLg,
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, MaterialTheme.vidya.border)
    ) {
        Column(
            modifier = Modifier.padding(Style.md),
            verticalArrangement = Arrangement.spacedBy(Style.xs)
        ) {
            Icon(
                painter = painterResource(iconRes),
                contentDescription = null,
                modifier = Modifier.size(20.dp),
                tint = MaterialTheme.colorScheme.primary
            )
            Text(
                text = title,
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.SemiBold,
                maxLines = 1
            )
            Text(
                text = subtitle,
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1
            )
        }
    }
}

@Composable
fun SubjectTile(
    subject: String,
    count: Int,
    isDark: Boolean,
    modifier: Modifier = Modifier,
    selected: Boolean = false,
    onClick: () -> Unit
) {
    val (accent, container) = subjectAccent(subject, isDark)
    val available = count > 0
    Surface(
        modifier = modifier
            .heightIn(min = 90.dp)
            .clip(Style.radiusLg)
            .clickable(onClick = onClick),
        shape = Style.radiusLg,
        color = if (selected) container else MaterialTheme.colorScheme.surface,
        border = BorderStroke(
            if (selected) 1.5.dp else 1.dp,
            if (selected) accent else MaterialTheme.vidya.border
        )
    ) {
        Column(
            modifier = Modifier.padding(Style.md),
            verticalArrangement = Arrangement.spacedBy(Style.sm)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Box(
                    modifier = Modifier
                        .size(36.dp)
                        .background(
                            if (available) container else MaterialTheme.colorScheme.surfaceVariant,
                            Style.radiusSm
                        ),
                    contentAlignment = Alignment.Center
                ) {
                    Icon(
                        painter = painterResource(subjectIconRes(subject)),
                        contentDescription = null,
                        modifier = Modifier.size(19.dp),
                        tint = if (available) accent else MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                if (available) {
                    MetaChip(
                        text = "$count",
                        accent = accent,
                        container = container
                    )
                }
            }
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(
                    text = subject,
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold,
                    color = if (available) MaterialTheme.colorScheme.onSurface
                    else MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
                Text(
                    text = when {
                        count == 1 -> "1 lesson"
                        count > 1 -> "$count lessons"
                        else -> "Not yet added"
                    },
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 1
                )
            }
        }
    }
}
