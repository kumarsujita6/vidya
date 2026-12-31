package io.github.kumarsujita6.vidya.feature

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import io.github.kumarsujita6.vidya.R
import kotlin.math.max

@Composable
fun ResponsiveComparisonTable(
    caption: String,
    rows: List<List<String>>,
    fontSize: Int,
    lineSpacing: Float,
    language: String,
    isOdia: Boolean
) {
    if (rows.isEmpty()) {
        ScriptText(
            text = contentPhrase(language, "Table unavailable", "ସାରଣୀ ଉପଲବ୍ଧ ନାହିଁ"),
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
        return
    }
    val columnCount = rows.maxOfOrNull { it.size } ?: 0
    var viewAsCards by rememberSaveable(caption, columnCount) { mutableStateOf(false) }
    var expanded by rememberSaveable(caption, columnCount) { mutableStateOf(false) }

    BoxWithConstraints(Modifier.fillMaxWidth()) {
        val availableWidth = maxWidth
        val showCardToggle = columnCount >= 2 && availableWidth < 520.dp
        val estimatedWidths = remember(rows, fontSize, isOdia, availableWidth) {
            computeColumnWidths(rows, fontSize, isOdia)
        }
        val totalMinWidth = estimatedWidths.fold(0.dp) { acc, w -> acc + w }
        val overflows = totalMinWidth > availableWidth + 2.dp

        Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(Style.sm)
            ) {
                if (caption.isNotBlank()) {
                    ScriptText(
                        text = caption,
                        modifier = Modifier.weight(1f),
                        fontSize = (fontSize - 1).coerceAtLeast(13).sp,
                        weight = FontWeight.SemiBold,
                        color = MaterialTheme.colorScheme.onSurface,
                        lineSpacingMultiplier = 1.45f
                    )
                } else {
                    Spacer(Modifier.weight(1f))
                }
                if (showCardToggle) {
                    IconButton(
                        onClick = { viewAsCards = !viewAsCards },
                        modifier = Modifier.sizeIn(minWidth = Style.minTouch, minHeight = 36.dp)
                    ) {
                        Icon(
                            painter = painterResource(
                                if (viewAsCards) R.drawable.ic_grid_table else R.drawable.ic_cards
                            ),
                            contentDescription = if (viewAsCards) "View as table" else "View as cards",
                            modifier = Modifier.size(18.dp),
                            tint = MaterialTheme.colorScheme.secondary
                        )
                    }
                }
                IconButton(
                    onClick = { expanded = true },
                    modifier = Modifier.sizeIn(minWidth = Style.minTouch, minHeight = 36.dp)
                ) {
                    Icon(
                        painter = painterResource(R.drawable.ic_expand),
                        contentDescription = contentPhrase(language, "Expand table", "ସାରଣୀ ବଡ଼ କରନ୍ତୁ"),
                        modifier = Modifier.size(18.dp),
                        tint = MaterialTheme.colorScheme.primary
                    )
                }
            }

            if (viewAsCards) {
                StackedComparisonCards(rows, fontSize, lineSpacing, isOdia)
            } else {
                TableGrid(
                    rows = rows,
                    columnWidths = estimatedWidths,
                    fitContainerWidth = !overflows,
                    availableWidth = availableWidth,
                    fontSize = fontSize,
                    lineSpacing = lineSpacing,
                    isOdia = isOdia,
                    language = language
                )
            }
        }
    }

    if (expanded) {
        ExpandedTableDialog(
            caption = caption,
            rows = rows,
            fontSize = fontSize,
            lineSpacing = lineSpacing,
            isOdia = isOdia,
            language = language,
            onDismiss = { expanded = false }
        )
    }
}

