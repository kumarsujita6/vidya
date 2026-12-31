package io.github.kumarsujita6.vidya.feature

import android.provider.Settings
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.PlatformTextStyle
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.LineHeightStyle
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.kumarsujita6.vidya.R

object Style {
    // Spacing scale: 4, 8, 12, 16, 20, 24, 32 dp
    val xs = 4.dp
    val sm = 8.dp
    val md = 12.dp
    val lg = 16.dp
    val xl = 20.dp
    val xxl = 24.dp
    val xxxl = 32.dp

    val gutter = 20.dp
    val gap = 16.dp
    val maxReadingWidth = 720.dp
    val minTouch = 48.dp
    val icon = 24.dp
    val iconSm = 18.dp
    val elevation = 0.dp
    const val motion = 200

    // Corner radius hierarchy
    val radiusXs = RoundedCornerShape(6.dp)
    val radiusSm = RoundedCornerShape(10.dp)
    val radiusMd = RoundedCornerShape(14.dp)
    val radiusLg = RoundedCornerShape(18.dp)
    val radiusXl = RoundedCornerShape(24.dp)
    val radius = radiusLg
}

// Bundled offline OFL-1.1 fonts (see docs/FONT_LICENSES.md)
@OptIn(ExperimentalTextApi::class)
val VidyaSans = FontFamily(
    Font(
        R.font.plus_jakarta_sans,
        weight = FontWeight.Normal,
        variationSettings = FontVariation.Settings(FontVariation.weight(400))
    ),
    Font(
        R.font.plus_jakarta_sans,
        weight = FontWeight.Medium,
        variationSettings = FontVariation.Settings(FontVariation.weight(500))
    ),
    Font(
        R.font.plus_jakarta_sans,
        weight = FontWeight.SemiBold,
        variationSettings = FontVariation.Settings(FontVariation.weight(600))
    ),
    Font(
        R.font.plus_jakarta_sans,
        weight = FontWeight.Bold,
        variationSettings = FontVariation.Settings(FontVariation.weight(700))
    ),
    Font(
        R.font.plus_jakarta_sans,
        weight = FontWeight.ExtraBold,
        variationSettings = FontVariation.Settings(FontVariation.weight(800))
    )
)

@OptIn(ExperimentalTextApi::class)
val OdiaSans = FontFamily(
    Font(
        R.font.noto_sans_oriya,
        weight = FontWeight.Normal,
        variationSettings = FontVariation.Settings(FontVariation.weight(400), FontVariation.width(100f))
    ),
    Font(
        R.font.noto_sans_oriya,
        weight = FontWeight.Medium,
        variationSettings = FontVariation.Settings(FontVariation.weight(500), FontVariation.width(100f))
    ),
    Font(
        R.font.noto_sans_oriya,
        weight = FontWeight.SemiBold,
        variationSettings = FontVariation.Settings(FontVariation.weight(600), FontVariation.width(100f))
    ),
    Font(
        R.font.noto_sans_oriya,
        weight = FontWeight.Bold,
        variationSettings = FontVariation.Settings(FontVariation.weight(700), FontVariation.width(100f))
    )
)

@OptIn(ExperimentalTextApi::class)
val OdiaSerif = FontFamily(
    Font(
        R.font.noto_serif_oriya,
        weight = FontWeight.Normal,
        variationSettings = FontVariation.Settings(FontVariation.weight(400))
    ),
    Font(
        R.font.noto_serif_oriya,
        weight = FontWeight.SemiBold,
        variationSettings = FontVariation.Settings(FontVariation.weight(600))
    ),
    Font(
        R.font.noto_serif_oriya,
        weight = FontWeight.Bold,
        variationSettings = FontVariation.Settings(FontVariation.weight(700))
    )
)

@Immutable
data class VidyaCalloutColors(
    val accent: Color,
    val surface: Color
)

@Immutable
data class VidyaPalette(
    val isDark: Boolean,
    val border: Color,
    val tableHeader: Color,
    val tableAltRow: Color,
    val success: Color,
    val successSurface: Color,
    val warning: Color,
    val warningSurface: Color,
    val danger: Color,
    val dangerSurface: Color,
    val definition: VidyaCalloutColors,
    val example: VidyaCalloutColors,
    val activity: VidyaCalloutColors,
    val observation: VidyaCalloutColors,
    val important: VidyaCalloutColors,
    val mistake: VidyaCalloutColors,
    val teacherTip: VidyaCalloutColors,
    val revision: VidyaCalloutColors
)

