import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .. import batching, chatgpt, planner, profiles


def digest(data):
    return hashlib.sha256(
        json.dumps(
            data,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode()
    ).hexdigest()


class Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Budget(Frozen):
    requests: int = Field(12, ge=1, le=500)
    daily: int = Field(20, ge=1, le=500)
    session: int = Field(12, ge=1, le=500)
    continuations: int = Field(2, ge=0, le=2)
    repairs: int = Field(2, ge=0, le=2)
    input_tokens: int = Field(12000, ge=1000, le=100000)
    images: int = Field(6, ge=0, le=20)
    minutes: int = Field(120, ge=1, le=1440)
    failures: int = Field(3, ge=1, le=10)
    concurrency: Literal[1] = 1


PRESETS = {
    "Balanced": Budget(),
    "Cautious": Budget(
        requests=1,
        daily=1,
        session=1,
        continuations=0,
        repairs=0,
        minutes=15,
        failures=1,
    ),
}


class Schedule(Frozen):
    zone: str = Field("Asia/Kolkata", max_length=64)
    start: int = Field(0, ge=0, le=4102444800)
    begin: int = Field(0, ge=0, lt=1440)
    end: int = Field(0, ge=0, lt=1440)
    resume: bool = False
    awake: bool = False
    battery: bool = False


class Plan(Frozen):
    version: Literal[1] = 1
    name: str = Field("Private teaching drafts", min_length=1, max_length=100)
    books: tuple[int, ...] = Field(min_length=1, max_length=50)
    chapters: tuple[str, ...] = Field((), max_length=500)
    section: int = Field(0, ge=0)
    scope: Literal["All", "Missing", "Failed", "Changed"] = "All"
    task: Literal[
        "Lesson",
        "English then Odia",
        "Prepare",
        "Validate",
        "Continue",
        "Repair",
        "Translate",
        "Practice",
        "Revision",
        "Teacher resources",
        "Academic audit",
        "Export",
    ] = "Lesson"
    language: Literal["en", "or", "both"] = "en"
    depth: str = "Textbook Master"
    audience: Literal["Classroom", "Teacher", "Student"] = "Classroom"
    additions: tuple[str, ...] = ()
    strategy: str = "Balanced"
    effort: str = "low"
    images: Literal["original", "efficient", "none"] = "original"
    format: Literal["native", "prompt"] = "native"
    budget: Budget = Budget()
    schedule: Schedule = Schedule()
    priority: int = Field(0, ge=0, le=3)
    hours: int = Field(24, ge=1, le=168)

    @model_validator(mode="after")
    def valid(self):
        if (
            self.strategy not in batching.STRATEGIES
            or self.effort not in chatgpt.EFFORTS
            or self.depth not in profiles.DEPTHS
            or set(self.additions) - profiles.OPTIONS.keys()
        ):
            raise ValueError("Choose supported teaching settings.")
        if self.task == "English then Odia" and (
            self.language != "en" or self.depth == "Quick Revision"
        ):
            raise ValueError(
                "Choose English and a core teaching profile for English then Odia."
            )
        if self.section and len(self.chapters) != 1:
            raise ValueError("Select one chapter for a section.")
        return self

    @property
    def external(self):
        return self.task not in ("Prepare", "Validate", "Export")

    def stage_plan(self, stage):
        if self.task == "English then Odia":
            return self.model_copy(
                update={"task": "Translate" if stage == "Translate" else "Lesson"}
            )
        return self

    def settings(self):
        mode = {"Translate": planner.MODES[4], "Repair": planner.MODES[6]}.get(
            self.task, planner.MODES[0]
        )
        profile = profiles.Profile(
            profile_id=self.depth,
            audience=self.audience,
            enabled=self.additions,
            resource=self.task if self.task in profiles.RESOURCES else "Core lesson",
        )
        return {
            **planner.DEFAULTS,
            **batching.DEFAULTS,
            "mode": mode,
            "language": "both" if self.task == "Translate" else self.language,
            "profile": profile.model_dump(mode="json"),
            "strategy": self.strategy,
            "images": self.images,
            "format": self.format,
            "effort": self.effort,
            "budget": str(self.budget.input_tokens),
            "limit": str(self.budget.requests),
        }
