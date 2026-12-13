"""Does a job title match one of the titles the user picked?

Rules first (free, instant); only borderline titles go to Claude in one batch.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Optional

from pydantic import BaseModel
from rapidfuzz import fuzz

from .. import claude
from ..models import Job

log = logging.getLogger(__name__)

# Seniority ladder. Numbers only need to be ordered.
LEVEL_PATTERNS: list[tuple[int, str]] = [
    (0, r"intern(ship)?|trainee|apprentice|working student|werkstudent"),
    (1, r"junior|jr|entry[ -]level|graduate"),
    (2, r"mid[ -]level|mid|intermediate"),
    (3, r"senior|sr"),
    (4, r"lead|staff|team lead|tech lead"),
    (5, r"principal|distinguished"),
    (6, r"head of|head|director"),
    (7, r"vp|vice president|svp|evp"),
    (8, r"chief|cto|cpo|cmo|cfo|coo|ceo|cio|ciso"),
]
LEVEL_RES = [(lvl, re.compile(rf"\b(?:{pat})\b", re.I)) for lvl, pat in LEVEL_PATTERNS]

REPLACEMENTS = [
    (r"\bback[\s-]end\b", "backend"), (r"\bfront[\s-]end\b", "frontend"), (r"\bfull[\s-]?stack\b", "fullstack"),
    (r"\bsr\.?(?=\s)", "senior"), (r"\bjr\.?(?=\s)", "junior"), (r"\bmgr\b", "manager"),
    (r"\bswe\b", "software engineer"), (r"\bsde\b", "software engineer"), (r"\beng\b", "engineer"),
    (r"\bdev\b", "developer"), (r"\bdevs\b", "developers"), (r"&", " and "), (r"\bm/w/d\b|\bm/f/d\b|\bf/m/d\b|\bw/m/d\b", " "),
    (r"\bux/ui\b|\bui/ux\b", "ux ui"),
]
GENERIC = {"engineer", "developer", "manager", "specialist", "and", "of", "the", "for", "team", "remote", "a", "in"}


def normalize(title: str) -> str:
    t = title.lower()
    t = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", t)  # "(Remote)", "[Berlin]"
    for pat, rep in REPLACEMENTS:
        t = re.sub(pat, rep, t)
    t = re.sub(r"[^a-z0-9+#/ ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def level_of(title: str) -> Optional[int]:
    t = normalize(title)
    found = [lvl for lvl, rx in LEVEL_RES if rx.search(t)]
    return max(found) if found else None


def core_of(title: str) -> str:
    t = normalize(title)
    for _, rx in LEVEL_RES:
        t = rx.sub(" ", t)
    t = re.sub(r"\b(i{1,3}|iv|1|2|3)\b", " ", t)  # "Engineer II"
    t = re.sub(r"^\s*(of|for|to)\s+", " ", t)  # "Head of Engineering" → "engineering"
    return re.sub(r"\s+", " ", t).strip()


@dataclass
class TitleRules:
    selected: list[str]
    negative: list[str]

    def __post_init__(self):
        self.cores = [(t, core_of(t), level_of(t)) for t in self.selected]
        levels = {lvl for _, _, lvl in self.cores}
        self.allowed_levels = {(2 if lvl is None else lvl) for lvl in levels}
        self.negative_re = [re.compile(rf"\b{re.escape(n.lower())}\b") for n in self.negative if n.strip()]
        self.selected_text = " ".join(normalize(t) for t in self.selected)

    def level_ok(self, job_level: Optional[int]) -> bool:
        # No level in the ad (e.g. just "Backend Engineer") is ambiguous: keep it.
        return job_level is None or job_level in self.allowed_levels

    def check(self, title: str) -> tuple[str, Optional[str]]:
        """Return ("match"|"borderline"|"reject", matched selected title)."""
        norm = normalize(title)
        for rx in self.negative_re:
            if rx.search(norm) and not rx.search(self.selected_text):
                return "reject", None
        jl = level_of(title)
        if not self.level_ok(jl):
            return "reject", None
        jc = core_of(title)
        best, best_score = None, 0.0
        for original, core, lvl in self.cores:
            if core and re.search(rf"(?:^|\s){re.escape(core)}(?:\s|$)", jc):
                # prefer the selected title with the same level
                if lvl == jl or best is None:
                    best = original
                if lvl == jl:
                    break
        if best:
            return "match", best
        for original, core, _ in self.cores:
            score = fuzz.token_set_ratio(core, jc)
            shared = (set(core.split()) & set(jc.split())) - GENERIC
            if score >= 80 and shared and score > best_score:
                best, best_score = original, score
        if best:
            return "borderline", best
        return "reject", None


class TitleVerdict(BaseModel):
    index: int
    match: bool
    matched_title: str


class TitleVerdicts(BaseModel):
    verdicts: list[TitleVerdict]


def ai_decide(jobs: list[Job], selected: list[str], batch: int = 60) -> dict[str, Optional[str]]:
    """Ask the cheap model which borderline titles are really the same kind of job."""
    out: dict[str, Optional[str]] = {}
    for i in range(0, len(jobs), batch):
        chunk = jobs[i:i + batch]
        listing = "\n".join(f"{n}. {j.title} @ {j.company}" for n, j in enumerate(chunk))
        prompt = (
            "A candidate wants jobs with these titles (any of them):\n"
            + "\n".join(f"- {t}" for t in selected)
            + "\n\nFor each job title below, decide if it is essentially the SAME kind of role and seniority "
              "as one of the wanted titles (true) or a different role (false). Different function = false "
              "(e.g. 'Product Marketing Manager' is not 'Product Manager'). Return one verdict per index; "
              "matched_title is the closest wanted title, or '' if false.\n\n" + listing
        )
        try:
            res = claude.ask_structured(prompt, TitleVerdicts, model=claude.DAILY_MODEL, effort="low", max_tokens=8000)
        except Exception as e:  # no key / API error → keep rules-only behaviour
            log.warning("AI title check unavailable: %s", e)
            for j in chunk:
                out[j.id] = None
            continue
        for v in res.verdicts:
            if 0 <= v.index < len(chunk):
                out[chunk[v.index].id] = (v.matched_title or selected[0]) if v.match else None
    return out
