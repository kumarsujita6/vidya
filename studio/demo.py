"""Original reproducible two-page lesson. No provider or textbook access."""

from PIL import Image, ImageDraw
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from app import inventory, pdf_service, pipeline
from app.database import Store, dump

CID = "sand_and_salt"
TITLE = "Separation of Sand and Salt"
ODIA = "ବାଲି ଓ ଲୁଣର ପୃଥକୀକରଣ"
LINES = [
    (TITLE, ODIA, "heading"),
    (
        "A sieve may let fine sand and salt pass together.",
        "ସୂକ୍ଷ୍ମ ବାଲି ଓ ଲୁଣ ଉଭୟ ଚାଲୁଣିର କଣା ଦେଇ ଚାଲିଯାଇପାରେ।",
        "paragraph",
    ),
    (
        "Water gives us another way to separate the grains.",
        "ପାଣି ବ୍ୟବହାର କରି ଆମେ ଏହି ଦାନାଗୁଡ଼ିକୁ ଅଲଗା କରିପାରିବା।",
        "paragraph",
    ),
    ("Activity: recover both materials", "କାର୍ଯ୍ୟକଳାପ: ଉଭୟ ପଦାର୍ଥକୁ ଫେରି ପାଇବା", "activity"),
    (
        "Stir a pinch each of sand and salt in half a cup of water.",
        "ଅଧା କପ୍ ପାଣିରେ ଚିମୁଟାଏ ଲେଖାଏଁ ବାଲି ଓ ଲୁଣ ପକାଇ ଗୋଳାଅ।",
        "activity",
    ),
    (
        "Pour through filter paper in a funnel into a clean cup.",
        "ଏକ କାହାଳୀରେ ଛଣା କାଗଜ ରଖି ମିଶ୍ରଣକୁ ସେଥିରେ ଢାଳ। ତଳେ ସଫା କପ୍ ରଖ।",
        "activity",
    ),
    (
        "Figure 1. Sand stays on the paper. Salt solution drips through.",
        "ଚିତ୍ର ୧। କାଗଜ ଉପରେ ବାଲି ରହିଯାଏ। ଲୁଣ ଦ୍ରବଣ ବୁନ୍ଦା ବୁନ୍ଦା ହୋଇ ତଳକୁ ପଡ଼େ।",
        "figure_reference",
    ),
    (
        "Observation: grains remain on the filter paper.",
        "ପର୍ଯ୍ୟବେକ୍ଷଣ: ଛଣା କାଗଜ ଉପରେ ବାଲି ଦାନା ରହିଯାଏ।",
        "observation",
    ),
    ("Recover the hidden salt", "ଦିଶୁ ନଥିବା ଲୁଣକୁ ଫେରି ପାଇବା", "heading"),
    (
        "Leave the liquid in a shallow dish and let the paper dry.",
        "ତରଳ ଅଂଶକୁ ଏକ ଚେପଟା ପାତ୍ରରେ ରଖ। କାଗଜକୁ ମଧ୍ୟ ଶୁଖିବାକୁ ଦିଅ।",
        "activity",
    ),
    (
        "As water evaporates, salt crystals form in the dish.",
        "ପାଣି ବାଷ୍ପ ହୋଇ ଉଡ଼ିଗଲେ ପାତ୍ରରେ ଲୁଣ ସ୍ଫଟିକ ଦେଖାଯାଏ।",
        "conclusion",
    ),
    (
        "Remember: clear liquid may contain salt. Never taste it.",
        "ମନେରଖ: ସ୍ୱଚ୍ଛ ତରଳରେ ମଧ୍ୟ ଲୁଣ ରହିପାରେ। ନମୁନା ଚାଖ ନାହିଁ।",
        "important_concept",
    ),
    ("Check your reasoning", "ବୁଝିଲ କି ନାହିଁ ଦେଖ", "heading"),
]
QUESTIONS = [
    (
        "Which material dissolves in water?",
        "କେଉଁ ପଦାର୍ଥ ପାଣିରେ ଦ୍ରବୀଭୂତ ହୁଏ?",
        ["Salt", "Sand"],
        ["ଲୁଣ", "ବାଲି"],
        0,
        "Salt disperses as dissolved particles. Sand grains remain solid.",
        "ଲୁଣ ଦ୍ରବୀଭୂତ ହୋଇ ପାଣିରେ ଖେଳିଯାଏ। ବାଲି ଦାନା କଠିନ ଅବସ୍ଥାରେ ରହେ।",
    ),
    (
        "What passes through the filter?",
        "ଛଣା କାଗଜ ଦେଇ କ’ଣ ବାହାରେ?",
        ["Only sand", "Salt solution"],
        ["କେବଳ ବାଲି", "ଲୁଣ ଦ୍ରବଣ"],
        1,
        "Water and dissolved salt pass through the pores together.",
        "କାଗଜର ସୂକ୍ଷ୍ମ ଛିଦ୍ର ଦେଇ ପାଣି ସହ ଦ୍ରବୀଭୂତ ଲୁଣ ବାହାରିଯାଏ।",
    ),
    (
        "Why use a shallow dish?",
        "ଚେପଟା ପାତ୍ର କାହିଁକି ବ୍ୟବହାର କରିବା?",
        ["Expose more water to air", "Catch sand"],
        ["ଅଧିକ ଜଳପୃଷ୍ଠ ବାୟୁ ସଂସ୍ପର୍ଶରେ ଆସିବା ପାଇଁ", "ବାଲି ଧରିବା ପାଇଁ"],
        0,
        "Spreading the same volume over a wider area helps evaporation.",
        "ସମାନ ପରିମାଣର ପାଣି ଅଧିକ ଜାଗାରେ ବିଛାଇ ହୋଇ ରହିଲେ ବାଷ୍ପୀଭବନ ଶୀଘ୍ର ହୁଏ।",
    ),
]
TABLE = [
    ["Step", "Recovered material"],
    ["Filtration", "Sand"],
    ["Evaporation", "Salt"],
]
ODIA_TABLE = [["ପଦକ୍ଷେପ", "ମିଳିଥିବା ପଦାର୍ଥ"], ["ପରିସ୍ରବଣ", "ବାଲି"], ["ବାଷ୍ପୀଭବନ", "ଲୁଣ"]]


