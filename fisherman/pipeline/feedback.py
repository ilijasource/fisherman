"""Learn from the jobs you release.

Every time you release (hide) a job, or mark it "not interested", Fisherman
notes which of your titles it matched. If a title keeps bringing jobs you
release and none you save, it suggests unticking that title. Nothing changes
until you say so, and "Keep" stops the suggestion from coming back.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from ..models import Job, Profile, iso, utcnow

WINDOW_DAYS = 30
MIN_RELEASES = 3
POSITIVE = {"saved", "applied", "interview", "offer"}
NEGATIVE = {"hidden", "not_interested"}


def record_release(state: dict, job: Job, now: Optional[datetime] = None) -> None:
    """Call when a job leaves as released (status 'hidden')."""
    if not job.title_match:
        return
    now = now or utcnow()
    fb = state.setdefault("feedback", {})
    dates = fb.setdefault(job.title_match, {}).setdefault("released", [])
    dates.append(iso(now))
    keep_after = now - timedelta(days=WINDOW_DAYS * 2)
    fb[job.title_match]["released"] = [d for d in dates if datetime.fromisoformat(d) >= keep_after]


def tally(state: dict, jobs: dict[str, Job], now: Optional[datetime] = None) -> dict[str, dict]:
    """Per title: released and saved/applied counts in the last 30 days."""
    now = now or utcnow()
    since = now - timedelta(days=WINDOW_DAYS)
    out: dict[str, dict] = {}
    for title, data in state.get("feedback", {}).items():
        n = sum(1 for d in data.get("released", []) if datetime.fromisoformat(d) >= since)
        out.setdefault(title, {"released": 0, "kept": 0})["released"] += n
    for j in jobs.values():
        if not j.title_match:
            continue
        row = out.setdefault(j.title_match, {"released": 0, "kept": 0})
        changed = datetime.fromisoformat(j.status_updated) if j.status_updated else None
        if j.status in POSITIVE:
            row["kept"] += 1
        elif j.status == "not_interested" and changed and changed >= since:
            row["released"] += 1
    return out


def suggestions(profile: Profile, state: dict, jobs: dict[str, Job], now: Optional[datetime] = None) -> list[dict]:
    """[{key, title, released, text}] - titles worth unticking."""
    if len(profile.selected_titles) < 2:
        return []
    out = []
    for title, row in tally(state, jobs, now).items():
        key = f"untick:{title}"
        if title not in profile.selected_titles or key in profile.dismissed_suggestions:
            continue
        if row["released"] >= MIN_RELEASES and row["kept"] == 0:
            out.append({"key": key, "title": title, "released": row["released"],
                        "text": f"You released {row['released']} '{title}' jobs in the last {WINDOW_DAYS} days "
                                f"and saved none. Untick this title?"})
    return sorted(out, key=lambda s: -s["released"])


def untick(profile: Profile, title: str) -> None:
    profile.selected_titles = [t for t in profile.selected_titles if t != title]


def keep(profile: Profile, key: str) -> None:
    if key not in profile.dismissed_suggestions:
        profile.dismissed_suggestions.append(key)
