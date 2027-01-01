import pytest
from fastapi.testclient import TestClient

from app import STUDIO_VERSION
from app.main import create_app
from launch import compatible


def test_launcher():
    assert compatible({"studio": STUDIO_VERSION, "schema_version": 3})
    assert not compatible({})
    with pytest.raises(SystemExit, match="Ctrl"):
        compatible({"studio": "0.3.0"})


def test_filter_and_downloads(tmp_path):
    client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765")
    page = client.get("/acquire?grade=6&subject=Science&medium=English&curriculum=CBSE")
    assert page.status_code == 200 and 'method="get" action="/acquire"' in page.text
    assert compatible(client.get("/health").json())
    assert client.get("/download-jobs").json() == []


def test_processing(tmp_path, monkeypatch):
    from app import inventory, pdf_service, processing
    from app.database import Store
    from demo import make_pdf

    s = Store(tmp_path)
    make_pdf(tmp_path / "test.pdf")
    with s.transaction(True) as db:
        inventory.book(
            db,
            {
                "title": "Fixture",
                "curriculum": "CBSE",
                "subject": "Science",
                "grade": 6,
                "language": "en",
            },
        )
        pdf_service.register(db, 1, "test.pdf", (tmp_path / "test.pdf").read_bytes())
        db.add("acquisition_jobs", doc_id=1, state="Completed")
        db.add("auto_process", job=1)
    key = processing.after_download(s, 1)
    with s.transaction(True) as db:
        with pytest.raises(ValueError):
            processing.enqueue(db, 1, "all")
        processing.control(db, 1, "cancel", 130)
    processing.run(s, key)
    with s.transaction(True) as db:
        assert processing.status(db, 1)["pending"] == 2
        key = processing.enqueue(db, 1, "all")
        processing.control(db, 1, "pause", 130)
        assert processing.control(db, 1, "resume", 130) == key
    extract = pdf_service.extract_intelligent

    def fail(db, page, dpi):
        if page == 1:
            raise ValueError("recoverable")
        return extract(db, page, dpi)

    monkeypatch.setattr(pdf_service, "extract_intelligent", fail)
    processing.run(s, key)
    with s.transaction(True) as db:
        assert processing.status(db, 1)["failed"] == 1
        image = db.get("pages", 2)["image"]
        assert image
        key = processing.enqueue(db, 1, "failed")
    monkeypatch.setattr(pdf_service, "extract_intelligent", extract)
    processing.run(s, key)
    with s.transaction() as db:
        assert processing.status(db, 1)["processed"] == 2
        assert db.get("pages", 2)["image"] == image
        assert processing.status(db, 1)["state"] == "Completed"


def test_upgrade_copy(tmp_path):
    import sqlite3

    from app.database import Store

    s = Store(tmp_path)
    with s.transaction(True) as db:
        db.execute("pragma user_version=2")
        db.event("Preserved", "fixture")
    upgraded = Store(tmp_path)
    with sqlite3.connect(upgraded.last_backup) as backup:
        assert backup.execute("pragma integrity_check").fetchone()[0] == "ok"
    with upgraded.transaction() as db:
        assert db.rows("select id from events where action='Preserved'")


def test_orientation(tmp_path):
    import pdfplumber
    from reportlab.pdfgen.canvas import Canvas

    from app import inventory, pdf_service
    from app.database import Store
    from app.orientation import runs

    path = tmp_path / "rotate.pdf"
    c = Canvas(str(path), pagesize=(500, 700))
    for _ in range(2):
        c.drawString(50, 600, "Normal reading text")
        for x, y, a, text in [
            (28, 70, 90, "Grade Science"),
            (300, 300, 180, "Axis"),
            (370, 550, 270, "Label"),
        ]:
            c.saveState()
            c.translate(x, y)
            c.rotate(a)
            c.drawString(0, 0, text)
            c.restoreState()
        c.showPage()
    c.save()
    with pdfplumber.open(path) as pdf:
        rows = list(runs(pdf.pages[0]))
        assert {r["reconstructed"] for r in rows} == {"Grade Science", "Axis", "Label"}
        assert rows[0]["original"] != rows[0]["reconstructed"]
    s = Store(tmp_path)
    with s.transaction(True) as db:
        inventory.book(
            db,
            {
                "title": "Original",
                "curriculum": "CBSE",
                "grade": 6,
                "subject": "Science",
                "language": "en",
            },
        )
        pdf_service.register(db, 1, path.name, path.read_bytes())
        for key in (1, 2):
            pdf_service.extract_intelligent(db, key)
        pdf_service.analyze_document(db, 1)
        assert db.rows(
            "select id from header_footer_candidates where position='side margin'"
        )
        assert not db.rows("select id from inventory where status='Excluded'")


def test_discovery(tmp_path, monkeypatch):
    from app import generation

    monkeypatch.setattr(generation, "native", lambda _: None)
    monkeypatch.setattr(generation.shutil, "which", lambda _: None)
    generation.discover.cache_clear()
    assert generation.probe("codex").status == "Not installed"
    client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765")
    assert "Manual only" in client.get("/ai").text
    generation.discover.cache_clear()


def test_plan(tmp_path):
    import demo
    from app import planner
    from app.database import Store

    s = Store(tmp_path)
    demo.run(s)
    with s.transaction(True) as db:
        assert len(planner.prepare(db, demo.CID, "1")) == 1
        with pytest.raises(ValueError):
            planner.prepare(db, demo.CID, "1,1")
        assert planner.plan(db, demo.CID).startswith("1,")
        assert all(planner.template(db, m) for m in planner.MODES)
        assert planner.settings(db)["limit"] == "5"
