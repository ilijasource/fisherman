"""Salary: read the range from a job, and flag jobs that pay below your floor.

Only jobs that state a salary in *your* currency are compared - no exchange
rates, so no guessing. Every period is turned into a yearly amount first.
"""
from __future__ import annotations

import re
from typing import Optional

from ..models import Flag, Job, Profile

# How many of each period make a year (220 working days, 1,760 working hours).
PER_YEAR = {"year": 1, "month": 12, "week": 52, "day": 220, "hour": 1760}

PERIOD_WORDS = {
    "year": ["year", "yr", "annual", "annually", "annum", "p.a", "pa", "yearly", "jahr", "an"],
    "month": ["month", "mo", "monthly", "mth", "monat", "mois", "mes"],
    "week": ["week", "wk", "weekly"],
    "day": ["day", "daily", "diem"],
    "hour": ["hour", "hr", "hourly", "h"],
}
SYMBOLS = {"€": "EUR", "£": "GBP", "$": "USD", "us$": "USD", "c$": "CAD", "ca$": "CAD", "a$": "AUD",
           "au$": "AUD", "chf": "CHF", "zł": "PLN", "kr": "SEK", "¥": "JPY", "₹": "INR"}
CODES = ["EUR", "USD", "GBP", "CHF", "CAD", "AUD", "NZD", "PLN", "SEK", "NOK", "DKK", "CZK", "HUF", "RON",
         "RSD", "BGN", "TRY", "JPY", "SGD", "INR", "BRL", "MXN", "ZAR", "AED", "ILS"]
CURRENCY_SIGN = {"EUR": "€", "USD": "$", "GBP": "£"}

_CODE_RE = re.compile(r"\b(" + "|".join(CODES) + r")\b", re.I)
_SYMBOL_RE = re.compile(r"(us\$|c\$|ca\$|au\$|a\$|€|£|\$|¥|₹|zł|\bchf\b)", re.I)
_NUM_RE = re.compile(r"(\d{1,3}(?:[.,\s']\d{3})+|\d+(?:[.,]\d{1,2})?)\s*([kKmM])?(?![\w])")


def normalise_period(value: Optional[str]) -> str:
    """'annual', 'per-year-salary', '1 YEAR', 'monthly', 'hourly'… → year/month/week/day/hour."""
    v = str(value or "").lower()
    for period in ("hour", "day", "week", "month", "year"):
        if any(re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", v) for w in PERIOD_WORDS[period]):
            return period
    return ""


def _number(raw: str, suffix: str) -> Optional[float]:
    s = raw.replace(" ", "").replace("'", "")
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", s):        # 60,000 / 60.000 / 1.200.000
        value = float(re.sub(r"[.,]", "", s))
    else:
        value = float(s.replace(",", "."))
    if suffix.lower() == "k":
        value *= 1_000
    elif suffix.lower() == "m":
        value *= 1_000_000
    return value


def _guess_period(top: float) -> str:
    if top >= 15_000:
        return "year"
    if top >= 700:
        return "month"
    return "hour"


def parse_salary(text: str) -> Optional[tuple[float, Optional[float], str, str]]:
    """'€60k – €75k', '$70,000–90,000/yr', '4.000 EUR/month' → (min, max, currency, period).

    Returns None when there is no currency or no believable amount.
    """
    if not text:
        return None
    t = text.strip()
    m = _CODE_RE.search(t)
    if m:
        currency = m.group(1).upper()
    else:
        s = _SYMBOL_RE.search(t)
        if not s:
            return None
        currency = SYMBOLS.get(s.group(1).lower(), "")
        if not currency:
            return None
    amounts = []
    for num, suffix in _NUM_RE.findall(t):
        try:
            v = _number(num, suffix)
        except ValueError:
            continue
        if v is None or v < 5 or (1900 <= v <= 2100 and not suffix):  # skip years like 2026
            continue
        amounts.append(v)
        if len(amounts) == 2:
            break
    if not amounts:
        return None
    # "60-75k": the k on the second number applies to the first one too.
    if len(amounts) == 2 and amounts[0] < 1_000 <= amounts[1] and amounts[1] / amounts[0] >= 500:
        amounts[0] *= 1_000
    lo = min(amounts)
    hi = max(amounts) if len(amounts) == 2 and max(amounts) != lo else None
    period = normalise_period(re.sub(r"[\d.,€£$]", " ", t)) or _guess_period(hi or lo)
    return lo, hi, currency, period


def set_salary(job: Job, lo, hi, currency, period) -> None:
    """Fill the structured salary fields from a source's own data."""
    try:
        lo = float(lo) if lo not in (None, "", 0, "0") else None
        hi = float(hi) if hi not in (None, "", 0, "0") else None
    except (TypeError, ValueError):
        return
    if lo is None and hi is None:
        return
    if lo is not None and hi is not None and hi < lo:
        lo, hi = hi, lo
    job.salary_min = lo if lo is not None else hi
    job.salary_max = hi if (hi is not None and hi != job.salary_min) else None
    job.salary_currency = str(currency or "").upper()[:3]
    job.salary_period = normalise_period(period) or _guess_period(job.salary_max or job.salary_min)


def fill_from_text(job: Job) -> None:
    """When a source only gives a text like '€60k - €75k', read the numbers out of it."""
    if job.salary_min is not None or not job.salary:
        return
    parsed = parse_salary(job.salary)
    if parsed:
        job.salary_min, job.salary_max, job.salary_currency, job.salary_period = parsed


def yearly(amount: float, period: str) -> float:
    return amount * PER_YEAR.get(period or "year", 1)


def money(amount: float, currency: str) -> str:
    sign = CURRENCY_SIGN.get(currency)
    return f"{sign}{amount:,.0f}" if sign else f"{amount:,.0f} {currency}"


def salary_flag(job: Job, profile: Profile) -> Optional[Flag]:
    """A 'salary' flag when the job pays (at most) less than your floor, in your currency."""
    if not profile.salary_floor or job.salary_min is None:
        return None
    if job.salary_currency != profile.salary_currency.upper():
        return None
    top = yearly(job.salary_max or job.salary_min, job.salary_period)
    floor = yearly(profile.salary_floor, profile.salary_period)
    if top >= floor:
        return None
    cur = job.salary_currency
    return Flag(kind="salary",
                text=f"Pays up to {money(top, cur)}/yr, below your {money(floor, cur)}/yr floor")


def salary_text(job: Job) -> str:
    """What to show: the source's own text, else the structured range."""
    if job.salary:
        return job.salary
    if job.salary_min is None:
        return ""
    cur = job.salary_currency
    rng = money(job.salary_min, cur)
    if job.salary_max:
        rng += f" – {money(job.salary_max, cur)}"
    return f"{rng} / {job.salary_period or 'year'}"
