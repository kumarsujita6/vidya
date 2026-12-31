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

import androidx.compose.ui.graphics.Color
import io.github.kumarsujita6.vidya.R
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontFamily

object Style {
    val gutter = 22.dp
    val gap = 16.dp
    val radius = RoundedCornerShape(20.dp)
    val elevation = 0.dp
    val icon = 24.dp
    const val motion = 200
}

private val light = lightColorScheme(
    primary = Color(0xFF4F46E5), secondary = Color(0xFF08746B),
    background = Color(0xFFF8FAFC), surface = Color.White,
    onSurface = Color(0xFF172033), onBackground = Color(0xFF172033),
    onSurfaceVariant = Color(0xFF526075), surfaceContainer = Color.White,
    secondaryContainer = Color(0xFFCCFBF1), onSecondaryContainer = Color(0xFF115E59),
    primaryContainer = Color(0xFFE6E6FF), onPrimaryContainer = Color(0xFF312E81)
)
private val dark = darkColorScheme(
    primary = Color(0xFFBCB9FF), secondary = Color(0xFF5EEAD4),
    background = Color(0xFF0B1020), surface = Color(0xFF151C2E),
    surfaceContainer = Color(0xFF151C2E), secondaryContainer = Color(0xFF134E4A),
    onSecondaryContainer = Color(0xFFCCFBF1), primaryContainer = Color(0xFF312E81),
    onPrimaryContainer = Color(0xFFE6E6FF)
)

@Composable
fun VidyaTheme(isDark: Boolean, content: @Composable () -> Unit) {
    val type = Typography()
    MaterialTheme(
        colorScheme = if (isDark) dark else light,
        typography = Typography(
            headlineLarge = type.headlineLarge.copy(fontFamily = FontFamily.Serif, fontWeight = FontWeight.Bold),
            titleLarge = type.titleLarge.copy(fontWeight = FontWeight.SemiBold),
            bodyLarge = type.bodyLarge.copy(lineHeight = 25.sp)
        ),
        shapes = Shapes(large = Style.radius), content = content
    )
}

@Composable
fun Page(content: @Composable ColumnScope.() -> Unit) {
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        Column(
            Modifier.widthIn(max = 720.dp).fillMaxWidth().verticalScroll(rememberScrollState())
                .padding(horizontal = Style.gutter, vertical = 28.dp),
            verticalArrangement = Arrangement.spacedBy(Style.gap), content = content
        )
    }
}

@Composable
fun Brand() {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Image(painterResource(R.drawable.book), null,
            Modifier.size(46.dp).background(Color(0xFF312E81), RoundedCornerShape(14.dp)))
        Text("VIDYA", fontWeight = FontWeight.ExtraBold, letterSpacing = 3.sp, fontSize = 21.sp)
    }
}

@Composable
fun Label(value: String) {
    Text(value, style = MaterialTheme.typography.labelLarge, letterSpacing = 0.7.sp,
        color = MaterialTheme.colorScheme.secondary)
}

@Composable
fun Title(value: String) = Text(value, style = MaterialTheme.typography.headlineLarge)

@Composable
fun Panel(content: @Composable ColumnScope.() -> Unit) {
    Surface(shape = Style.radius, shadowElevation = Style.elevation, modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(10.dp), content = content)
    }
}

@Composable
fun Choices(label: String, items: List<String>, current: String, choose: (String) -> Unit) {
    Column {
        Label(label)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            items.forEach { value ->
                FilterChip(value == current, { choose(value) }, { Text(value) })
            }
        }
    }
}

@Composable
fun FontSize(p: Options, model: LibraryModel) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text("Reading size", Modifier.weight(1f))
        OutlinedButton({ model.edit { it.copy(size = it.size - 2) } }, enabled = p.size > 14) { Text("A−") }
        Text(" ${p.size} ", fontSize = p.size.sp)
        OutlinedButton({ model.edit { it.copy(size = it.size + 2) } }, enabled = p.size < 30) { Text("A+") }
    }
}
