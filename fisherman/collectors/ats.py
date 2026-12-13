"""Company career boards (ATS) with free public JSON APIs.

These are the most reliable source: real posting dates, structured
remote/hybrid/on-site flags, and the job goes straight to the employer.
Companies get here via the watchlist (added by hand, or found by the weekly
X-Ray discovery).
"""
from __future__ import annotations

import logging

import httpx

from ..models import Job, WatchCompany
from .base import Context, parse_date, strip_html

log = logging.getLogger(__name__)

WORK_TYPE_MAP = {
    "remote": "remote", "hybrid": "hybrid", "onsite": "onsite", "on-site": "onsite", "on_site": "onsite",
    "in office": "onsite", "in-office": "onsite",
}


def _wt(value) -> str:
    return WORK_TYPE_MAP.get(str(value or "").strip().lower(), "unknown")


# ---------------------------------------------------------------- Greenhouse
def parse_greenhouse(data: dict, company: WatchCompany) -> list[Job]:
    out = []
    for j in data.get("jobs", []):
        loc = (j.get("location") or {}).get("name", "")
        offices = ", ".join(o.get("name", "") for o in j.get("offices") or [] if o.get("name"))
        out.append(Job(
            title=j.get("title", ""),
            company=j.get("company_name") or company.name or company.slug,
            url=j.get("absolute_url", ""),
            source="greenhouse",
            location_raw=loc or offices,
            description=strip_html(j.get("content")),
            posted_at=parse_date(j.get("first_published") or j.get("updated_at")),
        ))
    return out


def greenhouse(ctx: Context, c: WatchCompany) -> list[Job]:
    for host in ("boards-api.greenhouse.io", "boards-api.eu.greenhouse.io"):
        r = ctx.http.get(f"https://{host}/v1/boards/{c.slug}/jobs", params={"content": "true"})
        if r.status_code == 404:
            continue
        r.raise_for_status()
        return parse_greenhouse(r.json(), c)
    raise httpx.HTTPError(f"greenhouse board '{c.slug}' not found")


# ---------------------------------------------------------------- Lever
def parse_lever(data: list, company: WatchCompany) -> list[Job]:
    out = []
    for j in data:
        cats = j.get("categories") or {}
        locs = cats.get("allLocations") or [cats.get("location", "")]
        wt = _wt(j.get("workplaceType"))
        out.append(Job(
            title=j.get("text", ""),
            company=company.name or company.slug,
            url=j.get("hostedUrl", ""),
            source="lever",
            location_raw=", ".join(l for l in locs if l) + (f" ({wt})" if wt != "unknown" else ""),
            description=strip_html(j.get("descriptionPlain") or j.get("description")),
            posted_at=parse_date(j.get("createdAt")),
            work_type=wt,
            remote_hint=True if wt == "remote" else None,
            tags=[t for t in (cats.get("team"), cats.get("commitment")) if t],
        ))
    return out


def lever(ctx: Context, c: WatchCompany) -> list[Job]:
    for host in ("api.lever.co", "api.eu.lever.co"):
        r = ctx.http.get(f"https://{host}/v0/postings/{c.slug}", params={"mode": "json"})
        if r.status_code == 404:
            continue
        r.raise_for_status()
        return parse_lever(r.json(), c)
    raise httpx.HTTPError(f"lever board '{c.slug}' not found")


# ---------------------------------------------------------------- Ashby
def parse_ashby(data: dict, company: WatchCompany) -> list[Job]:
    out = []
    for j in data.get("jobs", []):
        if j.get("isListed") is False:
            continue
        locs = [j.get("location", "")] + [s.get("location", "") for s in j.get("secondaryLocations") or []]
        wt = _wt(j.get("workplaceType"))
        if wt == "unknown" and j.get("isRemote"):
            wt = "remote"
        out.append(Job(
            title=j.get("title", ""),
            company=company.name or company.slug,
            url=j.get("jobUrl") or j.get("applyUrl", ""),
            source="ashby",
            location_raw=", ".join(l for l in locs if l) + (f" ({wt})" if wt != "unknown" else ""),
            description=strip_html(j.get("descriptionPlain") or j.get("descriptionHtml")),
            posted_at=parse_date(j.get("publishedAt")),
            work_type=wt,
            remote_hint=True if wt == "remote" else None,
            tags=[t for t in (j.get("department"), j.get("employmentType")) if t],
        ))
    return out


def ashby(ctx: Context, c: WatchCompany) -> list[Job]:
    r = ctx.http.get(f"https://api.ashbyhq.com/posting-api/job-board/{c.slug}")
    r.raise_for_status()
    return parse_ashby(r.json(), c)


# ---------------------------------------------------------------- Workable
def parse_workable(data: dict, company: WatchCompany) -> list[Job]:
    out = []
    name = data.get("name") or company.name or company.slug
    for j in data.get("jobs", []):
        parts = [j.get("city"), j.get("state"), j.get("country")]
        loc = ", ".join(p for p in parts if p)
        remote = bool(j.get("telecommuting"))
        out.append(Job(
            title=j.get("title", ""),
            company=name,
            url=j.get("url") or j.get("application_url", ""),
            source="workable",
            location_raw=("Remote - " + loc) if remote else loc,
            description=strip_html(j.get("description")),
            posted_at=parse_date(j.get("published_on") or j.get("created_at")),
            work_type="remote" if remote else "unknown",
            remote_hint=remote or None,
        ))
    return out


def workable(ctx: Context, c: WatchCompany) -> list[Job]:
    r = ctx.http.get(f"https://apply.workable.com/api/v1/widget/accounts/{c.slug}")
    r.raise_for_status()
    return parse_workable(r.json(), c)


# ---------------------------------------------------------------- SmartRecruiters
def parse_smartrecruiters(data: dict, company: WatchCompany) -> list[Job]:
    out = []
    for j in data.get("content", []):
        loc = j.get("location") or {}
        remote = bool(loc.get("remote"))
        hybrid = bool(loc.get("hybrid"))
        full = loc.get("fullLocation") or ", ".join(p for p in (loc.get("city"), loc.get("country")) if p)
        wt = "remote" if remote else "hybrid" if hybrid else "unknown"
        out.append(Job(
            title=j.get("name", ""),
            company=(j.get("company") or {}).get("name") or company.name or company.slug,
            url=f"https://jobs.smartrecruiters.com/{company.slug}/{j.get('id')}",
            source="smartrecruiters",
            location_raw=full + (f" ({wt})" if wt != "unknown" else ""),
            posted_at=parse_date(j.get("releasedDate")),
            work_type=wt,
            remote_hint=remote or None,
        ))
    return out


def smartrecruiters(ctx: Context, c: WatchCompany) -> list[Job]:
    r = ctx.http.get(f"https://api.smartrecruiters.com/v1/companies/{c.slug}/postings", params={"limit": 100})
    r.raise_for_status()
    return parse_smartrecruiters(r.json(), c)


POLLERS = {
    "greenhouse": greenhouse,
    "lever": lever,
    "ashby": ashby,
    "workable": workable,
    "smartrecruiters": smartrecruiters,
}


def watchlist(ctx: Context) -> list[Job]:
    jobs: list[Job] = []
    for c in ctx.watchlist.values():
        try:
            found = POLLERS[c.ats](ctx, c)
            c.last_jobs = len(found)
            c.errors = 0
            jobs += found
        except Exception as e:  # one broken company must not stop the others
            c.errors += 1
            log.warning("watchlist %s failed: %s", c.key, e)
    return jobs
