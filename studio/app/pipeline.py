import io
import json
import zipfile
from collections import Counter
from typing import Protocol

from . import eligibility
from .database import ROOT, dump, require
from .inventory import ordered
from .models import MAX_BYTES, TYPES, validate_response


class TaskAdapter(Protocol):
    def submit(self, package: bytes) -> str: ...


def active(db, cid):
    return db.rows(
        "select * from tasks where chapter=? and archived=0 order by id", cid
    )


def latest(db, task):
    if not task["version"]:
        return []
    row = db.one(
        "select response from drafts where task=? and version=?",
        task["id"],
        task["version"],
    )
    return json.loads(row["response"])["blocks"]


def eligible(db, cid, mode=None):
    active_mode = (mode or eligibility.effective_mode(db, chapter_id=cid)).upper()
    return [r for r in ordered(db, cid) if not eligibility.is_excluded(r, active_mode)]


def prepare(db, cid, first, last, provider="", section=None, focus=""):
    c = db.get("chapters", cid)
    book = db.get("books", c["book"])
    active_mode = eligibility.effective_mode(db, book_id=c["book"])
    inventory = eligible(db, cid, mode=active_mode)
    ids = [r["id"] for r in inventory]
    if section:
        matches = [r["id"] for r in inventory if r["section"] == section]
        require(matches, "Assign eligible items to this section first.")
        first, last = matches[0], matches[-1]
    require(
        first in ids and last in ids and ids.index(first) <= ids.index(last),
        "Choose a valid first and last item.",
    )
    start, end = ids.index(first), ids.index(last) + 1
    selected = inventory[start:end]
    crit_ids, _, _, _ = eligibility.open_exception_sets(db, chapter_id=cid)
    require(
        all(
            eligibility.is_item_eligible_for_draft(
                r, active_mode, crit_ids, has_page_image=bool(r.get("image"))
            )
            for r in selected
        ),
        "Review or auto-prepare the selected pages and items first."
        if active_mode != "MANUAL"
        else "Review the selected pages and items first.",
    )
    require(
        not section or all(r["section"] == section for r in selected),
        "This topic is not contiguous. Use a smaller range.",
    )
    sources = ids[start:end]
    for existing in active(db, cid):
        old = json.loads(existing["sources"])
        if old == sources and not existing["stale"]:
            return existing["id"]
        require(
            not set(old).intersection(sources),
            "Overlapping task. Edit the existing response or archive its task first.",
        )
    key = db.add("tasks", chapter=cid, sources=dump(sources), provider=provider)
    snapshot = [
        {
            "sourceId": r["id"],
            "order": start + i,
            "pdf": r["doc"],
            "page": r["num"],
            "printed": r["printed"],
            "relative": r["relative"],
            "type": r["kind"],
            "text": r["corrected"] or r["original"],
            "evidence": r["original"],
            "revision": r["revision"],
            "image": r["image"] + ".png",
            "box": r["box"],
            "notes": r["notes"],
            "linked": r["linked"],
            "section": r["section"],
        }
        for i, r in enumerate(selected, 1)
    ]
    manifest = {
        "taskId": key,
        "chapterId": cid,
        "chapter": c,
        "textbook": book["title"],
        "edition": book["edition"],
        "curriculum": book["curriculum"],
        "grade": book["grade"],
        "subject": book["subject"],
        "language": book["language"],
        "sourceIds": sources,
        "provider": provider,
        "previousContext": [
            r["corrected"] or r["original"]
            for r in inventory[max(0, start - 3) : start]
        ],
        "glossary": db.rows(
            "select * from terms where subject=? and grade=?",
            book["subject"],
            book["grade"],
        ),
    }
    templates = ROOT / "prompts"
    parts = ["master", book["subject"].lower().replace(" ", "_")]
    require(
        focus in ("", "translation", "verification", "repair"), "Unknown task focus."
    )
    if focus:
        parts.append(focus)
    prompt = "\n\n".join(
        (templates / (part + ".txt")).read_text(encoding="utf8")
        for part in parts
        if part
        in (
            "master",
            "science",
            "mathematics",
            "social_science",
            "english",
            "odia",
            "computer_science",
            "translation",
            "verification",
            "repair",
        )
    )
    prompt += "\nAllowed teaching types: " + ", ".join(TYPES)
    prompt += "\nTask manifest\n" + dump(manifest) + "\nSource items\n" + dump(snapshot)
    db.update_row(
        "tasks",
        key,
        prompt=prompt,
        snapshot=dump(snapshot),
        manifest=dump(manifest),
        status="Prepared",
    )
    db.event("Prepared task", key)
    return key


