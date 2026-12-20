import streamlit as st

from fisherman.models import iso, utcnow
from fisherman.setup import strategy
from fisherman import theme
from fisherman.ui import dealbreaker_inputs, privacy_banner, secrets, storage

theme.page_header("Tackle Box", "Settings: titles, location, deal-breakers, sources and schedule.")
privacy_banner()
s = storage()
profile = s.load_profile()
if not profile.configured:
    st.info("Set up your search in Bait & Line first.")
    st.stop()

st.subheader("Titles")
all_titles = list(dict.fromkeys(profile.selected_titles + profile.title_groups.below + profile.title_groups.same
                                + profile.title_groups.above))
profile.selected_titles = st.multiselect("Titles to search", all_titles, default=profile.selected_titles)
extra = st.text_input("Add titles (comma separated)")
profile.selected_titles += [t.strip() for t in extra.split(",") if t.strip() and t.strip() not in profile.selected_titles]
neg = st.text_input("Exclude titles containing", ", ".join(profile.title_groups.negative_keywords))
profile.title_groups.negative_keywords = [n.strip() for n in neg.split(",") if n.strip()]

st.subheader("Location")
st.write(f"{profile.location.country_name} ({profile.location.region}) - change it in Bait & Line.")
profile.location.include_neighbours = st.toggle(
    f"Match remote jobs restricted to neighbours ({', '.join(profile.location.neighbour_names)})",
    value=profile.location.include_neighbours)

st.subheader("Deal-breakers")
st.caption("Fisherman reads each ad for these and adds a warning flag. It never hides a job because of them.")
dealbreaker_inputs(profile, "set")

st.subheader("Sources")
reg = strategy.registry()
cols = st.columns(2)
disabled = []
for i, b in enumerate(reg["builtin"]):
    if not cols[i % 2].checkbox(b["name"], value=b["id"] not in profile.disabled_sources, key=f"s_{b['id']}"):
        disabled.append(b["id"])
profile.disabled_sources = disabled
niche = {n["id"]: n["name"] for n in reg["niche"]}
profile.niche_sources = st.multiselect("Extra job boards", list(niche), default=[n for n in profile.niche_sources if n in niche],
                                       format_func=lambda i: niche[i])
profile.serper_weekly_budget = st.number_input("Max Serper searches per week (discovery)", 0, 200, profile.serper_weekly_budget,
                                               help="Serper gives 2,500 free searches at signup. 40/week lasts about a year.")

st.subheader("Schedule & email")
c1, c2, c3 = st.columns(3)
profile.run_hour_local = c1.slider("Hour", 0, 23, profile.run_hour_local)
profile.email_to = c2.text_input("Digest email", profile.email_to)
profile.max_age_days = c3.number_input("Max job age (days)", 7, 60, profile.max_age_days)

if st.button("Save settings", type="primary", icon=":material/save:"):
    profile.xray_queries = strategy.build_xray_queries(profile)
    profile.updated_at = iso(utcnow())
    s.save_profile(profile, "Settings: update profile")
    st.success("Saved")

st.divider()
st.subheader("Cast with options")
st.caption("Runs the same search as the daily job, right here. Takes 1-3 minutes. "
           "The Cast the line button at the top does the same without the email.")
c1, c2 = st.columns(2)
no_email = c1.checkbox("Don't send the email", value=True)
force_disc = c2.checkbox("Also run company discovery now", value=False)
if st.button("Cast now", icon=":material/phishing:"):
    secrets()
    from fisherman.pipeline.run_daily import run
    with st.spinner("Searching…"):
        res = run(s, send_email=not no_email, force_discovery=force_disc)
    st.success(f"Done: {res.get('stats')}")

st.page_link("views/tide_chart.py", label="See how each source is doing on the Tide Chart", icon=":material/waves:")

st.divider()
if st.button("Redo Bait & Line (keeps your tracked jobs)", icon=":material/restart_alt:"):
    st.session_state.pop("wiz", None)
    st.switch_page("views/setup.py")
