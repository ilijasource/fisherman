"""Fisherman's look: a moonlit lake in pixel art.

Everything visual that Streamlit's own theme (.streamlit/config.toml) can't do lives here:
the animated scene at the top of each page, the pier with the page signs, pixel borders,
job cards, badges and the small bar charts on The Lake. Pages only call these helpers;
their data logic stays in the views.
"""
from __future__ import annotations

import html
from functools import lru_cache
from urllib.parse import quote

import streamlit as st

from . import scene as sc

# ------------------------------------------------------------------ palette
NIGHT = "#0b1026"
PANEL = "#141b3d"
EDGE = "#2c3a7a"
MOON = "#ffd86b"
TEAL = "#3fd0c9"
LAV = "#b3a6ff"
CORAL = "#ff8b99"
FLAG = "#ffa94d"
LEAF = "#8be36b"
MUTED = "#aab4e2"
TYPE_COLOR = {"remote": "#26b0aa", "hybrid": "#8f7cf5", "onsite": "#dc7a30", "unknown": "#5a6396"}
TYPE_NAME = {"remote": "Remote", "hybrid": "Hybrid", "onsite": "On-site", "unknown": "Unclear"}

# ------------------------------------------------------------------ pages (fishing name + plain subtitle)
# key, file, fishing name, plain subtitle, pixel icon
PAGES = [
    ("lake", "views/home.py", "The Lake", "Dashboard", "lake"),
    ("catch", "views/jobs.py", "Today's Catch", "New jobs", "fish"),
    ("basket", "views/basket.py", "Fish Basket", "My applications", "basket"),
    ("tide", "views/tide_chart.py", "Tide Chart", "Search analytics", "tide"),
    ("bait", "views/setup.py", "Bait & Line", "Search setup", "bait"),
    ("sonar", "views/xray.py", "Sonar", "X-Ray searches", "sonar"),
    ("spots", "views/watchlist.py", "Fishing Spots", "Company watchlist", "spots"),
    ("tackle", "views/settings.py", "Tackle Box", "Settings", "tackle"),
]
PAGE_BY_FILE = {p[1]: p for p in PAGES}


def esc(text) -> str:
    return html.escape(str(text or ""), quote=True)


# ------------------------------------------------------------------ pixel icons
def icon_svg(name: str, color: str = MOON, size: int = 18) -> str:
    """A pixel icon as an <img> (st.html strips inline <svg>, data-URI images are kept)."""
    return f'<img src="{_icon_url(name, color)}" width="{size}" height="{size}" alt="" style="image-rendering:pixelated">'


def _icon_url(name: str, color: str) -> str:
    svg = sc.icon(sc.ICONS[name], color=color, size=18).replace('aria-hidden="true"', 'xmlns="http://www.w3.org/2000/svg"')
    return "data:image/svg+xml," + quote(svg)


# ------------------------------------------------------------------ global CSS
PIXEL_EDGE = (f"-4px 0 0 0 {EDGE},4px 0 0 0 {EDGE},0 -4px 0 0 {EDGE},0 4px 0 0 {EDGE},0 10px 0 0 #070b1c")
BTN_EDGE = ("inset -3px -3px 0 0 rgba(0,0,0,.28),inset 3px 3px 0 0 rgba(255,255,255,.35),"
            "-3px 0 0 0 #060a1a,3px 0 0 0 #060a1a,0 -3px 0 0 #060a1a,0 3px 0 0 #060a1a")