private val lightColorScheme = lightColorScheme(
    primary = Color(0xFF3F3CC9),
    onPrimary = Color.White,
    primaryContainer = Color(0xFFECECFF),
    onPrimaryContainer = Color(0xFF23206B),
    secondary = Color(0xFF0B6E66),
    onSecondary = Color.White,
    secondaryContainer = Color(0xFFD9F3EF),
    onSecondaryContainer = Color(0xFF094A45),
    tertiary = Color(0xFFB45309),
    tertiaryContainer = Color(0xFFFEF3DC),
    onTertiaryContainer = Color(0xFF6B3105),
    background = Color(0xFFFAF8F4),
    onBackground = Color(0xFF181E2E),
    surface = Color(0xFFFFFFFF),
    onSurface = Color(0xFF181E2E),
    surfaceVariant = Color(0xFFF1EFE9),
    onSurfaceVariant = Color(0xFF525E73),
    surfaceContainerLowest = Color(0xFFFFFFFF),
    surfaceContainerLow = Color(0xFFF5F3EE),
    surfaceContainer = Color(0xFFFFFFFF),
    surfaceContainerHigh = Color(0xFFECE9E2),
    surfaceContainerHighest = Color(0xFFE3DFD6),
    outline = Color(0xFF9EA5B2),
    outlineVariant = Color(0xFFE0DBD1),
    error = Color(0xFFB42318),
    onError = Color.White,
    errorContainer = Color(0xFFFDF2F2),
    onErrorContainer = Color(0xFF7A1710)
)

private val darkColorScheme = darkColorScheme(
    primary = Color(0xFFBDBAFF),
    onPrimary = Color(0xFF1F1C63),
    primaryContainer = Color(0xFF2B2866),
    onPrimaryContainer = Color(0xFFE8E7FF),
    secondary = Color(0xFF5CE1CF),
    onSecondary = Color(0xFF043733),
    secondaryContainer = Color(0xFF123C39),
    onSecondaryContainer = Color(0xFFC8F7F0),
    tertiary = Color(0xFFFBBF24),
    tertiaryContainer = Color(0xFF362811),
    onTertiaryContainer = Color(0xFFFDE68A),
    background = Color(0xFF0F131E),
    onBackground = Color(0xFFEAEDF5),
    surface = Color(0xFF171C2B),
    onSurface = Color(0xFFEAEDF5),
    surfaceVariant = Color(0xFF1E2538),
    onSurfaceVariant = Color(0xFFA1ACC2),
    surfaceContainerLowest = Color(0xFF0C1019),
    surfaceContainerLow = Color(0xFF131826),
    surfaceContainer = Color(0xFF191F30),
    surfaceContainerHigh = Color(0xFF21283B),
    surfaceContainerHighest = Color(0xFF2A3248),
    outline = Color(0xFF636E85),
    outlineVariant = Color(0xFF2A3248),
    error = Color(0xFFFCA5A5),
    onError = Color(0xFF450A0A),
    errorContainer = Color(0xFF34181B),
    onErrorContainer = Color(0xFFFECACA)
)

private val lightPalette = VidyaPalette(
    isDark = false,
    border = Color(0xFFE0DBD1),
    tableHeader = Color(0xFFEEEEFC),
    tableAltRow = Color(0xFFF6F4EF),
    success = Color(0xFF047857),
    successSurface = Color(0xFFECFDF5),
    warning = Color(0xFFB45309),
    warningSurface = Color(0xFFFEF8EC),
    danger = Color(0xFFB42318),
    dangerSurface = Color(0xFFFDF2F2),
    definition = VidyaCalloutColors(Color(0xFF3F3CC9), Color(0xFFF3F3FD)),
    example = VidyaCalloutColors(Color(0xFF525E73), Color(0xFFF3F1EC)),
    activity = VidyaCalloutColors(Color(0xFF0B6E66), Color(0xFFEDF8F6)),
    observation = VidyaCalloutColors(Color(0xFF2A7D76), Color(0xFFF3FAF9)),
    important = VidyaCalloutColors(Color(0xFFB45309), Color(0xFFFEF8EC)),
    mistake = VidyaCalloutColors(Color(0xFFB42318), Color(0xFFFDF2F2)),
    teacherTip = VidyaCalloutColors(Color(0xFF6D28D9), Color(0xFFF5F1FE)),
    revision = VidyaCalloutColors(Color(0xFF31577A), Color(0xFFEFF5FA))
)

