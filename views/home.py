"""The Lake · dashboard: how the job search is going this month."""
from collections import Counter
from datetime import timedelta

import streamlit as st

from fisherman import theme, ui
from fisherman.models import utcnow
from fisherman.pipeline import feedback

ui.privacy_banner()
profile, state, jobs = ui.profile(), ui.state(), ui.jobs()

if not profile.configured:
    theme.page_header("The Lake", "Dashboard: how your job search is going.")
    with st.container(key="panel_welcome"):
        st.html('<div class="fm-quiet">' + theme.icon_svg("fish", theme.TEAL, 56)
                + '<h2 class="fm-h2">Welcome aboard</h2><p class="fm-sub" style="max-width:520px">'
                  "Start with Bait &amp; Line: your job title (or CV), where you live, and when the daily "
                  "search should run. After that Fisherman casts every morning and keeps only what fits.</p></div>")
        with st.container(horizontal=True, horizontal_alignment="center"):
            st.page_link("views/setup.py", label="Open Bait & Line", icon=":material/phishing:")
    st.stop()

now = utcnow()


def _day(v: str) -> str:
    return (v or "")[:10]


new = [j for j in jobs.values() if j.status == "new"]
basket = [j for j in jobs.values() if j.status in ("saved", "applied", "interview", "offer")]
interviews = [j for j in jobs.values() if j.status in ("interview", "offer")]
released = [j for j in jobs.values() if j.status in ("hidden", "not_interested")]

with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="bottom"):
    theme.page_header("The Lake", "Dashboard: how your job search is going this month.")
    st.page_link("views/jobs.py", label="See today's catch", icon=":material/set_meal:")

theme.tiles([
    ("Today's catch", len(new), "new jobs waiting for a look", theme.MOON),
    ("In the basket", len(basket), "saved or in progress", theme.TEAL),
    ("Interviews", len(interviews), "nibbling on your line", theme.LAV),
    ("Released", len(released), "hidden for good, never shown again", theme.CORAL),
])

for tip in feedback.suggestions(profile, state, jobs, now):
    st.info(f"💡 {tip['text']} You can untick it or keep it on the Tide Chart.")

# ------------------------------------------------------------------ catch per day + funnel
c1, c2 = st.columns([2, 1], gap="large")
with c1, st.container(key="panel_perday"):
    per_day = Counter(_day(j.first_seen) for j in jobs.values())
    days = []
    for i in range(13, -1, -1):
        d = (now - timedelta(days=i)).date()
        v = per_day.get(d.isoformat(), 0)
        days.append((d.strftime("%d") if i else "Today", v, f"{d.strftime('%a %d %b')}: {v} new jobs"))
    theme.section("Catch per day", "New matching jobs found each morning, last 14 days")
    st.html(theme.column_chart(days)
            + '<p class="fm-legend muted" style="font-size:13px"><span><i style="background:#ffd86b"></i>Today</span>'
              '<span><i style="background:#26b0aa"></i>Earlier days · hover a bar for the exact number</span></p>')

with c2, st.container(key="panel_funnel"):
    # how far each job in the basket got; a rejection usually comes after applying
    reached = {"saved": 0, "applied": 0, "interview": 0, "offer": 0}
    order = ["saved", "applied", "interview", "offer"]
    for j in jobs.values():
        st_ = "applied" if j.status == "rejected" else j.status
        if st_ in order:
            for k in order[: order.index(st_) + 1]:
                reached[k] += 1
    names = {"saved": ("Saved", theme.TEAL), "applied": ("Applied", theme.LAV),
             "interview": ("Interview", theme.MOON), "offer": ("Offer", theme.LEAF)}
    top = max(reached["saved"], 1)
    rows = []
    for k in order:
        name, color = names[k]
        v = reached[k]
        pct = f"{round(v / top * 100)}%" if k != "saved" and reached["saved"] else ""
        rows.append(f'<div title="{name}: {v}" style="display:flex;flex-direction:column;gap:6px">'
                    f'<div style="display:flex;justify-content:space-between;font-size:14px;font-weight:700">'
                    f'<span>{name}</span><span>{v} <span class="muted" style="font-weight:600">{pct}</span></span></div>'
                    f'<div style="height:18px;background:#1d2652"><div style="height:18px;width:{v / top * 100:.0f}%;'
                    f'background:{color};box-shadow:inset 0 3px 0 0 rgba(255,255,255,.3)"></div></div></div>')
    if reached["interview"]:
        note = f"{reached['interview']} of your {reached['saved']} saved jobs reached an interview. Nice bite rate!"
    elif reached["applied"]:
        note = "Lines are in the water. Interviews usually take a week or two to bite."
    else:
        note = "No applications yet. Applying to saved jobs is the next step."
    theme.section("From catch to offer", "Your application funnel, live from the Fish Basket")
    st.html('<div style="display:flex;flex-direction:column;gap:14px">' + "".join(rows) + "</div>"
            f'<p class="fm-note">{theme.esc(note)}</p>')

