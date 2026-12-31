"""Original deterministic synthetic PDF fixtures (A–I) for testing VIDYA Studio v0.3.1.

No copyrighted textbook content is included.
Note on Fixture G (Odia): ReportLab's basic canvas draws Unicode glyphs using Noto Sans Oriya
for raw extraction tests, but does NOT perform OpenType GSUB/GPOS Indic conjunct shaping;
visually shaped Odia PDF verification requires real HarfBuzz/Pango/browser-printed PDFs.
"""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas


def fixture_a_single_column() -> bytes:
    """Fixture A: Single-column science chapter with wrapped paragraphs."""
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=(560, 720), invariant=1)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(48, 660, "Chapter 1: Observing Water in Nature")
    c.setFont("Helvetica", 12)
    wrapped = [
        "Water exists on Earth in three familiar states that we can",
        "observe every day around our homes, ponds and open fields.",
        "When liquid water warms in sunlight, it slowly turns into",
        "invisible water vapour and rises into the surrounding air.",
    ]
    y = 620
    for ln in wrapped:
        c.drawString(48, y, ln)
        y -= 15
    y -= 18
    p2 = [
        "Cooling reverses the change and turns vapour back into tiny",
        "droplets that gather as mist, dew on leaves, or clouds.",
    ]
    for ln in p2:
        c.drawString(48, y, ln)
        y -= 15
    y -= 16
    c.setFont("Helvetica-Bold", 12)
    c.drawString(48, y, "1. Why do wet clothes dry faster on a breezy afternoon?")
    c.drawString(48, y - 22, "2. Name two places where solid water occurs naturally.")
    c.showPage()
    c.save()
    return buf.getvalue()


def fixture_b_two_column() -> bytes:
    """Fixture B: Full-width heading followed by two distinct columns."""
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=(600, 720), invariant=1)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(44, 665, "Energy Around Us: Heat and Light")
    c.setFont("Helvetica", 11)
    left = [
        "LEFT_1 Heat flows naturally from",
        "LEFT_2 warmer objects toward",
        "LEFT_3 cooler objects nearby.",
        "LEFT_4 A metal spoon warms up",
        "LEFT_5 inside hot soup quickly.",
    ]
    right = [
        "RIGHT_1 Light travels in straight",
        "RIGHT_2 lines through uniform air",
        "RIGHT_3 until it meets a surface.",
        "RIGHT_4 A solid card blocks light",
        "RIGHT_5 and creates a sharp shadow.",
    ]
    for i, ln in enumerate(left):
        c.drawString(44, 615 - i * 16, ln)
    for i, ln in enumerate(right):
        c.drawString(320, 615 - i * 16, ln)
    c.showPage()
    c.save()
    return buf.getvalue()


def fixture_c_cross_page_activity() -> bytes:
    """Fixture C: Activity spanning two consecutive pages."""
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=(560, 720), invariant=1)
    c.setFont("Helvetica-Bold", 13)
    c.drawString(48, 650, "Activity 1.2: Testing Shadows at Noon")
    c.setFont("Helvetica", 12)
    c.drawString(48, 628, "Step 1: Place a wooden stick upright in a sunny playground.")
    c.drawString(48, 608, "Step 2: Mark the tip of its shadow with a small pebble.")
    c.showPage()
    c.setFont("Helvetica", 12)
    c.drawString(48, 650, "Observation: The shadow shifts eastwards during the afternoon.")
    c.drawString(48, 626, "Conclusion: Shadow direction changes as the Sun appears to move.")
    c.setFont("Helvetica-Bold", 17)
    c.drawString(48, 560, "Next Topic: Transparent Materials")
    c.showPage()
    c.save()
    return buf.getvalue()


def fixture_d_tables() -> bytes:
    """Fixture D: 2-column, 3-column, and 5-column tables with multi-line cells & numbers."""
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=(600, 760), invariant=1)
    c.setFont("Helvetica", 10)

    # 2-column table
    xs2 = [40, 220, 440]
    ys2 = [720, 694, 668, 642]
    c.grid(xs2, ys2)
    rows2 = [["Material", "Solubility in water"], ["Salt", "Soluble"], ["Chalk powder", "Insoluble"]]
    for r, row in enumerate(rows2):
        for col, cell in enumerate(row):
            c.drawString(xs2[col] + 6, ys2[r] - 17, cell)

    # 3-column table with decimals and units
    xs3 = [40, 190, 350, 520]
    ys3 = [600, 574, 536, 498]
    c.grid(xs3, ys3)
    rows3 = [
        ["Sample", "Temp (C)", "Note"],
        ["Ice bath", "-2.5 C", "Stays cold"],
        ["Warm tea", "64.8 C", "Steam rises"],
    ]
    for r, row in enumerate(rows3):
        for col, cell in enumerate(row):
            c.drawString(xs3[col] + 6, ys3[r] - 18, cell)
    c.drawString(xs3[2] + 6, ys3[1] - 31, "over 10 min")

    # 5-column table
    xs5 = [40, 120, 220, 300, 430, 560]
    ys5 = [450, 424, 398, 372]
    c.grid(xs5, ys5)
    rows5 = [
        ["Num", "Factors", "Count", "Multiples", "Kind"],
        ["6", "1,2,3,6", "4", "6,12,18", "Composite"],
        ["7", "1,7", "2", "7,14,21", "Prime"],
    ]
    for r, row in enumerate(rows5):
        for col, cell in enumerate(row):
            c.drawString(xs5[col] + 6, ys5[r] - 17, cell)
    c.showPage()
    c.save()
    return buf.getvalue()


