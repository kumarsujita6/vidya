"""Regression tests for VIDYA Studio v0.4.2 automatic preparation and dual-track review."""

from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

import demo
from app import (
    STUDIO_VERSION,
    auto_prep,
    eligibility,
    inventory,
    packages,
    pipeline,
    planner,
)
from app.database import Store, dump
from app.main import create_app
from app.migrations import SCHEMA_VERSION


def _seed_book_doc(store: Store, *, title="Science Fixture", grade=6, mode="") -> tuple[int, int, str]:
    with store.transaction(True) as db:
        bid = inventory.book(
            db,
            {
                "title": title,
                "curriculum": "CBSE",
                "grade": grade,
                "subject": "Science",
                "language": "en",
            },
        )
        if mode:
            db.update_row("books", bid, processing_mode=mode)
        did = db.add("documents", book=bid, name="sample.pdf", digest="abc123", pages=2)
        cid = "ch_fixture_1"
        inventory.chapter(db, {"chapter": cid, "book": bid, "number": 1, "en": "Fixture Chapter"})
        img_dir = db.root / "page_images"
        img_dir.mkdir(parents=True, exist_ok=True)
        for pnum in (1, 2):
            img_name = f"fix_{did}_{pnum}"
            (img_dir / f"{img_name}.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            db.add(
                "pages",
                doc=did,
                num=pnum,
                chapter=cid,
                relative=pnum,
                image=img_name,
                raw="Fixture text",
                state="Text available",
                reviewed=0,
            )
    return bid, did, cid


def _add_item(db, page_id: int, seq: int, kind: str, text: str, box: list[float], **kw) -> int:
    return db.add(
        "items",
        page=page_id,
        seq=seq,
        kind=kind,
        original=text,
        box=dump(box),
        image=db.get("pages", page_id)["image"],
        confidence=kw.pop("confidence", "High"),
        **kw,
    )


def test_auto_vs_manual_eligibility_and_no_false_human_approval(tmp_path):
    store = Store(tmp_path)
    _, _, cid = _seed_book_doc(store)
    with store.transaction(True) as db:
        p1, p2 = [r["id"] for r in db.rows("select id from pages where chapter=? order by num", cid)]
        i1 = _add_item(db, p1, 1, "heading", "Forces and Motion", [15, 20, 80, 26])
        _add_item(db, p1, 2, "paragraph", "A push or pull changes the state of motion of an object.", [15, 28, 80, 38])
        _add_item(db, p2, 1, "paragraph", "Friction slows down moving surfaces in contact.", [15, 20, 80, 30])

        # Unprocessed + Pending is rejected even in AUTOMATIC mode.
        with pytest.raises(ValueError):
            pipeline.prepare(db, cid, i1, i1)

        rep = auto_prep.AutoPreparationService().prepare_chapter(db, cid)
        assert rep.auto_prepared == 3
        assert rep.ready_sections >= 1

        # Machine prep must NEVER set human Reviewed or page reviewed or chapter approved.
        assert not db.rows("select id from inventory where status='Reviewed'")
        assert not db.rows("select id from pages where reviewed=1")
        assert db.get("chapters", cid)["approved"] == 0

        # Private draft preparation works without per-item human approval in AUTOMATIC mode.
        tasks = pipeline.active(db, cid)
        assert tasks and not tasks[0]["stale"]

        # Approved export remains strictly blocked until explicit human review.
        with pytest.raises(ValueError, match="teacher approval"):
            pipeline.export(db, cid, "approved")

        # MANUAL mode strictly rejects AutoPrepared unreviewed items.
        eligibility.set_global_processing_mode(db, "MANUAL")
        with pytest.raises(ValueError, match="Review the selected"):
            pipeline.prepare(db, cid, i1, i1)


