"""Safe, resumable HTTPS PDF download engine with SSRF blocking and SHA-256 verification."""

from __future__ import annotations

import hashlib
import ipaddress
import socket
import threading
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
import pypdfium2 as pdfium

from . import pdf_service
from .database import require
from .providers import USER_AGENT, SourceRegistry, make_tls_context, utc_now_iso

MAX_DOWNLOAD_BYTES = 120 * 1024 * 1024
MAX_REDIRECTS = 5
MAX_RETRIES = 3
MIN_REQUEST_INTERVAL = 0.8
_rate_lock = threading.Lock()
_last_host_request: dict[str, float] = {}
_concurrency = threading.Semaphore(2)
_active_controls: dict[int, tuple[threading.Event, threading.Event]] = {}
_controls_lock = threading.Lock()


def _is_forbidden_ip(ip_text: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip_text)
    except ValueError:
        return True
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def validate_source_url(
    url: str,
    allowed_hosts: set[str] | None = None,
    allow_local_test: bool = False,
) -> str:
    """Validate URL scheme, host allowlist, and block loopback/private/metadata SSRF targets."""
    cleaned = url.strip()
    require(cleaned, "Enter a source PDF URL.")
    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    require(host, "URL must include a hostname.")

    if allow_local_test:
        require(parsed.scheme in ("http", "https"), "Only HTTP/HTTPS URLs are permitted.")
        return cleaned

    require(parsed.scheme == "https", "Only HTTPS source URLs are allowed.")
    require(not parsed.username and not parsed.password, "Embedded credentials in URLs are forbidden.")
    if allowed_hosts is not None:
        require(
            host in {h.lower() for h in allowed_hosts},
            f"Host '{host}' is not in the approved official source list.",
        )
    if host in ("localhost", "ip6-localhost") or host.endswith(".local"):
        raise ValueError("Local network addresses cannot be fetched.")
    # Reject raw private/loopback IP literals.
    try:
        ipaddress.ip_address(host)
        if _is_forbidden_ip(host):
            raise ValueError("Private or loopback IP addresses cannot be fetched.")
    except ValueError as exc:
        if "Private or loopback" in str(exc):
            raise
    # Resolve DNS defensively when possible and block private targets.
    try:
        infos = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
        for info in infos:
            if _is_forbidden_ip(info[4][0]):
                raise ValueError(f"Blocked non-public destination for '{host}'.")
    except socket.gaierror:
        pass
    return cleaned


def _throttle_host(host: str, min_interval: float) -> None:
    if min_interval <= 0:
        return
    with _rate_lock:
        now = time.monotonic()
        last = _last_host_request.get(host, 0.0)
        wait = min_interval - (now - last)
        if wait > 0:
            time.sleep(wait)
        _last_host_request[host] = time.monotonic()


def validate_pdf_bytes_and_file(path: Path) -> tuple[bool, str, int]:
    """Check PDF magic header, detect HTML error payloads, and verify PDFium parsing."""
    if not path.exists() or path.stat().st_size < 16:
        return False, "Downloaded file is empty or truncated.", 0
    with path.open("rb") as fh:
        head = fh.read(512)
    stripped = head.lstrip().lower()
    if stripped.startswith((b"<!doctype", b"<html", b"<head", b"<?xml")):
        return False, "Server returned an HTML/XML page instead of a PDF file.", 0
    if not head.startswith(b"%PDF-"):
        return False, "File does not begin with a valid %PDF- signature.", 0
    try:
        with pdf_service.pdf_lock, pdfium.PdfDocument(str(path)) as pdf:
            page_count = len(pdf)
        if page_count <= 0 or page_count > 3000:
            return False, f"Unexpected PDF page count ({page_count}).", 0
        return True, "", page_count
    except Exception as exc:  # noqa: BLE001
        return False, f"PDF could not be parsed: {type(exc).__name__}", 0


def recover_interrupted_downloads(db) -> int:
    """Reset any jobs left 'Running' after abrupt exit back to 'Paused'."""
    rows = db.rows("select id from acquisition_jobs where state='Running'")
    for r in rows:
        db.update_row(
            "acquisition_jobs",
            r["id"],
            state="Paused",
            updated_at=utc_now_iso(),
            error="Interrupted by Studio restart. Resume to continue.",
        )
    return len(rows)


