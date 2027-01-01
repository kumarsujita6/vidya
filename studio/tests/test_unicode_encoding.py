"""Regression tests for UTF-8 encoding, Unicode fidelity, and nav badge layout."""

import json
import os
import re
import subprocess
import sys

from fastapi.testclient import TestClient
from test_plan_queue import execute, part

from app import STUDIO_VERSION, pipeline
from app.database import ROOT, Store, dump
from app.main import NAV, create_app

pytest_plugins = ["test_plan_queue"]

ODIA_SAMPLES = (
    "ବିଜ୍ଞାନ",
    "ଶିକ୍ଷା",
    "ପୃଥିବୀ",
    "ପର୍ଯ୍ୟବେକ୍ଷଣ",
    "ଜ୍ଞାନ",
    "କ୍ଷେତ୍ରଫଳ",
)
MATH_SYMBOLS = "× ÷ ± √ π θ α β Δ ° ≤ ≥ ≠ → ² ³"
MIXED_TEXT = "Science / " + " · ".join(ODIA_SAMPLES) + " | " + MATH_SYMBOLS

MOJIBAKE_MARKERS = (
    "\u00ef\u00bb\u00bf",  # UTF-8 BOM decoded as cp1252/latin-1
    "\u00c2\u00b7",  # middle dot
    "\u00c2\u00b0",  # degree
    "\u00c2\u00b1",  # plus-minus
    "\u00c2\u00b2",  # superscript 2
    "\u00c2\u00b3",  # superscript 3
    "\u00e2\u20ac\u201d",  # em dash
    "\u00e2\u20ac\u201c",  # en dash
    "\u00e2\u20ac\u2122",  # right single quote
    "\u00e2\u20ac\u02dc",  # left single quote
    "\u00e2\u20ac\u0153",  # left double quote
    "\u00e2\u20ac\x9d",  # right double quote (latin-1)
    "\u00e2\u2020\u2019",  # right arrow
    "\u00e2\u2030\u00a4",  # <=
    "\u00e2\u2030\u00a5",  # >=
    "\u00e2\u2030\xa0",  # != (latin-1)
    "\u00e2\u02c6\u0161",  # sqrt
    "\u00c3\u2014",  # multiplication
    "\u00c3\u00b7",  # division
    "\u00e0\u00ac",  # Odia UTF-8 lead bytes
    "\u00e0\u00ad",  # Odia UTF-8 lead bytes
    "\u00ef\u00bf\u00bd",  # replacement char mojibake
    "\ufeff",
    "\ufffd",
)

TEXT_SUFFIXES = {
    ".html",
    ".py",
    ".js",
    ".cjs",
    ".css",
    ".json",
    ".sql",
    ".txt",
    ".md",
    ".ps1",
    ".bat",
}