def test_reversible_exclusions_persist_across_reruns(tmp_path):
    store = Store(tmp_path)
    _, did, _cid = _seed_book_doc(store)
    with store.transaction(True) as db:
        p1 = db.one("select id from pages where doc=? and num=1", did)["id"]
        _add_item(db, p1, 1, "heading", "Light and Shadows", [15, 20, 80, 26])
        reprint_id = _add_item(db, p1, 2, "equation", "Reprint 2026-27", [15, 94, 40, 96])
        indd_id = _add_item(db, p1, 3, "paragraph", "Chapter 1.indd 1", [15, 98, 45, 99.5])
        ts_id = _add_item(db, p1, 4, "equation", "10/4/2024 3:18:10 PM", [65, 98, 90, 99.5])

        auto_prep.AutoPreparationService().prepare_document(db, did)
        active = db.rows("select * from auto_exclusions where doc=? and reversed=0", did)
        assert {r["item_id"] for r in active} == {reprint_id, indd_id, ts_id}

        # Undo one exclusion and verify re-run remembers the reversal.
        reprint_exc = next(r for r in active if r["item_id"] == reprint_id)
        auto_prep.undo_exclusion(db, reprint_exc["id"])
        assert db.get("items", reprint_id)["machine_status"] == "AutoPrepared"

        auto_prep.AutoPreparationService().prepare_document(db, did)
        assert db.get("items", reprint_id)["machine_status"] == "AutoPrepared"
        assert db.get("items", indd_id)["machine_status"] == "AutoExcluded"

        # Restore all remaining active exclusions.
        restored = auto_prep.restore_all_exclusions(db, did)
        assert restored == 2
        assert not db.rows("select id from auto_exclusions where doc=? and reversed=0", did)


def test_repeated_academic_definition_and_body_numbers_preserved(tmp_path):
    store = Store(tmp_path)
    _, did, _ = _seed_book_doc(store)
    with store.transaction(True) as db:
        p1, p2 = [r["id"] for r in db.rows("select id from pages where doc=? order by num", did)]
        d1 = _add_item(db, p1, 1, "definition", "Speed is defined as distance travelled per unit time.", [20, 40, 78, 48])
        d2 = _add_item(db, p2, 1, "definition", "Speed is defined as distance travelled per unit time.", [20, 40, 78, 48])
        # Simulate a mistaken header_footer_candidate on the body definition.
        db.add("header_footer_candidates", doc=did, pattern="Speed is defined", position="header", page_count=2, item_ids=dump([d1, d2]))
        # Body numerical value and equation vs standalone margin page number.
        eq = _add_item(db, p1, 2, "equation", "4 + 2 = 6", [20, 52, 50, 57])
        body_num = _add_item(db, p2, 2, "paragraph", "42", [30, 50, 40, 55])
        pg_num = _add_item(db, p2, 3, "heading", "2", [11, 88, 14, 91])

        auto_prep.AutoPreparationService().prepare_document(db, did)
        assert db.get("items", d1)["machine_status"] == "AutoPrepared"
        assert db.get("items", d2)["machine_status"] == "AutoPrepared"
        assert db.get("items", eq)["machine_status"] == "AutoPrepared"
        assert db.get("items", body_num)["machine_status"] == "AutoPrepared"
        assert db.get("items", pg_num)["machine_status"] == "AutoExcluded"
        assert db.get("items", pg_num)["machine_class"] == "standalone_page_number"


def test_rotated_margin_and_reversed_fragments_excluded(tmp_path):
    store = Store(tmp_path)
    _, did, _ = _seed_book_doc(store)
    with store.transaction(True) as db:
        p1, p2 = [r["id"] for r in db.rows("select id from pages where doc=? order by num", did)]
        db.add(
            "oriented_lines",
            page=p2,
            angle=90,
            box=dump([10, 20, 14, 70]),
            original="edarG | ecneicS fo koobtxeT | ytisoiruC",
            reconstructed="Curiosity | Textbook of Science | Grade",
            category="margin_header",
        )
        r1 = _add_item(db, p1, 1, "paragraph", "retpahC", [12, 10, 16, 22])
        r2 = _add_item(db, p2, 1, "paragraph", "ecneicS", [11, 30, 15, 42])
        r3 = _add_item(db, p2, 2, "paragraph", "ytisoiruC", [11, 45, 15, 58])
        body = _add_item(db, p1, 2, "paragraph", "Science helps us understand nature.", [22, 30, 78, 38])

        auto_prep.AutoPreparationService().prepare_document(db, did)
        for rid in (r1, r2, r3):
            assert db.get("items", rid)["machine_status"] == "AutoExcluded"
        assert db.get("items", body)["machine_status"] == "AutoPrepared"


