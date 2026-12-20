"""The same job often appears on several boards. Keep one copy.

Two jobs are the same if they have the same (cleaned) URL, or the same
company + nearly the same title. Company career-board copies (ATS) win,
because they link straight to the employer and have reliable dates.
"""
from __future__ import annotations

import re

from rapidfuzz import fuzz

from ..models import Job
from .title_match import normalize

PREFERRED = {"greenhouse": 0, "lever": 0, "ashby": 0, "workable": 0, "smartrecruiters": 0, "teamtailor": 0, "personio": 0,
             "adzuna": 2}


def company_key(name: str) -> str:
    n = name.lower()
    n = re.sub(r"\b(inc|llc|ltd|gmbh|corp|corporation|co|limited|plc|ag|bv|sa|doo|d\.o\.o)\b\.?", " ", n)
    return re.sub(r"[^a-z0-9]", "", n)


def dedupe(new: list[Job], existing: dict[str, Job]) -> list[Job]:
    by_company: dict[str, list[Job]] = {}
    for j in existing.values():
        by_company.setdefault(company_key(j.company), []).append(j)

    chosen: dict[str, Job] = {}
    for j in sorted(new, key=lambda x: PREFERRED.get(x.source, 1)):
        if j.id in existing or j.id in chosen:
            continue
        ck = company_key(j.company)
        nt = normalize(j.title)
        dup = False
        if ck:
            for other in by_company.get(ck, []):
                if fuzz.token_sort_ratio(nt, normalize(other.title)) >= 92:
                    dup = True
                    break
        if dup:
            continue
        chosen[j.id] = j
        if ck:
            by_company.setdefault(ck, []).append(j)
    return list(chosen.values())
