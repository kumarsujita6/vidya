import json

from ..database import require

WAIT = {"Paused", "Authentication", "Quota", "Provider", "Network", "Attention"}
ACTIVE = {"Queued", "Scheduled", "Running"}
ALLOWED = {
    "Draft": {"Queued", "Scheduled", "Cancelled"},
    "Queued": {"Running", "Scheduled", "Cancelled", *WAIT},
    "Scheduled": {"Queued", "Running", "Cancelled", *WAIT},
    "Running": {"Queued", "Pausing", "Cancelling", "Scheduled", "Completed", *WAIT},
    "Pausing": {"Paused", "Cancelling"},
    "Cancelling": {"Cancelled"},
    **{s: {"Queued", "Cancelled", "Paused"} for s in WAIT},
}
STAGES = (
    "Acquire",
    "Extract",
    "Prepare",
    "Plan",
    "Generate",
    "Translate",
    "Validate",
    "Export",
    "Review",
)
WORK = {
    "Pending": {"Running"},
    "Running": {"Pending", "Blocked", "Done", "Ambiguous"},
    "Blocked": {"Pending"},
    "Ambiguous": {"Pending"},
}


def event(
    db, job, previous, state, reason, now, action="worker", work=None, execution=None
):
    db.add(
        "production_events",
        job=job,
        work=work,
        execution=execution,
        previous=previous,
        state=state,
        reason=reason[:400],
        created=now,
        action=action,
    )


def move(db, job, state, reason, now, action="worker", **fields):
    prior = db.get("production_jobs", job)
    require(
        state in ALLOWED.get(prior["state"], ()) and state != prior["state"],
        "This job changed. Check the latest status.",
    )
    if state == "Running" and not prior["started"]:
        fields["started"] = now
    if state in ("Completed", "Cancelled"):
        fields["finished"] = now
        fields["wake"] = 0
    db.update_row(
        "production_jobs", job, state=state, reason=reason[:400], updated=now, **fields
    )
    event(db, job, prior["state"], state, reason, now, action)


def checkpoint(db, key, state, reason, now, stage=None, result=None, **fields):
    w = db.get("production_work", key)
    stage = stage or w["stage"]
    next_stages = {
        "Acquire": {"Extract"},
        "Extract": {"Prepare"},
        "Prepare": {"Plan"},
        "Plan": {"Generate"},
        "Generate": {"Translate", "Validate"},
        "Translate": {"Validate"},
        "Validate": {"Review"},
    }
    require(
        stage == w["stage"]
        or (w["state"] == "Running" and stage in next_stages.get(w["stage"], set())),
        "Unexpected processing stage.",
    )
    require(
        stage in STAGES and state in WORK.get(w["state"], ()),
        "Invalid chapter transition.",
    )
    if result is not None:
        fields["result"] = json.dumps(result, ensure_ascii=False)
    db.update_row(
        "production_work", key, stage=stage, state=state, reason=reason[:400], **fields
    )
    event(
        db,
        w["job"],
        w["stage"] + " · " + w["state"],
        stage + " · " + state,
        reason,
        now,
        work=key,
    )