def fixture_e_diagram_and_caption() -> bytes:
    """Fixture E: Raster diagram + vector diagram + caption with surrounding prose."""
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=(560, 720), invariant=1)
    c.setFont("Helvetica", 12)
    c.drawString(48, 660, "A simple circuit connects a cell, a switch and a small bulb.")
    img = Image.new("RGB", (320, 180), "#eef2ff")
    d = ImageDraw.Draw(img)
    d.rectangle((24, 24, 296, 156), outline="#3f3cc9", width=5)
    d.ellipse((120, 52, 200, 128), fill="#facc15", outline="#92400e", width=4)
    c.drawImage(ImageReader(img), 120, 450, 240, 135)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(120, 428, "Figure 1.1: Closed loop lighting the bulb.")
    # Vector diagram region below
    c.setStrokeColorRGB(0.05, 0.45, 0.42)
    c.rect(120, 260, 140, 90, fill=0, stroke=1)
    c.circle(190, 305, 28, fill=0, stroke=1)
    c.setFont("Helvetica", 12)
    c.drawString(48, 220, "When the switch opens, the current stops immediately.")
    c.showPage()
    c.save()
    return buf.getvalue()


def fixture_f_scanned_page() -> bytes:
    """Fixture F: Raster-only scanned page requiring OCR (zero embedded PDF text)."""
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=(560, 720), invariant=1)
    img = Image.new("RGB", (560, 720), "#ffffff")
    d = ImageDraw.Draw(img)
    d.rectangle((40, 60, 520, 110), fill="#dbeafe")
    d.text((64, 78), "SCANNED PAGE SAMPLE - NO TEXT STREAM", fill="#1e293b")
    c.drawImage(ImageReader(img), 0, 0, 560, 720)
    c.showPage()
    c.save()
    return buf.getvalue()


def fixture_g_odia_unicode() -> tuple[bytes, str]:
    """Fixture G: Odia Unicode text PDF (documents ReportLab shaping limitation)."""
    font_path = Path(__file__).resolve().parents[1] / "app/src/main/res/font/noto_sans_oriya.ttf"
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=(560, 720), invariant=1)
    note = "ReportLab embeds raw Odia codepoints without HarfBuzz conjunct shaping."
    if font_path.is_file():
        font_name = "NotoSansOriyaFixture"
        if font_name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font_name, str(font_path)))
        c.setFont(font_name, 16)
        c.drawString(48, 640, "ଓଡ଼ିଆ ବିଜ୍ଞାନ ନମୁନା")
        c.setFont(font_name, 13)
        c.drawString(48, 605, "ମିଶ୍ରଣ ଓ ଦ୍ରବଣ ପରୀକ୍ଷା")
    else:
        c.setFont("Helvetica", 12)
        c.drawString(48, 640, "Odia font file unavailable for PDF embedding.")
        note = "Bundled Noto Sans Oriya font not found."
    c.showPage()
    c.save()
    return buf.getvalue(), note


def fixture_h_headers_footers() -> bytes:
    """Fixture H: Repeated page headers and footers across 3 pages."""
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=(560, 720), invariant=1)
    for page_num in (1, 2, 3):
        c.setFont("Helvetica", 10)
        c.drawString(48, 690, "Science Class 6 Demo Textbook")
        c.setFont("Helvetica", 12)
        c.drawString(48, 520, f"Unique body discussion on page {page_num} about soils and rocks.")
        c.setFont("Helvetica", 10)
        c.drawString(240, 32, f"Page {page_num}")
        c.showPage()
    c.save()
    return buf.getvalue()


def fixture_i_math_expressions() -> bytes:
    """Fixture I: Mathematical equations, superscripts, subscripts, and symbols."""
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=(560, 720), invariant=1)
    c.setFont("Helvetica-Bold", 15)
    c.drawString(48, 650, "Area and Formulae")
    c.setFont("Helvetica", 12)
    c.drawString(48, 610, "a = b + c")
    # Superscript example: E = mc^2 rendered with raised smaller 2
    c.drawString(48, 580, "E = mc")
    c.setFont("Helvetica", 8)
    c.drawString(90, 587, "2")
    c.setFont("Helvetica", 12)
    c.drawString(48, 550, "Fraction example: 3/4 + 1/2 = 5/4")
    c.drawString(48, 520, "Temperature delta: +/- 12.5 C")
    c.showPage()
    c.save()
    return buf.getvalue()