private val darkPalette = VidyaPalette(
    isDark = true,
    border = Color(0xFF2A3248),
    tableHeader = Color(0xFF23224A),
    tableAltRow = Color(0xFF141926),
    success = Color(0xFF34D399),
    successSurface = Color(0xFF0F2922),
    warning = Color(0xFFFBBF24),
    warningSurface = Color(0xFF2A2112),
    danger = Color(0xFFF87171),
    dangerSurface = Color(0xFF2E171B),
    definition = VidyaCalloutColors(Color(0xFFA5A1FF), Color(0xFF191B36)),
    example = VidyaCalloutColors(Color(0xFF94A3B8), Color(0xFF191F2E)),
    activity = VidyaCalloutColors(Color(0xFF5CE1CF), Color(0xFF112627)),
    observation = VidyaCalloutColors(Color(0xFF5EEAD4), Color(0xFF122126)),
    important = VidyaCalloutColors(Color(0xFFFBBF24), Color(0xFF292013)),
    mistake = VidyaCalloutColors(Color(0xFFF87171), Color(0xFF2D171B)),
    teacherTip = VidyaCalloutColors(Color(0xFFC4B5FD), Color(0xFF211A36)),
    revision = VidyaCalloutColors(Color(0xFF7DD3FC), Color(0xFF152230))
)

val LocalVidyaPalette = staticCompositionLocalOf { lightPalette }

val MaterialTheme.vidya: VidyaPalette
    @Composable @ReadOnlyComposable get() = LocalVidyaPalette.current

fun subjectAccent(subject: String, isDark: Boolean): Pair<Color, Color> = when (subject) {
    "Mathematics" -> if (isDark) Color(0xFF818CF8) to Color(0xFF1E1F46) else Color(0xFF4338CA) to Color(0xFFEEF2FF)
    "Science" -> if (isDark) Color(0xFF34D399) to Color(0xFF0F2922) else Color(0xFF047857) to Color(0xFFECFDF5)
    "Social Science" -> if (isDark) Color(0xFFFBBF24) to Color(0xFF2C210F) else Color(0xFFB45309) to Color(0xFFFFFBEB)
    "English" -> if (isDark) Color(0xFF60A5FA) to Color(0xFF15243D) else Color(0xFF1D4ED8) to Color(0xFFEFF6FF)
    "Odia" -> if (isDark) Color(0xFFFB7185) to Color(0xFF311622) else Color(0xFFBE123C) to Color(0xFFFFF1F2)
    "Computer Science" -> if (isDark) Color(0xFF22D3EE) to Color(0xFF102833) else Color(0xFF0E7490) to Color(0xFFECFEFF)
    else -> if (isDark) Color(0xFFA5A1FF) to Color(0xFF23224A) else Color(0xFF3F3CC9) to Color(0xFFECECFF)
}

fun subjectIconRes(subject: String): Int = when (subject) {
    "Mathematics" -> R.drawable.ic_subj_math
    "Science" -> R.drawable.ic_subj_science
    "Social Science" -> R.drawable.ic_subj_social
    "English" -> R.drawable.ic_subj_english
    "Odia" -> R.drawable.ic_subj_odia
    "Computer Science" -> R.drawable.ic_subj_cs
    else -> R.drawable.ic_nav_library
}

fun containsOdia(text: String): Boolean = text.any { it in '\u0B00'..'\u0B7F' }

/**
 * Builds a script-aware TextStyle preventing Odia glyph clipping and
 * eliminating letter spacing on Odia copy.
 */
