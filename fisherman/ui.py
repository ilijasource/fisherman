"""Helpers shared by the Streamlit pages."""
from __future__ import annotations

import os

import streamlit as st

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
