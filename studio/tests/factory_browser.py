"""Exercise the real localhost UI, backed by generated PDFs and a fake sender."""

import json
import os
import tempfile
from pathlib import Path

from reader_browser import exercise
from test_factory_book import answer, fake_auth, seed_book

from app.database import dump
from app.main import create_app


def main():
    edge = (
        Path(os.environ["ProgramFiles(x86)"]) / "Microsoft/Edge/Application/msedge.exe"
    )
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        app = create_app(root)
        s = app.state.sessions
        fake_auth(s)
        seed_book(s.store, 6)
        calls = []

        def fake(ref, opts, stop):
            rows = answer(json.loads(opts["prompt"]))
            for row in rows:
                row["blocks"][0]["content"]["or"] = {
                    "text": "ବିଜ୍ଞାନ ଜ୍ଞାନ ଶିକ୍ଷା ପୃଥିବୀ ପର୍ଯ୍ୟବେକ୍ଷଣ କ୍ଷେତ୍ରଫଳ ପରିବେଶ ପରୀକ୍ଷଣ · 25 °C → 5 m²",
                    "rows": [],
                    "choices": [],
                }
            calls.append(ref)
            if len(calls) == 1:
                stop.wait(2)
            return dump({"sections": rows}), {"total": 72}

        s.provider.submit = fake
        exercise(app, root, edge, "factory_browser")
        assert calls and set(calls) == {"acct"}
        with s.store.transaction() as db:
            print(
                "Mock requests",
                len(calls),
                db.rows("select id,state from production_jobs"),
            )
            assert db.rows("select id from exports where mode='draft'")
            assert not db.rows("select id from chapters where approved")


if __name__ == "__main__":
    main()
