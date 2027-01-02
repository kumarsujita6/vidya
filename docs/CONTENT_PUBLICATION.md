# Local publication preparation

Android 0.2.0 accepts a single strict UTF-8 chapter-v1 JSON file up to 2,097,152 bytes. The production parser supports single-language drafts with fallback warnings. Studio approved output still requires both titles, bilingual blocks and explicit source, academic, translation and rights checks. The portable validator expects bilingual material.

The Export task writes revisioned private chapter files through the existing exporter. Under exports/content each book gets an index and chapter/revision directories with chapter.json and manifest.json. Metadata includes package version 1, curriculum, grade, subject, title, year, edition, languages, chapter, revision, creation time, local source checksums, mode, content hash, reader version and rights. Asset lists are empty. No source PDF or restricted image is distributed.

**Future importer proposal** Validate a versioned manifest, chapter hash, reader version, stable IDs and rights for each permitted asset before staging an atomic book update. Preserve reader positions and bookmarks. Android currently imports only individual chapter files. Do not pass the index, manifest or directory to its importer.
