"""Film Room: the games themselves (the latest ones, how the reader works, and VOD/Breakdown for any map or series). The stats across
games are in Visualizations → Advanced. Both are drawn by cbl/views/film.py (cbl/ui/embed.py)."""
import streamlit as st

from cbl import data
from cbl.ui import embed, film_kit as K, page, styles as ui

TABS = {"overview": "Overview", "map": "VOD/Breakdown"}

page.start("Film Room")
if moved := {k: st.query_params[k] for k in ("scout", "h2h", "onmap") if k in st.query_params}:      # an older link to what is in Visualizations now
    st.switch_page("pages/8_Visualizations.py", query_params=moved)
if (to_ := next((m for m in data.vod_targets() if m["id"] == st.query_params.get("map")), None)) and st.session_state.get("season", data.default_season()) not in ("ALL", to_["title"]):
    st.session_state["season"] = st.session_state["_pick_season"] = to_["title"]      # a link to a map from another season
season = page.header("Film Room")


def tabs():
    if st.session_state.get("fr_tab") not in TABS:
        st.session_state.pop("fr_tab", None)
    return ui.tabs("fr_tab", list(TABS), TABS)


embed.show("film.py", season=season, key="fr_tab", tabs=tabs, film=True, maps_at="Maps & Modes in Visualizations",
           more=lambda: K.page_button("Advanced Stats in Visualizations →", "fr_to_adv", "pages/8_Visualizations.py", 26, view="advanced"))
