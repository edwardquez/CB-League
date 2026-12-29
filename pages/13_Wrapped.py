"""Wrapped: each player's season as a story, slide by slide, with their own clips and a soundtrack.

A link to one slide is this page's address plus ?season=BO7&player=Arath&slide=Numbers."""
import streamlit as st

from cbl import data, wrapped
from cbl.ui import page, styles as ui

page.start("Wrapped")
names = {k: v.get("name", k) for k, v in data.titles().items()}
titles = wrapped.titles()
qp = st.query_params.get("player")
if st.query_params.get("season") in titles and "wr_title" not in st.session_state:
    st.session_state["wr_title"] = st.query_params["season"]

ui.html("<style>@media (max-width: 640px) { .st-key-wr_head [data-testid='stHorizontalBlock'] { flex-flow: row wrap !important; }"
        " .st-key-wr_head [data-testid='stColumn'] { flex: 1 1 0 !important; min-width: 0 !important; width: auto !important; }"
        " .st-key-wr_head [data-testid='stColumn']:first-child { flex: 1 0 100% !important; order: -1; } }"
        # a tablet: the name takes its own line, so the pickers under it have room for their words
        " @media (min-width: 641px) and (max-width: 1000px) { .st-key-wr_head [data-testid='stHorizontalBlock'] { flex-wrap: wrap !important; row-gap: 20px !important; }"
        " .st-key-wr_head [data-testid='stColumn'] { flex: 1 1 200px !important; min-width: 200px !important; }"
        " .st-key-wr_head [data-testid='stColumn']:first-child { flex: 1 1 100% !important; } }"
        # the slides' frame is see-through: as tall as the window allows, and from edge to edge on a phone (--more: the last slide's extra line)
        " .st-key-wr_stage iframe { display: block; width: 100% !important; border: 0; background: transparent; color-scheme: normal; margin-top: -16px;"
        " height: calc(clamp(560px, calc(100dvh - 190px), 896px) + 36px + var(--more, 0px)) !important; }"
        # the see-through strip along the top of the app lets taps through to the slide under it; its own button still works
        " [data-testid='stHeader'], [data-testid='stToolbar'] { pointer-events: none; } [data-testid='stHeader'] button { pointer-events: auto; }"
        " @media (max-width: 640px) { .st-key-wr_stage { width: calc(100% + 32px) !important; max-width: none !important; margin: 0 -16px; }"
        " .st-key-wr_stage iframe { margin-top: 0; height: calc(min(calc(100vw * 2.1642 + 52px), max(560px, calc(100dvh - 8px))) + var(--more, 0px)) !important; } }"
        " @media (max-width: 640px) { .stApp:has(iframe.wr-down) [data-testid='stHeader'] { opacity: 0; visibility: hidden; transition: opacity .2s, visibility .2s; } }"
        " .st-key-wr_note { display: none !important; }"
        " .st-key-wr_stage iframe.wr-solo { position: fixed !important; inset: 0 !important; margin: 0 !important; width: 100vw !important; height: 100dvh !important;"
        " z-index: 2147483000 !important; }"
        " html.wr-lock, html.wr-lock body, html.wr-lock [data-testid='stMain'] { overflow: hidden !important; }"
        " html.wr-lock [data-testid='stMain'] { z-index: 2147483000 !important; } html.wr-lock [data-testid='stHeader'],"
        " html.wr-lock [data-testid='stSidebar'] { visibility: hidden !important; }</style>")

c0, c1, c2 = st.container(key="wr_head").columns([2, 1, 1], vertical_alignment="bottom")
with c2:
    title = st.selectbox("Season", titles, format_func=lambda t: names.get(t, t), key="wr_title")
everyone = wrapped.players(title)
if qp in everyone and "wr_player" not in st.session_state:
    st.session_state["wr_player"] = qp
if st.session_state.get("wr_player") not in everyone:
    st.session_state["wr_player"] = everyone[0]
with c1:
    who = st.selectbox("Player", everyone, key="wr_player")


def go_to(name: str) -> None:
    st.session_state["wr_player"] = name


with c0:
    ui.html(ui.eyebrow(f"Wrapped · {names.get(title, title)}") + ui.h1(who))
st.write("")

try:
    online = st.secrets["wrapped"]["media_url"]
except Exception:
    online = None
media = wrapped.media_url(online, title)
if media is None:
    ui.splash("The Clips Aren’t Here Yet", "Wrapped plays its clips and music from the static/wrapped folder. Unzip the clip files into the app’s folder, then reload this page.", "Oreo sat on them")
    page.stop()

with st.container(key="wr_note"):              # out of sight: the picture behind the page, who the slides should show, and how they ask for somebody else
    # behind the whole page: the player's best map, far out of focus, in the page's own colours and under its own texture
    shade = "dark" if ui.is_dark() else "light"
    here = f"{shade}_{wrapped.best_map(title, who)}"
    ui.html(f"<style>@keyframes wr_{here} {{ from {{ opacity: 0; }} }}"        # fades in again whenever the map or the theme changes
            " [data-testid='stAppViewContainer']::before { content: ''; position: fixed; inset: 0; z-index: -1; pointer-events: none;"
            f" animation: wr_{here} .9s ease-out; background: url('{media}maps/page_{here}.webp') 50% 45% / cover no-repeat;"
            f" {'mix-blend-mode: screen; opacity: .42;' if ui.is_dark() else 'mix-blend-mode: multiply; opacity: .5;'}"
            " -webkit-mask: linear-gradient(transparent 4%, #000 42%); mask: linear-gradient(transparent 4%, #000 42%); }</style>")
    ui.html(wrapped.now(title, who, st.query_params.get("slide", ""), ui.is_dark()))
    for name in everyone:
        st.button(f"Watch {name}’s Wrapped", key=f"wr_to_{name.lower()}", on_click=go_to, args=(name,))

with st.container(key="wr_stage"):
    html = wrapped.page(title, media)
    if hasattr(st, "iframe"):
        st.iframe(html, height=896)
    else:                                     # older Streamlit
        import streamlit.components.v1 as components
        components.html(html, height=896)
