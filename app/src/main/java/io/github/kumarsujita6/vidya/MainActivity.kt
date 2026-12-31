package io.github.kumarsujita6.vidya

import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.animation.EnterTransition
import androidx.compose.animation.ExitTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import androidx.core.view.WindowCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavType
import androidx.navigation.compose.*
import androidx.navigation.navArgument
import io.github.kumarsujita6.vidya.domain.ImportPreview
import io.github.kumarsujita6.vidya.feature.*
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val model by viewModels<LibraryModel>()
    override fun onCreate(savedInstanceState: Bundle?) {
        val splash = installSplashScreen()
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        splash.setKeepOnScreenCondition { model.shelf.value == null }
        setContent {
            val shelf by model.shelf.collectAsStateWithLifecycle()
            val state = shelf ?: return@setContent
            val dark = when (state.prefs.theme) {
                "System" -> isSystemInDarkTheme()
                else -> state.prefs.theme == "Dark"
            }
            val view = LocalView.current
            SideEffect {
                WindowCompat.getInsetsController(window, view).apply {
                    isAppearanceLightStatusBars = !dark
                    isAppearanceLightNavigationBars = !dark
                }
            }
            VidyaTheme(dark) {
                if (state.prefs.ready) {
                    Navigation(state, model)
                } else {
                    Scaffold(containerColor = MaterialTheme.colorScheme.background) { padding ->
                        Box(Modifier.padding(padding).consumeWindowInsets(padding)) {
                            Welcome(state.prefs, model)
                        }
                    }
                }
            }
        }
    }
}

private data class NavTab(
    val route: String,
    val labelRes: Int,
    val drawableRes: Int? = null
)

private val navTabs = listOf(
    NavTab("Home", R.string.nav_home, null),
    NavTab("Library", R.string.nav_library, R.drawable.ic_nav_library),
    NavTab("Practice", R.string.nav_practice, R.drawable.ic_nav_practice),
    NavTab("Saved", R.string.nav_saved, R.drawable.ic_bookmark),
    NavTab("Settings", R.string.nav_settings, null)
)
private val tabRoutes = navTabs.map { it.route }.toSet()

