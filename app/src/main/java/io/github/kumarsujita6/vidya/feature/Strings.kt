package io.github.kumarsujita6.vidya.feature

import io.github.kumarsujita6.vidya.domain.BOTH
import io.github.kumarsujita6.vidya.domain.EN
import io.github.kumarsujita6.vidya.domain.OR

/**
 * Resolves academic block labels strictly in the active content language
 * so Odia reading never displays stray English educational labels.
 * Returns empty string for headings and paragraphs (rendered purely via typography).
 */
fun educationalBlockLabel(type: String, language: String): String {
    if (type == "heading" || type == "paragraph") return ""
    val en = when (type) {
        "definition" -> "Definition"
        "example" -> "Example"
        "activity" -> "Activity"
        "observation" -> "Observation"
        "conclusion" -> "Conclusion"
        "important_concept" -> "Important concept"
        "common_mistake" -> "Common mistake"
        "teacher_tip" -> "Teacher tip"
        "revision_point" -> "Revision point"
        "question" -> "Question"
        "answer" -> "Answer"
        "table" -> "Comparison"
        "expression" -> "Expression"
        "figure_reference" -> "Figure reference"
        else -> type.replace('_', ' ').replaceFirstChar { it.uppercase() }
    }
    val or = when (type) {
        "definition" -> "ସଂଜ୍ଞା"
        "example" -> "ଉଦାହରଣ"
        "activity" -> "କାର୍ଯ୍ୟକଳାପ"
        "observation" -> "ପର୍ଯ୍ୟବେକ୍ଷଣ"
        "conclusion" -> "ଉପସଂହାର"
        "important_concept" -> "ଗୁରୁତ୍ୱପୂର୍ଣ୍ଣ ଧାରଣା"
        "common_mistake" -> "ସାଧାରଣ ଭୁଲ"
        "teacher_tip" -> "ଶିକ୍ଷକଙ୍କ ପରାମର୍ଶ"
        "revision_point" -> "ପୁନରାବୃତ୍ତି ବିନ୍ଦୁ"
        "question" -> "ପ୍ରଶ୍ନ"
        "answer" -> "ଉତ୍ତର"
        "table" -> "ତୁଳନା"
        "expression" -> "ପ୍ରକାଶ"
        "figure_reference" -> "ଚିତ୍ର ସୂଚନା"
        else -> en
    }
    return when (language) {
        OR -> or
        BOTH -> if (en == or) en else "$en  ·  $or"
        else -> en
    }
}

fun contentPhrase(language: String, en: String, or: String): String = when (language) {
    OR -> or
    BOTH -> "$en · $or"
    else -> en
}

fun shortLanguageBadge(language: String): String = when (language) {
    EN -> "EN"
    OR -> "ଓଡ଼ି"
    else -> "EN+ଓ"
}

fun nextLanguageMode(current: String): String = when (current) {
    EN -> OR
    OR -> BOTH
    else -> EN
}

fun formatClassBadge(grade: Int, language: String = EN): String = when (language) {
    OR -> "ଶ୍ରେଣୀ $grade"
    else -> "Class $grade"
}
