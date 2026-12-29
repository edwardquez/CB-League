"""The holidays: a string of lights and slow snow along the top of every page (drawn by holiday.js), between two dates each
winter. It turns itself on and off: outside the dates nothing of it is sent to the browser. To change them, or to switch it off
for good, edit the lines below and restart the app."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from cbl.config import ROOT

SHOW = True                       # False: never
FROM, UNTIL = (12, 1), (1, 9)     # (month, day), both days included, Pacific time

JS = (ROOT / "cbl" / "ui" / "holiday.js").read_text(encoding="utf-8")


def on(today: date | None = None) -> bool:
    """Is it the season? (Pacific time is always 8 hours behind in these months, wherever the app runs.)"""
    d = today or datetime.now(timezone(timedelta(hours=-8))).date()
    return SHOW and ((d.month, d.day) >= FROM or (d.month, d.day) <= UNTIL)


def style(dark: bool) -> str:
    """What the lights and snow need to know about this theme, and room for the lights over the page's title on a computer.
    On the light page a little dusk along the top edge gives the lights something to shine against."""
    v = "--cb-snow:238,241,240; --cb-snow-edge:; --cb-day:0;" if dark else "--cb-snow:255,255,255; --cb-snow-edge:78,110,126; --cb-day:1;"
    dusk = "rgba(3,8,20,.42), rgba(3,8,20,.2) 38%, rgba(3,8,20,0)" if dark else "rgba(38,62,78,.34), rgba(38,62,78,.15) 40%, rgba(38,62,78,0)"
    return (f"<style>/* cb-keep:lights */ :root {{ {v} }}"
            " #cb-snow { position:fixed; top:0; z-index:-1; pointer-events:none; }"
            f" #cb-lights {{ position:absolute; top:0; left:0; right:0; height:104px; overflow:hidden; pointer-events:none; z-index:0; background:linear-gradient(to bottom, {dusk} 76%) no-repeat; }}"
            " #cb-lights canvas { position:absolute; top:0; left:0; display:block; }"
            " @media (min-width: 640.02px) { .stApp [data-testid='stMain'] [data-testid='stMainBlockContainer'] { padding-top:calc(2rem + 18px); } }"
            " @media (max-width: 640px) { #cb-lights { height:63px; } }</style>")
