"""Country → continent, sub-region, neighbouring countries and "remote wording".

Neighbours and regions come from a bundled dataset (mledoze/countries),
not from the AI, so they are always the same and always correct. Claude can
optionally add extra words (main cities, local spellings) during setup.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import BaseModel

from ..models import LocationProfile

DATA = Path(__file__).resolve().parent.parent / "data_static" / "countries.json"

EU = {"AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV",
      "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE"}
EEA_EXTRA = {"IS", "LI", "NO"}
MENA_SUB = {"Western Asia", "Northern Africa"}

# Words employers use for "remote, but only from this part of the world".
REGION_PHRASES = {
    "Europe": ["Europe", "European", "EMEA", "CET", "CEST", "Central European Time", "European time zones",
               "European timezone", "UTC+1", "UTC+2", "GMT+1", "GMT+2"],
    "Africa": ["Africa", "EMEA", "African"],
    "Asia": ["APAC", "Asia", "Asia Pacific", "Asia-Pacific"],
    "Oceania": ["APAC", "Oceania", "Asia Pacific", "ANZ", "Australia/NZ"],
    "Americas": ["Americas"],
}
SUBREGION_PHRASES = {
    "North America": ["North America", "NA", "NAMER", "US/Canada"],
    "South America": ["LATAM", "Latin America", "South America"],
    "Central America": ["LATAM", "Latin America", "Central America"],
    "Caribbean": ["LATAM", "Latin America", "Caribbean"],
    "Western Asia": ["Middle East", "MENA", "EMEA", "GCC"],
    "Northern Africa": ["MENA", "North Africa"],
    "Southeast Europe": ["Balkans", "Eastern Europe", "CEE", "SEE"],
    "Eastern Europe": ["Eastern Europe", "CEE"],
    "Central Europe": ["Central Europe", "CEE", "DACH"],
    "Northern Europe": ["Nordics", "Northern Europe"],
    "Western Europe": ["Western Europe"],
    "Southern Europe": ["Southern Europe"],
}


@lru_cache(maxsize=1)
def countries() -> dict[str, dict]:
    return json.loads(DATA.read_text(encoding="utf-8"))


def find_country(text: str) -> Optional[str]:
    """Return ISO2 code for a country name / code / alternative spelling."""
    t = text.strip().lower()
    if not t:
        return None
    data = countries()
    if t.upper() in data:
        return t.upper()
    for code, c in data.items():
        names = [c["name"], c["official"], *c["alt"]]
        if any(t == n.lower() for n in names):
            return code
    for code, c in data.items():  # loose prefix match ("united king" → GB)
        if c["name"].lower().startswith(t) and len(t) >= 4:
            return code
    return None


def country_names() -> list[tuple[str, str]]:
    return sorted(((c["name"], code) for code, c in countries().items()), key=lambda x: x[0])


def aliases_for(code: str) -> list[str]:
    c = countries()[code]
    out = {c["name"], c["official"]}
    out.update(a for a in c["alt"] if len(a) >= 4 and a.isascii())
    if c.get("demonym"):
        out.add(c["demonym"])  # "Serbian-based", "German residents"
    return sorted(out)


def build_location(code: str, include_neighbours: bool = True, extra_aliases: Optional[list[str]] = None) -> LocationProfile:
    data = countries()
    c = data[code]
    region = c["region"]
    sub = c["subregion"]
    phrases: list[str] = list(REGION_PHRASES.get(region, []))
    phrases += SUBREGION_PHRASES.get(sub, [])
    if code in EU:
        phrases += ["EU", "European Union", "EEA", "EU timezones"]
    elif code in EEA_EXTRA:
        phrases += ["EEA"]
    if region == "Americas" and sub in ("North America",):
        phrases += ["North America"]
    seen, uniq = set(), []
    for p in phrases:
        if p.lower() not in seen:
            seen.add(p.lower())
            uniq.append(p)
    aliases = aliases_for(code) + list(extra_aliases or [])
    return LocationProfile(
        country_code=code,
        country_name=c["name"],
        region=region,
        subregion=sub,
        neighbours=c["borders"],
        neighbour_names=[data[b]["name"] for b in c["borders"] if b in data],
        region_phrases=uniq,
        country_aliases=sorted(set(aliases)),
        include_neighbours=include_neighbours,
    )


def other_place_names(loc: LocationProfile) -> list[str]:
    """Names of places that are NOT the user's country/neighbours, used to spot
    'Remote - USA only' style restrictions."""
    data = countries()
    mine = {loc.country_code, *(loc.neighbours if loc.include_neighbours else [])}
    out = []
    for code, c in data.items():
        if code in mine:
            continue
        out.append(c["name"])
        out += [a for a in c["alt"] if len(a) >= 4 and a.isascii() and a.lower() not in ("republic",)]
    out += ["USA", "U.S.", "US only", "US-based", "UK", "UAE", "North America", "LATAM", "Latin America",
            "APAC", "Americas", "Canada", "Asia", "Africa", "Oceania", "Middle East", "Europe", "EMEA"]
    # Remove phrases that are actually the user's own region.
    own = {p.lower() for p in loc.region_phrases}
    return sorted({p for p in out if p.lower() not in own})


class _Places(BaseModel):
    cities: list[str]
    local_names: list[str]


def enrich_with_cities(loc: LocationProfile) -> LocationProfile:
    """Ask Claude for the country's main cities and local spellings, so that
    on-site/hybrid ads that only say "Belgrade" or "Novi Sad" are recognised."""
    from .. import claude

    prompt = (
        f"List the 12 largest cities/business hubs of {loc.country_name} as written in English job ads "
        f"(cities), and any other names of the country used in job ads, including the local-language name "
        f"(local_names)."
    )
    res = claude.ask_structured(prompt, _Places, effort="low", max_tokens=2000)
    extra = [c for c in res.cities + res.local_names if c and len(c) >= 3]
    loc.country_aliases = sorted(set(loc.country_aliases) | set(extra))
    return loc
