import json
import sqlite3
import threading
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import (
    STUDIO_VERSION,
    ai_queue,
    auto_prep,
    bulk_import,
    chat_auth,
    downloader,
    eligibility,
    generation,
    jobs,
    layout,
    ocr,
    packages,
    pdf_service,
    pipeline,
    plan_queue,
    planner,
    processing,
    reader,
    responses,
    workspace_key,
)
from . import inventory as inv
from .database import ROOT, WORK, Store, dump, require
from .providers import CatalogueService, SourceRegistry

NAV = {
    "home": "Dashboard",
    "factory": "Content Factory",
    "library": "Academic Library",
    "attention": "Needs Attention",
    "acquire": "Textbook Acquisition",
    "books": "Textbooks",
    "chapters": "Chapters",
    "inspector": "PDF Inspector",
    "inventory": "Content Inventory",
    "ai": "AI Workspace",
    "queue": "Generation Queue",
    "results": "Generated Content",
    "review": "Review Centre",
    "coverage": "Coverage Reports",
    "exports": "Exports",
    "settings": "Settings",
}
TEMPLATES = Jinja2Templates(directory=ROOT / "app/templates")
TEMPLATES.env.globals.update(
    nav=NAV,
    kinds=inv.KINDS,
    states=inv.STATES,
    alignments=inv.ALIGNMENTS,
    subjects=inv.SUBJECTS,
    figure_statuses=layout.FIGURE_STATUSES,
    chapter_roles=layout.CHAPTER_ROLES,
    processing_modes=eligibility.PROCESSING_MODES,
    exception_categories=auto_prep.EXCEPTION_CATEGORIES,
    loads=json.loads,
    dump=dump,
)
LIMIT = 120 * 1024 * 1024


_registry = SourceRegistry()
_catalogue = CatalogueService(_registry)
_downloads = downloader.DownloadService(_registry)


_download_lock=threading.Lock()
_downloading=set()


def download_then_process(store,job_id):
    _downloads.run_job(store,job_id)
    job=processing.after_download(store,job_id)
    if job:
        processing.worker.submit(processing.run,store,job)


def _start_download_async(store: Store, job_id: int) -> None:
    key=(store.path.resolve(),job_id)
    with _download_lock:
        if key in _downloading:
            return
        _downloading.add(key)

    def worker():
        try:
            download_then_process(store,job_id)
        finally:
            with _download_lock:
                _downloading.discard(key)

    threading.Thread(target=worker,daemon=True,name=f"vidya-dl-{job_id}").start()


