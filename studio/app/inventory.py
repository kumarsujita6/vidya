import re

from .database import require

KINDS = [
    "heading",
    "subheading",
    "paragraph",
    "definition",
    "example",
    "activity",
    "experiment",
    "observation",
    "conclusion",
    "figure",
    "figure caption",
    "table",
    "information box",
    "footnote",
    "equation",
    "numerical example",
    "in-text question",
    "exercise question",
    "summary",
    "unknown",
    "other",
]
STATES = ["Pending", "Reviewed", "Uncertain", "Decorative", "Excluded"]
ALIGNMENTS = [
    "Unverified",
    "Aligned",
    "Partially aligned",
    "Different editions",
    "Independent content",
]
SUBJECTS = [
    "Science",
    "Mathematics",
    "Social Science",
    "English",
    "Odia",
    "Computer Science",
]


def book(db, f):
    fields = {
        k: f.get(k, "").strip()
        for k in [
            "title",
            "curriculum",
            "subject",
            "language",
            "year",
            "edition",
            "publisher",
            "reference",
            "url",
            "licence",
            "notes",
        ]
    }
    require(
        fields["title"]
        and fields["curriculum"]
        and fields["subject"]
        and fields["language"] in ("en", "or")
        and 6 <= int(f["grade"]) <= 10,
        "Check book details.",
    )
    key = db.add("books", **fields, grade=int(f["grade"]), alignment="Unverified")
    db.event("Registered textbook", fields["title"])
    return key


def chapter(db, f):
    cid = f["chapter"]
    require(
        re.fullmatch("[a-z][a-z0-9_]{0,79}", cid)
        and cid not in ("resume", "mixtures", "factors_multiples")
        and not re.fullmatch("con|prn|aux|nul|com[1-9]|lpt[1-9]", cid),
        "Choose a unique lowercase chapter ID starting with a letter. Use digits and underscores only.",
    )
    fields = {
        "en": f.get("en", "").strip(),
        "odia": f.get("odia", "").strip(),
        "number": int(f["number"]),
    }
    require(
        (fields["en"] or fields["odia"]) and fields["number"] > 0,
        "Supply a title and positive chapter number.",
    )
    if f.get("rename"):
        db.event("Updated chapter", cid, db.get("chapters", cid))
        db.update_row("chapters", cid, **fields)
        db.invalidate(cid)
    else:
        db.add("chapters", id=cid, book=f["book"], **fields)
        db.event("Created chapter", cid)
    return cid


def assign(db, doc, first, last, cid):
    source = db.get("documents", doc)
    require(1 <= first <= last <= source["pages"], "Check the inclusive page range.")
    if cid:
        require(
            db.get("chapters", cid)["book"] == source["book"],
            "Choose a chapter of this textbook.",
        )
    affected = {cid}
    for p in db.rows(
        "select * from pages where doc=? and num between ? and ?", doc, first, last
    ):
        if p["chapter"] == cid:
            continue
        affected.add(p["chapter"])
        db.event("Reassigned page", p["id"], p)
        db.update_row("pages", p["id"], chapter=cid, relative=None, reviewed=0)
        db.execute("update items set section=null where page=?", (p["id"],))
    for chapter_id in affected - {None}:
        db.invalidate(chapter_id)
        for n, p in enumerate(
            db.rows(
                "select id from pages where chapter=? order by doc,num", chapter_id
            ),
            1,
        ):
            db.update_row("pages", p["id"], relative=n)


def ordered(db, cid):
    return db.rows("select * from inventory where chapter=? order by doc,num,seq", cid)


