import streamlit as st

from fisherman.setup.strategy import build_xray_queries, google_url
from fisherman.ui import storage

st.title("🔎 Google X-Ray searches")
st.caption("Ready-made Google searches that look inside company career sites. Click to open in Google. "
           "‘Past month’ uses Google's Tools → Any time → Past month filter. Note: that filter is based on when "
           "Google last saw the page, so always check the date on the job ad itself.")

profile = storage().load_profile()
if not profile.configured:
    st.info("Finish the setup wizard first.")
    st.stop()

past_month = st.toggle("Past month only", value=True)
queries = build_xray_queries(profile)
groups = {"ats": "Company career boards (ATS)", "board": "Other boards & LinkedIn", "general": "Company career pages"}
for kind, label in groups.items():
    items = [q for q in queries if q.kind == kind]
    if not items:
        continue
    st.subheader(label)
    for q in items:
        c1, c2 = st.columns([5, 1])
        c1.markdown(f"**{q.label}**  \n`{q.query}`")
        c2.link_button("Open ↗", google_url(q.query, past_month))

st.divider()
st.markdown("Found a company you like on Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Teamtailor or Personio? "
            "Add it to the **Company watchlist** and its jobs are checked every day automatically.")
