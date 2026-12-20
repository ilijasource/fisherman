"""Setup wizard: 1) job title / CV → 2) location → 3) sources → 4) schedule & email."""
from zoneinfo import available_timezones

import streamlit as st

from fisherman.models import TitleGroups, iso, utcnow
from fisherman.setup import location as locmod
from fisherman.setup import strategy
from fisherman import theme
from fisherman.ui import dealbreaker_inputs, need_claude, privacy_banner, storage

theme.page_header("Bait & Line", "Search setup: what you fish for, where you live, and when Fisherman casts.")
privacy_banner()

s = storage()
if "wiz" not in st.session_state:
    st.session_state.wiz = {"step": 1, "profile": s.load_profile()}
wiz = st.session_state.wiz
profile = wiz["profile"]

STEPS = ["The bait · job title", "The water · location", "The spots · sources", "The schedule · time & email"]
st.progress(wiz["step"] / len(STEPS), text=f"Step {wiz['step']} of {len(STEPS)}: {STEPS[wiz['step'] - 1]}")


def go(step: int):
    wiz["step"] = step
    st.rerun()


# ------------------------------------------------------------------ STEP 1
if wiz["step"] == 1:
    st.subheader("What job are you looking for?")
    col1, col2 = st.columns([3, 2])
    with col1:
        title = st.text_input("Job title", value=profile.seed_title, placeholder="e.g. Backend Engineer")
    with col2:
        cv_file = st.file_uploader("…or upload your CV (PDF / DOCX)", type=["pdf", "docx"])

    if cv_file and st.button("Read my CV", disabled=not need_claude()):
        from fisherman.setup.cv_parser import extract_text, parse_cv
        with st.spinner("Reading your CV…"):
            try:
                cv = parse_cv(extract_text(cv_file.name, cv_file.getvalue()))
                profile.cv = cv
                profile.seed_title = cv.current_title
                if cv.industries:
                    profile.industry = cv.industries[0]
                st.rerun()
            except Exception as e:
                st.error(f"Could not read the CV: {e}")

    if profile.cv:
        st.success(f"From your CV: **{profile.cv.current_title}** · {profile.cv.seniority} · "
                   f"{profile.cv.years_experience or '?'} yrs · {', '.join(profile.cv.skills[:8])}")

    if title and title != profile.seed_title:
        profile.seed_title = title

    if st.button("Suggest related titles", type="primary", disabled=not (profile.seed_title and need_claude())):
        from fisherman.setup.titles import suggest_titles
        with st.spinner("Looking for similar titles and one level up/down…"):
            try:
                profile.title_groups = suggest_titles(profile.seed_title, profile.cv)
                profile.selected_titles = [profile.seed_title] + profile.title_groups.same
            except Exception as e:
                st.error(f"Claude could not suggest titles: {e}")

    g: TitleGroups = profile.title_groups
    if g.same or g.below or g.above:
        st.markdown("**Tick the titles to include** (same level is pre-ticked):")
        chosen: list[str] = []
        cols = st.columns(3)
        grouped = {t.lower() for t in g.below + g.same + g.above}
        same = [profile.seed_title] + [t for t in g.same if t.lower() != profile.seed_title.lower()]
        # titles picked earlier (e.g. added by hand) stay visible so re-running the wizard never drops them
        same += [t for t in profile.selected_titles if t.lower() not in grouped and t not in same]
        for col, (label, items) in zip(cols, [("⬇️ One level below", g.below),
                                               ("➡️ Same level", same),
                                               ("⬆️ One level above", g.above)]):
            with col:
                st.markdown(f"*{label}*")
                for t in items:
                    if st.checkbox(t, value=t in profile.selected_titles, key=f"t_{t}"):
                        chosen.append(t)
        custom = st.text_input("Add your own titles (comma separated)", key="custom_titles")
        chosen += [c.strip() for c in custom.split(",") if c.strip()]
        neg = st.text_input("Exclude titles containing (comma separated)", value=", ".join(g.negative_keywords))
        g.negative_keywords = [n.strip() for n in neg.split(",") if n.strip()]
        profile.selected_titles = list(dict.fromkeys(chosen))
        st.caption(f"{len(profile.selected_titles)} titles selected")
        if st.button("Next → Location", type="primary", disabled=not profile.selected_titles):
            go(2)

