import hashlib

from . import pipeline, profiles
from .database import ROOT, require
from .processing import preference

MODES = [
    "Teacher Master",
    "Student Detailed",
    "Quick Revision",
    "Examination Practice",
    "Conceptual Odia Translation",
    "Academic Verification",
    "Missing Content Repair",
]
DEFAULTS = {
    "mode": MODES[0],
    "language": "en",
    "budget": "12000",
    "output": "6000",
    "limit": "5",
    "repairs": "1",
    "images": "crops",
}


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def settings(db):
    return {
        **{k: preference(db, k, v) for k, v in DEFAULTS.items()},
        "profile": profiles.settings(db).model_dump(mode="json"),
    }


def save(db, f):
    require(
        f["mode"] in MODES
        and f["language"] in ("en", "or", "both")
        and f["images"] in ("none", "crops", "pages"),
        "Unknown generation setting.",
    )
    for k, low, high in [
        ("budget", 1000, 100000),
        ("output", 250, 50000),
        ("limit", 1, 50),
        ("repairs", 0, 2),
    ]:
        require(low <= int(f[k]) <= high, f"{k} must be between {low} and {high}")
    db.executemany(
        "insert or replace into preferences values(?,?)", [(k, f[k]) for k in DEFAULTS]
    )


def brief_name(prefs):
    if (
        prefs["mode"] == MODES[0]
        and prefs.get("profile", {}).get("profile_id", "Textbook Master")
        != "Teacher Master"
    ):
        return "Textbook Master"
    return prefs["mode"]


def template(db, mode):
    require(mode in [*MODES, "Textbook Master"], "Unknown prompt")
    saved = db.rows(
        "select body from prompt_versions where mode=? order by id desc limit 1", mode
    )
    return (
        saved[0]["body"]
        if saved
        else (ROOT / "prompts" / (mode.lower().replace(" ", "_") + ".txt")).read_text(
            encoding="utf8"
        )
    )


def estimate(text):
    return (len(text.encode()) + 2) // 3


def units(rows, budget):
    result = []
    current = []
    size = 0
    for r in rows:
        cost = estimate(r["corrected"] or r["original"]) + 100
        if current:
            prev = current[-1]
            together = (
                (
                    r.get("container_id")
                    and r["container_id"] == prev.get("container_id")
                )
                or r["kind"] in ("observation", "conclusion", "figure caption")
                or prev["kind"]
                in (
                    "heading",
                    "subheading",
                    "activity",
                    "experiment",
                    "example",
                    "numerical example",
                    "figure",
                )
            )
            if not together and (
                r["kind"]
                in (
                    "heading",
                    "subheading",
                    "activity",
                    "experiment",
                    "example",
                    "exercise question",
                )
                or size + cost > budget
            ):
                result.append(current)
                current = []
                size = 0
        current.append(r)
        size += cost
    if current:
        result.append(current)
    return result


def plan(db, cid):
    rows = pipeline.eligible(db, cid)
    groups = units(rows, max(250, int(settings(db)["budget"]) - 1800))
    return ",".join(str(group[0]["id"]) for group in groups)


def prepare(db, cid, starts):
    rows = pipeline.eligible(db, cid)
    ids = [r["id"] for r in rows]
    require(
        ids and starts.strip(), "Review or auto-prepare source items before planning."
    )
    boundaries = [int(s.strip()) for s in starts.split(",")]
    require(all(i in ids for i in boundaries), "Use existing source IDs.")
    indices = [ids.index(i) for i in boundaries]
    require(
        indices[0] == 0 and indices == sorted(set(indices)),
        "Start with the first source. Use unique boundaries in reading order.",
    )
    for i, j in zip(indices, indices[1:] + [len(ids)]):
        pipeline.prepare(db, cid, ids[i], ids[j - 1])
    return pipeline.active(db, cid)


def context(db, cid):
    prefs = settings(db)
    name = brief_name(prefs)
    body = template(db, name)
    return {
        "prefs": prefs,
        "depths": profiles.DEPTHS,
        "options": profiles.OPTIONS,
        "resources": profiles.RESOURCES,
        "modes": MODES,
        "brief_name": name,
        "brief": body,
        "brief_id": digest(body)[:10],
        "prompt_history": db.rows(
            "select * from prompt_versions where mode=? order by id desc", name
        ),
        "starts": plan(db, cid) if cid else "",
        "sources": pipeline.eligible(db, cid) if cid else [],
        "active_tasks": pipeline.active(db, cid) if cid else [],
    }
