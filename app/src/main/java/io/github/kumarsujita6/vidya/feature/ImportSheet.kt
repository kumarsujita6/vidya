package io.github.kumarsujita6.vidya.feature

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.kumarsujita6.vidya.domain.ImportConflict
import io.github.kumarsujita6.vidya.domain.ImportPreview

@Composable
fun ImportPreviewDialog(
    preview: ImportPreview,
    language: String,
    onConfirm: () -> Unit,
    onDismiss: () -> Unit
) {
    val palette = MaterialTheme.vidya
    val meta = preview.metadata
    val blocked = preview.conflict == ImportConflict.BUNDLED_PROTECTED ||
        preview.conflict == ImportConflict.DUPLICATE_REVISION ||
        preview.conflict == ImportConflict.LOWER_REVISION

    AlertDialog(
        onDismissRequest = onDismiss,
        title = {
            Text(
                when (preview.conflict) {
                    ImportConflict.HIGHER_REVISION -> "Update imported chapter?"
                    ImportConflict.BUNDLED_PROTECTED -> "Cannot overwrite bundled chapter"
                    ImportConflict.DUPLICATE_REVISION -> "Already imported"
                    ImportConflict.LOWER_REVISION -> "Older revision blocked"
                    ImportConflict.NONE -> "Import chapter preview"
                }
            )
        },
        text = {
            Column(
                modifier = Modifier.verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(Style.sm + 2.dp)
            ) {
                Surface(
                    shape = Style.radiusMd,
                    color = MaterialTheme.colorScheme.background,
                    border = BorderStroke(1.dp, palette.border),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Column(Modifier.padding(Style.md), verticalArrangement = Arrangement.spacedBy(Style.xs)) {
                        ScriptText(meta.name(language), fontSize = 17.sp, isHeading = true, lineSpacingMultiplier = 1.3f)
                        Text(
                            "Class ${meta.grade}  ·  ${meta.subject}  ·  ${meta.book}",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                        Text(
                            "ID: ${meta.id}  ·  Revision ${meta.revision}",
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.secondary
                        )
                        Text(
                            "Curricula: ${meta.curricula.joinToString()}  ·  Languages: ${meta.languages.joinToString { if (it == "en") "English" else "Odia" }}",
                            style = MaterialTheme.typography.bodySmall
                        )
                        Text(
                            "${meta.blockCount} blocks  ·  ${meta.questionCount} practice questions",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                }

                when (preview.conflict) {
                    ImportConflict.BUNDLED_PROTECTED -> Text(
                        "A built-in chapter with ID \"${meta.id}\" already exists. Bundled lessons cannot be replaced.",
                        style = MaterialTheme.typography.bodySmall,
                        color = palette.danger
                    )
                    ImportConflict.DUPLICATE_REVISION -> Text(
                        "Revision ${meta.revision} of \"${meta.id}\" is already installed.",
                        style = MaterialTheme.typography.bodySmall,
                        color = palette.warning
                    )
                    ImportConflict.LOWER_REVISION -> Text(
                        "Installed revision (${preview.existingRevision}) is newer than this file (revision ${meta.revision}).",
                        style = MaterialTheme.typography.bodySmall,
                        color = palette.warning
                    )
                    ImportConflict.HIGHER_REVISION -> Text(
                        "This will replace installed revision ${preview.existingRevision} with revision ${meta.revision}.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurface
                    )
                    ImportConflict.NONE -> Unit
                }

                if (preview.warnings.isNotEmpty()) {
                    Surface(
                        shape = Style.radiusSm,
                        color = palette.warningSurface,
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Column(Modifier.padding(Style.sm + 2.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Text(
                                "Notices",
                                style = MaterialTheme.typography.labelSmall,
                                fontWeight = FontWeight.Bold,
                                color = palette.warning
                            )
                            preview.warnings.forEach { w ->
                                Text("• $w", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurface)
                            }
                        }
                    }
                }
            }
        },
        confirmButton = {
            if (!blocked) {
                Button(onClick = onConfirm) {
                    Text(if (preview.conflict == ImportConflict.HIGHER_REVISION) "Replace" else "Import")
                }
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text(if (blocked) "Close" else "Cancel") }
        }
    )
}
