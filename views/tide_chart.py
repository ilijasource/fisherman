"""Tide Chart · search analytics: what the daily search found, where, and why jobs were dropped."""
from datetime import datetime, timedelta

import altair as alt
import pandas as pd
import streamlit as st

from fisherman.collectors.ats import POLLERS
from fisherman.models import iso, utcnow
from fisherman.pipeline import feedback, scheduling
from fisherman.pipeline.dealbreakers import FLAG_LABELS
from fisherman.setup import strategy
from fisherman import theme
from fisherman.ui import privacy_banner, storage

theme.page_header("Tide Chart", "Search analytics: what the daily search found, where it came from, and why jobs were left out.")
privacy_banner()

s = storage()
profile = s.load_profile()
state = s.load_state()
jobs = s.load_jobs()
watch = s.load_watchlist()
runs: list[dict] = state.get("runs", [])
now = utcnow()

# ------------------------------------------------------------------ suggestions
tips = feedback.suggestions(profile, state, jobs, now)
for tip in tips:
    with st.container(border=True):
        st.markdown(f"💡 {tip['text']}")
        c1, c2, _ = st.columns([1, 1, 4])
        if c1.button("Untick it", key=f"u_{tip['key']}", type="primary"):
            feedback.untick(profile, tip["title"])
            profile.updated_at = iso(now)
            s.save_profile(profile, f"Tide Chart: untick '{tip['title']}'")
            st.rerun()
        if c2.button("Keep it", key=f"k_{tip['key']}"):
            feedback.keep(profile, tip["key"])
            s.save_profile(profile, f"Tide Chart: keep '{tip['title']}'")
            st.rerun()

if not runs:
    st.info("No search history yet. The chart fills in after the first daily search "
            "(or press Cast the line at the top).")
    st.stop()


def _dt(v):
    try:
        return datetime.fromisoformat(v)
    except (TypeError, ValueError):
        return None


since = now - timedelta(days=30)
recent = [r for r in runs if (_dt(r.get("at")) or now) >= since]
last = runs[-1]

# ------------------------------------------------------------------ last run funnel
st.subheader("Last cast")
st.caption(f"{(last.get('at') or '')[:16].replace('T', ' ')} UTC")
stages = last.get("stages", {})
FUNNEL = [("collected", "Found by the sources"), ("new_unique", "New to you"), ("title_matched", "Right title"),
          ("fresh", "Recent enough"), ("new_matches", "Right place → kept")]
cols = st.columns(len(FUNNEL))
for col, (k, label) in zip(cols, FUNNEL):
    col.metric(label, stages.get(k, 0))
fdf = pd.DataFrame([{"step": label, "jobs": stages.get(k, 0), "order": i} for i, (k, label) in enumerate(FUNNEL)])
st.altair_chart(
    alt.Chart(fdf).mark_bar(color="#26b0aa", cornerRadiusEnd=3).encode(
        y=alt.Y("step:N", sort=alt.SortField("order"), title=None, axis=alt.Axis(labelLimit=220)),
        x=alt.X("jobs:Q", title="jobs"), tooltip=["step", "jobs"]).properties(height=200),
    use_container_width=True)

# ------------------------------------------------------------------ 30 day trend
st.subheader("Catch per day (last 30 days)")
CLEAN, FLAGGED = "kept, no flags", "kept, flagged"
trend = pd.DataFrame([{"day": (r.get("at") or "")[:10],
                       CLEAN: r.get("stages", {}).get("new_matches", 0) - r.get("stages", {}).get("flagged", 0),
                       FLAGGED: r.get("stages", {}).get("flagged", 0)} for r in recent])
if not trend.empty:
    trend = trend.groupby("day", as_index=False).sum()
    long = trend.melt("day", var_name="kind", value_name="jobs")
    st.altair_chart(
        alt.Chart(long).mark_bar().encode(
            x=alt.X("day:T", title=None), y=alt.Y("jobs:Q", title="new jobs", stack=True),
            color=alt.Color("kind:N", scale=alt.Scale(domain=[CLEAN, FLAGGED], range=["#26b0aa", "#dc7a30"]),
                            legend=alt.Legend(title=None, orient="top")),
            order=alt.Order("kind:N", sort="descending"),
            tooltip=["day:T", "kind", "jobs"]).properties(height=220),
        use_container_width=True)

# ------------------------------------------------------------------ why dropped + flags
c1, c2 = st.columns(2)
with c1:
    st.subheader("Why jobs were left out")
    st.caption("Last 30 days")
    dropped: dict[str, int] = {}
    for r in recent:
        for k, v in r.get("dropped", {}).items():
            dropped[k] = dropped.get(k, 0) + v
    names = {"title": "Different job title", "too_old": "Older than your limit", "location": "Wrong place"}
    if sum(dropped.values()):
        st.dataframe(pd.DataFrame([{"reason": names.get(k, k), "jobs": v} for k, v in dropped.items()]),
                     hide_index=True, use_container_width=True)
    else:
        st.caption("Nothing yet.")
