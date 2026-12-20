import pandas as pd
import streamlit as st

from fisherman.collectors.discovery import ats_from_url
from fisherman.models import WatchCompany
from fisherman import theme
from fisherman.ui import storage

theme.page_header("Fishing Spots", "Company watchlist: career boards checked every day (free, with real posting dates). "
                  "Added by the weekly discovery (if a Serper key is set) or by you.")

s = storage()
wl = s.load_watchlist()

theme.section("Add a spot")
with st.form("add"):
    url = st.text_input("Paste a job or careers URL",
                        placeholder="https://jobs.lever.co/examplecompany/… or https://examplecompany.teamtailor.com/jobs/…",
                        help="Open one of the company's job ads and copy the address from your browser.")
    name = st.text_input("Company name (optional)")
    if st.form_submit_button("Add spot", type="primary"):
        found = ats_from_url(url.strip())
        if not found:
            st.error("Couldn't recognise that URL. Supported: Greenhouse, Lever, Ashby, Workable, SmartRecruiters, "
                     "Teamtailor (company.teamtailor.com) and Personio (company.jobs.personio.de).")
        else:
            wc = WatchCompany(ats=found[0], slug=found[1], name=name, origin="manual")
            wl[wc.key] = wc
            s.save_watchlist(wl, f"Watchlist: add {wc.key}")
            st.success(f"Added {wc.ats} · {wc.slug}")
            st.rerun()

if not wl:
    st.info("No companies yet.")
    st.stop()

df = pd.DataFrame([{"key": c.key, "remove": False, "ats": c.ats, "slug": c.slug, "name": c.name,
                    "origin": c.origin, "jobs last run": c.last_jobs, "errors": c.errors} for c in wl.values()])
theme.section("Your spots", f"{len(wl)} companies")
edited = st.data_editor(df, hide_index=True, use_container_width=True,
                        disabled=["key", "ats", "slug", "origin", "jobs last run", "errors"],
                        column_config={"key": None, "remove": st.column_config.CheckboxColumn("Remove")})
if st.button("Save"):
    for _, row in edited.iterrows():
        if row["remove"]:
            wl.pop(row["key"], None)
        elif row["key"] in wl:
            wl[row["key"]].name = row["name"] or ""
    s.save_watchlist(wl, "Watchlist: edit")
    st.success("Saved")
    st.rerun()
st.caption("Companies with 3+ errors in a row probably moved to another career site - remove them.")