def context(db, view, cid, page, task, doc, params=None):
    params = params or {}
    books = db.rows("select * from books order by id desc")
    chapters = db.rows(
        "select c.*,b.title,b.grade,b.subject,b.curriculum from chapters c join books b on b.id=c.book order by c.rowid desc"
    )
    docs = db.rows("""select d.*,b.title,count(p.image) done,min(case when image is null then p.id end) pending,
                      min(p.id) first from documents d join books b on b.id=d.book join pages p on p.doc=d.id
                      group by d.id order by d.id desc""")
    last = params.get("_last")
    if not cid and last and any(c["id"] == last for c in chapters):
        cid = last
    if not cid and chapters:
        cid = chapters[0]["id"]
    chapter = db.get("chapters", cid) if cid else None
    active_ui_mode = eligibility.ui_mode(db)
    active_proc_mode = eligibility.global_processing_mode(db)
    open_exc_total = db.one("select count(*) n from exceptions where status='Open'")["n"]
    result = {
        "view": view,
        "books": books,
        "chapters": chapters,
        "docs": docs,
        "cid": cid,
        "c": chapter,
        "loose": db.rows(
            "select id,num,doc from pages where chapter is null order by doc,num"
        ),
        "root": db.root,
        "tasks": [],
        "sections": [],
        "items": [],
        "pages": [],
        "p": None,
        "t": None,
        "version": STUDIO_VERSION,
        "ui_mode": active_ui_mode,
        "global_mode": active_proc_mode,
        "open_exc_total": open_exc_total,
        "running": db.one("select count(*) n from production_jobs where state='Running'")["n"],
        "critical": db.one("select count(*) n from exceptions where status='Open' and lower(severity)='critical'")["n"],
    }
    if view == "home":
        readiness_map = {c["id"]: eligibility.compute_chapter_readiness(db, c["id"], persist=False) for c in chapters[:6]}
        book_jobs = db.rows(
            "select j.*, b.title book_title from book_jobs j left join books b on b.id=j.book_id order by j.id desc limit 10"
        )
        quality = pipeline.quality_dashboard(db) if active_ui_mode == "ADVANCED" else None
        result.update(
            c=next((row for row in chapters if row["id"] == cid),None),
            recent_jobs=db.rows("""select j.id,j.name,j.state,j.reason,count(*) total,sum(w.state='Done') done,
              group_concat(distinct b.title) books,max(case when w.state='Running' then coalesce(nullif(c.en,''),c.odia)||' · '||w.stage end) current
              from production_jobs j join production_work w on w.job=j.id join books b on b.id=w.book join chapters c on c.id=w.chapter
              group by j.id order by j.state in ('Running','Queued','Pausing') desc,j.updated desc,j.id desc limit 4"""),
            recent_lessons=db.rows("""select c.id,c.en,c.odia,b.title,max(a.call_id) latest
              from lesson_parts l join plan_attempts a on a.id=l.attempt join tasks t on t.id=l.task
              join chapters c on c.id=t.chapter join books b on b.id=c.book group by c.id order by max(l.attempt) desc limit 4"""),
            review_next=db.rows("select distinct chapter from tasks where not archived and version>0 and not academic order by id desc limit 1"),
            sent=db.one("select count(*) n from production_attempts where state not in ('Abandoned','Not sent')")["n"],
            readiness_map=readiness_map,
            book_jobs=book_jobs,
            quality=quality,
            events=db.rows(
                "select action,ref,created from events order by id desc limit 7"
            ),
            stats=[
                ("Textbooks", len(books), "books"),
                ("With drafts", db.one("select count(distinct chapter) n from tasks where version>0 and not archived")["n"], "library"),
                ("Approved", sum(c["approved"] for c in chapters), "coverage"),
                ("Running jobs", result["running"], "factory"),
                (
                    "Exported",
                    db.one("select count(distinct chapter) n from exports")["n"],
                    "exports",
                ),
            ],
        )
    if view == "attention":
        sev = params.get("severity", "").strip()
        cat = params.get("category", "").strip()
        show_status = params.get("status", "Open").strip() or "Open"
        f_doc = int(params.get("doc") or 0) if str(params.get("doc", "")).isdigit() else 0
        clauses = ["1=1"]
        args = []
        if show_status != "All":
            clauses.append("e.status=?")
            args.append(show_status)
        if sev:
            clauses.append("e.severity=?")
            args.append(sev)
        if cat:
            clauses.append("e.category=?")
            args.append(cat)
        if f_doc:
            clauses.append("e.doc=?")
            args.append(f_doc)
        exc_rows = db.rows(
            f"""select e.*, p.num page_num, i.kind item_kind, i.original item_orig, i.corrected item_corr, d.name doc_name
                from exceptions e
                left join pages p on p.id=e.page
                left join items i on i.id=e.item_id
                left join documents d on d.id=e.doc
                where {' and '.join(clauses)}
                order by case e.severity when 'Critical' then 0 when 'Warning' then 1 else 2 end, e.doc, p.num, e.id
                limit 200""",
            *args,
        )
        excl_rows = db.rows(
            """select a.*, p.num page_num, i.original item_orig, i.corrected item_corr, i.kind item_kind, d.name doc_name
               from auto_exclusions a
               left join pages p on p.id=a.page
               left join items i on i.id=a.item_id
               left join documents d on d.id=a.doc
               order by a.reversed asc, a.doc desc, p.num asc, a.id desc limit 200"""
        )
        vg_rows = db.rows(
            """select v.*, p.num page_num, f.image_file, f.width, f.height, d.name doc_name
               from visual_groups v
               left join pages p on p.id=v.page
               left join figures f on f.id=v.canonical_figure_id
               left join documents d on d.id=v.doc
               order by case when v.visual_class in ('academic_illustration','instructional_diagram') then 0 when v.visual_class in ('text_image','unknown_visual') then 1 else 2 end, v.doc desc, p.num asc
               limit 100"""
        )
        counts = {
            "critical": db.one("select count(*) n from exceptions where status='Open' and severity='Critical'")["n"],
            "warning": db.one("select count(*) n from exceptions where status='Open' and severity='Warning'")["n"],
            "info": db.one("select count(*) n from exceptions where status='Open' and severity='Information'")["n"],
            "excluded_active": db.one("select count(*) n from auto_exclusions where reversed=0")["n"],
            "excluded_reversed": db.one("select count(*) n from auto_exclusions where reversed=1")["n"],
            "visual_groups": db.one("select count(*) n from visual_groups")["n"],
            "figures_raw": db.one("select count(*) n from figures")["n"],
        }
        result.update(
            exceptions=exc_rows,
            exclusions=excl_rows,
            visual_groups=vg_rows,
            att_counts=counts,
            att_filters={"severity": sev, "category": cat, "status": show_status, "doc": f_doc},
        )
    if view=="results":
        result.update(responses.context(db,params))
        result.update(reader.context(db,result,params))
        if result.get("selected") and result["selected"]["chapter"]:
            result["cid"]=result["selected"]["chapter"]
    if view=="ai":
        readiness = eligibility.compute_chapter_readiness(db, cid, persist=False) if cid else None
        compact_pkgs = (
            db.rows(
                "select id, task_id, checksum, token_estimate, image_count, image_bytes, created from evidence_packages where chapter=? order by task_id, id desc",
                cid,
            )
            if cid
            else []
        )
        result.update(
            generation_providers=generation.providers() if plan_queue.selected(db)=="codex" else [],
            chapter_readiness=readiness,
            compact_pkgs=compact_pkgs,
            **planner.context(db, cid),
            **ai_queue.context(db, cid),
        )
    if view == "acquire":
        result["auto"]=processing.preference(db,"automatic")=="1"
        result["assign_verified"]=processing.preference(db,"assign_verified","0")=="1"
        f_provider = params.get("provider", "")
        f_curr = params.get("curriculum", "")
        f_grade = int(params.get("grade") or 0) if str(params.get("grade", "")).isdigit() else 0
        f_subj = params.get("subject", "")
        f_medium = params.get("medium", "English")
        f_year = params.get("year", "")
        f_edition = params.get("edition", "")
        selected_cb = int(params.get("cb") or 0) if str(params.get("cb", "")).isdigit() else 0
        cat_books = _catalogue.query(
            db,
            provider=f_provider,
            curriculum=f_curr,
            grade=f_grade,
            subject=f_subj,
            medium=f_medium,
            year=f_year,
            edition=f_edition,
        )
        cache_rows = db.rows("select * from catalogue_cache order by id")
        cb_chapters = (
            db.rows(
                "select * from catalogue_chapters where catalogue_book=? order by is_prelims desc, chapter_num",
                selected_cb,
            )
            if selected_cb
            else []
        )
        dl_jobs = db.rows(
            """select j.*, b.title book_title from acquisition_jobs j
               left join books b on b.id=j.target_book
               order by j.id desc limit 40"""
        )
        result.update(
            providers=[{"key": p.key, "name": p.name, "url": p.catalogue_url} for p in _registry.list()],
            cache_rows=cache_rows,
            cat_books=cat_books,
            selected_cb=selected_cb,
            cb_book=db.get("catalogue_books", selected_cb) if selected_cb and db.rows("select id from catalogue_books where id=?", selected_cb) else None,
            cb_chapters=cb_chapters,
            dl_jobs=dl_jobs,
            dl_history=db.rows("select * from acquisition_jobs where state='Completed' order by id desc limit 25"),
            verified_sources=db.rows("select * from catalogue_chapters where status in ('Verified','Downloaded','Needs review','Unavailable') order by last_checked desc limit 30"),
            filters={
                "provider": f_provider,
                "curriculum": f_curr,
                "grade": f_grade,
                "subject": f_subj,
                "medium": f_medium,
                "year": f_year,
                "edition": f_edition,
            },
            tab=params.get("tab", "catalogue"),
            allowed_hosts=sorted(_registry.allowed_hosts()),
        )
    if view in ("inventory", "inspector") and docs:
        if not page:
            page = next((d["first"] for d in docs if d["id"] == doc), docs[0]["first"])
        p = db.get("pages", page)
        pages = db.rows(
            "select id,num,printed,image,state,layout_mode from pages where doc=? order by num",
            p["doc"],
        )
        page_items = db.rows("select * from inventory where page=? order by seq", page)
        unresolved = [r["id"] for r in page_items if r["status"] in ("Pending", "Uncertain")]
        result.update(
            p=p,
            processing=processing.status(db,p["doc"]),
            source_book=db.get("books",db.get("documents",p["doc"])["book"]),
            pages=pages,
            document=db.get("documents", p["doc"]),
            items=page_items,
            unresolved_ids=unresolved,
            sections=db.rows("select * from sections where chapter=?", p["chapter"]),
            raw_lines=db.rows("select * from raw_lines where page=? order by line_index", page),
            regions=db.rows("select * from layout_regions where page=? order by reading_order", page),
            figures=db.rows("select * from figures where page=? order by id", page),
            tables_struct=db.rows("select * from tables_structured where page=? order by id", page),
            oriented=db.rows("select * from oriented_lines where page=?",page),
            hf_candidates=db.rows("select * from header_footer_candidates where doc=? order by id", p["doc"]),
            boundaries=db.rows("""select * from chapter_boundaries where doc=? and (confirmed=1 or source!='document_fallback'
                or not exists(select 1 from chapter_boundaries where doc=? and source like 'Catalogue%')) order by start_page""",p["doc"],p["doc"]),
            containers=db.rows("select * from containers where doc=? order by start_page, id", p["doc"]),
            ocr_status=ocr.detect_ocr().to_dict(),
            history=db.rows(
                "select * from events where ref=? and action like 'Page%' order by id desc",
                (str(page)),
            ),
        )
    if cid and view in ("chapters", "queue", "review", "coverage", "exports"):
        if view=="queue":
            result["provider"]=plan_queue.selected(db)
        if view=="coverage":
            result["quality"]=ai_queue.quality(db,cid,pipeline.report(db,cid))
        tasks = pipeline.active(db, cid)
        t = next(
            (row for row in tasks if row["id"] == task), tasks[-1] if tasks else None
        )
        result.update(
            tasks=tasks,
            t=t,
            r=pipeline.report(db, cid),
            items=pipeline.eligible(db, cid),
            sections=db.rows("select * from sections where chapter=?", cid),
            pages=db.rows("select * from pages where chapter=? order by doc,num", cid),
            review_notes=db.rows("select evidence,created from events where action='Review note' and ref=? order by id desc",str(t["id"])) if t else [],
            versions=db.rows(
                "select * from drafts where task=? order by version desc", t["id"]
            )
            if t
            else [],
            archived=db.rows("select * from tasks where chapter=? and archived=1", cid),
        )
    if view == "exports":
        result["exports"] = db.rows("select * from exports order by id desc")
    if view == "settings":
        backup_dir = db.root / "database/backups"
        backups = (
            sorted(
                [{"name": f.name, "size": f.stat().st_size} for f in backup_dir.glob("*.sqlite3")],
                key=lambda x: x["name"],
                reverse=True,
            )[:10]
            if backup_dir.exists()
            else []
        )
        result.update(
            terms=db.rows("select * from terms order by en"),
            ocr_status=ocr.detect_ocr().to_dict(),
            schema_version=db.execute("pragma user_version").fetchone() or 0,
            backups=backups,
            proc_jobs=jobs.list_jobs(db, 20),
            book_jobs=db.rows(
                "select j.*, b.title book_title from book_jobs j left join books b on b.id=j.book_id order by j.id desc limit 20"
            ),
        )
    if view == "books":
        result["book_jobs"] = db.rows(
            "select j.*, b.title book_title from book_jobs j left join books b on b.id=j.book_id order by j.id desc limit 15"
        )
    return result


