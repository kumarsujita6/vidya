import io
import json
import sqlite3
import zipfile

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen.canvas import Canvas

import demo
from app import inventory, pdf_service, pipeline
from app.database import ROOT, Store, dump
from app.main import NAV, create_app
from app.models import MAX_BYTES, validate_response

URL = "http://127.0.0.1:8765"
HEADERS = {"Origin": URL, "X-Vidya": "studio"}
CID = demo.CID


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "private workspace")
    demo.run(s)
    return s


@pytest.fixture
def db(store):
    with store.transaction(True) as session:
        yield session


def draft(db):
    return json.loads(db.get("drafts", 1)["response"])


def test_demo_restart_and_export(store):
    name = demo.run(store)
    assert (store.root / "exports" / name).read_bytes() == (
        ROOT / "sand_and_salt.json"
    ).read_bytes()
    with Store(store.root).transaction() as db:
        r = pipeline.report(db, CID)
        assert r["structural"] and r["percent"] == 100 and not r["approved"]
        assert r["total"] == 20 and len(r["blocks"]) == 20
        assert r["duplicates"] and not r["disorder"]
        assert db.get("pages", 1)["raw"].startswith(demo.TITLE)
        assert db.get("pages", 2)["raw"].startswith("Recover")
        assert db.get("items", 1)["box"] and db.get("items", 1)["font"]
        assert len(db.rows("select * from items where kind='figure'")) == 1
        assert all(
            "sourceIds" not in b
            for b in json.loads(
                (ROOT / "sand_and_salt.json").read_text(encoding="utf8")
            )["blocks"]
        )
        assert pipeline.prepare(db, CID, 1, 20) == 1
        with zipfile.ZipFile(io.BytesIO(pipeline.package(db, 1, True))) as z:
            assert {
                "generation_prompt.txt",
                "task_manifest.json",
                "source_items.json",
            } <= set(z.namelist())
            assert sum(n.endswith(".png") for n in z.namelist()) == 2


def test_duplicate_and_invalid_pdf(db):
    data = (db.root / "sand-and-salt.pdf").read_bytes()
    digest = db.get("documents", 1)["digest"]
    assert (db.root / "sources" / (digest + ".pdf")).read_bytes() == data
    with pytest.raises(ValueError, match="Duplicate"):
        pdf_service.register(db, 1, "other.pdf", data)
    for value in [b"text", b"%PDF-not-a-document"]:
        with pytest.raises(ValueError):
            pdf_service.register(db, 1, "bad.pdf", value)


def test_blank_scan(db):
    output = io.BytesIO()
    pdf = Canvas(output)
    pdf.showPage()
    pdf.save()
    doc = pdf_service.register(db, 1, "blank.pdf", output.getvalue())
    page = db.one("select * from pages where doc=?", doc)
    assert pdf_service.extract(db, page["id"]) == "OCR REQUIRED"
    assert not db.rows("select id from items where page=?", page["id"])


def test_inventory_history_and_retry(db):
    original = db.get("items", 1)
    inventory.correct(
        db,
        1,
        "edit",
        {
            "item": 1,
            "kind": "heading",
            "text": "ନୂଆ ପାଠ",
            "notes": "",
            "status": "Reviewed",
        },
    )
    pdf_service.extract(db, 1)
    updated = db.get("items", 1)
    assert (
        original["original"] == updated["original"] and updated["corrected"] == "ନୂଆ ପାଠ"
    )
    assert updated["image"] == original["image"]
    assert db.get("tasks", 1)["stale"]
    with pytest.raises(ValueError, match="reason"):
        inventory.correct(
            db,
            1,
            "edit",
            {
                "item": 1,
                "kind": "heading",
                "text": "x",
                "notes": "",
                "status": "Excluded",
            },
        )


