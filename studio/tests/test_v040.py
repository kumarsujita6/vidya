import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app import STUDIO_VERSION
from launch import compatible


def test_launcher():
    assert compatible({"studio":STUDIO_VERSION,"schema_version":3})
    assert not compatible({})
    with pytest.raises(SystemExit,match="Ctrl"):
        compatible({"studio":"0.3.0"})


def test_filter_and_downloads(tmp_path):
    client=TestClient(create_app(tmp_path),base_url="http://127.0.0.1:8765")
    page=client.get("/acquire?grade=6&subject=Science&medium=English&curriculum=CBSE")
    assert page.status_code==200 and 'method="get" action="/acquire"' in page.text
    assert compatible(client.get("/health").json())
    assert client.get("/download-jobs").json()==[]

def test_processing(tmp_path,monkeypatch):
    from app import processing, pdf_service, inventory
    from app.database import Store
    from demo import make_pdf
    s=Store(tmp_path)
    make_pdf(tmp_path/"test.pdf")
    with s.transaction(True) as db:
        inventory.book(db,dict(title="Fixture",curriculum="CBSE",subject="Science",grade=6,language="en"))
        pdf_service.register(db,1,"test.pdf",(tmp_path/"test.pdf").read_bytes())
        db.add("acquisition_jobs",doc_id=1,state="Completed")
        db.add("auto_process",job=1)
    key=processing.after_download(s,1)
    with s.transaction(True) as db:
        with pytest.raises(ValueError):
            processing.enqueue(db,1,"all")
        processing.control(db,1,"cancel",130)
    processing.run(s,key)
    with s.transaction(True) as db:
        assert processing.status(db,1)["pending"]==2
        key=processing.enqueue(db,1,"all")
        processing.control(db,1,"pause",130)
        assert processing.control(db,1,"resume",130)==key
    extract=pdf_service.extract_intelligent
    def fail(db,page,dpi):
        if page==1:
            raise ValueError("recoverable")
        return extract(db,page,dpi)
    monkeypatch.setattr(pdf_service,"extract_intelligent",fail)
    processing.run(s,key)
    with s.transaction(True) as db:
        assert processing.status(db,1)["failed"]==1
        image=db.get("pages",2)["image"]
        assert image
        key=processing.enqueue(db,1,"failed")
    monkeypatch.setattr(pdf_service,"extract_intelligent",extract)
    processing.run(s,key)
    with s.transaction() as db:
        assert processing.status(db,1)["processed"]==2
        assert db.get("pages",2)["image"]==image
        assert processing.status(db,1)["state"]=="Completed"


def test_upgrade_copy(tmp_path):
    from app.database import Store
    import sqlite3
    s=Store(tmp_path)
    with s.transaction(True) as db:
        db.execute("pragma user_version=2")
        db.event("Preserved","fixture")
    upgraded=Store(tmp_path)
    with sqlite3.connect(upgraded.last_backup) as backup:
        assert backup.execute("pragma integrity_check").fetchone()[0]=="ok"
    with upgraded.transaction() as db:
        assert db.rows("select id from events where action='Preserved'")
