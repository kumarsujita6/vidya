"""Comprehensive Studio v0.3.1 tests: providers, downloader, bulk import, layout A–I, OCR, migrations & recovery."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import pytest
from fastapi.testclient import TestClient

import demo
import fixtures
from app import bulk_import, downloader, inventory, jobs, ocr, pdf_service
from app.database import ROOT, Store
from app.main import NAV, create_app
from app.migrations import SCHEMA_VERSION, backup_sqlite
from app.providers import CatalogueService, SourceRegistry, parse_ncert_catalogue_html

URL = "http://127.0.0.1:8765"
HEADERS = {"Origin": URL, "X-Vidya": "studio"}


@pytest.fixture
def empty_store(tmp_path):
    return Store(tmp_path / "studio_v031")


@pytest.fixture
def book_and_store(empty_store):
    with empty_store.transaction(True) as db:
        bid = inventory.book(
            db,
            {
                "title": "Synthetic Test Book",
                "curriculum": "CBSE",
                "grade": 6,
                "subject": "Science",
                "language": "en",
                "edition": "Test 1",
            },
        )
    return empty_store, bid


# --- Catalogue discovery, comment stripping & caching ---


SAMPLE_NCERT_HTML = """
<script>
else if((document.test.tclass.value==6) && (document.test.tsubject.options[sind].text=="Science"))
{
    document.test.tbook.options[0].text="..Select Book Title..";
    document.test.tbook.options[1].text="Curiosity";
    document.test.tbook.options[1].value="textbook.php?fecu1=0-12"
    //document.test.tbook.options[2].text="Old Rationalised Book";
    //document.test.tbook.options[2].value="textbook.php?feold=0-9"
}
else if((document.test.tclass.value==6) && (document.test.tsubject.options[sind].text=="Vocational Education"))
{
    document.test.tbook.options[0].text="..Select Book Title..";
    document.test.tbook.options[1].text="Kaushal Bodh (Odia)";
    document.test.tbook.options[1].value="textbook.php?forkb1=0-6"
}
/*
else if((document.test.tclass.value==7) && (document.test.tsubject.options[sind].text=="Science"))
{
    document.test.tbook.options[1].text="Commented Out Book";
    document.test.tbook.options[1].value="textbook.php?fecom=0-8"
}
*/
</script>
"""


def test_ncert_parser_ignores_comments_and_detects_odia():
    books = parse_ncert_catalogue_html(SAMPLE_NCERT_HTML)
    codes = {b.book_code for b in books}
    assert codes == {"fecu1", "forkb1"}
    sci = next(b for b in books if b.book_code == "fecu1")
    assert sci.grade == 6 and sci.subject == "Science" and sci.medium == "English"
    assert sci.chapter_count == 12 and len(sci.chapters) == 13  # prelims + 12
    assert sci.chapters[1].url.endswith("/fecu101.pdf")
    odia = next(b for b in books if b.book_code == "forkb1")
    assert odia.medium == "Odia" and odia.language == "or"


def test_catalogue_caching_and_force_refresh(empty_store):
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(200, text=SAMPLE_NCERT_HTML)

    transport = httpx.MockTransport(handler)
    service = CatalogueService(SourceRegistry())
    with httpx.Client(transport=transport) as client, empty_store.transaction(True) as db:
        r1 = service.refresh(db, "ncert", force=False, client=client)
        assert r1["status"] == "refreshed" and r1["books"] == 2
        r2 = service.refresh(db, "ncert", force=False, client=client)
        assert r2["status"] == "cached" and calls["count"] == 1
        r3 = service.refresh(db, "ncert", force=True, client=client)
        assert r3["status"] == "refreshed" and calls["count"] == 2
        assert len(service.query(db, grade=6, medium="English")) == 1
        assert len(service.query(db, grade=6, medium="Odia")) == 1


# --- SSRF validation & local HTTP downloader tests ---


@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///etc/passwd",
        "http://ncert.nic.in/textbook/pdf/fecu101.pdf",
        "https://127.0.0.1/secret.pdf",
        "https://169.254.169.254/latest/meta-data/",
        "https://evil.example.org/book.pdf",
        "https://user:pass@ncert.nic.in/textbook/pdf/fecu101.pdf",
    ],
)
def test_ssrf_and_scheme_blocking(bad_url):
    with pytest.raises(ValueError):
        downloader.validate_source_url(bad_url, allowed_hosts={"ncert.nic.in"})


def _serve_bytes(payload_bytes: bytes, content_type: str = "application/pdf", support_range: bool = True, html_error: bool = False):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_GET(self):
            if html_error:
                body = b"<!doctype html><html><body>Not found</body></html>"
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            rng = self.headers.get("Range")
            if support_range and rng and rng.startswith("bytes="):
                start = int(rng.split("=", 1)[1].split("-", 1)[0])
                chunk = payload_bytes[start:]
                self.send_response(206)
                self.send_header("Content-Type", content_type)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(len(chunk)))
                self.send_header("Content-Range", f"bytes {start}-{len(payload_bytes)-1}/{len(payload_bytes)}")
                self.end_headers()
                self.wfile.write(chunk)
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(len(payload_bytes)))
            self.end_headers()
            self.wfile.write(payload_bytes)

    server = HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}/sample.pdf"


def test_download_valid_duplicate_resume_and_html_rejection(book_and_store):
    store, bid = book_and_store
    pdf_bytes = fixtures.fixture_a_single_column()
    srv, url = _serve_bytes(pdf_bytes)
    dl = downloader.DownloadService(min_interval=0.0)
    try:
        # 1. Valid download
        with store.transaction(True) as db:
            j1 = downloader.enqueue_download(db, url, bid, "ch1.pdf", allow_local_test=True)
        res1 = dl.run_job(store, j1, allow_local_test=True, allowed_hosts={"127.0.0.1"})
        assert res1["state"] == "Completed" and not res1["duplicate"]

        # 2. Duplicate SHA-256 detection
        with store.transaction(True) as db:
            j2 = downloader.enqueue_download(db, url + "?dup=1", bid, "ch1_dup.pdf", allow_local_test=True)
        res2 = dl.run_job(store, j2, allow_local_test=True, allowed_hosts={"127.0.0.1"})
        assert res2["state"] == "Completed" and res2["duplicate"]

        # 3. Interrupted download resume via Range 206
        pdf2 = fixtures.fixture_b_two_column()
        srv2, url2 = _serve_bytes(pdf2, support_range=True)
        try:
            with store.transaction(True) as db:
                j3 = downloader.enqueue_download(db, url2, bid, "ch2.pdf", allow_local_test=True)
                part = store.root / "sources/partial" / f"job-{j3}.part"
                part.write_bytes(pdf2[:120])
                db.update_row("acquisition_jobs", j3, state="Paused", temp_path=part.name, bytes_downloaded=120)
            res3 = dl.run_job(store, j3, allow_local_test=True, allowed_hosts={"127.0.0.1"})
            assert res3["state"] == "Completed"
            assert res3["sha256"] == hashlib.sha256(pdf2).hexdigest()
        finally:
            srv2.shutdown()

        # 4. Pre-cancelled download
        with store.transaction(True) as db:
            j4 = downloader.enqueue_download(db, url + "?cancel=1", bid, "cancel.pdf", allow_local_test=True)
        ev_cancel = threading.Event()
        ev_cancel.set()
        res4 = dl.run_job(store, j4, allow_local_test=True, allowed_hosts={"127.0.0.1"}, cancel_event=ev_cancel)
        assert res4["state"] == "Cancelled"
    finally:
        srv.shutdown()

    # 5. HTML error page disguised as 200 PDF
    srv_html, url_html = _serve_bytes(b"", html_error=True)
    try:
        with store.transaction(True) as db:
            j5 = downloader.enqueue_download(db, url_html, bid, "fake.pdf", allow_local_test=True)
        res5 = dl.run_job(store, j5, allow_local_test=True, allowed_hosts={"127.0.0.1"})
        assert res5["state"] == "Failed" and "content type" in res5["error"].lower()
    finally:
        srv_html.shutdown()


def test_download_timeout_handling(book_and_store):
    store, bid = book_and_store
    with store.transaction(True) as db:
        jid = downloader.enqueue_download(db, "http://127.0.0.1/timeout.pdf", bid, "t.pdf", allow_local_test=True)

    def timeout_handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Simulated timeout")

    dl = downloader.DownloadService(min_interval=0.0)
    with httpx.Client(transport=httpx.MockTransport(timeout_handler)) as client:
        res = dl.run_job(store, jid, client=client, allow_local_test=True, allowed_hosts={"127.0.0.1"})
    assert res["state"] == "Failed" and "ReadTimeout" in res["error"]


# --- Bulk import numeric ordering ---


def test_numeric_chapter_ordering_and_bulk_import(book_and_store):
    store, bid = book_and_store
    names = ["ch10.pdf", "ch2.pdf", "ch1.pdf", "ch11.pdf", "ch9.pdf", "prelims.pdf"]
    ordered = sorted(names, key=bulk_import.natural_chapter_sort_key)
    assert ordered == ["prelims.pdf", "ch1.pdf", "ch2.pdf", "ch9.pdf", "ch10.pdf", "ch11.pdf"]

    pdf_a = fixtures.fixture_a_single_column()
    pdf_b = fixtures.fixture_b_two_column()
    with store.transaction(True) as db:
        preview = bulk_import.preview_bulk_files(db, [("chapter_10.pdf", pdf_a), ("chapter_2.pdf", pdf_b)])
        assert [p["chapter_num"] for p in preview] == [2, 10]
        res = bulk_import.register_bulk(
            db,
            bid,
            [
                {"filename": "chapter_10.pdf", "data": pdf_a, "chapter_num": 10, "title": "Water", "create_chapter": True},
                {"filename": "chapter_2.pdf", "data": pdf_b, "chapter_num": 2, "title": "Energy", "create_chapter": True},
            ],
        )
        assert [r["chapter_num"] for r in res] == [2, 10]
        assert all(r["doc_id"] is not None for r in res)


# --- Fixtures A–I layout-aware extraction tests ---


def _import_and_extract_smart(store, bid, name, pdf_bytes):
    with store.transaction(True) as db:
        doc_id = pdf_service.register(db, bid, name, pdf_bytes)
        pages = db.rows("select id from pages where doc=? order by num", doc_id)
        for p in pages:
            pdf_service.extract_intelligent(db, p["id"])
        analysis = pdf_service.analyze_document(db, doc_id)
        return doc_id, [p["id"] for p in pages], analysis


def test_fixture_a_paragraph_reconstruction(book_and_store):
    store, bid = book_and_store
    _, page_ids, _ = _import_and_extract_smart(store, bid, "a.pdf", fixtures.fixture_a_single_column())
    with store.transaction() as db:
        items = db.rows("select * from inventory where page=? order by seq", page_ids[0])
        raw_count = db.one("select count(*) n from raw_lines where page=?", page_ids[0])["n"]
        # 9 raw lines reconstructed into fewer coherent items (heading + 2 paragraphs + 2 questions)
        assert raw_count >= 9 and len(items) < raw_count
        assert items[0]["kind"] == "heading"
        paras = [it for it in items if it["kind"] == "paragraph"]
        assert len(paras) >= 2 and "three familiar states" in paras[0]["original"]
        assert "raw_line_ids" in paras[0] and json.loads(paras[0]["raw_line_ids"])
        # Separate questions never merged together
        questions = [it for it in items if it["kind"] in ("in-text question", "exercise question")]
        assert len(questions) == 2


def test_fixture_b_two_column_reading_order(book_and_store):
    store, bid = book_and_store
    _, page_ids, _ = _import_and_extract_smart(store, bid, "b.pdf", fixtures.fixture_b_two_column())
    with store.transaction() as db:
        page = db.get("pages", page_ids[0])
        assert page["layout_mode"] in ("two_column", "mixed")
        raw = db.rows("select text from raw_lines where page=?", page_ids[0])
        assert len(raw) >= 11
        items = db.rows("select * from inventory where page=? order by seq", page_ids[0])
        combined = " ".join(it["original"] for it in items)
        # All LEFT items must precede RIGHT items in reading order!
        assert combined.index("LEFT_1") < combined.index("LEFT_5") < combined.index("RIGHT_1") < combined.index("RIGHT_5")


def test_fixture_c_cross_page_activity_container(book_and_store):
    store, bid = book_and_store
    doc_id, _, _ = _import_and_extract_smart(store, bid, "c.pdf", fixtures.fixture_c_cross_page_activity())
    with store.transaction() as db:
        containers = db.rows("select * from containers where doc=?", doc_id)
        assert len(containers) >= 1
        assert containers[0]["start_page"] == 1 and containers[0]["end_page"] == 2


def test_fixture_d_structured_tables_2_3_5_cols(book_and_store):
    store, bid = book_and_store
    _, page_ids, _ = _import_and_extract_smart(store, bid, "d.pdf", fixtures.fixture_d_tables())
    with store.transaction() as db:
        tables = db.rows("select * from tables_structured where page=? order by col_count", page_ids[0])
        col_counts = [t["col_count"] for t in tables]
        assert col_counts == [2, 3, 5]
        three_col = tables[1]
        rows3 = json.loads(three_col["rows_json"])
        assert "-2.5 C" in rows3[1][1] and "64.8 C" in rows3[2][1]
        assert "over 10 min" in rows3[1][2]  # multi-line cell preserved!
        # Table cell lines should not leak into standalone paragraph items
        paras = db.rows("select original from inventory where page=? and kind='paragraph'", page_ids[0])
        assert not any("Composite" in p["original"] or "Insoluble" in p["original"] for p in paras)


def test_fixture_e_figure_extraction_and_caption_link(book_and_store):
    store, bid = book_and_store
    _, page_ids, _ = _import_and_extract_smart(store, bid, "e.pdf", fixtures.fixture_e_diagram_and_caption())
    with store.transaction() as db:
        figs = db.rows("select * from figures where page=?", page_ids[0])
        assert len(figs) >= 1
        assert any(f["source_kind"] == "raster" for f in figs)
        assert any(f["image_file"] and (store.root / "page_images/figures" / f["image_file"]).is_file() for f in figs)
        assert any(f["verification_status"] == "Caption linked" and "Figure 1.1" in f["caption"] for f in figs)
        assert all(f["rights_status"] == "restricted_source" for f in figs)


def test_fixture_f_scanned_page_and_ocr_fallback(book_and_store):
    store, bid = book_and_store
    _, page_ids, _ = _import_and_extract_smart(store, bid, "f.pdf", fixtures.fixture_f_scanned_page())
    with store.transaction() as db:
        page = db.get("pages", page_ids[0])
        assert page["state"] == "OCR REQUIRED"
        status = ocr.detect_ocr()
        if not status.installed:
            with pytest.raises(ValueError, match="not installed"):
                pdf_service.run_ocr_on_page(db, page_ids[0], "eng")


def test_fixture_g_odia_unicode_preservation(book_and_store):
    store, bid = book_and_store
    pdf_bytes, note = fixtures.fixture_g_odia_unicode()
    assert "HarfBuzz" in note or "font" in note.lower()
    _, page_ids, _ = _import_and_extract_smart(store, bid, "g.pdf", pdf_bytes)
    with store.transaction(True) as db:
        # Also verify Studio DB & reconstruction store Odia Unicode intact without corruption.
        cid = inventory.chapter(db, {"chapter": "odia_check", "book": bid, "number": 1, "odia": "ମିଶ୍ରଣ ଓ ଦ୍ରବଣ"})
        assert db.get("chapters", cid)["odia"] == "ମିଶ୍ରଣ ଓ ଦ୍ରବଣ"
        assert db.get("pages", page_ids[0])["image"]


def test_fixture_h_repeated_headers_and_footers(book_and_store):
    store, bid = book_and_store
    _doc_id, _, analysis = _import_and_extract_smart(store, bid, "h.pdf", fixtures.fixture_h_headers_footers())
    assert len(analysis["headers_footers"]) >= 1
    patterns = [h["pattern"].lower() for h in analysis["headers_footers"]]
    assert any("science class 6" in pat or "page" in pat for pat in patterns)
    # Never auto-excluded before explicit review!
    with store.transaction() as db:
        excluded = db.rows("select * from inventory where status='Excluded'")
        assert len(excluded) == 0


def test_fixture_i_math_flagging_and_latex_not_exported(book_and_store):
    store, bid = book_and_store
    _, page_ids, _ = _import_and_extract_smart(store, bid, "i.pdf", fixtures.fixture_i_math_expressions())
    with store.transaction(True) as db:
        eq_items = db.rows("select * from inventory where page=? and kind='equation'", page_ids[0])
        assert len(eq_items) >= 2
        db.update_row("items", eq_items[0]["id"], latex=r"E = mc^2")
        assert db.get("items", eq_items[0]["id"])["latex"] == r"E = mc^2"
    # Verify Android v1 export contract strips Studio-only fields cleanly.
    s2 = Store(store.root / "demo_export_check")
    name = demo.run(s2)
    exported = json.loads((s2.root / "exports" / name).read_text(encoding="utf8"))
    assert all("latex" not in b and "sourceIds" not in b for b in exported["blocks"])
    assert (s2.root / "exports" / name).read_bytes() == (ROOT / "sand_and_salt.json").read_bytes()


# --- Migration, backup, restart recovery & new routes ---


def test_v0_to_v2_migration_preserves_data_and_creates_backup(tmp_path):
    root = tmp_path / "legacy_ws"
    (root / "database").mkdir(parents=True)
    db_path = root / "database/studio.sqlite3"
    # Build a genuine v0.3.0 schema DB at user_version=0 with existing user data.
    legacy = sqlite3.connect(db_path)
    legacy.executescript((ROOT / "app/schema.sql").read_text(encoding="utf8"))
    legacy.execute(
        "insert into books(title,curriculum,grade,subject,language,alignment) values (?,?,?,?,?,?)",
        ("Existing Book", "CBSE", 6, "Science", "en", "Unverified"),
    )
    legacy.execute("pragma user_version=0")
    legacy.commit()
    legacy.close()

    migrated = Store(root)
    assert migrated.previous_schema_version == 0
    assert migrated.schema_version == SCHEMA_VERSION
    assert migrated.last_backup is not None and migrated.last_backup.is_file()
    with migrated.transaction() as db:
        assert db.one("select title from books")["title"] == "Existing Book"
        assert db.execute("pragma user_version").fetchone()[0] if isinstance(db.execute("pragma user_version").fetchone(), tuple) else db.execute("pragma user_version").fetchone()
    # Manual backup integrity check
    manual_bk = backup_sqlite(db_path, "test")
    chk = sqlite3.connect(manual_bk)
    assert chk.execute("pragma integrity_check").fetchone()[0] == "ok"
    chk.close()


def test_restart_recovery_and_new_routes(tmp_path):
    store = Store(tmp_path / "routes_ws")
    with store.transaction(True) as db:
        bid = inventory.book(
            db, {"title": "Book", "curriculum": "CBSE", "grade": 6, "subject": "Science", "language": "en"}
        )
        jid = downloader.enqueue_download(db, "https://ncert.nic.in/textbook/pdf/fecu101.pdf", bid, "fecu101.pdf")
        db.update_row("acquisition_jobs", jid, state="Running")
        pj = jobs.create_job(db, "page_extract", label="p1", total=1)
        jobs.update_job(db, pj, state="Running")

    from app import STUDIO_VERSION

    client = TestClient(create_app(store.root), base_url=URL)
    assert client.get("/health").json()["studio"] == STUDIO_VERSION
    for route in NAV:
        assert client.get("/" + route).status_code == 200
    assert "Official Textbook Catalogue" in client.get("/acquire").text
    assert client.get("/ocr-status").status_code == 200
    assert "stages" in client.get("/quality").json()
    dl_jobs = client.get("/download-jobs").json()
    assert dl_jobs[0]["state"] == "Paused"
    with store.transaction() as db:
        assert db.get("processing_jobs", pj)["state"] == "Paused"
    # Manual backup endpoint protected by Origin + X-Vidya
    assert client.post("/action/backup_db", headers=HEADERS).status_code == 200
    assert client.post("/action/url_acquire", headers=HEADERS, data={"book": bid, "url": "http://127.0.0.1/evil.pdf"}).status_code == 422
