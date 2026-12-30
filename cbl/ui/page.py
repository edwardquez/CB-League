"""Page setup shared by every page: config, theme, title row with the season picker."""
from __future__ import annotations

import gc
import json
import threading
import time
from typing import NoReturn

import streamlit as st
import streamlit.components.v1 as components

from cbl import data
from cbl.config import ROOT
from cbl.ui import holiday, logo, styles as ui

ICON = str(ROOT / "assets" / "favicon.png")


def _grouped_menu() -> None:
    """The first person in after the app wakes up may come by a link straight to a page (a shared Wrapped slide, say). Until
    Home.py has run once, Streamlit doesn't know about its grouped sidebar and lists the pages/ folder instead, so that
    visit goes round again through Home.py, to the same page."""
    try:
        from streamlit.runtime.pages_manager import PagesManager
        if PagesManager.uses_pages_directory:
            PagesManager.uses_pages_directory = False
            again = True
        else:
            again = False
    except Exception:                                  # a later Streamlit without it: the plain list, once, as before
        again = False
    if again:
        st.rerun()


class Stop(BaseException):
    """Ends a page early (see stop)."""


def stop() -> NoReturn:
    """Ends the page here. Used instead of st.stop(), after which Streamlit skips its clean-up: the server keeps the value of a
    control that has gone from the screen while the browser forgets it, so when that control comes back it shows one choice, the
    page another, and the next click sends the wrong one. Home.py ends quietly on this, as after a page's last line."""
    raise Stop


@st.cache_resource(show_spinner=False)
def _sweeper() -> bool:
    """Frees memory every three minutes. (Streamlit would do it after every click, a tenth of a second each time: .streamlit/config.toml turns that off.)"""
    def run():
        while True:
            time.sleep(180); gc.collect()
    if not any(t.name == "cb-sweeper" for t in threading.enumerate()):      # (one's already going after an update: Home.py)
        threading.Thread(target=run, daemon=True, name="cb-sweeper").start()
    return True


def start(page_title: str) -> None:
    _grouped_menu()
    st.set_page_config(page_title=f"{page_title} · CB League", page_icon=ICON, layout="wide",
                       initial_sidebar_state="auto")
    ui.apply(); _sweeper()
    st.session_state.pop("_team_col", None)      # (film_kit.team_col)
    # practice data only ever shows on the two pages that enter games
    st.session_state["_on_scorekeeper"] = page_title in ("Scorekeeper", "Tournaments")
    with st.sidebar:
        ui.theme_switch()
        motion(page_title)


_MOTION = (ROOT / "cbl" / "ui" / "motion.js").read_text(encoding="utf-8")
_KEEP = (ROOT / "cbl" / "ui" / "keep.js").read_text(encoding="utf-8")
_LIVE = (ROOT / "cbl" / "ui" / "live.js").read_text(encoding="utf-8")
_OWN = {t: (f"cb-{f}", (ROOT / "cbl" / "ui" / f"{f}.js").read_text(encoding="utf-8")) for t, f in (("Home", "home"), ("Players", "players"), ("Glossary", "glossary"))}      # a page's own


def motion(title: str = "") -> None:
    """Puts cbl/ui/motion.js into the page once: figures play when scrolled into view and again when a filter changes
    them; and cbl/ui/logo.js, Oreo at the top of the menu; and cbl/ui/live.js, the figures you can play with; cbl/ui/keep.js, which keeps the styling on while a page changes;
    and, in the holidays, cbl/ui/holiday.js, the lights and snow; and what one page has of its own (_OWN): Home's live figures, the Players page's picks, the Glossary's search. Streamlit doesn't run scripts placed in page text, so a zero-height component adds it to the page instead."""
    season = holiday.on()
    with st.container(key="cb_motion"):
        if season:
            st.markdown(holiday.style(ui.is_dark()), unsafe_allow_html=True)
        add = "".join(f"if(!P.getElementById('{i}')){{s=P.createElement('script');s.id='{i}';s.textContent={json.dumps(js).replace('</', chr(60) + chr(92) + '/')};P.head.appendChild(s);}}"
                      for i, js in (("cb-keep", _KEEP), ("cb-logo", logo.JS), ("cb-motion", _MOTION), ("cb-live", _LIVE)) + ((("cb-holiday", holiday.JS),) if season else ()) + ((_OWN[title],) if title in _OWN else ()))
        components.html(f"<script>(function(){{var P=window.parent.document,s;{add}}})();</script>", height=0)


def header(title: str, allow_all: bool = True, key: str = "season", show_picker: bool = True) -> str:
    """Eyebrow + big title on the left, season picker on the right. The choice is shared across pages."""
    opts = data.season_options(allow_all)
    values = [v for v, _ in opts]
    cur = st.session_state.get("season") or data.default_season()
    if cur not in values:
        cur = data.default_season() if data.default_season() in values else values[0]
    with st.container(key="cb_head"):
        left, right = st.columns([3, 1], vertical_alignment="bottom")
        if show_picker and st.session_state.get(f"_pick_{key}") in values:       # (what the picker below says: the title comes first, so a page never opens with only its picker)
            cur = st.session_state[f"_pick_{key}"]
        with left:
            ui.html(ui.eyebrow(data.season_label(cur)) + ui.h1(title))
        with right:
            if show_picker:
                st.session_state["season"] = cur = st.selectbox("Season", values, index=values.index(cur), format_func=dict(opts).get, key=f"_pick_{key}")
    st.write("")
    return cur


def title_id(season: str) -> str | None:
    return None if season == "ALL" else season


def keep_to(key: str, options: list) -> None:
    """Before a picker. Its pick is still there when you come back from another tab or page (Streamlit forgets a control that isn't on
    screen), and a pick that isn't one of the options any more goes back to the first. It's set, not dropped: dropped, the page would use
    the first one while the browser went on showing the old pick."""
    S, memo = st.session_state, f"_pick_of_{key}"
    if key not in S and S.get(memo) in options:
        S[key] = S[memo]
    if options and key in S and S[key] not in options:
        S[key] = options[0]
    if key in S:
        S[memo] = S[key]


def forget(key: str) -> None:
    """A picker back to its first option, as if it had never been touched."""
    st.session_state.pop(key, None); st.session_state.pop(f"_pick_of_{key}", None)