def _register_controls(job_id: int) -> tuple[threading.Event, threading.Event]:
    with _controls_lock:
        cancel = threading.Event()
        pause = threading.Event()
        _active_controls[job_id] = (cancel, pause)
        return cancel, pause


def request_cancel(job_id: int) -> None:
    with _controls_lock:
        pair = _active_controls.get(job_id)
        if pair:
            pair[0].set()


def request_pause(job_id: int) -> None:
    with _controls_lock:
        pair = _active_controls.get(job_id)
        if pair:
            pair[1].set()


def enqueue_download(
    db,
    url: str,
    target_book: int,
    label: str = "",
    catalogue_chapter: int | None = None,
    chapter_num: int | None = None,
    allowed_hosts: set[str] | None = None,
    allow_local_test: bool = False,
) -> int:
    db.get("books", target_book)
    safe_url = validate_source_url(url, allowed_hosts=allowed_hosts, allow_local_test=allow_local_test)
    existing = db.rows(
        "select id from acquisition_jobs where url=? and target_book=? and state in ('Queued','Running','Paused')",
        safe_url,
        target_book,
    )
    if existing:
        return existing[0]["id"]
    now = utc_now_iso()
    job_id = db.add(
        "acquisition_jobs",
        job_type="pdf_download",
        state="Queued",
        url=safe_url,
        target_book=target_book,
        catalogue_chapter=catalogue_chapter,
        chapter_num=chapter_num,
        label=label or Path(urlparse(safe_url).path).name or "chapter.pdf",
        updated_at=now,
    )
    db.event("Queued PDF download", f"job #{job_id}: {safe_url}")
    return job_id


