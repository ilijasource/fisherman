"""Quiet sources and companies are checked once a week instead of every day.

* A job source "sleeps" when it found nothing you kept in the last 30 days
  (and Fisherman has at least 14 runs of history to judge by). A sleeping
  source still runs once every 7 days, and wakes up the day it finds a match.
* A watched company sleeps when none of its jobs matched your titles for 60
  days (and it was added more than 60 days ago). It is then polled weekly.
* Anything in ``profile.always_daily`` (source id, or "ats:slug" for a
  company) never sleeps.

Everything is worked out from the run history in state.json, so the rules
need no extra storage and change nothing you saved.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from ..models import Profile, WatchCompany, utcnow

QUIET_DAYS = 30
MIN_RUNS = 14
WEEK = timedelta(days=6, hours=12)       # a little under 7 days, so the run hour can drift
COMPANY_QUIET_DAYS = 60
NEVER_SLEEP = {"serper_discovery", "ats_watchlist"}   # these have their own weekly / per-company rules
KEEP_RUNS = 90


def _dt(value: Optional[str]) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(value) if value else None
    except ValueError:
        return None


def source_sleeping(name: str, runs: list[dict], profile: Profile, now: Optional[datetime] = None) -> bool:
    if name in NEVER_SLEEP or name in profile.always_daily:
        return False
    now = now or utcnow()
    since = now - timedelta(days=QUIET_DAYS)
    window = [r for r in runs if (_dt(r.get("at")) or now) >= since]
    if len(window) < MIN_RUNS:
        return False                                     # not enough history to judge
    ran = [r for r in runs if name in r.get("sources", {})]
    first = _dt(ran[0].get("at")) if ran else None
    if first is None or first > since:
        return False                                     # new source: give it 30 days
    kept = sum(r["sources"][name].get("kept", 0) for r in window if name in r.get("sources", {}))
    return kept == 0


def last_ran(name: str, runs: list[dict]) -> Optional[datetime]:
    for r in reversed(runs):
        if name in r.get("sources", {}):
            return _dt(r.get("at"))
    return None


def source_due(name: str, runs: list[dict], profile: Profile, now: Optional[datetime] = None) -> bool:
    """Should this source run today?"""
    now = now or utcnow()
    if not source_sleeping(name, runs, profile, now):
        return True
    last = last_ran(name, runs)
    return last is None or now - last >= WEEK


def company_sleeping(c: WatchCompany, profile: Profile, now: Optional[datetime] = None) -> bool:
    if c.key in profile.always_daily:
        return False
    now = now or utcnow()
    quiet = timedelta(days=COMPANY_QUIET_DAYS)
    added = _dt(c.added) or now
    if now - added < quiet:
        return False
    last_match = _dt(c.last_match_at)
    return last_match is None or now - last_match >= quiet


def company_due(c: WatchCompany, profile: Profile, now: Optional[datetime] = None) -> bool:
    now = now or utcnow()
    if not company_sleeping(c, profile, now):
        return True
    last = _dt(c.last_polled)
    return last is None or now - last >= WEEK


def add_run(state: dict, record: dict) -> None:
    runs = state.setdefault("runs", [])
    runs.append(record)
    del runs[:-KEEP_RUNS]
