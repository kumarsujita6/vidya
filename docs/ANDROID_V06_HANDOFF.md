# Offline reader handoff after Studio 0.5.0

## Current Android 0.2.0 contract

The importer accepts one strict schema-v1 chapter JSON up to **2,097,152 UTF-8 bytes**. Studio keeps teaching revisions, response history, original evidence and approval records privately. Use Exports for an eligible chapter. A testing draft remains private. Check both languages, permissions and teacher approval before distribution. Never split or truncate text to meet a size limit without editorial review.

A scratch JVM harness exercised the compiled production Kotlin parseChapterForImport and classifyImportConflict functions with a fresh 20-block Studio sample. The bilingual file passed, including table rows, questions, answers, choices and a figure reference. The English-only variant produced a warning. Long mixed-script text, symbols and plain expressions survived. Reimport and increased revision produced distinct conflict decisions. Invalid order, schema 2 and an unknown imageUrl property were rejected. The exact byte limit passed and one byte over failed. The content validator also accepted both repository samples. Offline Gradle completed with cached tasks. No Android source change, installation, device import or rendering verdict.

A figure reference does not transport image bytes. Formulae remain plain expressions. No Studio database, raw provider responses, backup folders, source PDFs, book archives or future features can be imported by this path.

## Proposed next milestone

1. Define a versioned local book manifest with curriculum, class, stable book and edition IDs, chapter order, revision numbers, language availability, minimum reader version, asset rights and per-file sizes and checksums. Keep individual v1 import working.
2. Stage imports in private storage. Bound file counts, total expanded bytes and decoded dimensions. Reject traversal, external references, duplicate paths, broken links, incompatible features and checksum failures. Validate before committing an atomic catalogue update. On failure keep the previous readable version.
3. Keep stable chapter and block anchors across revisions. Distinguish duplicate, upgrade, conflict and downgrade. Support changed chapters only, history and rollback. Map bookmarks and positions explicitly and surface missing anchors. Export Room schemas and test non-destructive upgrades.
4. Store licensed images locally with captions, script-specific alternatives and zoom. Preserve equation text alongside accessible offline typesetting. Support stacked or parallel aligned languages, terminology, text scaling, screen readers and search. Flag missing languages and different editions.
5. Teacher mode can reveal answers and teaching notes. Student mode keeps practice answers closed until requested. Include only authorised resources in each package. Verify reading offline without login or a network.
6. Test interruption, limited storage, restored positions, repeated imports, changed ordering, malformed packages, API 26 and current devices. Require rights and editorial review before a future publication channel. A checksum alone establishes neither authorship nor permission.
