"""Offline synthetic textbook and large local queue regression."""

import json
import time
from io import BytesIO

from reportlab.pdfgen.canvas import Canvas
from test_factory import Rig
from test_plan_queue import part

import fixtures
from app import chatgpt, inventory, pdf_service, pipeline, plan_queue
from app.database import dump
from app.factory import planning, preparation, publication, worker
from app.factory.models import Plan
from app.main import create_app


def sheet(n):
    buf = BytesIO()
    c = Canvas(buf, pagesize=(560, 720), invariant=1)
    for i in range(2):
        c.setFont("Helvetica", 12)
        c.drawString(
            60,
            600,
            f"Sample {n} observation {i}. Changes in temperature affect the rate of evaporation.",
        )
        if n == 10:
            c.drawString(60, 550, "Why does the surface of the liquid")
            c.rotate(90)
            c.drawString(400, -25, "Check observations")
        c.showPage()
    c.save()
    return buf.getvalue()


def seed_book(store, count=12):
    examples = [
        sheet(1),
        sheet(2),
        fixtures.fixture_a_single_column(),
        fixtures.fixture_b_two_column(),
        fixtures.fixture_c_cross_page_activity(),
        fixtures.fixture_f_scanned_page(),
        fixtures.fixture_d_tables(),
        fixtures.fixture_e_diagram_and_caption(),
        fixtures.fixture_g_odia_unicode()[0],
        sheet(10),
        fixtures.fixture_h_headers_footers(),
        fixtures.fixture_i_math_expressions(),
    ]
    with store.transaction(True) as db:
        book = inventory.book(
            db,
            {
                "title": "Field observations",
                "curriculum": "CBSE",
                "subject": "Science",
                "grade": 6,
                "language": "en",
            },
        )
        for n in range(1, count + 1):
            cid = inventory.chapter(
                db,
                {
                    "chapter": f"lesson_{n}",
                    "book": book,
                    "number": n,
                    "en": f"Observations {n}",
                    "odia": "ବିଜ୍ଞାନ",
                },
            )
            data = examples[n - 1] if n <= 12 else sheet(n)
            doc = pdf_service.register(db, book, f"sample{n}.pdf", data)
            inventory.assign(db, doc, 1, db.get("documents", doc)["pages"], cid)


def fake_auth(s):
    s.auth.vault.selected = "acct"
    s.auth.vault.accounts = {
        "acct": {
            "access": "fixture",
            "scope": "chatgpt.tokens.use.direct",
            "label": "Simulation",
        }
    }
    s.auth.models = [{"slug": chatgpt.ASTRA, "name": "Astra"}]


def answer(prompt):
    results = []
    for sec in prompt["sections"]:
        row = part(sec["sectionId"])
        b = row["blocks"][0]
        ids = [s["id"] for s in sec["sources"]]
        b["sourceIds"] = ids
        b["content"]["en"]["text"] = (
            f"Explanation of observation {ids[0]}. 25 °C → 5 m²"
        )
        if sec.get("continueAttempt"):
            b["id"] += "_extra"
            b["content"]["en"]["text"] = (
                "This extra explanation completes the earlier observation."
            )
        results.append(row)
    return results


def historical(s):
    for cid in ("lesson_1", "lesson_2"):
        preparation.extract(s.store, cid)
        preparation.prepare(s.store, cid)
        with s.store.transaction(True) as db:
            if cid == "lesson_1":
                db.execute("update pages set reviewed=1 where chapter=?", (cid,))
                db.execute(
                    "update items set status='Reviewed' where page in (select id from pages where chapter=?)",
                    (cid,),
                )
                for t in pipeline.active(db, cid):
                    pipeline.accept(
                        db,
                        t["id"],
                        dump(
                            {
                                "chapterId": cid,
                                "taskId": t["id"],
                                "blocks": [
                                    {
                                        "id": f"original_{t['id']}",
                                        "type": "paragraph",
                                        "sourceIds": json.loads(t["sources"]),
                                        "content": {
                                            "en": {"text": "Approved original"},
                                            "or": {"text": "ବିଜ୍ଞାନ"},
                                        },
                                    }
                                ],
                            }
                        ),
                    )
                    pipeline.review(db, t["id"], "academic")
                    pipeline.review(db, t["id"], "translation")
                pipeline.approve(db, cid)
            else:
                key = plan_queue.preview(db, cid, "acct")[0]
                call = db.get("plan_calls", key)
                rows = answer(json.loads(json.loads(call["packet"])["prompt"]))
                for r in rows:
                    r.update(
                        continuation=True, unresolved=[r["blocks"][0]["sourceIds"][-1]]
                    )
                raw = dump({"sections": rows})
                aid = db.add("plan_attempts", call_id=key, state="Partial")
                db.add("responses", id=aid, state="Received", raw=raw, verified=1)
                assert (
                    plan_queue.adopt(
                        db, call, plan_queue.sections_for(db, call), raw, aid
                    )[0]
                    == "Partial"
                )
                db.update_row("plan_calls", key, state="Partial")


