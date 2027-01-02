"""One document worker. Commit each page and check control state before the next."""

import json
import time
from concurrent.futures import ThreadPoolExecutor

from . import eligibility, jobs, pdf_service
from .database import require

worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="layout")


def preference(db, name, default="1"):
    rows = db.rows("select value from preferences where name=?", name)
    return rows[0]["value"] if rows else default


def status(db, doc):
    result = db.one(
        """select count(*) total,count(image) processed,
        sum(case when image is null and f.page is null then 1 else 0 end) pending,
        count(f.page) failed,sum(state='OCR REQUIRED') ocr,
        sum(reviewed=0 and image is not null) review
        from pages p left join page_failures f on f.page=p.id where doc=?""",
        doc,
    )
    rows = db.rows(
        "select * from processing_jobs where task_type='layout_analysis' and doc_id=? order by id desc limit 1",
        doc,
    )
    if rows:
        job = rows[0]
        cp = json.loads(job["checkpoint"])
        result.update(
            state=job["state"],
            current=cp.get("current"),
            elapsed=round(cp.get("elapsed", 0)),
            error=job["error"],
        )
    result.setdefault("state", "Idle")
    result["percent"] = round(100 * result["processed"] / max(1, result["total"]))
    result["errors"] = db.rows(
        "select num,error from pages join page_failures on page=id where doc=?", doc
    )
    return result


def enqueue(db, doc, mode, dpi=130):
    require(
        mode in ("all", "remaining", "failed", "analyse"), "Unknown processing mode"
    )
    require(
        not db.rows(
            "select id from processing_jobs where task_type='layout_analysis' and doc_id=? and state in ('Queued','Running','Paused')",
            doc,
        ),
        "Resume or cancel the existing job first.",
    )
    pending = db.rows(
        """select p.id,num,image,f.error from pages p left join page_failures f on f.page=p.id
        where doc=? and reviewed=0 and corrected is null and not exists
        (select 1 from items i where i.page=p.id and (i.corrected is not null or i.status!='Pending')) order by num""",
        doc,
    )
    ids = [
        r["id"]
        for r in pending
        if (mode == "failed" and r["error"])
        or (mode == "remaining" and not r["image"] and not r["error"])
        or (mode == "all" and (not r["image"] or r["error"]))
    ]
    return jobs.create_job(
        db,
        "layout_analysis",
        label=mode,
        doc_id=doc,
        total=len(ids),
        checkpoint={"ids": ids, "dpi": dpi, "elapsed": 0},
    )


def control(db, doc, mode, dpi):
    if mode not in ("pause", "cancel", "resume"):
        return enqueue(db, doc, mode, dpi)
    j = db.one(
        "select * from processing_jobs where doc_id=? and task_type='layout_analysis' order by id desc limit 1",
        doc,
    )
    require(j["state"] in ("Queued", "Running", "Paused"), "No active processing job")
    if mode == "resume":
        require(j["state"] == "Paused", "Pause before resuming")
    jobs.update_job(
        db,
        j["id"],
        state={"pause": "Paused", "cancel": "Cancelled", "resume": "Queued"}[mode],
        error="",
    )
    return j["id"] if mode == "resume" else None


def after_download(store, key):
    with store.transaction(True) as db:
        j = db.get("acquisition_jobs", key)
        if not (
            j["state"] == "Completed"
            and j["doc_id"]
            and db.rows("select job from auto_process where job=?", key)
        ):
            return
        doc = j["doc_id"]
        if not db.rows("select id from pages where doc=? and image is not null", doc):
            return enqueue(db, doc, "remaining")