class DownloadService:
    """Executes resumable HTTPS PDF downloads with strict validation and atomic completion."""

    def __init__(self, registry: SourceRegistry | None = None, min_interval: float = MIN_REQUEST_INTERVAL):
        self.registry = registry or SourceRegistry()
        self.min_interval = min_interval

    def run_job(
        self,
        store,
        job_id: int,
        client: httpx.Client | None = None,
        allow_local_test: bool = False,
        allowed_hosts: set[str] | None = None,
        max_bytes: int = MAX_DOWNLOAD_BYTES,
        cancel_event: threading.Event | None = None,
        pause_event: threading.Event | None = None,
    ) -> dict:
        if cancel_event is None or pause_event is None:
            reg_cancel, reg_pause = _register_controls(job_id)
            cancel_event = cancel_event or reg_cancel
            pause_event = pause_event or reg_pause

        with store.transaction(True) as db:
            job = db.get("acquisition_jobs", job_id)
            if job["state"] == "Completed":
                return {"state": "Completed", "doc_id": job["doc_id"]}
            if job["state"] == "Cancelled":
                return {"state": "Cancelled"}
            url = job["url"]
            partial_name = job["temp_path"] or f"job-{job_id}.part"
            partial_path = store.root / "sources/partial" / partial_name
            partial_path.parent.mkdir(parents=True, exist_ok=True)
            db.update_row(
                "acquisition_jobs",
                job_id,
                state="Running",
                temp_path=partial_name,
                started_at=job["started_at"] or utc_now_iso(),
                updated_at=utc_now_iso(),
                error="",
            )

        hosts = allowed_hosts if allowed_hosts is not None else self.registry.allowed_hosts()
        owns_client = client is None
        if owns_client:
            client = httpx.Client(
                verify=make_tls_context(),
                timeout=httpx.Timeout(connect=10.0, read=30.0, write=10.0, pool=10.0),
                follow_redirects=False,
                headers={"User-Agent": USER_AGENT},
            )

        try:
            with _concurrency:
                return self._execute_with_retries(
                    store,
                    job_id,
                    url,
                    partial_path,
                    client,
                    hosts,
                    allow_local_test,
                    max_bytes,
                    cancel_event,
                    pause_event,
                )
        finally:
            if owns_client:
                client.close()
            with _controls_lock:
                _active_controls.pop(job_id, None)

    def _resolve_stream_url(
        self,
        url: str,
        allowed_hosts: set[str],
        allow_local_test: bool,
        client: httpx.Client,
        resume_offset: int,
    ) -> tuple[str, httpx.Response]:
        current = validate_source_url(url, allowed_hosts=allowed_hosts, allow_local_test=allow_local_test)
        for _ in range(MAX_REDIRECTS + 1):
            host = (urlparse(current).hostname or "").lower()
            _throttle_host(host, 0.0 if allow_local_test else self.min_interval)
            headers = {"Range": f"bytes={resume_offset}-"} if resume_offset > 0 else {}
            req = client.build_request("GET", current, headers=headers)
            resp = client.send(req, stream=True)
            if resp.status_code in (301, 302, 303, 307, 308):
                location = resp.headers.get("location", "")
                resp.close()
                require(location, "Redirect response missing Location header.")
                current = urljoin(current, location)
                current = validate_source_url(
                    current, allowed_hosts=allowed_hosts, allow_local_test=allow_local_test
                )
                continue
            return current, resp
        raise ValueError("Too many HTTP redirects.")

    def _execute_with_retries(
        self,
        store,
        job_id: int,
        url: str,
        partial_path: Path,
        client: httpx.Client,
        allowed_hosts: set[str],
        allow_local_test: bool,
        max_bytes: int,
        cancel_event: threading.Event,
        pause_event: threading.Event,
    ) -> dict:
        last_err = ""
        for attempt in range(MAX_RETRIES):
            if cancel_event.is_set():
                return self._finish_cancelled(store, job_id, partial_path)
            if pause_event.is_set():
                return self._finish_paused(store, job_id, partial_path)
            try:
                return self._attempt_download(
                    store,
                    job_id,
                    url,
                    partial_path,
                    client,
                    allowed_hosts,
                    allow_local_test,
                    max_bytes,
                    cancel_event,
                    pause_event,
                )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_err = f"{type(exc).__name__}: {str(exc)[:180]}"
                with store.transaction(True) as db:
                    db.update_row(
                        "acquisition_jobs",
                        job_id,
                        retries=attempt + 1,
                        error=last_err,
                        updated_at=utc_now_iso(),
                    )
                if attempt + 1 < MAX_RETRIES and not cancel_event.is_set() and not pause_event.is_set():
                    time.sleep(min(4.0, 0.4 * (2 ** attempt)))
            except ValueError as exc:
                last_err = str(exc)[:300]
                break

        with store.transaction(True) as db:
            db.update_row(
                "acquisition_jobs",
                job_id,
                state="Failed",
                error=last_err or "Download failed.",
                updated_at=utc_now_iso(),
            )
            db.event("Download failed", f"job #{job_id}: {last_err}")
        return {"state": "Failed", "error": last_err}

    def _attempt_download(
        self,
        store,
        job_id: int,
        url: str,
        partial_path: Path,
        client: httpx.Client,
        allowed_hosts: set[str],
        allow_local_test: bool,
        max_bytes: int,
        cancel_event: threading.Event,
        pause_event: threading.Event,
    ) -> dict:
        resume_offset = partial_path.stat().st_size if partial_path.exists() else 0
        final_url, resp = self._resolve_stream_url(
            url, allowed_hosts, allow_local_test, client, resume_offset
        )
        try:
            if resp.status_code == 416 and resume_offset > 0:
                # Server says range not satisfiable; restart cleanly from 0.
                resp.close()
                partial_path.unlink(missing_ok=True)
                resume_offset = 0
                final_url, resp = self._resolve_stream_url(
                    url, allowed_hosts, allow_local_test, client, 0
                )
            require(
                resp.status_code in (200, 206),
                f"HTTP {resp.status_code} from source server.",
            )
            ctype = resp.headers.get("content-type", "").lower()
            if any(bad in ctype for bad in ("text/html", "text/plain", "application/json", "text/xml")):
                raise ValueError(f"Unsupported content type '{ctype}'. Expected application/pdf.")
            if resp.status_code == 200 and resume_offset > 0:
                # Server ignored Range header; restart cleanly.
                resume_offset = 0
                partial_path.unlink(missing_ok=True)
            content_length = int(resp.headers.get("content-length") or 0)
            total_expected = resume_offset + content_length if content_length > 0 else 0
            if total_expected > max_bytes:
                raise ValueError(f"File exceeds the {max_bytes // (1024 * 1024)} MiB size limit.")
            etag = resp.headers.get("etag", "")
            downloaded = resume_offset
            mode = "ab" if resp.status_code == 206 and resume_offset > 0 else "wb"
            with partial_path.open(mode) as out:
                for chunk in resp.iter_bytes(chunk_size=65536):
                    if cancel_event.is_set():
                        out.flush()
                        return self._finish_cancelled(store, job_id, partial_path)
                    if pause_event.is_set():
                        out.flush()
                        return self._finish_paused(store, job_id, partial_path)
                    if not chunk:
                        continue
                    downloaded += len(chunk)
                    if downloaded > max_bytes:
                        raise ValueError(f"Download exceeded {max_bytes // (1024 * 1024)} MiB limit.")
                    out.write(chunk)
                    if downloaded % (256 * 1024) < 65536:
                        with store.transaction(True) as db:
                            db.update_row(
                                "acquisition_jobs",
                                job_id,
                                bytes_downloaded=downloaded,
                                total_bytes=total_expected,
                                etag=etag,
                                updated_at=utc_now_iso(),
                            )
        finally:
            resp.close()

        # Verify PDF integrity strictly before moving out of partial storage.
        ok, reason, page_count = validate_pdf_bytes_and_file(partial_path)
        if not ok:
            partial_path.unlink(missing_ok=True)
            raise ValueError(reason)

        data = partial_path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()

        with store.transaction(True) as db:
            job = db.get("acquisition_jobs", job_id)
            dup = db.rows("select id, name from documents where digest=?", digest)
            if dup:
                doc_id = dup[0]["id"]
                partial_path.unlink(missing_ok=True)
                status_note = f"Duplicate of '{dup[0]['name']}'"
            else:
                # Register atomically using the existing PDF registration pipeline.
                label = job["label"] or "downloaded.pdf"
                if not label.lower().endswith(".pdf"):
                    label += ".pdf"
                doc_id = pdf_service.register(db, job["target_book"], label, data)
                db.update_row(
                    "documents",
                    doc_id,
                    source_url=final_url,
                    source_provider="ncert" if "ncert.nic.in" in final_url else "url",
                    chapter_num=job["chapter_num"],
                    source_checksum=digest,
                )
                partial_path.unlink(missing_ok=True)
                status_note = ""
            if job["catalogue_chapter"]:
                cc = db.get("catalogue_chapters", job["catalogue_chapter"])
                if cc["sha256"] and cc["sha256"] != digest:
                    db.update_row("documents", doc_id, modified_flag=1)
                    db.update_row(
                        "catalogue_chapters",
                        job["catalogue_chapter"],
                        status="Needs review",
                        sha256=digest,
                        etag=etag,
                        last_checked=utc_now_iso(),
                    )
                else:
                    db.update_row(
                        "catalogue_chapters",
                        job["catalogue_chapter"],
                        status="Downloaded",
                        local_doc=doc_id,
                        sha256=digest,
                        etag=etag,
                        content_length=len(data),
                        last_checked=utc_now_iso(),
                    )
            now = utc_now_iso()
            db.update_row(
                "acquisition_jobs",
                job_id,
                state="Completed",
                bytes_downloaded=len(data),
                total_bytes=len(data),
                sha256=digest,
                etag=etag,
                doc_id=doc_id,
                error=status_note,
                completed_at=now,
                updated_at=now,
            )
            db.event("Completed PDF acquisition", f"doc #{doc_id} ({page_count}p, {digest[:12]})")
        return {
            "state": "Completed",
            "doc_id": doc_id,
            "sha256": digest,
            "pages": page_count,
            "duplicate": bool(dup),
        }

    def _finish_cancelled(self, store, job_id: int, partial_path: Path) -> dict:
        partial_path.unlink(missing_ok=True)
        with store.transaction(True) as db:
            db.update_row(
                "acquisition_jobs",
                job_id,
                state="Cancelled",
                error="Cancelled by user.",
                updated_at=utc_now_iso(),
            )
        return {"state": "Cancelled"}

    def _finish_paused(self, store, job_id: int, partial_path: Path) -> dict:
        size = partial_path.stat().st_size if partial_path.exists() else 0
        with store.transaction(True) as db:
            db.update_row(
                "acquisition_jobs",
                job_id,
                state="Paused",
                bytes_downloaded=size,
                updated_at=utc_now_iso(),
            )
        return {"state": "Paused", "bytes_downloaded": size}
