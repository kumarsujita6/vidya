import hashlib
import json
import re
from threading import Lock
from typing import Protocol
from uuid import uuid4

import pdfplumber
import pypdfium2 as pdfium

from . import layout, ocr, orientation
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
    """Legacy line-based inspection retained for deterministic demo/fixture compatibility."""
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


def extract(db, key, dpi=130, intelligent=False):
    """Render page image, store immutable raw lines, and optionally run layout-aware reconstruction."""
    p = db.get("pages", key)
    doc = db.get("documents", p["doc"])
    require(72 <= dpi <= 240, "Resolution must be 72–240 DPI.")
    path = db.root / "sources" / (doc["digest"] + ".pdf")
    image = uuid4().hex
    folder = db.root / "page_images"
    page_png = folder / (image + ".png")
    with pdf_lock, pdfium.PdfDocument(path) as pdf:
        page = pdf[p["num"] - 1]
        scale = min(dpi / 72, 4600 / max(page.get_size()))
        bitmap = page.render(scale=scale)
        preview = bitmap.to_pil().convert("RGB")
        preview.save(page_png)
        preview.thumbnail((150, 200))
        preview.save(folder / (image + ".jpg"))

    raw_lines: list[layout.RawLine] = []
    math_flags: dict[int, bool] = {}
    layout_mode = ""
    regions: list[dict] = []
    structured_tables: list[dict] = []
    raster_figs: list[dict] = []
    vector_figs: list[list[float]] = []

    try:
        with pdfplumber.open(path, pages=[p["num"]]) as pdf:
            pl_page = pdf.pages[0]
            rotated=orientation.capture(db,key,pl_page) if intelligent else []
            body=pl_page.filter(lambda obj: obj["object_type"]!="char" or orientation.angle(obj)==0) if rotated else pl_page
            raw_lines, math_flags, raw_state = layout.extract_raw_lines(body)
            if intelligent:
                raw = "\n".join(ln.text for ln in raw_lines)
                state = raw_state
                if rotated:
                    raw += "\n"+"\n".join(row["reconstructed"] for row in rotated)
                    if any(row["angle"]<0 for row in rotated):
                        state="MANUAL REVIEW REQUIRED"
                structured_tables, table_line_ids = layout.extract_structured_tables(pl_page, raw_lines)
                raster_figs = layout.extract_raster_figures(pl_page)
                vector_figs = layout.detect_vector_figure_regions(
                    pl_page,
                    [t["bbox"] for t in structured_tables],
                    [f["bbox"] for f in raster_figs],
                )
                ordered_lines, layout_mode, regions = layout.detect_layout_and_order(raw_lines)
                recon_blocks = layout.reconstruct_paragraphs(
                    ordered_lines, math_flags, p["num"], skip_line_indices=table_line_ids
                )
                blocks = [
                    {
                        "kind": b.kind,
                        "original": b.text,
                        "box": dump(b.box),
                        "font": b.font,
                        "raw_line_ids": dump(b.raw_line_indices),
                        "page_refs": dump(b.page_refs),
                        "extraction_method": b.extraction_method,
                        "confidence": b.confidence,
                    }
                    for b in recon_blocks
                ]
                # Keep reconstructed reading order intact; append structured tables & figures
                # sorted by vertical position without re-interleaving multi-column text lines.
                extras = []
                for row in rotated:
                    extras.append({"kind": "other","original": row["reconstructed"],"box": row["box"],
                                       "font": row["category"],"extraction_method": "orientation","confidence": "Uncertain"})
                for tbl in structured_tables:
                    extras.append(
                        {
                            "kind": "table",
                            "original": layout.format_table_text(tbl["rows"]),
                            "box": dump(tbl["bbox"]),
                            "font": f"{tbl['row_count']}×{tbl['col_count']} table",
                            "raw_line_ids": dump(sorted(table_line_ids)),
                            "page_refs": dump([p["num"]]),
                            "extraction_method": "pdfplumber_table",
                            "confidence": "Uncertain" if tbl["uncertain_merges"] else "Estimated",
                        }
                    )
                for fig in raster_figs:
                    extras.append(
                        {
                            "kind": "figure",
                            "original": "["+orientation.figure_hint(fig["bbox"],p["num"])+"]",
                            "box": dump(fig["bbox"]),
                            "font": f"{fig['w_pt']}×{fig['h_pt']} pt",
                            "raw_line_ids": "[]",
                            "page_refs": dump([p["num"]]),
                            "extraction_method": "raster_image",
                            "confidence": "Low",
                        }
                    )
                for vbbox in vector_figs:
                    extras.append(
                        {
                            "kind": "figure",
                            "original": "[Vector diagram region]",
                            "box": dump(vbbox),
                            "font": "vector region",
                            "raw_line_ids": "[]",
                            "page_refs": dump([p["num"]]),
                            "extraction_method": "vector_cluster",
                            "confidence": "Low",
                        }
                    )
                if layout_mode == "single_column":
                    blocks.extend(extras)
                    blocks.sort(key=lambda b: json.loads(b["box"])[1])
                else:
                    extras.sort(key=lambda b: json.loads(b["box"])[1])
                    blocks.extend(extras)
                overlays = layout.summarize_regions_for_storage(
                    regions,
                    recon_blocks,
                    raster_figs + [{"bbox": vb, "source_kind": "vector"} for vb in vector_figs],
                    structured_tables,
                )
                for row in rotated:
                    overlays.append({"kind": "orientation","box": json.loads(row["box"]),"unresolved": True,
                                         "decorative": row["category"]=="vertical margin"})
            else:
                raw, state, blocks = inspect_page(pl_page)
                layout_mode = "legacy"
                overlays = []
    # Preserve the rendered evidence even when a third-party decoder fails.
    except Exception as exc:  # noqa: BLE001
        db.event("Text extraction failed", key, type(exc).__name__)
        raw, state, blocks = "", "MANUAL REVIEW REQUIRED", []
        overlays = []

    # Persist immutable raw line layer whenever empty (preserve first raw extraction).
    raw_lines_serialized = dump(
        [
            {
                "line_index": ln.line_index,
                "text": ln.text,
                "box": ln.box(),
                "font_name": ln.font_name,
                "font_size": ln.font_size,
                "is_bold": ln.is_bold,
                "column_idx": ln.column_idx,
            }
            for ln in raw_lines
        ]
    )
    if raw_lines and not db.rows("select id from raw_lines where page=?", key):
        for ln in raw_lines:
            db.add(
                "raw_lines",
                page=key,
                line_index=ln.line_index,
                text=ln.text,
                x0=ln.x0,
                top=ln.top,
                x1=ln.x1,
                bottom=ln.bottom,
                font_name=ln.font_name,
                font_size=ln.font_size,
                is_bold=int(ln.is_bold),
                column_idx=ln.column_idx,
                extraction_method=ln.extraction_method,
                extraction_version=layout.RECONSTRUCTION_VERSION,
            )

    db.execute("delete from layout_regions where page=?", (key,))
    for idx, reg in enumerate(regions, 1):
        db.add(
            "layout_regions",
            page=key,
            region_type=reg["region_type"],
            x0=reg["x0"],
            top=reg["top"],
            x1=reg["x1"],
            bottom=reg["bottom"],
            reading_order=reg.get("reading_order", idx),
            confidence=reg.get("confidence", "Estimated"),
            meta=dump(reg.get("meta", {})),
            extraction_version=layout.RECONSTRUCTION_VERSION,
        )

    db.event("Extracted page" if not p["image"] else "Retried page", key, p)
    db.update_row(
        "pages",
        key,
        image=image,
        raw=raw,
        state=state,
        reviewed=0,
        evidence=dump(blocks),
        layout_mode=layout_mode,
        raw_lines_json=raw_lines_serialized,
        regions_json=dump(overlays),
        reconstruction_version=layout.RECONSTRUCTION_VERSION if intelligent else 1,
    )

    if not db.rows("select id from items where page=?", key):
        for seq, block in enumerate(blocks, 1):
            confidence = block.get(
                "confidence",
                "Low" if state != "Text available" or block["kind"] == "figure" else "Estimated",
            )
            item_id = db.add(
                "items",
                page=key,
                seq=seq,
                kind=block["kind"],
                original=block["original"],
                box=block["box"],
                font=block["font"],
                image=image,
                confidence=confidence,
                raw_line_ids=block.get("raw_line_ids", "[]"),
                page_refs=block.get("page_refs", dump([p["num"]])),
                extraction_method=block.get("extraction_method", "pdfplumber"),
                reconstruction_version=layout.RECONSTRUCTION_VERSION if intelligent else 1,
            )
            # Record figure crops & structured tables linked to the new item.
            if intelligent and block["kind"] == "figure":
                bbox = json.loads(block["box"])
                src_kind = "vector" if block["extraction_method"] == "vector_cluster" else "raster"
                fig_name = f"{layout.make_figure_crop_id()}.png"
                try:
                    fw, fh = layout.crop_region_png(page_png, bbox, folder / "figures" / fig_name)
                    status = "Figure extracted"
                except Exception:  # noqa: BLE001
                    fig_name, fw, fh, status = "", 0, 0, "Figure detected"
                db.add(
                    "figures",
                    page=key,
                    item_id=item_id,
                    x0=bbox[0],
                    top=bbox[1],
                    x1=bbox[2],
                    bottom=bbox[3],
                    image_file=fig_name,
                    width=fw,
                    height=fh,
                    source_kind=src_kind,
                    rights_status="restricted_source",
                    verification_status=status,
                )
            elif intelligent and block["kind"] == "table" and block["extraction_method"] == "pdfplumber_table":
                bbox = json.loads(block["box"])
                tbl_match = next((t for t in structured_tables if t["bbox"] == bbox), None)
                if tbl_match:
                    tbl_img = f"tbl_{uuid4().hex[:10]}.png"
                    try:
                        layout.crop_region_png(page_png, bbox, folder / "tables" / tbl_img)
                    except Exception:  # noqa: BLE001
                        tbl_img = ""
                    db.add(
                        "tables_structured",
                        page=key,
                        item_id=item_id,
                        rows_json=dump(tbl_match["rows"]),
                        col_count=tbl_match["col_count"],
                        row_count=tbl_match["row_count"],
                        has_header=1,
                        uncertain_merges=int(tbl_match["uncertain_merges"]),
                        bbox=dump(bbox),
                        image_file=tbl_img,
                    )
        if intelligent:
            layout.link_figure_captions(db, key)

    db.invalidate(p["chapter"])
    return state