with c2:
    st.subheader("Flags on kept jobs")
    st.caption("Last 30 days · flags warn, they never hide a job")
    flags: dict[str, int] = {}
    for r in recent:
        for k, v in r.get("flags", {}).items():
            flags[k] = flags.get(k, 0) + v
    undated = sum(r.get("undated", 0) for r in recent)
    rows = [{"flag": FLAG_LABELS.get(k, k), "jobs": v} for k, v in sorted(flags.items(), key=lambda x: -x[1])]
    if undated:
        rows.append({"flag": "Date unknown (first-seen date used)", "jobs": undated})
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    else:
        st.caption("No flags so far.")

# ------------------------------------------------------------------ sources
st.subheader("Sources")
st.caption("Last 30 days. A source that kept nothing for 30 days goes to **weekly** checks to save requests, "
           "and wakes up as soon as it finds a match. Tick *Keep daily* to stop that.")
reg = strategy.registry()
label = {b["id"]: b["name"] for b in reg["builtin"] + reg["niche"]}
ats_names = set(POLLERS)
pond: dict[str, dict] = {}
for j in jobs.values():
    src = "ats_watchlist" if j.source in ats_names else j.source
    row = pond.setdefault(src, {"saved": 0, "applied": 0})
    if j.status == "saved":
        row["saved"] += 1
    elif j.status in ("applied", "interview", "offer"):
        row["applied"] += 1

names_seen = list(dict.fromkeys(n for r in runs for n in r.get("sources", {})))
srows = []
for name in names_seen:
    tot = {"collected": 0, "title": 0, "kept": 0, "undated": 0}
    for r in recent:
        for k in tot:
            tot[k] += r.get("sources", {}).get(name, {}).get(k, 0)
    last_err = next((r["sources"][name].get("error", "") for r in reversed(runs) if name in r.get("sources", {})), "")
    lr = scheduling.last_ran(name, runs)
    sleeping = scheduling.source_sleeping(name, runs, profile, now)
    srows.append({
        "id": name, "source": label.get(name, name),
        "found": tot["collected"], "right title": tot["title"], "kept": tot["kept"],
        "saved": pond.get(name, {}).get("saved", 0), "applied": pond.get(name, {}).get("applied", 0),
        "undated": tot["undated"],
        "checks": "🌙 weekly (quiet)" if sleeping else "☀️ daily",
        "last run": lr.strftime("%Y-%m-%d") if lr else "",
        "last error": last_err,
        "keep daily": name in profile.always_daily,
    })
sdf = pd.DataFrame(srows)
edited = st.data_editor(
    sdf, hide_index=True, use_container_width=True, key="src_editor",
    disabled=[c for c in sdf.columns if c != "keep daily"],
    column_config={"id": None, "keep daily": st.column_config.CheckboxColumn("Keep daily")})

# ------------------------------------------------------------------ companies
st.subheader("Watched companies")
st.caption("A company with no job matching your titles for 60 days is checked weekly instead of daily.")
if watch:
    crows = []
    for c in watch.values():
        sleeping = scheduling.company_sleeping(c, profile, now)
        crows.append({
            "id": c.key, "company": c.name or c.slug, "system": c.ats,
            "last match": (c.last_match_at or "")[:10] or "none yet",
            "jobs last check": c.last_jobs, "errors in a row": c.errors, "last error": c.last_error,
            "checks": "🌙 weekly (quiet)" if sleeping else "☀️ daily",
            "keep daily": c.key in profile.always_daily,
        })
    cdf = pd.DataFrame(crows)
    cedited = st.data_editor(
        cdf, hide_index=True, use_container_width=True, key="co_editor",
        disabled=[c for c in cdf.columns if c != "keep daily"],
        column_config={"id": None, "keep daily": st.column_config.CheckboxColumn("Keep daily")})
else:
    cedited = None
    st.caption("No watched companies yet - add some on the Fishing Spots page.")

if st.button("💾 Save 'Keep daily' choices"):
    keep = set(profile.always_daily)
    for frame in (edited, cedited):
        if frame is None:
            continue
        for _, row in frame.iterrows():
            (keep.add if row["keep daily"] else keep.discard)(row["id"])
    profile.always_daily = sorted(keep)
    s.save_profile(profile, "Tide Chart: keep-daily sources")
    st.success("Saved")
    st.rerun()

# ------------------------------------------------------------------ serper
serper = state.get("serper", {})
if serper:
    st.subheader("Company discovery (Serper)")
    c1, c2, c3 = st.columns(3)
    c1.metric("Free searches used", serper.get("credits_used", 0), help="Serper gives 2,500 free searches at signup.")
    c2.metric("Left (of 2,500)", max(0, 2500 - int(serper.get("credits_used", 0))))
    c3.metric("Last discovery", (serper.get("last_run") or "never")[:10])