fun readingTextStyle(
    sizeSp: Float,
    lineSpacingMultiplier: Float,
    isOdia: Boolean,
    isHeading: Boolean = false,
    weight: FontWeight = if (isHeading) FontWeight.Bold else FontWeight.Normal,
    color: Color = Color.Unspecified
): TextStyle {
    val effectiveSize = if (isOdia && !isHeading) sizeSp + 1f else sizeSp
    val effectiveMultiplier = if (isOdia) {
        lineSpacingMultiplier.coerceAtLeast(1.75f) + if (lineSpacingMultiplier >= 1.75f) 0.1f else 0.15f
    } else {
        lineSpacingMultiplier.coerceIn(1.45f, 1.9f)
    }
    val family = when {
        isOdia && isHeading -> OdiaSerif
        isOdia -> OdiaSans
        isHeading -> FontFamily.Serif
        else -> VidyaSans
    }
    return TextStyle(
        color = color,
        fontFamily = family,
        fontWeight = weight,
        fontSize = effectiveSize.sp,
        lineHeight = (effectiveSize * effectiveMultiplier).sp,
        letterSpacing = if (isOdia) 0.sp else if (isHeading) (-0.2).sp else 0.sp,
        platformStyle = PlatformTextStyle(includeFontPadding = isOdia),
        lineHeightStyle = LineHeightStyle(
            alignment = LineHeightStyle.Alignment.Center,
            trim = LineHeightStyle.Trim.None
        )
    )
}

@Composable
fun rememberReduceMotion(userPreference: Boolean): Boolean {
    val context = LocalContext.current
    val systemReduced = remember(context) {
        runCatching {
            Settings.Global.getFloat(
                context.contentResolver,
                Settings.Global.ANIMATOR_DURATION_SCALE,
                1f
            ) == 0f
        }.getOrDefault(false)
    }
    return userPreference || systemReduced
}

@Composable
fun VidyaTheme(isDark: Boolean, content: @Composable () -> Unit) {
    val base = Typography()
    val vidyaTypography = Typography(
        displaySmall = base.displaySmall.copy(fontFamily = FontFamily.Serif, fontWeight = FontWeight.Bold, letterSpacing = (-0.4).sp),
        headlineLarge = base.headlineLarge.copy(fontFamily = FontFamily.Serif, fontWeight = FontWeight.Bold, fontSize = 28.sp, lineHeight = 35.sp, letterSpacing = (-0.3).sp),
        headlineMedium = base.headlineMedium.copy(fontFamily = FontFamily.Serif, fontWeight = FontWeight.Bold, fontSize = 23.sp, lineHeight = 30.sp, letterSpacing = (-0.2).sp),
        titleLarge = base.titleLarge.copy(fontFamily = VidyaSans, fontWeight = FontWeight.SemiBold, fontSize = 20.sp, lineHeight = 27.sp),
        titleMedium = base.titleMedium.copy(fontFamily = VidyaSans, fontWeight = FontWeight.SemiBold, fontSize = 16.sp, lineHeight = 22.sp),
        titleSmall = base.titleSmall.copy(fontFamily = VidyaSans, fontWeight = FontWeight.Medium, fontSize = 14.sp, lineHeight = 20.sp),
        bodyLarge = base.bodyLarge.copy(fontFamily = VidyaSans, fontSize = 16.sp, lineHeight = 25.sp),
        bodyMedium = base.bodyMedium.copy(fontFamily = VidyaSans, fontSize = 14.sp, lineHeight = 21.sp),
        bodySmall = base.bodySmall.copy(fontFamily = VidyaSans, fontSize = 12.sp, lineHeight = 17.sp),
        labelLarge = base.labelLarge.copy(fontFamily = VidyaSans, fontWeight = FontWeight.SemiBold, fontSize = 13.sp, lineHeight = 18.sp),
        labelMedium = base.labelMedium.copy(fontFamily = VidyaSans, fontWeight = FontWeight.Medium, fontSize = 12.sp, lineHeight = 16.sp),
        labelSmall = base.labelSmall.copy(fontFamily = VidyaSans, fontWeight = FontWeight.Medium, fontSize = 11.sp, lineHeight = 14.sp)
    )
    CompositionLocalProvider(
        LocalVidyaPalette provides if (isDark) darkPalette else lightPalette
    ) {
        MaterialTheme(
            colorScheme = if (isDark) darkColorScheme else lightColorScheme,
            typography = vidyaTypography,
            shapes = Shapes(
                extraSmall = Style.radiusXs,
                small = Style.radiusSm,
                medium = Style.radiusMd,
                large = Style.radiusLg,
                extraLarge = Style.radiusXl
            ),
            content = content
        )
    }
}

