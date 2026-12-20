"""Shared data models for Fisherman."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, Field

WorkType = Literal["remote", "hybrid", "onsite", "unknown"]
Status = Literal["new", "saved", "applied", "interview", "offer", "rejected", "not_interested", "hidden"]
STATUSES: list[str] = ["new", "saved", "applied", "interview", "offer", "rejected", "not_interested", "hidden"]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def canonical_url(url: str) -> str:
    """Strip tracking params / fragments so the same job from two places dedupes."""
    url = url.strip()
    url = re.sub(r"#.*$", "", url)
    url = re.sub(r"[?&](utm_[^=&]+|ref|source|gh_src|lever-source|src)=[^&]*", "", url)
    url = re.sub(r"\?$", "", url)
    return url.rstrip("/").lower()


FlagKind = Literal["permit", "language", "clearance", "relocation", "salary"]


class Flag(BaseModel):
    """A possible deal-breaker found in the ad. Flags never hide a job, they only warn."""

    kind: FlagKind
    text: str          # the sentence from the ad (or a short explanation)


class Job(BaseModel):
    """One job listing, normalized across every source."""

    id: str = ""
    title: str
    company: str = ""
    url: str
    source: str
    location_raw: str = ""
    description: str = ""
    posted_at: Optional[str] = None          # ISO timestamp from the source/page
    first_seen: str = Field(default_factory=lambda: iso(utcnow()))
    date_source: Literal["source", "page", "first_seen"] = "source"
    remote_hint: Optional[bool] = None        # source says it is a remote board / remote flag
    salary: str = ""
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: str = ""                 # ISO code, e.g. EUR
    salary_period: str = ""                   # year | month | week | day | hour
    tags: list[str] = []

    # Filled in by the pipeline
    title_match: Optional[str] = None         # which selected title it matched
    work_type: WorkType = "unknown"
    location_scope: str = ""                  # human readable e.g. "Remote - Europe"
    eligible: Optional[bool] = None
    needs_review: bool = False
    match_reason: str = ""
    flags: list[Flag] = []                    # possible deal-breakers (permit, language, ...)

    # Tracking
    status: Status = "new"
    notes: str = ""
    status_updated: Optional[str] = None

    def model_post_init(self, __context) -> None:  # noqa: D401
        if not self.id:
            self.id = hashlib.sha1(canonical_url(self.url).encode()).hexdigest()[:16]

    @property
    def effective_date(self) -> str:
        return self.posted_at or self.first_seen


class TitleGroups(BaseModel):
    below: list[str] = []
    same: list[str] = []
    above: list[str] = []
    synonyms: list[str] = []           # spelling variants / abbreviations of the core role
    negative_keywords: list[str] = []  # words that signal a different role (e.g. "intern")


class CVSummary(BaseModel):
    current_title: str = ""
    seniority: str = ""
    years_experience: Optional[float] = None
    skills: list[str] = []
    industries: list[str] = []
    languages: list[str] = []
    summary: str = ""


class LocationProfile(BaseModel):
    country_code: str = ""
    country_name: str = ""
    region: str = ""          # continent, e.g. Europe
    subregion: str = ""       # e.g. Southeast Europe
    neighbours: list[str] = []          # ISO2 codes
    neighbour_names: list[str] = []
    region_phrases: list[str] = []      # e.g. "EMEA", "Europe", "CET"
    country_aliases: list[str] = []     # e.g. "Serbia", "Srbija", "Belgrade"
    include_neighbours: bool = True


class XRayQuery(BaseModel):
    label: str
    query: str
    kind: Literal["ats", "board", "general"] = "ats"


class Profile(BaseModel):
    """Everything the setup wizard produces. Stored as data/profile.json."""

    configured: bool = False
    seed_title: str = ""
    cv: Optional[CVSummary] = None
    title_groups: TitleGroups = TitleGroups()
    selected_titles: list[str] = []
    industry: str = "tech"
    location: LocationProfile = LocationProfile()
    xray_queries: list[XRayQuery] = []
    niche_sources: list[str] = []       # ids from sources/registry.yaml
    disabled_sources: list[str] = []    # ids of built-in collectors the user turned off
    max_age_days: int = 30
    timezone: str = "Europe/Berlin"
    run_hour_local: int = 6
    email_to: str = ""
    serper_weekly_budget: int = 40

    # What can rule a job out for you - used to flag (never hide) jobs.
    languages: list[str] = ["English"]          # languages you can work in
    work_rights: list[str] = []                  # ISO2 codes, or "EU" / "EEA" / "UK" / "US"
    has_clearance: bool = False
    open_to_relocation: bool = False
    salary_floor: int = 0                        # 0 = off
    salary_currency: str = "EUR"
    salary_period: Literal["year", "month"] = "year"

    # Source scheduling and suggestions
    always_daily: list[str] = []                 # source ids / "ats:slug" that never go to weekly
    dismissed_suggestions: list[str] = []
    updated_at: Optional[str] = None


class WatchCompany(BaseModel):
    ats: Literal["greenhouse", "lever", "ashby", "workable", "smartrecruiters", "teamtailor", "personio"]
    slug: str
    name: str = ""
    added: str = Field(default_factory=lambda: iso(utcnow()))
    origin: str = "manual"   # manual | discovery
    last_jobs: int = 0
    errors: int = 0
    last_error: str = ""
    last_polled: Optional[str] = None
    last_match_at: Optional[str] = None      # last time one of its jobs matched your titles

    @property
    def key(self) -> str:
        return f"{self.ats}:{self.slug.lower()}"
