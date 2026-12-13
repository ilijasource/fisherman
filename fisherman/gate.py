"""Decide whether the hourly GitHub Action should run the search now.

GitHub schedules are in UTC and can't follow your timezone, so the workflow
wakes up every hour and this script says "yes" only at your chosen local hour
(and only once per local day). Uses only the standard library, so it runs
before any `pip install`.

Prints `run=true` or `run=false` (appended to $GITHUB_OUTPUT when set).
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

DATA = Path(__file__).resolve().parent.parent / "data"


def _read(name: str) -> dict:
    try:
        return json.loads((DATA / name).read_text(encoding="utf-8")) or {}
    except (OSError, json.JSONDecodeError):
        return {}


def should_run(now_utc: datetime | None = None, profile: dict | None = None, state: dict | None = None) -> bool:
    profile = _read("profile.json") if profile is None else profile
    state = _read("state.json") if state is None else state
    if not profile.get("configured"):
        return False
    tz = ZoneInfo(profile.get("timezone") or "UTC")
    now = (now_utc or datetime.now(timezone.utc)).astimezone(tz)
    if now.hour < int(profile.get("run_hour_local", 6)):
        return False
    last = state.get("last_run")
    if last and datetime.fromisoformat(last).astimezone(tz).date() == now.date():
        return False  # already ran today
    return True


def main() -> int:
    force = os.environ.get("FORCE_RUN", "").lower() in ("1", "true", "yes")
    run = force or should_run()
    line = f"run={'true' if run else 'false'}"
    print(line)
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(line + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
