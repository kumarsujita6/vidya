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