def test_split_merge_and_assignment(db):
    inventory.correct(db, 1, "split", {"item": 1, "cut": 10})
    assert len(inventory.ordered(db, CID)) == 21
    inventory.correct(db, 1, "merge", {"item": 1})
    assert len(inventory.ordered(db, CID)) == 20
    assert db.one("select id from items where merged=1")
    fields = {"chapter": "new_topic", "en": "Topic", "number": 2, "book": 1}
    inventory.chapter(db, fields)
    with pytest.raises(sqlite3.IntegrityError):
        inventory.chapter(db, fields)
    inventory.assign(db, 1, 2, 2, "new_topic")
    ids = [r["id"] for c in [CID, "new_topic"] for r in inventory.ordered(db, c)]
    assert ids == list(range(1, 21))
    assert db.get("pages", 2)["relative"] == 1


def test_missing_and_reorder(db):
    response = draft(db)
    response["blocks"][1]["sourceIds"] = [1]
    pipeline.accept(db, 1, dump(response))
    assert pipeline.report(db, CID)["missing"][0]["id"] == 2
    inventory.correct(db, 1, "down", {"item": 3})
    assert pipeline.report(db, CID)["disorder"]


@pytest.mark.parametrize(
    "case",
    [
        "task",
        "chapter",
        "source",
        "order",
        "choices",
        "table",
        "resume",
        "type",
        "unknown",
        "language",
        "missing",
        "sequence",
        "correct",
        "identifier",
        "repeated",
    ],
)
def test_reject_invalid_response(db, case):
    response = draft(db)
    blocks = response["blocks"]
    b = blocks[0]
    q = next(x for x in blocks if x["type"] == "question")
    table = next(x for x in blocks if x["type"] == "table")
    if case == "task":
        response["taskId"] = 42
    if case == "chapter":
        response["chapterId"] = "wrong"
    if case == "source":
        b["sourceIds"] = [200]
    if case == "order":
        blocks.reverse()
    if case == "choices":
        q["content"]["or"]["choices"].pop()
    if case == "table":
        table["content"]["en"]["rows"][0].pop()
    if case == "resume":
        b["id"] = "resume"
    if case == "type":
        b["type"] = "custom"
    if case == "unknown":
        b["extra"] = 1
    if case == "language":
        b["content"] = {"fr": {"text": "bonjour"}}
    if case == "missing":
        del b["content"]
    if case == "sequence":
        blocks.pop()
    if case == "correct":
        q["correct"] = 9
    if case == "identifier":
        b["id"] = "2-Invalid"
    if case == "repeated":
        b["id"] = blocks[1]["id"]
    with pytest.raises(ValueError):
        validate_response(dump(response), db.get("tasks", 1))


def test_signoff_invalidation(db):
    with pytest.raises(ValueError):
        pipeline.export(db, CID, "approved")
    pipeline.review(db, 1, "academic")
    pipeline.review(db, 1, "translation")
    pipeline.approve(db, CID)
    assert pipeline.export(db, CID, "approved") == 2
    response = draft(db)
    response["blocks"][0]["content"]["en"]["text"] = "Revised heading"
    pipeline.accept(db, 1, dump(response))
    assert db.get("tasks", 1)["translated"] == 0
    assert not pipeline.report(db, CID)["approved"]
    assert db.get("drafts", 1)["response"] != db.get("drafts", 2)["response"]


@pytest.mark.parametrize("lang", ["en", "or"])
def test_monolingual(db, lang):
    response = draft(db)
    for b in response["blocks"]:
        b["content"] = {lang: b["content"][lang]}
    pipeline.accept(db, 1, dump(response))
    with pytest.raises(ValueError):
        pipeline.review(db, 1, "translation")
    pipeline.export(db, CID, "draft")