def make_pdf(path):
    c = Canvas(str(path), pagesize=(560, 700), invariant=1)
    c.setTitle(TITLE + " - Original demonstration")

    def line(text, y, size=14, x=42):
        c.setFillColorRGB(0.12, 0.16, 0.31)
        c.setFont("Helvetica-Bold" if size >= 16 else "Helvetica", size)
        c.drawString(x, y, text)

    def header():
        c.setFillColorRGB(0.27, 0.24, 0.82)
        c.rect(42, 651, 60, 7, fill=1, stroke=0)
        c.setFillColorRGB(0.05, 0.6, 0.55)
        c.rect(105, 651, 24, 7, fill=1, stroke=0)
        c.setStrokeColorRGB(0.72, 0.76, 0.84)
        c.line(42, 46, 518, 46)

    header()
    for i, y in enumerate([594, 548, 523, 461, 424, 397, 144, 98]):
        line(LINES[i][0], y, 29 if not i else 19 if i == 3 else 14)
    img = Image.new("RGB", (880, 410), "#eef2ff")
    d = ImageDraw.Draw(img)
    d.polygon(
        [(288, 45), (592, 45), (456, 177), (456, 210), (424, 210), (424, 177)],
        fill="#fff",
        outline="#4338ca",
        width=6,
    )
    d.polygon([(350, 87), (530, 87), (440, 165)], fill="#e0ad5c")
    for i in range(9):
        d.ellipse((360 + i * 18, 76, 372 + i * 18, 88), fill="#9a6122")
    d.rectangle((330, 314, 550, 370), fill="#71dbce")
    d.line([(330, 240), (330, 370), (550, 370), (550, 240)], fill="#4338ca", width=6)
    d.ellipse((432, 244, 448, 265), fill="#0d9488")
    c.drawImage(ImageReader(img), 42, 172, 476, 222)
    c.showPage()
    header()
    for i, y in enumerate([594, 548, 523], 8):
        line(LINES[i][0], y, 29 if i == 8 else 14)
    c.setFillColorRGB(0.86, 0.97, 0.95)
    c.roundRect(42, 445, 476, 48, 9, fill=1, stroke=0)
    line(LINES[11][0], 464, 14, 55)
    c.grid([42, 238, 518], [410, 372, 334, 296])
    for i, row in enumerate(TABLE):
        for x, cell in zip([55, 251], row):
            line(cell, 386 - i * 38, 14, x)
    line(LINES[12][0], 236, 20)
    for i, q in enumerate(QUESTIONS):
        line(q[0], 196 - i * 42)
    c.showPage()
    c.save()


