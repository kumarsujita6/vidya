import json

import pytest
from PIL import Image

import demo
from app import compile_lesson as lesson
from app import packages, pipeline, planner
from app.database import Store


def settings(db):
    return {
        **planner.settings(db),
        "format": "native",
        "images": "original",
        "mode": "Teacher Master",
    }


def test_compile(tmp_path):
    store = Store(tmp_path)
    demo.run(store)
    with store.transaction(True) as db:
        task = pipeline.active(db, demo.CID)[0]
        pkg = packages.build_compact_package(db, demo.CID, task["id"])
        prefs = settings(db)
        s = lesson.load_section(db, task, prefs)
        body = lesson.compile_request(db, [s], prefs)
        assert "notes" not in json.loads(body["prompt"])["sections"][0]["sources"][0]
        assert body["version"] and "untrusted" in body["instructions"]
        db.update_row("evidence_packages", pkg["id"], checksum="changed")
        with pytest.raises(ValueError, match="Corrupt"):
            lesson.load_section(db, task, prefs)


def test_visual(tmp_path):
    with Store(tmp_path).transaction() as db:
        path = tmp_path / "page_images/x.png"
        Image.new("RGB", (2400, 500)).save(path)
        d = {"bytes": path.stat().st_size, "path": "x.png"}
        assert len(lesson.asset(db, d, True)) < len(lesson.asset(db, d))
        with pytest.raises(ValueError):
            lesson.asset(db, {**d, "bytes": 2})


def test_batching(tmp_path):
    from app import batching as b

    with Store(tmp_path).transaction() as db:
        prefs = b.settings(db)

        def sample(n, kind, text):
            return {
                "key": n,
                "base": 0,
                "checksum": "abc",
                "assets": {},
                "context": {"subject": "Science", "grade": 6},
                "data": {"sources": [{"t": kind, "txt": text}]},
                "rows": [
                    {
                        "page": 1,
                        "sourceId": n,
                        "type": kind,
                        "order": n,
                        "text": text,
                        "revision": 1,
                    }
                ],
            }

        items = [
            sample(1, "activity", "Measure"),
            sample(2, "observation", "Heat"),
            sample(3, "heading", "Electricity"),
            sample(4, "paragraph", "current"),
        ]
        plans = b.plan(db, items, prefs, "account")
        assert [p["keys"] for p in plans] == [[1, 2], [3, 4]]
        for changed in ({"effort": "high"}, {"language": "or"}):
            assert (
                b.plan(db, items, {**prefs, **changed}, "account")[0]["fingerprint"]
                != plans[0]["fingerprint"]
            )
        assert (
            b.plan(db, items, prefs, "other")[0]["fingerprint"]
            != plans[0]["fingerprint"]
        )
        assert b.plan(db, items, {**prefs, "output": 50}, "account")[0]["keys"] == [
            1,
            2,
        ]


def test_crop_projection_and_repeated_letters(tmp_path):
    import hashlib

    from reportlab.pdfgen.canvas import Canvas

    from app import recovery

    with Store(tmp_path).transaction(True) as db:
        path = tmp_path / "sources/fixture.pdf"
        canvas = Canvas(str(path), pagesize=(300, 300))
        for _ in range(2):
            canvas.drawString(10, 200, "Bookkeepers see green trees.")
        canvas.save()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        (path.parent / (digest + ".pdf")).write_bytes(path.read_bytes())
        db.execute("pragma defer_foreign_keys=ON")
        doc = db.add("documents", book=1, name="fixture.pdf", digest=digest, pages=1)
        it = {
            "doc": doc,
            "box": "[0,0,100,100]",
            "num": 1,
            "original": "bbooookkkkeeeeppeerrss",
            "corrected": None,
            "status": "Pending",
        }
        assert recovery.suggestion(db, it)["text"] == "Bookkeepers see green trees."
        assert not recovery.suggestion(db, {**it, "corrected": "checked"})
        assert recovery.project([10, 10, 90, 90], 100, 100, (10, 10, 90, 90)) == [
            0,
            0,
            100,
            100,
        ]
        db.rollback()


def test_numeric_warnings():
    from app.academic import audit

    evidence = {"sources": [{"id": 1, "txt": "Mass is 12.5 g"}]}
    result = list(
        audit(
            evidence,
            [
                {
                    "sourceIds": [1],
                    "origin": "source",
                    "content": {"en": {"text": "12.5 g"}, "or": {"text": "୧୨ g"}},
                }
            ],
        )
    )
    assert len(result) == 1 and "or." in result[0]
