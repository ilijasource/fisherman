"""Fisherman - your personal job board.  Run with:  streamlit run app.py"""
import streamlit as st

from fisherman import theme, ui

st.set_page_config(page_title="Fisherman · Personal Job Board", page_icon="🎣", layout="wide")

pages = [st.Page(file, title=f"{name} · {sub}", default=(key == "lake"))
         for key, file, name, sub, _icon in theme.PAGES]
page = st.navigation(pages, position="hidden")

ui.begin_run()
theme.inject_css()
profile, state, jobs = ui.profile(), ui.state(), ui.jobs()

if profile.configured:
    tagline = (f'Your personal job board · fishing for <span style="color:#ffd86b">{theme.esc(profile.selected_titles[0] if profile.selected_titles else profile.seed_title)}</span>'
               f' roles from <span style="color:#7fe3dc">{theme.esc(profile.location.country_name)}</span>')
else:
    tagline = "Your personal job board · start with Bait &amp; Line to set up your search"
last = state.get("last_run")
last_cast = ""
if last:
    checked = (state.get("last_stats") or {}).get("collected", 0)
    last_cast = f"Last cast: {last[:16].replace('T', ' ')} UTC · {checked} jobs checked"

current = next((f for _k, f, n, s, _i in theme.PAGES if page.title == f"{n} · {s}"), "")
if theme.hero(current, tagline_html=tagline, last_cast=last_cast, tall=current == "views/home.py"):
    ui.cast_now()
theme.pier(current, new_count=sum(1 for j in jobs.values() if j.status == "new"))
ui.show_toast()
page.run()