@Composable
private fun TableGrid(
    rows: List<List<String>>,
    columnWidths: List<Dp>,
    fitContainerWidth: Boolean,
    availableWidth: Dp,
    fontSize: Int,
    lineSpacing: Float,
    isOdia: Boolean,
    language: String
) {
    val scrollState = rememberScrollState()
    val palette = MaterialTheme.vidya
    val cellFont = (fontSize - 2).coerceAtLeast(13).toFloat()
    val header = rows.first()
    val body = rows.drop(1)
    val scaleFactor = if (fitContainerWidth) {
        val sum = columnWidths.fold(0f) { acc, dp -> acc + dp.value }.coerceAtLeast(1f)
        (availableWidth.value / sum).coerceAtLeast(1f)
    } else 1f
    val finalWidths = columnWidths.map { (it.value * scaleFactor).dp }
    val showScrollHint = !fitContainerWidth && scrollState.maxValue > 0

    Column(verticalArrangement = Arrangement.spacedBy(Style.xs)) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .clip(Style.radiusMd)
                .background(MaterialTheme.colorScheme.surface)
        ) {
            Surface(
                shape = Style.radiusMd,
                border = BorderStroke(1.dp, palette.border),
                color = MaterialTheme.colorScheme.surface
            ) {
                Column(
                    modifier = if (fitContainerWidth) Modifier.fillMaxWidth()
                    else Modifier.horizontalScroll(scrollState)
                ) {
                    // Header row
                    Row(
                        modifier = Modifier
                            .background(palette.tableHeader)
                            .height(IntrinsicSize.Min)
                    ) {
                        header.forEachIndexed { col, text ->
                            val mod = if (fitContainerWidth) {
                                Modifier.weight(finalWidths.getOrElse(col) { 100.dp }.value.coerceAtLeast(1f))
                            } else {
                                Modifier.width(finalWidths.getOrElse(col) { 120.dp })
                            }
                            Box(
                                modifier = mod
                                    .fillMaxHeight()
                                    .padding(horizontal = 12.dp, vertical = 10.dp),
                                contentAlignment = Alignment.CenterStart
                            ) {
                                Text(
                                    text = text,
                                    style = readingTextStyle(
                                        sizeSp = cellFont,
                                        lineSpacingMultiplier = if (isOdia) 1.55f else 1.35f,
                                        isOdia = isOdia || containsOdia(text),
                                        weight = FontWeight.Bold,
                                        color = MaterialTheme.colorScheme.onPrimaryContainer
                                    )
                                )
                            }
                            if (col < header.lastIndex) {
                                VerticalDivider(color = palette.border.copy(alpha = 0.7f))
                            }
                        }
                    }
                    HorizontalDivider(color = palette.border)
                    // Data rows
                    body.forEachIndexed { rowIdx, cells ->
                        val rowBg = if (rowIdx % 2 == 1) palette.tableAltRow else MaterialTheme.colorScheme.surface
                        Row(
                            modifier = Modifier
                                .background(rowBg)
                                .height(IntrinsicSize.Min)
                        ) {
                            header.indices.forEach { col ->
                                val cellText = cells.getOrElse(col) { "" }
                                val mod = if (fitContainerWidth) {
                                    Modifier.weight(finalWidths.getOrElse(col) { 100.dp }.value.coerceAtLeast(1f))
                                } else {
                                    Modifier.width(finalWidths.getOrElse(col) { 120.dp })
                                }
                                Box(
                                    modifier = mod
                                        .fillMaxHeight()
                                        .padding(horizontal = 12.dp, vertical = 10.dp),
                                    contentAlignment = Alignment.TopStart
                                ) {
                                    Text(
                                        text = cellText,
                                        style = readingTextStyle(
                                            sizeSp = cellFont,
                                            lineSpacingMultiplier = if (isOdia) max(1.6f, lineSpacing - 0.1f) else 1.45f,
                                            isOdia = isOdia || containsOdia(cellText),
                                            weight = if (col == 0) FontWeight.SemiBold else FontWeight.Normal,
                                            color = MaterialTheme.colorScheme.onSurface
                                        )
                                    )
                                }
                                if (col < header.lastIndex) {
                                    VerticalDivider(color = palette.border.copy(alpha = 0.5f))
                                }
                            }
                        }
                        if (rowIdx < body.lastIndex) {
                            HorizontalDivider(color = palette.border.copy(alpha = 0.6f))
                        }
                    }
                }
            }
            if (showScrollHint && scrollState.value < scrollState.maxValue - 4) {
                Box(
                    modifier = Modifier
                        .align(Alignment.CenterEnd)
                        .matchParentSize()
                        .background(
                            Brush.horizontalGradient(
                                0.86f to Color.Transparent,
                                1.0f to MaterialTheme.colorScheme.surface.copy(alpha = 0.85f)
                            )
                        )
                )
            }
        }
        if (showScrollHint) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.End,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Surface(
                    shape = RoundedCornerShape(6.dp),
                    color = MaterialTheme.colorScheme.surfaceVariant
                ) {
                    Text(
                        text = contentPhrase(language, "Scroll horizontally →", "ଡାହାଣକୁ ସ୍କ୍ରୋଲ୍ କରନ୍ତୁ →"),
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                        style = MaterialTheme.typography.labelSmall.copy(
                            fontFamily = if (isOdia) OdiaSans else VidyaSans,
                            letterSpacing = 0.sp
                        ),
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
        }
    }
}

