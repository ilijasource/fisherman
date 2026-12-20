import streamlit as st

from fisherman.ui import privacy_banner, storage

st.title("🎣 Fisherman")
st.caption("Your personal job board - searches free job sources every morning and keeps only what fits you.")
privacy_banner()

s = storage()
profile = s.load_profile()

if not profile.configured:
    st.info("Welcome! Start with the setup wizard: your job title (or CV), your location, and how you want the daily digest.")
    st.page_link("views/setup.py", label="Start the setup wizard", icon="🧭")
    st.stop()

jobs = s.load_jobs()
state = s.load_state()
new = [j for j in jobs.values() if j.status == "new"]
active = [j for j in jobs.values() if j.status in ("saved", "applied", "interview", "offer")]

c1, c2, c3, c4 = st.columns(4)
c1.metric("New jobs", len(new))
c2.metric("In progress", len(active))
c3.metric("Watched companies", len(s.load_watchlist()))
c4.metric("Last search", (state.get("last_run") or "never")[:16].replace("T", " "))

st.subheader("Searching for")
st.write(", ".join(profile.selected_titles))
loc = profile.location
st.write(f"📍 {loc.country_name} · remote worldwide, remote in {loc.region}"
         + (f", remote in {', '.join(loc.neighbour_names)}" if loc.include_neighbours and loc.neighbour_names else "")
         + f", and any job located in {loc.country_name}")
st.write(f"⏰ Daily at {profile.run_hour_local:02d}:00 ({profile.timezone}) · jobs up to {profile.max_age_days} days old")

if state.get("last_stats"):
    ls = state["last_stats"]
    st.write(f"🎣 Last search: {ls.get('collected', 0)} jobs found → {ls.get('new_matches', 0)} kept"
             + (f" ({ls.get('flagged', 0)} flagged 🟠)" if ls.get("flagged") else ""))
    st.page_link("views/tide_chart.py", label="See the full picture on the Tide Chart", icon="🌊")

from fisherman.pipeline import feedback  # noqa: E402

for tip in feedback.suggestions(profile, state, jobs):
    st.info(f"💡 {tip['text']} You can untick it or keep it on the Tide Chart.")

st.page_link("views/jobs.py", label="Open my jobs", icon="📋")
