"""Deal-breaker scan: read the ad for requirements that can rule you out.

Looks for work-permit / citizenship rules, required languages, security
clearance and relocation, plus a salary below your floor. Nothing is hidden:
each find becomes a flag on the job with the sentence it came from, and you
decide. Rules only, no AI, so it is free and works the same every day.

"Nice to have" style wording (plus, bonus, preferred, ideally…) is ignored.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Iterable, Optional

from ..models import Flag, Job, Profile
from ..setup.location import EEA_EXTRA, EU, countries, find_country
from .salary import fill_from_text, salary_flag

MAX_TEXT = 200
MAX_FLAGS = 6

# ------------------------------------------------------------------ text helpers
SENTENCE_RE = re.compile(r"\s*•\s*|(?<=[.!?])\s+(?=[A-Z0-9\"'(])|\s+[-–*]\s+(?=[A-Z])")
CLAUSE_END_RE = re.compile(r"[,;:.!?()]|\s(?:but|while|whereas|and\s+(?:ideally|preferably))\s", re.I)
SOFT_RE = re.compile(
    r"\b(?:plus|nice[- ]to[- ]have|bonus|advantage|advantageous|preferred|preferably|ideally|desirable|"
    r"beneficial|helpful|not (?:a )?(?:must|required|requirement|necessary)|optional|welcome|appreciated|"
    r"would be great|is great|a big plus|considered an asset|an asset)\b", re.I)


def sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE_RE.split(text or "") if s and len(s.strip()) > 3]


def _soft(sentence: str, start: int, end: int) -> bool:
    """Is the requirement at sentence[start:end] only a 'nice to have'?"""
    before = sentence[max(0, start - 60):start]
    # look back to the last hard break only, so "Polish is a plus, but fluent German is required"
    # still counts as a requirement while "Ideally, you speak German" does not
    cut = max((m.end() for m in re.finditer(r";|\b(?:but|however|while|whereas)\b", before, re.I)), default=0)
    before = before[cut:]
    m = CLAUSE_END_RE.search(sentence, end)
    after = sentence[end:m.start() if m else len(sentence)]
    return bool(SOFT_RE.search(before) or SOFT_RE.search(after) or SOFT_RE.search(sentence[start:end]))


def _cut(sentence: str) -> str:
    s = sentence.strip(" •-–*")
    return s if len(s) <= MAX_TEXT else s[:MAX_TEXT - 1].rstrip() + "…"


# ------------------------------------------------------------------ places
REGION_WORDS = {
    "europe": "Europe", "european": "Europe", "emea": "EMEA",
    "north america": "North America", "americas": "Americas", "latam": "Latin America",
    "latin america": "Latin America", "apac": "Asia", "asia": "Asia", "africa": "Africa",
    "oceania": "Oceania", "middle east": "Middle East",
}
SPECIAL_AREAS = {
    "eu": EU, "e.u": EU, "european union": EU,
    "eea": EU | EEA_EXTRA, "european economic area": EU | EEA_EXTRA,
    "schengen": (EU - {"IE", "CY"}) | EEA_EXTRA | {"CH"}, "schengen area": (EU - {"IE", "CY"}) | EEA_EXTRA | {"CH"},
    "us": {"US"}, "u.s": {"US"}, "usa": {"US"}, "u.s.a": {"US"}, "united states": {"US"},
    "america": {"US"}, "american": {"US"},
    "uk": {"GB"}, "u.k": {"GB"}, "britain": {"GB"}, "great britain": {"GB"}, "british": {"GB"},
    "england": {"GB"},
}
STOP_WORDS = {"the", "a", "an", "one", "of", "any", "our", "your", "their"}


@lru_cache(maxsize=1)
def _demonyms() -> dict[str, str]:
    return {c["demonym"].lower(): code for code, c in countries().items() if c.get("demonym")}


def _region_codes(name: str) -> set[str]:
    data = countries()
    if name == "EMEA":
        return {c for c, d in data.items() if d["region"] in ("Europe", "Africa") or d["subregion"] == "Western Asia"}
    if name == "Middle East":
        return {c for c, d in data.items() if d["subregion"] == "Western Asia"}
    if name == "North America":
        return {c for c, d in data.items() if d["subregion"] == "North America"}
    if name == "Latin America":
        return {c for c, d in data.items() if d["subregion"] in ("South America", "Central America", "Caribbean")}
    return {c for c, d in data.items() if d["region"] == name}


def resolve_area(words: str) -> Optional[set[str]]:
    """'the EU and …' → EU codes; 'Germany or Austria' → {'DE'}; 'Europe' → all of Europe."""
    tokens = [t for t in re.split(r"\s+", words.strip()) if t]
    while tokens and tokens[0].lower().strip(",") in STOP_WORDS:
        tokens = tokens[1:]
    for n in range(min(4, len(tokens)), 0, -1):
        phrase = " ".join(tokens[:n]).lower().strip(" ,;:()'\"").rstrip(".")
        phrase = re.sub(r"[’']s$", "", phrase)
        if not phrase:
            continue
        if phrase in SPECIAL_AREAS:
            return set(SPECIAL_AREAS[phrase])
        if phrase in REGION_WORDS:
            return _region_codes(REGION_WORDS[phrase])
        if phrase in _demonyms():
            return {_demonyms()[phrase]}
        if len(phrase) >= 4 or phrase.isupper():
            code = find_country(phrase)
            if code and (n > 1 or len(phrase) >= 4):
                return {code}
    return None


def coverage(profile: Profile) -> set[str]:
    """Countries where you may already work. EU/EEA/Swiss citizens get the whole EEA + CH."""
    rights = profile.work_rights or ([profile.location.country_code] if profile.location.country_code else [])
    out: set[str] = set()
    for r in rights:
        r = r.strip().upper()
        if r in ("EU", "EEA"):
            out |= EU | EEA_EXTRA
        elif r == "UK":
            out.add("GB")
        elif r:
            out.add(r)
    if out & (EU | EEA_EXTRA | {"CH"}):
        out |= EU | EEA_EXTRA | {"CH"}
    return out


# ------------------------------------------------------------------ permit / citizenship
_AREA = r"(?P<area>[A-Za-z][\w.'’-]*(?:\s+[A-Za-z][\w.'’-]*){0,3})"
PERMIT_AREA_RES = [
    re.compile(r"\b(?:authori[sz]ed|eligible|entitled|permitted|legally (?:able|allowed)|allowed|the right|right)\s+"
               r"to (?:live and )?work (?:legally )?(?:in|within|for|from)\s+" + _AREA, re.I),
    re.compile(r"\b(?:must|should|need to|needs to|required to|have to|has to|will need to)\s+(?:already\s+)?"
               r"(?:be\s+)?(?:currently\s+)?(?:based|reside|residing|live|living|located|a resident)\s+(?:in|within|of)\s+"
               + _AREA, re.I),
    re.compile(r"\b(?:(?:only|exclusively)\s+(?:open\s+to|for|accepting)|open\s+(?:only|exclusively)\s+to)\s+(?:candidates|applicants|people|residents)\s+"
               r"(?:based\s+|located\s+|living\s+)?(?:in|from)\s+" + _AREA, re.I),
    re.compile(r"\b(?:citizen(?:ship)?|nationality|national|passport)\s+(?:of|from)\s+" + _AREA, re.I),
    re.compile(r"\b(?P<area>U\.?S\.?A?|EU|E\.U\.|UK|U\.K\.|[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+"
               r"(?:citizen(?:ship)?s?|nationals?|nationality|passport(?: holders?)?|work (?:permit|authori[sz]ation|visa)|"
               r"permanent residen(?:t|ce|cy)|residency|residents?)\b"),
]
PERMIT_PLAIN_RE = re.compile(
    r"\b(?:no|not able to offer|unable to (?:offer|provide)|cannot|can't|can not|do not|don't|does not|doesn't|"
    r"will not|won't|are not able to|is not able to|not (?:currently )?(?:offer|provide|providing|offering))\s+"
    r"(?:offer\s+|provide\s+|currently\s+)?(?:any\s+)?(?:visa\s+|work\s+permit\s+|immigration\s+)?sponsor(?:ship|ing)?\b"
    r"|\bsponsorship (?:is )?not (?:available|offered|possible|provided)\b"
    r"|\b(?:valid|existing|current)\s+work\s+(?:permit|authori[sz]ation|visa)\b"
    r"|\bwork (?:permit|authori[sz]ation) (?:is )?(?:required|needed|mandatory)\b"
    r"|\b(?:proof of )?(?:the )?right to work\b"
    r"|\bcitizenship (?:is )?(?:required|mandatory)\b"
    r"|\bgreen card\b", re.I)

# "right to work in the country where you live" is no restriction at all
BENIGN_PERMIT_RE = re.compile(
    r"\b(?:country|location|place) (?:where |that )?you(?:'re| are)? (?:live|living|reside|residing|based|located)|"
    r"your (?:country|place|location) of residence|where(?:ver)? you (?:live|reside|are based)", re.I)


def _permit_flags(sents: list[str], profile: Profile, job: Job) -> Iterable[Flag]:
    mine = coverage(profile)
    seen: set[str] = set()
    for s in sents:
        named = False
        for rx in PERMIT_AREA_RES:
            for m in rx.finditer(s):
                area = resolve_area(m.group("area"))
                if area is None:
                    continue
                named = True
                if _soft(s, m.start(), m.end()) or area & mine:
                    continue
                key = ",".join(sorted(area))[:60]
                if key not in seen:
                    seen.add(key)
                    yield Flag(kind="permit", text=_cut(s))
                break
        if named:
            continue
        m = PERMIT_PLAIN_RE.search(s)
        if not m or _soft(s, m.start(), m.end()) or BENIGN_PERMIT_RE.search(s):
            continue
        if "green card" in m.group(0).lower():
            if "US" in mine:
                continue
        elif job.work_type in ("onsite", "hybrid"):
            # kept on-site / hybrid jobs are in your own country, where you may already work
            continue
        if "plain" not in seen:
            seen.add("plain")
            yield Flag(kind="permit", text=_cut(s))


# ------------------------------------------------------------------ languages
LANGUAGES: dict[str, list[str]] = {
    "English": ["english"],
    "German": ["german", "deutsch"],
    "French": ["french", "français", "francais"],
    "Spanish": ["spanish", "español", "espanol", "castilian"],
    "Italian": ["italian", "italiano"],
    "Portuguese": ["portuguese", "português", "portugues"],
    "Dutch": ["dutch", "nederlands", "flemish"],
    "Polish": ["polish", "polski"],
    "Swedish": ["swedish", "svenska"],
    "Norwegian": ["norwegian", "norsk"],
    "Danish": ["danish", "dansk"],
    "Finnish": ["finnish", "suomi"],
    "Czech": ["czech", "čeština", "cestina"],
    "Slovak": ["slovak", "slovenčina"],
    "Hungarian": ["hungarian", "magyar"],
    "Romanian": ["romanian", "română", "romana"],
    "Bulgarian": ["bulgarian"],
    "Greek": ["greek"],
    "Turkish": ["turkish", "türkçe"],
    "Russian": ["russian"],
    "Ukrainian": ["ukrainian"],
    "Serbian": ["serbian", "srpski"],
    "Croatian": ["croatian", "hrvatski"],
    "Slovenian": ["slovenian", "slovene"],
    "Estonian": ["estonian"],
    "Latvian": ["latvian"],
    "Lithuanian": ["lithuanian"],
    "Hebrew": ["hebrew"],
    "Arabic": ["arabic"],
    "Hindi": ["hindi"],
    "Japanese": ["japanese"],
    "Korean": ["korean"],
    "Chinese": ["chinese", "mandarin", "cantonese"],
    "Vietnamese": ["vietnamese"],
    "Thai": ["thai"],
    "Indonesian": ["indonesian", "bahasa"],
}
_ALIAS = {a: lang for lang, names in LANGUAGES.items() for a in names}
_LANG = r"(?P<lang>" + "|".join(sorted(map(re.escape, _ALIAS), key=len, reverse=True)) + r")"
# a language word followed by one of these is about a place / market, not a skill
_NOT_SKILL = (r"(?![\w-])(?!\s+(?:market|markets|customers?|clients?|compan(?:y|ies)|office|offices|team|teams|entity|"
              r"subsidiary|law|legal|tax|startup|start-up|accounting|payroll|regulations?|users?|audience|region|"
              r"business(?:es)?|government|authorit(?:y|ies)|public|healthcare|banks?|citizens?|nationals?|"
              r"residents?|work|passport|speaking (?:market|countries|region)))")
LANG_RES = [
    # fluent / native / C1 / proficient … (up to 4 words) … German
    re.compile(r"\b(?:fluent|fluency|fluently|native|mother[- ]tongue|proficient|proficiency|business[- ]level|"
               r"business[- ]fluent|professional[- ]level|working proficiency|c1|c2|b2|speak|speaks|speaking|communicate|"
               r"write and speak|written and spoken|verbal and written)\b(?:\W+\w+){0,4}?\W+" + _LANG + _NOT_SKILL, re.I),
    # excellent / strong / very good … German (short reach)
    re.compile(r"\b(?:excellent|strong|very good|good|perfect|solid|command of|knowledge of)\b(?:\W+\w+){0,1}?\W+"
               + _LANG + _NOT_SKILL, re.I),
    # German (C1) / German language skills / German is a must
    re.compile(r"\b" + _LANG + r"(?:\s+language)?\s*(?:skills\s*)?\(?\s*(?:c1|c2|b2)\b", re.I),
    re.compile(r"\b" + _LANG + r"(?:\s+language)?\s+(?:skills|proficiency|fluency|knowledge)\b", re.I),
    re.compile(r"\b" + _LANG + r"(?:\s+language)?(?:\s+skills)?\s+(?:is|are)\s+(?:a\s+)?(?:must|required|mandatory|"
               r"essential|necessary|needed|a requirement)\b", re.I),
    re.compile(r"\b" + _LANG + r"\s+(?:native\s+)?speaker\b|\b" + _LANG.replace("lang>", "lang2>") +
               r"[- ]speaking\s+(?:role|position|candidates?|applicants?)\b", re.I),
]

STOPWORDS = {
    "English": "the and of to with you we for our are will your this that be in is on as",
    "German": "und der die das mit für wir sie ist ein eine du bei auf nicht dich deine unsere zu von im",
    "French": "et le la les des une pour avec vous nous est dans sur du au votre notre qui",
    "Spanish": "el los las y para con una por que tu nuestro nuestra del se es en",
    "Dutch": "het een en van voor met wij je jij ons onze bij naar zijn ook",
    "Italian": "il di per con un una che sono siamo nel della alla tuo nostra gli",
    "Portuguese": "o os para com um uma você nós em do da dos das seu sua",
    "Polish": "i w z na do oraz się jest dla nie jako przez",
    "Swedish": "och att det som för med är på av vi du din våra",
}
_STOP = {lang: set(words.split()) for lang, words in STOPWORDS.items()}
_WORD_RE = re.compile(r"[a-zà-ÿßæøåąćęłńóśźż]+", re.I)


def ad_language(text: str) -> Optional[str]:
    """The main language an ad is written in, by counting common little words."""
    words = [w.lower() for w in _WORD_RE.findall(text[:3000])]
    if len(words) < 40:
        return None
    scores = {lang: sum(1 for w in words if w in stop) for lang, stop in _STOP.items()}
    best = max(scores, key=scores.get)
    if best == "English" or scores[best] < 0.12 * len(words) or scores[best] < 1.5 * scores["English"]:
        return None
    return best


def _known(profile: Profile) -> set[str]:
    return {l.strip().lower() for l in (profile.languages or ["English"])}


def _language_flags(sents: list[str], profile: Profile, job: Job) -> Iterable[Flag]:
    known = _known(profile)
    seen: set[str] = set()
    written = ad_language(job.description)
    if written and written.lower() not in known:
        seen.add(written)
        yield Flag(kind="language", text=f"The ad is written in {written}")
    for s in sents:
        for rx in LANG_RES:
            for m in rx.finditer(s):
                alias = (m.groupdict().get("lang") or m.groupdict().get("lang2") or "").lower()
                lang = _ALIAS.get(alias)
                if not lang or lang.lower() in known or lang in seen:
                    continue
                if _soft(s, m.start(), m.end()):
                    continue
                seen.add(lang)
                yield Flag(kind="language", text=_cut(s))


# ------------------------------------------------------------------ clearance / relocation
CLEARANCE_RE = re.compile(
    r"\b(?:security clearance|(?:active|current|valid)\s+(?:secret|top secret|ts|ts/sci|sc|dv)\b|top secret|ts/sci|"
    r"(?:sc|dv|nv1|nv2|baseline|secret|public trust)\s+(?:level\s+)?(?:cleared|clearance)|bpss|"
    r"(?:obtain|hold|maintain|eligible for|able to obtain)\s+(?:a\s+|an\s+)?(?:\w+\s+)?clearance|clearance (?:is )?required)\b",
    re.I)
RELOCATION_RE = re.compile(
    r"\b(?:must|required to|need to|needs to|expected to|will need to|willing(?:ness)? to|able to|prepared to|"
    r"open to)\s+relocate\b|\brelocation (?:is |will be )?(?:required|mandatory|necessary|a must|expected)\b|"
    r"\brequires? (?:you to )?relocat(?:e|ion)\b|\bmust (?:move|be willing to move) to\b", re.I)


def _simple_flags(sents: list[str], rx: re.Pattern, kind: str) -> Iterable[Flag]:
    for s in sents:
        m = rx.search(s)
        if m and not _soft(s, m.start(), m.end()):
            yield Flag(kind=kind, text=_cut(s))
            return


# ------------------------------------------------------------------ entry point
def scan(job: Job, profile: Profile) -> list[Flag]:
    sents = sentences(job.description)
    flags: list[Flag] = []
    flags += _permit_flags(sents, profile, job)
    flags += _language_flags(sents, profile, job)
    if not profile.has_clearance:
        flags += _simple_flags(sents, CLEARANCE_RE, "clearance")
    if not profile.open_to_relocation:
        flags += _simple_flags(sents, RELOCATION_RE, "relocation")
    fill_from_text(job)
    sal = salary_flag(job, profile)
    if sal:
        flags.append(sal)
    return flags[:MAX_FLAGS]


FLAG_LABELS = {
    "permit": "Work permit",
    "language": "Language",
    "clearance": "Security clearance",
    "relocation": "Relocation",
    "salary": "Salary",
}

# Main language per country (only languages the scan knows), to pre-fill the setup.
COUNTRY_LANGUAGE = {
    "DE": "German", "AT": "German", "CH": "German", "LI": "German", "FR": "French", "BE": "French",
    "LU": "French", "ES": "Spanish", "MX": "Spanish", "AR": "Spanish", "CO": "Spanish", "CL": "Spanish",
    "PE": "Spanish", "IT": "Italian", "PT": "Portuguese", "BR": "Portuguese", "NL": "Dutch", "PL": "Polish",
    "SE": "Swedish", "NO": "Norwegian", "DK": "Danish", "FI": "Finnish", "CZ": "Czech", "SK": "Slovak",
    "HU": "Hungarian", "RO": "Romanian", "MD": "Romanian", "BG": "Bulgarian", "GR": "Greek", "CY": "Greek",
    "TR": "Turkish", "RU": "Russian", "UA": "Ukrainian", "RS": "Serbian", "ME": "Serbian", "BA": "Serbian",
    "HR": "Croatian", "SI": "Slovenian", "EE": "Estonian", "LV": "Latvian", "LT": "Lithuanian",
    "IL": "Hebrew", "AE": "Arabic", "SA": "Arabic", "EG": "Arabic", "MA": "Arabic", "JP": "Japanese",
    "KR": "Korean", "CN": "Chinese", "TW": "Chinese", "HK": "Chinese", "VN": "Vietnamese", "TH": "Thai",
    "ID": "Indonesian", "IN": "Hindi",
}


def default_languages(country_code: str) -> list[str]:
    native = COUNTRY_LANGUAGE.get(country_code)
    return ["English"] + ([native] if native else [])
