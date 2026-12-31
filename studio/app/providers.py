"""Official textbook source providers, catalogue caching, and edition alignment."""

from __future__ import annotations

import hashlib
import re
import ssl
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Protocol

import httpx

from .database import require

NCERT_CATALOGUE_URL = "https://ncert.nic.in/textbook.php"
NCERT_PDF_BASE = "https://ncert.nic.in/textbook/pdf/"
USER_AGENT = "VIDYA-Studio/0.3.1 (Educational Open-Source Tool)"
CACHE_TTL_HOURS = 24
SUPPORTED_GRADES = (6, 7, 8, 9, 10)
CORE_SUBJECTS = {
    "science": "Science",
    "mathematics": "Mathematics",
    "maths": "Mathematics",
    "social science": "Social Science",
    "english": "English",
    "odia": "Odia",
    "hindi": "Hindi",
    "sanskrit": "Sanskrit",
    "urdu": "Urdu",
    "vocational education": "Vocational Education",
    "arts": "Arts",
    "physical education and well being": "Physical Education",
    "computer science": "Computer Science",
}


def utc_now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_tls_context() -> ssl.SSLContext:
    """Use the OS trust store with full TLS certificate and hostname verification."""
    return ssl.create_default_context()


def strip_js_comments(source: str) -> str:
    """Remove JavaScript block and line comments without disturbing URLs inside quotes."""
    pattern = re.compile(
        r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')|(/\*[\s\S]*?\*/|//[^\r\n]*)',
        re.MULTILINE,
    )
    return pattern.sub(lambda m: m.group(1) if m.group(1) else "", source)


def detect_medium_and_language(title: str, book_code: str) -> tuple[str, str]:
    lower = title.lower()
    if "(hindi)" in lower or "hindi" in lower and "english" not in lower:
        return "Hindi", "hi"
    if "(odia)" in lower or "(oriya)" in lower:
        return "Odia", "or"
    if "(urdu)" in lower:
        return "Urdu", "ur"
    for name in (
        "bengali",
        "bodo",
        "dogri",
        "konkani",
        "punjabi",
        "marathi",
        "gujarati",
        "gujrati",
        "tamil",
        "telugu",
        "kannada",
        "malayalam",
        "manipuri",
        "nepali",
        "santhali",
        "maithili",
        "kashmiri",
        "sindhi",
        "assamese",
        "sanskrit",
    ):
        if f"({name})" in lower:
            return name.title(), name[:2]
    # NCERT prefix convention: e.g., fh=Hindi, fu=Urdu, fe=English, for=Odia (heuristic fallback)
    if re.match(r"^[a-z]or", book_code):
        return "Odia", "or"
    if re.match(r"^[a-z]h", book_code):
        return "Hindi", "hi"
    if re.match(r"^[a-z]u", book_code):
        return "Urdu", "ur"
    return "English", "en"


def normalize_subject(raw_subject: str) -> str:
    cleaned = raw_subject.strip()
    return CORE_SUBJECTS.get(cleaned.lower(), cleaned)


@dataclass
class CatalogueChapterItem:
    chapter_num: int
    title: str
    url: str
    is_prelims: bool = False


@dataclass
class CatalogueBookItem:
    provider: str
    book_code: str
    curriculum: str
    grade: int
    subject: str
    medium: str
    language: str
    title: str
    publisher: str
    academic_year: str
    edition: str
    chapter_count: int
    official_url: str
    zip_url: str
    source_ref: str
    verification_status: str = "Discovered"
    rights_note: str = ""
    chapters: list[CatalogueChapterItem] = field(default_factory=list)


class TextbookProvider(Protocol):
    key: str
    name: str
    allowed_hosts: tuple[str, ...]
    catalogue_url: str

    def discover(self, client: httpx.Client | None = None) -> tuple[list[CatalogueBookItem], str]: ...


