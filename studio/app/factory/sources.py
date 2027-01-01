import hashlib
import json

from .. import downloader, inventory
from ..database import require
from ..providers import SourceRegistry


def register(db, catalogue):
    from ..main import _ensure_local_book_for_catalogue

    cb = db.get("catalogue_books", catalogue)
    key = _ensure_local_book_for_catalogue(db, cb)
    book = db.get("books", key)
    require(
        all(book[k] == cb[k] for k in ("edition", "title", "grade", "subject"))
        and book["year"] == cb["academic_year"],
        "Edition mismatch. Register the revised source separately.",
    )
    for c in db.rows(
        "select * from catalogue_chapters where catalogue_book=? order by chapter_num",
        catalogue,
    ):
        cid = f"catalogue_{c['id']}"
        if db.rows(
            "select id from chapters where id=? or (book=? and number=? and ?=0)",
            cid,
            key,
            c["chapter_num"],
            c["is_prelims"],
        ):
            continue
        db.add(
            "chapters",
            id=cid,
            book=key,
            number=c["chapter_num"],
            en=c["title"] or "Check catalogue title",
            odia="",
        )
    return key


def documents(db, cid):
    return db.rows(
        "select distinct d.id,d.digest,d.pages,d.modified_flag from pages p join documents d on p.doc=d.id where p.chapter=? order by d.id",
        cid,
    )


def catalogue_row(db, cid):
    rows = db.rows(
        """select c.* from catalogue_chapters c join catalogue_books b on b.id=c.catalogue_book
        join books k on k.reference=b.provider||':'||b.book_code
        join chapters h on h.book=k.id and h.id='catalogue_'||c.id
        where h.id=? and k.edition=b.edition and k.year=b.academic_year""",
        cid,
    )
    return rows[0] if rows else None


def verify(root, doc):
    path = root / "sources" / (doc["digest"] + ".pdf")
    require(
        not doc["modified_flag"]
        and path.is_file()
        and path.resolve().parent == (root / "sources").resolve(),
        "Missing or changed PDF. Check Textbook Acquisition.",
    )
    with path.open("rb") as f:
        require(
            hashlib.file_digest(f, "sha256").hexdigest() == doc["digest"],
            "Source changed. Register as a new edition.",
        )


def acquire(store, w):
    cid = w["chapter"]
    snap = json.loads(w["snapshot"])
    with store.transaction() as db:
        docs = documents(db, cid)
        cat = catalogue_row(db, cid)
    if docs:
        for doc in docs:
            verify(store.root, doc)
        require(
            docs == snap["docs"]
            or (
                not snap["docs"]
                and cat
                and cat["local_doc"] == docs[0]["id"]
                and len(docs) == 1
            ),
            "Source scope changed. Re-plan.",
        )
        return
    require(
        not snap["docs"] and cat and cat["url"] == snap["url"],
        "Assign local pages in PDF Inspector or check the catalogue.",
    )
    if not cat["local_doc"]:
        registry = SourceRegistry()
        with store.transaction(True) as db:
            require(
                not db.rows(
                    "select id from acquisition_jobs where url=? and state='Running'",
                    cat["url"],
                ),
                "Download already running.",
            )
            key = downloader.enqueue_download(
                db,
                cat["url"],
                w["book"],
                cat["title"],
                cat["id"],
                cat["chapter_num"],
                registry.allowed_hosts(),
            )
        result = downloader.DownloadService(registry).run_job(store, key)
        if result["state"] != "Completed":
            raise ConnectionError("Download incomplete. Inspect acquisition history.")
    with store.transaction() as db:
        cat = catalogue_row(db, cid)
        doc = db.get("documents", cat["local_doc"])
    verify(store.root, doc)
    with store.transaction(True) as db:
        require(
            doc["book"] == w["book"]
            and cat["sha256"] == doc["digest"]
            and not db.rows(
                "select id from pages where doc=? and (chapter is not null or reviewed=1)",
                doc["id"],
            ),
            "Confirm chapter boundaries in Inspector.",
        )
        inventory.assign(db, doc["id"], 1, doc["pages"], cid)
