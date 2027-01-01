"""Compact response envelope. Reattach locally trusted metadata before import."""

import json
import re

from . import ai_queue
from .database import require
from .models import TYPES, Strict


class Section(Strict):
    sectionId: int
    blocks: list[ai_queue.Generated]
    unresolved: list[int]
    continuation: bool
    findings: list[str]


class Batch(Strict):
    sections: list[Section]


SCHEMA = Batch.model_json_schema(by_alias=True)
SCHEMA["$defs"]["Generated"]["properties"]["type"]["enum"] = TYPES


def unpack(text, expected):
    data = json.loads(re.sub(r"^\s*```(?:json)?\s*([\s\S]*?)\s*```\s*$", r"\1", text))
    require(
        type(data) is dict
        and list(data) == ["sections"]
        and type(data["sections"]) is list,
        "Expected sections array.",
    )
    rows = data["sections"]
    ids = [s.get("sectionId") for s in rows if isinstance(s, dict)]
    require(
        len(ids) == len(rows) and ids == [i for i in expected if i in ids],
        "Unexpected, duplicated or reordered section.",
    )
    valid = {}
    seen = set()
    for row in rows:
        try:
            s = Section.model_validate(row)
            names = [b.id for b in s.blocks]
            require(
                len(names) == len(set(names)) and not seen.intersection(names),
                "Duplicate identifier",
            )
            if s.continuation:
                continue
            seen.update(names)
            valid[s.sectionId] = s.model_dump(by_alias=True)
        except ValueError:
            continue
    return valid


def audit(section, blocks):
    """Advisory numeric retention check, never edit the proposed lesson."""
    import unicodedata

    def numbers(text):
        text = "".join(
            str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text
        )
        return set(re.findall(r"(?<!\w)\d+(?:\.\d+)?(?!\w)", text))

    for source in section["sources"]:
        sid = source["id"]
        if source.get("verification"):
            yield f"#{sid} Check proposed visual or text recovery against the page."
        values = numbers(source.get("txt", ""))
        copies = {}
        for block in blocks:
            if sid not in block["sourceIds"] or block["origin"] != "source":
                continue
            for lang, copy in block["content"].items():
                if copy:
                    copies.setdefault(lang, set()).update(
                        numbers(
                            json.dumps(copy, ensure_ascii=False)
                            + " "
                            + (block.get("shared") or "")
                        )
                    )
        for lang, found in copies.items():
            if values - found:
                yield f"#{sid} Verify numerical values in {lang}. Missing or reformatted: {', '.join(sorted(values - found))}."