def package(db, key, images):
    task = db.get("tasks", key)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for filename, field in [
            ("generation_prompt.txt", "prompt"),
            ("source_items.json", "snapshot"),
            ("task_manifest.json", "manifest"),
        ]:
            z.writestr(filename, task[field])
        if images:
            for name in sorted({r["image"] for r in json.loads(task["snapshot"])}):
                z.write(db.root / "page_images" / name, name)
    return out.getvalue()


def accept(db, key, raw):
    t = db.get("tasks", key)
    require(
        not t["archived"] and not t["stale"],
        "Archive the stale task and prepare the corrected source range.",
    )
    response = validate_response(raw, t)
    existing = {b["id"]: b for b in latest(db, t)}
    new_ids = {b["id"] for b in response["blocks"]}
    require(
        existing.keys() <= new_ids,
        "Keep existing stable block IDs when revising. Archive the task for a full replacement.",
    )
    others = {
        b["id"]
        for task in active(db, t["chapter"])
        if task["id"] != key
        for b in latest(db, task)
    }
    require(
        not any(b["id"] in others for b in response["blocks"]),
        "A block ID already belongs to another task.",
    )
    version = t["version"] + 1
    db.add(
        "drafts",
        task=key,
        version=version,
        response=dump(response),
        snapshot=t["snapshot"],
        prompt=t["prompt"],
        manifest=t["manifest"],
    )
    db.update_row(
        "tasks",
        key,
        version=version,
        status="Response received",
        academic=0,
        translated=0,
        error="",
        rejected=None,
    )
    db.update_row("chapters", t["chapter"], approved=0)
    db.event(f"Accepted draft v{version}", key)


def review(db, key, action):
    t = db.get("tasks", key)
    require(not t["archived"], "Task already archived.")
    if action == "archive":
        db.update_row("tasks", key, archived=1)
    else:
        require(
            t["version"] and not t["stale"] and not t["error"],
            "Resolve source and response issues first.",
        )
        academic = t["academic"] or action == "academic"
        translated = t["translated"] or action == "translation"
        if translated:
            require(
                all(len(b["content"]) == 2 for b in latest(db, t)),
                "Provide both languages for every block.",
            )
        db.update_row(
            "tasks",
            key,
            academic=int(academic),
            translated=int(translated),
            status="Approved" if academic and translated else "Reviewed",
        )
    db.update_row("chapters", t["chapter"], approved=0)
    db.event(f"Task {action} · v{t['version']}", key)