@Composable
fun Page(
    topPadding: Dp = Style.xl,
    bottomPadding: Dp = Style.xxxl,
    verticalSpacing: Dp = Style.lg,
    content: @Composable ColumnScope.() -> Unit
) {
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        Column(
            modifier = Modifier
                .widthIn(max = Style.maxReadingWidth)
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(
                    start = Style.gutter,
                    end = Style.gutter,
                    top = topPadding,
                    bottom = bottomPadding
                ),
            verticalArrangement = Arrangement.spacedBy(verticalSpacing),
            content = content
        )
    }
}

@Composable
fun Brand(compact: Boolean = false) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(Style.sm + 2.dp)
    ) {
        val boxSize = if (compact) 34.dp else 42.dp
        Image(
            painter = painterResource(R.drawable.book),
            contentDescription = "VIDYA logo",
            modifier = Modifier
                .size(boxSize)
                .background(Color(0xFF27246A), RoundedCornerShape(if (compact) 10.dp else 12.dp))
                .padding(2.dp)
        )
        Text(
            text = "VIDYA",
            fontFamily = VidyaSans,
            fontWeight = FontWeight.ExtraBold,
            letterSpacing = if (compact) 2.sp else 2.6.sp,
            fontSize = if (compact) 17.sp else 20.sp,
            color = MaterialTheme.colorScheme.onBackground
        )
    }
}

@Composable
fun Label(value: String, color: Color = MaterialTheme.colorScheme.secondary) {
    val odia = containsOdia(value)
    Text(
        text = value,
        style = MaterialTheme.typography.labelLarge.copy(
            fontFamily = if (odia) OdiaSans else VidyaSans,
            letterSpacing = if (odia) 0.sp else 0.4.sp
        ),
        color = color
    )
}

@Composable
fun Title(value: String, modifier: Modifier = Modifier) {
    val odia = containsOdia(value)
    Text(
        text = value,
        modifier = modifier,
        style = if (odia) {
            readingTextStyle(26f, 1.45f, isOdia = true, isHeading = true, color = MaterialTheme.colorScheme.onBackground)
        } else {
            MaterialTheme.typography.headlineLarge.copy(color = MaterialTheme.colorScheme.onBackground)
        }
    )
}

@Composable
fun Panel(
    modifier: Modifier = Modifier,
    containerColor: Color = MaterialTheme.colorScheme.surface,
    bordered: Boolean = true,
    padding: Dp = Style.lg,
    content: @Composable ColumnScope.() -> Unit
) {
    Surface(
        modifier = modifier.fillMaxWidth(),
        shape = Style.radiusLg,
        color = containerColor,
        tonalElevation = 0.dp,
        shadowElevation = 0.dp,
        border = if (bordered) BorderStroke(1.dp, MaterialTheme.vidya.border) else null
    ) {
        Column(
            modifier = Modifier.padding(padding),
            verticalArrangement = Arrangement.spacedBy(Style.sm + 2.dp),
            content = content
        )
    }
}

@Composable
fun MetaChip(
    text: String,
    accent: Color = MaterialTheme.colorScheme.primary,
    container: Color = MaterialTheme.colorScheme.primaryContainer
) {
    val odia = containsOdia(text)
    Surface(
        shape = RoundedCornerShape(8.dp),
        color = container
    ) {
        Text(
            text = text,
            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
            style = MaterialTheme.typography.labelSmall.copy(
                fontFamily = if (odia) OdiaSans else VidyaSans,
                letterSpacing = if (odia) 0.sp else 0.2.sp,
                fontWeight = FontWeight.SemiBold
            ),
            color = accent,
            maxLines = 1
        )
    }
}

@Composable
fun ScriptText(
    text: String,
    modifier: Modifier = Modifier,
    fontSize: TextUnit = 16.sp,
    isHeading: Boolean = false,
    weight: FontWeight = if (isHeading) FontWeight.Bold else FontWeight.Normal,
    color: Color = LocalContentColor.current,
    lineSpacingMultiplier: Float = 1.6f,
    maxLines: Int = Int.MAX_VALUE
) {
    val odia = containsOdia(text)
    Text(
        text = text,
        modifier = modifier,
        style = readingTextStyle(
            sizeSp = fontSize.value,
            lineSpacingMultiplier = lineSpacingMultiplier,
            isOdia = odia,
            isHeading = isHeading,
            weight = weight,
            color = color
        ),
        maxLines = maxLines
    )
}
