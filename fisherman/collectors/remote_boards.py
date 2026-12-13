"""Free remote-job boards with public APIs / feeds."""
from __future__ import annotations

import logging

import feedparser

from ..models import Job
from .base import Context, get_json, parse_date, strip_html

log = logging.getLogger(__name__)


# ---------------------------------------------------------------- Himalayas
def parse_himalayas(data: dict) -> list[Job]:
    out = []
    for j in data.get("jobs", []):
        restrictions = j.get("locationRestrictions") or []
        out.append(Job(
            title=j.get("title", ""),
            company=j.get("companyName", ""),
            url=j.get("applicationLink") or j.get("guid", ""),
            source="himalayas",
            location_raw="Remote - " + ", ".join(restrictions) if restrictions else "Remote - Worldwide",
            description=strip_html(j.get("description") or j.get("excerpt")),
            posted_at=parse_date(j.get("pubDate")),
            remote_hint=True,
            tags=list(j.get("categories") or [])[:8],
            salary=_salary(j.get("minSalary"), j.get("maxSalary"), j.get("currency"), j.get("salaryPeriod")),
        ))
    return out


def himalayas(ctx: Context) -> list[Job]:
    jobs: list[Job] = []
    country = ctx.profile.location.country_code
    for kw in ctx.keywords:
        searches = [{"q": kw, "sort": "recent", "worldwide": "true"}]
        if country:  # also jobs restricted to the user's country (includes region-wide ones)
            searches.append({"q": kw, "sort": "recent", "country": country, "exclude_worldwide": "true"})
        for params in searches:
            jobs += parse_himalayas(get_json(ctx, "https://himalayas.app/jobs/api/search", params=params))
    return jobs


# ---------------------------------------------------------------- Remotive
def parse_remotive(data: dict) -> list[Job]:
    return [Job(
        title=j.get("title", ""),
        company=j.get("company_name", ""),
        url=j.get("url", ""),
        source="remotive",
        location_raw="Remote - " + (j.get("candidate_required_location") or "Worldwide"),
        description=strip_html(j.get("description")),
        posted_at=parse_date(j.get("publication_date")),
        remote_hint=True,
        tags=list(j.get("tags") or [])[:8],
        salary=j.get("salary") or "",
    ) for j in data.get("jobs", [])]


def remotive(ctx: Context) -> list[Job]:
    # Remotive asks API users to keep requests low (a few per day): one call per keyword, max 3.
    jobs: list[Job] = []
    for kw in ctx.keywords[:3]:
        jobs += parse_remotive(get_json(ctx, "https://remotive.com/api/remote-jobs", params={"search": kw, "limit": 100}))
    return jobs


# ---------------------------------------------------------------- Jobicy
def parse_jobicy(data: dict) -> list[Job]:
    return [Job(
        title=j.get("jobTitle", ""),
        company=j.get("companyName", ""),
        url=j.get("url", ""),
        source="jobicy",
        location_raw="Remote - " + (j.get("jobGeo") or "Anywhere"),
        description=strip_html(j.get("jobDescription") or j.get("jobExcerpt")),
        posted_at=parse_date(j.get("pubDate")),
        remote_hint=True,
        tags=list(j.get("jobIndustry") or [])[:8],
        salary=_salary(j.get("salaryMin"), j.get("salaryMax"), j.get("salaryCurrency"), j.get("salaryPeriod")),
    ) for j in data.get("jobs", [])]


def jobicy(ctx: Context) -> list[Job]:
    tag = ",".join(k for k in ctx.keywords[:6] if len(k) >= 2)[:140]
    return parse_jobicy(get_json(ctx, "https://jobicy.com/api/jobs", params={"count": 100, "tag": tag}))


