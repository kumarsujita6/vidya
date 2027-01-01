# Studio 0.4.4 verification

Local branch `feature/vidya-textbook-master-v0.4.4` from `af4eed9`. [Checkpoint record](V044_PROGRESS.md). All committed fixtures are synthetic. Detailed source and attempt diagnostics stay in the ignored workspace.

| Check | Result |
|---|---|
| Studio pytest | 152 passed, 124 unchanged and 28 new. One upstream Starlette TestClient warning |
| Ruff and JavaScript | Ruff clean. Node syntax checks and browser handler checks passed |
| Interactive Edge | Desktop 1440 × 950 and mobile 390 × 844. Disposable workspace, one mock response. Clicked preview, consent, single generation, resource visibility, source comparison, text size, theme, focus, chapter navigation, search, quality and local continuation preview. Mobile document width check passed |
| Portable content | Both bundled chapters passed structural validation |
| Offline Android | Wrapper unit tests, lint and debug assembly succeeded, mostly cached. 19 JVM results. No device installation or Android source edits |
| Data protection | Online SQLite backup before edits and migration backup. Schema 7 to 8 tested on a private copy and live store. Compared all prior rows in 43 tables. Integrity OK, zero foreign key violations. Original raw and both PDF hashes matched |
| Private pilot | Two incomplete sections retain 61 blocks, 2,861 text-field words. Source-origin projection shows 21 blocks and 912 words. All five local image payloads matched their hashes. Neither section approved |

The PDF has adjacent text lanes and oversized punctuation. The earlier gutter threshold used the largest font in a line. Heading classification and task starts separated the definition opening, question continuation and margin label. Relevant wording exists on neighboring lines and tasks. It was unavailable in the assigned scope. The new overlay retains both lanes for inspection. Neither the earlier provider output nor its completion flags were changed.

The pilot inventory has 213 items, 138 eligible, 75 auto-excluded, 30 partially mapped and 108 unmapped. Four IDs remain explicitly unresolved. Compare the original PDF for warning items, coincident glyphs, unverified figures and off-page matches. Mapped IDs are not proof of full academic coverage.

Balanced local comparison over the same fourteen stored tasks reduced eight calls to six. Estimated input excluding image tokens changed from 17,612 to 14,908. Instruction and schema overhead fell from 12,845 to 9,461 while the evidence envelope increased from 4,767 to 5,447. The default unfinished-only preview skips the two saved partial sections. It estimates 13,836 tokens before optional continuation. Fresh grouping suggests seven sections without rewriting the existing fourteen.

## Reproduce on disposable data

From Studio run the virtual environment's Python with `-m pytest -q`, Ruff with `check .`, `node --check app/static/studio.js`, `node tests/browser.cjs` and `python tests/reader_browser.py`. The last check needs Windows Edge, Node with native WebSocket and a free loopback port 18942. From the repository root run `python tools/validate.py` and `gradlew.bat --offline testDebugUnitTest lintDebug assembleDebug`.

## Limits

No live generation, OAuth, catalogue refresh or external academic audit was attempted. Native provider acceptance of the updated schema, actual token or time savings, real rate limits, accuracy and classroom sufficiency are unverified. No physical mobile device, TalkBack or native Odia review was performed. A human must judge source exclusions, provisional heading associations, duplicates, coverage, teaching quality, language and redistribution rights. Separate resources and images remain local. The Android v1 fallback exports all applied teaching blocks, without embedding private resources or creating new Android tabs.

## Launcher check

Verified both older servers came from this workspace and were idle before retiring them. Started the batch entry point on port 8765. A second launch reused the server. Health reported Studio 0.4.4 and schema 8. Dashboard, settings, AI Workspace, historical failure and both pilot reader views loaded. The live HTML contained 61 teaching passages with 21 visible initially, two partial labels and five distinct working local PNG routes. The provider attempt count stayed at three.
