"""Keep source sections independent while planning related, bounded inference calls."""

import re

from . import chatgpt, planner, profiles
from . import compile_lesson as lesson
from .database import require

STRATEGIES = {"Conservative": 0.65, "Balanced": 1.0, "Maximum detail": 0.5}
DEFAULTS = {
    "strategy": "Balanced",
    "limit": "1",
    "images": "original",
    "format": "native",
    "effort": "low",
    "model": chatgpt.ASTRA,
}


def settings(db):
    from .processing import preference

    return {
        **planner.settings(db),
        **{k: preference(db, "direct_" + k, v) for k, v in DEFAULTS.items()},
    }


def configure(db, f):
    require(
        f["strategy"] in STRATEGIES
        and 1 <= int(f["limit"]) <= 25
        and f["images"] in ("none", "original", "efficient")
        and f["format"] in ("native", "prompt")
        and f["effort"] in chatgpt.EFFORTS
        and f["model"] == chatgpt.ASTRA,
        "Invalid direct plan settings.",
    )
    if "profile" in f:
        profiles.save(db, f)
        if "task_mode" in f:
            require(
                f["task_mode"] in planner.MODES
                and f["language"] in ("en", "or", "both"),
                "Check task or language.",
            )
            db.executemany(
                "insert or replace into preferences values(?,?)",
                [("mode", f["task_mode"]), ("language", f["language"])],
            )
    db.executemany(
        "insert or replace into preferences values(?,?)",
        [("direct_" + k, f[k]) for k in DEFAULTS],
    )


def depth(s, language, mode):
    cost = 0
    for r in s["data"]["sources"]:
        cost += 80 + lesson.tokens(r.get("txt", "")) * 2
        if r["t"] in (
            "experiment",
            "activity",
            "table",
            "figure",
            "equation",
            "numerical example",
            "example",
        ):
            cost += 220
    return round(
        cost
        * (1.8 if language == "both" else 1.2 if language == "or" else 1)
        * (0.65 if mode == "Quick Revision" else 1)
    )


def connection(a, b):
    last, first = a["rows"][-1], b["rows"][0]
    if last["order"] + 1 != first["order"]:
        return "break"
    x, y = last["type"], first["type"]
    if (
        (first.get("linked") and first["linked"] in {r["sourceId"] for r in a["rows"]})
        or y in ("observation", "conclusion", "figure caption", "answer", "solution")
        or (
            x
            in (
                "activity",
                "experiment",
                "example",
                "numerical example",
                "equation",
                "figure",
            )
            and y == "paragraph"
        )
    ):
        return "bound"
    if (
        a.get("boundary", {}).get("bind_right")
        or b.get("boundary", {}).get("bind_left")
    ) and y not in ("activity", "experiment", "exercise question"):
        return "bound"
    if y in ("activity", "experiment", "exercise question", "numerical example"):
        return "break"
    if last.get("section") != first.get("section"):
        return "break"
    if first.get("section"):
        return "related"
    start = first["text"].strip().lstrip("‘“")
    if start[:1].islower() and last["page"] + 1 >= first["page"]:
        return "related"
    if y in ("heading", "subheading"):
        return "break"

    def words(s):
        return set(re.findall(r"\w{5,}", s.casefold())) - {
            "about",
            "their",
            "there",
            "these",
            "would",
            "which",
            "could",
            "other",
            "where",
            "think",
            "things",
        }

    if len(words(last["text"]) & words(first["text"])) >= 2:
        return "related"
    return "break"


def fingerprint(plan, ref, prefs, sections):
    return planner.digest(
        lesson.compact(
            [
                chatgpt.PROVIDER,
                ref,
                prefs["model"],
                prefs["effort"],
                prefs["format"],
                plan["mode"],
                plan["language"],
                plan["version"],
                plan["prompt"],
                [d["sha"] for d in plan["images"].values()],
                [
                    (s["checksum"], s["base"], [r["revision"] for r in s["rows"]])
                    for s in sections
                ],
            ]
        )
    )


def plan(db, sections, prefs, ref):
    strategy = STRATEGIES[prefs["strategy"]]
    lang = (
        "both" if prefs["mode"] == "Conceptual Odia Translation" else prefs["language"]
    )
    for s in sections:
        s["depth"] = depth(s, lang, prefs["mode"])
    groups = []
    for s in sections:
        link = connection(groups[-1][-1], s) if groups else "break"
        # Historical ownership is immutable. Preserve context on both sides
        # rather than joining a chain of entire tasks into an oversized call.
        if (
            link == "bound"
            and s.get("boundary")
            and len(groups[-1]) >= 4
            and not s["rows"][0].get("linked")
        ):
            link = "break"
        if link == "bound":
            groups[-1].append(s)
        else:
            groups.append([s])

    def compile(group):
        p = lesson.compile_request(db, group, prefs)
        p["depth"] = sum(s["depth"] for s in group)
        p["estimated"] = p["source"] + p["overhead"]
        p["fingerprint"] = fingerprint(p, ref, prefs, group)
        p["pages"] = sorted({r["page"] for s in group for r in s["rows"]})
        p["large"] = p["depth"] > int(prefs["output"])
        p["over"] = p["estimated"] > int(prefs["budget"])
        return p

    batches = []
    for group in groups:
        if batches and connection(batches[-1][-1], group[0]) == "related":
            trial = compile(batches[-1] + group)
            if (
                not trial["over"]
                and trial["depth"] <= int(prefs["output"]) * strategy
                and len(trial["images"]) <= 6 * strategy
                and trial["image_bytes"] < 12_000_000 * strategy
            ):
                batches[-1].extend(group)
                continue
        batches.append(group)
    return [compile(g) for g in batches]