def parse_ncert_catalogue_html(html: str, checked_at: str | None = None) -> list[CatalogueBookItem]:
    """Parse active official NCERT book definitions from textbook.php JavaScript."""
    cleaned = strip_js_comments(html)
    block_re = re.compile(
        r'else\s+if\s*\(\s*\(?\s*document\.test\.tclass\.value\s*==\s*(\d+)\s*\)?\s*&&\s*'
        r'\(?\s*document\.test\.tsubject\.options\[sind\]\.text\s*==\s*"([^"]+)"\s*\)?\s*\)'
        r'\s*\{([^}]*)\}',
        re.IGNORECASE,
    )
    text_re = re.compile(r'document\.test\.tbook\.options\[(\d+)\]\.text\s*=\s*"([^"]+)"')
    val_re = re.compile(
        r'document\.test\.tbook\.options\[(\d+)\]\.value\s*=\s*"textbook\.php\?([a-z0-9]+)=(\d+)-(\d+)"',
        re.IGNORECASE,
    )
    books: list[CatalogueBookItem] = []
    seen_codes: set[str] = set()
    for grade_s, raw_subject, body in block_re.findall(cleaned):
        grade = int(grade_s)
        if grade not in SUPPORTED_GRADES:
            continue
        subject = normalize_subject(raw_subject)
        titles = {int(idx): t.strip() for idx, t in text_re.findall(body)}
        for idx_s, code, start_s, end_s in val_re.findall(body):
            idx = int(idx_s)
            raw_title = titles.get(idx, "").strip()
            if not raw_title or "select book" in raw_title.lower():
                continue
            code = code.lower()
            if code in seen_codes:
                continue
            seen_codes.add(code)
            ch_count = max(0, int(end_s))
            if ch_count <= 0:
                continue
            medium, lang = detect_medium_and_language(raw_title, code)
            if subject == "Odia":
                medium, lang = "Odia", "or"
            elif subject == "Hindi" and medium == "English":
                medium, lang = "Hindi", "hi"
            elif subject == "Urdu" and medium == "English":
                medium, lang = "Urdu", "ur"
            elif subject == "Sanskrit" and medium == "English":
                medium, lang = "Sanskrit", "sa"
            official_url = f"{NCERT_CATALOGUE_URL}?{code}={start_s}-{end_s}"
            zip_url = f"{NCERT_PDF_BASE}{code}dd.zip"
            chapters = [
                CatalogueChapterItem(
                    chapter_num=0,
                    title="Prelims / Front Matter",
                    url=f"{NCERT_PDF_BASE}{code}ps.pdf",
                    is_prelims=True,
                )
            ]
            for num in range(1, ch_count + 1):
                chapters.append(
                    CatalogueChapterItem(
                        chapter_num=num,
                        title=f"Chapter {num}",
                        url=f"{NCERT_PDF_BASE}{code}{num:02d}.pdf",
                        is_prelims=False,
                    )
                )
            books.append(
                CatalogueBookItem(
                    provider="ncert",
                    book_code=code,
                    curriculum="CBSE",
                    grade=grade,
                    subject=subject,
                    medium=medium,
                    language=lang,
                    title=raw_title,
                    publisher="NCERT",
                    academic_year="",
                    edition="Official Current Catalogue",
                    chapter_count=ch_count,
                    official_url=official_url,
                    zip_url=zip_url,
                    source_ref=official_url,
                    verification_status="Discovered",
                    rights_note="Official NCERT online textbook. Verify redistribution rights before publishing extracts.",
                    chapters=chapters,
                )
            )
    return books


class NcertProvider:
    """Official NCERT public catalogue discovery provider (no undocumented mirrors)."""

    key = "ncert"
    name = "NCERT Official Catalogue"
    allowed_hosts = ("ncert.nic.in", "www.ncert.nic.in")
    catalogue_url = NCERT_CATALOGUE_URL

    def discover(self, client: httpx.Client | None = None) -> tuple[list[CatalogueBookItem], str]:
        owns = client is None
        if owns:
            client = httpx.Client(
                verify=make_tls_context(),
                timeout=httpx.Timeout(connect=10.0, read=25.0, write=10.0, pool=10.0),
                follow_redirects=True,
                headers={"User-Agent": USER_AGENT},
            )
        try:
            resp = client.get(self.catalogue_url)
            resp.raise_for_status()
            body = resp.text
            sha = hashlib.sha256(body.encode("utf8", errors="replace")).hexdigest()
            books = parse_ncert_catalogue_html(body)
            require(books, "NCERT catalogue page returned no active Class 6–10 entries.")
            return books, sha
        finally:
            if owns:
                client.close()


class SourceRegistry:
    """Registry of approved textbook providers. Add SCERT/Odisha providers here when verified."""

    def __init__(self) -> None:
        self._providers: dict[str, TextbookProvider] = {}
        self.register(NcertProvider())

    def register(self, provider: TextbookProvider) -> None:
        self._providers[provider.key] = provider

    def get(self, key: str) -> TextbookProvider:
        require(key in self._providers, f"Unknown source provider: {key}")
        return self._providers[key]

    def list(self) -> list[TextbookProvider]:
        return list(self._providers.values())

    def allowed_hosts(self) -> set[str]:
        hosts: set[str] = set()
        for p in self._providers.values():
            hosts.update(h.lower() for h in p.allowed_hosts)
        return hosts


