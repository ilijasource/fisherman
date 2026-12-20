"""Search strategy: Google X-Ray queries + which niche boards to use."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

import yaml
from pydantic import BaseModel

from .. import claude
from ..models import Profile, XRayQuery

REGISTRY = Path(__file__).resolve().parent.parent.parent / "sources" / "registry.yaml"

# ATS sites whose public job APIs we can poll for free once we know the company.
POLLABLE_ATS = {
    "greenhouse": ["boards.greenhouse.io", "job-boards.greenhouse.io", "job-boards.eu.greenhouse.io"],
    "lever": ["jobs.lever.co", "jobs.eu.lever.co"],
    "ashby": ["jobs.ashbyhq.com"],
    "workable": ["apply.workable.com"],
    "smartrecruiters": ["jobs.smartrecruiters.com"],
    "teamtailor": ["teamtailor.com"],
    "personio": ["jobs.personio.de", "jobs.personio.com"],
}
# Other places worth X-Raying by hand (no free API to poll).
EXTRA_SITES = {
    "Recruitee / BambooHR / Breezy": [
        "recruitee.com", "bamboohr.com/careers", "breezy.hr",
    ],
    "LinkedIn job posts": ["linkedin.com/jobs/view"],
    "Wellfound (startups)": ["wellfound.com/jobs"],
}


@lru_cache(maxsize=1)
def registry() -> dict:
    return yaml.safe_load(REGISTRY.read_text(encoding="utf-8"))


def google_url(query: str, past_month: bool = True) -> str:
    url = f"https://www.google.com/search?q={quote_plus(query)}"
    if past_month:
        url += "&tbs=qdr:m"  # Tools → Any time → Past month
    return url


def _or(terms: list[str]) -> str:
    terms = [t for t in terms if t]
    if not terms:
        return ""
    quoted = [f'"{t}"' if (" " in t or "-" in t or "/" in t) and not t.startswith('"') else t for t in terms]
    return quoted[0] if len(quoted) == 1 else "(" + " OR ".join(quoted) + ")"


def _chunks(items: list[str], n: int) -> list[list[str]]:
    return [items[i:i + n] for i in range(0, len(items), n)] or [[]]


def _sites(sites: list[str]) -> str:
    parts = [f"site:{s}" for s in sites]
    return parts[0] if len(parts) == 1 else "(" + " OR ".join(parts) + ")"


def build_xray_queries(profile: Profile, titles_per_query: int = 4) -> list[XRayQuery]:
    """Google limits queries to ~32 words, so titles are split into chunks."""
    titles = profile.selected_titles
    loc = profile.location
    remote_terms = ["remote", "work from home", "anywhere"] + loc.region_phrases[:3]
    country_terms = [loc.country_name] + [a for a in loc.country_aliases if a != loc.country_name][:2]
    out: list[XRayQuery] = []
    for chunk in _chunks(titles, titles_per_query):
        t = _or([f'"{x}"' for x in chunk])
        label_titles = ", ".join(chunk)
        for ats, sites in POLLABLE_ATS.items():
            out.append(XRayQuery(label=f"{ats.title()} · remote · {label_titles}",
                                 query=f"{_sites(sites)} {t} {_or(remote_terms)}", kind="ats"))
            if loc.country_name:
                out.append(XRayQuery(label=f"{ats.title()} · {loc.country_name} · {label_titles}",
                                     query=f"{_sites(sites)} {t} {_or(country_terms)}", kind="ats"))
        for name, sites in EXTRA_SITES.items():
            out.append(XRayQuery(label=f"{name} · {label_titles}",
                                 query=f"{_sites(sites)} {t} {_or(['remote'] + country_terms[:1])}", kind="board"))
        out.append(XRayQuery(
            label=f"Company career pages · {label_titles}",
            query=f"(inurl:careers OR inurl:jobs) {t} {_or(['remote'] + country_terms[:1])} -site:linkedin.com -site:indeed.com",
            kind="general"))
    return out


def discovery_queries(profile: Profile) -> list[tuple[str, str]]:
    """(ats, query) pairs for automatic discovery. One query per ATS × title chunk,
    combining remote + home-country so each credit covers both."""
    titles = profile.selected_titles
    loc = profile.location
    where = _or(["remote"] + ([loc.country_name] if loc.country_name else []) + loc.region_phrases[:1])
    out = []
    for chunk in _chunks(titles, 5):
        t = _or([f'"{x}"' for x in chunk])
        for ats, sites in POLLABLE_ATS.items():
            out.append((ats, f"{_sites(sites)} {t} {where}"))
    return out


class NichePick(BaseModel):
    source_ids: list[str]
    reason: str


def pick_niche_sources(profile: Profile) -> list[str]:
    niche = registry().get("niche", [])
    catalogue = "\n".join(
        f"- {s['id']}: {s['name']} | industries={', '.join(s.get('industries', []))} | roles={', '.join(s.get('roles', []))}"
        for s in niche
    )
    prompt = (
        f"A candidate is searching for: {', '.join(profile.selected_titles)}.\n"
        f"Industry: {profile.industry}. Based in {profile.location.country_name}.\n\n"
        "Pick the job boards from this catalogue that are likely to list relevant jobs. "
        "Only use ids from the list. Prefer precision: skip boards for unrelated roles.\n\n"
        f"{catalogue}"
    )
    valid = {s["id"] for s in niche}
    try:
        pick = claude.ask_structured(prompt, NichePick, effort="low")
        return [i for i in pick.source_ids if i in valid]
    except Exception:
        return keyword_pick(profile)


def keyword_pick(profile: Profile) -> list[str]:
    """Offline fallback: match registry role tags against the chosen titles."""
    words = " ".join(profile.selected_titles).lower()
    picks = []
    for s in registry().get("niche", []):
        if any(r.lower() in words for r in s.get("roles", [])):
            picks.append(s["id"])
    return picks
