"""The daily run: collect → dedupe → freshness → title → location → save → email.

    python -m fisherman.pipeline.run_daily            # normal run
    python -m fisherman.pipeline.run_daily --dry-run  # don't save or email, just print
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime, timedelta
from typing import Callable

from .. import claude
from ..collectors import ats, discovery, remote_boards
from ..collectors.base import Context, make_http
from ..models import Job, iso, utcnow
from ..setup.strategy import registry
from ..storage import Storage, get_storage
from . import classify_location, dealbreakers, feedback, scheduling, title_match
from .dedupe import dedupe
from .freshness import fill_missing_dates, is_fresh

log = logging.getLogger("fisherman")

BUILTIN: dict[str, Callable[[Context], list[Job]]] = {
    "serper_discovery": discovery.serper_discovery,  # first, so new companies are polled the same day
    "himalayas": remote_boards.himalayas,
    "remotive": remote_boards.remotive,
    "jobicy": remote_boards.jobicy,
    "remoteok": remote_boards.remoteok,
    "weworkremotely": remote_boards.weworkremotely,
    "ats_watchlist": ats.watchlist,
    "adzuna": discovery.adzuna,
}
SECRET_NAMES = ["ANTHROPIC_API_KEY", "SERPER_API_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY",
                "GMAIL_ADDRESS", "GMAIL_APP_PASSWORD"]
FORGET_REJECTED_AFTER_DAYS = 45
SAVED_DESCRIPTION = 2500   # characters of the ad kept in jobs.json (the scan reads the full text)


def search_keywords(selected: list[str], limit: int = 6) -> list[str]:
    """Short search terms for APIs: the title without seniority words, unique."""
    out: list[str] = []
    for t in selected:
        core = title_match.core_of(t)
        if core and core not in out:
            out.append(core)
    return out[:limit]


def niche_collectors(ids: list[str]) -> dict[str, Callable[[Context], list[Job]]]:
    out = {}
    for s in registry().get("niche", []):
        if s["id"] not in ids:
            continue
        sid, typ = s["id"], s.get("type")
        if typ == "rss":
            out[sid] = (lambda ctx, sid=sid, url=s["url"], rem=bool(s.get("remote")):
                        remote_boards.rss_feed(ctx, sid, url, rem))
        elif typ == "hn":
            out[sid] = discovery.hn_whoishiring
        elif typ == "workingnomads":
            out[sid] = remote_boards.workingnomads
    return out


def run(storage: Storage, *, dry_run: bool = False, send_email: bool = True,
        only: list[str] | None = None, force_discovery: bool = False) -> dict:
    profile = storage.load_profile()
    if not profile.configured or not profile.selected_titles:
        print("Profile is not set up yet - open the app and finish the setup wizard first.")
        return {"status": "not_configured"}

    state = storage.load_state()
    if force_discovery:
        state["force_discovery"] = True
    jobs = storage.load_jobs()
    watch = storage.load_watchlist()
    secrets = {k: os.environ.get(k, "") for k in SECRET_NAMES}
    now = utcnow()
    runs: list[dict] = state.setdefault("runs", [])

    http = make_http()
    ctx = Context(profile=profile, http=http, keywords=search_keywords(profile.selected_titles),
                  watchlist=watch, state=state, secrets=secrets, max_age_days=profile.max_age_days, now=now)

    collectors = {k: v for k, v in BUILTIN.items() if k not in profile.disabled_sources}
    collectors.update(niche_collectors(profile.niche_sources))
    if only:
        collectors = {k: v for k, v in collectors.items() if k in only}
    # Quiet sources (nothing kept in 30 days) only run once a week.
    sleeping = [k for k in collectors if not scheduling.source_due(k, runs, profile, now)]
    collectors = {k: v for k, v in collectors.items() if k not in sleeping}

    rules = title_match.TitleRules(profile.selected_titles, profile.title_groups.negative_keywords)

    # ---- 1. collect -------------------------------------------------------
    raw: list[Job] = []
    origin: dict[str, str] = {}                      # job id -> collector name
    per_source: dict[str, dict] = {}
    health = state.setdefault("source_health", {})
    for name, fn in collectors.items():
        try:
            found = fn(ctx)
            health[name] = {"count": len(found), "error": "", "at": iso(now)}
            per_source[name] = {"collected": len(found), "title": 0, "kept": 0, "undated": 0, "error": ""}
            for j in found:
                origin.setdefault(j.id, name)
            raw += found
            log.info("%-18s %4d jobs", name, len(found))
        except Exception as e:  # noqa: BLE001 - a broken source must not stop the run
            err = f"{type(e).__name__}: {str(e)[:200]}"
            health[name] = {"count": 0, "error": err, "at": iso(now)}
            per_source[name] = {"collected": 0, "title": 0, "kept": 0, "undated": 0, "error": err}
            log.warning("%-18s FAILED: %s", name, e)

    # Title check on everything collected (cheap rules): per-source quality, and
    # which watched companies still post jobs that fit you.
    title_hit: set[str] = set()
    for j in raw:
        if j.id in title_hit or not j.title:
            continue
        if rules.check(j.title)[0] == "match":
            title_hit.add(j.id)
            if origin.get(j.id) in per_source:
                per_source[origin[j.id]]["title"] += 1
            key = ctx.origin.get(j.id)
            if key and key in watch:
                watch[key].last_match_at = iso(now)

    stats = {"collected": len(raw)}
    dropped = {"title": 0, "too_old": 0, "location": 0}

    # ---- 2. skip known / hidden / previously rejected ----------------------
    rejected: dict[str, str] = state.setdefault("rejected", {})
    hidden: list[str] = state.setdefault("hidden", [])
    skip = set(jobs) | set(rejected) | set(hidden)
    fresh_raw = [j for j in raw if j.title and j.url and j.id not in skip]
    candidates = dedupe(fresh_raw, jobs)
    stats["new_unique"] = len(candidates)

    def reject(j: Job, why: str) -> None:
        rejected[j.id] = iso(now)
        dropped[why] += 1

    # Cheap early cut: jobs whose source date is already too old (undated ones wait for step 4).
    dated_ok = []
    for j in candidates:
        (dated_ok.append(j) if (not j.posted_at or is_fresh(j, profile.max_age_days)) else reject(j, "too_old"))
    candidates = dated_ok

    # ---- 3. title ------------------------------------------------------------
    matched, borderline = [], []
    for j in candidates:
        verdict, title = rules.check(j.title)
        if verdict == "match":
            j.title_match = title
            matched.append(j)
        elif verdict == "borderline":
            j.title_match = title
            borderline.append(j)
        else:
            reject(j, "title")
    if borderline and claude.available():
        decided = title_match.ai_decide(borderline, profile.selected_titles)
        for j in borderline:
            if decided.get(j.id):
                j.title_match = decided[j.id]
                matched.append(j)
            else:
                reject(j, "title")
    else:
        for j in borderline:
            reject(j, "title")
    stats["title_matched"] = len(matched)

    # ---- 4. freshness (≤ N days) ------------------------------------------
    fill_missing_dates(matched, http)
    fresh = []
    for j in matched:
        (fresh.append(j) if is_fresh(j, profile.max_age_days) else reject(j, "too_old"))
    stats["fresh"] = len(fresh)

    # ---- 5. location / work type -------------------------------------------
    loc_rules = classify_location.LocationRules(profile.location)
    keep, unclear = [], []
    for j in fresh:
        v = loc_rules.classify(j)
        if v == "eligible":
            j.eligible = True
            keep.append(j)
        elif v == "unclear":
            unclear.append(j)
        else:
            reject(j, "location")
    if unclear:
        decided = classify_location.ai_decide(unclear, profile.location) if claude.available() else {}
        for j in unclear:
            verdict = decided.get(j.id)
            if verdict is True:
                j.eligible = True
                keep.append(j)
            elif verdict is False:
                reject(j, "location")
            else:  # nobody could decide: show it, flagged
                j.eligible = True
                j.needs_review = True
                j.match_reason = j.match_reason or "Location unclear - please check"
                keep.append(j)
    stats["new_matches"] = len(keep)

    # ---- 6. deal-breaker flags (never drop a job) --------------------------
    flag_counts: dict[str, int] = {}
    for j in keep:
        j.flags = dealbreakers.scan(j, profile)
        for f in j.flags:
            flag_counts[f.kind] = flag_counts.get(f.kind, 0) + 1
        j.description = j.description[:SAVED_DESCRIPTION]
        src = per_source.get(origin.get(j.id, ""))
        if src is not None:
            src["kept"] += 1
            if j.date_source == "first_seen":
                src["undated"] += 1
    stats["flagged"] = sum(1 for j in keep if j.flags)

    # ---- 7. merge + housekeeping -------------------------------------------
    for j in keep:
        jobs[j.id] = j
    cutoff = now - timedelta(days=profile.max_age_days)
    for jid, j in list(jobs.items()):
        if j.status == "hidden":
            feedback.record_release(state, j, now)
            hidden.append(jid)
            del jobs[jid]
        elif j.status == "new" and datetime.fromisoformat(j.effective_date) < cutoff:
            rejected[jid] = iso(now)  # expired, never re-add
            del jobs[jid]
    forget_before = now - timedelta(days=FORGET_REJECTED_AFTER_DAYS)
    state["rejected"] = {k: v for k, v in rejected.items() if datetime.fromisoformat(v) >= forget_before}
    state["hidden"] = sorted(set(hidden))
    state["last_run"] = iso(now)
    state["last_stats"] = stats
    scheduling.add_run(state, {
        "at": iso(now), "stages": dict(stats), "sources": per_source, "sleeping": sleeping,
        "dropped": dropped, "flags": flag_counts,
        "undated": sum(1 for j in keep if j.date_source == "first_seen"),
        "companies_polled": sum(1 for c in watch.values() if c.last_polled == iso(now)),
        "companies_sleeping": sum(1 for c in watch.values() if scheduling.company_sleeping(c, profile, now)),
    })

    log.info("stats: %s", stats)
    if dry_run:
        for j in keep[:40]:
            print(f"  + [{j.work_type:7}] {j.title} @ {j.company} | {j.location_scope} | {j.source} | {j.effective_date[:10]}"
                  + (f" | flags: {', '.join(f.kind for f in j.flags)}" if j.flags else ""))
        return {"status": "dry_run", "stats": stats, "new": keep}

    storage.save_watchlist(watch, "Daily run: watchlist")
    storage.save_jobs(jobs, f"Daily run: +{len(keep)} jobs")
    storage.save_state(state, "Daily run: state")

    if send_email and keep and profile.email_to:
        from ..notify.email_digest import send_digest
        try:
            send_digest(profile, keep, secrets)
            stats["emailed"] = len(keep)
        except Exception as e:  # noqa: BLE001
            log.error("Email digest failed: %s", e)
    return {"status": "ok", "stats": stats, "new": keep}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Fisherman daily job search")
    p.add_argument("--dry-run", action="store_true", help="collect and filter, but don't save or email")
    p.add_argument("--no-email", action="store_true")
    p.add_argument("--only", help="comma-separated source ids to run (for testing)")
    p.add_argument("--force-discovery", action="store_true", help="run Serper discovery even if it ran this week")
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    res = run(get_storage(), dry_run=a.dry_run, send_email=not a.no_email,
              only=a.only.split(",") if a.only else None, force_discovery=a.force_discovery)
    print(res.get("stats", res.get("status")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