# ---------------------------------------------------------------- Remote OK
def parse_remoteok(data: list) -> list[Job]:
    out = []
    for j in data:
        if not isinstance(j, dict) or "position" not in j:
            continue  # first element is a legal notice
        out.append(Job(
            title=j.get("position", ""),
            company=j.get("company", ""),
            url=j.get("url") or j.get("apply_url", ""),
            source="remoteok",
            location_raw="Remote - " + (j.get("location") or "Worldwide"),
            description=strip_html(j.get("description")),
            posted_at=parse_date(j.get("epoch") or j.get("date")),
            remote_hint=True,
            tags=list(j.get("tags") or [])[:8],
            salary=_salary(j.get("salary_min"), j.get("salary_max"), "USD", "annual"),
        ))
    return out


def remoteok(ctx: Context) -> list[Job]:
    return parse_remoteok(get_json(ctx, "https://remoteok.com/api"))


# ---------------------------------------------------------------- Arbeitnow
def parse_arbeitnow(data: dict) -> list[Job]:
    out = []
    for j in data.get("data", []):
        remote = bool(j.get("remote"))
        loc = j.get("location") or ""
        out.append(Job(
            title=j.get("title", ""),
            company=j.get("company_name", ""),
            url=j.get("url", ""),
            source="arbeitnow",
            location_raw=("Remote - " + loc) if remote else loc,
            description=strip_html(j.get("description")),
            posted_at=parse_date(j.get("created_at")),
            remote_hint=remote or None,
            tags=list(j.get("tags") or [])[:8],
        ))
    return out


def arbeitnow(ctx: Context) -> list[Job]:
    jobs: list[Job] = []
    for page in (1, 2, 3):
        jobs += parse_arbeitnow(get_json(ctx, "https://www.arbeitnow.com/api/job-board-api", params={"page": page}))
    return jobs


# ---------------------------------------------------------------- RSS (WWR and niche boards)
def parse_rss(content: bytes | str, source: str, remote: bool = False) -> list[Job]:
    feed = feedparser.parse(content)
    out = []
    for e in feed.entries:
        title = e.get("title", "")
        company = e.get("author", "") or ""
        # We Work Remotely: "Company: Job title"
        if ": " in title and source.startswith(("weworkremotely", "wwr")):
            company, title = title.split(": ", 1)
        region = e.get("region") or e.get("location") or ""
        out.append(Job(
            title=title.strip(),
            company=company.strip(),
            url=e.get("link", ""),
            source=source,
            location_raw=(("Remote - " + region) if region else "Remote") if remote else region,
            description=strip_html(e.get("summary") or e.get("description")),
            posted_at=parse_date(e.get("published") or e.get("updated")),
            date_source="source",
            remote_hint=True if remote else None,
        ))
    return [j for j in out if j.url and j.title]


def weworkremotely(ctx: Context) -> list[Job]:
    r = ctx.http.get("https://weworkremotely.com/remote-jobs.rss")
    r.raise_for_status()
    return parse_rss(r.content, "weworkremotely", remote=True)


def rss_feed(ctx: Context, source_id: str, url: str, remote: bool) -> list[Job]:
    r = ctx.http.get(url)
    r.raise_for_status()
    return parse_rss(r.content, source_id, remote=remote)


# ---------------------------------------------------------------- Working Nomads
def parse_workingnomads(data: list) -> list[Job]:
    return [Job(
        title=j.get("title", ""),
        company=j.get("company_name", ""),
        url=j.get("url", ""),
        source="workingnomads",
        location_raw="Remote - " + (j.get("location") or "Worldwide"),
        description=strip_html(j.get("description")),
        posted_at=parse_date(j.get("pub_date")),
        remote_hint=True,
        tags=[t for t in (j.get("tags") or "").split(",") if t][:8],
    ) for j in data if isinstance(j, dict)]


def workingnomads(ctx: Context) -> list[Job]:
    return parse_workingnomads(get_json(ctx, "https://www.workingnomads.com/api/exposed_jobs/"))


# ----------------------------------------------------------------
def _salary(lo, hi, cur, period) -> str:
    if not lo and not hi:
        return ""
    rng = f"{int(lo):,}" if lo else ""
    if hi and hi != lo:
        rng += f"–{int(hi):,}" if rng else f"up to {int(hi):,}"
    return f"{rng} {cur or ''} {('/' + period) if period and period != 'annual' else '/yr'}".strip()
