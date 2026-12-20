"""Company career boards (ATS) with free public JSON APIs or XML/RSS feeds.

These are the most reliable source: real posting dates, structured
remote/hybrid/on-site flags, and the job goes straight to the employer.
Companies get here via the watchlist (added by hand, or found by the weekly
X-Ray discovery).
"""
from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET

import httpx

from ..models import Job, WatchCompany, iso, utcnow
from ..pipeline.salary import set_salary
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
        pay = j.get("salaryRange") or {}
        if pay:
            set_salary(out[-1], pay.get("min"), pay.get("max"), pay.get("currency"), pay.get("interval"))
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
        for comp in (j.get("compensation") or {}).get("summaryComponents") or []:
            if str(comp.get("compensationType", "")).lower() == "salary":
                set_salary(out[-1], comp.get("minValue"), comp.get("maxValue"), comp.get("currencyCode"),
                           comp.get("interval"))
                if not out[-1].salary:
                    out[-1].salary = (j.get("compensation") or {}).get("compensationTierSummary") or ""
                break
    return out


def ashby(ctx: Context, c: WatchCompany) -> list[Job]:
    r = ctx.http.get(f"https://api.ashbyhq.com/posting-api/job-board/{c.slug}",
                    params={"includeCompensation": "true"})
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


# ---------------------------------------------------------------- XML helpers (Teamtailor, Personio)
def _local(tag: str) -> str:
    """'{http://ns}city' or 'tt:city' -> 'city' (lower case)."""
    return tag.rsplit("}", 1)[-1].rsplit(":", 1)[-1].lower()


def _child_text(el: ET.Element, name: str) -> str:
    for c in el:
        if _local(c.tag) == name:
            return (c.text or "").strip()
    return ""


# ---------------------------------------------------------------- Teamtailor
# Public RSS feed of every Teamtailor careers site: https://{company}.teamtailor.com/jobs.rss
# (documented by Teamtailor; 100 jobs per page, paged with offset/per_page). Besides the
# standard RSS fields it carries location(s) and a remote status in namespaced elements,
# so those are read by local name rather than by an exact namespace.
TT_REMOTE = {"fully": "remote", "remote": "remote", "hybrid": "hybrid", "none": "onsite", "onsite": "onsite"}


def parse_teamtailor(xml_text: str, company: WatchCompany) -> list[Job]:
    root = ET.fromstring(xml_text)
    out = []
    for item in root.iter():
        if _local(item.tag) != "item":
            continue
        places, remote = [], ""
        for el in item.iter():
            name = _local(el.tag)
            if "remote" in name and (el.text or "").strip():
                remote = el.text.strip().lower()
            elif "location" in name and el is not item:
                parts = [(c.text or "").strip() for c in el.iter()
                         if _local(c.tag) in ("name", "city", "country", "location") and (c.text or "").strip()]
                place = ", ".join(dict.fromkeys(parts))
                if place and place not in places:
                    places.append(place)
        wt = TT_REMOTE.get(remote, "unknown")
        if wt == "onsite" and not places:
            wt = "unknown"
        loc = "; ".join(places)
        out.append(Job(
            title=_child_text(item, "title"),
            company=company.name or company.slug,
            url=_child_text(item, "link") or _child_text(item, "guid"),
            source="teamtailor",
            location_raw=loc + (f" ({wt})" if wt != "unknown" else ""),
            description=strip_html(_child_text(item, "description")),
            posted_at=parse_date(_child_text(item, "pubdate")),
            work_type=wt,
            remote_hint=True if wt == "remote" else None,
        ))
    return out


def teamtailor(ctx: Context, c: WatchCompany) -> list[Job]:
    jobs: list[Job] = []
    for page in range(5):  # up to 500 jobs
        r = ctx.http.get(f"https://{c.slug}.teamtailor.com/jobs.rss", params={"per_page": 100, "offset": page * 100})
        r.raise_for_status()
        batch = parse_teamtailor(r.text, c)
        jobs += batch
        if len(batch) < 100:
            break
    return jobs


# ---------------------------------------------------------------- Personio
# Public XML feed of every Personio careers site: https://{company}.jobs.personio.de/xml
# (documented by Personio, no login). Root <workzag-jobs>, one <position> per job.
def parse_personio(xml_text: str, company: WatchCompany, host: str = "jobs.personio.de") -> list[Job]:
    root = ET.fromstring(xml_text)
    out = []
    for p in root.iter("position"):
        pid = _child_text(p, "id")
        offices = [_child_text(p, "office")]
        for el in p.iter():
            if _local(el.tag) == "additionaloffices":
                offices += [(o.text or "").strip() for o in el]
        offices = [o for o in dict.fromkeys(offices) if o]
        loc = ", ".join(offices)
        wt = "remote" if re.search(r"\bremote\b", loc, re.I) else "unknown"
        desc = " • ".join(
            f"{_child_text(d, 'name')}: {strip_html(_child_text(d, 'value'))}"
            for d in p.iter() if _local(d.tag) == "jobdescription"
        )
        out.append(Job(
            title=_child_text(p, "name"),
            company=_child_text(p, "subcompany") or company.name or company.slug,
            url=f"https://{company.slug}.{host}/job/{pid}?language=en" if pid else f"https://{company.slug}.{host}/",
            source="personio",
            location_raw=loc,
            description=strip_html(desc),
            posted_at=parse_date(_child_text(p, "createdat")),
            work_type=wt,
            remote_hint=True if wt == "remote" else None,
            tags=[t for t in (_child_text(p, "department"), _child_text(p, "employmenttype"),
                              _child_text(p, "schedule")) if t],
        ))
    return out


def personio(ctx: Context, c: WatchCompany) -> list[Job]:
    for host in ("jobs.personio.de", "jobs.personio.com"):
        r = ctx.http.get(f"https://{c.slug}.{host}/xml", params={"language": "en"})
        if r.status_code == 404:
            continue
        r.raise_for_status()
        return parse_personio(r.text, c, host)
    raise httpx.HTTPError(f"personio site '{c.slug}' not found")


POLLERS = {
    "greenhouse": greenhouse,
    "lever": lever,
    "ashby": ashby,
    "workable": workable,
    "smartrecruiters": smartrecruiters,
    "teamtailor": teamtailor,
    "personio": personio,
}


def watchlist(ctx: Context) -> list[Job]:
    """Poll every watched company. Quiet companies (no match in 60 days) are polled weekly."""
    from ..pipeline.scheduling import company_due  # local import: pipeline imports collectors

    jobs: list[Job] = []
    now = ctx.now or utcnow()
    for c in ctx.watchlist.values():
        if not company_due(c, ctx.profile, now):
            continue
        c.last_polled = iso(now)
        try:
            found = POLLERS[c.ats](ctx, c)
            c.last_jobs = len(found)
            c.errors = 0
            c.last_error = ""
            for j in found:
                ctx.origin[j.id] = c.key
            jobs += found
        except Exception as e:  # one broken company must not stop the others
            c.errors += 1
            c.last_error = f"{type(e).__name__}: {str(e)[:160]}"
            log.warning("watchlist %s failed: %s", c.key, e)
    return jobs
