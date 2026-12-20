"""Discovery and extra sources: Serper (Google X-Ray), Hacker News, Adzuna."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from ..models import Job, WatchCompany, iso, utcnow
from ..pipeline.salary import set_salary
from ..setup.strategy import discovery_queries
from .base import Context, get_json, parse_date, strip_html

log = logging.getLogger(__name__)

# URL → (ats, slug)
ATS_URL_PATTERNS = [
    ("greenhouse", re.compile(r"https?://(?:job-)?boards(?:\.eu)?\.greenhouse\.io/(?:embed/job_board\?for=)?([A-Za-z0-9_-]+)")),
    ("lever", re.compile(r"https?://jobs(?:\.eu)?\.lever\.co/([A-Za-z0-9_.-]+)")),
    ("ashby", re.compile(r"https?://jobs\.ashbyhq\.com/([A-Za-z0-9_.%-]+)")),
    ("workable", re.compile(r"https?://apply\.workable\.com/([A-Za-z0-9_-]+)")),
    ("smartrecruiters", re.compile(r"https?://(?:jobs|careers)\.smartrecruiters\.com/([A-Za-z0-9_-]+)")),
    ("teamtailor", re.compile(r"https?://([A-Za-z0-9-]+)\.teamtailor\.com(?:[/?#]|$)")),
    ("personio", re.compile(r"https?://([A-Za-z0-9-]+)\.jobs\.personio\.(?:de|com)(?:[/?#]|$)")),
]
IGNORE_SLUGS = {"j", "jobs", "embed", "api", "search", "en", "de", "fr", "careers", "oneclick-ui",
                # Teamtailor's own product sites, not company career sites
                "www", "app", "partner", "support", "docs", "status", "blog"}


def ats_from_url(url: str) -> tuple[str, str] | None:
    for ats, rx in ATS_URL_PATTERNS:
        m = rx.match(url)
        if m:
            slug = m.group(1).strip("/")
            if slug.lower() not in IGNORE_SLUGS:
                return ats, slug
    return None


def serper_discovery(ctx: Context) -> list[Job]:
    """Weekly: spend a small number of free Serper credits to find companies that
    are hiring for the user's titles, and add them to the watchlist. The watchlist
    poller then picks their jobs up (with real dates) every day for free."""
    key = ctx.secrets.get("SERPER_API_KEY")
    if not key:
        return []
    st = ctx.state.setdefault("serper", {})
    last = st.get("last_run")
    if last and datetime.fromisoformat(last) > utcnow() - timedelta(days=7) and not ctx.state.get("force_discovery"):
        return []
    budget = max(0, int(ctx.profile.serper_weekly_budget))
    queries = discovery_queries(ctx.profile)[:budget]
    added = 0
    for ats, q in queries:
        try:
            r = ctx.http.post(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": key, "Content-Type": "application/json"},
                json={"q": q, "tbs": "qdr:m", "num": 100},
            )
            r.raise_for_status()
            st["credits_used"] = st.get("credits_used", 0) + 1
        except Exception as e:
            log.warning("serper query failed: %s", e)
            continue
        for hit in r.json().get("organic", []):
            found = ats_from_url(hit.get("link", ""))
            if not found:
                continue
            ats_name, slug = found
            wc = WatchCompany(ats=ats_name, slug=slug, origin="discovery",
                              name=_company_from_title(hit.get("title", "")))
            if wc.key not in ctx.watchlist:
                ctx.watchlist[wc.key] = wc
                added += 1
    st["last_run"] = iso(utcnow())
    st["last_added"] = added
    ctx.state.pop("force_discovery", None)
    return []  # jobs come from the watchlist poller


def _company_from_title(title: str) -> str:
    # Google titles look like "Job Application for Backend Engineer at Acme" or "Acme - Backend Engineer"
    m = re.search(r"\bat ([^|–-]+)$", title)
    if m:
        return m.group(1).strip()
    return ""


# ---------------------------------------------------------------- Hacker News "Who is hiring?"
def parse_hn_comments(hits: list[dict]) -> list[Job]:
    out = []
    for h in hits:
        text = h.get("comment_text") or ""
        if not text or str(h.get("parent_id")) != str(h.get("story_id")):
            continue  # only top-level comments are job posts
        first = strip_html(text.split("<p>")[0], limit=300)
        parts = [p.strip() for p in first.split("|")]
        if len(parts) < 2:
            continue
        company = parts[0]
        role = next((p for p in parts[1:] if re.search(r"engineer|developer|designer|manager|scientist|lead|analyst|recruiter|sre|devops|founding|head", p, re.I)), parts[1])
        loc = " | ".join(p for p in parts[1:] if p != role)
        out.append(Job(
            title=role[:150],
            company=company[:100],
            url=f"https://news.ycombinator.com/item?id={h.get('objectID')}",
            source="hn-whoishiring",
            location_raw=loc[:200],
            description=strip_html(text),
            posted_at=parse_date(h.get("created_at")),
            remote_hint=True if re.search(r"\bremote\b", first, re.I) else None,
        ))
    return out


def hn_whoishiring(ctx: Context) -> list[Job]:
    stories = get_json(ctx, "https://hn.algolia.com/api/v1/search_by_date",
                       params={"tags": "story,author_whoishiring", "query": "who is hiring", "hitsPerPage": 3})
    hits = [s for s in stories.get("hits", []) if "who is hiring" in (s.get("title") or "").lower()]
    if not hits:
        return []
    story_id = hits[0]["objectID"]
    jobs: list[Job] = []
    for page in range(0, 3):
        data = get_json(ctx, "https://hn.algolia.com/api/v1/search",
                        params={"tags": f"comment,story_{story_id}", "hitsPerPage": 500, "page": page})
        for h in data.get("hits", []):
            h.setdefault("story_id", int(story_id))
        jobs += parse_hn_comments(data.get("hits", []))
        if page + 1 >= data.get("nbPages", 0):
            break
    return jobs


# ---------------------------------------------------------------- Adzuna
ADZUNA_COUNTRIES = {"GB", "US", "AT", "AU", "BE", "BR", "CA", "CH", "DE", "ES", "FR", "IN", "IT", "MX", "NL", "NZ", "PL", "SG", "ZA"}


ADZUNA_CURRENCY = {"GB": "GBP", "US": "USD", "AU": "AUD", "BR": "BRL", "CA": "CAD", "CH": "CHF", "IN": "INR",
                   "MX": "MXN", "NZ": "NZD", "PL": "PLN", "SG": "SGD", "ZA": "ZAR"}  # the rest use EUR


def parse_adzuna(data: dict, country: str = "") -> list[Job]:
    out = []
    for j in data.get("results", []):
        out.append(Job(
            title=strip_html(j.get("title", ""), 200),
            company=(j.get("company") or {}).get("display_name", ""),
            url=j.get("redirect_url", ""),
            source="adzuna",
            location_raw=(j.get("location") or {}).get("display_name", ""),
            description=strip_html(j.get("description")),
            posted_at=parse_date(j.get("created")),
        ))
        if str(j.get("salary_is_predicted", "0")) != "1":   # skip Adzuna's own estimates
            set_salary(out[-1], j.get("salary_min"), j.get("salary_max"),
                       ADZUNA_CURRENCY.get(country.upper(), "EUR") if country else "", "year")
    return out


def adzuna(ctx: Context) -> list[Job]:
    app_id, app_key = ctx.secrets.get("ADZUNA_APP_ID"), ctx.secrets.get("ADZUNA_APP_KEY")
    cc = ctx.profile.location.country_code
    if not (app_id and app_key) or cc not in ADZUNA_COUNTRIES:
        return []
    jobs: list[Job] = []
    for kw in ctx.keywords[:5]:
        data = get_json(ctx, f"https://api.adzuna.com/v1/api/jobs/{cc.lower()}/search/1",
                        params={"app_id": app_id, "app_key": app_key, "what_phrase": kw,
                                "max_days_old": ctx.max_age_days, "results_per_page": 50, "sort_by": "date"})
        jobs += parse_adzuna(data, cc)
    return jobs