def report(db, cid):
    chapter = db.get("chapters", cid)
    rows = ordered(db, cid)
    sources = [r for r in rows if r["status"] not in ("Excluded", "Decorative")]
    positions = {r["id"]: i for i, r in enumerate(sources)}
    pages = db.rows("select num,reviewed,state,image from pages where chapter=?", cid)
    tasks = active(db, cid)
    tasks.sort(key=lambda t: positions.get(json.loads(t["sources"])[0], len(rows)))
    counts = Counter()
    blocks, disorder, orphan = [], [], []
    previous = -1
    academic = translated = stale = 0
    for t in tasks:
        stale += bool(t["stale"] or t["error"] or not t["version"])
        revisions = {s["sourceId"]: s["revision"] for s in json.loads(t["snapshot"])}
        for b in latest(db, t):
            academic += not t["academic"]
            translated += not t["translated"]
            for sid in b["sourceIds"]:
                if sid not in positions:
                    orphan.append(sid)
                    continue
                if positions[sid] < previous:
                    disorder.append(sid)
                previous = positions[sid]
                counts[sid] += 1
            b["sourceRevision"] = (
                t["version"]
                - 1
                + max(revisions[sid] for sid in b["sourceIds"])
            )
            b["translationStatus"] = (
                ("approved" if t["translated"] else "review_required")
                if len(b["content"]) == 2
                else "missing"
            )
            b["order"] = len(blocks) + 1
            blocks.append(b)
    missing = [r for r in sources if r["id"] not in counts]
    unresolved = [r for r in sources if r["status"] != "Reviewed"]
    unreviewed = sum(not p["reviewed"] for p in pages)
    extraction = sum(p["state"] != "Text available" for p in pages)
    duplicates = {sid: n for sid, n in counts.items() if n > 1}
    structural = bool(sources) and not (missing or orphan or disorder)
    ready = bool(
        structural
        and not (unresolved or unreviewed or stale or academic or translated)
        and chapter["en"]
        and chapter["odia"]
    )
    readiness = eligibility.compute_chapter_readiness(db, cid, persist=False)
    return {
        "total": len(rows),
        "eligible": len(sources),
        "covered": len(counts),
        "missing": missing,
        "unresolved": unresolved,
        "unreviewed": unreviewed,
        "extraction": extraction,
        "pages": len(pages),
        "duplicates": duplicates,
        "disorder": disorder,
        "orphan": orphan,
        "academic": academic,
        "translated": translated,
        "stale": stale,
        "blocks": blocks,
        "structural": structural,
        "percent": round(100 * len(counts) / len(sources), 2) if sources else 0,
        "ready": ready,
        "approved": bool(ready and chapter["approved"]),
        "readiness": readiness,
    }


def approve(db, cid):
    require(
        report(db, cid)["ready"],
        "Resolve coverage, titles, page, academic and translation reviews first.",
    )
    db.update_row("chapters", cid, approved=1)
    db.event(
        "Teacher approved chapter and rights",
        cid,
        [(t["id"], t["version"]) for t in active(db, cid)],
    )


def encode(payload):
    data = dump(payload).encode("utf8")
    require(
        len(data) <= MAX_BYTES,
        f"{len(data):,} UTF-8 bytes exceeds 2,097,152. Split at a section boundary into distinct chapter IDs. No content was truncated.",
    )
    return data


def export(db, cid, mode):
    c = db.get("chapters", cid)
    b = db.get("books", c["book"])
    r = report(db, cid)
    require(mode in ("draft", "approved"), "Choose draft or approved.")
    require(mode == "draft" or r["approved"], "Explicit teacher approval required.")
    require(
        r["blocks"] and not (r["orphan"] or r["disorder"]),
        "Check generated blocks and source order.",
    )
    require(
        not any(t["stale"] and t["version"] for t in active(db, cid)),
        "Resolve stale source mappings before export.",
    )
    title = {k: v for k, v in [("en", c["en"]), ("or", c["odia"])] if v}
    revision = c["revision"] + 1
    # A killed exporter may have left a file before SQLite could commit.
    # Preserve it for inspection and allocate a fresh revision.
    while any((db.root / "exports" / f"{cid}-r{revision}-{kind}.json").exists() for kind in ("draft","approved")):
        revision += 1
    payload = {
        "schemaVersion": 1,
        "id": cid,
        "revision": revision,
        "title": title,
        "grade": b["grade"],
        "subject": b["subject"],
        "book": b["title"],
        "curricula": [b["curriculum"]],
        "blocks": [
            {k: v for k, v in block.items() if k != "sourceIds"}
            for block in r["blocks"]
        ],
    }
    validate_export(payload,mode=="approved")
    data = encode(payload)
    filename = f"{cid}-r{revision}-{mode}.json"
    with (db.root / "exports" / filename).open("xb") as out:
        out.write(data)
    db.update_row("chapters", cid, revision=revision)
    key = db.add(
        "exports",
        chapter=cid,
        revision=revision,
        mode=mode,
        filename=filename,
        bytes=len(data),
    )
    db.event("Exported " + mode, filename)
    return key


