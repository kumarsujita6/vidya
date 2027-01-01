"""Compact response envelope. Reattach locally trusted metadata before import."""

import json
import re
from copy import deepcopy

from pydantic import ValidationError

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


def request_schema(sections, language):
    """Constrain the batch vocabulary. Per-section links still require local checks."""
    schema = deepcopy(SCHEMA)
    defs = schema["$defs"]
    defs["Section"]["properties"]["sectionId"]["enum"] = [s["key"] for s in sections]
    pair = defs["Pair"]["properties"]
    for lang in pair:
        pair[lang] = (
            {"$ref": "#/$defs/Variant"}
            if language in (lang, "both")
            else {"type": "null"}
        )
    block = defs["Generated"]["properties"]
    sources = [r["sourceId"] for s in sections for r in s["rows"]]
    block["sourceIds"]["items"]["enum"] = sources
    defs["Section"]["properties"]["unresolved"]["items"]["enum"] = sources
    names = sorted({name for s in sections for name in s["assets"]})
    if names:
        block["visualRefs"]["items"]["enum"] = names
    else:
        block["visualRefs"]["maxItems"] = 0

    # Titles are annotations, never validation constraints.
    def compact(node):
        if isinstance(node, dict):
            node.pop("title", None)
            for child in node.values():
                compact(child)
        elif isinstance(node, list):
            for child in node:
                compact(child)

    compact(schema)
    return schema


def fragment(text):
    """Extract intact blocks in the interrupted section for unverified reading only."""
    match = re.match(r'\{\s*"sectionId"\s*:\s*(\d+)\s*,\s*"blocks"\s*:\s*\[\s*', text)
    if not match:
        return None
    pos = match.end()
    blocks = []
    while pos < len(text):
        try:
            block, pos = json.JSONDecoder().raw_decode(text, pos)
        except json.JSONDecodeError:
            break
        if not isinstance(block, dict):
            break
        blocks.append(block)
        sep = re.match(r"\s*,\s*", text[pos:])
        if not sep:
            break
        pos += sep.end()
    if blocks:
        # No invented continuation, findings or source IDs. The section remains invalid.
        return {"sectionId": int(match[1]), "blocks": blocks}


def decode(text, repair=False):
    """Read only complete JSON values. Never close strings or infer source IDs."""
    clean = re.sub(r"^\s*```(?:json)?\s*([\s\S]*?)\s*```\s*$", r"\1", text)
    try:
        data = json.loads(clean)
    except json.JSONDecodeError as exc:
        message = f"$ line {exc.lineno}, column {exc.colno}: {exc.msg}"
        start = re.match(r'^\s*\{\s*"sections"\s*:\s*\[\s*', clean)
        if not repair or not start:
            return [], [message]
        rows = []
        pos = start.end()
        while pos < len(clean):
            try:
                row, pos = json.JSONDecoder().raw_decode(clean, pos)
            except json.JSONDecodeError:
                partial = fragment(clean[pos:])
                if partial:
                    message += f". Preserved {len(partial['blocks'])} complete blocks from an unfinished section for inspection only."
                    rows.append(partial)
                break
            rows.append(row)
            separator = re.match(r"\s*,\s*", clean[pos:])
            if not separator:
                break
            pos += separator.end()
        return rows, [
            message,
            f"$.sections: extracted {len(rows)} entries. Inspect raw remainder.",
        ]
    if (
        not isinstance(data, dict)
        or list(data) != ["sections"]
        or not isinstance(data["sections"], list)
    ):
        return [], [
            "$.sections: expected one object containing only the sections array."
        ]
    return data["sections"], []


def inspect_rows(rows, expected, errors):
    ids = [r.get("sectionId") if isinstance(r, dict) else None for r in rows]
    known = [n for n in ids if type(n) is int and n in expected]
    if ids != expected:
        errors.append(
            f"$.sections: expected {expected}, received {ids}. Missing {[n for n in expected if n not in known]}."
        )
    order = [expected.index(n) for n in known]
    if order != sorted(order):
        errors.append("$.sections: reordered sections. Restore source order.")
        return {}
    valid = {}
    seen = set()
    for i, row in enumerate(rows):
        path = f"$.sections[{i}]"
        key = ids[i]
        if type(key) is not int or key not in expected or known.count(key) != 1:
            errors.append(f"{path}.sectionId: unexpected or duplicate ID {key}.")
            continue
        try:
            section = Section.model_validate(row)
        except ValidationError as exc:
            for error in exc.errors(include_input=False):
                loc = "".join(
                    f"[{n}]" if isinstance(n, int) else "." + n for n in error["loc"]
                )
                errors.append(f"{path}{loc}: {error['msg']}")
            continue
        if section.continuation:
            errors.append(f"{path}.continuation: provider marked section unfinished.")
            continue
        duplicates = False
        local = set()
        for j, b in enumerate(section.blocks):
            if b.id in local or b.id in seen:
                errors.append(f"{path}.blocks[{j}].id: duplicate block ID {b.id}.")
                duplicates = True
            local.add(b.id)
        if not duplicates:
            seen.update(local)
            valid[key] = (path, section.model_dump(by_alias=True))
    return valid


def unpack(text, expected):
    rows, errors = decode(text)
    valid = inspect_rows(rows, expected, errors)
    require(valid or not errors, " ".join(errors))
    return {key: data for key, (_, data) in valid.items()}


def check_links(section, data, language, mode, path):
    ids = [r["sourceId"] for r in section["rows"]]
    languages = {"en", "or"} if language == "both" else {language}
    mapped = set()
    errors = []
    for j, sid in enumerate(data["unresolved"]):
        if sid not in ids:
            errors.append(f"{path}.unresolved[{j}]: unknown source {sid}.")
    for i, b in enumerate(data["blocks"]):
        prefix = f"{path}.blocks[{i}]"
        for lang, copy in b["content"].items():
            if (copy is not None) != (lang in languages):
                errors.append(
                    f"{prefix}.content.{lang}: expected {'text variant' if lang in languages else 'null'}."
                )
        for j, name in enumerate(b["visualRefs"]):
            if name not in section["assets"]:
                errors.append(f"{prefix}.visualRefs[{j}]: unknown attachment {name}.")
        for j, sid in enumerate(b["sourceIds"]):
            if sid not in ids:
                errors.append(f"{prefix}.sourceIds[{j}]: unexpected source {sid}.")
        if b["origin"] == "source":
            mapped.update(b["sourceIds"])
    missing = [n for n in ids if n not in mapped]
    if missing and mode != "Academic Verification":
        errors.append(f"{path}.blocks: missing source coverage {missing}.")
    return errors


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