BASE_CSS = f"""
:root{{--px:PressStart2P,monospace;--pf:'Pixelify Sans',Nunito,sans-serif}}
.stApp{{background:{NIGHT}}}
header[data-testid="stHeader"]{{background:transparent;height:2.5rem}}
[data-testid="stMainBlockContainer"]{{max-width:1300px;padding:0 2.5rem 4rem}}
section.stMain{{overflow-x:hidden}}
h1,h2,h3,h4{{font-family:var(--pf)!important;font-weight:600!important;letter-spacing:0}}
h1{{font-family:var(--px)!important;font-weight:400!important;font-size:22px!important;color:{MOON}!important;line-height:1.4!important}}
h2{{font-size:24px!important}} h3{{font-size:20px!important}}
a{{text-decoration:none}}
.px{{font-family:var(--px);letter-spacing:0}}
.pf{{font-family:var(--pf)}}
.muted{{color:{MUTED}}}


/* buttons */
[data-testid^="stBaseLinkButton-"]{{font-family:var(--pf)!important;border:0!important;box-shadow:{BTN_EDGE};margin:3px;
  background:#222c5e!important;color:#eef1ff!important;min-height:40px}}
[data-testid^="stBaseLinkButton-"] p{{font-family:var(--pf)!important;font-size:16px;font-weight:600}}
[data-testid^="stBaseLinkButton-"]:hover{{filter:brightness(1.15);color:#fff!important}}
[data-testid^="stBaseButton-"]{{font-family:var(--pf)!important;font-weight:600;border:0!important;
  box-shadow:{BTN_EDGE};margin:3px;min-height:40px;transition:transform .1s steps(2)}}
[data-testid^="stBaseButton-"] p{{font-family:var(--pf)!important;font-size:16px;font-weight:600}}
[data-testid^="stBaseButton-"]:hover{{filter:brightness(1.1);transform:translateY(-1px)}}
[data-testid^="stBaseButton-"]:active{{transform:translateY(2px)}}
[data-testid^="stBaseButton-"]:focus-visible{{outline:3px dashed {MOON};outline-offset:5px}}
[data-testid^="stBaseButton-"]:disabled{{filter:grayscale(1) brightness(.6);transform:none}}
[data-testid^="stBaseButton-primary"]{{background:{MOON}!important;color:{NIGHT}!important}}
[data-testid^="stBaseButton-secondary"]{{background:#222c5e!important;color:#eef1ff!important}}
[data-testid="stBaseButton-tertiary"]{{box-shadow:none}}
[class*="st-key-save_"] button,[class*="st-key-btn_teal"] button{{background:{TEAL}!important;color:{NIGHT}!important}}
[class*="st-key-apply_"] button,[class*="st-key-btn_lav"] button{{background:{LAV}!important;color:{NIGHT}!important}}
[class*="st-key-btn_coral"] button{{background:{CORAL}!important;color:{NIGHT}!important}}

/* inputs, tabs, metrics, expanders */
[data-baseweb="tab"] p{{font-family:var(--pf);font-size:17px}}
[data-testid="stMetric"]{{background:{PANEL};box-shadow:{PIXEL_EDGE};padding:16px 18px;margin:4px 4px 14px}}
[data-testid="stMetricLabel"] p{{font-family:var(--pf);font-size:15px;color:#cdd4fb}}
[data-testid="stMetricValue"]{{font-family:var(--px);font-size:22px!important;color:{MOON};padding-top:6px}}
[data-testid="stExpander"] details{{border-color:{EDGE}}}
[data-testid="stExpander"] summary p{{font-family:var(--pf);font-size:16px}}
[data-testid="stWidgetLabel"] p{{font-family:var(--pf);font-size:15px;color:#cdd4fb}}
[data-testid="stCaptionContainer"]{{color:{MUTED}}}
[data-testid="stAlert"]{{border-radius:0}}
[data-testid="stCheckbox"] [data-testid="stWidgetLabel"] p,[data-testid="stCheckbox"] p{{font-family:Nunito,sans-serif;font-size:15px;color:#eef1ff}}
[data-testid="stPopoverButton"] p{{font-size:14px}}
hr{{border-color:{EDGE}!important}}

/* keyed containers named panel_* / card_* are pixel panels */
[class*="st-key-panel_"],[class*="st-key-card_"]{{background:{PANEL};box-shadow:{PIXEL_EDGE};padding:18px 20px!important;
  margin:6px 6px 16px;border:0!important;transition:transform .15s steps(2)}}
[class*="st-key-card_"]:hover{{transform:translateY(-3px)}}
[class*="st-key-col_"]{{background:#10163a;padding:14px 10px 16px!important;min-height:200px}}
[class*="st-key-kcard_"]{{background:{PANEL};box-shadow:{PIXEL_EDGE};padding:12px 12px 8px!important;margin:4px 4px 10px;gap:.4rem}}
[class*="st-key-kcard_"] [data-testid^="stBaseButton-"]{{min-height:32px;padding:0 8px;margin:2px}}
[class*="st-key-kcard_"] [data-testid^="stBaseButton-"] p{{font-size:14px}}
[class*="st-key-card_"] [data-testid^="stBaseButton-"],[class*="st-key-card_"] [data-testid^="stBaseLinkButton-"]{{min-height:36px;padding:0 10px;margin:3px}}
[class*="st-key-card_"] [data-testid^="stBaseButton-"] p,[class*="st-key-card_"] [data-testid^="stBaseLinkButton-"] p{{font-size:14px}}

/* hero: the scene spans the whole window */
.st-key-hero{{position:relative;width:100vw!important;max-width:100vw!important;margin-left:calc(50% - 50vw);overflow:hidden;background:#0a0f2c;gap:0}}
.st-key-hero > .stElementContainer:first-child{{position:absolute;inset:0;z-index:0;margin:0}}
.st-key-hero_row{{position:relative;z-index:1;max-width:1300px;margin:0 auto;padding:22px 2.5rem 0}}
.fm-scene{{position:absolute;inset:0;height:auto!important}}
.fm-scene img{{position:absolute;inset:0;width:100%;height:100%;display:block;object-fit:cover;image-rendering:pixelated}}
.fm-brand{{font-family:var(--px);font-size:26px;color:{MOON};text-shadow:3px 3px 0 {NIGHT},-1px -1px 0 {NIGHT}}}
.fm-tag{{margin:10px 0 0;font-size:15px;font-weight:700;color:#e3e8ff;text-shadow:2px 2px 0 {NIGHT}}}
.fm-lastcast{{display:inline-block;background:rgba(10,15,44,.8);color:#dfe4ff;font-size:13px;font-weight:800;
  padding:8px 10px;box-shadow:inset 0 0 0 2px #34418a}}
.st-key-cast button{{background:{MOON}!important;color:{NIGHT}!important;min-height:48px}}
.st-key-cast button p{{font-size:18px}}

/* pier with the page signs */
.st-key-pier{{width:100vw!important;max-width:100vw!important;margin-left:calc(50% - 50vw);background-color:#5b3a29;
  background-image:repeating-linear-gradient(90deg,#664130 0 58px,#4a2d20 58px 60px);
  border-top:4px solid #8a5a3c;border-bottom:6px solid #33200f;padding:8px 16px;margin-bottom:28px}}
[class*="st-key-nav_"] a{{font-family:var(--pf);color:#ffe9c7!important;padding:8px 10px;min-height:52px;
  display:flex;align-items:center;gap:8px;border-radius:0;background:transparent}}
[class*="st-key-nav_"] a:hover{{background:rgba(0,0,0,.28)}}
[class*="st-key-nav_"] a p{{font-family:var(--pf);font-size:16px;color:#ffe9c7;line-height:1.15;margin:0}}
[class*="st-key-nav_"] a p::after{{display:block;font-family:Nunito,sans-serif;font-size:12px;font-weight:600;color:#f0d3ad}}
[class*="st-key-nav_"] a::before{{content:"";width:18px;height:18px;flex:none;background-repeat:no-repeat;background-size:18px 18px}}
[class*="st-key-nav_"] a code{{font-family:var(--px);font-size:10px;background:{MOON};color:{NIGHT};padding:3px 4px;margin-left:4px}}
[class*="st-key-nav_"][class*="_on"] a{{background:{MOON};box-shadow:-3px 0 0 0 #2a1a12,3px 0 0 0 #2a1a12,0 -3px 0 0 #2a1a12,0 3px 0 0 #2a1a12}}
[class*="st-key-nav_"][class*="_on"] a p{{color:#2a1a12}}
[class*="st-key-nav_"][class*="_on"] a p::after{{color:#5a3a20}}
[class*="st-key-nav_"][class*="_on"] a code{{background:{NIGHT};color:{MOON}}}
[class*="st-key-nav_"] a:focus-visible{{outline:3px dashed {MOON};outline-offset:3px}}

/* little building blocks rendered with st.html */
.fm-h1{{font-family:var(--px);font-size:22px;color:{MOON};margin:0 0 10px;font-weight:400}}
.fm-sub{{margin:0;font-size:16px;color:{MUTED}}}
.badge{{display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:800;padding:4px 8px;line-height:1.2}}
.b-out{{background:#1d2652;color:#dfe4ff;box-shadow:inset 0 0 0 2px #34418a}}
.fm-tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:28px;margin:6px 6px 22px}}
.fm-tile{{background:{PANEL};box-shadow:{PIXEL_EDGE};padding:20px;display:flex;flex-direction:column;gap:10px}}
.fm-tile .lbl{{font-family:var(--pf);font-size:15px;color:#cdd4fb}}
.fm-tile .val{{font-family:var(--px);font-size:30px}}
.fm-tile .note{{font-size:14px;color:{MUTED}}}
.fm-h2{{font-family:var(--pf);font-size:22px;font-weight:600;margin:0;color:#eef1ff}}
.fm-h2sub{{margin:4px 0 14px;font-size:14px;color:{MUTED}}}
.fm-bars{{display:flex;flex-direction:column;gap:10px}}
.fm-barrow{{display:grid;grid-template-columns:minmax(120px,max-content) minmax(80px,1fr) 32px;gap:12px;align-items:center;font-size:14px}}
.fm-barrow b{{font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.fm-track{{height:14px}}
.fm-fill{{height:14px;box-shadow:inset 0 3px 0 0 rgba(255,255,255,.3)}}
.fm-cols{{position:relative;height:190px;display:flex;align-items:flex-end;gap:8px;padding-top:22px;border-bottom:2px solid #3a4796}}
.fm-col{{flex:1;min-width:0;height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;gap:4px}}
.fm-col span{{font-family:var(--px);font-size:10px;color:#eef1ff}}
.fm-col div{{width:100%;max-width:34px;box-shadow:inset 0 3px 0 0 rgba(255,255,255,.35)}}
.fm-collabels{{display:flex;gap:8px;margin-top:6px}}
.fm-collabels span{{flex:1;min-width:0;text-align:center;font-size:12px;color:{MUTED};white-space:nowrap}}
.fm-note{{margin:14px 0 0;padding:12px 14px;background:#10163a;font-size:14px;line-height:1.45;color:#dfe4ff}}
.fm-legend{{display:flex;flex-wrap:wrap;gap:18px;font-size:14px;margin-top:10px}}
.fm-legend i{{display:inline-block;width:12px;height:12px;margin-right:8px;vertical-align:-1px}}
.fm-flags{{background:#3a2414;padding:10px 12px;display:flex;flex-direction:column;gap:6px;box-shadow:inset 4px 0 0 0 {FLAG};margin-top:4px}}
.fm-flags .pf{{font-size:15px;color:{FLAG}}}
.fm-flags p{{margin:0;font-size:14px;color:#ffd0a1;line-height:1.4}}
.fm-flags strong{{color:#ffe2c4}}
.fm-card h3{{margin:0!important;font-family:Nunito,sans-serif!important;font-size:19px!important;font-weight:800!important;line-height:1.25;color:#eef1ff;padding:0!important}}
.fm-card .co{{margin:3px 0 0;font-size:15px;color:{MUTED}}}
.fm-card .why{{margin:10px 0 0;font-size:14px;color:#d3d9fa;line-height:1.45}}
.fm-card .why .pf{{color:#7fe3dc;font-size:15px}}
.fm-card .meta{{display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px;font-size:13px;color:{MUTED};margin-top:10px}}
.fm-card .meta b{{color:#dfe4ff}}
.fm-card .badges{{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}}
.fm-fish{{flex:none;width:40px;height:40px;display:flex;align-items:center;justify-content:center;background:#0d1330}}
.fm-new{{font-family:var(--px);background:{MOON};color:{NIGHT};font-size:9px;padding:6px 7px;animation:pulse 1.6s steps(2) infinite}}
@keyframes pulse{{0%,100%{{transform:scale(1)}}50%{{transform:scale(1.12)}}}}
.fm-kcard h4{{margin:0!important;padding:0!important;font-family:Nunito,sans-serif!important;font-size:15px!important;font-weight:800!important;line-height:1.3;color:#eef1ff}}
.fm-kcard .co{{margin:2px 0 6px;font-size:13px;color:{MUTED}}}
.fm-kcard .note{{margin:6px 0 0;font-size:13px;color:#ffe7a0;background:#232a55;padding:6px 8px}}
.fm-colhead{{display:flex;justify-content:space-between;align-items:baseline;gap:8px;padding:4px 4px 6px}}
.fm-colhead h2{{margin:0!important;padding:0!important;font-size:19px!important}}
.fm-colhead .n{{font-family:var(--px);font-size:12px;color:#eef1ff}}
.fm-empty{{margin:0;padding:18px 8px;text-align:center;font-size:14px;color:{MUTED};box-shadow:inset 0 0 0 2px #2a3468}}
.fm-quiet{{display:flex;flex-direction:column;align-items:center;gap:14px;text-align:center;padding:40px 24px}}
"""


