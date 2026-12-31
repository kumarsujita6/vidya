import hashlib
import json
import re
from threading import Lock
from typing import Protocol
from uuid import uuid4

import pdfplumber
import pypdfium2 as pdfium

from .database import dump, require

# PDFium does not support simultaneous calls from multiple threads.
pdf_lock = Lock()


class OCR(Protocol):
    def transcribe(self, png: bytes, language: str) -> str: ...


def register(db, book, name, data):
    db.get("books", book)
    require(
        name.lower().endswith(".pdf") and data.startswith(b"%PDF-"),
        "Choose a valid PDF file.",
    )
    digest = hashlib.sha256(data).hexdigest()
    existing = db.rows("select name from documents where digest=?", digest)
    require(
        not existing,
        "Duplicate PDF. Already imported as "
        + (existing[0]["name"] if existing else ""),
    )
    try:
        with pdf_lock, pdfium.PdfDocument(data) as pdf:
            count = len(pdf)
    except Exception as exc:
        raise ValueError(
            "Unreadable or password-protected PDF. Provide an unlocked copy."
        ) from exc
    require(0 < count <= 3000, "Expected 1 to 3000 pages.")
    path = db.root / "sources" / (digest + ".pdf")
    if path.exists():
        require(
            path.read_bytes() == data, "Source conflict. Check the workspace backup."
        )
    else:
        with path.open("xb") as out:
            out.write(data)
    doc = db.add("documents", name=name, book=book, digest=digest, pages=count)
    db.executemany(
        "insert into pages(doc,num) values (?,?)", [(doc, n + 1) for n in range(count)]
    )
    db.event("Imported PDF", name)
    return doc


def classify(text, size):
    for prefix in (
        "activity",
        "example",
        "observation",
        "definition",
        "experiment",
        "conclusion",
        "summary",
        "table",
        "footnote",
        "equation",
    ):
        if text.lower().startswith(prefix):
            return prefix
    if text.lower().startswith("fig"):
        return "figure caption"
    if text.lower().startswith(("remember", "note", "key idea")):
        return "information box"
    if text.endswith("?"):
        return "in-text question"
    if "|" in text or text.count("   ") > 1:
        return "table"
    if "=" in text:
        return "equation"
    return "heading" if size >= 16 else "paragraph"


def inspect_page(page):
    blocks = []

    def box(obj):
        return [
            round(float(obj[k]) / float(dim) * 100, 3)
            for k, dim in zip(
                ("x0", "top", "x1", "bottom"), (page.width, page.height) * 2
            )
        ]

    lines = page.extract_text_lines()
    raw = "\n".join(line["text"] for line in lines)
    suspect = re.search(r"\(cid:|[\ufffd\ue000-\uf8ff\x00-\x08]", raw)
    state = (
        "OCR REQUIRED"
        if not raw.strip()
        else (
            "MANUAL REVIEW REQUIRED"
            if suspect or len(raw.strip()) < 12
            else "Text available"
        )
    )
    for line in lines:
        chars = line["chars"]
        size = max((float(c["size"]) for c in chars), default=0)
        fonts = sorted({str(c["fontname"]) for c in chars})
        if any(
            re.search("legacy|akruti|shree|kruti|sambad", f, re.IGNORECASE)
            for f in fonts
        ):
            state = "MANUAL REVIEW REQUIRED"
        blocks.append(
            {
                "kind": classify(line["text"], size),
                "original": line["text"],
                "box": dump(box(line)),
                "font": ", ".join(fonts) + f" · {size:.1f} pt",
            }
        )
    for image in page.images:
        blocks.append(
            {
                "kind": "figure",
                "original": "[Embedded image]",
                "box": dump(box(image)),
                "font": "",
            }
        )
    try:
        for table in page.find_tables():
            x, y, r, b = table.bbox
            for block in blocks:
                left, top, *_ = json.loads(block["box"])
                if (
                    x - 1 <= left * page.width / 100 <= r
                    and y - 1 <= top * page.height / 100 <= b
                ):
                    block["kind"] = "table"
    except (ValueError, TypeError, IndexError):
        state = "MANUAL REVIEW REQUIRED"
    blocks.sort(key=lambda block: json.loads(block["box"])[1])
    return raw, state, blocks


def extract(db, key, dpi=130):
    p = db.get("pages", key)
    doc = db.get("documents", p["doc"])
    require(72 <= dpi <= 240, "Resolution must be 72–240 DPI.")
    path = db.root / "sources" / (doc["digest"] + ".pdf")
    image = uuid4().hex
    folder = db.root / "page_images"
    with pdf_lock, pdfium.PdfDocument(path) as pdf:
        page = pdf[p["num"] - 1]
        scale = min(dpi / 72, 4600 / max(page.get_size()))
        bitmap = page.render(scale=scale)
        preview = bitmap.to_pil().convert("RGB")
        preview.save(folder / (image + ".png"))
        preview.thumbnail((150, 200))
        preview.save(folder / (image + ".jpg"))
    try:
        with pdfplumber.open(path, pages=[p["num"]]) as pdf:
            raw, state, blocks = inspect_page(pdf.pages[0])
    # Preserve the rendered evidence even when a third-party decoder fails.
    except Exception as exc:  # noqa: BLE001
        db.event("Text extraction failed", key, type(exc).__name__)
        raw, state, blocks = "", "MANUAL REVIEW REQUIRED", []
    db.event("Extracted page" if not p["image"] else "Retried page", key, p)
    db.update_row(
        "pages",
        key,
        image=image,
        raw=raw,
        state=state,
        reviewed=0,
        evidence=dump(blocks),
    )
    if not db.rows("select id from items where page=?", key):
        for seq, block in enumerate(blocks, 1):
            confidence = (
                "Low"
                if state != "Text available" or block["kind"] == "figure"
                else "Estimated"
            )
            db.add(
                "items", page=key, seq=seq, image=image, confidence=confidence, **block
            )
    db.invalidate(p["chapter"])
    return state