def bilingual(en, odia):
    return {"en": {"text": en}, "or": {"text": odia}}


def response(task, rows):
    blocks = []
    table_ids = []
    for row in rows:
        text = row["corrected"] or row["original"]
        ids = [row["id"]]
        name = f"lesson_{len(blocks) + 1}"
        if text == "[Embedded image]":
            continue
        if text.startswith(("Step", "Filtration", "Evaporation")):
            table_ids.extend(ids)
            if not text.startswith("Evaporation"):
                continue
            copies = bilingual("Separation steps", "ପୃଥକୀକରଣର ପଦକ୍ଷେପ")
            copies["en"]["rows"], copies["or"]["rows"] = TABLE, ODIA_TABLE
            blocks.append(
                {"id": name, "type": "table", "content": copies, "sourceIds": table_ids}
            )
        elif text.endswith("?"):
            en, odia, a, b, correct, why, reason = next(
                q for q in QUESTIONS if q[0] == text
            )
            copies = bilingual(en, odia)
            copies["en"]["choices"], copies["or"]["choices"] = a, b
            blocks.append(
                {
                    "id": name,
                    "type": "question",
                    "content": copies,
                    "sourceIds": ids,
                    "correct": correct,
                }
            )
            blocks.append(
                {
                    "id": name + "_answer",
                    "type": "answer",
                    "content": bilingual(why, reason),
                    "sourceIds": ids,
                }
            )
        else:
            en, odia, kind = next(line for line in LINES if line[0] == text)
            if kind == "figure_reference":
                ids.insert(0, next(r["id"] for r in rows if r["kind"] == "figure"))
            blocks.append(
                {
                    "id": name,
                    "type": kind,
                    "content": bilingual(en, odia),
                    "sourceIds": ids,
                }
            )
    return {"taskId": task, "chapterId": CID, "blocks": blocks}


def run(store):
    path = store.root / "sand-and-salt.pdf"
    with store.transaction(True) as db:
        if db.rows("select id from chapters where id=?", CID):
            return db.one(
                "select filename from exports where chapter=? order by revision limit 1",
                CID,
            )["filename"]
        if not path.exists():
            make_pdf(path)
        book = inventory.book(
            db,
            {
                "title": "Science demonstrations",
                "grade": 6,
                "curriculum": "CBSE",
                "subject": "Science",
                "language": "en",
                "licence": "Original Studio demonstration",
                "edition": "Demo 1",
            },
        )
        doc = pdf_service.register(db, book, path.name, path.read_bytes())
        inventory.chapter(
            db, {"chapter": CID, "book": book, "en": TITLE, "odia": ODIA, "number": 1}
        )
        inventory.assign(db, doc, 1, 2, CID)
        for p in db.rows("select * from pages where doc=? order by num", doc):
            pdf_service.extract(db, p["id"])
            section = db.add(
                "sections",
                chapter=CID,
                name="Filtration" if p["num"] == 1 else "Evaporation",
            )
            for r in db.rows(
                "select * from inventory where page=? order by seq", p["id"]
            ):
                kind = (
                    "table"
                    if r["original"].startswith(("Step", "Filtration", "Evaporation"))
                    else r["kind"]
                )
                inventory.correct(
                    db,
                    p["id"],
                    "edit",
                    {
                        "item": r["id"],
                        "kind": kind,
                        "section": section,
                        "status": "Reviewed",
                        "notes": "Original fixture · simulated inventory check",
                    },
                )
            inventory.review_page(
                db, p["id"], {"reviewed": True, "printed": str(p["num"])}
            )
        rows = inventory.ordered(db, CID)
        key = pipeline.prepare(db, CID, rows[0]["id"], rows[-1]["id"])
        raw = dump(response(key, rows))
        pipeline.accept(db, key, raw)
        assert pipeline.report(db, CID)["structural"]
        export_id = pipeline.export(db, CID, "draft")
        return db.get("exports", export_id)["filename"]


if __name__ == "__main__":
    print(run(Store()))