@lru_cache(maxsize=1)
def _nav_css() -> str:
    out = []
    for key, _f, _t, sub, ic in PAGES:
        out.append(f'.st-key-nav_{key} a p::after,.st-key-nav_{key}_on a p::after{{content:"{sub}"}}')
        out.append(f'.st-key-nav_{key} a::before{{background-image:url("{_icon_url(ic, "#ffe9c7")}")}}')
        out.append(f'.st-key-nav_{key}_on a::before{{background-image:url("{_icon_url(ic, "#2a1a12")}")}}')
    return "\n".join(out)


def inject_css() -> None:
    st.html("<style>" + BASE_CSS + _nav_css() + sc.SCENE_CSS + "</style>")


# ------------------------------------------------------------------ hero + pier
def hero(current_file: str, *, tagline_html: str, last_cast: str, tall: bool) -> bool:
    """Scene with the brand, a short line about the search, and the Cast button. Returns True when cast."""
    height = 290 if tall else 210
    # static/scene.svg animates itself (CSS inside the file) and the browser caches it between pages
    focus = "50% 100%" if tall else "50% 55%"
    with st.container(key="hero", gap=None):
        st.html(f'<div class="fm-scene" style="height:{height}px"><img src="app/static/scene.svg" '
                f'style="object-position:{focus}" alt="Pixel-art night scene: a fisherman in a rowboat on a moonlit lake">'
                f'</div><style>.st-key-hero{{height:{height}px!important;flex:none!important}}</style>')
        with st.container(key="hero_row", horizontal=True, horizontal_alignment="distribute", vertical_alignment="top"):
            st.html(f'<div class="fm-brand">FISHERMAN</div><p class="fm-tag">{tagline_html}</p>', width="content")
            with st.container(horizontal=True, width="content", vertical_alignment="center", gap="medium"):
                if last_cast:
                    st.html(f'<span class="fm-lastcast">{esc(last_cast)}</span>', width="content")
                return st.button("Cast the line", key="cast", icon=":material/phishing:",
                                 help="Run today's search now (takes 1-3 minutes). No email is sent.")


