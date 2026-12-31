package io.github.kumarsujita6.vidya.feature

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.kumarsujita6.vidya.LibraryModel
import io.github.kumarsujita6.vidya.R
import io.github.kumarsujita6.vidya.Shelf
import kotlinx.coroutines.launch

@Composable
fun Saved(
    s: Shelf,
    model: LibraryModel,
    openChapter: (chapterId: String, blockId: String) -> Unit,
    openLibrary: () -> Unit
) {
    val p = s.prefs
    val palette = MaterialTheme.vidya
    val scope = rememberCoroutineScope()
    val snackbarHost = remember { SnackbarHostState() }
    val visible = remember(s.saved, s.bookmarkDetails, p.teacher) { s.visibleBookmarks() }
    val grouped = remember(visible) { visible.groupBy { it.chapter } }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        snackbarHost = { SnackbarHost(snackbarHost) }
    ) { innerPadding ->
        Box(Modifier.padding(innerPadding).fillMaxSize()) {
            Page(topPadding = Style.lg, verticalSpacing = Style.lg) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Title("Saved", Modifier.weight(1f))
                    if (visible.isNotEmpty()) {
                        MetaChip(
                            text = "${visible.size}",
                            accent = MaterialTheme.colorScheme.primary,
                            container = MaterialTheme.colorScheme.primaryContainer
                        )
                    }
                }

                if (visible.isEmpty()) {
                    Surface(
                        modifier = Modifier.fillMaxWidth(),
                        shape = Style.radiusXl,
                        color = MaterialTheme.colorScheme.surface,
                        border = BorderStroke(1.dp, palette.border)
                    ) {
                        Column(
                            modifier = Modifier.padding(Style.xxl),
                            horizontalAlignment = Alignment.CenterHorizontally,
                            verticalArrangement = Arrangement.spacedBy(Style.md)
                        ) {
                            Box(
                                modifier = Modifier
                                    .size(56.dp)
                                    .background(MaterialTheme.colorScheme.primaryContainer, CircleShape),
                                contentAlignment = Alignment.Center
                            ) {
                                Icon(
                                    painter = painterResource(R.drawable.ic_bookmark),
                                    contentDescription = null,
                                    modifier = Modifier.size(26.dp),
                                    tint = MaterialTheme.colorScheme.primary
                                )
                            }
                            Text(
                                "No saved passages yet",
                                style = MaterialTheme.typography.titleLarge
                            )
                            Text(
                                "Tap or press-and-hold any passage in the reader to bookmark definitions, examples, or revision points.",
                                style = MaterialTheme.typography.bodyMedium,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                            Button(
                                onClick = openLibrary,
                                shape = Style.radiusMd,
                                modifier = Modifier.heightIn(min = Style.minTouch)
                            ) {
                                Text("Browse library")
                            }
                        }
                    }
                } else {
                    grouped.forEach { (chapterId, marks) ->
                        val meta = s.catalogue.find(chapterId)
                        val (accent, container) = subjectAccent(meta?.subject.orEmpty(), palette.isDark)
                        Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(Style.sm)
                            ) {
                                if (meta != null) {
                                    MetaChip(text = meta.subject, accent = accent, container = container)
                                    MetaChip(
                                        text = "Class ${meta.grade}",
                                        accent = MaterialTheme.colorScheme.onSurfaceVariant,
                                        container = MaterialTheme.colorScheme.surfaceVariant
                                    )
                                }
                                Spacer(Modifier.weight(1f))
                                Text(
                                    "${marks.size} saved",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                            }
                            if (meta != null) {
                                ScriptText(
                                    text = meta.name(p.language),
                                    fontSize = 17.sp,
                                    isHeading = true,
                                    lineSpacingMultiplier = 1.3f
                                )
                            }
                            marks.forEach { mark ->
                                val detail = s.bookmarkDetails["${mark.chapter}:${mark.block}"]
                                val typeLabel = detail?.let { educationalBlockLabel(it.blockType, p.language) }.orEmpty()
                                Surface(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clip(Style.radiusLg)
                                        .clickable { openChapter(mark.chapter, mark.block) },
                                    shape = Style.radiusLg,
                                    color = MaterialTheme.colorScheme.surface,
                                    border = BorderStroke(1.dp, palette.border)
                                ) {
                                    Column(
                                        modifier = Modifier.padding(Style.lg),
                                        verticalArrangement = Arrangement.spacedBy(Style.sm)
                                    ) {
                                        Row(
                                            modifier = Modifier.fillMaxWidth(),
                                            verticalAlignment = Alignment.CenterVertically
                                        ) {
                                            Icon(
                                                painter = painterResource(R.drawable.ic_bookmark_filled),
                                                contentDescription = null,
                                                modifier = Modifier.size(16.dp),
                                                tint = MaterialTheme.colorScheme.primary
                                            )
                                            Spacer(Modifier.width(Style.xs + 2.dp))
                                            if (typeLabel.isNotEmpty()) {
                                                Text(
                                                    text = typeLabel,
                                                    style = MaterialTheme.typography.labelMedium.copy(
                                                        fontFamily = if (containsOdia(typeLabel)) OdiaSans else VidyaSans,
                                                        letterSpacing = 0.sp,
                                                        fontWeight = FontWeight.SemiBold
                                                    ),
                                                    color = MaterialTheme.colorScheme.secondary
                                                )
                                            }
                                            Spacer(Modifier.weight(1f))
                                            IconButton(
                                                onClick = {
                                                    model.removeBookmark(mark)
                                                    scope.launch {
                                                        snackbarHost.currentSnackbarData?.dismiss()
                                                        val res = snackbarHost.showSnackbar(
                                                            message = contentPhrase(p.language, "Bookmark removed", "ସଂରକ୍ଷଣ ହଟାଗଲା"),
                                                            actionLabel = contentPhrase(p.language, "Undo", "ଫେରାନ୍ତୁ"),
                                                            duration = SnackbarDuration.Short
                                                        )
                                                        if (res == SnackbarResult.ActionPerformed) {
                                                            model.restoreBookmark(mark)
                                                        }
                                                    }
                                                },
                                                modifier = Modifier.size(Style.minTouch)
                                            ) {
                                                Icon(
                                                    Icons.Default.Delete,
                                                    contentDescription = "Remove bookmark",
                                                    modifier = Modifier.size(19.dp),
                                                    tint = MaterialTheme.colorScheme.onSurfaceVariant
                                                )
                                            }
                                        }
                                        ScriptText(
                                            text = detail?.excerpt ?: mark.block.replace('_', ' '),
                                            fontSize = 15.sp,
                                            lineSpacingMultiplier = 1.5f,
                                            color = MaterialTheme.colorScheme.onSurface,
                                            maxLines = 3
                                        )
                                        TextButton(
                                            onClick = { openChapter(mark.chapter, mark.block) },
                                            contentPadding = PaddingValues(horizontal = 0.dp, vertical = 2.dp),
                                            modifier = Modifier.heightIn(min = 36.dp)
                                        ) {
                                            Text(contentPhrase(p.language, "Open passage", "ଅନୁଚ୍ଛେଦ ଖୋଲନ୍ତୁ"))
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