def _ensure_local_book_for_catalogue(db, cb: dict) -> int:
    existing = db.rows(
        "select id from books where reference=?",
        f"{cb['provider']}:{cb['book_code']}",
    )
    if existing:
        return existing[0]["id"]
    return db.add(
        "books",
        title=cb["title"],
        curriculum=cb["curriculum"],
        grade=cb["grade"],
        subject=cb["subject"],
        language="or" if cb["language"] == "or" else "en",
        year=cb["academic_year"],
        edition=cb["edition"],
        publisher=cb["publisher"],
        reference=f"{cb['provider']}:{cb['book_code']}",
        url=cb["official_url"],
        licence=cb["rights_note"],
        notes=f"Auto-registered from official {cb['provider'].upper()} catalogue.",
        alignment="Unverified",
    )


def mutate(db, op, f, filename, data, store=None, multi_files=None):
    cid = f.get("chapter", "")
    key = int(f.get("key") or 0)
    if op == "ui_mode":
        eligibility.set_ui_mode(db, f.get("mode", "SIMPLE"))
        return f.get("back") or "/"
    if op == "processing_mode":
        eligibility.set_global_processing_mode(db, f.get("mode", "AUTOMATIC"))
        return f.get("back") or "/settings"
    if op == "book_mode":
        mode_val = f.get("mode", "").upper().strip()
        require(mode_val == "" or mode_val in eligibility.PROCESSING_MODES, "Invalid processing mode.")
        db.update_row("books", key, processing_mode=mode_val)
        return f.get("back") or "/books"
    if op=="quality_settings":
        for name,low,high in (("reader_wpm",50,400),("sentence_limit",8,100)):
            value=int(f[name])
            require(low<=value<=high,f"Choose {low} to {high}.")
            eligibility.set_pref(db,name,str(value))
        return f"/results?call={int(f['call'])}#quality"
    if op == "prepare_chapter":
        target_cid = cid or f.get("cid", "")
        require(target_cid, "Select a chapter to prepare.")
        auto_prep.AutoPreparationService().prepare_chapter(db, target_cid)
        return f.get("back") or f"/?cid={target_cid}"
    if op == "prepare_book":
        jid = auto_prep.start_book_job(db, key)
        if store is not None:
            threading.Thread(
                target=auto_prep.run_book_job,
                args=(store, jid),
                daemon=True,
                name=f"vidya-book-{jid}",
            ).start()
        return f.get("back") or "/books"
    if op == "book_job_control":
        state = auto_prep.control_book_job(db, key, f.get("op", "pause"))
        if state == "Queued" and store is not None:
            threading.Thread(
                target=auto_prep.run_book_job,
                args=(store, key),
                daemon=True,
                name=f"vidya-book-{key}",
            ).start()
        return f.get("back") or "/books"
    if op == "excl_undo":
        auto_prep.undo_exclusion(db, key)
        return f.get("back") or "/attention#exclusions"
    if op == "excl_restore_all":
        auto_prep.restore_all_exclusions(db, key)
        return f.get("back") or "/attention#exclusions"
    if op == "item_reclassify":
        auto_prep.reclassify_item(db, key, f.get("kind", "paragraph"))
        return f.get("back") or "/attention"
    if op == "exc_action":
        sec_val = int(f["section"]) if f.get("section") else None
        auto_prep.resolve_exception(
            db,
            key,
            f.get("exc_op", "resolve"),
            note=f.get("note", ""),
            text=f.get("text"),
            section=sec_val,
        )
        return f.get("back") or "/attention"
    if op == "build_packages":
        require(cid, "Select a chapter.")
        packages.build_chapter_packages(db, cid)
        return f"/ai?cid={cid}#packets"
    if op == "book":
        inv.book(db, f)
        return "/books"
    if op == "align":
        link = int(f["linked"]) if f["linked"] else None
        require(
            link != key and f["alignment"] in inv.ALIGNMENTS,
            "Check the linked edition.",
        )
        db.event("Updated alignment", key, db.get("books", key))
        db.update_row("books", key, linked=link, alignment=f["alignment"])
        return "/books"
    if op in ("ai_setup","ai_prompt","ai_plan"):
        if op=="ai_setup":
            planner.save(db,f)
        elif op=="ai_prompt":
            require(f["mode"] in [*planner.MODES,"Textbook Master"] and f["body"].strip(),"Provide a valid teaching prompt.")
            db.add("prompt_versions",mode=f["mode"],body=f["body"])
        else:
            planner.prepare(db,cid,f["starts"])
        return f"/ai?cid={cid}"
    if op.startswith("ai_"):
        return ai_queue.action(db,store,op,f,data)
    if op=="automatic":
        db.execute("insert or replace into preferences values ('assign_verified',?)",("1" if f.get("assign_verified") else "0",))
        db.execute("insert or replace into preferences values ('automatic',?)",("1" if f.get("enabled") else "0",))
        return "/acquire"
    if op=="process":
        job=processing.control(db,key,f["mode"],int(f.get("dpi") or 130))
        if job:
            processing.worker.submit(processing.run,store,job)
        return f"/inspector?doc={key}"
    if op == "upload":
        doc = pdf_service.register(db, int(f["book"]), filename, data)
        return f"/books?process={doc}"
    if op == "extract":
        pdf_service.extract(db, key, int(f.get("dpi") or 130), intelligent=bool(f.get("intelligent")))
        return f"/inspector?page={key}"
    if op == "extract_smart":
        pdf_service.extract_intelligent(db, key, int(f.get("dpi") or 130))
        return f"/inspector?page={key}"
    if op == "analyze_doc":
        processing.analyze(db, key)
        first = db.one("select min(id) id from pages where doc=?", key)["id"]
        return f"/inspector?page={first}"
    if op == "hf_resolve":
        cand = db.get("header_footer_candidates", key)
        decision = f.get("decision", "dismiss")
        if decision == "exclude":
            for iid in json.loads(cand["item_ids"]):
                rows = db.rows("select * from inventory where id=?", iid)
                if rows and rows[0]["status"]=="Pending" and not rows[0]["reviewed"]:
                    db.invalidate(rows[0]["chapter"],[iid])
                    db.event("Excluded recurring hdr/ftr", iid, rows[0])
                    db.update_row(
                        "items",
                        iid,
                        status="Excluded",
                        header_footer_flag=1,
                        notes=f"Recurring {cand['position']}: {cand['pattern']}",
                    )
            db.update_row("header_footer_candidates", key, status="Approved")
        else:
            db.update_row("header_footer_candidates", key, status="Dismissed")
        page_ref = int(f.get("page") or 0)
        return f"/inspector?page={page_ref}" if page_ref else "/inspector"
    if op == "boundary_confirm":
        bnd = db.get("chapter_boundaries", key)
        doc_row = db.get("documents", bnd["doc"])
        slug = (f.get("chapter") or f"ch_{bnd['chapter_num']}_{bnd['id']}").strip().lower()
        slug = "".join(c if c.isalnum() or c == "_" else "_" for c in slug).strip("_")[:60]
        if not slug or not slug[0].isalpha():
            slug = f"ch_{bnd['chapter_num']}_{bnd['id']}"
        if not db.rows("select id from chapters where id=?", slug):
            inv.chapter(
                db,
                {
                    "chapter": slug,
                    "book": doc_row["book"],
                    "number": max(1, int(f.get("number") or bnd["chapter_num"] or 1)),
                    ("odia" if db.get("books",doc_row["book"])["language"]=="or" else "en"): f.get("title") or bnd["title"],
                },
            )
        inv.assign(db, bnd["doc"], int(f.get("first") or bnd["start_page"]), int(f.get("last") or bnd["end_page"]), slug)
        db.update_row("chapter_boundaries", key, confirmed=1)
        page_ref = int(f.get("page") or 0)
        return f"/inspector?page={page_ref}" if page_ref else f"/chapters?cid={slug}"
    if op == "crop_figure":
        bbox = [float(f["x0"]), float(f["top"]), float(f["x1"]), float(f["bottom"])]
        pdf_service.crop_manual_figure(db, key, bbox, f.get("caption", ""), f.get("figure_number", ""))
        return f"/inspector?page={key}"
    if op == "figure_update":
        fig = db.get("figures", key)
        status = f.get("verification_status", fig["verification_status"])
        require(status in layout.FIGURE_STATUSES, "Invalid figure status.")
        rights = f.get("rights_status", fig["rights_status"])
        db.update_row(
            "figures",
            key,
            figure_number=f.get("figure_number", "").strip(),
            caption=f.get("caption", "").strip(),
            verification_status=status,
            rights_status=rights,
            notes=f.get("notes", "").strip(),
        )
        return f"/inspector?page={fig['page']}"
    if op == "table_update":
        tbl = db.get("tables_structured", key)
        parsed = json.loads(f["rows_json"])
        require(isinstance(parsed, list) and parsed and all(isinstance(r, list) for r in parsed), "Provide valid JSON array of table rows.")
        col_n = max(len(r) for r in parsed)
        uncertain = len({len(r) for r in parsed}) > 1
        db.update_row(
            "tables_structured",
            key,
            rows_json=dump(parsed),
            row_count=len(parsed),
            col_count=col_n,
            uncertain_merges=int(uncertain),
        )
        if tbl["item_id"]:
            db.update_row("items", tbl["item_id"], corrected=layout.format_table_text(parsed))
        return f"/inspector?page={tbl['page']}"
    if op == "item_latex":
        item = db.get("inventory", key)
        db.update_row("items", key, latex=f.get("latex", "").strip(), kind="equation")
        db.event("Updated equation LaTeX", key)
        return f"/inventory?page={item['page']}#item-{key}"
    if op == "ocr_run":
        lang = f.get("lang", "eng").strip() or "eng"
        pdf_service.run_ocr_on_page(db, key, language=lang)
        return f"/inspector?page={key}"
    if op == "catalogue_refresh":
        provider = f.get("provider", "ncert")
        force = f.get("force") == "1"
        _catalogue.refresh(db, provider_key=provider, force=force)
        return f"/acquire?tab=catalogue&provider={provider}"
    if op == "catalogue_verify":
        _catalogue.verify_chapter_url(db, key)
        cb_id = db.get("catalogue_chapters", key)["catalogue_book"]
        return f"/acquire?tab=catalogue&cb={cb_id}"
    if op == "catalogue_queue":
        cb_id = int(f["cb"])
        cb = db.get("catalogue_books", cb_id)
        book_id = int(f["book"]) if f.get("book") else _ensure_local_book_for_catalogue(db, cb)
        if key:
            targets = [db.get("catalogue_chapters", key)]
        else:
            targets = db.rows(
                "select * from catalogue_chapters where catalogue_book=? and local_doc is null order by is_prelims desc, chapter_num",
                cb_id,
            )
        queued_ids = []
        for ch in targets:
            suffix = "ps" if ch["is_prelims"] else f"{ch['chapter_num']:02d}"
            label = f"{cb['book_code']}-{suffix}.pdf"
            jid = downloader.enqueue_download(
                db,
                url=ch["url"],
                target_book=book_id,
                label=label,
                catalogue_chapter=ch["id"],
                chapter_num=None if ch["is_prelims"] else ch["chapter_num"],
                allowed_hosts=_registry.allowed_hosts(),
            )
            if not ch["is_prelims"] and processing.preference(db, "automatic") == "1":
                db.execute("insert or ignore into auto_process values (?)", (jid,))
            queued_ids.append(jid)
        if store is not None:
            for jid in queued_ids:
                _start_download_async(store, jid)
        return "/acquire?tab=queue"
    if op == "url_acquire":
        book_id = int(f["book"])
        url = f["url"].strip()
        label = f.get("label", "").strip()
        ch_num = int(f["chapter_num"]) if f.get("chapter_num") else None
        jid = downloader.enqueue_download(
            db,
            url=url,
            target_book=book_id,
            label=label,
            chapter_num=ch_num,
            allowed_hosts=_registry.allowed_hosts(),
        )
        if ch_num and processing.preference(db,"automatic")=="1":
            db.execute("insert or ignore into auto_process values (?)",(jid,))
        if store is not None:
            _start_download_async(store, jid)
        return "/acquire?tab=queue"
    if op == "bulk_upload":
        book_id = int(f["book"])
        uploaded = multi_files or []
        require(uploaded, "Select one or more PDF files.")
        meta_raw = f.get("meta_json", "")
        overrides = json.loads(meta_raw) if meta_raw else {}
        entries = []
        for name, file_bytes in uploaded:
            ov = overrides.get(name, {})
            ch_num_val, _ = bulk_import.detect_chapter_number(name)
            entries.append(
                {
                    "filename": name,
                    "data": file_bytes,
                    "chapter_num": int(ov.get("chapter_num", ch_num_val if ch_num_val < 900 else 0)),
                    "title": ov.get("title", ""),
                    "create_chapter": bool(f.get("create_chapters")),
                }
            )
        bulk_import.register_bulk(db, book_id, entries)
        return "/books"
    if op == "job_pause":
        downloader.request_pause(key)
        db.update_row("acquisition_jobs", key, state="Paused")
        return "/acquire?tab=queue"
    if op == "job_cancel":
        downloader.request_cancel(key)
        db.update_row("acquisition_jobs", key, state="Cancelled")
        return "/acquire?tab=queue"
    if op == "job_retry":
        job = db.get("acquisition_jobs", key)
        require(job["state"] in ("Failed", "Paused", "Cancelled"), "Job cannot be retried in its current state.")
        db.update_row("acquisition_jobs", key, state="Queued", error="")
        if store is not None:
            _start_download_async(store, key)
        return "/acquire?tab=queue"
    if op == "backup_db":
        require(store is not None, "Store unavailable.")
        path = store.backup(reason="manual")
        db.event("Created SQLite backup", path.name)
        return "/settings"
    if op == "chapter":
        cid = inv.chapter(db, f)
    elif op == "assign":
        inv.assign(db, int(f["doc"]), int(f["first"]), int(f["last"]), cid or None)
    elif op == "section":
        require(f["name"].strip(), "Name the topic.")
        db.add("sections", chapter=cid, name=f["name"].strip())
        db.invalidate(cid)
        db.event("Created section", f["name"])
    elif op == "page":
        inv.review_page(db, key, f)
        return f"/inspector?page={key}"
    elif op in ("edit", "split", "merge", "up", "down", "add"):
        item = inv.correct(db, key, op, f)
        return f"/inventory?page={key}#item-{item}"
    elif op == "term":
        fields = {
            k: f[k]
            for k in (
                "en",
                "odia",
                "meaning",
                "subject",
                "grade",
                "reference",
                "status",
            )
        }
        if key:
            db.event("Revised term", key, db.get("terms", key))
            db.update_row("terms", key, **fields)
        else:
            db.add("terms", **fields)
            db.event("Added glossary term", fields["en"])
        return "/settings"
    elif op == "prepare":
        key = pipeline.prepare(
            db,
            cid,
            int(f.get("first") or 0),
            int(f.get("last") or 0),
            f.get("provider", ""),
            int(f.get("section") or 0),
            f.get("focus", ""),
        )
        return f"/queue?cid={cid}&task={key}"
    elif op == "review_note":
        t = db.get("tasks", key)
        note = f.get("note", "").strip()
        require(note and len(note)<=2000 and int(f.get("version",-1))==t["version"], "Check the note and refresh this revision.")
        db.event("Review note", key, {"version":t["version"], "note":note})
        return f"/review?cid={t['chapter']}&task={key}"
    elif op in ("prompt", "submitted", "accept", "academic", "translation", "archive"):
        t = db.get("tasks", key)
        cid = t["chapter"]
        require(not t["archived"], "This task is archived.")
        if op in ("prompt", "submitted"):
            require(
                not t["version"] and not t["stale"],
                "Prepare a new task to change accepted work.",
            )
            require(f["prompt"].strip(), "Prompt is empty.")
            db.event("Updated prompt", key, t["prompt"])
            db.update_row(
                "tasks",
                key,
                prompt=f["prompt"],
                status="Submitted" if op == "submitted" else "Prepared",
            )
            return f"/queue?cid={cid}&task={key}"
        if op == "accept":
            require(not (t["academic"] or t["translated"]) or f.get("replace"),"Confirm replacing the reviewed draft.")
            require(
                int(f["version"]) == t["version"],
                "Another draft was accepted. Refresh first.",
            )
            raw = data.decode("utf-8-sig") if data else f["response"]
            try:
                pipeline.accept(db, key, raw)
            except ValueError as exc:
                error = str(exc)[:1600]
                db.update_row(
                    "tasks", key, error=error, rejected=raw, status="Validation failed"
                )
                db.update_row("chapters", cid, approved=0)
                db.event("Response validation failed", key)
        else:
            require(int(f.get("version",-1))==t["version"], "Draft changed. Review the current revision first.")
            pipeline.review(db, key, op)
        return f"/review?cid={cid}&task={key}"
    elif op == "approve":
        require(f.get("confirm"), "Confirm academic and rights review.")
        pipeline.approve(db, cid)
        return f"/coverage?cid={cid}"
    elif op == "export":
        pipeline.export(db, cid, f["mode"])
        return f"/exports?cid={cid}"
    else:
        raise ValueError("Unknown operation.")
    return f"/chapters?cid={cid}"


