package io.github.kumarsujita6.vidya

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.animation.*
import androidx.compose.animation.core.tween
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalView
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import androidx.core.view.WindowCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.compose.*
import io.github.kumarsujita6.vidya.feature.*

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
                if (state.prefs.ready) Navigation(state, model)
                else Scaffold { Box(Modifier.padding(it)) { Welcome(state.prefs, model) } }
            }
        }
    }
}

private val tabs = mapOf(
    "Home" to Icons.Default.Home, "Library" to Icons.AutoMirrored.Filled.List,
    "Practice" to Icons.Default.Edit, "Saved" to Icons.Default.Favorite,
    "Settings" to Icons.Default.Settings
)

@Composable
private fun Navigation(state: Shelf, model: LibraryModel) {
    val nav = rememberNavController()
    val entry by nav.currentBackStackEntryAsState()
    val current = entry?.destination?.route ?: "Home"
    fun select(tab: String) {
        if (tab != current) nav.navigate(tab) {
            popUpTo("Home") { saveState = true }
            launchSingleTop = true
            restoreState = true
        }
    }
    fun open(block: String) = nav.navigate("read/$block")
    Scaffold(bottomBar = {
        if (current in tabs) NavigationBar {
            tabs.forEach { (name, icon) ->
                NavigationBarItem(current == name, { select(name) },
                    icon = { Icon(icon, null, Modifier.size(Style.icon)) },
                    label = { Text(name) })
            }
        }
    }) { padding ->
        NavHost(nav, "Home", Modifier.padding(padding).consumeWindowInsets(padding),
            enterTransition = { fadeIn(tween(Style.motion)) },
            exitTransition = { fadeOut(tween(Style.motion)) }) {
            composable("Home") { Home(state, ::select, ::open) }
            composable("Library") { Library(state, model, ::open) }
            composable("Practice") { Practice(state, model) }
            composable("Saved") { Saved(state, model, ::open) }
            composable("Settings") { Settings(state.prefs, model) }
            composable("read/{block}") {
                Reader(state, model, it.arguments?.getString("block").orEmpty()) { nav.popBackStack() }
            }
        }
    }
}