def extract_intelligent(db, key, dpi=130):
    """Run full layout-aware extraction and paragraph reconstruction."""
    return extract(db, key, dpi=dpi, intelligent=True)


def analyze_document(db, doc_id):
    """Run cross-page header/footer detection, continuations, activities, and chapter boundaries."""
    doc = db.get("documents", doc_id)
    path = db.root / "sources" / (doc["digest"] + ".pdf")
    outline = []
    if path.exists():
        try:
            with pdf_lock, pdfium.PdfDocument(path) as pdf:
                outline = layout.read_pdf_outline(pdf)
        except Exception:  # noqa: BLE001
            outline = []
    headers = layout.detect_headers_and_footers(db, doc_id)
    orientation.backfill(db,doc_id,path)
    cont = layout.detect_cross_page_continuations(db, doc_id)
    boundaries = layout.detect_chapter_boundaries(db, doc_id, outline_entries=outline)
    db.event(
        "Analyzed document layout",
        f"doc #{doc_id}: {len(headers)} hdr/ftr, {cont['containers']} containers, {len(boundaries)} boundaries",
    )
    return {
        "headers_footers": headers,
        "continuations": cont,
        "boundaries": boundaries,
    }


def crop_manual_figure(db, page_id, bbox_pct, caption="", figure_number=""):
    """Manually crop a vector or raster diagram region from an extracted page image."""
    p = db.get("pages", page_id)
    require(p["image"], "Extract this page first.")
    require(
        len(bbox_pct) == 4 and 0 <= bbox_pct[0] < bbox_pct[2] <= 100 and 0 <= bbox_pct[1] < bbox_pct[3] <= 100,
        "Check figure crop coordinates (0–100%).",
    )
    folder = db.root / "page_images"
    fig_name = f"{layout.make_figure_crop_id()}.png"
    fw, fh = layout.crop_region_png(folder / (p["image"] + ".png"), bbox_pct, folder / "figures" / fig_name)
    seq = db.one("select coalesce(max(seq),0)+1 n from inventory where page=?", page_id)["n"]
    item_id = db.add(
        "items",
        page=page_id,
        seq=seq,
        kind="figure",
        original=caption.strip() or "[Manual cropped figure]",
        corrected=caption.strip() or None,
        box=dump([round(v, 3) for v in bbox_pct]),
        image=p["image"],
        confidence="Manual",
        extraction_method="manual_crop",
    )
    fig_id = db.add(
        "figures",
        page=page_id,
        item_id=item_id,
        figure_number=figure_number.strip(),
        caption=caption.strip(),
        x0=bbox_pct[0],
        top=bbox_pct[1],
        x1=bbox_pct[2],
        bottom=bbox_pct[3],
        image_file=fig_name,
        width=fw,
        height=fh,
        source_kind="manual_crop",
        rights_status="restricted_source",
        verification_status="Caption linked" if caption.strip() else "Figure extracted",
    )
    db.update_row("pages", page_id, reviewed=0)
    db.invalidate(p["chapter"])
    db.event("Cropped manual figure", f"page #{page_id} -> fig #{fig_id}")
    return fig_id


def run_ocr_on_page(db, page_id, language="eng"):
    """Run optional local Tesseract OCR and store output separately from original extraction."""
    p = db.get("pages", page_id)
    require(p["image"], "Extract this page image first.")
    image_path = db.root / "page_images" / (p["image"] + ".png")
    text, engine, confidence = ocr.run_local_ocr(image_path, language=language)
    db.update_row(
        "pages",
        page_id,
        ocr_text=text,
        ocr_engine=engine,
        ocr_lang=language,
        ocr_confidence=confidence,
        reviewed=0,
    )
    db.event("Ran local OCR", f"page #{page_id} ({language})")
    return {"text": text, "engine": engine, "confidence": confidence}
