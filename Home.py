"""CB League: the app's entry point. It only sets up the sidebar: every page, in groups, so it's clear what's where.
The Home page itself is pages/0_Home_Page.py. Every page keeps its web address (/Standings, /Film_Room…)."""
import streamlit as st

from cbl.ui import page

P = st.Page
nav = st.navigation({
    "League": [P("pages/0_Home_Page.py", title="Home", default=True), P("pages/1_Standings.py", title="Standings"),
               P("pages/2_Series_Log.py", title="Series Log"), P("pages/6_Records.py", title="Records"),
               P("pages/8_Visualizations.py", title="Visualizations")],
    "Players & Matchups": [P("pages/3_Players.py", title="Players"), P("pages/4_Rivalries_&_Matchup_Previews.py", title="Rivalries & Matchup Previews"),
                           P("pages/5_Projections.py", title="Projections"), P("pages/13_Wrapped.py", title="Wrapped")],
    "Maps & Film": [P("pages/7_Maps_&_Modes.py", title="Maps & Modes"), P("pages/9_Film_Room.py", title="Film Room")],
    "More": [P("pages/10_Tournaments.py", title="Tournaments"), P("pages/11_Glossary.py", title="Glossary")],
    "Admin": [P("pages/12_Scorekeeper.py", title="Scorekeeper")],
}, expanded=True)
try:
    nav.run()
except page.Stop:            # the page ended early (cbl/ui/page.py)
    pass
