"""Is the job remote / hybrid / on-site, and can the user take it from where they live?

Rules (the user picked these in the setup interview). A job is a match when:
  1. remote and open worldwide, or
  2. remote and open to the user's continent/region (e.g. "Remote - EMEA"), or
  3. remote and restricted to a neighbouring country (if neighbours are enabled), or
  4. any work type (on-site, hybrid, remote) located in the user's own country.

Rules decide most jobs. Unclear ones go to the cheap Claude model in a batch.
If Claude is not available, unclear jobs are kept and flagged "needs review".
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from functools import cached_property
from typing import Literal, Optional

from pydantic import BaseModel

from .. import claude
from ..models import Job, LocationProfile
from ..setup.location import other_place_names

log = logging.getLogger(__name__)

REMOTE_RE = re.compile(r"\b(remote|work from home|wfh|home[- ]based|distributed|telecommut\w*|fully remote|remote[- ]first|anywhere)\b", re.I)
HYBRID_RE = re.compile(r"\bhybrid\b", re.I)
ONSITE_RE = re.compile(r"\b(on[- ]?site|in[- ]office|office[- ]based)\b", re.I)
WORLDWIDE_RE = re.compile(r"\b(anywhere|worldwide|world wide|global(ly)?|international|any location|all countries|everywhere)\b", re.I)
REMOTE_WORDS_RE = re.compile(r"\b(remote|fully|100%|work from home|wfh|only|based|position|role|job|first|friendly|ok|possible)\b|[-–—|/,():;•]", re.I)

Verdict = Literal["eligible", "rejected", "unclear"]


def _phrase_re(phrases: list[str]) -> Optional[re.Pattern]:
    """Short ALL-CAPS phrases (EU, CET, NA) are matched case-sensitively to avoid false hits."""
    parts = []
    for p in sorted({p for p in phrases if p}, key=len, reverse=True):
        esc = re.escape(p)
        if len(p) <= 4 and p.isupper():
            parts.append(rf"(?-i:\b{esc}\b)")
        else:
            parts.append(rf"\b{esc}\b")
    return re.compile("|".join(parts), re.I) if parts else None


@dataclass
class LocationRules:
    loc: LocationProfile
    extra_city_aliases: tuple[str, ...] = ()

    @cached_property
    def country_re(self):
        return _phrase_re(self.loc.country_aliases + list(self.extra_city_aliases))

    @cached_property
    def neighbour_re(self):
        if not self.loc.include_neighbours:
            return None
        from ..setup.location import aliases_for
        names = []
        for code in self.loc.neighbours:
            try:
                names += aliases_for(code)
            except KeyError:
                pass
        return _phrase_re(names)

    @cached_property
    def region_re(self):
        return _phrase_re(self.loc.region_phrases)

    @cached_property
    def other_re(self):
        return _phrase_re(other_place_names(self.loc))

    # ------------------------------------------------------------------
    def work_type(self, job: Job) -> str:
        if job.work_type != "unknown":
            return job.work_type
        head = f"{job.location_raw} {job.title}"
        if HYBRID_RE.search(head):
            return "hybrid"
        if REMOTE_RE.search(head) or job.remote_hint:
            return "remote"
        if ONSITE_RE.search(head):
            return "onsite"
        desc = job.description[:3000]
        if job.location_raw.strip():
            if HYBRID_RE.search(desc):
                return "hybrid"
            if re.search(r"\b(fully remote|100% remote|remote[- ]first|work from anywhere)\b", desc, re.I):
                return "remote"
            return "onsite"
        return "unknown"

    def scope(self, text: str) -> tuple[str, str]:
        """→ (kind, label). kind ∈ country | neighbour | region | worldwide | other | none"""
        if self.country_re and (m := self.country_re.search(text)):
            return "country", m.group(0)
        if self.neighbour_re and (m := self.neighbour_re.search(text)):
            return "neighbour", m.group(0)
        if self.region_re and (m := self.region_re.search(text)):
            return "region", m.group(0)
        if WORLDWIDE_RE.search(text):
            return "worldwide", "Worldwide"
        if self.other_re and (m := self.other_re.search(text)):
            return "other", m.group(0)
        return "none", ""

    def classify(self, job: Job) -> Verdict:
        wt = self.work_type(job)
        job.work_type = wt  # type: ignore[assignment]
        kind, label = self.scope(job.location_raw)

        if wt == "remote":
            if kind in ("country", "neighbour", "region", "worldwide"):
                job.location_scope = f"Remote · {label}"
                job.match_reason = {"country": "Remote in your country", "neighbour": "Remote in a neighbouring country",
                                    "region": "Remote in your region", "worldwide": "Remote worldwide"}[kind]
                return "eligible"
            if kind == "other":
                job.location_scope = f"Remote · {label} only"
                return "rejected"
            # Bare "Remote": the restriction (if any) is usually in the description.
            dk, dl = self.scope(job.description[:4000])
            if dk in ("other",) and not WORLDWIDE_RE.search(job.description[:4000]):
                job.location_scope = f"Remote · probably {dl}"
                return "unclear"
            job.location_scope = "Remote"
            return "unclear" if not job.remote_hint else self._remote_board_default(job)

        if wt in ("hybrid", "onsite"):
            if kind == "country":
                job.location_scope = f"{wt.title()} · {job.location_raw[:60]}"
                job.match_reason = f"{'Hybrid' if wt == 'hybrid' else 'On-site'} in your country"
                return "eligible"
            if kind in ("neighbour", "region", "worldwide", "other"):
                job.location_scope = f"{wt.title()} · {job.location_raw[:60]}"
                return "rejected"
            return "unclear"

        return "unclear"

    @staticmethod
    def _remote_board_default(job: Job) -> Verdict:
        # Remote-only boards that say nothing about location: treat as worldwide.
        if not REMOTE_WORDS_RE.sub(" ", job.location_raw).strip():
            job.location_scope = "Remote · Worldwide"
            job.match_reason = "Remote (no location restriction listed)"
            return "eligible"
        return "unclear"


class LocVerdict(BaseModel):
    index: int
    work_type: Literal["remote", "hybrid", "onsite", "unknown"]
    where: str
    eligible: bool
    reason: str


class LocVerdicts(BaseModel):
    verdicts: list[LocVerdict]


def ai_decide(jobs: list[Job], loc: LocationProfile, batch: int = 25) -> dict[str, Optional[bool]]:
    """Ask the cheap model about unclear jobs. Returns id → eligible (None if unknown)."""
    out: dict[str, Optional[bool]] = {}
    rules = (
        f"The candidate lives in {loc.country_name} ({loc.subregion}, {loc.region}). "
        f"Neighbouring countries: {', '.join(loc.neighbour_names) or 'none'}.\n"
        "A job is eligible if ANY of these is true:\n"
        "1. remote and open to candidates worldwide\n"
        f"2. remote and open to candidates in {loc.region} (or a region that includes {loc.country_name}, e.g. EMEA, CET timezone)\n"
        + (f"3. remote and restricted to a neighbouring country ({', '.join(loc.neighbour_names)})\n" if loc.include_neighbours else "")
        + f"4. on-site, hybrid or remote and located in {loc.country_name}\n"
        "Otherwise it is not eligible. If the ad gives no location restriction at all for a remote job, treat it as worldwide."
    )
    for i in range(0, len(jobs), batch):
        chunk = jobs[i:i + batch]
        listing = "\n\n".join(
            f"[{n}] {j.title} @ {j.company}\nLocation field: {j.location_raw or '(empty)'}\nAd excerpt: {j.description[:700]}"
            for n, j in enumerate(chunk)
        )
        prompt = f"{rules}\n\nFor each job, give work_type, where (short, e.g. 'Remote - US only'), eligible, reason.\n\n{listing}"
        try:
            res = claude.ask_structured(prompt, LocVerdicts, model=claude.DAILY_MODEL, effort="low", max_tokens=8000)
        except Exception as e:
            log.warning("AI location check unavailable: %s", e)
            for j in chunk:
                out[j.id] = None
            continue
        for v in res.verdicts:
            if 0 <= v.index < len(chunk):
                j = chunk[v.index]
                if v.work_type != "unknown":
                    j.work_type = v.work_type
                j.location_scope = v.where[:80]
                j.match_reason = v.reason[:200]
                out[j.id] = v.eligible
    return out
