"""Fish Basket · my applications: a board from saved to offer, plus a table of every job."""
import pandas as pd
import streamlit as st

from fisherman import theme, ui
from fisherman.models import STATUSES, iso, utcnow
from fisherman.pipeline.dealbreakers import FLAG_LABELS
from fisherman.pipeline.salary import salary_text

ui.privacy_banner()
jobs = ui.jobs()

theme.page_header("Fish Basket", "Your applications, from saved to offer. "
                                 "Use the arrows to move a job to the next stage.")

COLS = [
    ("saved", "Saved", "keepers", theme.TEAL, "Save jobs from Today's Catch"),
    ("applied", "Applied", "line in the water", theme.LAV, "Nothing sent yet"),
    ("interview", "Interview", "something is nibbling", theme.MOON, "No interviews yet"),
    ("offer", "Offer", "landed it!", theme.LEAF, "No offers yet. Keep casting!"),
    ("rejected", "Rejected", "got away", theme.CORAL, "Nothing got away"),
]
ORDER = [c[0] for c in COLS]

board, table = st.tabs(["Board", "All jobs (table)"])

with board:
    st.html("<style>" + "".join(f".st-key-col_{k}{{box-shadow:inset 0 4px 0 0 {c}}}" for k, _n, _f, c, _e in COLS) + "</style>")
    cols = st.columns(len(COLS), gap="small")
    for ci, (key, name, fun, color, empty) in enumerate(COLS):
        items = sorted((j for j in jobs.values() if j.status == key),
                       key=lambda j: j.status_updated or j.effective_date, reverse=True)
        with cols[ci], st.container(key=f"col_{key}"):
            st.html(f'<div class="fm-colhead"><div><h2 style="color:{color}">{name}</h2>'
                    f'<span class="muted" style="font-size:13px">{fun}</span></div><span class="n">{len(items)}</span></div>')
            if not items:
                st.html(f'<p class="fm-empty">{empty}</p>')
            for j in items:
                with st.container(key=f"kcard_{j.id}"):
                    st.html(f'<div class="fm-kcard"><h4>{theme.esc(j.title)}</h4>'
                            f'<p class="co">{theme.esc(j.company or "Unknown company")}</p>'
                            f'<div style="display:flex;flex-wrap:wrap;gap:6px">{theme.type_badge(j.work_type)}'
                            + (f'<span class="badge" style="background:#3a2414;color:{theme.FLAG}" '
                               f'title="{theme.esc("; ".join(FLAG_LABELS.get(f.kind, f.kind) for f in j.flags))}">'
                               f'{len(j.flags)} flag{"s" if len(j.flags) > 1 else ""}</span>' if j.flags else "")
                            + "</div>"
                            + (f'<p class="note">{theme.esc(j.notes)}</p>' if j.notes else "") + "</div>")
                    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center", gap=None):
                        st.button("", key=f"left_{j.id}", icon=":material/chevron_left:", disabled=ci == 0,
                                  on_click=ui.set_status, args=(j.id, ORDER[max(ci - 1, 0)]),
                                  help=f"Back to {COLS[ci - 1][1]}" if ci else None)
                        with st.popover("", icon=":material/edit_note:", help="Notes"):
                            st.text_area("Notes", value=j.notes, key=f"note_{j.id}", height=100,
                                         placeholder="Recruiter's name, interview date, salary talk…")
                            st.button("Save note", key=f"savenote_{j.id}", type="primary",
                                      on_click=ui.set_note, args=(j.id, f"note_{j.id}"))
                            st.link_button("Open post", j.url, icon=":material/open_in_new:")
                        st.button("", key=f"right_{j.id}", icon=":material/chevron_right:", disabled=ci == len(COLS) - 1,
                                  on_click=ui.set_status, args=(j.id, ORDER[min(ci + 1, len(COLS) - 1)]),
                                  help=f"On to {COLS[ci + 1][1]}" if ci < len(COLS) - 1 else None)
    st.caption("Released jobs and jobs marked *not interested* are only in the table.")

with table:
    LABELS = {"new": "🆕 New", "saved": "⭐ Saved", "applied": "📨 Applied", "interview": "🗣️ Interview",
              "offer": "🎉 Offer", "rejected": "❌ Rejected", "not_interested": "🙅 Not interested",
              "hidden": "🗑️ Released (hide forever)"}
    if not jobs:
        st.info("No jobs yet. They appear after the first cast.")
        st.stop()
    c1, c2, c3 = st.columns([3, 2, 3])
    status_f = c1.multiselect("Status", [s_ for s_ in STATUSES if s_ != "hidden"],
                              default=["new", "saved", "applied", "interview", "offer"], format_func=LABELS.get)
    sources = sorted({j.source for j in jobs.values()})
    src_f = c2.multiselect("Source", sources, default=[])
    q = c3.text_input("Search title / company")
    rows = []
    for j in jobs.values():
        if (status_f and j.status not in status_f) or (src_f and j.source not in src_f):
            continue
        if q and q.lower() not in f"{j.title} {j.company}".lower():
            continue
        posted = j.effective_date[:10]
        if j.date_source == "first_seen":
            posted = f"date unknown · first seen {posted}"
        rows.append({
            "id": j.id, "_sort": j.effective_date, "status": j.status, "title": j.title,
            "check the bait": " | ".join(f"🟠 {FLAG_LABELS.get(f.kind, f.kind)}: {f.text}" for f in j.flags),
            "company": j.company, "work type": j.work_type,
            "where": ("⚠️ " if j.needs_review else "") + (j.location_scope or j.location_raw),
            "salary": salary_text(j), "posted": posted, "source": j.source, "link": j.url, "notes": j.notes,
        })
    st.caption(f"{len(rows)} of {len(jobs)} jobs")
    if rows:
        df = pd.DataFrame(rows).sort_values("_sort", ascending=False)
        edited = st.data_editor(
            df, hide_index=True, use_container_width=True, height=min(38 + 35 * len(df), 640), key="jobs_editor",
            disabled=["id", "_sort", "title", "company", "work type", "where", "check the bait", "salary", "posted",
                      "source", "link"],
            column_config={
                "id": None, "_sort": None,
                "check the bait": st.column_config.TextColumn("Check the bait", width="medium",
                                                              help="Things in the ad that may rule you out."),
                "status": st.column_config.SelectboxColumn("Status", options=STATUSES, required=True, width="small"),
                "link": st.column_config.LinkColumn("Open", display_text="open ↗", width="small"),
                "notes": st.column_config.TextColumn("Notes", width="medium"),
                "title": st.column_config.TextColumn("Title", width="medium"),
            })
        if st.button("Save table changes", type="primary"):
            changed = 0
            for _, row in edited.iterrows():
                j = jobs.get(row["id"])
                if j and (row["status"] != j.status or (row["notes"] or "") != j.notes):
                    j.status, j.notes, j.status_updated = row["status"], row["notes"] or "", iso(utcnow())
                    changed += 1
            if changed:
                ui.storage().save_jobs(jobs, f"Tracker: update {changed} job(s)")
                st.session_state["_toast"] = f"Saved {changed} change(s)."
                st.rerun()
            else:
                st.info("Nothing changed.")
