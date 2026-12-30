"""CB League: the app's entry point. It only sets up the sidebar: every page, in groups, so it's clear what's where.
The Home page itself is pages/0_Home_Page.py. Every page keeps its web address (/Standings, /Film_Room…)."""
import os
import sys
import threading
from pathlib import Path

import streamlit as st


def _files(d: Path):
    """Every file of the app's own code and settings under d, with when it was last changed."""
    for f in os.scandir(d):
        if f.is_dir():
            if f.name != "__pycache__":
                yield from _files(f)
        else:
            x = f.stat()
            yield f.path, x.st_mtime_ns, x.st_size


def _newest_code() -> None:
    """After an update, start from the new files. Streamlit only notices changed files while someone has the site open; pushed while nobody
    does, the new pages would run on the old cbl/ still in memory, and stop with an error until the app is rebooted. So each run checks
    the files (well under a millisecond's work), and when they've changed, forgets the old code and everything it worked out."""
    here = Path(__file__).resolve().parent
    now = [x for d in ("cbl", "config", "pages") for x in sorted(_files(here / d))]
    with vars(sys).setdefault("_cb_lock", threading.Lock()):         # (kept on sys: it has to outlast the modules)
        if getattr(sys, "_cb_code", None) == now:
            return
        for m in [m for m in sys.modules if m.split(".")[0] == "cbl"]:
            sys.modules.pop(m, None)
        st.cache_data.clear(); st.cache_resource.clear()
        sys._cb_code = now


_newest_code()
from cbl.ui import page  # noqa: E402  (after the check above)

P = st.Page
nav = st.navigation({
    "League": [P("pages/0_Home_Page.py", title="Home", default=True), P("pages/1_Standings.py", title="Standings"),
               P("pages/2_Series_Log.py", title="Series Log"), P("pages/6_Records.py", title="Records")],
    "Players & Matchups": [P("pages/3_Players.py", title="Players"), P("pages/4_Rivalries_&_Matchup_Previews.py", title="Rivalries & Matchup Previews"),
                           P("pages/5_Projections.py", title="Projections"), P("pages/13_Wrapped.py", title="Wrapped")],
    # (Maps & Modes is a tab in Visualizations: its old address still works and goes there)
    "Advanced Stats & Film": [P("pages/8_Visualizations.py", title="Visualizations"), P("pages/9_Film_Room.py", title="Film Room"),
                     P("pages/7_Maps_&_Modes.py", title="Maps & Modes", visibility="hidden")],
    "More": [P("pages/10_Tournaments.py", title="Tournaments"), P("pages/11_Glossary.py", title="Glossary")],
    "Admin": [P("pages/12_Scorekeeper.py", title="Scorekeeper")],
}, expanded=True)
try:
    nav.run()
except page.Stop:            # the page ended early (cbl/ui/page.py)
    pass