def pier(current_file: str, new_count: int = 0) -> None:
    with st.container(key="pier", horizontal=True, horizontal_alignment="center", gap=None):
        for key, file, name, sub, _ic in PAGES:
            on = file == current_file
            label = name.replace("&", "\\&")
            if key == "catch" and new_count:
                label += f" `{new_count}`"
            with st.container(key=f"nav_{key}{'_on' if on else ''}", width="content"):
                st.page_link(file, label=label, help=sub)


# ------------------------------------------------------------------ page bits
def page_header(title: str, subtitle: str = "") -> None:
    st.html(f'<h1 class="fm-h1">{esc(title)}</h1>' + (f'<p class="fm-sub">{esc(subtitle)}</p>' if subtitle else ""))


def section(title: str, subtitle: str = "") -> None:
    st.html(f'<h2 class="fm-h2">{esc(title)}</h2>' + (f'<p class="fm-h2sub">{subtitle}</p>' if subtitle else ""))


def tiles(items: list[tuple[str, object, str, str]]) -> None:
    """Big number tiles: (label, value, note, colour)."""
    body = "".join(f'<div class="fm-tile"><span class="lbl">{esc(l)}</span><span class="val" style="color:{c}">{esc(v)}</span>'
                   f'<span class="note">{esc(n)}</span></div>' for l, v, n, c in items)
    st.html(f'<div class="fm-tiles">{body}</div>')