@Composable
private fun Navigation(state: Shelf, model: LibraryModel) {
    val nav = rememberNavController()
    val entry by nav.currentBackStackEntryAsState()
    val current = entry?.destination?.route ?: "Home"
    val scope = rememberCoroutineScope()
    val reduceMotion = rememberReduceMotion(state.prefs.reduceMotion)

    var focusLibrarySearch by rememberSaveable { mutableStateOf(false) }
    var practiceChapterId by rememberSaveable { mutableStateOf<String?>(null) }
    var importPreview by remember { mutableStateOf<ImportPreview?>(null) }
    var importError by remember { mutableStateOf<String?>(null) }
    var importSuccessMessage by remember { mutableStateOf<String?>(null) }

    val documentLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenDocument()
    ) { uri: Uri? ->
        if (uri == null) return@rememberLauncherForActivityResult
        scope.launch {
            model.previewImport(uri)
                .onSuccess { preview -> importPreview = preview }
                .onFailure { err -> importError = err.message ?: "Could not read chapter JSON." }
        }
    }

    fun requestImport() {
        documentLauncher.launch(arrayOf("application/json", "text/plain", "*/*"))
    }

    fun selectTab(tab: String) {
        if (tab != current) {
            nav.navigate(tab) {
                popUpTo("Home") { saveState = true }
                launchSingleTop = true
                restoreState = true
            }
        }
    }

    fun openChapter(chapterId: String, blockId: String) {
        nav.navigate("read/${Uri.encode(chapterId)}/${Uri.encode(blockId)}")
    }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        bottomBar = {
            if (current in tabRoutes) {
                Column {
                    HorizontalDivider(color = MaterialTheme.vidya.border)
                    NavigationBar(
                        containerColor = MaterialTheme.colorScheme.surface,
                        tonalElevation = 0.dp
                    ) {
                        navTabs.forEach { tab ->
                            val selected = current == tab.route
                            val tabLabel = stringResource(tab.labelRes)
                            NavigationBarItem(
                                selected = selected,
                                onClick = { selectTab(tab.route) },
                                icon = {
                                    when (tab.route) {
                                        "Home" -> Icon(
                                            Icons.Default.Home,
                                            contentDescription = tabLabel,
                                            modifier = Modifier.size(22.dp)
                                        )
                                        "Settings" -> Icon(
                                            Icons.Default.Settings,
                                            contentDescription = tabLabel,
                                            modifier = Modifier.size(22.dp)
                                        )
                                        "Saved" -> Icon(
                                            painter = painterResource(
                                                if (selected) R.drawable.ic_bookmark_filled else R.drawable.ic_bookmark
                                            ),
                                            contentDescription = tabLabel,
                                            modifier = Modifier.size(21.dp)
                                        )
                                        else -> Icon(
                                            painter = painterResource(tab.drawableRes!!),
                                            contentDescription = tabLabel,
                                            modifier = Modifier.size(22.dp)
                                        )
                                    }
                                },
                                label = { Text(tabLabel, style = MaterialTheme.typography.labelSmall) }
                            )
                        }
                    }
                }
            }
        }
    ) { padding ->
        val enterAnim = if (reduceMotion) EnterTransition.None else fadeIn(tween(Style.motion))
        val exitAnim = if (reduceMotion) ExitTransition.None else fadeOut(tween(Style.motion))
        NavHost(
            navController = nav,
            startDestination = "Home",
            modifier = Modifier.padding(padding).consumeWindowInsets(padding),
            enterTransition = { enterAnim },
            exitTransition = { exitAnim }
        ) {
            composable("Home") {
                Home(
                    s = state,
                    selectTab = ::selectTab,
                    openChapter = ::openChapter,
                    openSubjectInLibrary = { subject ->
                        model.edit {
                            it.copy(
                                libraryBoard = state.prefs.effectiveLibraryBoard(),
                                libraryGrade = state.catalogue.entries
                                    .firstOrNull { ch -> ch.subject == subject }?.grade
                                    ?: state.prefs.effectiveLibraryGrade(),
                                librarySubject = subject
                            )
                        }
                        selectTab("Library")
                    },
                    openSearchInLibrary = {
                        focusLibrarySearch = true
                        selectTab("Library")
                    }
                )
            }
            composable("Library") {
                Library(
                    s = state,
                    model = model,
                    initialFocusSearch = focusLibrarySearch,
                    onSearchFocusConsumed = { focusLibrarySearch = false },
                    openChapter = ::openChapter,
                    openPractice = { chapterId ->
                        practiceChapterId = chapterId
                        selectTab("Practice")
                    },
                    onRequestImport = ::requestImport
                )
            }
            composable("Practice") {
                Practice(
                    s = state,
                    model = model,
                    initialChapterId = practiceChapterId,
                    onChapterSelected = { practiceChapterId = it },
                    openLibrary = { selectTab("Library") }
                )
            }
            composable("Saved") {
                Saved(
                    s = state,
                    model = model,
                    openChapter = ::openChapter,
                    openLibrary = { selectTab("Library") }
                )
            }
            composable("Settings") {
                Settings(
                    p = state.prefs,
                    model = model,
                    onRequestImport = ::requestImport
                )
            }
            composable(
                route = "read/{chapterId}/{blockId}",
                arguments = listOf(
                    navArgument("chapterId") { type = NavType.StringType },
                    navArgument("blockId") { type = NavType.StringType }
                )
            ) { backStack ->
                val chapterId = backStack.arguments?.getString("chapterId").orEmpty()
                val blockId = backStack.arguments?.getString("blockId").orEmpty()
                Reader(
                    s = state,
                    model = model,
                    chapterId = Uri.decode(chapterId),
                    target = Uri.decode(blockId),
                    back = { nav.popBackStack() }
                )
            }
        }
    }

    importPreview?.let { preview ->
        ImportPreviewDialog(
            preview = preview,
            language = state.prefs.language,
            onConfirm = {
                val chosen = preview
                importPreview = null
                scope.launch {
                    model.commitImport(chosen)
                        .onSuccess { meta ->
                            model.edit {
                                it.copy(
                                    libraryBoard = meta.curricula.firstOrNull() ?: it.board,
                                    libraryGrade = meta.grade,
                                    librarySubject = meta.subject
                                )
                            }
                            importSuccessMessage = "Imported \"${meta.name(state.prefs.language)}\" (revision ${meta.revision})."
                        }
                        .onFailure { err ->
                            importError = err.message ?: "Failed to save imported chapter."
                        }
                }
            },
            onDismiss = { importPreview = null }
        )
    }

    importError?.let { msg ->
        AlertDialog(
            onDismissRequest = { importError = null },
            title = { Text("Import failed") },
            text = { Text(msg) },
            confirmButton = { TextButton(onClick = { importError = null }) { Text("OK") } }
        )
    }

    importSuccessMessage?.let { msg ->
        AlertDialog(
            onDismissRequest = { importSuccessMessage = null },
            title = { Text("Chapter imported") },
            text = { Text(msg) },
            confirmButton = {
                Button(onClick = {
                    importSuccessMessage = null
                    selectTab("Library")
                }) { Text("View in Library") }
            },
            dismissButton = {
                TextButton(onClick = { importSuccessMessage = null }) { Text("Done") }
            }
        )
    }
}
