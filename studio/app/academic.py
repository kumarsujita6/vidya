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
