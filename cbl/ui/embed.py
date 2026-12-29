"""One page inside another. Figures that several pages show are drawn by one file: cbl/views/film.py (everything from the match VODs)
is run by the Film Room, by Visualizations → Advanced and by Tournaments; cbl/views/traditional.py (everything from the scoreboards) by
Visualizations; and pages/7_Maps_&_Modes.py both by itself and inside Visualizations. Nothing is copied, so a change to one is a
change to all of them.

EMBED tells the file which season, which tab and which wording to use. Maps & Modes, opened from the sidebar, has none, and sets
itself up as a page."""
from __future__ import annotations

from functools import lru_cache
from types import SimpleNamespace

import streamlit as st

from cbl.config import ROOT
from cbl.ui import styles as ui


@lru_cache(maxsize=16)
def _code(path: str, stamp: int):
    with open(path, encoding="utf-8") as f:
        return compile(f.read(), path, "exec")


class Done(Exception):
    """Raised by a shown page that has drawn the one thing it was asked for, so the page around it carries on."""


def show(file: str, **how) -> None:
    """Runs cbl/views/<file> (or pages/<file>) here. how: season, tab (the tab to show) or tabs (called where the page would draw its own tab row; returns
    the picked tab), and whatever else that page reads from EMBED."""
    path = next(p for p in (ROOT / "cbl" / "views" / file, ROOT / "pages" / file) if p.exists())
    try:
        exec(_code(str(path), path.stat().st_mtime_ns), {"__name__": f"cbl_view_{path.stem.split('_')[0]}", "__file__": str(path), "EMBED": SimpleNamespace(**how)})
    except Done:
        pass


def kept_tabs(key: str, labels: dict) -> str:
    """ui.tabs that is still on the same tab when you come back from another page (Streamlit forgets a control that isn't on screen)."""
    memo = f"_kept_{key}"
    if key not in st.session_state and st.session_state.get(memo) in labels:
        st.session_state[key] = st.session_state[memo]
    st.session_state[memo] = ui.tabs(key, list(labels), labels)
    return st.session_state[memo]
