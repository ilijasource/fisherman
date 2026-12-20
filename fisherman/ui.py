"""Helpers shared by the Streamlit pages."""
from __future__ import annotations

import os

import streamlit as st

from .models import Profile
from .storage import GitHubStorage, Storage, get_storage

SECRET_KEYS = ["ANTHROPIC_API_KEY", "SERPER_API_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY",
               "GMAIL_ADDRESS", "GMAIL_APP_PASSWORD", "GH_TOKEN", "GH_REPO", "GH_BRANCH"]


def secrets() -> dict:
    out = {}
    try:
        for k in SECRET_KEYS:
            if k in st.secrets:
                out[k] = str(st.secrets[k])
    except Exception:  # no secrets.toml at all (local run)
        pass
    for k in SECRET_KEYS:
        out.setdefault(k, os.environ.get(k, ""))
        if out[k] and k not in ("GH_TOKEN",):
            os.environ[k] = out[k]  # so the pipeline / Claude client can see them
    return out


def storage() -> Storage:
    if "storage" not in st.session_state:
        st.session_state.storage = get_storage(secrets())
    return st.session_state.storage


# ------------------------------------------------------------------ data, read once per run
# app.py calls begin_run() at the top of every run; pages then share one copy of each file.
# Button callbacks run *before* that, so they read straight from storage().

def begin_run() -> None:
    st.session_state["_run_cache"] = {}


def _cached(name: str, loader):
    cache = st.session_state.setdefault("_run_cache", {})
    if name not in cache:
        cache[name] = loader()
    return cache[name]


def profile() -> Profile:
    return _cached("profile", lambda: storage().load_profile())


def state() -> dict:
    return _cached("state", lambda: storage().load_state())


def jobs() -> dict:
    return _cached("jobs", lambda: storage().load_jobs())


def watchlist() -> dict:
    return _cached("watchlist", lambda: storage().load_watchlist())


def set_status(job_id: str, status: str) -> None:
    """Button callback: move one job to another status and save right away."""
    from .models import iso, utcnow
    s = storage()
    all_jobs = s.load_jobs()
    j = all_jobs.get(job_id)
    if not j or j.status == status:
        return
    j.status = status
    j.status_updated = iso(utcnow())
    s.save_jobs(all_jobs, f"Tracker: {j.title[:40]} → {status}")
    st.session_state["_toast"] = {"saved": f"Saved to your basket: {j.title}",
                                  "applied": f"Marked as applied: {j.title}",
                                  "hidden": f"Released: {j.title}. It won't come back.",
                                  }.get(status, f"Moved to {status.replace('_', ' ')}: {j.title}")


def set_note(job_id: str, widget_key: str) -> None:
    s = storage()
    all_jobs = s.load_jobs()
    j = all_jobs.get(job_id)
    if not j:
        return
    j.notes = (st.session_state.get(widget_key) or "").strip()
    s.save_jobs(all_jobs, f"Tracker: note on {j.title[:40]}")
    st.session_state["_toast"] = "Note saved"


def show_toast() -> None:
    msg = st.session_state.pop("_toast", None)
    if msg:
        st.toast(msg)


def cast_now() -> None:
    """The hero's 'Cast the line' button: run today's search here, without the email."""
    if not profile().configured:
        st.session_state["_toast"] = "Set up your search in Bait & Line first."
        st.rerun()
    secrets()
    from .pipeline.run_daily import run
    with st.spinner("Casting the line… this takes 1-3 minutes."):
        try:
            res = run(storage(), send_email=False)
            stats = res.get("stats") or {}
            st.session_state["_toast"] = (f"Reeled in {stats.get('new_matches', 0)} new jobs "
                                          f"from {stats.get('collected', 0)} checked.")
        except Exception as e:  # network trouble, a bad key...
            st.session_state["_toast"] = f"The line snapped: {e}"
    st.rerun()


def privacy_banner() -> None:
    s = storage()
    if isinstance(s, GitHubStorage):
        if "private_checked" not in st.session_state:
            st.session_state.private_checked = s.repo_is_private()
        if st.session_state.private_checked is False:
            st.error("⚠️ Your data repo is **public**. Anyone can read your CV summary and job list. "
                     "Make the repository private in GitHub → Settings → General → Danger zone.")


def need_claude() -> bool:
    if not secrets().get("ANTHROPIC_API_KEY"):
        st.warning("Add your `ANTHROPIC_API_KEY` to the app secrets to use the AI steps (see README).")
        return False
    return True


def dealbreaker_inputs(profile: Profile, prefix: str, country_code: str | None = None) -> None:
    """The 'what could rule a job out' questions (setup wizard and settings).

    Answers are only used to flag jobs, never to hide them."""
    from .pipeline.dealbreakers import LANGUAGES, default_languages
    from .pipeline.salary import CODES
    from .setup import location as locmod

    cc = country_code or profile.location.country_code
    if country_code and country_code != profile.location.country_code:   # wizard: a new country was picked
        profile.work_rights = [country_code]
        profile.languages = default_languages(country_code)
    langs = list(LANGUAGES)
    current = profile.languages if profile.languages != ["English"] else default_languages(cc)
    profile.languages = st.multiselect(
        "Languages you can work in", langs, default=[l for l in current if l in langs], key=f"{prefix}_langs_{cc}",
        help="Ads that require another language (e.g. 'fluent German') get a flag.")

    names = locmod.country_names()
    label_of = {code: name for name, code in names}
    options = ["EU"] + [code for _, code in names]
    rights = profile.work_rights or ([cc] if cc else [])
    profile.work_rights = st.multiselect(
        "Where you are allowed to work (citizenship or work permit)", options,
        default=[r for r in rights if r in options], key=f"{prefix}_rights_{cc}",
        format_func=lambda c: "Anywhere in the EU / EEA (EU citizen)" if c == "EU" else label_of.get(c, c),
        help="Ads that say 'must be authorised to work in …' somewhere else get a flag. EU citizens are "
             "covered for the whole EU/EEA and Switzerland automatically.")
    c1, c2 = st.columns(2)
    profile.open_to_relocation = c1.toggle("I'm open to relocating", value=profile.open_to_relocation,
                                           key=f"{prefix}_reloc")
    profile.has_clearance = c2.toggle("I hold a security clearance", value=profile.has_clearance,
                                      key=f"{prefix}_clear")

    c1, c2, c3 = st.columns([2, 1, 1])
    profile.salary_floor = int(c1.number_input(
        "Lowest salary you'd accept (0 = off)", 0, 10_000_000, int(profile.salary_floor), step=1000,
        key=f"{prefix}_floor",
        help="Jobs that state a lower salary in the same currency get a flag. Other currencies are not compared."))
    profile.salary_currency = c2.selectbox("Currency", CODES,
                                           index=CODES.index(profile.salary_currency) if profile.salary_currency in CODES else 0,
                                           key=f"{prefix}_cur")
    profile.salary_period = c3.selectbox("Per", ["year", "month"], index=0 if profile.salary_period == "year" else 1,
                                         key=f"{prefix}_per")