# ------------------------------------------------------------------ STEP 2
elif wiz["step"] == 2:
    st.subheader("Where do you live?")
    names = locmod.country_names()
    labels = [n for n, _ in names]
    codes = [c for _, c in names]
    idx = codes.index(profile.location.country_code) if profile.location.country_code in codes else labels.index("Germany")
    country = st.selectbox("Country", labels, index=idx)
    code = codes[labels.index(country)]
    include_nb = st.toggle("Also match remote jobs restricted to neighbouring countries", value=profile.location.include_neighbours)
    loc = locmod.build_location(code, include_nb,
                                extra_aliases=[a for a in profile.location.country_aliases] if code == profile.location.country_code else None)
    st.markdown(
        f"- **Continent:** {loc.region} · **Sub-region:** {loc.subregion}\n"
        f"- **Neighbours:** {', '.join(loc.neighbour_names) or 'none'}\n"
        f"- **Region wording we accept in remote ads:** {', '.join(loc.region_phrases)}"
    )
    st.info("Jobs that match: remote worldwide · remote in your region"
            + (" · remote in a neighbouring country" if include_nb else "")
            + f" · on-site / hybrid / remote located in {loc.country_name}.")
    st.markdown("**What could rule a job out for you?**")
    st.caption("Fisherman reads each ad for these and adds a warning flag. It never hides a job because of them.")
    dealbreaker_inputs(profile, "wiz", country_code=code)
    c1, c2 = st.columns(2)
    if c1.button("← Back"):
        go(1)
    if c2.button("Next → Sources", type="primary"):
        if need_claude():
            with st.spinner(f"Adding main cities of {loc.country_name}…"):
                try:
                    loc = locmod.enrich_with_cities(loc)
                except Exception as e:
                    st.warning(f"Could not add cities ({e}); continuing with country names only.")
        profile.location = loc
        go(3)

# ------------------------------------------------------------------ STEP 3
elif wiz["step"] == 3:
    st.subheader("Where should we search?")
    reg = strategy.registry()
    if "niche_suggested" not in wiz:
        with st.spinner("Picking job boards that fit your profile…"):
            wiz["niche_suggested"] = strategy.pick_niche_sources(profile)
    builtin = reg["builtin"]
    st.markdown("**Always-on sources** (untick to disable)")
    disabled = []
    for b in builtin:
        if not st.checkbox(b["name"], value=b["id"] not in profile.disabled_sources, key=f"b_{b['id']}"):
            disabled.append(b["id"])
    profile.disabled_sources = disabled

    niche = {n["id"]: n["name"] for n in reg["niche"]}
    default = profile.niche_sources or wiz["niche_suggested"]
    picked = st.multiselect("Extra job boards for your field (suggested by Claude)", list(niche),
                            default=[d for d in default if d in niche], format_func=lambda i: niche[i])
    profile.niche_sources = picked

    profile.xray_queries = strategy.build_xray_queries(profile)
    with st.expander(f"Google X-Ray searches ({len(profile.xray_queries)} built)"):
        for q in profile.xray_queries[:8]:
            st.code(q.query, language=None)
        st.caption("All of them (as clickable links, filtered to the past month) are on the Sonar page.")
    st.caption("Tip: add a free Serper key (SERPER_API_KEY) to let Fisherman run some of these automatically once a week "
               "to discover hiring companies for your watchlist.")
    c1, c2 = st.columns(2)
    if c1.button("← Back"):
        go(2)
    if c2.button("Next → Schedule", type="primary"):
        go(4)

# ------------------------------------------------------------------ STEP 4
elif wiz["step"] == 4:
    st.subheader("When and where should we send new jobs?")
    tzs = sorted(available_timezones())
    profile.timezone = st.selectbox("Your timezone", tzs, index=tzs.index(profile.timezone) if profile.timezone in tzs else tzs.index("UTC"))
    profile.run_hour_local = st.slider("Search every morning at (hour)", 0, 23, profile.run_hour_local)
    profile.email_to = st.text_input("Send the daily digest to (email)", value=profile.email_to)
    profile.max_age_days = st.number_input("Only jobs posted within the last … days", 7, 60, profile.max_age_days)
    c1, c2 = st.columns(2)
    if c1.button("← Back"):
        go(3)
    if c2.button("✅ Save setup", type="primary"):
        profile.configured = True
        profile.updated_at = iso(utcnow())
        s.save_profile(profile, "Setup wizard: save profile")
        st.session_state.pop("wiz", None)
        st.success("Saved! The daily search will pick this up. Press Cast the line at the top to run a first search now.")
        st.balloons()
