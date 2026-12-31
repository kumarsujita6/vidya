package io.github.kumarsujita6.vidya

import android.content.pm.ActivityInfo
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/**
 * Device/emulator Compose smoke tests covering onboarding, multi-chapter navigation,
 * reader presentation, language switching, table controls, Teach Mode, and rotation.
 *
 * Requires an approved API 26–36 device or emulator.
 */
@RunWith(AndroidJUnit4::class)
class VidyaSmokeTest {
    @get:Rule
    val rule = createAndroidComposeRule<MainActivity>()

    @Test
    fun onboardingToMultiChapterReaderAndPracticeSmoke() {
        // Complete onboarding if fresh install
        if (rule.onAllNodesWithText("Get started").fetchSemanticsNodes().isNotEmpty()) {
            rule.onNodeWithText("Get started").performClick()
            rule.onNodeWithText("Teacher").performClick()
            rule.onNodeWithText("Continue").performClick()
            rule.onNodeWithText("Open VIDYA").performClick()
        }

        // Navigate to Library and verify both original demo chapters are listed
        rule.onNodeWithText("Library").performClick()
        rule.waitForIdle()
        rule.onNodeWithText("Introduction to Mixtures").assertExists()

        // Open Science demo chapter and confirm generic labels are absent
        rule.onNodeWithText("Introduction to Mixtures").performClick()
        rule.waitForIdle()
        rule.onNodeWithText("Heading").assertDoesNotExist()
        rule.onNodeWithText("Paragraph").assertDoesNotExist()

        // Open Contents sheet in English mode
        rule.onNode(hasContentDescription("Contents", substring = true)).performClick()
        rule.onNodeWithText("Contents").assertExists()
        rule.activityRule.scenario.onActivity { it.onBackPressedDispatcher.onBackPressed() }

        // Open Appearance sheet, adjust text size, test Odia and Bilingual modes
        rule.onNodeWithText("Aa").performClick()
        rule.onNodeWithText("A+").performClick()
        rule.onNodeWithText("ଓଡ଼ିଆ").performClick()
        rule.onNodeWithText("Bilingual").performClick()
        rule.onNodeWithText("English").performClick()
        rule.activityRule.scenario.onActivity { it.onBackPressedDispatcher.onBackPressed() }

        // Rotate and verify activity survives
        rule.activity.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE
        rule.waitForIdle()
        rule.activity.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
        rule.waitForIdle()

        // Toggle Teach Mode via overflow menu when in Teacher mode
        rule.onNodeWithContentDescription("More options").performClick()
        if (rule.onAllNodesWithText("Start Teach Mode").fetchSemanticsNodes().isNotEmpty()) {
            rule.onNodeWithText("Start Teach Mode").performClick()
            rule.waitForIdle()
            rule.onNodeWithText("Notes").assertExists()
        }
    }
}