# ------------------------------------------------------------------ sources + kind of water
since = (now - timedelta(days=30)).isoformat()
recent = [j for j in jobs.values() if j.first_seen >= since]

c1, c2 = st.columns(2, gap="large")
with c1, st.container(key="panel_sources"):
    by_src = Counter(theme.source_name(j.source) for j in recent)
    theme.section("Where they bite", f"Matching jobs by source, last 30 days ({len(recent)} fish)")
    if by_src:
        st.html(theme.bar_rows([(n, v, f"{n}: {v} jobs") for n, v in by_src.most_common(10)]))
    else:
        st.caption("Nothing caught in the last 30 days yet.")
    st.page_link("views/tide_chart.py", label="Full Tide Chart", icon=":material/waves:")

with c2, st.container(key="panel_water"):
    theme.section("What kind of water", "Work type and why each job fits where you live, last 30 days")
    wt = Counter(j.work_type for j in recent)
    total = sum(wt.values())
    if total:
        segs = "".join(f'<div title="{theme.TYPE_NAME[k]}: {wt[k]} jobs" style="width:{wt[k] / total * 100:.1f}%;'
                       f'background:{theme.TYPE_COLOR[k]};box-shadow:inset 0 3px 0 0 rgba(255,255,255,.3)"></div>'
                       for k in theme.TYPE_COLOR if wt.get(k))
        legend = "".join(f'<span><i style="background:{theme.TYPE_COLOR[k]}"></i><b>{theme.TYPE_NAME[k]}</b> '
                         f'<span class="muted">{wt[k]} · {round(wt[k] / total * 100)}%</span></span>'
                         for k in theme.TYPE_COLOR if wt.get(k))
        known = {"Remote worldwide", "Remote in your region", "Remote in a neighbouring country",
                 "Remote in your country", "Hybrid in your country", "On-site in your country",
                 "Remote (no location restriction listed)"}
        fits = Counter((j.match_reason if j.match_reason in known else
                        ("Needs a check" if j.needs_review else "Checked by AI")) for j in recent)
        fits = Counter({k.replace(" (no location restriction listed)", ", no limit listed"): v for k, v in fits.items()})
        st.html('<span class="pf" style="font-size:15px;color:#cdd4fb">Work type</span>'
                f'<div style="display:flex;gap:2px;height:26px;margin-top:10px">{segs}</div>'
                f'<div class="fm-legend">{legend}</div>'
                '<div style="height:18px"></div><span class="pf" style="font-size:15px;color:#cdd4fb">Location fit</span>'
                '<div style="height:10px"></div>'
                + theme.bar_rows([(n, v, f"{n}: {v} jobs") for n, v in fits.most_common()], color=theme.MOON))
    else:
        st.caption("Nothing caught in the last 30 days yet.")

# ------------------------------------------------------------------ what we're fishing for
with st.container(key="panel_search"):
    loc = profile.location
    theme.section("Fishing for")
    st.html(" ".join(theme.badge(t) for t in profile.selected_titles))
    st.markdown(
        f"📍 **{loc.country_name}** · remote worldwide, remote in {loc.region}"
        + (f", remote in {', '.join(loc.neighbour_names)}" if loc.include_neighbours and loc.neighbour_names else "")
        + f", and any job located in {loc.country_name}  \n"
        f"⏰ Every morning at {profile.run_hour_local:02d}:00 ({profile.timezone}) · jobs up to {profile.max_age_days} days old")
    ls = state.get("last_stats")
    if ls:
        st.caption(f"Last cast: {ls.get('collected', 0)} jobs checked → {ls.get('new_matches', 0)} kept"
                   + (f" ({ls.get('flagged', 0)} with a flag to check)" if ls.get("flagged") else ""))
