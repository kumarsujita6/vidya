"""Check the portable chapter v1 subset using only the standard library."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "app/src/main/assets"
CATALOG = ASSETS / "catalog.json"
SAMPLE = ASSETS / "mixtures.json"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def shape(value, rule, path):
    if "const" in rule:
        check(type(value) is int and value == rule["const"], path)
    if "enum" in rule:
        check(value in rule["enum"], path)
    match rule.get("type"):
        case "object":
            check(isinstance(value, dict) and value, path)
            for key in rule["required"]:
                check(key in value, f"{path}: missing {key}")
            for key, child in value.items():
                check(key in rule["properties"], f"{path}: unexpected {key}")
                shape(child, rule["properties"][key], f"{path}.{key}")
        case "array":
            check(isinstance(value, list) and value, path)
            for index, child in enumerate(value):
                shape(child, rule["items"], f"{path}[{index}]")
        case "string":
            check(isinstance(value, str) and value.strip(), path)
            if "pattern" in rule:
                check(re.fullmatch(rule["pattern"], value), path)
        case "integer":
            check(type(value) is int and value >= rule["minimum"], path)


def validate(chapter):
    schema = json.loads((ROOT / "schemas/chapter-v1.json").read_text(encoding="utf8"))
    shape(chapter, schema, "chapter")
    seen = {"resume"}
    blocks = chapter["blocks"]
    for i, block in enumerate(blocks, 1):
        key = block["id"]
        check(key not in seen, f"duplicate or reserved ID: {key}")
        seen.add(key)
        check(block["order"] == i, f"out of order: {key}")
        check(set(block["content"]) == {"en", "or"}, f"missing language: {key}")
        copies = list(block["content"].values())
        if block["type"] == "question":
            check(i < len(blocks) and blocks[i]["type"] == "answer", f"missing answer: {key}")
            sizes = {len(c.get("choices", [])) for c in copies}
            check(len(sizes) == 1 and min(sizes) >= 2 and
                  0 <= block.get("correct", -1) < min(sizes), f"invalid choices: {key}")
        if block["type"] == "table":
            for copy in copies:
                rows = copy.get("rows", [])
                check(rows and len({len(row) for row in rows}) == 1, f"invalid table: {key}")


def validate_catalog():
    catalog = json.loads(CATALOG.read_text(encoding="utf8"))
    check(type(catalog.get("schemaVersion")) is int and catalog["schemaVersion"] == 1, "catalog schemaVersion")
    entries = catalog.get("chapters", [])
    check(isinstance(entries, list) and entries, "catalog chapters empty")
    seen_ids = set()
    for entry in entries:
        cid = entry["id"]
        check(cid not in seen_ids, f"duplicate catalog id: {cid}")
        seen_ids.add(cid)
        chapter_path = ASSETS / entry["asset"]
        data = json.loads(chapter_path.read_text(encoding="utf8"))
        validate(data)
        check(data["id"] == cid, f"catalog id mismatch: {cid}")
        check(data["revision"] == entry["revision"], f"catalog revision mismatch: {cid}")
        check(len(data["blocks"]) == entry["blockCount"], f"catalog blockCount mismatch: {cid}")
        q_count = sum(1 for b in data["blocks"] if b["type"] == "question")
        check(q_count == entry["questionCount"], f"catalog questionCount mismatch: {cid}")
        print(f"{data['id']}: {len(data['blocks'])} blocks, {q_count} questions, en + or, structural checks passed")


if __name__ == "__main__":
    try:
        if len(sys.argv) > 1:
            path = Path(sys.argv[1])
            data = json.loads(path.read_text(encoding="utf8"))
            validate(data)
            print(f"{data['id']}: {len(data['blocks'])} blocks, en + or, structural checks passed")
        elif CATALOG.exists():
            validate_catalog()
        else:
            data = json.loads(SAMPLE.read_text(encoding="utf8"))
            validate(data)
            print(f"{data['id']}: {len(data['blocks'])} blocks, en + or, structural checks passed")
    except (ValueError, OSError, KeyError) as error:
        sys.exit(f"Invalid chapter: {error}")