def test_book(tmp_path):
    start = time.monotonic()
    s = create_app(tmp_path).state.sessions
    fake_auth(s)
    seed_book(s.store)
    historical(s)
    rig = Rig(s)

    def send(ref, opts, stop):
        prompt = json.loads(opts["prompt"])
        cid = prompt["chapterId"]
        rig.calls.append(cid)
        if len(rig.calls) == 1:
            raise chatgpt.problem(429, {}, {"retry-after": "10"})
        rows = answer(prompt)
        if cid == "lesson_4":
            opts["capture"](
                dump(
                    {
                        "type": "response.output_text.delta",
                        "delta": dump({"sections": rows}),
                    }
                )
            )
            raise chatgpt.Issue("Network interrupted", "Ambiguous")
        if cid == "lesson_3" and rig.calls.count(cid) == 1:
            rows[0].update(
                continuation=True, unresolved=[rows[0]["blocks"][0]["sourceIds"][-1]]
            )
        return dump({"sections": rows}), {"total": 120}

    s.provider.submit = send
    rig.start(
        schedule={"start": rig.t + 20, "resume": True},
        budget={"requests": 55, "session": 55, "daily": 55},
    )
    assert not rig.w.tick()
    rig.t += 21
    rig.control("pause")
    assert not rig.w.tick()
    rig.control("resume")
    restarted = False
    for _ in range(220):
        progress = rig.w.tick()
        with s.store.transaction() as db:
            j = db.get("production_jobs", rig.j)
        if j["state"] == "Scheduled":
            rig.t = j["wake"] + 1
        elif not restarted and "lesson_4" in rig.calls:
            with s.store.transaction(True) as db:
                plan_queue.recover(db)
                aid = db.one(
                    "select attempt from production_attempts where state='Ambiguous'"
                )["attempt"]
                plan_queue.local_check(db, aid, True)
            rig.w = worker.Worker(s, lambda: rig.t)
            restarted = True
        elif not progress:
            break
    with s.store.transaction(True) as db:
        work = db.rows("select chapter,state,reason from production_work order by id")
        print(work)
        print(
            "requests",
            rig.calls,
            "time",
            round(time.monotonic() - start, 2),
            "continuations",
            db.one("select count(*) n from production_attempts where kind='Continue'")[
                "n"
            ],
        )
        assert restarted and rig.calls.count("lesson_4") == 1
        assert (
            "lesson_1" not in rig.calls and db.get("chapters", "lesson_1")["approved"]
        )
        assert work[1]["state"] == "Done" and work[5]["state"] == "Blocked"
        assert any(r["state"] == "Done" for r in work[6:])
        assert j["state"] == "Attention"
        assert publication.build(db, "lesson_1")["mode"] == "approved"
        assert publication.build(db, "lesson_2")["mode"] == "draft"
        assert planning.summary(
            db,
            db.get("chapters", "lesson_2"),
            Plan(books=[1], task="Translate"),
            "acct",
        )["issue"]
        assert not db.rows("pragma foreign_key_check")


def test_hundred(tmp_path):
    s = create_app(tmp_path).state.sessions
    rig = Rig(s)
    seed_book(s.store, 100)
    start = time.monotonic()
    rig.start(task="Prepare")
    for _ in range(305):
        if not rig.w.tick():
            break
    with s.store.transaction() as db:
        states = db.rows("select state,count(*) n from production_work group by state")
        print("100 chapters", states, "runtime", round(time.monotonic() - start, 2))
        assert (
            db.one("select count(*) n from production_work where state='Done'")["n"]
            >= 90
        )
        assert not rig.calls
        assert not db.rows("pragma foreign_key_check")
