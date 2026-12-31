"""Check the portable chapter v1 subset using only the standard library."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "app/src/main/assets/mixtures.json"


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


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else SAMPLE
    try:
        data = json.loads(path.read_text(encoding="utf8"))
        validate(data)
    except (ValueError, OSError) as error:
        sys.exit(f"Invalid chapter: {error}")
    print(f"{data['id']}: {len(data['blocks'])} blocks, en + or, structural checks passed")