def badge(text: str, bg: str | None = None, fg: str = NIGHT) -> str:
    if bg is None:
        return f'<span class="badge b-out">{esc(text)}</span>'
    return f'<span class="badge" style="background:{bg};color:{fg}">{esc(text)}</span>'


def bar_rows(rows: list[tuple[str, int, str]], color: str = "#26b0aa", total: int | None = None) -> str:
    """Horizontal bars: (name, value, tooltip). Width is relative to the biggest value (or total)."""
    top = total or max([v for _, v, _ in rows] + [1])
    out = []
    for name, v, tip in rows:
        w = 0 if not top else max(2 if v else 0, round(v / top * 100))
        out.append(f'<div class="fm-barrow" title="{esc(tip)}"><b>{esc(name)}</b>'
                   f'<div class="fm-track"><div class="fm-fill" style="width:{w}%;background:{color}"></div></div>'
                   f'<span style="text-align:right;font-weight:700">{v}</span></div>')
    return '<div class="fm-bars">' + "".join(out) + "</div>"


def column_chart(days: list[tuple[str, int, str]], highlight_last: bool = True) -> str:
    """Pixel column chart: (label, value, tooltip). The last column is drawn in moon yellow."""
    top = max([v for _, v, _ in days] + [1])
    cols, labels = [], []
    for i, (label, v, tip) in enumerate(days):
        color = MOON if highlight_last and i == len(days) - 1 else "#26b0aa"
        h = round(v / top * 150) if v else 0
        cols.append(f'<div class="fm-col" title="{esc(tip)}">{f"<span>{v}</span>" if v else ""}'
                    f'<div style="height:{h}px;background:{color}"></div></div>')
        labels.append(f"<span>{esc(label)}</span>")
    grid = "".join(f'<div style="position:absolute;left:0;right:0;bottom:{b}px;border-top:1px dashed #26306a"></div>'
                   for b in (50, 100, 150))
    return (f'<div class="fm-cols">{grid}{"".join(cols)}</div><div class="fm-collabels">{"".join(labels)}</div>')


@lru_cache(maxsize=1)
def _source_labels() -> dict:
    from .collectors.ats import POLLERS
    from .setup import strategy
    reg = strategy.registry()
    out = {b["id"].replace("-", "_"): b["name"].split(" (")[0] for b in reg["builtin"] + reg["niche"]}
    out.update({k: f"{k.title()} · spot" for k in POLLERS})
    out.update(serper_discovery="Google X-Ray", ats_watchlist="Fishing Spots", hn_whoishiring="Hacker News")
    return out


def source_name(source: str) -> str:
    """Short, readable name of a job source ('Himalayas', 'Lever · spot')."""
    return _source_labels().get(source.replace("-", "_"), source)


def type_badge(work_type: str) -> str:
    return badge(TYPE_NAME.get(work_type, work_type), TYPE_COLOR.get(work_type, "#5a6396"),
                 NIGHT if work_type != "unknown" else "#eef1ff")


def flags_html(flags, labels: dict) -> str:
    if not flags:
        return ""
    rows = "".join(f"<p><strong>{esc(labels.get(f.kind, f.kind))}:</strong> {esc(f.text)}</p>" for f in flags)
    return f'<div class="fm-flags"><span class="pf">Check the bait</span>{rows}</div>'