def correct(db, page, op, f):
    p = db.get("pages", page)
    require(p["image"], "Extract this page first.")
    rows = db.rows("select * from inventory where page=? order by seq", page)
    keys = [r["id"] for r in rows]
    changed = []
    if op == "add":
        text = f["text"].strip()
        require(text, "Enter missing source text or a diagram description.")
        changed.append(
            db.add(
                "items",
                page=page,
                seq=len(rows) + 1,
                kind="other",
                original="",
                corrected=text,
                image=p["image"],
                confidence="Manual",
            )
        )
    else:
        key = int(f["item"])
        require(key in keys, "Refresh this page before editing.")
        pos = keys.index(key)
        item = rows[pos]
        require(
            int(f.get("revision", item["revision"])) == item["revision"],
            "Stale edit. Refresh the page.",
        )
        changed.append(key)
        db.event("Before " + op, key, item)
        fields = {"revision": item["revision"] + 1, "status": "Pending"}
        text = f.get("text", item["corrected"] or item["original"]).strip()
        if op == "edit":
            status = f["status"]
            require(
                f["kind"] in KINDS and status in STATES, "Check type and review status."
            )
            require(
                status not in ("Decorative", "Excluded") or f["notes"].strip(),
                "Record an exclusion reason.",
            )
            require(text or status != "Reviewed", "Enter the corrected text.")
            section = int(f["section"]) if f.get("section") else None
            if section:
                require(
                    db.get("sections", section)["chapter"] == p["chapter"],
                    "Wrong section.",
                )
            linked = int(f["linked"]) if f.get("linked") else None
            if linked:
                other = db.get("inventory", linked)
                require(
                    other["book"] == item["book"] and linked != key,
                    "Choose another item in this book.",
                )
                require(
                    f["kind"] != "figure caption" or other["kind"] == "figure",
                    "Link a caption to a figure.",
                )
            fields.update(
                kind=f["kind"],
                corrected=text,
                notes=f["notes"],
                status=status,
                section=section,
                linked=linked,
            )
        elif op == "split":
            cut = int(f["cut"])
            require(
                0 < cut < len(text) and text[:cut].strip() and text[cut:].strip(),
                "Split inside the text.",
            )
            fields["corrected"] = text[:cut].strip()
            child = db.add(
                "items",
                page=page,
                seq=0,
                kind=item["kind"],
                original=item["original"],
                corrected=text[cut:].strip(),
                box=item["box"],
                font=item["font"],
                image=item["image"],
                confidence=item["confidence"],
                section=item["section"],
            )
            keys.insert(pos + 1, child)
        elif op == "merge":
            require(pos + 1 < len(rows), "Select an item with a following neighbour.")
            other = rows[pos + 1]
            db.event("Merged into #" + str(key), other["id"], other)
            fields["corrected"] = (
                text + "\n" + (other["corrected"] or other["original"])
            )
            db.update_row("items", other["id"], merged=key)
            changed.append(keys.pop(pos + 1))
        elif op in ("up", "down"):
            dest = pos + (1 if op == "down" else -1)
            require(0 <= dest < len(keys), "Already at the page boundary.")
            changed.append(keys[dest])
            keys[pos], keys[dest] = keys[dest], keys[pos]
        else:
            raise ValueError("Unknown item operation.")
        db.update_row("items", key, **fields)
        # Keep dual-track machine status honest when a teacher saves an explicit decision.
        if op == "edit":
            human_st = fields.get("status", "Pending")
            if human_st == "Reviewed":
                db.update_row("items", key, machine_status="AutoPrepared", machine_confidence="Human")
            elif human_st in ("Decorative", "Excluded"):
                db.update_row("items", key, machine_status="AutoExcluded", machine_confidence="Human")
        for n, k in enumerate(keys, 1):
            db.update_row("items", k, seq=n)
    db.event("Inventory · " + op, changed[0])
    db.update_row("pages", page, reviewed=0)
    db.invalidate(p["chapter"], changed)
    return changed[0]


def review_page(db, key, f):
    page = db.get("pages", key)
    approved = bool(f.get("reviewed"))
    if approved:
        require(
            page["image"] and page["chapter"], "Extract and assign this page first."
        )
        require(
            db.rows("select id from inventory where page=?", key),
            "Add the missing items before review.",
        )
        require(
            not db.rows(
                "select id from inventory where page=? and status in ('Uncertain','Pending')",
                key,
            ),
            "Review all inventory items or record exclusion reasons first.",
        )
    text = f.get("corrected", page["corrected"] or page["raw"])
    relative = int(f["relative"]) if f.get("relative") else page["relative"]
    printed = f.get("printed", page["printed"])
    if (text, printed, relative) != (
        page["corrected"] or page["raw"],
        page["printed"],
        page["relative"],
    ):
        db.invalidate(page["chapter"])
    db.event("Page review", key, page)
    db.update_row(
        "pages",
        key,
        corrected=text,
        reviewed=int(approved),
        printed=printed,
        relative=relative,
    )
    if page["chapter"] and not approved:
        db.update_row("chapters", page["chapter"], approved=0)
