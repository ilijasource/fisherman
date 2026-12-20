"""Job tracker: filter, change status, add notes."""
import pandas as pd
import streamlit as st

from fisherman.models import STATUSES, iso, utcnow
from fisherman.pipeline.dealbreakers import FLAG_LABELS
from fisherman.pipeline.salary import salary_text
from fisherman.ui import privacy_banner, storage

st.title("📋 My jobs")
privacy_banner()

s = storage()
jobs = s.load_jobs()
if not jobs:
    st.info("No jobs yet. They appear after the first daily search (or run one now from Settings).")
    st.stop()

LABELS = {"new": "🆕 New", "saved": "⭐ Saved", "applied": "📨 Applied", "interview": "🗣️ Interview",
          "offer": "🎉 Offer", "rejected": "❌ Rejected", "not_interested": "🙅 Not interested", "hidden": "🗑️ Hide forever"}

c1, c2, c3, c4 = st.columns([2, 2, 2, 3])
status_f = c1.multiselect("Status", [s_ for s_ in STATUSES if s_ != "hidden"],
                          default=["new", "saved", "applied", "interview", "offer"], format_func=LABELS.get)
wt_f = c2.multiselect("Work type", ["remote", "hybrid", "onsite", "unknown"], default=[])
sources = sorted({j.source for j in jobs.values()})
src_f = c3.multiselect("Source", sources, default=[])
q = c4.text_input("Search title / company")
t1, t2 = st.columns(2)
review_only = t1.toggle("Only jobs that need a location check", value=False)
hide_flagged = t2.toggle("Hide flagged jobs", value=False,
                         help="Flagged = the ad mentions something that may rule you out "
                              "(work permit, language, clearance, relocation or a salary below your floor).")

rows = []
for j in jobs.values():
    if status_f and j.status not in status_f:
        continue
    if wt_f and j.work_type not in wt_f:
        continue
    if src_f and j.source not in src_f:
        continue
    if q and q.lower() not in f"{j.title} {j.company}".lower():
        continue
    if review_only and not j.needs_review:
        continue
    if hide_flagged and j.flags:
        continue
    posted = j.effective_date[:10]
    if j.date_source == "first_seen":
        posted = f"date unknown · first seen {posted}"
    rows.append({
        "id": j.id, "_sort": j.effective_date, "status": j.status, "title": j.title,
        "check the bait": " | ".join(f"🟠 {FLAG_LABELS.get(f.kind, f.kind)}: {f.text}" for f in j.flags),
        "company": j.company,
        "work type": j.work_type, "where": ("⚠️ " if j.needs_review else "") + (j.location_scope or j.location_raw),
        "salary": salary_text(j),
        "posted": posted, "source": j.source, "link": j.url, "notes": j.notes,
        "why": j.match_reason,
    })

flagged = sum(1 for j in jobs.values() if j.flags)
st.caption(f"{len(rows)} of {len(jobs)} jobs" + (f" · {flagged} flagged 🟠" if flagged else ""))
if not rows:
    st.stop()

df = pd.DataFrame(rows).sort_values("_sort", ascending=False)
edited = st.data_editor(
    df, hide_index=True, use_container_width=True, height=min(38 + 35 * len(df), 700), key="jobs_editor",
    disabled=["id", "_sort", "title", "company", "work type", "where", "check the bait", "salary", "posted",
              "source", "link", "why"],
    column_config={
        "id": None,
        "_sort": None,
        "check the bait": st.column_config.TextColumn(
            "Check the bait", width="medium",
            help="Things in the ad that may rule you out. Nothing is hidden because of them."),
        "status": st.column_config.SelectboxColumn("Status", options=STATUSES, required=True, width="small"),
        "link": st.column_config.LinkColumn("Open", display_text="open ↗", width="small"),
        "notes": st.column_config.TextColumn("Notes", width="medium"),
        "title": st.column_config.TextColumn("Title", width="medium"),
    },
)

if st.button("💾 Save changes", type="primary"):
    changed = 0
    for _, row in edited.iterrows():
        j = jobs.get(row["id"])
        if not j:
            continue
        if row["status"] != j.status or (row["notes"] or "") != j.notes:
            j.status = row["status"]
            j.notes = row["notes"] or ""
            j.status_updated = iso(utcnow())
            changed += 1
    if changed:
        s.save_jobs(jobs, f"Tracker: update {changed} job(s)")
        st.success(f"Saved {changed} change(s). Jobs set to 'hidden' disappear and never come back.")
        st.rerun()
    else:
        st.info("Nothing changed.")
