"""Fisherman - your personal job board.  Run with:  streamlit run app.py"""
import streamlit as st

st.set_page_config(page_title="Fisherman · Personal Job Board", page_icon="🎣", layout="wide")

pages = [
    st.Page("views/home.py", title="Home", icon="🏠", default=True),
    st.Page("views/setup.py", title="Setup wizard", icon="🧭"),
    st.Page("views/jobs.py", title="My jobs", icon="📋"),
    st.Page("views/tide_chart.py", title="Tide Chart", icon="🌊"),
    st.Page("views/xray.py", title="X-Ray searches", icon="🔎"),
    st.Page("views/watchlist.py", title="Company watchlist", icon="🏢"),
    st.Page("views/settings.py", title="Settings", icon="⚙️"),
]
st.navigation(pages).run()
