# VIDYA working agreement

Applies to Codex, Antigravity and contributors throughout the repository.

## Start a task
1. Read this file, docs/CURRENT_STATUS.md and the relevant section of docs/TASK_QUEUE.md. Consult only the design, architecture or editorial documents needed for the task.
2. Check git status. Identify the milestone, acceptance checks and affected files. Agree ownership in the queue before overlapping work. Leave another active task's files alone.
3. Preserve completed and uncommitted unrelated work. Edit working code incrementally. Never regenerate a project, use destructive Git operations or create nested repositories. Commit or publish only within the owner's instructions.

## Product invariants
- Native Kotlin and Compose. Keep lessons available offline, without accounts, ads, analytics, subscriptions or AI at runtime. Min SDK 26. Test paths containing spaces.
- Use the wrapper and version catalog. Keep application data private. Never commit secrets, signing material, local properties, machine paths, private source documents or generated drafts.
- Create original assets. Never import previous projects. Check redistribution rights and follow docs/CONTENT_STANDARD.md and docs/TRANSLATION_STANDARD.md. Keep identifiers permanent across languages and edits.
- Preserve existing positions and bookmarks. Export Room schemas with changes and test explicit migrations. Never use destructive fallback.
- Use actual persisted state, working controls and honest empty states. Check both modes, font scaling, dark theme, rotation, TalkBack and Odia shaping when touching UI.

## Work economically
Use targeted searches, deterministic scripts and small diffs. Avoid repeated full scans, wholesale document generation, unnecessary agents and repeated full builds. Prefer focused tests during development. No paid services, automatic API fallback, unofficial login automation or unattended agent loops. Everything required to build and read must remain usable without AI subscriptions.

## Finish
Run relevant tests after edits. At milestone boundaries run python tools/validate.py and the wrapper with testDebugUnitTest lintDebug assembleDebug. Inspect results and staged files. Report exact failures and untested paths. Never claim unexecuted checks. Update docs/CURRENT_STATUS.md and docs/TASK_QUEUE.md concisely, log significant decisions in docs/DECISIONS.md and leave a short handoff with changed paths, evidence, risks and next action. Never install a build on a device without permission.
