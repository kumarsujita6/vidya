import json
import threading
import time
from dataclasses import dataclass
from uuid import uuid4

from ..database import require
from . import state
from .models import Plan


@dataclass
class Step:
    stage: str
    reason: str
    status: str = "Pending"
    result: dict | None = None
    wait: str = ""
    wake: int = 0
    failures: int | None = None


def config(job):
    return Plan.model_validate(json.loads(job["config"])["plan"])


def settle(db, job, now):
    row = db.get("production_jobs", job)
    if row["state"] == "Cancelling":
        state.move(
            db,
            job,
            "Cancelled",
            "No more work. Check history for requests already sent.",
            now,
        )
    elif row["state"] == "Pausing":
        state.move(db, job, "Paused", "Stopped at checkpoint.", now)
    elif row["state"] == "Running":
        pending = db.rows(
            "select wake from production_work where job=? and state='Pending' order by wake limit 1",
            job,
        )
        if pending:
            wake = pending[0]["wake"]
            state.move(
                db,
                job,
                "Scheduled" if wake > now else "Queued",
                "Waiting for the next eligible step.",
                now,
                wake=wake,
            )
        elif db.rows(
            "select id from production_work where job=? and state!='Done'", job
        ):
            state.move(db, job, "Attention", "Check unfinished chapters.", now)
        else:
            state.move(
                db,
                job,
                "Completed",
                "Job finished. Publication requires separate approval.",
                now,
            )


def recover(db, now):
    if db.rows("select id from production_lease where expires>?", now):
        return False
    db.execute("delete from production_lease")
    for w in db.rows("select * from production_work where state='Running'"):
        for a in db.rows(
            "select * from production_attempts where work=? and state in ('Reserved','Dispatching')",
            w["id"],
        ):
            call = db.get("plan_calls", a["request"])
            status = (
                "Abandoned"
                if a["state"] == "Reserved"
                else "Ambiguous"
                if call["state"] in ("Running", "Ambiguous")
                else call["state"]
            )
            db.update_row("production_attempts", a["id"], state=status)
        unknown = db.rows(
            "select id from production_attempts where work=? and state='Ambiguous'",
            w["id"],
        )
        state.checkpoint(
            db,
            w["id"],
            "Ambiguous" if unknown else "Pending",
            "Interrupted. Inspect retained output before retry."
            if unknown
            else "Checkpoint restored.",
            now,
        )
    for row in db.rows(
        "select * from production_jobs where state in ('Running','Pausing','Cancelling')"
    ):
        if row["state"] == "Running" and not config(row).schedule.resume:
            state.move(db, row["id"], "Paused", "Restarted. Resume explicitly.", now)
        else:
            settle(db, row["id"], now)
    return True


class Worker:
    def __init__(self, sessions, clock=time.time):
        self.sessions = sessions
        self.store = sessions.store
        self.clock = clock
        self.owner = uuid4().hex
        self.shutdown = threading.Event()
        self.signal = threading.Event()
        self.stop = threading.Event()
        self.current = None
        self.thread = threading.Thread(target=self.loop, daemon=True, name="production")

    def now(self):
        return int(self.clock())

    def start(self):
        self.thread.start()

    def close(self):
        self.shutdown.set()
        self.signal.set()
        self.stop.set()
        if self.thread.is_alive():
            self.thread.join()

    def loop(self):
        from .backups import daily

        last = 0
        warned = 0
        while not self.shutdown.is_set():
            try:
                if self.now() - last > 3600:
                    last = self.now()
                    daily(self.store, last)
                if self.tick():
                    continue
            except Exception:  # noqa: BLE001 - keep the scheduler alive without disclosing input
                import logging

                if self.now() - warned >= 300:
                    logging.getLogger("studio").warning(
                        "Production checkpoint unavailable. Check disk and database."
                    )
                    warned = self.now()
            self.signal.wait(3)
            self.signal.clear()

    def pulse(self, finished):
        while not finished.wait(10):
            with self.store.transaction(True) as db:
                if not db.execute(
                    "update production_lease set heartbeat=?,expires=? where owner=? and expires>?",
                    (self.now(), self.now() + 90, self.owner, self.now()),
                ).rowcount:
                    self.stop.set()
                    return

    def claim(self, db, now):
        from .scheduler import gate

        if not recover(db, now):
            return
        for j in db.rows(
            "select * from production_jobs where state in ('Queued','Scheduled') and wake<=? order by turns-priority*3,updated,id",
            now,
        ):
            job = j["id"]
            plan = config(j)
            if not gate(db, j, plan, now):
                continue
            ready = db.rows(
                "select * from production_work where job=? and state='Pending' and wake<=? order by id limit 1",
                job,
                now,
            )
            state.move(
                db,
                job,
                "Running",
                "Production started" if not j["started"] else "Continuing production",
                now,
                turns=j["turns"] + 1,
            )
            if not ready:
                settle(db, job, now)
                continue
            w = ready[0]
            db.add(
                "production_lease",
                id=1,
                owner=self.owner,
                work=w["id"],
                heartbeat=now,
                expires=now + 90,
            )
            state.checkpoint(db, w["id"], "Running", "Step started", now)
            self.current = job
            self.stop = threading.Event()
            return w, plan

    def tick(self):
        from .execution import execute
        from .scheduler import awake, backoff

        with self.store.transaction() as db:
            if not db.rows(
                "select id from production_jobs where state in ('Running','Pausing','Cancelling') or (state in ('Queued','Scheduled') and wake<=?) limit 1",
                self.now(),
            ):
                return False
        with self.store.transaction(True) as db:
            claim = self.claim(db, self.now())
        if not claim:
            return False
        w, plan = claim
        started = self.clock()
        finished = threading.Event()
        threading.Thread(target=self.pulse, args=(finished,), daemon=True).start()
        try:
            with awake(plan.schedule.awake):
                step = execute(self, w, plan)
        except (ConnectionError, TimeoutError):
            step = Step(
                w["stage"],
                "Network unavailable. Check acquisition.",
                "Pending" if w["retries"] < 2 else "Blocked",
                wake=self.now() + backoff(w["retries"]),
            )
        except ValueError as e:
            step = Step(w["stage"], str(e)[:240], "Blocked")
        except Exception:  # noqa: BLE001 - isolate a failed chapter and redact the cause
            step = Step(
                w["stage"],
                "Step interrupted. Check evidence and recovery history.",
                "Blocked",
            )
        finally:
            finished.set()
        now = self.now()
        with self.store.transaction(True) as db:
            require(
                db.rows(
                    "select id from production_lease where owner=? and work=? and expires>?",
                    self.owner,
                    w["id"],
                    now,
                ),
                "Lease changed.",
            )
            job = w["job"]
            if db.rows(
                "select id from production_attempts where work=? and state in ('Dispatching','Reserved')",
                w["id"],
            ):
                db.execute("delete from production_lease")
                recover(db, now)
                return True
            state.checkpoint(
                db,
                w["id"],
                step.status,
                step.reason,
                now,
                step.stage,
                step.result,
                retries=w["retries"] + 1 if step.wake else 0,
                wake=step.wake,
            )
            j = db.get("production_jobs", job)
            db.update_row(
                "production_jobs",
                job,
                run_seconds=j["run_seconds"] + max(0, self.clock() - started),
                failures=j["failures"] if step.failures is None else step.failures,
            )
            if step.wait and j["state"] == "Running":
                state.move(db, job, step.wait, step.reason, now, wake=step.wake)
            else:
                settle(db, job, now)
            db.execute("delete from production_lease where owner=?", (self.owner,))
        self.current = None
        return True