class EditionResolver:
    """Explicit edition matching without silently equating translated state-board books."""

    @staticmethod
    def resolve_alignment(db, source_book_id: int, target_book_id: int) -> dict:
        src = db.get("books", source_book_id)
        dst = db.get("books", target_book_id)
        same_curriculum = src["curriculum"] == dst["curriculum"]
        same_grade = src["grade"] == dst["grade"]
        same_subject = src["subject"] == dst["subject"]
        same_edition = bool(src["edition"] and src["edition"] == dst["edition"])
        if same_curriculum and same_grade and same_subject and same_edition:
            suggestion = "Unverified"
            reason = "Same board, class, subject and edition label; confirm chapter sequence manually."
        elif same_grade and same_subject:
            suggestion = "Different editions"
            reason = "Different board or edition; align chapters explicitly before sharing content."
        else:
            suggestion = "Independent content"
            reason = "Class or subject differs."
        return {
            "source": src["id"],
            "target": dst["id"],
            "suggested_alignment": suggestion,
            "reason": reason,
        }


class CatalogueService:
    """Caches and queries discovered official textbook catalogues in SQLite."""

    def __init__(self, registry: SourceRegistry | None = None):
        self.registry = registry or SourceRegistry()

    def is_cache_fresh(self, db, provider_key: str, ttl_hours: int = CACHE_TTL_HOURS) -> bool:
        rows = db.rows("select fetched_at, book_count from catalogue_cache where provider=?", provider_key)
        if not rows or not rows[0]["fetched_at"] or rows[0]["book_count"] <= 0:
            return False
        try:
            fetched = datetime.fromisoformat(rows[0]["fetched_at"])
        except ValueError:
            return False
        return datetime.now(UTC) - fetched < timedelta(hours=ttl_hours)

    def refresh(
        self,
        db,
        provider_key: str = "ncert",
        force: bool = False,
        client: httpx.Client | None = None,
    ) -> dict:
        provider = self.registry.get(provider_key)
        if not force and self.is_cache_fresh(db, provider_key):
            cache = db.one("select * from catalogue_cache where provider=?", provider_key)
            return {"status": "cached", "books": cache["book_count"], "fetched_at": cache["fetched_at"]}
        books, sha = provider.discover(client=client)
        now = utc_now_iso()
        for item in books:
            existing = db.rows(
                "select id from catalogue_books where provider=? and book_code=? and edition=?",
                item.provider,
                item.book_code,
                item.edition,
            )
            if existing:
                cb_id = existing[0]["id"]
                db.update_row(
                    "catalogue_books",
                    cb_id,
                    title=item.title,
                    subject=item.subject,
                    medium=item.medium,
                    language=item.language,
                    chapter_count=item.chapter_count,
                    official_url=item.official_url,
                    zip_url=item.zip_url,
                    source_ref=item.source_ref,
                    last_checked=now,
                )
            else:
                cb_id = db.add(
                    "catalogue_books",
                    provider=item.provider,
                    book_code=item.book_code,
                    curriculum=item.curriculum,
                    grade=item.grade,
                    subject=item.subject,
                    medium=item.medium,
                    language=item.language,
                    title=item.title,
                    publisher=item.publisher,
                    academic_year=item.academic_year,
                    edition=item.edition,
                    chapter_count=item.chapter_count,
                    official_url=item.official_url,
                    zip_url=item.zip_url,
                    source_ref=item.source_ref,
                    last_checked=now,
                    verification_status=item.verification_status,
                    rights_note=item.rights_note,
                )
            for ch in item.chapters:
                found_ch = db.rows(
                    "select id from catalogue_chapters where catalogue_book=? and chapter_num=? and is_prelims=?",
                    cb_id,
                    ch.chapter_num,
                    int(ch.is_prelims),
                )
                if found_ch:
                    db.update_row("catalogue_chapters", found_ch[0]["id"], url=ch.url, title=ch.title)
                else:
                    db.add(
                        "catalogue_chapters",
                        catalogue_book=cb_id,
                        chapter_num=ch.chapter_num,
                        title=ch.title,
                        url=ch.url,
                        is_prelims=int(ch.is_prelims),
                        status="Discovered",
                    )
        existing_cache = db.rows("select id from catalogue_cache where provider=?", provider_key)
        if existing_cache:
            db.update_row(
                "catalogue_cache",
                existing_cache[0]["id"],
                fetched_at=now,
                source_url=provider.catalogue_url,
                raw_sha256=sha,
                book_count=len(books),
                status="Fresh",
                notes="",
            )
        else:
            db.add(
                "catalogue_cache",
                provider=provider_key,
                fetched_at=now,
                source_url=provider.catalogue_url,
                raw_sha256=sha,
                book_count=len(books),
                status="Fresh",
                notes="",
            )
        db.event("Refreshed official catalogue", f"{provider_key}: {len(books)} books")
        return {"status": "refreshed", "books": len(books), "fetched_at": now, "sha256": sha}

    def query(
        self,
        db,
        provider: str = "",
        curriculum: str = "",
        grade: int = 0,
        subject: str = "",
        medium: str = "English",
        year: str = "",
        edition: str = "",
    ) -> list[dict]:
        clauses = ["1=1"]
        args: list = []
        if provider:
            clauses.append("cb.provider=?")
            args.append(provider)
        if curriculum:
            clauses.append("cb.curriculum=?")
            args.append(curriculum)
        if grade:
            clauses.append("cb.grade=?")
            args.append(grade)
        if subject:
            clauses.append("cb.subject=?")
            args.append(subject)
        if medium and medium != "All":
            clauses.append("cb.medium=?")
            args.append(medium)
        if year:
            clauses.append("cb.academic_year=?")
            args.append(year)
        if edition:
            clauses.append("cb.edition=?")
            args.append(edition)
        where = " and ".join(clauses)
        rows = db.rows(
            f"""select cb.*,
                   (select count(*) from catalogue_chapters cc where cc.catalogue_book=cb.id and cc.is_prelims=0) ch_total,
                   (select count(*) from catalogue_chapters cc where cc.catalogue_book=cb.id and cc.local_doc is not null) ch_local,
                   (select count(*) from catalogue_chapters cc where cc.catalogue_book=cb.id and cc.status='Verified') ch_verified
                from catalogue_books cb
                where {where}
                order by cb.grade, cb.subject, cb.medium, cb.title""",
            *args,
        )
        return rows

    def verify_chapter_url(
        self,
        db,
        catalogue_chapter_id: int,
        client: httpx.Client | None = None,
    ) -> dict:
        ch = db.get("catalogue_chapters", catalogue_chapter_id)
        now = utc_now_iso()
        owns = client is None
        if owns:
            client = httpx.Client(
                verify=make_tls_context(),
                timeout=httpx.Timeout(connect=10.0, read=15.0, write=10.0, pool=10.0),
                follow_redirects=False,
                headers={"User-Agent": USER_AGENT},
            )
        try:
            resp = client.head(ch["url"])
            if resp.status_code == 405:
                resp = client.get(ch["url"], headers={"Range": "bytes=0-1023"})
            ctype = resp.headers.get("content-type", "").lower()
            clen = int(resp.headers.get("content-length") or 0)
            etag = resp.headers.get("etag", "")
            ok = resp.status_code in (200, 206) and ("pdf" in ctype or ch["url"].lower().endswith(".pdf"))
            if ok:
                new_status = "Downloaded" if ch["local_doc"] else "Verified"
                if ch["etag"] and etag and ch["etag"] != etag and ch["local_doc"]:
                    new_status = "Needs review"
                    db.update_row("documents", ch["local_doc"], modified_flag=1)
                db.update_row(
                    "catalogue_chapters",
                    catalogue_chapter_id,
                    status=new_status,
                    last_checked=now,
                    content_length=clen,
                    etag=etag,
                )
                return {"ok": True, "status": new_status, "content_length": clen, "etag": etag}
            db.update_row(
                "catalogue_chapters",
                catalogue_chapter_id,
                status="Unavailable",
                last_checked=now,
            )
            return {"ok": False, "status": "Unavailable", "http_status": resp.status_code}
        except Exception as exc:  # noqa: BLE001
            db.update_row(
                "catalogue_chapters",
                catalogue_chapter_id,
                status="Unavailable",
                last_checked=now,
            )
            return {"ok": False, "status": "Unavailable", "error": str(exc)[:240]}
        finally:
            if owns:
                client.close()
