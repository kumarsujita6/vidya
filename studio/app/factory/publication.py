import hashlib
import json
import re

from .. import pipeline
from ..database import dump, require
from .sources import documents


def build(db, cid):
    require(re.fullmatch("[a-z][a-z0-9_]{0,79}", cid), "Invalid export identifier.")
    c = db.get("chapters", cid)
    b = db.get("books", c["book"])
    mode = "approved" if pipeline.report(db, cid)["approved"] else "draft"
    key = pipeline.export(db, cid, mode)
    record = db.get("exports", key)
    root = db.root / "exports"
    data = (root / record["filename"]).read_bytes()
    chapter = json.loads(data)
    pipeline.validate_export(chapter, mode == "approved")
    book = root / "content" / f"book-{b['id']}"
    target = book / cid / str(record["revision"])
    require(
        target.resolve().is_relative_to(root.resolve()), "Invalid export destination."
    )
    target.mkdir(parents=True)
    (target / "chapter.json").write_bytes(data)
    manifest = {
        "packageVersion": 1,
        "minimumReader": "0.2.0",
        "chapter": cid,
        "revision": record["revision"],
        "languages": sorted(
            {lang for block in chapter["blocks"] for lang in block["content"]}
        ),
        "status": mode,
        "created": record["created"],
        "sha256": hashlib.sha256(data).hexdigest(),
        "sources": [d["digest"] for d in documents(db, cid)],
        "assets": [],
        "rights": b["licence"],
        **{
            k: b[k]
            for k in ("title", "curriculum", "grade", "subject", "year", "edition")
        },
    }
    (target / "manifest.json").write_text(dump(manifest), encoding="utf8")
    index = book / "index.json"
    entries = json.loads(index.read_text("utf8")) if index.exists() else {}
    entries[cid] = manifest
    tmp = book / "pending.json"
    tmp.write_text(dump(entries), encoding="utf8")
    tmp.replace(index)
    return {"export": key, "mode": mode, "revision": record["revision"]}
