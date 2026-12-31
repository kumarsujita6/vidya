package io.github.kumarsujita6.vidya.data

import android.content.Context
import android.net.Uri
import io.github.kumarsujita6.vidya.domain.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import java.io.ByteArrayOutputStream
import java.io.File

private val catalogJson = Json { ignoreUnknownKeys = true }

class BundledAssetSource(private val context: Context) : ContentSource {
    override val sourceType: SourceType = SourceType.BUNDLED

    override fun readRaw(location: String): String =
        context.assets.open(location).bufferedReader(Charsets.UTF_8).use { it.readText() }

    fun readCatalog(): List<ChapterMetadata> {
        val raw = readRaw("catalog.json")
        val catalog = catalogJson.decodeFromString<CatalogFile>(raw)
        require(catalog.schemaVersion == 1) { "Unsupported catalog schema version: ${catalog.schemaVersion}" }
        return catalog.chapters.map { it.toMetadata() }
    }
}

class ImportedFileSource(private val context: Context) : ContentSource {
    override val sourceType: SourceType = SourceType.IMPORTED

    private val directory: File
        get() = File(context.filesDir, "chapters").apply { mkdirs() }

    override fun readRaw(location: String): String {
        val file = safeFile(location)
        return file.readText(Charsets.UTF_8)
    }

    fun writeAtomic(chapterId: String, rawJson: String): String {
        val safeId = stableSlug(chapterId)
        val fileName = "$safeId.json"
        val target = safeFile(fileName)
        val temp = File(directory, "$safeId.json.tmp")
        temp.writeText(rawJson, Charsets.UTF_8)
        if (target.exists()) target.delete()
        check(temp.renameTo(target)) { "Could not save imported chapter file." }
        return fileName
    }

    fun deleteFile(location: String) {
        val file = runCatching { safeFile(location) }.getOrNull() ?: return
        if (file.exists()) file.delete()
    }

    private fun safeFile(fileName: String): File {
        require(!fileName.contains('/') && !fileName.contains('\\') && !fileName.contains("..")) {
            "Invalid chapter file path."
        }
        val base = directory.canonicalFile
        val resolved = File(base, fileName).canonicalFile
        require(resolved.parentFile == base) { "Chapter path escapes private storage." }
        return resolved
    }
}