def quality_dashboard(db):
    """Separate honest preparation metrics across extraction, inventory, generation, review, and Android readiness."""
    total_pages = db.one("select count(*) n from pages")["n"]
    extracted_pages = db.one("select count(*) n from pages where image is not null")["n"]
    ocr_pages = db.one("select count(*) n from pages where state='OCR REQUIRED'")["n"]
    manual_pages = db.one("select count(*) n from pages where state='MANUAL REVIEW REQUIRED'")["n"]
    raw_lines_count = db.one("select count(*) n from raw_lines")["n"]
    paragraphs = db.one("select count(*) n from inventory where kind='paragraph'")["n"]
    activities = db.one("select count(*) n from inventory where kind in ('activity','experiment')")["n"]
    examples = db.one("select count(*) n from inventory where kind in ('example','numerical example')")["n"]
    figures_count = db.one("select count(*) n from figures")["n"]
    if not figures_count:
        figures_count = db.one("select count(*) n from inventory where kind='figure'")["n"]
    tables_count = db.one("select count(*) n from tables_structured")["n"]
    if not tables_count:
        tables_count = db.one("select count(*) n from inventory where kind='table'")["n"]
    equations = db.one("select count(*) n from inventory where kind='equation'")["n"]
    unassigned_items = db.one("select count(*) n from inventory where chapter is null")["n"]
    unresolved_layout = db.one(
        "select count(*) n from header_footer_candidates where status='Proposed'"
    )["n"] + db.one("select count(*) n from figures where verification_status='Figure detected'")["n"]
    reviewed_items = db.one("select count(*) n from inventory where status='Reviewed'")["n"]
    total_items = db.one("select count(*) n from inventory")["n"]
    active_chapters = db.rows("select id from chapters")
    chapter_reports = [report(db, ch["id"]) for ch in active_chapters]
    total_blocks = sum(len(r["blocks"]) for r in chapter_reports)
    academic_pending = sum(r["academic"] for r in chapter_reports)
    translation_pending = sum(r["translated"] for r in chapter_reports)
    android_ready_figs = db.one(
        "select count(*) n from figures where verification_status='Asset prepared'"
    )["n"]
    return {
        "total_pages": total_pages,
        "extracted_pages": extracted_pages,
        "ocr_pages": ocr_pages,
        "manual_pages": manual_pages,
        "raw_lines": raw_lines_count,
        "paragraphs": paragraphs,
        "activities": activities,
        "examples": examples,
        "figures": figures_count,
        "tables": tables_count,
        "equations": equations,
        "unassigned_items": unassigned_items,
        "unresolved_layout": unresolved_layout,
        "stages": {
            "extraction": f"{extracted_pages} / {total_pages} pages",
            "inventory": f"{reviewed_items} / {total_items} items reviewed",
            "generation": f"{total_blocks} blocks across {len(active_chapters)} chapters",
            "academic_review": f"{academic_pending} blocks pending" if total_blocks else "No drafts yet",
            "translation_review": f"{translation_pending} blocks pending" if total_blocks else "No drafts yet",
            "android_rendering": f"{android_ready_figs} / {figures_count} figures prepared" if figures_count else "Text-ready (no figures)",
        },
    }

def validate_export(payload,bilingual):
    """Final Android boundary. Check migrated data too, independently of input screens."""
    import re
    cid=payload["id"]
    require(re.fullmatch("[a-z][a-z0-9_]*",cid) and cid not in ("resume","mixtures","factors_multiples"),"Reserved or malformed Android chapter ID.")
    require(payload["schemaVersion"]==1 and 1<=payload["revision"]<=2147483647 and 1<=payload["grade"]<=12,"Check version, revision and grade.")
    require(payload["title"] and all(k in ("en","or") and v.strip() for k,v in payload["title"].items()),"Invalid title.")
    require(payload["curricula"] and all(x.strip() for x in [*payload["curricula"],payload["book"],payload["subject"]]),"Incomplete Android metadata.")
    copies=[]
    for index,b in enumerate(payload["blocks"],1):
        require(b["order"]==index and 1<=b["sourceRevision"]<=2147483647 and b["translationStatus"] in ("approved","review_required","missing"),"Invalid block order or revision.")
        if bilingual:
            require(len(payload["title"])==len(b["content"])==2 and b["translationStatus"]=="approved","Check bilingual approval.")
        copies.append({**{k:v for k,v in b.items() if k not in ("order","sourceRevision","translationStatus")},"sourceIds":[index]})
    validate_response(dump({"taskId":1,"chapterId":cid,"blocks":copies}),
                      {"id":1,"chapter":cid,"sources":dump(list(range(1,len(copies)+1)))})
