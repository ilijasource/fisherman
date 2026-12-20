"""Today's Catch · new jobs as cards. Save, apply, release or open each one; changes save at once."""
from datetime import timedelta

import streamlit as st

from fisherman import theme, ui
from fisherman.models import utcnow
from fisherman.pipeline.dealbreakers import FLAG_LABELS
from fisherman.pipeline.salary import salary_text

ui.privacy_banner()
profile, jobs = ui.profile(), ui.jobs()

theme.page_header("Today's Catch", "New jobs that match your titles and location. "
                                   "Save the good ones to your basket, release the rest.")

new = sorted((j for j in jobs.values() if j.status == "new"), key=lambda j: j.effective_date, reverse=True)

# ------------------------------------------------------------------ filters
counts = {k: sum(1 for j in new if j.work_type == k) for k in theme.TYPE_COLOR}
flagged_n = sum(1 for j in new if j.flags)
with st.container(horizontal=True, vertical_alignment="center", gap="medium"):
    options = ["all"] + [k for k in theme.TYPE_COLOR if counts[k]]
    pick = st.pills("Show", options, default="all", key="catch_type", required=True, label_visibility="collapsed",
                    format_func=lambda k: f"All · {len(new)}" if k == "all" else f"{theme.TYPE_NAME[k]} · {counts[k]}")
    hide_flagged = st.toggle(f"Hide flagged · {flagged_n}", key="catch_hide_flagged",
                             help="Flagged jobs mention something that may rule you out (work permit, language, "
                                  "clearance, relocation or a salary below your floor). Nothing is hidden unless you switch this on.")
    review_only = st.toggle("Only location checks", key="catch_review",
                            help="Jobs where Fisherman wasn't sure the location fits you.")
    q = st.text_input("Search", placeholder="Search title or company", key="catch_q", label_visibility="collapsed",
                      width=260)

shown = [j for j in new
         if (not pick or pick == "all" or j.work_type == pick)
         and not (hide_flagged and j.flags)
         and not (review_only and not j.needs_review)
         and (not q or q.lower() in f"{j.title} {j.company}".lower())]

if not shown:
    with st.container(key="panel_quiet"):
        if new:
            st.html('<div class="fm-quiet">' + theme.icon_svg("fish", theme.TEAL, 56)
                    + '<h2 class="fm-h2">Nothing with these filters</h2>'
                      '<p class="fm-sub">Switch a filter off to see the rest of today\'s catch.</p></div>')
        else:
            st.html('<div class="fm-quiet">' + theme.icon_svg("fish", theme.TEAL, 56)
                    + '<h2 class="fm-h2">All caught up</h2><p class="fm-sub" style="max-width:460px">'
                    f"The lake is quiet for now. Fisherman casts again at {profile.run_hour_local:02d}:00, "
                    "or press Cast the line to check right away.</p></div>")
    st.page_link("views/basket.py", label="Open the Fish Basket", icon=":material/shopping_basket:")
    st.stop()

today = (utcnow() - timedelta(hours=24)).isoformat()


def card(j) -> None:
    posted = j.effective_date[:10]
    posted = f"Date unknown · first seen {posted}" if j.date_source == "first_seen" else f"Posted {posted}"
    level = ""
    if j.title_match and profile.title_groups:
        g = profile.title_groups
        tm = j.title_match.lower()
        level = ("One level below" if tm in {t.lower() for t in g.below}
                 else "One level up" if tm in {t.lower() for t in g.above} else "Your level")
    # the scope without "Remote · " (the colour badge says that), unless it only repeats the location line
    where = j.location_scope.split(" · ", 1)[-1] if j.location_scope else ""
    if where.lower() in (j.location_raw or "").lower():
        where = ""
    review = ""
    if j.needs_review:
        review = (f'<div class="fm-flags"><p><span class="pf">Check the water:</span> '
                  f'{theme.esc(j.match_reason or "Fisherman could not tell if the location fits you.")}</p></div>')
    body = (
        '<div class="fm-card"><div style="display:flex;gap:14px;align-items:flex-start">'
        f'<span class="fm-fish" style="color:{theme.TYPE_COLOR.get(j.work_type, "#5a6396")}">{theme.icon_svg("fish", theme.TYPE_COLOR.get(j.work_type, "#8b95c9"), 26)}</span>'
        f'<div style="flex:1;min-width:0"><h3>{theme.esc(j.title)}</h3>'
        f'<p class="co">{theme.esc(j.company or "Unknown company")} · {theme.esc(j.location_raw or "location not given")}</p></div>'
        + ('<span class="fm-new">NEW</span>' if j.first_seen >= today else "") + "</div>"
        f'<div class="badges">{theme.type_badge(j.work_type)}'
        + (theme.badge(where) if where else "")
        + (theme.badge(level) if level else "") + "</div>"
        + (f'<p class="why"><span class="pf">Why it bit:</span> {theme.esc(j.match_reason)}</p>'
           if j.match_reason and not j.needs_review else "")
        + theme.flags_html(j.flags, FLAG_LABELS) + review
        + f'<div class="meta"><span>{posted} · via {theme.esc(theme.source_name(j.source))}</span>'
          f'<b>{theme.esc(salary_text(j))}</b></div></div>')
    with st.container(key=f"card_{j.id}"):
        st.html(body)
        with st.container(horizontal=True, gap=None):
            st.button("Save", key=f"save_{j.id}", on_click=ui.set_status, args=(j.id, "saved"),
                      help="Put it in your Fish Basket")
            st.button("I applied", key=f"apply_{j.id}", on_click=ui.set_status, args=(j.id, "applied"))
            st.button("Release", key=f"rel_{j.id}", on_click=ui.set_status, args=(j.id, "hidden"),
                      help="Hide this job for good. Fisherman learns from what you release.")
            st.link_button("Open", j.url, icon=":material/open_in_new:", help="Open the job ad")


st.caption(f"{len(shown)} of {len(new)} new jobs" + (f" · {flagged_n} with a flag to check" if flagged_n else ""))
PER_ROW = 3
for i in range(0, len(shown), PER_ROW):
    cols = st.columns(PER_ROW, gap="large")
    for col, j in zip(cols, shown[i:i + PER_ROW]):
        with col:
            card(j)
