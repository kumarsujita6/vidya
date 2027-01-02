"""Versioned teaching preferences independent of the operation and transport."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from .processing import preference

DEPTHS = {
    "Textbook Master": "faithful classroom explanation",
    "Quick Revision": "concise recap of an existing lesson, no coverage claim",
    "Deep Explanation": "explain difficult concepts step by step",
    "Teacher Master": "extended teaching and enrichment",
    "Exam Master": "worked solutions and marking guidance",
}
OPTIONS = {
    "extra_examples": "Extra examples",
    "extra_activities": "Additional activities",
    "teacher_guidance": "Teacher guidance",
    "generated_practice": "Practice",
    "revision": "Revision",
    "exam_guidance": "Exam guidance",
    "common_mistakes": "Common mistakes",
}
RESOURCES = (
    "Core lesson",
    "Practice",
    "Revision",
    "Teacher resources",
    "Academic audit",
)


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    profile_id: Literal[
        "Textbook Master",
        "Quick Revision",
        "Deep Explanation",
        "Teacher Master",
        "Exam Master",
    ] = "Textbook Master"
    profile_version: int = 1
    audience: Literal["Classroom", "Student", "Teacher"] = "Classroom"
    resource: Literal[
        "Core lesson", "Practice", "Revision", "Teacher resources", "Academic audit"
    ] = "Core lesson"
    enabled: tuple[str, ...] = ()
    subject: str = ""
    grade: int = 0
    language: str = "en"
    task: str = "Teacher Master"
    preserve_source_sequence: bool = True
    include_diagram_explanations: bool = True
    include_textbook_questions: bool = True
    include_textbook_solutions: bool = True
    length_policy: str = "Flexible, never truncate assigned ideas"
    supplementary_delivery: str = "Separate on request"

    def snapshot(self):
        return {
            **self.model_dump(mode="json"),
            "explanation_depth": DEPTHS[self.profile_id],
            "require_source_coverage": self.resource == "Core lesson"
            and self.profile_id != "Quick Revision",
            **{"include_" + key: key in self.enabled for key in OPTIONS},
        }


def settings(db):
    saved = preference(db, "teaching_profile", "")
    if saved:
        return Profile.model_validate_json(saved)
    return Profile()


def save(db, f):
    model = Profile(
        profile_id=f["profile"],
        audience=f["audience"],
        resource=f["resource"],
        enabled=tuple(k for k in OPTIONS if f.get(k)),
    )
    db.execute(
        "insert or replace into preferences values('teaching_profile',?)",
        (model.model_dump_json(),),
    )


def resource(prefs):
    opts = prefs.get("profile", {})
    if prefs["mode"] != "Teacher Master":
        return "Core lesson"
    if opts.get("profile_id") == "Quick Revision":
        return "Revision"
    return opts.get("resource", "Core lesson")


def category(block, resource_name="Core lesson"):
    if resource_name != "Core lesson":
        return resource_name
    if block.get("origin") != "enrichment":
        return "Core lesson"
    if block.get("type") in ("question", "answer"):
        return "Practice"
    if block.get("type") in ("example", "worked_example"):
        return "Additional examples"
    if block.get("type") == "revision_point":
        return "Revision"
    return "Teacher resources"


def resolve(prefs, context, language):
    cfg = Profile.model_validate(prefs.get("profile", {}))
    return cfg.model_copy(
        update={
            "subject": context["subject"],
            "grade": int(context.get("grade", 0)),
            "language": language,
            "task": prefs["mode"],
            "resource": resource(prefs),
        }
    ).snapshot()