def test_size():
    assert len(pipeline.encode("a" * (MAX_BYTES - 2))) == MAX_BYTES
    with pytest.raises(ValueError, match="Split"):
        pipeline.encode("ଓ" * (MAX_BYTES // 3 + 1))


def test_routes_and_failed_response(store):
    client = TestClient(create_app(store.root), base_url=URL)
    for route in NAV:
        assert client.get("/" + route).status_code == 200
    assert client.get("/image/1").content.startswith(b"\x89PNG")
    assert client.get("/download/1").json()["id"] == CID
    assert (
        client.post(
            "/action/book",
            headers={"Origin": "https://example.org", "X-Vidya": "studio"},
        ).status_code
        == 403
    )
    assert client.get("/", headers={"Host": "example.org"}).status_code == 400
    assert client.get("/workspace/sources").status_code == 404
    res = client.post(
        "/action/accept",
        headers=HEADERS,
        data={"key": 1, "version": 1, "response": "{bad"},
    )
    assert res.status_code == 200
    assert "Validation failed" in client.get("/review").text
    with store.transaction() as db:
        assert db.get("tasks", 1)["version"] == 1
        original = db.get("drafts", 1)["response"]
    res = client.post(
        "/action/accept",
        headers=HEADERS,
        data={"key": 1, "version": 1},
        files={"file": ("data.json", original)},
    )
    assert res.status_code == 200
    assert "Draft v2" in client.get("/review").text


def test_empty_workspace_and_upload(tmp_path):
    client = TestClient(create_app(tmp_path), base_url=URL)
    for route in NAV:
        assert client.get("/" + route).status_code == 200

    def send(op, data, files=None):
        res = client.post("/action/" + op, headers=HEADERS, data=data, files=files)
        assert res.status_code == 200, res.text
        return res.json()["url"]

    send(
        "book",
        {
            "title": "Test",
            "grade": 6,
            "subject": "Science",
            "curriculum": "Odisha",
            "language": "or",
        },
    )
    pdf = tmp_path / "test.pdf"
    demo.make_pdf(pdf)
    assert (
        send("upload", {"book": 1}, {"file": ("test.pdf", pdf.read_bytes())})
        == "/books?process=1"
    )
    send("extract", {"key": 1})
    assert client.get("/pending/1").json() == [{"id": 2, "num": 2}]
    assert "Test" in client.get("/inspector?page=1").text
    send("chapter", {"chapter": "fresh", "book": 1, "number": 1, "en": "Fresh"})
    send("assign", {"doc": 1, "first": 1, "last": 2, "chapter": "fresh"})
    send(
        "edit",
        {
            "key": 1,
            "item": 1,
            "kind": "heading",
            "status": "Reviewed",
            "notes": "",
            "text": "Test title",
        },
    )
    assert "Test title" in client.get("/inventory?page=1").text


def test_two_tasks_and_independent_revision(db):
    original = draft(db)
    pipeline.review(db, 1, "archive")
    for page in (1, 2):
        rows = [r for r in inventory.ordered(db, CID) if r["num"] == page]
        ids = [r["id"] for r in rows]
        task = pipeline.prepare(db, CID, ids[0], ids[-1], section=rows[0]["section"])
        blocks = [b for b in original["blocks"] if b["sourceIds"][0] in ids]
        pipeline.accept(db, task, dump({**original, "taskId": task, "blocks": blocks}))
        pipeline.review(db, task, "translation")
        pipeline.review(db, task, "academic")
    assert pipeline.report(db, CID)["ready"]
    second = db.get("tasks", 3)
    before = pipeline.latest(db, second)
    first = json.loads(db.get("drafts", 2)["response"])
    first["blocks"][0]["content"]["or"]["text"] = "ପାଠ"
    pipeline.accept(db, 2, dump(first))
    assert pipeline.latest(db, second) == before and db.get("tasks", 3)["translated"]
    assert not pipeline.report(db, CID)["ready"]
    first["blocks"][0]["id"] = "renamed"
    with pytest.raises(ValueError, match="stable"):
        pipeline.accept(db, 2, dump(first))


def test_source_edit_requires_new_review(db):
    pipeline.review(db, 1, "translation")
    pipeline.review(db, 1, "academic")
    pipeline.approve(db, CID)
    inventory.correct(
        db,
        1,
        "edit",
        {
            "item": 1,
            "text": "Corrected",
            "status": "Reviewed",
            "kind": "heading",
            "notes": "",
        },
    )
    assert not pipeline.report(db, CID)["approved"]
    assert db.get("tasks", 1)["translated"] == 0
    with pytest.raises(ValueError, match="stale"):
        pipeline.export(db, CID, "draft")