class LocalContentRepository(
    private val context: Context,
    private val ledger: Ledger,
    private val maxCachedChapters: Int = 4
) : ContentRepository, ChapterLoader {

    private val bundled = BundledAssetSource(context)
    private val imported = ImportedFileSource(context)
    private val cacheMutex = Mutex()
    private val cache = object : LinkedHashMap<String, Pair<Int, Chapter>>(8, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, Pair<Int, Chapter>>?): Boolean =
            size > maxCachedChapters
    }

    override suspend fun loadBundledCatalogue(): List<ChapterMetadata> = withContext(Dispatchers.IO) {
        bundled.readCatalog()
    }

    override suspend fun load(metadata: ChapterMetadata): Chapter = withContext(Dispatchers.IO) {
        val cacheKey = "${metadata.sourceType}:${metadata.id}"
        cacheMutex.withLock {
            cache[cacheKey]?.takeIf { it.first == metadata.revision }?.let { return@withLock it.second }
        }
        val raw = when (metadata.sourceType) {
            SourceType.BUNDLED -> bundled.readRaw(metadata.location)
            SourceType.IMPORTED -> imported.readRaw(metadata.location)
        }
        val decoded = parseChapter(raw)
        cacheMutex.withLock {
            cache[cacheKey] = metadata.revision to decoded
        }
        decoded
    }

    override suspend fun loadChapter(chapterId: String, catalogue: ChapterCatalogue): Chapter {
        val meta = catalogue.find(chapterId)
            ?: throw IllegalArgumentException("Chapter not found: $chapterId")
        return load(meta)
    }

    override suspend fun search(
        query: String,
        catalogue: ChapterCatalogue,
        teacher: Boolean,
        preferredLanguage: String
    ): List<SearchResult> = withContext(Dispatchers.IO) {
        val term = query.trim()
        if (term.isEmpty()) return@withContext emptyList()
        buildList {
            catalogue.entries.forEach { meta ->
                val chapter = runCatching { load(meta) }.getOrNull() ?: return@forEach
                addAll(chapter.search(term, teacher, preferredLanguage))
            }
        }
    }

    suspend fun previewImportFromUri(uri: Uri, catalogue: ChapterCatalogue): Result<ImportPreview> =
        withContext(Dispatchers.IO) {
            runCatching {
                val raw = readLimitedText(uri, MAX_IMPORT_BYTES)
                val validation = parseChapterForImport(raw, MAX_IMPORT_BYTES)
                val chapter = validation.chapter ?: error(validation.error ?: "Invalid chapter file.")
                val (conflict, existingRev) = classifyImportConflict(chapter, catalogue)
                val meta = chapterToImportedMetadata(chapter, "${stableSlug(chapter.id)}.json")
                ImportPreview(
                    chapter = chapter,
                    metadata = meta,
                    rawJson = raw,
                    warnings = validation.warnings,
                    conflict = conflict,
                    existingRevision = existingRev
                )
            }
        }

    suspend fun commitImport(preview: ImportPreview): Result<ChapterMetadata> =
        withContext(Dispatchers.IO) {
            runCatching {
                check(preview.conflict != ImportConflict.BUNDLED_PROTECTED) {
                    "Bundled chapters cannot be overwritten."
                }
                check(preview.conflict != ImportConflict.DUPLICATE_REVISION &&
                    preview.conflict != ImportConflict.LOWER_REVISION
                ) {
                    "Import blocked because an equal or newer revision already exists."
                }
                val fileName = imported.writeAtomic(preview.chapter.id, preview.rawJson)
                val entity = ImportedChapter(
                    id = preview.chapter.id,
                    revision = preview.chapter.revision,
                    fileName = fileName,
                    importedAt = System.currentTimeMillis(),
                    titleEn = preview.chapter.title["en"].orEmpty(),
                    titleOr = preview.chapter.title["or"].orEmpty(),
                    grade = preview.chapter.grade,
                    subject = preview.chapter.subject,
                    book = preview.chapter.book,
                    curricula = Json.encodeToString(preview.chapter.curricula),
                    languages = Json.encodeToString(preview.chapter.availableLanguages().sorted()),
                    blockCount = preview.chapter.blocks.size,
                    questionCount = preview.chapter.questions().size,
                    isDemo = false
                )
                ledger.upsertImported(entity)
                cacheMutex.withLock {
                    cache.remove("${SourceType.IMPORTED}:${preview.chapter.id}")
                }
                entity.toMetadata()
            }
        }

    suspend fun deleteImported(metadata: ChapterMetadata): Result<Unit> =
        withContext(Dispatchers.IO) {
            runCatching {
                check(metadata.sourceType == SourceType.IMPORTED) {
                    "Bundled chapters cannot be removed."
                }
                ledger.deleteImported(metadata.id)
                imported.deleteFile(metadata.location)
                cacheMutex.withLock {
                    cache.remove("${SourceType.IMPORTED}:${metadata.id}")
                }
                Unit
            }
        }

    private fun readLimitedText(uri: Uri, maxBytes: Int): String {
        val stream = context.contentResolver.openInputStream(uri)
            ?: error("Unable to open the selected file.")
        return stream.use { input ->
            val output = ByteArrayOutputStream()
            val buffer = ByteArray(8192)
            var total = 0
            while (true) {
                val read = input.read(buffer)
                if (read <= 0) break
                total += read
                if (total > maxBytes) {
                    error("File exceeds the ${maxBytes / (1024 * 1024)} MB import limit.")
                }
                output.write(buffer, 0, read)
            }
            output.toString(Charsets.UTF_8.name())
        }
    }
}
