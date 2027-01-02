"""Child process only. Stop abruptly at a real disposable Studio operation."""

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_factory import Rig, seed
from test_factory_book import fake_auth, seed_book
from test_plan_queue import ready

from app import ai_queue, packages, pdf_service, pipeline, plan_queue
from app.database import dump
from app.factory import (
    backups,
    budgets,
    dispatch,
    planning,
    publication,
    quality,
    sources,
)
from app.main import create_app


def crash(*args, **kwargs):
    os._exit(73)


def after(module, name):
    original = getattr(module, name)

    def run(*args, **kwargs):
        original(*args, **kwargs)
        crash()

    setattr(module, name, run)


def main():
    root = Path(sys.argv[1])
    assert root.name == "isolated child" and not root.exists()
    root.mkdir()
    stage = sys.argv[2]
    with pytest.MonkeyPatch.context() as patch:
        if stage == "extraction":
            s = create_app(root).state.sessions
            fake_auth(s)
            seed_book(s.store, 1)
            r = Rig(s)
            after(pdf_service, "extract")
            r.start(task="Prepare")
            r.drain()
            raise AssertionError(stage)
        s, _ = ready.__wrapped__(root, patch)
        seed(s)
        r = Rig(s)
        if stage == "evidence":
            with s.store.transaction(True) as db:
                after(packages, "build_chapter_packages")
                packages.build_chapter_packages(db, "ch_fixture_1")
        if stage == "planning":
            after(planning, "create")
        if stage == "backup":
            after(backups, "verify")
            backups.create(r.store, "Database", r.t)
        r.start()
        if stage == "verification":
            after(sources, "verify")
        if stage == "acquisition":
            after(sources, "acquire")
        if stage == "reservation":
            after(budgets, "reserve")
        if stage == "reserved":
            dispatch.run = crash
        if stage == "dispatch":
            s.provider.submit = crash
        if stage == "stream":

            def stream(ref, opts, stop):
                opts["capture"](
                    dump(
                        {
                            "type": "response.output_text.delta",
                            "delta": "partial fixture",
                        }
                    )
                )
                crash()

            s.provider.submit = stream
        if stage == "persisted":
            plan_queue.adopt = crash
        if stage == "validation":
            after(plan_queue, "adopt")
        if stage == "candidate":
            after(ai_queue, "apply")
        if stage == "assembly":
            after(quality, "chapter")
        r.drain()
        if stage == "export":
            with r.store.transaction(True) as db:
                after(pipeline, "export")
                publication.build(db, "ch_fixture_1")
        if stage == "translation":
            with r.store.transaction(True) as db:
                for key in (1, 2):
                    pipeline.review(db, key, "academic")
            r.start(task="Translate")

            def translate(ref, opts, stop):
                assert json.loads(opts["prompt"])["sections"]
                crash()

            s.provider.submit = translate
            r.drain()
        raise AssertionError(stage)


if __name__ == "__main__":
    main()
