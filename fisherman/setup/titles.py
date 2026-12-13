"""Suggest related job titles one level below / same level / one level above."""
from __future__ import annotations

from typing import Optional

from .. import claude
from ..models import CVSummary, TitleGroups

SYSTEM = (
    "You are an experienced technical recruiter. You know how companies actually title "
    "their job ads, including common variations between startups and large companies."
)


def suggest_titles(seed_title: str, cv: Optional[CVSummary] = None) -> TitleGroups:
    cv_part = ""
    if cv:
        cv_part = (
            "\nCandidate background (from CV): "
            f"seniority={cv.seniority}, years={cv.years_experience}, skills={', '.join(cv.skills[:15])}, "
            f"industries={', '.join(cv.industries)}.\n"
        )
    prompt = (
        f"The candidate is looking for jobs titled: \"{seed_title}\".{cv_part}\n"
        "Return job titles as they appear in real job ads:\n"
        "- same: 5-7 titles at the SAME seniority for the same kind of work (synonyms and close variants, "
        "e.g. 'Backend Engineer', 'Backend Developer', 'Server-side Engineer')\n"
        "- below: 2-4 titles one seniority level BELOW\n"
        "- above: 2-4 titles one seniority level ABOVE (include the lead/manager track if it is a normal next step)\n"
        "- synonyms: short spelling variants/abbreviations of the core role used in titles "
        "(e.g. 'BE engineer', 'back-end'); may be empty\n"
        "- negative_keywords: 3-8 words that, if present in a title, mean it is a DIFFERENT role "
        "(e.g. for 'Backend Engineer': 'sales', 'support', 'frontend'). Never include seniority words.\n"
        "Do not repeat a title across groups. Use English titles."
    )
    groups = claude.ask_structured(prompt, TitleGroups, system=SYSTEM, effort="medium")
    seen: set[str] = set()
    for field in ("same", "below", "above"):
        clean = []
        for t in getattr(groups, field):
            k = t.strip().lower()
            if k and k not in seen:
                seen.add(k)
                clean.append(t.strip())
        setattr(groups, field, clean)
    return groups