def test_visual_deduplication_preserves_distinct_diagrams(tmp_path):
    store = Store(tmp_path)
    _, did, _ = _seed_book_doc(store)
    with store.transaction(True) as db:
        p1, p2 = [r["id"] for r in db.rows("select id from pages where doc=? order by num", did)]
        # Full-page background repeated across both pages.
        bg1 = _add_item(db, p1, 1, "figure", "[Embedded image]", [2, 0, 98, 100])
        bg2 = _add_item(db, p2, 1, "figure", "[Embedded image]", [2, 0, 98, 100])
        db.add("figures", page=p1, item_id=bg1, x0=2, top=0, x1=98, bottom=100, width=1000, height=1400, source_kind="raster")
        db.add("figures", page=p2, item_id=bg2, x0=2, top=0, x1=98, bottom=100, width=1000, height=1400, source_kind="raster")

        # Two overlapping copies of one diagram -> collapse into 1 canonical group.
        ov1 = _add_item(db, p1, 2, "figure", "[Embedded image]", [20, 30, 50, 50])
        ov2 = _add_item(db, p1, 3, "figure", "[Embedded image]", [21, 31, 49, 49])
        db.add("figures", page=p1, item_id=ov1, x0=20, top=30, x1=50, bottom=50, width=400, height=280, source_kind="raster")
        db.add("figures", page=p1, item_id=ov2, x0=21, top=31, x1=49, bottom=49, width=380, height=260, source_kind="raster")

        # Two distinct diagrams separated by clear gap (> 1% gap) -> both preserved!
        d1 = _add_item(db, p2, 2, "figure", "[Embedded image]", [14, 20, 48, 42])
        d2 = _add_item(db, p2, 3, "figure", "[Embedded image]", [52, 20, 86, 42])
        db.add("figures", page=p2, item_id=d1, x0=14, top=20, x1=48, bottom=42, width=370, height=270, source_kind="raster")
        db.add("figures", page=p2, item_id=d2, x0=52, top=20, x1=86, bottom=42, width=370, height=270, source_kind="raster")

        rep = auto_prep.AutoPreparationService().prepare_document(db, did)
        assert rep.deduplicated_visuals == 1
        assert db.get("items", bg1)["machine_status"] == "AutoExcluded"
        assert db.get("items", bg2)["machine_status"] == "AutoExcluded"
        assert db.get("items", ov1)["machine_status"] == "AutoPrepared"
        assert db.get("items", ov2)["machine_status"] == "AutoExcluded"
        assert db.get("items", d1)["machine_status"] == "AutoPrepared"
        assert db.get("items", d2)["machine_status"] == "AutoPrepared"


