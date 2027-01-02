"""Opt-in synthetic load experiment. Run from studio with the test environment."""

import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_factory import Rig
from test_factory_book import answer, fake_auth
from test_studio_final import classroom_book

from app.database import dump
from app.main import create_app


def populate(db):
    template = db.get("production_jobs", 1)["config"]
    for i in range(100):
        b = db.add(
            "books",
            title=f"Garden science {i}",
            grade=6,
            subject="Science",
            language="en",
            curriculum="CBSE",
            edition="1",
        )
        for n in range(10):
            db.add(
                "chapters",
                book=b,
                id=f"plot_{i}_{n}",
                number=n + 1,
                en="Temperature measurements",
                odia="ବିଜ୍ଞାନ",
            )
        for j in range(3):
            job = db.add(
                "production_jobs",
                name=f"Study {i} {j}",
                config=template,
                fingerprint=f"example_{i}_{j}",
                state="Completed",
                created=1800000000,
                updated=1800000010,
                priority=0,
            )
            grant = db.add(
                "production_grants",
                job=job,
                issued=1800000000,
                expires=1800000500,
                scope="synthetic",
                cap=20,
            )
            for n in range(10):
                cid = f"plot_{i}_{n}"
                w = db.add(
                    "production_work",
                    job=job,
                    book=b,
                    chapter=cid,
                    snapshot="{}",
                    stage="Review",
                    state="Done",
                )
                req = db.add(
                    "plan_calls",
                    chapter=cid,
                    kind="Lesson",
                    prefs=template,
                    packet="{}",
                    state="Completed",
                )
                a = db.add(
                    "plan_attempts",
                    call_id=req,
                    state="Completed",
                    usage='{"input":120,"output":50,"total":170}',
                    duration=1,
                )
                db.add(
                    "production_attempts",
                    work=w,
                    consent=grant,
                    request=req,
                    attempt=a,
                    kind="Lesson",
                    sections="[]",
                    state="Completed",
                    created=1800000000,
                    day="2027-01-15",
                    session="local",
                    estimate=120,
                    images=0,
                )
                db.add(
                    "production_events",
                    job=job,
                    work=w,
                    state="Done",
                    action="worker",
                    reason="Synthetic history",
                    created=1800000000,
                )
    assert not db.rows("pragma foreign_key_check")


def run(root):
    app = create_app(root)
    s = app.state.sessions
    fake_auth(s)
    classroom_book(s)
    rig = Rig(s)

    def mock(ref, opts, stop):
        rows = answer(json.loads(opts["prompt"]))
        for r in rows:
            r["blocks"][0]["content"]["en"]["text"] += (
                " Observe the data and compare measurements." * 130
            )
        return dump({"sections": rows}), {"total": 42}

    s.provider.submit = mock
    rig.start(budget={"requests": 100, "daily": 100, "session": 100})
    cpu = time.process_time()
    started = time.monotonic()
    for _ in range(180):
        if not rig.w.tick():
            break
    print(
        "Active seconds / process CPU",
        round(time.monotonic() - started, 2),
        round(time.process_time() - cpu, 2),
    )
    with s.store.transaction(True) as db:
        print(
            "Job",
            db.get("production_jobs", 1)["state"],
            "drafts",
            db.one("select count(*) n from drafts")["n"],
        )
        populate(db)
    client = TestClient(app, base_url="http://127.0.0.1")
    for path in [
        "/",
        "/library",
        "/factory",
        "/factory/usage",
        "/results?call=1&view=chapter",
        "/factory/new",
    ]:
        samples = []
        for _ in range(5):
            start = time.perf_counter()
            res = client.get(path)
            assert res.status_code == 200
            samples.append((time.perf_counter() - start) * 1000)
        print(
            path,
            "median ms",
            round(statistics.median(samples), 1),
            "bytes",
            len(res.content),
        )
    print(
        "Database bytes",
        s.store.path.stat().st_size,
        "storage bytes",
        sum(f.stat().st_size for f in root.rglob("*") if f.is_file()),
    )
    t = time.process_time()
    for _ in range(20):
        assert not rig.w.tick()
    print("CPU ms per idle poll", round(50 * (time.process_time() - t), 2))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        run(Path(temp))
