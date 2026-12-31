import json
import sqlite3

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import inventory as inv
from . import pdf_service, pipeline
from .database import ROOT, WORK, Store, dump, require

NAV = {
    "home": "Dashboard",
    "books": "Textbooks",
    "chapters": "Chapters",
    "inspector": "PDF Inspector",
    "inventory": "Content Inventory",
    "queue": "Generation Queue",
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
    loads=json.loads,
    dump=dump,
)
LIMIT = 120 * 1024 * 1024


def context(db, view, cid, page, task, doc):
    books = db.rows("select * from books order by id desc")
    chapters = db.rows(
        "select c.*,b.title,b.grade,b.subject,b.curriculum from chapters c join books b on b.id=c.book order by c.rowid desc"
    )
    docs = db.rows("""select d.*,b.title,count(p.image) done,min(case when image is null then p.id end) pending,
                      min(p.id) first from documents d join books b on d.book=b.id join pages p on p.doc=d.id
                      group by d.id order by d.id desc""")
    if not cid and chapters:
        cid = chapters[0]["id"]
    chapter = db.get("chapters", cid) if cid else None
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
    }
    if view == "home":
        reports = [pipeline.report(db, c["id"]) for c in chapters]
        result.update(
            reports=reports,
            events=db.rows(
                "select action,ref,created from events order by id desc limit 7"
            ),
            stats=[
                ("Textbooks", len(books), "books"),
                ("Chapters", len(chapters), "chapters"),
                ("Processed pages", sum(d["done"] for d in docs), "inspector"),
                (
                    "Pending items",
                    db.one(
                        "select count(*) n from inventory where status in ('Pending','Uncertain')"
                    )["n"],
                    "inventory",
                ),
                (
                    "Draft chapters",
                    sum(bool(r["blocks"]) and not r["approved"] for r in reports),
                    "review",
                ),
                ("Approved", sum(r["approved"] for r in reports), "coverage"),
                (
                    "Exported",
                    db.one("select count(distinct chapter) n from exports")["n"],
                    "exports",
                ),
            ],
        )
    if view in ("inventory", "inspector") and docs:
        if not page:
            page = next((d["first"] for d in docs if d["id"] == doc), docs[0]["first"])
        p = db.get("pages", page)
        pages = db.rows(
            "select id,num,printed,image,state from pages where doc=? order by num",
            p["doc"],
        )
        result.update(
            p=p,
            pages=pages,
            document=db.get("documents", p["doc"]),
            items=db.rows("select * from inventory where page=? order by seq", page),
            sections=db.rows("select * from sections where chapter=?", p["chapter"]),
            history=db.rows(
                "select * from events where ref=? and action like 'Page%' order by id desc",
                (str(page)),
            ),
        )
    if cid and view in ("chapters", "queue", "review", "coverage", "exports"):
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
        result["terms"] = db.rows("select * from terms order by en")
    return result


def mutate(db, op, f, filename, data):
    cid = f.get("chapter", "")
    key = int(f.get("key") or 0)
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
    if op == "upload":
        doc = pdf_service.register(db, int(f["book"]), filename, data)
        return f"/books?process={doc}"
    if op == "extract":
        pdf_service.extract(db, key, int(f.get("dpi") or 130))
        return f"/inspector?page={key}"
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
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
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
                    {"error": "Request too large. Use a PDF below 120 MiB."}, 413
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

    @app.get("/health")
    def health():
        return {"studio": "0.3.0"}

    @app.post("/action/{op}")
    async def action(op: str, request: Request):
        def run(fields, filename, data):
            with store.transaction(True) as db:
                return mutate(db, op, fields, filename, data)

        try:
            async with request.form(
                max_files=1, max_fields=50, max_part_size=10 * 1024 * 1024
            ) as form:
                fields = dict(form)
                upload = fields.pop("file", None)
                filename = upload.filename if upload else ""
                data = await upload.read() if upload else b""
                require(
                    op == "upload" or len(data) <= 10 * 1024 * 1024,
                    "Response exceeds 10 MiB.",
                )
                redirect = await run_in_threadpool(run, fields, filename, data)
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

    @app.get("/package/{key}")
    def package(key: int, images: bool = False):
        with store.transaction() as db:
            return Response(
                pipeline.package(db, key, images),
                200,
                "application/zip",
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
                ctx = context(db, view, cid, page, task, doc)
            return TEMPLATES.TemplateResponse(
                request=request, name="base.html", context=ctx
            )
        except ValueError:
            return HTMLResponse('Record not found. <a href="/">Dashboard</a>', 404)

    return app