def _studio_text_files():
    skip = {"workspace", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache"}
    files = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or any(part_name in skip for part_name in path.parts):
            continue
        if path.suffix.lower() in TEXT_SUFFIXES:
            files.append(path)
    return files


def _has_cp1252_utf8_mojibake(text: str) -> list[str]:
    hits = []
    pattern = re.compile(
        r"(?:\u00ef\u00bb\u00bf"
        r"|[\u00c2-\u00df][\u0080-\u00bf\u00a0-\u00ff\u0152\u0153\u0160\u0161\u0178\u017d\u017e\u0192\u02c6\u02dc\u2013-\u203a\u20ac\u2122]"
        r"|\u00e2[\u0080-\u00bf\u0152\u0153\u0160\u0161\u0178\u017d\u017e\u0192\u02c6\u02dc\u2013-\u203a\u20ac\u2122]{2}"
        r"|\u00e0[\u00a0-\u00bf\u0152\u0153\u0160\u0161\u0178\u017d\u017e\u0192\u02c6\u02dc\u2013-\u203a\u20ac\u2122]{2})"
    )
    for match in pattern.finditer(text):
        seg = match.group(0)
        for enc in ("cp1252", "latin-1"):
            try:
                decoded = seg.encode(enc).decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
            hits.append(f"{seg!r} -> {decoded!r} ({enc})")
            break
    return hits


def test_all_studio_sources_are_clean_utf8_without_bom_or_mojibake():
    files = _studio_text_files()
    assert len(files) >= 40
    failures = []
    for path in files:
        raw = path.read_bytes()
        rel = path.relative_to(ROOT).as_posix()
        if raw.startswith((b"\xef\xbb\xbf", b"\xff\xfe", b"\xfe\xff")):
            failures.append(f"{rel}: unexpected BOM header {raw[:4]!r}")
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            failures.append(f"{rel}: invalid UTF-8: {exc}")
            continue
        for marker in MOJIBAKE_MARKERS:
            if marker in text:
                failures.append(f"{rel}: contains mojibake/marker {marker!r}")
        for ch in text:
            if 0x0080 <= ord(ch) <= 0x009F:
                failures.append(f"{rel}: contains C1 control U+{ord(ch):04X}")
                break
        if path.name != "test_unicode_encoding.py":
            for hit in _has_cp1252_utf8_mojibake(text):
                failures.append(f"{rel}: possible UTF-8/cp1252 mojibake {hit}")
    assert not failures, "\n".join(failures)


def test_templates_and_prompts_load_cleanly_without_utf8_mode():
    env = dict(os.environ)
    env["PYTHONUTF8"] = "0"
    def code_snippet():
        return (
            "import sys; from pathlib import Path; "
            "from jinja2 import Environment, FileSystemLoader; "
            f"root = Path({str(ROOT)!r}); "
            "sys.path.insert(0, str(root)); "
            "from app import planner; "
            "loader = FileSystemLoader(root / 'app/templates'); "
            "jenv = Environment(loader=loader); "
            "src, _, _ = loader.get_source(jenv, 'results.html'); "
            "assert '\\u00ef\\u00bb\\u00bf' not in src and '\\u00c2\\u00b7' not in src and '\\u00e2\\u20ac\\u201d' not in src; "
            "assert '\\u00b7' in src and '\\u2014' in src; "
            "from app.database import Store; "
            "import tempfile; "
            "tmp = tempfile.TemporaryDirectory(); "
            "s = Store(tmp.name); "
            "db_tx = s.transaction(); "
            "db = db_tx.__enter__(); "
            "assert '\\u2013' in planner.template(db, 'Teacher Master'); "
            "db_tx.__exit__(None, None, None); "
            "tmp.cleanup(); "
            "print('OK')"
        )

    proc = subprocess.run(
        [sys.executable, "-X", "utf8=0", "-c", code_snippet()],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    assert proc.stdout.strip() == "OK"


def test_unicode_odia_math_roundtrip_across_screens_downloads_and_results(ready):
    s, f = ready
    cid = f["chapter"]
    def provider(ref, opts, stop):
        first = part(1)
        first["blocks"][0]["content"]["en"]["text"] = f"Lesson check: {MATH_SYMBOLS}"
        first["blocks"][0]["content"]["or"] = {
            "text": " ".join(ODIA_SAMPLES) + f" {MATH_SYMBOLS}",
            "rows": [],
            "choices": [],
        }
        second = part(2)
        second["blocks"][0]["content"]["en"]["text"] = MIXED_TEXT
        raw = dump({"sections": [first, second]})
        return raw, {}

    execute(s, f, provider)

    with s.store.transaction(True) as db:
        encoding = db.execute("PRAGMA encoding").fetchone()["encoding"]
        assert encoding == "UTF-8"
        db.update_row(
            "chapters",
            cid,
            en="Science & Geometry",
            odia=" · ".join(ODIA_SAMPLES),
        )
        # Ensure 17 open exceptions so the Needs Attention badge renders "17".
        doc_id = db.one("select id from documents limit 1")["id"]
        page_id = db.one("select id from pages limit 1")["id"]
        for idx in range(17):
            db.add(
                "exceptions",
                doc=doc_id,
                page=page_id,
                severity="Warning" if idx > 0 else "Critical",
                category="Unicode check",
                summary=f"Check #{idx + 1} · {ODIA_SAMPLES[idx % len(ODIA_SAMPLES)]}",
                detail=MATH_SYMBOLS,
                status="Open",
            )
        db.add(
            "terms",
            en="Area",
            odia="କ୍ଷେତ୍ରଫଳ",
            meaning=f"Measure of surface {MATH_SYMBOLS}",
            subject="Mathematics",
            grade=6,
            reference="Synthetic",
            status="Verified",
        )
        # Put Odia + math into inventory item so source comparison shows it.
        first_item = db.one("select id from items order by id limit 1")["id"]
        db.update_row("items", first_item, corrected=MIXED_TEXT)
        # Prepare a classic draft with Odia + math to test /review, /exports, /download, /package.
        task_id = db.one("select id from tasks order by id limit 1")["id"]
        classic_resp = {
            "taskId": task_id,
            "chapterId": cid,
            "blocks": [
                {
                    "id": "unicode_b1",
                    "type": "paragraph",
                    "sourceIds": [first_item],
                    "content": {
                        "en": {"text": f"English & Math: {MATH_SYMBOLS}"},
                        "or": {"text": " ".join(ODIA_SAMPLES) + f" {MATH_SYMBOLS}"},
                    },
                }
            ],
        }
        pipeline.accept(db, task_id, dump(classic_resp))
        db.update_row("tasks", task_id, academic=1, translated=1, status="Approved")
        exp_id = pipeline.export(db, cid, "draft")

    c = TestClient(create_app(s.store.root), base_url="http://127.0.0.1:8765")
    assert c.get("/health").json()["studio"] == STUDIO_VERSION

    # Verify all major Studio routes: headers, meta charset, clean Unicode, badge.
    for view in NAV:
        path = "/" if view == "home" else f"/{view}"
        resp = c.get(path)
        assert resp.status_code == 200, path
        ct = resp.headers.get("content-type", "")
        assert ct.lower() == "text/html; charset=utf-8", (path, ct)
        html = resp.text
        assert '<meta charset="utf-8">' in html.lower(), path
        assert not html.startswith("\ufeff"), path
        for marker in MOJIBAKE_MARKERS:
            assert marker not in html, (path, marker)
        assert 'class="nav-badge"' in html and ">17</span>" in html, path
        assert 'aria-label="17 open exceptions"' in html, path

    # Specifically verify Generated Content (results.html) and Chapter Reader.
    res = c.get("/results?call=1")
    html = res.text
    assert "·" in html
    assert "—" in html  # token/duration fallback when usage dict is empty
    assert "\u00ef\u00bb\u00bf" not in html and "\u00c2\u00b7" not in html and "\u00e2\u20ac\u201d" not in html
    for word in ODIA_SAMPLES:
        assert word in html, word
    for sym in MATH_SYMBOLS.split():
        assert sym in html, sym

    # Verify JSON/CSS/JS responses and download payloads preserve UTF-8 without BOM.
    css_resp = c.get("/static/studio.css")
    assert "charset=utf-8" in css_resp.headers["content-type"].lower()
    assert "white-space:nowrap" in css_resp.text
    assert "overflow-wrap:normal" in css_resp.text
    assert "flex:none" in css_resp.text
    assert "'Nirmala UI'" in css_resp.text

    js_resp = c.get("/static/studio.js")
    assert "charset=utf-8" in js_resp.headers["content-type"].lower()
    assert "·" in js_resp.text and "—" in js_resp.text and "∑" in js_resp.text

    raw_dl = c.get("/response/1")
    assert raw_dl.status_code == 200
    assert not raw_dl.content.startswith(b"\xef\xbb\xbf")
    assert 'attachment; filename="private-attempt-1.json"' == raw_dl.headers["content-disposition"]
    raw_text = raw_dl.content.decode("utf-8")
    for word in ODIA_SAMPLES:
        assert word in raw_text
    for sym in MATH_SYMBOLS.split():
        assert sym in raw_text

    exp_dl = c.get(f"/download/{exp_id}")
    assert exp_dl.status_code == 200
    assert not exp_dl.content.startswith(b"\xef\xbb\xbf")
    assert exp_dl.headers["content-disposition"].startswith("attachment; filename=")
    exp_json = json.loads(exp_dl.content.decode("utf-8"))
    assert exp_json["title"]["or"] == " · ".join(ODIA_SAMPLES)
    or_block = exp_json["blocks"][0]["content"]["or"]["text"]
    for word in ODIA_SAMPLES:
        assert word in or_block
    for sym in MATH_SYMBOLS.split():
        assert sym in or_block

    schema_dl = c.get("/ai-schema")
    assert schema_dl.status_code == 200
    assert not schema_dl.content.startswith(b"\xef\xbb\xbf")
    assert json.loads(schema_dl.content.decode("utf-8"))

    pkg_dl = c.get(f"/package/{task_id}")
    assert pkg_dl.status_code == 200
    assert pkg_dl.headers["content-type"] == "application/zip"
    assert pkg_dl.headers["content-disposition"] == f'attachment; filename="task-{task_id}.zip"'
    assert pkg_dl.content.startswith(b"PK")

    # Verify glossary Odia + math on /settings, source text on /inventory, and /review.
    settings_html = c.get("/settings").text
    assert "କ୍ଷେତ୍ରଫଳ" in settings_html and MATH_SYMBOLS in settings_html
    inv_html = c.get("/inventory").text
    for word in ODIA_SAMPLES:
        assert word in inv_html
    rev_html = c.get("/review").text
    for word in ODIA_SAMPLES:
        assert word in rev_html
    for sym in MATH_SYMBOLS.split():
        assert sym in rev_html


def test_dump_preserves_unicode_without_ascii_escaping(tmp_path):
    store = Store(tmp_path)
    encoded = dump({"odia": list(ODIA_SAMPLES), "math": MATH_SYMBOLS})
    assert "\\u" not in encoded
    for word in ODIA_SAMPLES:
        assert word in encoded
    for sym in MATH_SYMBOLS.split():
        assert sym in encoded
    with store.transaction() as db:
        assert db.execute("PRAGMA encoding").fetchone()["encoding"] == "UTF-8"
