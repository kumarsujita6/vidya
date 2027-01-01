import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from .database import ROOT, require

SCHEMA = json.loads(
    (ROOT.parent / "schemas/chapter-v1.json").read_text(encoding="utf8")
)
TYPES = SCHEMA["properties"]["blocks"]["items"]["properties"]["type"]["enum"]
MAX_BYTES = 2 * 1024 * 1024
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Identifier = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]
Language = Literal["en", "or"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Copy(Strict):
    text: Text
    choices: list[Text] = Field(default_factory=list)
    rows: list[list[Text]] = Field(default_factory=list)


class TeachingBlock(Strict):
    id: Identifier
    type: Text
    sourceIds: list[int] = Field(min_length=1)
    content: dict[Language, Copy] = Field(min_length=1)
    correct: int | None = None
    shared: Text | None = None


class Response(Strict):
    taskId: int
    chapterId: Identifier
    blocks: list[TeachingBlock] = Field(min_length=1)


def validate_response(raw, task):
    response = Response.model_validate_json(raw)
    require(
        response.taskId == task["id"] and response.chapterId == task["chapter"],
        "Use the taskId and chapterId shown in this package.",
    )
    allowed = {sid: n for n, sid in enumerate(json.loads(task["sources"]))}
    seen = {"resume"}
    previous = -1
    blocks = response.blocks
    for i, b in enumerate(blocks):
        require(
            b.id not in seen, f"blocks[{i}].id: Duplicate or reserved block ID: {b.id}"
        )
        seen.add(b.id)
        require(b.type in TYPES, f"blocks[{i}].type: {b.id}: unsupported type {b.type}")
        require(
            len(set(b.sourceIds)) == len(b.sourceIds),
            f"blocks[{i}].sourceIds: {b.id}: duplicate source ID",
        )
        for j, sid in enumerate(b.sourceIds):
            require(
                sid in allowed,
                f"blocks[{i}].sourceIds[{j}]: {b.id}: source {sid} outside selected task",
            )
            pos = allowed[sid]
            require(
                pos >= previous,
                f"blocks[{i}].sourceIds[{j}]: {b.id}: out-of-order mapping for source {sid}",
            )
            previous = pos
        copies = list(b.content.values())
        if b.type == "question":
            require(
                i + 1 < len(blocks)
                and blocks[i + 1].type == "answer"
                and blocks[i + 1].content.keys() == b.content.keys(),
                f"blocks[{i}].type: {b.id}: follow with a matching answer",
            )
            n = len(copies[0].choices)
            require(
                n >= 2
                and all(len(c.choices) == n for c in copies)
                and b.correct is not None
                and 0 <= b.correct < n,
                f"blocks[{i}].correct: {b.id}: check choices and zero-based correct index",
            )
        else:
            require(
                b.correct is None and not any(c.choices for c in copies),
                f"blocks[{i}].correct: {b.id}: only questions take choices",
            )
        if b.type == "answer":
            require(
                i and blocks[i - 1].type == "question",
                f"blocks[{i}].type: {b.id}: orphan answer",
            )
        if b.type == "table":
            sizes = {(len(c.rows), len(row)) for c in copies for row in c.rows}
            require(
                all(c.rows and c.rows[0] for c in copies) and len(sizes) == 1,
                f"blocks[{i}].content: {b.id}: table rows must be rectangular and aligned",
            )
        else:
            require(
                not any(c.rows for c in copies),
                f"blocks[{i}].content: {b.id}: rows require a table",
            )
        if b.type == "expression":
            require(b.shared, f"blocks[{i}].shared: {b.id}: supply a shared expression")
    return response.model_dump(exclude_none=True, exclude_defaults=True)