def analyze(db, doc):
    pdf_service.analyze_document(db, doc)
    chapters = db.rows(
        "select * from catalogue_chapters where local_doc=? and is_prelims=0 and chapter_num>0",
        doc,
    )
    if len(chapters) == 1 and not db.rows(
        "select id from chapter_boundaries where doc=? and confirmed=1", doc
    ):
        c = chapters[0]
        boundary = db.add(
            "chapter_boundaries",
            doc=doc,
            chapter_num=c["chapter_num"],
            title=(
                "The Wonderful World of Science"
                if c["url"].endswith("/fecu101.pdf") and c["title"] == "Chapter 1"
                else c["title"]
            ),
            source="Catalogue · verify title",
            start_page=1,
            end_page=db.get("documents", doc)["pages"],
        )

        source = db.get("documents", doc)
        book = db.get("books", source["book"])
        cid = f"catalogue_{c['id']}"
        if (
            preference(db, "assign_verified", "0") == "1"
            and c["status"] == "Downloaded"
            and c["sha256"] == source["digest"]
            and c["title"]
            and c["title"] != f"Chapter {c['chapter_num']}"
            and source["chapter_num"] == c["chapter_num"]
            and not source["modified_flag"]
            and not db.rows(
                "select id from chapters where id=? or (book=? and number=?)",
                cid,
                source["book"],
                c["chapter_num"],
            )
            and not db.rows(
                "select id from pages where doc=? and (chapter is not null or reviewed=1 or image is null)",
                doc,
            )
            and not db.rows(
                "select id from chapter_boundaries where doc=? and source not in ('document_fallback','Catalogue · verify title')",
                doc,
            )
        ):
            from . import inventory

            inventory.chapter(
                db,
                {
                    "chapter": cid,
                    "number": c["chapter_num"],
                    "book": source["book"],
                    ("odia" if book["language"] == "or" else "en"): c["title"],
                },
            )
            inventory.assign(db, doc, 1, source["pages"], cid)
            db.update_row("chapter_boundaries", boundary, confirmed=1)
    # Run non-destructive automatic source preparation when textbook/global mode is AUTOMATIC.
    source_doc = db.get("documents", doc)
    if (
        eligibility.effective_mode(db, book_id=source_doc["book"]) == "AUTOMATIC"
        and db.rows("select id from pages where doc=? and image is not null", doc)
    ):
        from . import auto_prep

        auto_prep.AutoPreparationService().prepare_document(db, doc, mode="AUTOMATIC")


def run(store, key):
    try:
        with store.transaction(True) as db:
            j = db.get("processing_jobs", key)
            if j["state"] != "Queued":
                return
            jobs.update_job(db, key, state="Running")
        cp = json.loads(j["checkpoint"])
        for index in range(j["progress"], len(cp["ids"])):
            page = cp["ids"][index]
            with store.transaction(True) as db:
                if db.get("processing_jobs", key)["state"] != "Running":
                    return
                cp["current"] = db.get("pages", page)["num"]
                jobs.update_job(db, key, checkpoint=cp)
            start = time.monotonic()
            with store.transaction(True) as db:
                if db.get("processing_jobs", key)["state"] != "Running":
                    return
                p = db.get("pages", page)
                protected = (
                    p["reviewed"]
                    or p["corrected"] is not None
                    or db.rows(
                        "select id from items where page=? and (corrected is not null or status!='Pending')",
                        page,
                    )
                )
                if not protected:
                    db.execute("savepoint extraction")
                    try:
                        pdf_service.extract_intelligent(db, page, cp["dpi"])
                        db.execute("delete from page_failures where page=?", (page,))
                    except Exception as exc:  # noqa: BLE001
                        db.execute("rollback to extraction")
                        db.execute(
                            "insert or replace into page_failures values (?,?)",
                            (page, str(exc)[:400]),
                        )
                    db.execute("release extraction")
                cp["elapsed"] += time.monotonic() - start
                jobs.update_job(db, key, progress=index + 1, checkpoint=cp)
        with store.transaction(True) as db:
            if db.get("processing_jobs", key)["state"] != "Running":
                return
            analyze(db, j["doc_id"])
            cp["current"] = None
            jobs.update_job(db, key, state="Completed", checkpoint=cp)
    except Exception as exc:  # noqa: BLE001
        with store.transaction(True) as db:
            jobs.update_job(db, key, state="Failed", error=str(exc))