def create_app(root=WORK):
    store = Store(root)
    sessions = plan_queue.Sessions(store,chat_auth.ChatGPTAuthService(store.root))
    with store.transaction(True) as db:
        plan_queue.recover(db)
        downloader.recover_interrupted_downloads(db)
        jobs.recover_interrupted_jobs(db)
        auto_prep.recover_interrupted_book_jobs(db)
        db.execute("update ai_units set state='Paused',error='Interrupted. Check usage before resuming.' where state in ('Running','Queued')")
        db.execute("update processing_jobs set state='Paused' where state='Queued' and task_type='layout_analysis'")
    from .factory.routes import install, lifespan
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    install(app, sessions, TEMPLATES, context)
    app.state.sessions=sessions
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
    app.mount("/static", StaticFiles(directory=ROOT / "app/static"), name="static")

    @app.middleware("http")
    async def local(request, call_next):
        headers = request.headers
        if request.method != "GET":
            if (
                headers.get("origin") != "http://" + headers.get("host", "")
                or headers.get("x-vidya") != "studio"
            ):
                return JSONResponse({"error": "Use the local Studio dashboard."}, 403)
            length = headers.get("content-length", "")
            if not length.isdigit() or int(length) > LIMIT:
                return JSONResponse(
                    {"error": "Request too large. Keep uploads below 120 MiB."}, 413
                )
        res = await call_next(request)
        res.headers.update(
            {
                "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; form-action 'self'",
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "no-store",
                "Cross-Origin-Resource-Policy": "same-origin",
                "Referrer-Policy": "no-referrer",
            }
        )
        return res

    @app.get("/processing/{doc}")
    def process_status(doc:int):
        with store.transaction() as db:
            return processing.status(db,doc)

    @app.get("/ai-packet/{key}")
    def ai_zip(key:int):
        with store.transaction() as db:
            return Response(ai_queue.package(db,key),media_type="application/zip",headers={"Content-Disposition":f'attachment; filename="unit-{key}.zip"'})

    @app.get("/ai-schema")
    def ai_schema():
        return Response(dump(ai_queue.SCHEMA),media_type="application/json",headers={"Content-Disposition":"attachment; filename=response_schema.json"})

    @app.get("/plan-image/{key}/{name}")
    def plan_image(key:int,name:str):
        with store.transaction() as db:
            return Response(plan_queue.preview_image(db,key,name),media_type="image/png")

    @app.get("/response/{aid}")
    def download_response(aid:int):
        with store.transaction() as db:
            if not db.rows("select id from responses where id=?",aid):
                return Response(status_code=404)
            raw=responses.body(db,aid)
            if not raw:
                return Response(status_code=404)
            return Response(raw,media_type="application/json",headers={"Content-Disposition":f'attachment; filename="private-attempt-{aid}.json"'})

    @app.get("/ai-state")
    def ai_state():
        with store.transaction() as db:
            return plan_queue.active(db)+db.rows("select id,state from ai_units where state in ('Queued','Running')")

    @app.get("/health")
    def health():
        return JSONResponse({"studio": STUDIO_VERSION, "schema_version": store.current_schema_version},
                            headers={"X-Vidya-Workspace": workspace_key(store.root)})

    @app.post("/action/{op}")
    async def action(op: str, request: Request):
        def run(fields, filename, data, multi_files):
            if op.startswith("plan_"):
                return sessions.action(op,fields)
            with store.transaction(True) as db:
                if op in ("local_check","local_recover"):
                    return plan_queue.local_check(db,int(fields["attempt"]),op=="local_recover")
                if op in ("ai_send","ai_smoke"):
                    require(plan_queue.selected(db)=="codex" and not plan_queue.active(db),"Select Codex CLI explicitly and finish other sessions first.")
                return mutate(db, op, fields, filename, data, store=store, multi_files=multi_files)

        try:
            max_f = 60 if op == "bulk_upload" else 1
            async with request.form(
                max_files=max_f, max_fields=120, max_part_size=25 * 1024 * 1024 if op == "bulk_upload" else 120 * 1024 * 1024
            ) as form:
                fields = {}
                multi_files = []
                filename = ""
                data = b""
                if op == "bulk_upload":
                    for k, v in form.multi_items():
                        if k == "files" and hasattr(v, "read"):
                            fb = await v.read()
                            if v.filename:
                                multi_files.append((Path(v.filename).name, fb))
                        elif not hasattr(v, "read"):
                            fields[k] = v
                else:
                    raw_fields = dict(form)
                    upload = raw_fields.pop("file", None)
                    fields = raw_fields
                    filename = upload.filename if upload else ""
                    data = await upload.read() if upload else b""
                    require(
                        op == "upload" or len(data) <= 10 * 1024 * 1024,
                        "Response exceeds 10 MiB.",
                    )
                redirect = await run_in_threadpool(run, fields, filename, data, multi_files)
            return {"url": redirect}
        except sqlite3.IntegrityError:
            return JSONResponse(
                {
                    "error": "Duplicate ID or invalid reference. Check chapter, edition and section."
                },
                422,
            )
        except (
            ValueError,
            KeyError,
            TypeError,
            OSError,
            OverflowError,
            AttributeError,
        ) as exc:
            return JSONResponse({"error": str(exc)[:800]}, 422)

    @app.get("/image/{page}")
    def image(page: int, thumb: bool = False):
        with store.transaction() as db:
            p = db.rows("select image from pages where id=?", page)
            if not p or not p[0]["image"]:
                return Response(status_code=404)
            return FileResponse(
                db.root
                / "page_images"
                / (p[0]["image"] + (".jpg" if thumb else ".png"))
            )

    @app.get("/figure/{fig_id}")
    def figure_image(fig_id: int):
        with store.transaction() as db:
            rows = db.rows("select image_file from figures where id=?", fig_id)
            if not rows or not rows[0]["image_file"]:
                return Response(status_code=404)
            path = db.root / "page_images/figures" / Path(rows[0]["image_file"]).name
            if not path.is_file():
                return Response(status_code=404)
            return FileResponse(path)

    @app.get("/table-image/{tbl_id}")
    def table_image(tbl_id: int):
        with store.transaction() as db:
            rows = db.rows("select image_file from tables_structured where id=?", tbl_id)
            if not rows or not rows[0]["image_file"]:
                return Response(status_code=404)
            path = db.root / "page_images/tables" / Path(rows[0]["image_file"]).name
            if not path.is_file():
                return Response(status_code=404)
            return FileResponse(path)

    @app.get("/ocr-status")
    def ocr_status_route():
        return ocr.detect_ocr().to_dict()

    @app.get("/quality")
    def quality_route():
        with store.transaction() as db:
            return pipeline.quality_dashboard(db)

    @app.get("/download-jobs")
    def download_jobs_route():
        with store.transaction() as db:
            return db.rows("select * from acquisition_jobs order by id desc limit 40")

    @app.get("/raw-lines/{page}")
    def raw_lines_route(page: int):
        with store.transaction() as db:
            return db.rows("select * from raw_lines where page=? order by line_index", page)

    @app.get("/readiness/{chapter_id}")
    def readiness_route(chapter_id: str):
        with store.transaction() as db:
            return eligibility.compute_chapter_readiness(db, chapter_id, persist=False)

    @app.get("/attention-state")
    def attention_state_route():
        with store.transaction() as db:
            return {
                "open": db.one("select count(*) n from exceptions where status='Open'")["n"],
                "critical": db.one("select count(*) n from exceptions where status='Open' and severity='Critical'")["n"],
                "warning": db.one("select count(*) n from exceptions where status='Open' and severity='Warning'")["n"],
                "excluded_active": db.one("select count(*) n from auto_exclusions where reversed=0")["n"],
            }

    @app.get("/book-jobs")
    def book_jobs_route():
        with store.transaction() as db:
            return db.rows("select * from book_jobs order by id desc limit 20")

    @app.get("/packages/{chapter_id}")
    def packages_route(chapter_id: str):
        with store.transaction() as db:
            return db.rows(
                "select id, chapter, task_id, checksum, token_estimate, image_count, image_bytes, created from evidence_packages where chapter=? order by task_id, id desc",
                chapter_id,
            )

    @app.get("/package/{key}")
    def package(key: int, images: bool = False):
        with store.transaction() as db:
            return Response(
                pipeline.package(db, key, images),
                status_code=200,
                media_type="application/zip",
                headers={
                    "Content-Disposition": f'attachment; filename="task-{key}.zip"'
                },
            )

    @app.get("/download/{key}")
    def download(key: int):
        with store.transaction() as db:
            filename = db.get("exports", key)["filename"]
            return FileResponse(db.root / "exports" / filename, filename=filename)

    @app.get("/history/{key}")
    def history(key: int):
        with store.transaction() as db:
            return db.get("drafts", key)

    @app.get("/archive/{key}")
    def archive(key: int):
        with store.transaction() as db:
            return db.rows("select * from drafts where task=? order by version", key)

    @app.get("/pending/{doc}")
    def pending(doc: int):
        with store.transaction() as db:
            return db.rows(
                "select id,num from pages where doc=? and image is null order by num",
                doc,
            )

    @app.get("/audit")
    def audit(before: int = 2147483647):
        with store.transaction() as db:
            return db.rows(
                "select * from events where id<? order by id desc limit 100", before
            )

    @app.get("/")
    @app.get("/{view}")
    def dashboard(
        request: Request,
        view: str = "home",
        cid: str = "",
        page: int = 0,
        task: int = 0,
        doc: int = 0,
    ):
        if view not in NAV:
            return Response(status_code=404)
        try:
            with store.transaction() as db:
                ctx = context(db, view, cid, page, task, doc, params={**request.query_params, "_last": request.cookies.get("studioChapter")})
                if view=="ai":
                    ctx.update(sessions.context(db,ctx["cid"]))
            return TEMPLATES.TemplateResponse(
                request=request, name="base.html", context=ctx
            )
        except ValueError:
            return HTMLResponse('Record not found. <a href="/">Dashboard</a>', 404)

    return app