def test_cross_page_virtual_group_and_manual_correction_precedence(tmp_path):
    store = Store(tmp_path)
    _, did, cid = _seed_book_doc(store)
    with store.transaction(True) as db:
        p1, p2 = [r["id"] for r in db.rows("select id from pages where doc=? order by num", did)]
        # Explicit human correction + Reviewed status + Excluded decision precede tail of p.1.
        reviewed_id = _add_item(db, p1, 1, "paragraph", "Orig text", [20, 30, 80, 36], corrected="Teacher edited text.", status="Reviewed")
        manual_excl_id = _add_item(db, p1, 2, "paragraph", "Manual skip", [20, 40, 80, 46], status="Excluded", notes="Off-topic")
        tail = _add_item(db, p1, 3, "paragraph", "Water evaporates from lakes and", [20, 70, 80, 76])
        head = _add_item(db, p2, 1, "paragraph", "forms tiny droplets high in the sky.", [20, 18, 80, 24])

        rep = auto_prep.AutoPreparationService().prepare_chapter(db, cid)
        assert rep.cross_page_links == 1
        cp = db.rows("select * from virtual_groups where doc=? and cross_page=1", did)
        assert json.loads(cp[0]["member_item_ids"]) == [tail, head]

        # Human decisions and corrections remain intact after automatic preparation.
        assert db.get("items", reviewed_id)["status"] == "Reviewed"
        assert db.get("items", reviewed_id)["corrected"] == "Teacher edited text."
        assert db.get("items", manual_excl_id)["status"] == "Excluded"

        # Compact package built and cached deterministically on repeated build.
        pkg1 = packages.build_chapter_packages(db, cid)
        pkg2 = packages.build_chapter_packages(db, cid)
        assert pkg1 and pkg2[0]["cached"] is True

        # Source revision invalidation on reclassification marks task stale.
        auto_prep.reclassify_item(db, head, "observation")
        assert db.rows("select stale from tasks where chapter=?", cid)[0]["stale"] == 1


def test_full_book_job_recovery_retry_and_duplicate_guard(tmp_path):
    store = Store(tmp_path)
    bid, did, cid1 = _seed_book_doc(store)
    with store.transaction(True) as db:
        # Second chapter with NO assigned pages -> triggers recoverable chapter error while ch1 succeeds!
        inventory.chapter(db, {"chapter": "ch_fixture_2", "book": bid, "number": 2, "en": "Empty Chapter"})
        jid = auto_prep.start_book_job(db, bid)
        # Duplicate active job returns existing ID instead of duplicating.
        assert auto_prep.start_book_job(db, bid) == jid

        # Simulate crash recovery: Running -> Paused.
        db.update_row("book_jobs", jid, state="Running")
        assert auto_prep.recover_interrupted_book_jobs(db) == 1
        assert db.get("book_jobs", jid)["state"] == "Paused"
        assert auto_prep.control_book_job(db, jid, "resume") == "Queued"

        # Ensure p1 has an item so ch1 prepares cleanly.
        p1 = db.one("select id from pages where doc=? and num=1", did)["id"]
        _add_item(db, p1, 1, "paragraph", "Plants make food using sunlight.", [20, 20, 80, 30])

    auto_prep.run_book_job(store, jid)
    with store.transaction() as db:
        job = db.get("book_jobs", jid)
        assert job["state"] == "Completed with warnings"
        assert job["completed_chapters"] == 1
        assert job["failed_chapters"] == 1
        assert db.rows("select id from tasks where chapter=?", cid1)


def test_legacy_v4_migration_and_android_export_compatibility(tmp_path):
    # Create a real legacy v4 DB copy by downgrading user_version and verifying upgrade + backup.
    store = Store(tmp_path)
    demo.run(store)
    with store.transaction(True) as db:
        db.execute("pragma user_version=4")
    migrated = Store(tmp_path)
    assert migrated.current_schema_version == SCHEMA_VERSION
    assert migrated.last_backup is not None and migrated.last_backup.is_file()
    with sqlite3.connect(migrated.last_backup) as bk:
        assert bk.execute("pragma integrity_check").fetchone()[0] == "ok"

    # Existing Android demo export contract stays intact (draft allowed, approved requires teacher).
    with migrated.transaction(True) as db:
        assert db.rows("select machine_status from inventory where chapter=?", demo.CID)
        assert planner.plan(db, demo.CID)
        export_id = pipeline.export(db, demo.CID, "draft")
        assert export_id > 0
        with pytest.raises(ValueError, match="teacher approval"):
            pipeline.export(db, demo.CID, "approved")

    # Verify new routes return 200 and report the current Studio and schema versions.
    client = TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765")
    assert client.get("/health").json() == {"studio": STUDIO_VERSION, "schema_version": SCHEMA_VERSION}
    for route in ("/", "/attention", "/ai", "/books", "/settings", "/attention-state", "/book-jobs"):
        assert client.get(route).status_code == 200
