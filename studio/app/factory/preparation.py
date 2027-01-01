from .. import auto_prep, eligibility, processing, pipeline
from ..database import require
from .sources import documents


def extract(store, cid):
    with store.transaction() as db:
        docs = documents(db, cid)
    require(docs, "Assign PDF pages first.")
    for doc in docs:
        with store.transaction(True) as db:
            key = doc["id"]
            status = processing.status(db, key)
            if not status["pending"]:
                continue
            if status["state"] == "Paused":
                require(
                    db.one(
                        "select label from processing_jobs where doc_id=? order by id desc limit 1",
                        key,
                    )["label"]
                    == "remaining",
                    "Resume the previous layout job first.",
                )
                job = processing.control(db, key, "resume", 130)
            else:
                job = processing.enqueue(db, key, "remaining")
        processing.worker.submit(processing.run, store, job).result()
        with store.transaction() as db:
            require(
                db.get("processing_jobs", job)["state"] == "Completed",
                "Check layout processing history.",
            )


def check(db, cid):
    ready = eligibility.compute_chapter_readiness(db, cid, persist=False)
    require(
        ready["total_pages"]
        and ready["total_pages"] == ready["pages_processed"]
        and not db.rows(
            "select id from pages where chapter=? and state='OCR REQUIRED'", cid
        ),
        "Inspect missing pages or run verified local OCR.",
    )
    require(
        not ready["critical_exceptions"] and ready["readiness_state"] != "Processing",
        "Resolve critical exceptions or finish processing first.",
    )
    require(
        ready["eligible_draft"] and ready["ready_sections"],
        "Review the source and prepare sections first.",
    )
    tasks = pipeline.active(db, cid)
    require(
        not any(t["stale"] for t in tasks),
        "A source changed. Review stale sections before replacement.",
    )
    return ready


def prepare(store, cid):
    with store.transaction(True) as db:
        mode = eligibility.effective_mode(db, chapter_id=cid)
        if mode != "MANUAL" and not pipeline.active(db, cid):
            auto_prep.AutoPreparationService().prepare_chapter(db, cid, mode)
    with store.transaction() as db:
        return check(db, cid)
