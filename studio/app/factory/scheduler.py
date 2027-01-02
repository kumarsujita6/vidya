import ctypes
import os
import random
import re
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import state


def local(now, zone):
    if zone == "Asia/Kolkata":
        tz = timezone(timedelta(minutes=330))
    elif zone == "UTC":
        tz = UTC
    else:
        try:
            tz = ZoneInfo(zone)
        except ZoneInfoNotFoundError:
            raise ValueError(
                "Time zone unavailable. Choose Asia/Kolkata or UTC."
            ) from None
    return datetime.fromtimestamp(now, tz)


def due(s, now):
    if s.start > now:
        return s.start
    t = local(now, s.zone)
    m = t.hour * 60 + t.minute
    if (
        s.begin == s.end
        or (s.begin < s.end and s.begin <= m < s.end)
        or (s.begin > s.end and (m >= s.begin or m < s.end))
    ):
        return 0
    return int(
        (
            t.replace(hour=s.begin // 60, minute=s.begin % 60, second=0, microsecond=0)
            + timedelta(days=int(m >= s.begin))
        ).timestamp()
    )


def low():
    if os.name != "nt":
        return False
    status = (ctypes.c_ubyte * 12)()
    return bool(
        ctypes.windll.kernel32.GetSystemPowerStatus(status)
        and status[0] == 0
        and status[2] <= 20
    )


@contextmanager
def awake(enabled):
    active = enabled and os.name == "nt"
    if active:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    try:
        yield
    finally:
        if active:
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)


def gate(db, j, plan, now):
    if plan.external and not db.rows(
        "select id from production_grants where job=? and revoked is null and expires>?",
        j["id"],
        now,
    ):
        state.move(
            db,
            j["id"],
            "Attention",
            "Grant expired or revoked. Preview a new plan.",
            now,
        )
        return False
    wake = due(plan.schedule, now)
    if wake:
        if j["state"] != "Scheduled":
            state.move(
                db,
                j["id"],
                "Scheduled",
                "Waiting for the selected window.",
                now,
                wake=wake,
            )
        else:
            db.update_row("production_jobs", j["id"], wake=wake)
        return False
    if j["run_seconds"] >= plan.budget.minutes * 60 or (
        plan.schedule.battery and low()
    ):
        state.move(
            db,
            j["id"],
            "Paused",
            "Duration reached or battery low. Resume when ready.",
            now,
        )
        return False
    if j["failures"] >= plan.budget.failures:
        state.move(
            db,
            j["id"],
            "Provider",
            "Consecutive failure limit. Check provider before resuming.",
            now,
        )
        return False
    return True


def backoff(n):
    return min(600, 15 * 2 ** min(n, 5) + random.randint(1, 10))


def retry_after(detail):
    match = re.search(r"Retry after ([1-9][0-9]{0,6}) s\.", detail)
    return int(match[1]) if match else None