@Composable
private fun StackedComparisonCards(
    rows: List<List<String>>,
    fontSize: Int,
    lineSpacing: Float,
    isOdia: Boolean
) {
    if (rows.size < 2) return
    val headers = rows.first()
    val dataRows = rows.drop(1)
    val palette = MaterialTheme.vidya
    val cardFont = (fontSize - 1).coerceAtLeast(14).toFloat()

    Column(verticalArrangement = Arrangement.spacedBy(Style.sm)) {
        dataRows.forEach { cells ->
            Surface(
                shape = Style.radiusMd,
                color = MaterialTheme.colorScheme.surface,
                border = BorderStroke(1.dp, palette.border),
                modifier = Modifier.fillMaxWidth()
            ) {
                Column(Modifier.padding(Style.md), verticalArrangement = Arrangement.spacedBy(Style.xs + 2.dp)) {
                    val primaryTitle = cells.firstOrNull().orEmpty()
                    if (primaryTitle.isNotBlank()) {
                        Text(
                            text = if (headers.size > 1) "${headers.first()}: $primaryTitle" else primaryTitle,
                            style = readingTextStyle(
                                sizeSp = cardFont,
                                lineSpacingMultiplier = if (isOdia) 1.55f else 1.4f,
                                isOdia = isOdia || containsOdia(primaryTitle),
                                weight = FontWeight.Bold,
                                color = MaterialTheme.colorScheme.primary
                            )
                        )
                        HorizontalDivider(color = palette.border.copy(alpha = 0.7f))
                    }
                    headers.drop(1).forEachIndexed { idx, label ->
                        val value = cells.getOrElse(idx + 1) { "" }
                        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                            Text(
                                text = label,
                                style = MaterialTheme.typography.labelSmall.copy(
                                    fontFamily = if (containsOdia(label)) OdiaSans else VidyaSans,
                                    letterSpacing = 0.sp,
                                    fontWeight = FontWeight.SemiBold
                                ),
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                            Text(
                                text = value,
                                style = readingTextStyle(
                                    sizeSp = cardFont,
                                    lineSpacingMultiplier = if (isOdia) max(1.6f, lineSpacing - 0.1f) else 1.45f,
                                    isOdia = isOdia || containsOdia(value),
                                    color = MaterialTheme.colorScheme.onSurface
                                )
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ExpandedTableDialog(
    caption: String,
    rows: List<List<String>>,
    fontSize: Int,
    lineSpacing: Float,
    isOdia: Boolean,
    language: String,
    onDismiss: () -> Unit
) {
    Dialog(
        onDismissRequest = onDismiss,
        properties = DialogProperties(usePlatformDefaultWidth = false)
    ) {
        Surface(
            modifier = Modifier
                .fillMaxSize()
                .padding(Style.md),
            shape = Style.radiusXl,
            color = MaterialTheme.colorScheme.background
        ) {
            Column(Modifier.fillMaxSize()) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(start = Style.lg, end = Style.sm, top = Style.md, bottom = Style.sm),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    ScriptText(
                        text = caption.ifBlank { educationalBlockLabel("table", language) },
                        modifier = Modifier.weight(1f),
                        fontSize = 18.sp,
                        isHeading = true,
                        maxLines = 2
                    )
                    IconButton(onClick = onDismiss) {
                        Icon(
                            Icons.Default.Close,
                            contentDescription = contentPhrase(language, "Close", "ବନ୍ଦ କରନ୍ତୁ")
                        )
                    }
                }
                HorizontalDivider(color = MaterialTheme.vidya.border)
                BoxWithConstraints(
                    modifier = Modifier
                        .fillMaxSize()
                        .verticalScroll(rememberScrollState())
                        .padding(Style.lg)
                ) {
                    val widths = computeColumnWidths(rows, fontSize, isOdia)
                    val total = widths.fold(0.dp) { acc, w -> acc + w }
                    TableGrid(
                        rows = rows,
                        columnWidths = widths,
                        fitContainerWidth = total <= maxWidth + 2.dp,
                        availableWidth = maxWidth,
                        fontSize = fontSize,
                        lineSpacing = lineSpacing,
                        isOdia = isOdia,
                        language = language
                    )
                }
            }
        }
    }
}

private fun computeColumnWidths(rows: List<List<String>>, fontSize: Int, isOdia: Boolean): List<Dp> {
    val cols = rows.maxOfOrNull { it.size } ?: return emptyList()
    val scale = (fontSize / 16f).coerceIn(0.9f, 1.55f)
    val charWidth = if (isOdia) 9.0f else 7.2f
    return (0 until cols).map { col ->
        val maxLen = rows.maxOfOrNull { it.getOrElse(col) { "" }.length } ?: 6
        val minW = if (cols == 2) 128f else if (cols == 3) 96f else 84f
        val maxW = if (cols == 2) 260f else 220f
        val estimated = (maxLen.coerceAtMost(30) * charWidth + 28f) * scale
        estimated.coerceIn(minW * scale.coerceAtMost(1.25f), maxW * scale).dp
    }
}
