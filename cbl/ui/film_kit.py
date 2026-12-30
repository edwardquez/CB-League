"""Building blocks for the figures from the match VODs (cbl/views/film.py): section headings, captions, tables, leaderboards and
the minimap figures. They're the Visualizations and Standings pieces, so the Film Room looks like the rest of the app.

Conventions every figure here follows:
  - Captions are short, one idea per line (intro() takes the lines).
  - Small samples: tables and grids fade the rows or cells with too few maps; leaderboards and bar lists tag the row.
    When every row is a small sample, the section header says so once instead (from_maps(small=True)).
  - Team colours: TEAM_COL on charts and as a stripe beside names, whenever the maps here share the same two teams.
  - Minimaps are cropped to the map and drawn at the same height everywhere, centred in their frame.
"""
from __future__ import annotations

from html import escape
import base64
import re
import threading
import io
import math
import time
from collections import Counter
from pathlib import Path

import numpy as np
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from cbl import data
from cbl.stats import callouts, film as F
from cbl.ui import callout_map as CM
from cbl.ui import embed, icons, page, styles as ui
from cbl.ui.callout_map import M
from cbl.ui.guns import GUN_ICONS, GUN_PHOTOS, GUN_SIZE

MN = {"HP": "Hardpoint", "SND": "Search and Destroy", "HJ": "Hijack"}
SHORT = {"HP": "Hardpoint", "SND": "SnD", "HJ": "Hijack"}
SMALL = F.SMALL
DASH = ["solid", "dot", "dash", "dashdot"]          # teammates' lines on one chart
# what's drawn on a map takes the map's own colours for the theme in use (callout_map.M), looked up as it's drawn
HEAT = CM.ByTheme({"A": "a", "B": "b"})              # the two teams on a map: rust and blue
SIDE_COL = CM.ByTheme({"attack": "a", "defense": "b"})
NOTE_TOP, FIG_TOP = 10, 22                           # section rhythm: title, then the caption, then the figure
MAP_H = 460                                          # every full-width minimap is this tall; side-by-side ones MAP_H2
MAP_H2 = 340


def __getattr__(k: str):
    """The map colours by their old names (K.MAP_INK, K.KILL_COL…), for the theme in use."""
    v = {"MAP_INK": "halo", "KILL_COL": "b", "DEATH_COL": "a", "EVEN_COL": "even"}.get(k)
    if v is None:
        raise AttributeError(k)
    return getattr(M, v)


def team_col() -> dict:
    """Team A and Team B on charts: the app's ink, and its blue a step lighter, so the two always tell apart. (A tournament
    match lends the film figures its two teams' own colors: _team_col, set by the page showing it and gone on the next run.)"""
    return st.session_state.get("_team_col") or {"A": ui.INK, "B": ui.ramp(0.78)}


def map_side(t: str) -> str:
    """Which of a map's two colors a team takes: Team A "a" (rust), Team B "b" (blue). In a tournament match whose Team A
    is the team in blue on the page, the other way round, so blue is the same team on both."""
    lent = st.session_state.get("_team_col")
    return "ba"[t == "B"] if lent and lent["A"] == ui.BLUE else "ab"[t == "B"]


def map_team() -> dict:
    """Team A and Team B on a map: rust and blue, the two that stay clear as small dots (see map_side)."""
    return {t: getattr(M, map_side(t)) for t in ("A", "B")}


def lend_colors(a: str, b: str) -> None:
    """A tournament match's two team colors, for its film figures (see team_col). Two that are hard to tell apart
    (some of the later teams' are close) become the first one's and the app's ink."""
    def lab(h):
        r, g, b_ = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in (int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))]
        X, Y, Z = [t ** (1 / 3) if t > .008856 else 7.787 * t + 16 / 116
                   for t in ((.4124 * r + .3576 * g + .1805 * b_) / .95047, .2126 * r + .7152 * g + .0722 * b_, (.0193 * r + .1192 * g + .9505 * b_) / 1.08883)]
        return 116 * Y - 16, 500 * (X - Y), 200 * (Y - Z)
    apart = sum((x - y) ** 2 for x, y in zip(lab(a), lab(b))) ** .5
    st.session_state["_team_col"] = {"A": a, "B": b if apart >= 25 else ui.INK}


# ---------------------------------------------------------------- the season's VOD'd maps (for other pages)
def season_maps(tid: str | None, kind: str = "league") -> list[dict]:
    """Every VOD'd map of one season (None: every season) as film.maps() entries, labelled "Series N · Map K"."""
    idx = data.vod_index()
    if not idx:
        return []
    meta = {m["id"]: m for m in data.vod_targets()}
    ids = [v["_id"] for v in idx if v["_id"] in meta and meta[v["_id"]]["kind"] == kind and (tid is None or v.get("title") == tid)]
    out = F.maps([d for d in (data.vod(i) for i in ids) if d], meta)
    for m in out:
        m["label"] = meta[m["id"]].get("short") or m["label"]
    return out


def adv_button(label: str, key: str, top: int = 20, **params) -> None:
    """A link into Visualizations → Advanced (its query parameters open the right tab) drawn as a button."""
    page_button(label, key, "pages/8_Visualizations.py", top, **params)


def page_button(label: str, key: str, to: str, top: int = 20, **params) -> None:
    """A link to another page drawn as one of the app's buttons (thin border, darker on hover), with room above it."""
    ui.html(f"<style>.st-key-{key} {{ margin-top: {top}px; }}"
            f".st-key-{key} [data-testid='stPageLink'] a {{ display: inline-flex; align-items: center; min-height: 40px; padding: 0 16px; "
            f"border: 1px solid {ui.RULE2}; border-radius: 2px; background: transparent; text-decoration: none; transition: border-color .15s; }}"
            f".st-key-{key} [data-testid='stPageLink'] a:hover {{ border-color: {ui.INK}; background: transparent; }}"
            f".st-key-{key} [data-testid='stPageLink'] a p, .st-key-{key} [data-testid='stPageLink'] a span {{ color: {ui.INK} !important; "
            f"font-size: 14px; font-weight: 500; }}</style>")
    with st.container(key=key):
        st.page_link(to, label=label, query_params=params)


def land_here(key: str, now: bool, top: int = 1, hold: bool = False) -> None:
    """A mark in the page; now: bring it to the top of the screen (a click further up changed what's under it). hold: a page
    that is still short then (a video on its way) is brought the rest of the way as it grows, unless the reader has moved it."""
    more = ("var s=e.closest('[data-testid=\"stMain\"]'),was=-1,k=0,own=0,no=function(){own=1};['wheel','touchstart','keydown','mousedown'].forEach(function(x){d.addEventListener(x,no,{once:true,passive:true})});"
            "(function chk(){if(own||k++>22||!s||!e.isConnected)return;var t=s.scrollTop;if(Math.abs(t-was)<1&&e.getBoundingClientRect().top>58&&t<s.scrollHeight-s.clientHeight-2)go2();was=t;setTimeout(chk,140)})();") if hold else ""
    st.html(f"<style>.st-key-{key} {{ gap: 0 !important; scroll-margin-top: 44px; }} .st-key-{key} > *:has(iframe) {{ position: absolute; height: 0; overflow: hidden; }}</style>")
    with st.container(key=key):
        ui.html(f"<div style='height:{top}px'></div>")
        if now:
            components.html(f"<script>(function(){{var P=window.parent,d=P.document,n=0;function go(){{var e=d.querySelector('.st-key-{key}');"
                            "if(!e&&n++<20)return setTimeout(go,60);if(!e)return;function go2(){e.scrollIntoView({behavior:P.matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth',block:'start'})}go2();"
                            + more + "}"
                            f"setTimeout(go,120);}})();/* {time.time()} */</script>", height=0)


# ---------------------------------------------------------------- text
def _termish(t: str) -> bool:
    """A stat's name rather than the start of a sentence: every word but the small ones starts with a capital or a digit."""
    return all(w[:1].isupper() or w[:1].isdigit() or not w[:1].isalpha() or w.lower() in SMALL_WORDS for w in t.split())


def intro(*lines: str) -> str:
    """The caption under a section title, in the key style: a line written "Term: what it means." becomes a key cell
    (the term in the ink colour, two cells to a row, one on a phone); any other line is a plain lead line above the key."""
    lead, items = [], []
    for x in (x for x in lines if x):
        t, sep, d = x.partition(": ")
        if sep and len(t) <= 34 and "." not in t and "<" not in t and d and _termish(t):
            items.append((t, d[:-1] if d.endswith(".") and d.count(".") == 1 else d))
        else:
            lead.append(x)
    if not items:
        return ui.note("".join(f"<div style='text-wrap:pretty'>{x}</div>" for x in lead), NOTE_TOP, 13) if lead else ""
    return defs(*items, lead="".join(f"<div style='text-wrap:pretty'>{x}</div>" for x in lead))


def defs(*items, lead: str = "") -> str:
    """A caption as a short key instead of sentences: each (term, what it means) on its own cell, two to a row (one on
    a phone), the term in the ink colour. lead: an optional one-line intro above."""
    cells = "".join(f"<div><span style='color:{ui.INK}; font-weight:600'>{t}</span> <span>{d}</span></div>" for t, d in items)
    return ui.note((f"<div style='margin-bottom:8px'>{lead}</div>" if lead else "")
                   + f"<div style='display:grid; grid-template-columns:repeat(auto-fit, minmax(260px, 1fr)); gap:4px 28px'>{cells}</div>", NOTE_TOP, 13)


def foot(*lines: str) -> str:
    """A note under a figure."""
    return ui.note("<br>".join(x for x in lines if x), 8, 12) if any(lines) else ""


def read(lines: list[str], top: int = 14) -> str:
    """A chart's takeaway, under its title and above how to read it: a sentence or two from cbl/stats/reads.py, which only
    writes one when the numbers hold up. Nothing at all otherwise."""
    if not lines:
        return ""
    # (Title Case here, over the whole sentence, so a small word after a bold one stays small; data-sc: it's done)
    return (f"<div data-sc class='cb-read cb-rise' style='margin-top:{top}px; max-width:780px; font-size:18px; font-weight:400; line-height:1.45; color:{ui.INK}; text-wrap:pretty'>"
            f"{ui.title(' '.join(lines))}</div><style>.cb-read b {{ font-weight:600; font-variant-numeric:tabular-nums; white-space:nowrap; }} @media (max-width: 640px) {{ .cb-read {{ font-size:16.5px !important; }} }}</style>")


PICKS_CSS = """<style>
.cb-pk { display: grid; grid-template-columns: minmax(0, 292px) minmax(0, 1fr); grid-template-rows: repeat(ROWS, auto) 1fr; column-gap: 24px; margin-top: 18px; align-items: start; }
.cb-pk-i { grid-column: 1; position: relative; display: block; padding: 15px 14px 14px; border-bottom: 1px solid RULE; cursor: pointer; }
.cb-pk-i:hover { background: color-mix(in srgb, INK 5%, transparent); }
.cb-pk-i input { position: absolute; left: 0; top: 0; width: 1px; height: 1px; margin: 0; opacity: 0; pointer-events: none; }
.cb-pk-i:has(input:focus-visible) { outline: 2px solid INK; outline-offset: -2px; }
.cb-pk-i:has(input:checked), .cb-pk:not(:has(input:checked)) .cb-pk-i.on1 { background: NAVON; box-shadow: inset 3px 0 0 INK; }
.cb-pk-t { display: block; font-size: 17px; line-height: 1.38; text-wrap: pretty; } .cb-pk-t b { font-weight: 600; font-variant-numeric: tabular-nums; white-space: nowrap; }
.cb-pk-s { display: block; font-size: 13px; line-height: 1.45; color: MUTED; margin-top: 5px; text-wrap: pretty; }
.cb-pk-p { grid-column: 2; grid-row: 1 / -1; display: none; min-width: 0; box-sizing: border-box; padding: 16px 18px 18px;
  background: GLASS; border: 1px solid RULE2; }
@media (min-width: 1150.02px) { .cb-pk-p { position: sticky; top: 24px; } }
.cb-pk-i:has(input:checked) + .cb-pk-p { display: block; }
.cb-pk:not(:has(input:checked)) .cb-pk-i.on1 + .cb-pk-p { display: block; }
.cb-pk-h { display: flex; justify-content: space-between; align-items: baseline; gap: 4px 16px; flex-wrap: wrap; font-size: 14px; margin-bottom: 12px; }
.cb-pk-h b { font-weight: 600; } .cb-pk-h span { color: MUTED; font-size: 13px; }
.cb-pk-e { grid-column: 1; }
/* the findings across the top and the figure at full width under them, for one that has to be big to be read (a map) beside a menu */
@media (min-width: 641px) {
  .cb-pk.w { display: grid; grid-template-columns: repeat(auto-fit, minmax(196px, 1fr)); gap: 10px; margin-top: 16px; align-items: stretch; }
  .cb-pk.w .cb-pk-i { grid-column: auto; border: 1px solid RULE2; padding: 12px 14px 13px; } .cb-pk.w .cb-pk-t { font-size: 15.5px; line-height: 1.36; } .cb-pk.w .cb-pk-s { font-size: 12.5px; }
  .cb-pk.w .cb-pk-i:has(input:checked), .cb-pk.w:not(:has(input:checked)) .cb-pk-i.on1 { box-shadow: inset 0 3px 0 INK; border-color: INK; }
  .cb-pk.w .cb-pk-p { order: 1; grid-column: 1 / -1; grid-row: auto; position: static; border-top: 1px solid RULE2; } .cb-pk.w .cb-pk-e { display: none; }
}
/* the bars here stand still: with the grow-in on, the browser never drew them at all, only the empty track */
.cb-pk .cb-gx, .cb-pk .cb-gxc, .cb-pk .cb-gy, .cb-pk .cb-gyd, .cb-pk .cb-grow, .cb-pk .cb-cellin, .cb-pk .cb-dslide, .cb-pk .cb-pslide, .cb-pk .cb-pop, .cb-pk .cb-fadein { animation: none !important; }
@media (max-width: 1150px) {
  .cb-pk { display: block; margin-top: 10px; } .cb-pk-i { padding: 14px 12px 13px; }
  .cb-pk-p { padding: 14px 10px 16px; border-top: 0; }
}
</style>"""


def _rb_css() -> str:
    return (f"<style>.cb-rb {{ display:grid; align-items:center; gap:12px; min-height:40px; font-size:14px; }} .cb-rb + .cb-rb {{ border-top:1px solid {ui.RULE}; }}"
            " .cb-rb i { display:block; height:100%; } .cb-rb .v { text-align:right; font-variant-numeric:tabular-nums; } @media (max-width: 760px) { .cb-rb { min-height:35px; } }</style>")


def picks(items: list[tuple], key: str, start: int = 0, wide: bool = False) -> str:
    """Findings down the left, and what shows the one picked on the right (on a phone: right under it). wide: the findings across the
    top instead, and what shows it at full width under them. items: [(the finding,
    a line under it, what shows it: HTML)]. Picking is instant: nothing on the page is worked out again. start: the one open first."""
    # (none is marked checked: the page would hold on to that one. Until one is picked the starting one shows, by the style above)
    css = PICKS_CSS.replace("RULE2", ui.RULE2).replace("RULE", ui.RULE).replace("NAVON", ui.pal()["navon"]).replace("INK", ui.INK).replace("MUTED", ui.MUTED).replace("GLASS", ui.GLASS)
    start = min(start, len(items) - 1)
    out = "".join(f"<label class='cb-pk-i{' on1' if i == start else ''}'><input type='radio' name='{key}' id='{key}-{i}'><span data-sc class='cb-pk-t'>{ui.title(t)}</span>"
                  f"<span class='cb-pk-s'>{s_}</span></label><div class='cb-pk-p'>{h}</div>" for i, (t, s_, h) in enumerate(items))
    return css.replace("ROWS", str(len(items))) + f"<div class='cb-pk{' w' if wide else ''}'>{out}<div class='cb-pk-e'></div></div>"


def deck(items: list[tuple], key: str, sig: str = "") -> str:
    """One figure at a time at full width, with the list to pick from folded away in the bar above it; the arrows beside the bar
    go to the one before and the one after. items: [(its name, a few words on it, the line over the figure, the figure)]. Nothing
    on the page is worked out again (cbl/ui/live.js runs the arrows, and folds the list back up after a pick).
    sig: changes when the list is a different one (a filter), so it starts from its first again."""
    n = len(items)
    css = (f"<style>.cb-deck {{ background:{ui.GLASS}; border:1px solid {ui.RULE2}; padding:14px 16px 16px; margin-top:14px; }} .cb-deck-h {{ display:grid; grid-template-columns:44px minmax(0,1fr) 44px; gap:8px; align-items:start; }}"
           f" .cb-deck-h > button {{ height:46px; padding:0; border:1px solid {ui.RULE2}; border-radius:2px; background:transparent; color:{ui.INK}; cursor:pointer; display:flex; align-items:center; justify-content:center; }}"
           f" .cb-deck-h > button::before {{ content:''; width:8px; height:8px; border-left:2px solid {ui.INK}; border-bottom:2px solid {ui.INK}; transform:translateX(2px) rotate(45deg); }} .cb-deck-h > button:last-child::before {{ transform:translateX(-2px) rotate(-135deg); }}"
           f" .cb-deck-h > button:hover, .cb-deck details > summary:hover {{ border-color:{ui.INK}; }} .cb-deck-h > button:focus-visible, .cb-deck details > summary:focus-visible {{ outline:2px solid {ui.INK}; outline-offset:1px; }}"
           f" .cb-deck details {{ min-width:0; }} .cb-deck details > summary {{ list-style:none; cursor:pointer; min-height:46px; box-sizing:border-box; border:1px solid {ui.RULE2}; border-radius:2px; padding:8px 14px; display:flex; align-items:center; gap:12px; }}"
           " .cb-deck summary::-webkit-details-marker { display:none; }"
           f" .cb-deck summary::after {{ content:''; flex:none; width:7px; height:7px; border-right:2px solid {ui.MUTED}; border-bottom:2px solid {ui.MUTED}; transform:translateY(-2px) rotate(45deg); transition:transform .2s; }} .cb-deck details[open] > summary::after {{ transform:translateY(2px) rotate(-135deg); }}"
           f" .cb-deck .s {{ display:none; flex:1; min-width:0; justify-content:space-between; align-items:baseline; gap:4px 14px; font-size:16.5px; line-height:1.3; }} .cb-deck .s b {{ font-weight:600; }} .cb-deck .s span {{ flex:none; font-size:13px; color:{ui.MUTED}; font-variant-numeric:tabular-nums; }}"
           f" .cb-deck-l {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(min(100%, 270px), 1fr)); column-gap:26px; padding:8px 2px 6px; max-height:402px; overflow-y:auto; }}"
           f" .cb-deck-l label {{ position:relative; display:flex; justify-content:space-between; align-items:baseline; gap:12px; padding:9px 10px; border-bottom:1px solid {ui.RULE}; cursor:pointer; font-size:14.5px; line-height:1.3; }} .cb-deck-l label:hover {{ background:color-mix(in srgb, {ui.INK} 5%, transparent); }}"
           f" .cb-deck-l label b {{ font-weight:500; min-width:0; }} .cb-deck-l label span {{ flex:none; max-width:46%; text-align:right; font-size:12.5px; color:{ui.MUTED}; }}"
           f" .cb-deck-l input {{ position:absolute; left:0; top:0; width:1px; height:1px; margin:0; opacity:0; pointer-events:none; }} .cb-deck-l label:has(input:focus-visible) {{ outline:2px solid {ui.INK}; outline-offset:-2px; }}"
           " .cb-deck-p .cb-gx { animation:none !important; } .cb-deck-p { display:none; margin-top:12px; } .cb-deck-p > .d { display:flex; justify-content:space-between; align-items:baseline; gap:4px 18px; flex-wrap:wrap; font-size:14.5px; line-height:1.4; margin-bottom:10px; }"
           + "".join(f" .cb-deck:has(input[data-i='{i}']:checked) {t}{f', .cb-deck:not(:has(input:checked)) {t}' if not i else ''} {{ {d} }}" for i in range(n)
                     for t, d in ((f".s{i}", "display:flex;"), (f".p{i}", "display:block;"), (f".l{i}", f"background:{ui.pal()['navon']}; box-shadow:inset 3px 0 0 {ui.INK};")))
           + " @media (max-width: 640px) { .cb-deck { padding:10px 8px 12px; } .cb-deck-h { grid-template-columns:38px minmax(0,1fr) 38px; gap:6px; } .cb-deck details > summary { padding:7px 10px; } .cb-deck .s { display:none; flex-wrap:wrap; font-size:15px; gap:0 10px; } .cb-deck-l { max-height:340px; } }</style>")
    heads = "".join(f"<span class='s s{i}'><b>{t}</b><span>{i + 1} of {n}</span></span>" for i, (t, *_) in enumerate(items))
    rows = "".join(f"<label class='l{i}'><input type='radio' name='{key}' data-i='{i}'><b>{t}</b><span>{w}</span></label>" for i, (t, w, *_) in enumerate(items))
    figs = "".join(f"<div class='cb-deck-p p{i}'><div class='d'>{d}</div>{h}</div>" for i, (_, _, d, h) in enumerate(items))
    off = "" if n > 1 else " style='visibility:hidden'"
    return (css + f"<div class='cb-deck' data-nocu data-cbd='{_plain(sig)}'><div class='cb-deck-h'><button type='button' data-cbstep='-1' aria-label='The one before'{off}></button>"
            f"<details><summary>{heads}</summary><div class='cb-deck-l'>{rows}</div></details><button type='button' data-cbstep='1' aria-label='The next one'{off}></button></div>{figs}</div>")


def sides(figure: str, key: str, names: tuple) -> str:
    """A map with two sides on it, and a row of buttons over it for one or both. figure: what belongs to a side carries the class sd-a or
    sd-b (callout_map.html); names: the two sides'."""
    css = (f"<style>.cb-sd-h {{ display:inline-flex; margin:0 0 12px; }} .cb-sd-h label {{ position:relative; cursor:pointer; margin-right:-1px; }} .cb-sd-h input {{ position:absolute; left:0; top:0; width:1px; height:1px; margin:0; opacity:0; pointer-events:none; }}"
           f" .cb-sd-h span {{ display:flex; align-items:center; min-height:34px; padding:0 13px; border:1px solid {ui.RULE2}; font-size:13.5px; }} .cb-sd-h label:hover span {{ border-color:{ui.INK}; position:relative; }}"
           f" .cb-sd-h label:has(input:focus-visible) {{ outline:2px solid {ui.INK}; outline-offset:2px; }}"
           f" .cb-sd-h input:checked + span, .cb-sd:not(:has(input:checked)) .cb-sd-h label:first-child span {{ background:{ui.INK}; border-color:{ui.INK}; color:{ui.BG}; font-weight:600; position:relative; }}"
           " .cb-sd:has(input[value=a]:checked) .sd-b, .cb-sd:has(input[value=b]:checked) .sd-a { display:none !important; }</style>")
    opts = "".join(f"<label><input type='radio' name='{key}' value='{v}'><span>{n}</span></label>" for v, n in (("", "Both Sides"), ("a", names[0]), ("b", names[1])))
    return f"{css}<div class='cb-sd'><div class='cb-sd-h'>{opts}</div>{figure}</div>"


def pick_head(t: str, right: str = "") -> str:
    """A picture's own title line: what it is, and how much is in it. Its style comes with it (it's used on its own, too)."""
    css = (f"<style>.cb-pk-h {{ display:flex; justify-content:space-between; align-items:baseline; gap:4px 16px; flex-wrap:wrap; font-size:14px; margin-bottom:12px; }}"
           f" .cb-pk-h b {{ font-weight:600; }} .cb-pk-h span {{ color:{ui.MUTED}; font-size:13px; }}</style>")
    return css + f"<div class='cb-pk-h'><b>{t}</b>{f'<span>{right}</span>' if right else ''}</div>"


def pick_bars(rows, who: str | None, name_w: int = 66, val_w: int = 46, centre: float | None = None) -> str:
    """Everyone's bars with one of them picked out: rows [(name, value, text, tip)]. centre: bars that run left or right of
    this value instead of from zero."""
    top = max((abs(v - centre) if centre is not None else v for _, v, *_ in rows), default=0) or 1
    out = ""
    for i, (p, v, t, tp) in enumerate(rows):
        me = p == who; c = ui.BLUE if me or who is None else ui.STEEL
        if centre is None:
            bar = f"<div style='height:10px; background:{ui.TRACK}'><i class='cb-gx' style='width:{100 * max(v, 0) / top:.1f}%; background:{c}; animation-delay:{.05 + i * .05:.2f}s'></i></div>"
        else:
            w = 50 * abs(v - centre) / top
            bar = (f"<div style='position:relative; height:10px; background:{ui.TRACK}'><i class='cb-gx{'' if v >= centre else ' fromr'}' style='position:absolute; top:0; left:{50 if v >= centre else 50 - w:.1f}%; "
                   f"width:{w:.1f}%; background:{c}; animation-delay:{.05 + i * .05:.2f}s'></i><i style='position:absolute; left:50%; top:-4px; height:18px; width:1px; background:{ui.INK}'></i></div>")
        out += (f"<div class='cb-tap cb-rb' tabindex='0' style='grid-template-columns:{name_w}px minmax(0,1fr) {val_w}px'><span data-sc style='font-weight:{600 if me else 400}; white-space:nowrap'>{p}</span>"
                f"{bar}<span class='v' style='font-weight:{600 if me else 400}'>{t}</span>{ui.tip(p, tp, align='l') if tp else ''}</div>")
    return f"<div>{out}</div>{_rb_css()}"


def pick_duel(rows, a: str, b: str, name_w: int = 116, cols: tuple | None = None, what: str = "{}'s kills", num_w: int = 24) -> str:
    """One player's kills against another's, a row a map: rows [(label, a's, b's, tip)]. cols: the two sides' colours; what:
    what's counted."""
    out = ""; ca, cb = cols or (ui.INK, ui.BLUE)
    for i, (lab, x, y, tp) in enumerate(rows):
        d = .05 + i * .05
        out += (f"<div class='cb-tap cb-rb' tabindex='0' style='grid-template-columns:minmax(0,{name_w}px) {num_w}px minmax(0,1fr) {num_w}px'><span style='overflow:hidden; text-overflow:ellipsis; white-space:nowrap'>{lab}</span>"
                f"<span class='v' style='font-weight:{600 if x > y else 400}'>{x}</span>"
                f"<div style='display:flex; gap:2px; height:10px; background:{ui.TRACK}'><i class='cb-gx fromr' style='flex:{x} 1 0; background:{ca}; animation-delay:{d:.2f}s'></i>"
                f"<i class='cb-gx' style='flex:{y} 1 0; background:{cb}; animation-delay:{d:.2f}s'></i></div>"
                f"<span class='v' style='text-align:left; font-weight:{600 if y > x else 400}'>{y}</span>{ui.tip(lab, tp, align='l') if tp else ''}</div>")
    return f"<div>{out}</div>{_rb_css()}" + ui.legend([(ui.swatch(ca, 14, 10), what.format(a)), (ui.swatch(cb, 14, 10), what.format(b))])


def h2(t: str, right: str = "", rule: bool = True, top: int = 48) -> str:
    if _DRAW.first_h2:     # the view's first title lines up with the top of the explorer's menu (or sits close under a row of choices)
        top, _DRAW.first_h2 = (13 if _DRAW.exploring else min(top, 22)), False      # (room under the location line)
    edge = f"padding-bottom:8px; border-bottom:2px solid {ui.INK};" if rule else ""
    return (f"<div style='display:flex; justify-content:space-between; align-items:baseline; gap:6px 16px; flex-wrap:wrap; margin-top:{top}px; {edge}'>"
            f"<div role='heading' class='cb-h2' style='font-weight:300; font-size:30px'>{t}</div>{right}</div>")


RULE_HTML = "<div style='border-top:2px solid {c}; margin-top:4px'></div>"


def rule() -> str:
    return RULE_HTML.format(c=ui.INK)


def head(t: str, n: int = 2, top: int = 56, widths: list | None = None):
    """A section title with its own picker(s) on the right, on one line (the Visualizations pattern). Returns the
    picker columns; call ui.html(rule() + intro(...)) after. widths: the columns' own widths (title first), for a
    picker with long choices."""
    if _DRAW.first_h2:
        top, _DRAW.first_h2 = (0 if _DRAW.exploring else min(top, 22)), False
    if top:
        ui.html(f"<div style='height:{top}px'></div>")
    # the title gets the pickers' height and the row lines up on its bottom edge, so the title sits level with the boxes
    cols = st.columns(widths or ([2.4] + [1] * n if n > 1 else [2.4, 1.2]), vertical_alignment="bottom")
    with cols[0]:
        ui.html(f"<div role='heading' class='cb-h2' style='font-weight:300; font-size:30px; line-height:1.2; min-height:40px; display:flex; align-items:center'>{t}</div>")
    return cols[1:]


def sub(t: str, top: int = 8) -> str:
    return f"<div style='font-size:17px; font-weight:400; line-height:1.25; color:{ui.INK}; margin-top:{top}px'>{t}</div>"


def from_maps(n: int, what: str = "Map", small: bool = False) -> str:
    tail = " · Small Sample" if small else ""
    return f"<span style='font-size:13px; color:{ui.MUTED}'>From {n} {what}{'s' if n != 1 else ''}{tail}</span>"


def all_small(counts) -> bool:
    c = [n for n in counts]
    return bool(c) and all(n < SMALL for n in c)


def f1(v):
    return "—" if v is None else f"{v:.1f}"


def f2(v):
    return "—" if v is None else f"{v:.2f}"


def secs(v):
    return "—" if v is None else f"{v:.0f}s" if v < 60 else ui.mmss(v)


# ---------------------------------------------------------------- team colour beside names
def stripe(t: str | None) -> str:
    if t not in ("A", "B"):
        return ""
    return (f"<span style='display:inline-block; width:3px; height:15px; background:{team_col()[t]}; margin-right:8px; vertical-align:-2px; "
            f"flex:none'></span>")


def pname(p: str, tm: dict) -> str:
    """A player's name, with their team's stripe when the teams here are fixed."""
    return stripe(tm.get(p)) + p


def team_key(ms: list[dict], tm: dict) -> str:
    """One line under the filters naming the two teams by their stripe colour (only when the teams are fixed)."""
    if not tm or not ms:
        return ""
    names = {"A": ms[0]["team_a"] or "Team A", "B": ms[0]["team_b"] or "Team B"}
    return ui.legend([(stripe(t), names[t]) for t in ("A", "B")])


# ---------------------------------------------------------------- charts
QUAD_BOX = (1.12, 600)     # every quadrant chart: this shape (width / height) and at most this wide, centred


def _names_css() -> str:
    """The callouts' names on a chart: edged in the map's own colour so they read over its lines; a phone gets its own set."""
    return (f"<style>.js-plotly-plot text[style*='cbn'] {{ paint-order: stroke; stroke: {M.halo}; stroke-width: 3px; stroke-linejoin: round; font-weight: 500; }}"
            " .js-plotly-plot text[style*='cbnp'] { display: none; } .js-plotly-plot text[style*='cbpin'] { font-weight: 700; }"
            " @media (max-width: 640px) { .js-plotly-plot text[style*='cbnd'] { display: none; } .js-plotly-plot text[style*='cbnp'] { display: inline; } }"
            " @media (min-width: 1001px) and (max-width: 1180px) { [data-testid='stColumn'] [class*='st-key-cbxb_'] text[style*='cbnd'] { display: none; } [data-testid='stColumn'] [class*='st-key-cbxb_'] text[style*='cbnp'] { display: inline; } }</style>")


def plot(fig, box: tuple | None = None) -> None:
    """Draw a chart. A minimap keeps its own shape (see below); box=(width / height, max width) gives any other chart a
    fixed shape, centred, so charts of a kind (the quadrants: QUAD_BOX) look the same size everywhere."""
    meta = fig.layout.meta if isinstance(fig.layout.meta, dict) else {}
    if box:
        n = st.session_state.get("_cbmm_n", 0) + 1
        st.session_state["_cbmm_n"] = n
        key = f"cbbox_{n}"
        st.html(f"<style>.st-key-{key} {{ aspect-ratio: {box[0]:.3f}; max-width: {box[1]}px; width: 100%; margin: 0 auto; min-height: 280px; height: auto; }}"
                f" .st-key-{key} > div {{ height: 100%; }}</style>")
        fig.update_layout(height=None, autosize=True)
        with st.container(key=key):
            st.plotly_chart(fig, config=ui.PLOT_CONFIG, width="stretch", height="stretch")
        return
    if "cbmm" not in meta:
        tv_ = fig.layout.xaxis.tickvals
        if tv_ is not None and len(tv_) > 6:
            # a time axis with many labels: keep them flat, and on a phone show every other one so they never tilt or crowd
            fig.update_xaxes(tickangle=0)
            n = st.session_state.get("_cbmm_n", 0) + 1
            st.session_state["_cbmm_n"] = n
            key = f"cbtx_{n}"
            st.html(f"<style>@media (max-width: 640px) {{ .st-key-{key} g.xtick:nth-child(even) text {{ display: none; }} }}</style>")
            with st.container(key=key):
                st.plotly_chart(fig, config=ui.PLOT_CONFIG, width="stretch")
            return
        st.plotly_chart(fig, config=ui.PLOT_CONFIG, width="stretch")
        return
    # a minimap: its box has exactly the map's own shape at any screen width, up to its usual height, in the middle of its place.
    # The chart just fills it. (Asking the chart to keep the map's proportions itself could leave the map a fraction of its size
    # when the page redrew: it shrinks its frame to fit, and now and then shrank an already shrunken one.)
    asp, maxh = meta["cbmm"]
    n = st.session_state.get("_cbmm_n", 0) + 1
    st.session_state["_cbmm_n"] = n
    key = f"cbmm_{n}"
    st.html(f"<style>.st-key-{key} {{ aspect-ratio: {asp:.4f}; width: 100%; max-width: {round(maxh * asp)}px; min-height: 0; height: auto; margin: 0 auto; }}"
            f" .st-key-{key} > div {{ height: 100%; }}</style>" + (_names_css() if meta.get("cbart") else ""))
    fig.update_layout(height=None, autosize=True)
    with st.container(key=key):
        st.plotly_chart(fig, config=ui.PLOT_CONFIG, width="stretch", height="stretch")


def fig_gap() -> None:
    ui.html("<div style='height:6px'></div>")


def axes(fig, x: bool = True) -> None:
    """A little room between the axis line and its labels (an invisible tick pushes them out)."""
    fig.update_yaxes(ticks="outside", ticklen=10, tickcolor="rgba(0,0,0,0)")
    if x:
        fig.update_xaxes(ticks="outside", ticklen=6, tickcolor="rgba(0,0,0,0)")


def ticks(T: float):
    tv = list(range(0, int(T) + 1, 60 if T < 700 else 120))
    return tv, [ui.mmss(v) for v in tv]


OPEN = None   # set per run (theme-dependent) by open_dot()


def open_dot() -> str:
    return f"<span style='display:inline-block; width:10px; height:10px; border-radius:50%; border:1.5px solid {ui.INK}'></span>"


def dumbbell(rows, lo, hi, tick_labels, legend_items, name_w=96, right_w=56):
    """rows: [(name html, open value, filled value, right text, bold, tip html)] (the Visualizations dumbbell)."""
    sx = lambda v: (max(lo, min(hi, v)) - lo) / (hi - lo) * 100  # noqa: E731
    out = ""
    for ri, (name, a, b, txt, bold, tp) in enumerate(rows):
        xa, xb = sx(a), sx(b); d = .15 + min(ri, 16) * .06
        out += (f"<div class='cb-tap cb-db' tabindex='0' style='display:grid; grid-template-columns:{name_w}px minmax(0,1fr) {right_w}px; align-items:center; gap:10px; min-height:34px'>"
                f"<span style='font-size:14px; display:flex; align-items:center'>{name}</span><div style='position:relative; height:14px'>"
                f"<div style='position:absolute; top:6px; left:0; right:0; height:2px; background:{ui.RULE2}'></div>"
                f"<div class='{'cb-gx' if xb >= xa else 'cb-gx fromr'}' style='position:absolute; top:6px; left:{min(xa, xb):.1f}%; width:{abs(xb - xa):.1f}%; height:2px; "
                f"background:{ui.STEEL}; animation-delay:{d + .25:.2f}s'></div>"
                f"<div class='cb-pop' style='position:absolute; top:2px; left:calc({xa:.1f}% - 5px); width:10px; height:10px; border-radius:50%; border:1.5px solid {ui.INK}; "
                f"background:{ui.BG}; box-sizing:border-box; animation-delay:{d:.2f}s'></div>"
                f"<div class='cb-dslide' style='--from:calc({xa:.1f}% - 5px); position:absolute; top:2px; left:calc({xb:.1f}% - 5px); width:10px; height:10px; "
                f"border-radius:50%; background:{ui.BLUE}; animation-delay:{d + .2:.2f}s'></div></div>"
                f"<span class='cbn' data-cud='{d:.2f}' style='text-align:right; font-size:14px; font-weight:{600 if bold else 400}'>{txt}</span>{tp}</div>")
    tk = "".join(f"<span>{t}</span>" for t in tick_labels)
    row_ = "display:grid; grid-template-columns:1fr auto 1fr" if len(tick_labels) == 3 else "display:flex; justify-content:space-between"    # the middle one in the middle
    return (out + f"<div class='cb-db' style='display:grid; grid-template-columns:{name_w}px minmax(0,1fr) {right_w}px; gap:10px; margin-top:4px'><span></span>"
            f"<div class='cb-dbt' style='{row_}; font-size:11px; color:{ui.MUTED}'>{tk}</div><span></span></div>"
            f"<style>.cb-dbt > :last-child {{ text-align:right; }} @media (max-width: 640px) {{ .cb-db {{ grid-template-columns: minmax(0,62px) minmax(0,1fr) {min(right_w, 92)}px !important; }} }}</style>"
            + ui.legend(legend_items))


def leaders(rows, fmt, tm: dict, low: bool = False, more: dict | None = None, subs: dict | None = None, compact: bool = False):
    """The Standings leaderboard. rows: [(player, value, maps)], best first. Rows from fewer than SMALL maps are tagged,
    unless every row is (the section header says so instead). more: {player: extra hover line}; subs: {player: small line
    under the name}, for the sample each number comes from. compact: the narrow layout (half the page, beside a map)."""
    rows = [r for r in rows if r[1] is not None and r[1] == r[1]]
    if not rows:
        return ui.note("Nothing to show with these filters yet.", 10, 13)
    every = all_small(n for _, _, n in rows)
    vals = [v for _, v, _ in rows]
    hi = max(max(abs(v) for v in vals), 1e-4); lo_v = min(vals)
    html = ""; prev, prank = None, 0
    for i, (p, v, n) in enumerate(rows):
        rank = prank if v == prev else i + 1; prev, prank = v, rank
        tied = vals.count(v) > 1
        frac = (((lo_v / max(v, 1e-4)) if lo_v > 0 else 1 - .9 * (v - lo_v) / max(hi - lo_v, 1e-4)) if low else max(v, 0) / hi)
        color = ui.BLUE if i == 0 else ui.STEEL
        small = ui.small_sample() if n < SMALL and not every else ""
        small_ = (f"<span class='cb-lbs' style='zoom:.74; display:inline-flex; flex:none'>{small}</span>" if compact else
                  f"<span class='cb-lbs' style='display:inline-flex; flex:none'>{small}</span>") if small else ""
        tp = ui.tip(f"{p}: {fmt(v)}", f"{'T' if tied else '#'}{rank} of {len(rows)} · {n} VOD map{'s' if n != 1 else ''}",
                    (more or {}).get(p, ""), align="l")
        top = i == 0; last = i == len(rows) - 1
        html += (f"<div class='cb-tap cb-row cb-lb' tabindex='0' style='display:grid; grid-template-columns:"
                 f"{'30px minmax(0,150px) minmax(0,1fr) 60px' if compact else '44px minmax(0,220px) minmax(0,1fr) 84px'}; "
                 f"align-items:center; gap:12px; min-height:{64 if top else 52}px; border-bottom:{'0' if last else '1px solid ' + ui.RULE}'>"
                 f"<span style='font-size:13px; color:{ui.MUTED}'>{'T' if tied else '#'}{rank}</span>"
                 f"<span style='min-width:0'><span class='cb-lbn' style='font-size:{18 if top else 16}px; font-weight:600; white-space:nowrap; overflow:hidden; "
                 f"text-overflow:ellipsis; display:flex; align-items:center'>{pname(p, tm)}"
                 # narrow: the same tag beside the name, scaled down to fit the row
                 f"{small_}</span>"
                 + (f"<span style='display:block; font-size:12px; color:{ui.MUTED}; margin-top:2px'>{(subs or {}).get(p, '')}</span>" if subs else "") + "</span>"
                 f"<div style='height:{6 if top else 4}px'><div class='cb-grow' style='height:100%; width:{max(frac * 100, 1):.1f}%; background:{color}; "
                 f"animation-delay:{min(i, 12) * .05:.2f}s'></div></div>"
                 f"<span class='cbn {'cb-lbtop' if top else ''}' data-cud='{.05 * i:.2f}' style='text-align:right; font-size:{(22 if compact else 28) if top else 17}px; font-weight:{300 if top else 500}; "
                 f"color:{ui.BLUE if top else ui.INK}; font-variant-numeric:tabular-nums'>{fmt(v)}</span>{tp}</div>")
    return (f"<div class='cb-fig' style='margin-top:{FIG_TOP - 8}px'>{html}</div>"
            + "<style>@media (max-width: 640px) { .cb-lbs { zoom: 1 !important; } .cb-lbs > span { margin-left: 0 !important; } .cb-lbn { flex-wrap: wrap; gap: 3px 8px; } .cb-lb { grid-template-columns: 26px minmax(0,104px) minmax(0,1fr) 60px !important; gap: 10px !important; padding: 7px 0; }"
              " .cb-lbtop { font-size: 22px !important; } .cb-lbn { white-space: normal !important; } }</style>")


def _fits(hdr, body, first: int = 0, room: int = 326) -> list[int]:
    """The columns of a table that fit a phone side by side with everything readable: the first, then as many of the
    others as there's room for, in order (words may wrap, so a column needs its longest word)."""
    plain = lambda c: re.sub(r"<[^>]+>", " ", re.sub(r"<span role='tooltip'.*?</span></span>|<style>.*?</style>", " ", str(c["v"] if isinstance(c, dict) else c)))  # noqa: E731
    long_ = lambda t: max((len(w) for w in plain(t).replace("&nbsp;", " ").split()), default=0)  # noqa: E731
    img = lambda j: 40 if any("<img" in str(r[j]["v"] if isinstance(r[j], dict) else r[j]) for r in body if r != "SPACER") else 0  # noqa: E731
    need = [max(long_(h[0]) * 6.5, max((long_(r[j]) for r in body if r != "SPACER"), default=0) * 7.4) + 11 + img(j) for j, h in enumerate(hdr)]
    keep, left = [0], room - need[0]
    for j in range(1, len(hdr)):
        if j != first and need[j] <= left:
            keep.append(j); left -= need[j]
        elif j != first:
            break
    if first and len(keep) == len(hdr) - 1 and need[first] <= left:
        keep.insert(1, first)
    return keep


def fit_table(hdr, body, uid, maps_at: int = 0, **kw) -> str:
    """A table that shows as many of its columns as a phone has room for. When that's all of them there's nothing to
    switch; otherwise Key Stats has the ones that fit and All Stats the whole table. maps_at: the column that counts
    maps: the first to go, and then written small under each name instead."""
    keep = _fits(hdr, body, maps_at)
    every = len(keep) >= len(hdr) - (1 if maps_at else 0)
    small_rows = []
    for r in body:
        if r == "SPACER":
            small_rows.append(r); continue
        c = [r[i] for i in keep]
        if maps_at and maps_at not in keep:
            n = r[maps_at]["v"] if isinstance(r[maps_at], dict) else r[maps_at]
            f_ = c[0] if isinstance(c[0], dict) else {"v": c[0]}
            c[0] = {**f_, "v": f"{f_['v']}<span style='display:block; font-size:11px; font-weight:400; white-space:nowrap; color:{ui.MUTED}'>{plural_(int(n), 'map') if str(n).isdigit() else n}</span>"}
        small_rows.append(c)
    small = ui.table([hdr[i] for i in keep], small_rows, **{**kw, "min_width": 0, "cls": "cb-fit"})
    full = ui.table(hdr, body, **kw)
    if every:
        return (f"<div class='cb-tf0'>{small}</div><div class='cb-tf1'>{full}</div>"
                "<style>.cb-tf0 { display: none; } @media (max-width: 640px) { .cb-tf0 { display: block; } .cb-tf1 { display: none; } }</style>")
    return (f"<div class='cb-pc'><input type='radio' name='{uid}' id='{uid}-0' aria-label='Key Stats'>"
            f"<input type='radio' name='{uid}' id='{uid}-1' aria-label='All Stats'>"
            f"<div class='cb-pcseg'><label for='{uid}-0'>Key Stats</label><label for='{uid}-1'>All Stats</label></div>"
            f"<div class='cb-pc0'>{small}</div><div class='cb-pc1'>{full}</div></div>")


def _swarm(xs: list, w: float, d: float, ymax: float) -> list:
    """Dots on a line that would lie on each other, eased apart: [(x, y) in pixels to move each by]. xs: where they go (0 to 1) on a line
    w pixels long; d: how wide a dot is; ymax: how far one may move up or down. Two that tie sit over and under the line; more of them fan out
    along it too, never past its ends."""
    n = len(xs); P = [[0.0, 0.0] for _ in xs]
    order = sorted(range(n), key=lambda i: xs[i])
    for k, i in enumerate(order):                     # start neighbours on opposite sides of the line, a hair apart along it
        same = [j for j in order if abs(xs[j] - xs[i]) * w < 2]
        P[i] = [(same.index(i) - (len(same) - 1) / 2) * .6, (.02 if k % 2 else -.02) * (1 + k * .01)]
    for _ in range(400):
        moved = False
        for a in range(n):
            for b in range(a + 1, n):
                dx, dy = xs[b] * w + P[b][0] - xs[a] * w - P[a][0], P[b][1] - P[a][1]; r = math.hypot(dx, dy)
                if r < d - .2:
                    moved = True; s = (d - r) / 4 + .05; ux, uy = (dx / r, dy / r) if r > .001 else (0.0, 1.0)
                    for q, sg in ((a, -1), (b, 1)):
                        y = P[q][1] + sg * uy * s * 1.7; full = abs(y) >= ymax       # (up and down first; along the line once there's no more room there)
                        P[q][1] = max(-ymax, min(ymax, y))
                        P[q][0] += sg * (ux or .1) * s * (1.0 if full or abs(P[q][1]) > ymax * .8 else .45)
                        P[q][0] = max(-6 - xs[q] * w, min(w + 6 - xs[q] * w, P[q][0]))
        if not moved:
            break
    return [(round(x, 1), round(y, 1)) for x, y in P]


def player_lines(cols: list, rows: list, key: str, tm: dict | None = None, lows=(), plain=(), note: str = "") -> str:
    """Several stats at once, a lane each, with every player a dot on it (best to the right) and one of them followed: a line through
    their dots from stat to stat, and their number and place beside each. Picking a player, in the row over it or by any of their
    dots, happens in the page itself. Over it, a line on whoever is followed: what they lead, or what they're best at. cols: [(key, stat, a few words on it)]; rows: [(player, maps, {key: (value or None, text)})]; tm: their
    teams, when it's one game. lows: stats where less is better (the least to the right); plain: ones that are neither (the most to the right, no places)."""
    kd = cols[0][0]
    rows = sorted(rows, key=lambda r: (r[1] < SMALL and not all_small(x[1] for x in rows), -(r[2].get(kd, (None,))[0] or 0), r[0]))
    N, many_, tm = len(cols), all_small(n for _, n, _ in rows), tm or {}
    lanes = ""
    ranks: dict = {i: [] for i in range(len(rows))}     # player -> [(place, how many, the stat)], in the lanes' order
    at: dict = {}                                       # (lane, player) -> (0 to 1, moved by on a computer, on a phone)
    for j, (c, name, sub_) in enumerate(cols):
        have = [(i, r[2][c][0]) for i, r in enumerate(rows) if r[2].get(c, (None,))[0] is not None]
        lo, hi = min((v for _, v in have), default=0), max((v for _, v in have), default=1); span = (hi - lo) or 1
        less = c in lows
        xs = [((hi - v) if less else (v - lo)) / span if hi > lo else .5 for _, v in have]
        big, small = _swarm(xs, 372, 27, 18), _swarm(xs, 316, 25, 17)
        place = {} if c in plain else {i: 1 + sum(v < w if less else v > w for _, v in have) for i, w in have}
        same_ = Counter(place.values()); at_ = {i: f"{'T' if same_[k] > 1 else '#'}{k} of {len(have)}" for i, k in place.items()}          # (T1: two or more share it)
        if len(have) > 1 and hi > lo:
            for i, k in place.items():
                ranks[i].append((k, len(have), name, same_[k] > 1))
        mean = sum(v for _, v in have) / max(len(have), 1)
        avg = ((hi - mean) if less else (mean - lo)) / span if have and hi > lo else None
        dots = ""
        for (i, _), x, q, z in zip(have, xs, big, small):
            p, n, V = rows[i]; at[(j, i)] = (x, q, z)
            dots += (f"<label class='gf-d p{i}{' few' if n < SMALL and not many_ else ''} cb-tap' style='--f:{x:.4f}; --x:{q[0]}px; --y:{q[1]}px; --xp:{z[0]}px; --yp:{z[1]}px{f'; --t:{team_col()[tm[p]]}' if p in tm else ''}'>"
                     f"<input type='radio' name='{key}' value='{i}' tabindex='-1'><span data-sc>{p[:2].upper()}</span>{ui.tip(p, f'{name}: {V[c][1]}' + (f' · {at_[i]}' if i in place else ''))}</label>")
        nums = "".join(f"<span class='gf-v p{i}'><b data-sc>{r[2][c][1] if c in r[2] else '—'}</b><i>{at_.get(i, '')}</i></span>" for i, r in enumerate(rows))
        lanes += (f"<div class='gf-r'><div class='gf-n'><b>{name}</b><span>{sub_}</span></div><div class='gf-l'><u></u>" + (f"<s style='--f:{avg:.4f}'>{'<em>Avg</em>' if not j else ''}</s>" if avg is not None else "") + f"{dots}</div><div class='gf-vs'>{nums}</div></div>")
    say = ""
    for i, (p, n, _) in enumerate(rows):
        R = ranks[i]; led = [q[2] for q in R if q[0] == 1]; tied_ = sum(q[3] for q in R if q[0] == 1); few_ = n < SMALL and not many_
        if not R:
            continue
        if led:
            t = f"<b>{p}</b> {'leads' if not tied_ else 'shares the lead in' if tied_ == len(led) else 'leads or shares'} <b>{len(led)} of the {len(R)}</b>" + (f": {' and '.join(led)}" if len(led) < 3 and len(R) > len(led) else "")
        else:
            k, m, s, _ = min(R, key=lambda r: r[0]); same = [q[2] for q in R if q[0] == k]
            t = f"<b>{p}</b> is best at <b>{' and '.join(same[:2])}</b>, #{k} of {m}" if len(same) < 3 else f"<b>{p}</b> is <b>#{k} of {m}</b> in {'all' if len(same) == len(R) else f'{len(same)} of the'} {len(R)}"
        say += f"<div class='gf-say p{i}'>{read([t + (f', from only {n} map' + ('s' if n != 1 else '') if few_ else '') + '.']).replace(' cb-rise', '')}</div>"
    svg = ""
    for cls, W, H, mid, k in (("gf-pc", 372, 66, 33, 1), ("gf-ph", 316, 88, 60, 2)):
        paths = ""
        for i in range(len(rows)):
            pts = [(1000 * (at[(j, i)][0] + at[(j, i)][k][0] / W), j * H + mid + at[(j, i)][k][1]) for j in range(N) if (j, i) in at]
            if len(pts) > 1:
                paths += f"<path class='p{i}' d='M{pts[0][0]:.0f} {pts[0][1]:.1f}" + "".join(f"C{a[0]:.0f} {a[1] + H * .5:.1f} {b[0]:.0f} {b[1] - H * .5:.1f} {b[0]:.0f} {b[1]:.1f}" for a, b in zip(pts, pts[1:])) + "' pathLength='1'/>"
        svg += f"<svg class='{cls}' viewBox='0 0 1000 {N * H}' preserveAspectRatio='none' aria-hidden='true'>{paths}</svg>"
    who = "".join(f"<label class='p{i}'><input type='radio' name='{key}' value='{i}'><span>{f'<i style=background:{team_col()[tm[p]]}></i>' if p in tm else ''}{p}{f'<small>{n}</small>' if not many_ and len({r[1] for r in rows}) > 1 else ''}</span></label>" for i, (p, n, _) in enumerate(rows))
    on = lambda i, x: f".gf:has(input[value='{i}']:checked) {x}" + (f", .gf:not(:has(input:checked)) {x}" if not i else "")  # noqa: E731
    pick = "".join(f"{on(i, f'.gf-w .p{i} span')} {{ background:{ui.INK}; border-color:{ui.INK}; color:{ui.BG}; font-weight:600; position:relative; }}"
                   f"{on(i, f'.gf-d.p{i}')} {{ background:{ui.BLUE}; border-color:{ui.BLUE}; color:{ui.on(ui.BLUE)}; z-index:3; transform:translate(-50%, -50%) scale(1.16); opacity:1; }}"
                   f"{on(i, f'.gf-say.p{i}')} {{ display:block; }}{on(i, f'.gf-v.p{i}')} {{ display:flex; }}{on(i, f'svg path.p{i}')} {{ opacity:1; animation:gfDraw .7s ease; }}" for i in range(len(rows)))
    css = (f"<style>.gf {{ position:relative; }} .gf-say {{ display:none; }} .gf-w {{ display:flex; flex-wrap:wrap; margin-bottom:16px; }} .gf-w label {{ position:relative; cursor:pointer; margin:0 -1px -1px 0; }}"
           f" .gf input {{ position:absolute; left:0; top:0; width:1px; height:1px; margin:0; opacity:0; pointer-events:none; }} .gf-w span {{ display:flex; align-items:center; gap:7px; min-height:36px; padding:0 14px; border:1px solid {ui.RULE2}; font-size:14px; }}"
           f" .gf-w span i {{ width:8px; height:8px; }} .gf-w small {{ font-size:11.5px; opacity:.65; }} .gf-w label:hover span {{ border-color:{ui.INK}; position:relative; }} .gf-w label:has(input:focus-visible) {{ outline:2px solid {ui.INK}; outline-offset:2px; z-index:2; }}"
           f" .gf-b {{ position:relative; border-top:1px solid {ui.RULE2}; }} .gf-r {{ display:grid; grid-template-columns:172px minmax(0,1fr) 84px; gap:0 16px; align-items:center; height:66px; box-sizing:border-box; border-bottom:1px solid {ui.RULE}; }}"
           f" .gf-n b {{ display:block; font-size:15px; font-weight:600; line-height:1.25; }} .gf-n span {{ display:block; font-size:12.5px; line-height:1.3; color:{ui.MUTED}; margin-top:2px; }}"
           f" .gf-l {{ position:relative; height:100%; }} .gf-l u {{ position:absolute; left:0; right:0; top:50%; height:1px; background:{ui.RULE2}; }}"
           f" .gf-l s {{ position:absolute; top:12px; bottom:12px; left:calc(14px + (100% - 28px) * var(--f)); width:0; border-left:1px dashed {ui.MUTED}; text-decoration:none; }} .gf-l em {{ position:absolute; top:-12px; left:0; transform:translateX(-50%); font-style:normal; font-size:10.5px; line-height:1; color:{ui.MUTED}; }}"
           f" .gf-d {{ position:absolute; left:calc(14px + (100% - 28px) * var(--f) + var(--x)); top:calc(50% + var(--y)); width:26px; height:26px; box-sizing:border-box; border-radius:50%; transform:translate(-50%, -50%); display:flex; align-items:center; justify-content:center; cursor:pointer;"
           f" background:{ui.PANEL}; border:1.5px solid var(--t, {ui.STEEL}); color:{ui.INK}; font-size:10px; font-weight:600; letter-spacing:.2px; z-index:1; transition:transform .2s, background .2s, border-color .2s, color .2s; }} .gf-d:hover {{ border-color:{ui.INK}; z-index:4; }} .gf-d.few {{ border-style:dashed; opacity:.62; }}"
           f" .gf-vs {{ text-align:right; }} .gf-v {{ display:none; flex-direction:column; align-items:flex-end; }} .gf-v b {{ font-size:21px; font-weight:300; line-height:1.1; font-variant-numeric:tabular-nums; }} .gf-v i {{ font-style:normal; font-size:12px; color:{ui.MUTED}; margin-top:3px; }}"
           f" .gf svg {{ position:absolute; pointer-events:none; overflow:visible; top:0; left:calc(188px + 14px); width:calc(100% - 288px - 28px); height:100%; }} .gf svg path {{ fill:none; stroke:{ui.BLUE}; stroke-width:2.4; vector-effect:non-scaling-stroke; opacity:0; transition:opacity .25s; }} .gf .gf-ph {{ display:none; }}"
           f" @keyframes gfDraw {{ from {{ stroke-dasharray:1 3; stroke-dashoffset:1; }} to {{ stroke-dasharray:1 3; stroke-dashoffset:0; }} }} {pick}"
           " @media (max-width:640px) { .gf-w span { min-height:34px; padding:0 11px; font-size:13.5px; } .gf-r { grid-template-columns:minmax(0,1fr) auto; grid-template-rows:34px 54px; gap:0 10px; height:88px; align-items:end; } .gf-l { grid-column:1 / -1; grid-row:2; height:54px; } .gf-vs { grid-column:2; grid-row:1; }"
           " .gf-n, .gf-vs { position:relative; z-index:5; text-shadow:0 0 3px BG, 0 0 3px BG, 0 0 6px BG; pointer-events:none; } .gf-n { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; } .gf-n b { display:inline; font-size:14.5px; } .gf-n span { display:inline; margin-left:7px; font-size:12px; } .gf-v { flex-direction:row; align-items:baseline; gap:7px; } .gf-v b { font-size:18px; } .gf-l em { display:none; } .gf-l s { top:8px; bottom:8px; }"
           " .gf-d { left:calc(14px + (100% - 28px) * var(--f) + var(--xp)); top:calc(26px + var(--yp)); width:24px; height:24px; font-size:9.5px; } .gf-l u { top:26px; } .gf .gf-pc { display:none; } .gf .gf-ph { display:block; left:14px; width:calc(100% - 28px); } }"
           " @media (prefers-reduced-motion:reduce) { .gf svg path { animation:none !important; } }</style>").replace("3px BG", f"3px {ui.BG}").replace("6px BG", f"6px {ui.BG}")
    return f"{css}<div class='gf' data-nocu data-cbd='{_plain(key + ' '.join(r[0] for r in rows))}'>{say}{note}<div class='gf-w' role='radiogroup' aria-label='Follow a player'>{who}</div><div class='gf-b'>{svg}{lanes}</div></div>"


def heat_table(cols, rows, uid, tm: dict, lows=(), min_width=760, plain=(), tips=None):
    """The Standings full table: rows [(player, maps, {col: (value, text)})], each stat column shaded by rank. Rows
    from fewer than SMALL maps are faded (the legend says so). cols: [(key, label)]; lows: lower is better.
    tips: {col: what the column means}: hovering or tapping a cell shows the player's number with that meaning."""
    body = []
    for ri, (p, n, vals) in enumerate(rows):
        faded = n < SMALL
        row = [{"v": f"<span style='display:inline-flex; align-items:center'>{pname(p, tm)}</span>", "w": 600}, str(n)]
        for k, *_ in cols:
            v, txt = vals.get(k, (None, "—"))
            cell = {"v": txt}
            if tips and k in tips and v is not None:
                head_ = f"{p} · {next(c[1] for c in cols if c[0] == k)}: " + re.sub(r"<[^>]+>", "", re.sub(r"<div class='mx'.*?</div>", "", str(txt)))
                cell["v"] = (f"<span class='cb-tap' tabindex='0' style='display:block; position:relative'>{txt}"
                             f"{ui.tip(head_, tips[k], align='r', below=ri < 3)}</span>")
            col = [r[2][k][0] for r in rows if r[2].get(k, (None,))[0] is not None]  # noqa: B023
            if v is not None and len(col) >= 2 and k not in plain:
                fr = (sum(1 for x in col if x < v) + (sum(1 for x in col if x == v) - 1) / 2) / max(len(col) - 1, 1)
                cell["bg"], cell["fg"] = ui.shade(1 - fr if k in lows else fr, faded)
            row.append(cell)
        body.append(row)
    hdr = [("Player", "left"), ("Maps", "right")] + [(c[1], c[2] if len(c) > 2 else "right") for c in cols]
    if _DRAW.exploring:
        min_width = min(min_width, 600)
    return (f"<div style='margin-top:{FIG_TOP - 8}px'>" + fit_table(hdr, body, uid, maps_at=1, min_width=min_width, cell_pad="9px 6px" if _DRAW.exploring else "9px 8px") + "</div>"
            + ui.legend([("".join(ui.swatch(c, 14, 12) for c in ui.pal()["ramp"]), "Lowest → highest"),
                         (ui.swatch(ui.mix(ui.ramp(.5), ui.BG, .65)), f"Faded: fewer than {SMALL} VOD maps")]))


def shaded_table(hdr, rows, shade, uid, min_width=760, lows=()):
    """Any table in the heat tables' style: hdr [(label, align)], rows of cells, each a plain string or (value, text);
    the columns in `shade` get every cell coloured by its rank in that column (lows: lower is better), the same ramp
    as the player heat tables, so every table on the page reads the same way."""
    body = []
    for r in rows:
        row = []
        for j, c in enumerate(r):
            v, txt = c if isinstance(c, tuple) else (None, c)
            cell = {"v": txt, "w": 600} if j == 0 else {"v": txt}
            if j in shade and v is not None:
                col = [x[j][0] for x in rows if isinstance(x[j], tuple) and x[j][0] is not None]
                if len(col) >= 2:
                    fr = (sum(1 for x in col if x < v) + (sum(1 for x in col if x == v) - 1) / 2) / max(len(col) - 1, 1)
                    cell["bg"], cell["fg"] = ui.shade(1 - fr if j in lows else fr, False)
            row.append(cell)
        body.append(row)
    if _DRAW.exploring:
        min_width = min(min_width, 600)
    return (f"<div style='margin-top:{FIG_TOP - 8}px'>" + fit_table(hdr, body, uid, min_width=min_width, cell_pad="9px 8px") + "</div>")


def seq(n: int) -> list[str]:
    """n steps of the app's ramp for ordered parts of one bar (close → long, early → late): light to dark."""
    return [ui.ramp(0.3 + 0.7 * i / max(n - 1, 1)) for i in range(n)]


def share_order(parts_of):
    """A sort key for share bars: biggest first part first, ties (as shown, to the whole percent) broken by the second
    part, then the third, so the bars step down cleanly. parts_of(p) -> the parts' values."""
    def key(p):
        v = list(parts_of(p)); t = sum(v) or 1
        return tuple(-round(100 * x / t) for x in v)
    return key


def stack_rows(rows, parts: list[str], tm: dict, name_w: int = 150, right_w: int = 52, counts=None, full: bool = False, keep_right: bool = False, cols=None):
    """Bars split into ordered parts: rows [(player, [values], right text, tip, maps)]. Bars are scaled to the biggest
    total; the parts use the ramp light → dark, so their order reads at a glance. counts: {player: [n per part]} written
    on each part (when it's wide enough). full: every bar fills the width (shares), and the right column is dropped
    (unless keep_right). cols: the parts' own colors, when their order isn't light to dark."""
    cs = cols or seq(len(parts))
    if full and not keep_right:
        right_w = 0
    every = all_small(n for *_, n in rows)
    mx = max((sum(v) for _, v, *_ in rows), default=1) or 1
    h = 22 if counts else 12
    out = ""
    for i, (p, vals, right, tp, n) in enumerate(rows):
        d = .15 + min(i, 14) * .06
        tot = (sum(vals) or 1) if full else mx
        cn = (counts or {}).get(p)

        def lab_(j, v, c):
            # the full label (e.g. "12 (35%)") where it fits, just the first part ("12") where that fits, else nothing (the
            # tip has it). The part measures itself (a size container), so this holds at any screen width
            if not cn or not cn[j]:
                return ""
            full = str(cn[j]); short = full.split(" (")[0]
            sty = f"font-size:11px; font-weight:600; color:{ui.on(c)}; white-space:nowrap"
            return (f"<span class='cbn sq sq1' style='{sty}'>{full}</span>"
                    + (f"<span class='cbn sq sq2' style='{sty}'>{short}</span>" if short != full else f"<span class='cbn sq sq2' style='{sty}'>{full}</span>"))
        segs = "".join(f"<div class='cb-gx cb-sq' style='width:{100 * v / tot:.1f}%; background:{c}; animation-delay:{d + j * .1:.2f}s; display:flex; align-items:center; "
                       f"justify-content:center; overflow:hidden'>" + lab_(j, v, c) + "</div>" for j, (v, c) in enumerate(zip(vals, cs)))
        out += (f"<div class='cb-tap cb-sr' tabindex='0' style='display:grid; grid-template-columns:minmax(0,{name_w}px) minmax(0,1fr){f' {right_w}px' if right_w else ''}; align-items:center; gap:10px; min-height:{36 if not counts else 40}px'>"
                f"<span class='n' style='font-size:14px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; display:flex; align-items:center'>{pname(p, tm)}"
                f"{ui.small_sample() if n < SMALL and not every else ''}</span>"
                f"<div class='b' style='display:flex; gap:2px; height:{h}px'>{segs}</div>"
                + (f"<span class='cbn r' style='text-align:right; font-size:14px'>{right}</span>" if right_w else "") + f"{tp}</div>")
    css = ("<style>.cb-sq { container-type: inline-size; } .cb-sq .sq { display: none; }"
           " @container (min-width: 76px) { .cb-sq .sq1 { display: inline; } }"
           " @container (min-width: 28px) and (max-width: 75.98px) { .cb-sq .sq2 { display: inline; } }</style>")
    return (f"<div style='margin-top:{FIG_TOP - 6}px'>{out}</div>"
            + ui.legend([(ui.swatch(c, 14, 12, border=f"1px solid {ui.RULE2}" if c == ui.TRACK else ""), lab) for c, lab in zip(cs, parts)]) + css + SR_CSS)


def impact_colors(sure: float = 1) -> list[str]:
    """Round Impact: a kill, a survival, a traded death, an assist (striped: when it happened is worked out, not seen; fainter the less likely), and nothing."""
    line = ui.mix(ui.TRACK, ui.ramp(.8), .3 + .7 * sure)
    return [ui.ramp(1), ui.ramp(.68), ui.ramp(.4), f"repeating-linear-gradient(135deg, {line} 0 1.5px, {ui.TRACK} 1.5px 4px)", ui.TRACK]


IMPACT_KEY = ["Kill", "Survived", "Traded", "Assist (Estimated)", "None of Them"]


def impact_rows(S: dict, order: list, tm: dict) -> str:
    """Round Impact, a bar a player: the rounds split by what counted (a round counts once: a kill first, then a survival, then a traded death)."""
    rows, cn = [], {}
    for p in order:
        v = S[p]; n = int(v["rounds"]); by = [int(v.get(f"by_{w}", 0)) for w in ("kill", "alive", "traded")]; helped = v.get("by_assist", 0); left = n - sum(by)
        cn[p] = [str(x) if x else "" for x in by] + ["", str(left) if left else ""]           # (the last: without a kill, a survival or a trade, assists or not)
        say = [f"{lab}: {x}" for lab, x in zip(("With a kill", "Survived without one", "Died without one, but was traded"), by)] + [
            f"None of those: {left}" + (f", with an assist in about {helped:.1f}" if helped >= .05 else "")]; by += [helped, left - helped]
        rows.append((p, by, f"<b style='font-weight:600'>{round(100 * v['impact'] / n)}%</b>",
                     ui.tip(f"{p} · {n} rounds", *say, align="l"), SMALL))
    return stack_rows(rows, IMPACT_KEY, tm, right_w=48, counts=cn, full=True, keep_right=True, cols=impact_colors())


def impact_grid(rounds: list[dict], order: list, tm: dict) -> str:
    """Round Impact on one map: a row a player, a column a round, each square what they did in it (the number is their kills)."""
    cs = dict(zip(("kill", "alive", "traded", "assist", None), impact_colors())); say = {"alive": "Survived without a kill", "traded": "Died, and was traded", None: "Died without a kill or a trade"}
    n = len(rounds); head = "".join(f"<span style='text-align:center'>{r['n']}</span>" for r in rounds); out = ""
    for p in order:
        did = [r["did"].get(p) for r in rounds]; yes = sum(1 if d["as"] else d.get("assist", 0) for d in did if d); of = sum(1 for d in did if d); cells = ""
        for i, (r, d) in enumerate(zip(rounds, did)):
            if d is None:
                cells += "<span style='text-align:center; color:inherit'>–</span>"; continue
            what = (f"{d['kills']} kill{'' if d['kills'] == 1 else 's'}" + (", and survived" if d["alive"] else ", then traded" if d["traded"] else "")) if d["kills"] else say[d["as"]]
            odds = d.get("assist", 0) if d["as"] is None else 0; maybe = odds >= .1; bg = impact_colors(odds)[3] if maybe else cs[d["as"]]
            what += (". An assist" if odds > .995 else f". Maybe an assist: {round(100 * odds)}% likely") if maybe else ""
            edge = f"box-shadow:inset 0 0 0 1px {ui.RULE};" if d["as"] is None else ""
            tp = ui.tip(f"{p} · Round {r['n']}", what, align="l" if i < n / 3 else "r" if i > 2 * n / 3 else "")
            cells += (f"<span class='cb-tap cb-gy' tabindex='0' style='display:flex; align-items:center; justify-content:center; height:30px; background:{bg}; color:{ui.on(cs[d['as']])}; {edge} "
                      f"font-size:13px; font-weight:600; animation-delay:{.1 + i * .03:.2f}s'>{d['kills'] or ''}{tp}</span>")
        out += (f"<span class='n' style='font-size:14px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; align-self:center'>{pname(p, tm)}</span>{cells}"
                f"<b class='cbn' style='text-align:right; font-size:14px; font-weight:600; align-self:center'>{f'{round(100 * yes / of)}%' if of else '—'}</b>")
    return (f"<style>.fk-imp {{ grid-template-columns:120px repeat(var(--n), minmax(0,1fr)) 42px; }} @media (max-width: 640px) {{ .fk-imp {{ grid-template-columns:auto repeat(var(--n), minmax(0,1fr)) 38px; }} .fk-imp .n {{ padding-right:5px; }} }}</style>"
            f"<div class='cb-fig fk-imp' style='--n:{n}; display:grid; gap:3px; margin-top:{FIG_TOP - 6}px'>"
            f"<span></span><span style='display:contents; font-size:12px; color:{ui.MUTED}'>{head}</span><span></span>{out}</div>"
            + ui.legend([(ui.swatch(c, 14, 12, border=f"1px solid {ui.RULE2}" if c == ui.TRACK else ""), lab) for c, lab in zip(impact_colors(), ["Kill (How Many)", *IMPACT_KEY[1:3], "Maybe an Assist", IMPACT_KEY[4]])]))


# ---------------------------------------------------------------- minimaps
@st.cache_data(show_spinner=False, max_entries=64)
def _crop_box(img_b64: str, W: int, Hh: int) -> tuple[float, float, float, float]:
    """The map itself inside the minimap picture: where its bright outline is, with a little margin."""
    try:
        from PIL import Image
        a = np.asarray(Image.open(io.BytesIO(base64.b64decode(img_b64))).convert("L"))
        ys, xs = np.where(a > 170)
        if len(xs) < 200:
            raise ValueError
        sx, sy = a.shape[1] / W, a.shape[0] / Hh
        x0, x1 = np.percentile(xs, [0.5, 99.5]) / sx; y0, y1 = np.percentile(ys, [0.5, 99.5]) / sy
        pad = 16
        return max(0.0, x0 - pad), min(float(W), x1 + pad), max(0.0, y0 - pad), min(float(Hh), y1 + pad)
    except Exception:
        return 0.0, float(W), 0.0, float(Hh)


def learn_maps(ms: list[dict]) -> None:
    """Sentry was drawn from its callout sheet: line such maps up with the minimap from the hills and bomb sites of
    the VODs at hand (once, then again only when there are more of them)."""
    for name in {m["map"] for m in ms}:
        if CM.needs(name):
            here = [m for m in ms if m["map"] == name]
            key = tuple(sorted(m["id"] for m in here))
            CM.learn(name, key, F.hill_map([m for m in here if m["mode"] == "HP"], name), F.site_spots([m for m in here if m["mode"] == "SND"], name))
    for name in {m["map"] for m in ms if m["mode"] == "HJ"}:
        key = tuple(sorted(m["id"] for m in ms if m["map"] == name and m["mode"] == "HJ"))
        if (STATIONS.get(name) or (None,))[0] != key:
            if name not in F.STATION_AT:                      # a map's first Hijack VOD: its stations, off the picture it left
                try:
                    pic = data.vod_minimap(name, "HJ")
                    if pic and pic.get("img"):
                        F.find_stations(name, base64.b64decode(pic["img"]))
                except Exception:
                    pass                                      # (then from where the carries ended, as below)
            STATIONS[name] = (key, F.hj_stations(ms, name) or (STATIONS.get(name) or (None, {}))[1])


STATIONS: dict = {}      # {map: (the VODs they came from, {"Alpha": (x, y), "Bravo": (x, y)})}: Hijack's two stations


def stations(name: str) -> dict:
    return (STATIONS.get(name) or (None, {}))[1]


def station_marks(fig, name: str, on=None) -> None:
    """Hijack's two stations on a map, named. on: only this one stands out."""
    for nm, (x, y) in stations(name).items():
        a = 1 if on in (None, nm) else .45
        fig.add_scatter(x=[x], y=[y], mode="markers+text", text=[nm], textposition="top center", showlegend=False, hoverinfo="skip",
                        textfont=dict(color=ui.rgba(M.ink, a), size=11.5, family=f"{ui.FONT}, cbnst"),
                        marker=dict(symbol="square", size=17, color=ui.rgba(M.halo, .8 * a), line=dict(width=2, color=ui.rgba(M.ink, a))))


def has_map(name: str | None, mode: str) -> bool:
    """Is there a map to draw on: the app's own drawing, or the picture a VOD left."""
    return bool(name) and (CM.art(name) is not None or bool(data.vod_minimap(name, mode)))


@st.cache_data(show_spinner=False, max_entries=16)
def _light(img_b64: str) -> str:
    """A VOD's minimap picture for the light theme: the same map drawn dark on light."""
    try:
        from PIL import Image
        im = np.asarray(Image.open(io.BytesIO(base64.b64decode(img_b64))).convert("L"), np.float32)
        t = np.clip((im - 60) / 150, 0, 1)[..., None]
        lo, hi = (np.array([int(CM.LIGHT[k][i:i + 2], 16) for i in (1, 3, 5)], np.float32) for k in ("floor", "edge"))
        out = io.BytesIO()
        Image.fromarray((lo + (hi - lo) * t).astype(np.uint8)).save(out, "PNG")
        return base64.b64encode(out.getvalue()).decode()
    except Exception:
        return img_b64


def _source(pic: dict) -> str:
    """The address of a VOD's minimap picture, light or dark with the theme."""
    if not ui.is_dark():
        return f"data:image/png;base64,{_light(pic['img'])}"
    return f"data:image/{'jpeg' if pic.get('type') == 'jpeg' else 'png'};base64,{pic['img']}"


def _name_sets(a: dict, mode: str, box, px_w: float, pins=()) -> list[dict]:
    """The callouts' names for a chart's map: the ones that fit on a computer, and the ones that fit on a phone (K.plot shows
    one set or the other). pins: [(name, x, y)], where the hills or sites really were."""
    at = {n: (x, y) for n, x, y in pins}
    kinds = "P" if mode == "HP" else "AB" if mode == "SND" else ""
    spots = [(p, n, *at.get(p, (x, y))) if p and p[0] in kinds else (p, n, x, y) for p, n, x, y in a["spots"]]
    spots += [(n, "", x, y) for n, x, y in pins if all(p != n for p, *_ in spots)]
    shown = [p for p, *_ in spots if p and p[0] in kinds]
    out = []
    for cls, w, fs in (("cbnd", px_w, 12), ("cbnp", min(px_w, 361), 9.5)):
        k = (box[2] - box[0]) / max(w, 1)
        # Hijack: clear of the two stations and the names over them
        busy = [q for nm, (x, y) in (stations(a["name"]) if mode == "HJ" else {}).items() for q in ((x, y, 21, 21), (x, y - 17 * k, 8 * len(nm), 15))]
        L = CM.layout({**a, "spots": spots}, w, fs, pins=shown, pin_d=20 / fs, box=box, busy=busy, nudge=bool(busy))
        out.append(dict(x=[q["x"] + q["dx"] * k for q in L], y=[q["y"] + q["off"] * k for q in L], text=[q["t"] for q in L], size=[round(fs * q["s"], 1) for q in L], cls=cls))
    return out


def minimap(name: str | None, mode: str, height: int = MAP_H, width: int = 880, names: bool = True):
    """A Plotly figure with the map under it (the app's own drawing with its callouts; for a map that isn't drawn yet, the
    picture its VOD left), centred in its frame, or None if there's neither. Every map is drawn the same way: as wide as the
    space (`width`, about the page's width by default) allows, but never taller than `height`, so a wide map fills the
    width and a tall one the height, with no empty band above or below. Returns (fig, w, h) in the picture's pixels."""
    a = CM.art(name)
    if a:
        W, Hh = CM.PIC
        x0, y0, x1, y1 = a["box"]; x0, x1, y0, y1 = x0 - 5, x1 + 5, y0 - 5, y1 + 5
        asp = (x1 - x0) / max(y1 - y0, 1); h_ = int(max(220, min(height, width / asp)))
        fig = go.Figure()
        fig.add_layout_image(source=CM.picture(a), xref="x", yref="y", x=0, y=0, sizex=W, sizey=Hh, sizing="stretch", layer="below", opacity=1)
        ui.plotly_layout(fig, height=h_)
        fig.update_xaxes(range=[x0, x1], visible=False, fixedrange=True)          # (plot() gives it a box of exactly this shape)
        fig.update_yaxes(range=[y1, y0], visible=False, fixedrange=True)
        fig.update_layout(hoverlabel=dict(bgcolor=ui.INK, font_color=ui.PANEL), margin=dict(l=0, r=0, t=0, b=0), meta={"cbmm": [asp, h_], "cbart": True})
        if names:                                          # they go down first, so anything drawn after lies over them
            box, px_w = (x0, y0, x1, y1), min(width, h_ * asp, 669 if _DRAW.exploring else width)
            for q in _name_sets(a, mode, box, px_w):
                fig.add_scatter(x=q["x"], y=q["y"], mode="text", text=q["text"], hoverinfo="skip", showlegend=False,
                                textfont=dict(color=M.ink, size=q["size"], family=f"{ui.FONT}, {q['cls']}"))
            fig.layout.meta = {**fig.layout.meta, "cbnames": [name, mode, box, px_w]}
        if mode == "HJ" and names:
            station_marks(fig, name)
        return fig, W, Hh
    pic = data.vod_minimap(name, mode) if name else None
    if not pic:
        return None, 0, 0
    W, Hh = pic.get("w") or 630, pic.get("h") or 372
    x0, x1, y0, y1 = _crop_box(pic["img"], W, Hh)
    fig = go.Figure()
    fig.add_layout_image(source=_source(pic), xref="x", yref="y", x=0, y=0,
                         sizex=W, sizey=Hh, sizing="stretch", layer="below", opacity=1)
    ui.plotly_layout(fig, height=int(max(220, min(height, width * (y1 - y0) / max(x1 - x0, 1)))))
    fig.update_xaxes(range=[x0, x1], visible=False, fixedrange=True)
    fig.update_yaxes(range=[y1, y0], visible=False, fixedrange=True)
    fig.update_layout(hoverlabel=dict(bgcolor=ui.INK, font_color=ui.PANEL), margin=dict(l=0, r=0, t=0, b=0),
                      meta={"cbmm": [(x1 - x0) / max(y1 - y0, 1), int(max(220, min(height, width * (y1 - y0) / max(x1 - x0, 1))))],
                            "cbv": pic.get("v") or 1, "cbpic": [name, mode]})
    return fig, W, Hh


def map_svg(name: str | None, mode: str, hills=None, sites=None, height: int = 200, cls: str = "", fit: float | None = None) -> str:
    """The map as a picture for HTML (the game card, thumbnails): the app's own drawing, or for a map that isn't drawn yet the picture its VOD left, cropped to the map, at most `height` tall,
    with Hardpoint's hills (rings named P1…, the game's own faint circles covered) or SnD's sites marked. Hijack's
    stations are in the picture itself. '' when no picture is saved yet. fit: the box's width / height: the view
    widens (or deepens) around the map to that shape, so the picture fills a fixed box with nothing stretched."""
    a = CM.art(name, loose=True)
    if a:
        x0, y0, x1, y1 = a["box"]
        return (f"<div class='{cls}' style='width:100%; max-width:{height * (fit or (x1 - x0) / max(y1 - y0, 1)):.0f}px; margin:0 auto'>"
                + CM.html(a, mode=mode if mode in ("HP", "SND") else None, w=(240, 170), fs=(9.5, 8.5), names=False, hills=hills, sites=sites, fit=fit, label=f"{name} minimap",
                          chips=[(x, y, nm, "ink", False, "") for nm, (x, y) in stations(name).items()] if mode == "HJ" else []) + "</div>")
    pic = data.vod_minimap(name, mode) if name else None
    if not pic:
        return ""
    W, Hh = pic.get("w") or 630, pic.get("h") or 372
    x0, x1, y0, y1 = _crop_box(pic["img"], W, Hh)
    if fit:
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        w_, h_ = x1 - x0, y1 - y0
        if w_ / max(h_, 1) < fit:
            w_ = min(h_ * fit, W)
            h_ = min(h_, w_ / fit)
        else:
            h_ = min(w_ / fit, Hh)
            w_ = min(w_, h_ * fit)
        cx = min(max(cx, w_ / 2), W - w_ / 2); cy = min(max(cy, h_ / 2), Hh - h_ / 2)
        x0, x1, y0, y1 = cx - w_ / 2, cx + w_ / 2, cy - h_ / 2, cy + h_ / 2
    src, marks = _source(pic), ""
    if hills:
        covers = _hill_covers(pic["img"], W, Hh, tuple(tuple(c["spot"]) for c in hills)) if (pic.get("v") or 1) < CLEAN_V else [None] * len(hills)
        for c, cv in zip(hills, covers):
            if cv:
                marks += f"<circle cx='{cv[0]:.1f}' cy='{cv[1]:.1f}' r='{cv[2]:.1f}' fill='{_floor(cv[3])}'/>"
        for c in hills:
            x, y = c["spot"]
            marks += (f"<circle cx='{x:.1f}' cy='{y:.1f}' r='{ZONE_R}' fill='{ui.rgba(M.halo, .6)}' stroke='{M.ink}' stroke-width='2'/>"
                      f"<text x='{x:.1f}' y='{y + 4:.1f}' text-anchor='middle' font-size='11' font-weight='600' fill='{M.ink}' font-family='{ui.FONT}'>{c['name']}</text>")
    vw, vh = x1 - x0, y1 - y0
    # the picture as an <img> (pages strip pictures embedded in SVG), scaled and shifted so only the map shows, with the
    # markers in an SVG laid over it in the picture's own units
    img = (f"<img src='{src}' alt='' style='position:absolute; left:{-100 * x0 / vw:.3f}%; top:{-100 * y0 / vh:.3f}%; "
           f"width:{100 * W / vw:.3f}%; height:{100 * Hh / vh:.3f}%; max-width:none; display:block'>")
    over = (f"<svg viewBox='{x0:.1f} {y0:.1f} {vw:.1f} {vh:.1f}' preserveAspectRatio='none' "
            f"style='position:absolute; inset:0; width:100%; height:100%'>{marks}</svg>") if marks else ""
    return (f"<div class='{cls}' role='img' aria-label='{name} minimap' style='position:relative; overflow:hidden; width:100%; max-width:{height * vw / max(vh, 1):.0f}px; "
            f"aspect-ratio:{vw / max(vh, 1):.4f}; margin:0 auto; background:{M.floor}'>{img}{over}</div>")


def _floor(c: str) -> str:
    """A patch of a VOD picture's floor, as it looks in this theme (the light one has it light)."""
    return c if ui.is_dark() else CM.LIGHT["floor"]


def no_map(top: int = 12) -> str:
    return ui.empty_box("No Minimap Picture for This Map", "It's saved with the first VOD attached on this map.", top)


def glow(fig, pts, colour: str, tight: bool = False, sigma: float | None = None, top: float | None = None, power: float = 0.5) -> float:
    """Time spent somewhere as a glow: clear where nobody went, strongest where they were most. tight: a narrower glow that
    stays on the spots players actually crossed (never spilling past them, or off the map), so lines drawn over it
    still read."""
    if len(pts) < (1 if top else 5):
        return 0.0
    W = fig.layout.images[0].sizex; Hh = fig.layout.images[0].sizey
    nx, ny = 126, int(126 * Hh / W)
    z, _, _ = np.histogram2d([p[1] for p in pts], [p[0] for p in pts], bins=[ny, nx], range=[[0, Hh], [0, W]])
    raw = z.copy()
    sig = sigma if sigma else 1.3 if tight else 2.2
    k = np.exp(-0.5 * (np.arange(-6, 7) / sig) ** 2); k /= k.sum()
    z = np.apply_along_axis(lambda r_: np.convolve(r_, k, "same"), 1, z)
    z = np.apply_along_axis(lambda c_: np.convolve(c_, k, "same"), 0, z)
    if tight:                                           # only within a couple of cells (about 10 minimap pixels) of a real spot
        near = raw > 0
        for _ in range(2):
            near = near | np.roll(near, 1, 0) | np.roll(near, -1, 0) | np.roll(near, 1, 1) | np.roll(near, -1, 1)
        z = z * near
    zmax = float(z.max())
    z = np.clip(z / (top or zmax or 1), 0, 1) ** power
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    most = (f"rgba({min(r + 70, 255)},{min(g + 70, 255)},{min(b + 70, 255)},0.95)" if ui.is_dark()      # away from the map's own floor
            else ui.rgba(ui.mix(colour, "#0B1428", .3), .95))
    fig.add_heatmap(z=z, x=np.linspace(0, W, nx), y=np.linspace(0, Hh, ny), zsmooth="best", showscale=False, hoverinfo="skip", zmin=0, zmax=1,
                    colorscale=[[0, "rgba(0,0,0,0)"], [0.18, "rgba(0,0,0,0)"], [0.35, f"rgba({r},{g},{b},0.35)"], [0.7, f"rgba({r},{g},{b},0.75)"],
                                [1, most]])
    return zmax


def presence(fig, groups, one: bool = False, r_map: float = 4.5, alpha: float | None = None) -> None:
    """Where players were, drawn the way the VOD report draws it: a soft circle (r_map minimap pixels across the
    radius) for every spot a player was seen, in their colour and almost see-through, so the places they spent the
    most time build up strongest. groups: [(pts, colour)]. one: a single player (a little stronger, as the report
    does). alpha: the circles' opacity (by default it eases off as the spots pile up across many games)."""
    meta = fig.layout.meta if isinstance(fig.layout.meta, dict) else {}
    y_lo, y_hi = sorted(fig.layout.yaxis.range)
    px = (meta.get("cbmm") or [1, MAP_H])[1] / max(y_hi - y_lo, 1)       # screen pixels per minimap pixel
    n = sum(len(p) for p, _ in groups)
    a_ = alpha if alpha is not None else (0.16 if one else 0.1) * min(1.0, (1800 / max(n, 1)) ** 0.35)
    for pts, col in groups:
        if pts:
            fig.add_scatter(x=[q[0] for q in pts], y=[q[1] for q in pts], mode="markers", hoverinfo="skip", showlegend=False,
                            marker=dict(size=max(2 * r_map * px, 4), color=col, opacity=max(a_, 0.035), line=dict(width=0)))


def glow_peak(fig, pts, sigma: float) -> float:
    """The brightest a glow of these spots would get (so two glows can share one scale)."""
    if not pts:
        return 0.0
    W = fig.layout.images[0].sizex; Hh = fig.layout.images[0].sizey
    nx, ny = 126, int(126 * Hh / W)
    z, _, _ = np.histogram2d([p[1] for p in pts], [p[0] for p in pts], bins=[ny, nx], range=[[0, Hh], [0, W]])
    k = np.exp(-0.5 * (np.arange(-6, 7) / sigma) ** 2); k /= k.sum()
    z = np.apply_along_axis(lambda r_: np.convolve(r_, k, "same"), 1, z)
    z = np.apply_along_axis(lambda c_: np.convolve(c_, k, "same"), 0, z)
    return float(z.max())


ROUTE_WARM, ROUTE_COOL = CM.ListByTheme("warm"), CM.ListByTheme("cool")


def route_slider(rts: list[dict], key: str, zero: str) -> list[dict]:
    """The time slider over routes: where everyone was at one moment, counted from the moment each route counts from
    (zero, e.g. "the Hill Coming Up"). Each route is cut at that moment, flagged "now" when it's still going, so it's
    drawn with a ring where the player was then. Routes need "ts" (a time per point). Returns the routes to draw."""
    rts = [r for r in rts if r.get("ts")]
    if not rts:
        return rts
    lo = int(math.floor(min(r["ts"][0] for r in rts))); hi = int(math.ceil(max(r["ts"][-1] for r in rts)))
    if hi - lo < 3:
        return rts
    at = st.slider(f"Seconds From {zero}", lo, hi, hi, key=key, format="%+ds" if lo < 0 else "%ds",
                   help="Slide back to see where everyone was at that moment. Each route draws up to it, with a ring where the player was then.")
    at = int(float(at))
    if at >= hi:
        return rts
    cut = []
    for r in rts:
        k_ = [i for i, t_ in enumerate(r["ts"]) if t_ <= at + 1e-6]
        if k_:
            cut.append({**r, "pts": r["pts"][:k_[-1] + 1] if len(k_) > 1 else r["pts"][:1] * 2, "now": r["ts"][-1] > at + 1e-6})
    return cut


def draw_routes(fig, rts, colour_of, end_of=None, width: float = 2.2, alpha: float = 0.85) -> None:
    """Routes on a minimap, each in its own shade so they tell apart: colour_of(route, i) gives it. Each starts at an
    open circle and ends at a dot (or an ×, when end_of(route) says "x"). Hover a route's ends for who and when."""
    for i, r in enumerate(rts):
        col = colour_of(r, i)
        xs, ys = zip(*r["pts"])
        fig.add_scatter(x=xs, y=ys, mode="lines", line=dict(color=ui.rgba(col, alpha), width=width, shape="spline", smoothing=0.6),
                        hoverinfo="skip", showlegend=False)
        tip = r.get("tip") or r["player"]
        fig.add_scatter(x=[xs[0]], y=[ys[0]], mode="markers", showlegend=False, hovertext=[f"{tip} · start"], hoverinfo="text",
                        marker=dict(symbol=r.get("start_symbol", "circle-open"), size=9, color=col, line=dict(width=2, color=col)))
        e_ = end_of(r) if end_of else "dot"
        if e_ == "now":                        # mid-route at the slider's moment: a bold ring where they are
            fig.add_scatter(x=[xs[-1]], y=[ys[-1]], mode="markers", showlegend=False, hovertext=[f"{tip} · here at that moment"], hoverinfo="text",
                            marker=dict(symbol="circle", size=12, color=col, line=dict(width=2.5, color=M.ring)))
            continue
        x_ = e_ == "x"
        fig.add_scatter(x=[xs[-1]], y=[ys[-1]], mode="markers", showlegend=False, hovertext=[f"{tip} · {r.get('end_tip') or 'end'}"], hoverinfo="text",
                        marker=dict(symbol="x-thin" if x_ else "circle", size=10 if x_ else 8, color=col,
                                    line=dict(width=2.4, color=col) if x_ else dict(width=1, color=M.halo)))


def dots(fig, pts, colour: str, hover=None, size: int = 9, symbol: str = "circle") -> None:
    if not pts:
        return
    line = dict(color=colour, width=2) if symbol.startswith("x") else dict(color=M.halo, width=1)
    fig.add_scatter(x=[p[0] for p in pts], y=[p[1] for p in pts], mode="markers", showlegend=False,
                    marker=dict(symbol=symbol, size=size, color=colour, line=line),
                    hovertext=hover, hoverinfo="text" if hover else "skip")


def fights_on_map(fig, kills, who=None, team=None, teams: bool = True) -> None:
    """Kills and deaths on a minimap: a dot where the killer stood, an × where the player died, a faint line joining them,
    in the killer's (dot) or victim's (×) team colour. who: only this player's kills and deaths; team: only that team's
    kills and deaths. teams: False when they come from several games (who is on which team changes, so the dots are blue and
    the × orange instead). With a lot of them, the marks get smaller and the lines fainter."""
    n = sum(1 for e in kills if e.get("vat"))
    small = 0 if n <= 160 else 1 if n <= 400 else 2
    if not teams:
        both = [e for e in kills if e.get("kat") and e.get("vat") and (who is None or who in (e["k"], e["v"]))]
        lx, ly = [], []
        for e in both:
            lx += [e["kat"][0], e["vat"][0], None]; ly += [e["kat"][1], e["vat"][1], None]
        if lx:
            fig.add_scatter(x=lx, y=ly, mode="lines", line=dict(color=ui.rgba(M.grey, (.45, .28, .16)[small]), width=1), hoverinfo="skip", showlegend=False)
        dd = [e for e in kills if e.get("vat") and e["v"] and (who is None or e["v"] == who)]
        dots(fig, [e["vat"] for e in dd], M.a, [f"{e['v']} died · {ui.mmss(e['t'])}" + (f" · killed by {e['k']}" if e["k"] else "") for e in dd], size=(9, 8, 6)[small], symbol="x-thin")
        kk = [e for e in kills if e.get("kat") and e["k"] and (who is None or e["k"] == who)]
        dots(fig, [e["kat"] for e in kk], M.b, [f"{e['k']} killed {e['v'] or '?'} · {ui.mmss(e['t'])}" for e in kk], size=(8, 7, 5)[small])
        return
    for t in (("A", "B") if team is None else (team,)):
        mine = [e for e in kills if e.get("kat") and e.get("vat") and e["kt"] == t and (who is None or who in (e["k"], e["v"]))]
        lx, ly = [], []
        for e in mine:
            lx += [e["kat"][0], e["vat"][0], None]; ly += [e["kat"][1], e["vat"][1], None]
        if lx:
            fig.add_scatter(x=lx, y=ly, mode="lines", line=dict(color=ui.rgba(map_team()[t], (.45, .28, .16)[small]), width=1), hoverinfo="skip", showlegend=False)
    for t in (("A", "B") if team is None else (team,)):
        dd = [e for e in kills if e.get("vat") and e["vt"] == t and (who is None or e["v"] == who)]
        dots(fig, [e["vat"] for e in dd], map_team()[t], [f"{e['v']} died · {ui.mmss(e['t'])}" + (f" · killed by {e['k']}" if e["k"] else "") for e in dd],
             size=(9, 8, 6)[small], symbol="x-thin")
        kk = [e for e in kills if e.get("kat") and e["kt"] == t and (who is None or e["k"] == who)]
        dots(fig, [e["kat"] for e in kk], map_team()[t], [f"{e['k']} killed {e['v'] or '?'} · {ui.mmss(e['t'])}" for e in kk], size=(8, 7, 5)[small])


def fight_keys(names_: dict | None = None, killed: str = "Where players died") -> list:
    """The key for fights_on_map: each team's colour in one game, else blue for the kills and orange for the deaths."""
    if names_:
        return [(dot_key(map_team()[t]) + cross_key(map_team()[t]), names_[t]) for t in ("A", "B") if names_.get(t)]
    return [(dot_key(M.b), "Where kills were made from"), (cross_key(M.a), killed)]


def player_fights(fig, kills, who: str) -> None:
    """One player's fights: their kills (a blue dot where they stood) and their deaths (an orange × where they died), with a
    faint line to the other player in each."""
    kk = [e for e in kills if e.get("kat") and e["k"] == who]
    dd = [e for e in kills if e.get("vat") and e["v"] == who]
    for ee, col in ((kk, M.b), (dd, M.a)):
        lx, ly = [], []
        for e in ee:
            if e.get("kat") and e.get("vat"):
                lx += [e["kat"][0], e["vat"][0], None]; ly += [e["kat"][1], e["vat"][1], None]
        if lx:
            fig.add_scatter(x=lx, y=ly, mode="lines", line=dict(color=ui.rgba(col, 0.4), width=1), hoverinfo="skip", showlegend=False)
    dots(fig, [e["vat"] for e in dd], M.a, [f"{who} died · {ui.mmss(e['t'])}" + (f" · killed by {e['k']}" if e["k"] else "") for e in dd],
         size=10, symbol="x-thin")
    dots(fig, [e["kat"] for e in kk], M.b, [f"{who} killed {e['v'] or '?'} · {ui.mmss(e['t'])}" for e in kk], size=9)


def site_badge(s: str) -> str:
    """A bomb site's letter: outlined, never in a team colour (sites aren't teams)."""
    return (f"<span style='display:inline-flex; align-items:center; justify-content:center; width:22px; height:22px; border:1.5px solid {ui.INK}; "
            f"box-sizing:border-box; color:{ui.INK}; font-size:12px; font-weight:700'>{s}</span>")


def dot_key(c: str) -> str:
    return f"<span style='display:inline-block; flex:none; width:9px; height:9px; border-radius:50%; background:{c}'></span>"


def cross_key(c: str) -> str:
    return f"<span style='font-weight:700; color:{c}; font-size:14px; line-height:1'>×</span>"


def line_key(c: str) -> str:
    return ui.swatch(c, 14, 3)


def map_foot(items) -> str:
    return ui.legend([i for i in items if i[0] or i[1]])


def strong() -> str:
    """How a shaded grid's strongest cells look in this theme: darker on the light theme, lighter on the dark one."""
    return "Lighter" if ui.is_dark() else "Darker"


ZONE_R = 14      # minimap pixels: a hill's (and a bomb site's) label ring: small, so the map around it still reads


def _ring(fig, x, y, r, fill_alpha, line_alpha, cover: str | None = None):
    """A ring drawn in the map's own units, so it sits over the same patch of map at any screen size. It's a trace, so
    whatever is added after it (kills, routes) draws on top. cover: under it, an opaque disc that hides what the minimap
    picture already has there (the game's own A/B badges), in `cover`, the colour of the floor around it."""
    a = np.linspace(0, 2 * np.pi, 49)
    if cover:
        fig.add_scatter(x=x + (r + 4) * np.cos(a), y=y + (r + 4) * np.sin(a), mode="lines", fill="toself", fillcolor=cover,
                        line=dict(width=0, color=cover), hoverinfo="skip", showlegend=False)
    fig.add_scatter(x=x + r * np.cos(a), y=y + r * np.sin(a), mode="lines", fill="toself", fillcolor=ui.rgba(M.halo, fill_alpha),
                    line=dict(color=ui.rgba(M.ink, line_alpha), width=2), hoverinfo="skip", showlegend=False)


def _drawn(fig) -> bool:
    """Is this chart's map the app's own drawing (its pins are the callout map's, and nothing on it needs covering)."""
    return bool((fig.layout.meta if isinstance(fig.layout.meta, dict) else {}).get("cbart"))


def _pins(fig, pts, alpha: float, tips, site: bool) -> None:
    """The callout map's pins on a chart: hills as filled discs, bomb sites as open ones. pts: [(name, x, y)]. They're as big
    on a phone as on a computer, so they always read; alpha under a half: a hill that isn't the one being looked at."""
    a = 1 if alpha >= .5 else .42
    meta = fig.layout.meta
    if meta.get("cbnames"):                                # the names step aside for the pins, now that it's known where those are
        n_, mode, box, px_w = meta["cbnames"]
        put = [*(meta.get("cbpins") or []), *([p[0], float(p[1]), float(p[2])] for p in pts)]
        fig.layout.meta = {**meta, "cbpins": put}
        for tr, q in zip(fig.data[:2], _name_sets(CM.art(n_), mode, box, px_w, put)):
            tr.x, tr.y, tr.text, tr.textfont.size = q["x"], q["y"], q["text"], q["size"]
    fig.add_scatter(x=[p[1] for p in pts], y=[p[2] for p in pts], mode="markers+text", text=[p[0] for p in pts], showlegend=False, hovertext=tips, hoverinfo="text",
                    textfont=dict(color=M.ink if site else M.halo, size=9.5, family=f"{ui.FONT}, cbpin"),
                    marker=dict(size=19, color=ui.rgba(M.halo if site else M.ink, 1 if a == 1 else .5), line=dict(width=1.5, color=ui.rgba(M.ink if site else M.halo, a)), opacity=1))


CLEAN_V = 2      # minimap pictures made this way or later have the game's own hill circles taken out already (no covers)


@st.cache_data(show_spinner=False, max_entries=64)
def _hill_covers(img_b64: str, W: int, Hh: int, spots: tuple) -> list:
    """The game's own faint hill circles baked into a Hardpoint minimap picture, at each hill's spot: [(x, y, r, floor
    colour) or None], in the picture's units. Each is found at its known centre as the ring that's brightest against
    just outside it (radius 12 to 20, the size the game draws them), and is covered by a disc of the floor's colour so it can't show as a ghost
    beside our own marker."""
    try:
        import cv2
        im = cv2.imdecode(np.frombuffer(base64.b64decode(img_b64), np.uint8), cv2.IMREAD_COLOR)
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32)
        sx, sy = g.shape[1] / W, g.shape[0] / Hh
        yy, xx = np.mgrid[:g.shape[0], :g.shape[1]]
        out = []
        for x, y in spots:
            X, Y = x * sx, y * sy
            d = np.hypot(xx - X, yy - Y)
            best = None
            for r in range(12, 21):
                v = g[(d >= r - 1) & (d <= r + 1)].mean() - g[(d >= r + 2.5) & (d <= r + 5)].mean()
                if best is None or v > best[0]:
                    best = (v, r)
            if best[0] < 4:
                out.append(None)
                continue
            r = best[1]
            ring = im[(d >= r + 3) & (d <= r + 8)]
            b_, g_, r_ = np.median(ring, axis=0) if len(ring) else (20, 20, 20)
            out.append((x, y, min(r + 3, 22) / sx, f"#{int(r_):02x}{int(g_):02x}{int(b_):02x}"))
        return out
    except Exception:
        return [None] * len(spots)


def hill_marks(fig, hm, alpha: float = 1.0, size: int = 32, cover: bool = True) -> None:
    """Every hill on a minimap, drawn like the bomb sites: a small white ring with its name (P1…) inside. The game leaves
    a faint circle of its own at each hill in the minimap picture; it's covered (in the floor's colour) so it doesn't
    show as a second marker. alpha below 1 lets kills and lines underneath show through (heatmaps)."""
    if not hm:
        return
    tips = [f"{c['name']} · up {len(c['ups'])} time{'s' if len(c['ups']) != 1 else ''}" for c in hm]
    if _drawn(fig):
        _pins(fig, [(c["name"], *c["spot"][:2]) for c in hm], alpha, tips, False)
        return
    im = fig.layout.images[0] if fig.layout.images else None
    covers = [None] * len(hm)
    meta = fig.layout.meta if isinstance(fig.layout.meta, dict) else {}
    pic = data.vod_minimap(*meta["cbpic"]) if meta.get("cbpic") else None
    if cover and im is not None and pic and (meta.get("cbv") or 1) < CLEAN_V:
        covers = _hill_covers(pic["img"], int(im.sizex), int(im.sizey), tuple(tuple(c["spot"]) for c in hm))
    for c, cv in zip(hm, covers):
        if cv:
            a = np.linspace(0, 2 * np.pi, 49)
            fig.add_scatter(x=cv[0] + cv[2] * np.cos(a), y=cv[1] + cv[2] * np.sin(a), mode="lines", fill="toself", fillcolor=_floor(cv[3]),
                            line=dict(width=0, color=_floor(cv[3])), hoverinfo="skip", showlegend=False)
    for c in hm:
        _ring(fig, c["spot"][0], c["spot"][1], ZONE_R, 0.6 * alpha, alpha)
    fig.add_scatter(x=[c["spot"][0] for c in hm], y=[c["spot"][1] for c in hm], mode="text", text=[c["name"] for c in hm],
                    textfont=dict(color=ui.rgba(M.ink, max(alpha, .6)), size=11, family=ui.FONT), hovertext=tips, hoverinfo="text", showlegend=False)


def radius_ring(fig, x, y, r, colour: str | None = None, label: str = "") -> None:
    """A dashed circle of radius r around (x, y): the area a figure counts (a hill and the ground around it)."""
    colour = colour or M.ink
    a = np.linspace(0, 2 * np.pi, 73)
    fig.add_scatter(x=x + r * np.cos(a), y=y + r * np.sin(a), mode="lines", line=dict(color=ui.rgba(colour, 0.85), width=1.6, dash="dash"),
                    hoverinfo="skip", showlegend=False)
    if label:
        fig.add_scatter(x=[x], y=[y + r + 9], mode="text", text=[label], textfont=dict(color=ui.rgba(colour, 0.95), size=11, family=ui.FONT),
                        hoverinfo="skip", showlegend=False)


@st.cache_data(show_spinner=False, max_entries=32)
def _badges(img_b64: str, W: int, Hh: int) -> list:
    """The game's own round badges baked into a minimap picture (the A and B of Search and Destroy): [(x, y, r)] in the
    picture's units. They're bright rings with a letter, which a circle search finds reliably."""
    try:
        import cv2
        a = np.frombuffer(base64.b64decode(img_b64), np.uint8)
        im = cv2.imdecode(a, cv2.IMREAD_COLOR)
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        c = cv2.HoughCircles(cv2.GaussianBlur(g, (3, 3), 0), cv2.HOUGH_GRADIENT, dp=1, minDist=25, param1=80, param2=18, minRadius=9, maxRadius=20)
        if c is None:
            return []
        sx, sy = g.shape[1] / W, g.shape[0] / Hh
        yy, xx = np.mgrid[:g.shape[0], :g.shape[1]]
        out = []
        for x, y, r in c[0]:
            d = np.hypot(xx - x, yy - y)
            ring = im[(d >= r + 4) & (d <= r + 9)]
            b_, g_, r_ = (np.median(ring, axis=0) if len(ring) else (20, 20, 20))
            out.append((float(x) / sx, float(y) / sy, float(r) / sx, f"#{int(r_):02x}{int(g_):02x}{int(b_):02x}"))   # the floor around it
        return out
    except Exception:
        return []


def site_marks(fig, sites: dict, alpha: float = 1.0) -> None:
    """Bomb sites on a minimap: a white ring, lettered. Where the minimap picture has the game's own badge for that site
    nearby, the ring moves onto it and covers it (one badge per site, not two)."""
    if not sites:
        return
    ks = sorted(sites)
    if _drawn(fig):
        _pins(fig, [(k, *sites[k][:2]) for k in ks], alpha, [f"Site {k}" for k in ks], True)
        return
    im = fig.layout.images[0] if fig.layout.images else None
    near = []
    meta = fig.layout.meta if isinstance(fig.layout.meta, dict) else {}
    pic = data.vod_minimap(*meta["cbpic"]) if meta.get("cbpic") else None
    if im is not None and pic:
        near = _badges(pic["img"], int(im.sizex), int(im.sizey))
    spots = {}
    for k in ks:
        x, y = sites[k]
        b = min(near, key=lambda q: math.hypot(q[0] - x, q[1] - y), default=None)
        if b and math.hypot(b[0] - x, b[1] - y) <= 28:
            spots[k] = (b[0], b[1], max(b[2] + 1, ZONE_R - 1), b[3])
        else:
            spots[k] = (x, y, ZONE_R - 1, None)
    for k in ks:
        x, y, r, cov = spots[k]
        _ring(fig, x, y, r, 0.6 * alpha, alpha, cover=_floor(cov) if cov else None)
    fig.add_scatter(x=[spots[k][0] for k in ks], y=[spots[k][1] for k in ks], mode="text", text=ks,
                    textfont=dict(color=ui.rgba(M.ink, max(alpha, .6)), size=12, family=ui.FONT),
                    hovertext=[f"Site {k}" for k in ks], hoverinfo="text", showlegend=False)


HOW_CLIP = Path(__file__).resolve().parents[2] / "static" / "how_it_works.mp4"


def how_clip() -> str | None:
    """The How It Works clip that ships with the app (scripts/vod_render.py --how writes it), if it's there."""
    return str(HOW_CLIP) if HOW_CLIP.exists() else None


def video(src: str, title: str, *lines, top: int = 56) -> None:
    """A video under a section header, full width: a YouTube link (a map's overlay video), or a file in the app (the How
    It Works clip, which plays on its own, muted and looping, like a moving picture)."""
    ui.html(h2(title, top=top) + intro(*lines) + "<div style='height:14px'></div>")
    with st.container(key=f"cbvid_{abs(hash(src)) % 10 ** 8}"):
        if src.startswith("http"):
            st.video(src)
        else:
            st.video(src, autoplay=True, loop=True, muted=True)


def kpis_html(items, size: int = 38) -> str:
    """The app's big-number row, where a number may carry colour (e.g. each team's number in its team colour)."""
    cells = "".join(f"<div class='cb-kpi cb-rise' style='padding:20px 0 16px'><div class='cb-kpi-n cbn' style='font-weight:300; font-size:{size}px; line-height:1'>{v}</div>"
                    f"<div style='font-size:13px; color:{ui.MUTED}; margin-top:8px'>{lab}</div></div>" for v, lab in items)
    return (f"<div style='display:grid; grid-template-columns:repeat(auto-fit, minmax(max(140px, 22%), 1fr)); column-gap:24px; "
            f"border-top:2px solid {ui.INK}; margin-top:12px'>{cells}</div>")


def pair(a, b, ca: str, cb: str) -> str:
    """"58–36" with each side in its team's colour."""
    return f"<span style='color:{ca}'>{a}</span><span style='color:{ui.MUTED}'>–</span><span style='color:{cb}'>{b}</span>"


# a row that is a name, a bar and a number: side by side on a computer; on a phone the name and the number share a line
# and the bar runs the full width under them (class cb-sr, with the parts marked n, b and r)
SR_CSS = ("<style>.cb-sr .sm { display: none; } @media (max-width: 640px) { .cb-sr { grid-template-columns: minmax(0,1fr) auto !important; gap: 5px 10px !important;"
          " min-height: 0 !important; padding: 7px 0 !important; } .cb-sr > .b { grid-column: 1 / -1; grid-row: 2; } .cb-sr > .r { grid-column: 2; grid-row: 1; }"
          " .cb-sr .sm { display: inline-flex; } }</style>")


def bars(rows, name_w: int = 150, val_w: int = 64) -> str:
    """Labelled bars with a small count under each label, roomy enough that labels never touch:
    rows [(label, sub, value text, frac, colour, tip)]."""
    out = ""
    for i, (lab, subt, val, frac, col, tp) in enumerate(rows):
        out += (f"<div class='cb-tap cb-sr' tabindex='0' style='display:grid; grid-template-columns:{name_w}px minmax(0,1fr) {val_w}px; align-items:center; gap:14px; "
                f"padding:10px 0; border-bottom:1px solid {ui.RULE}'>"
                f"<div class='n'><div style='font-size:15px; font-weight:600; white-space:nowrap'>{lab}</div>"
                f"<div style='font-size:12px; color:{ui.MUTED}; margin-top:2px; white-space:nowrap'>{subt}</div></div>"
                f"<div class='b' style='height:12px; background:{ui.TRACK}'><div class='cb-gx' style='height:12px; width:{max(frac * 100, 1):.1f}%; background:{col}; "
                f"animation-delay:{.15 + i * .07:.2f}s'></div></div>"
                f"<span class='cbn r' style='text-align:right; font-size:16px; font-weight:{600 if col == ui.BLUE else 400}'>{val}</span>{tp}</div>")
    return f"<div style='margin-top:{FIG_TOP - 10}px'>{out}</div>" + SR_CSS


# ---------------------------------------------------------------- the four-view heatmap
VIEW = {"call": "By Callout", "kd": "All Kills & Deaths", "pres": "Where They Played", "routes": "Routes", "zones": "Fight Zones"}


def tall(h: str, mp: str, height: int = 460, pad: int = 0) -> str:
    """A callout map no taller than this, in the middle of its place."""
    x0, y0, x1, y1 = CM.art(mp, loose=True)["box"]
    return f"<div style='max-width:{height * (x1 - x0) / (y1 - y0):.0f}px; margin:{pad}px auto 0'>{h}</div>"


def callout_list(title: str, heads: list, rows: list, none: str = "", first: str = "Callout") -> str:
    """One list for beside a callout map. rows: [(name, [values], tip, bar (0 to 1) or None, colour or None)]; heads: what
    each value is, or [] when it needs no saying; none: said when there are no rows."""
    bar = any(r[3] is not None for r in rows)
    n = max(len(heads), max((len(r[1]) for r in rows), default=1))
    # a column is as wide as the longest word over it or in it, the same on every row, so the numbers stay under what they are
    each = [max([len(w_) * 7.7 + 2 for w_ in _plain(str(heads[j])).split()] if j < len(heads) else [0], default=0) for j in range(n)]
    nums = " ".join(f"minmax(max(var(--v), {max(each[j], max((len(_plain(str(r[1][j]))) * 8.4 for r in rows if j < len(r[1])), default=0)):.0f}px), max-content)" for j in range(n))
    cols = f"grid-template-columns:minmax(0,{'1fr' if not bar else 'max-content'}){' minmax(24px,1fr)' if bar else ''} {nums}"
    # the bars line up when the names' column is one width for the whole list
    w = max((len(str(r[0])) for r in rows), default=6)
    if bar:
        cols = f"grid-template-columns:minmax(0,{min(max(w, 6), 16) * .56 + .4:.1f}em) minmax(24px,1fr) {nums}"
    out, wide = "", " style='grid-column:1 / span 2'" if bar else ""
    if heads:
        out += (f"<div class='cb-cl-r hd' style='{cols}'><span{wide}>{title}</span>" + "".join(f"<span class='v'>{h}</span>" for h in heads) + "</div>")
    else:
        out += f"<div class='cb-cl-r hd' style='grid-template-columns:minmax(0,1fr)'><span>{title}</span></div>"
    for i, (nm, vals, tp, b, c) in enumerate(rows):
        t_ = "" if b is None else (f"<span class='b'><i class='cb-gx' style='width:{100 * max(b, .015) if b else 0:.1f}%; background:{c or M.b}; animation-delay:{.05 + i * .04:.2f}s'></i></span>")
        out += (f"<div class='cb-cl-r{' cb-tap' if tp else ''}'{' tabindex=0' if tp else ''} style='{cols}'><span class='n' data-sc>{nm}</span>{t_ or ('<span></span>' if bar else '')}"
                + "".join(f"<span class='v'{f' style=color:{c}' if c and b is None and j == 0 else ''}>{v}</span>" for j, v in enumerate(vals)) + f"{tp or ''}</div>")
    if not rows and none:
        out += f"<div class='cb-cl-r' style='color:{ui.MUTED}; font-size:13px; grid-template-columns:minmax(0,1fr)'><span>{none}</span></div>"
    return f"<div class='cb-cl'>{out}</div>"


def _plain(t: str) -> str:
    return re.sub("<[^>]+>", "", t).replace("'", "")


def switches(figure: str, title: str, head: str, rows: list, note: str = "") -> str:
    """A figure with a list under it that switches its parts on and off, in the page itself (nothing is worked out again).
    rows: [(the part's class in the figure, its name, value, bar (0 to 1) or None, colour)]. Tap a row to hide that part or bring
    it back; Only leaves just that one."""
    out = ""
    for i, (c, nm, v, b, col) in enumerate(rows):
        bar = "" if b is None else f"<span class='b'><i style='width:{100 * max(b, .015) if b else 0:.1f}%; background:{col or M.b}'></i></span>"
        out += (f"<div class='cb-sw-r'><label><input type='checkbox' data-cbc='{c}'><span class='k' style='--c:{col or M.b}'></span><span class='n' data-sc>{nm}</span>{bar}<span class='v'>{v}</span></label>"
                f"<button type='button' data-cbonly='{c}' aria-label='Show only {_plain(nm)}'>Only</button></div>")
    # (ticked means switched off: the page holds on to a box it was given ticked, so all start clear, and showing)
    off = "".join(f" .cb-sw:has(input[data-cbc='{c}']:checked) .cb-sw-f .{c} {{ display:none !important; }}" for c, *_ in rows)
    css = (f"<style>{off} .cb-sw-h {{ display:flex; align-items:baseline; gap:16px; margin-top:22px; padding-bottom:8px; border-bottom:1px solid {ui.STEEL}; {ui.LIST}; }}"
           f" .cb-sw-h .r {{ margin-left:auto; font-size:12.5px; font-weight:500; color:{ui.MUTED}; padding-right:64px; }}"
           f" .cb-sw button {{ font:inherit; font-size:12.5px; font-weight:500; color:{ui.INK}; background:transparent; border:1px solid {ui.RULE2}; border-radius:0; padding:4px 10px; cursor:pointer; }}"
           f" .cb-sw button:hover {{ border-color:{ui.INK}; }} .cb-sw button:focus-visible {{ outline:2px solid {ui.INK}; outline-offset:1px; }} .cb-sw-h button {{ visibility:hidden; margin:-6px 0; }} .cb-sw:has(input[data-cbc]:checked) .cb-sw-h button {{ visibility:visible; }}"
           f" .cb-sw-r {{ display:grid; grid-template-columns:minmax(0,1fr) auto; align-items:center; gap:12px; border-bottom:1px solid {ui.RULE}; }}"
           " .cb-sw-r label { display:grid; grid-template-columns:18px minmax(0,150px) minmax(24px,1fr) 56px; align-items:center; gap:12px; min-height:42px; cursor:pointer; position:relative; font-size:15px; }"
           " .cb-sw-r input { position:absolute; left:0; top:50%; width:1px; height:1px; margin:0; opacity:0; pointer-events:none; }"
           f" .cb-sw-r .k {{ width:16px; height:16px; box-sizing:border-box; border:2px solid var(--c); background:var(--c); }} .cb-sw-r:has(input:checked) .k {{ background:transparent; }}"
           f" .cb-sw-r:has(input:focus-visible) {{ outline:2px solid {ui.INK}; outline-offset:-2px; }} .cb-sw-r:has(input:checked) label > :not(.k) {{ opacity:.42; }}"
           f" .cb-sw-r .b {{ height:8px; background:{ui.TRACK}; }} .cb-sw-r .b i {{ display:block; height:100%; }} .cb-sw-r .v {{ text-align:right; font-weight:600; font-variant-numeric:tabular-nums; white-space:nowrap; }}"
           " .cb-sw-r .n { line-height:1.25; overflow-wrap:anywhere; }"
           " @media (max-width: 760px) { .cb-sw-r label { grid-template-columns:18px minmax(0,96px) minmax(20px,1fr) auto; gap:9px; font-size:14px; } }</style>")
    return (f"{lists_css()}{css}<div class='cb-sw'><div class='cb-sw-f'>{figure}</div><div class='cb-sw-h'><span>{title}</span><button type='button' data-cball>Show All</button><span class='r'>{head}</span></div>{out}</div>"
            + (foot(note) if note else ""))


def lists_css() -> str:
    """The styles of callout_list, and of the row they go in (.cb-cls)."""
    return (f"<style>.cb-pk-h {{ display:flex; justify-content:space-between; align-items:baseline; gap:4px 16px; flex-wrap:wrap; font-size:14px; margin-bottom:12px; }} .cb-pk-h b {{ font-weight:600; }}"
            f" .cb-pk-h span {{ color:{ui.MUTED}; font-size:13px; }} .cb-cm {{ padding:16px 18px 18px; background:{ui.GLASS}; border:1px solid {ui.RULE2}; margin-top:8px; }}"
           f" .cb-cls {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 250px), 1fr)); gap:26px 34px; margin-top:22px; }}"
           f" .cb-cl {{ min-width:0; --v:34px; }} .cb-cl-r {{ position:relative; display:grid; align-items:center; column-gap:12px; min-height:38px; border-bottom:1px solid {ui.RULE}; font-size:15px; }}"
           f" .cb-cl-r.hd {{ min-height:0; padding-bottom:8px; border-bottom:1px solid {ui.STEEL}; {ui.LIST}; color:{ui.INK}; align-items:end; }}"
           f" .cb-cl .cb-cl-r.hd .v {{ font-weight:500; font-size:12px; line-height:1.25; white-space:normal; color:{ui.MUTED}; }}"
           " .cb-cl-r .n { min-width:0; overflow-wrap:anywhere; line-height:1.25; padding:4px 0; } .cb-cl-r .v { text-align:right; font-variant-numeric:tabular-nums; font-weight:600; white-space:nowrap; }"
           f" .cb-cl-r .v + .v {{ font-weight:400; color:{ui.MUTED}; }} .cb-cl-r.hd .v + .v {{ font-weight:500; }}"
           f" .cb-cl-r .b {{ height:8px; background:{ui.TRACK}; }} .cb-cl-r .b i {{ display:block; height:100%; }}"
           " @media (max-width: 760px) { .cb-cm { padding:14px 8px 16px; } .cb-cls { gap:20px; margin-top:18px; } .cb-cls.two { grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:16px; }"
           " .cb-cl-r { font-size:14px; min-height:36px; column-gap:9px; } .cb-cls.two .hd { font-size:13px; } }</style>")


def callout_lists(lists: list, top: int = 26, least: int = 0) -> str:
    """Callout lists on their own, side by side where there's room. least: how narrow each may get, when it isn't the usual 250 pixels."""
    fit = f"; grid-template-columns:repeat(auto-fit, minmax(min(100%, {least}px), 1fr))" if least else ""
    return f"{lists_css()}<div class='cb-cls' style='margin-top:{top}px{fit}'>{''.join(lists)}</div>"


def callout_card(map_: str, mp: str, lists: list, left: str = "", right: str = "", two: bool = False) -> str:
    """A callout map in its box, with its lists under it. two: the lists side by side on a phone too (short ones)."""
    top = pick_head(left, right) if left or right else ""
    return (f"{lists_css()}<div class='cb-cm'>{top}{tall(map_, mp)}</div>" + (f"<div class='cb-cls{' two' if two else ''}'>{''.join(lists)}</div>" if lists else ""))


def callout_fights(a: dict, won, lost) -> dict:
    """Fights by callout: {which callout: [won there (from where they stood), lost there (where they died)]}. won / lost: [(x, y)]."""
    out: dict = {}
    for pts, j in ((won, 0), (lost, 1)):
        for x, y in pts:
            d, i = min((math.hypot(x - sx, y - sy), i) for i, (_, _, sx, sy) in enumerate(a["spots"]))
            if d <= callouts._FAR:
                out.setdefault(i, [0, 0])[j] += 1
    return out


def spot_name(a: dict, i: int) -> str:
    """What a callout is called in a list: "P1, Laundry", "P4", "A Site", "Plat"; and when a map has two of a name, which."""
    pin, name, x, y = a["spots"][i]
    twin = next(((u, v) for j, (_, n, u, v) in enumerate(a["spots"]) if n == name and name and j != i), None)
    if twin:
        u, v = twin
        name += (" (Left)" if x < u else " (Right)") if abs(x - u) >= abs(y - v) else (" (Top)" if y < v else " (Bottom)")
    return f"{pin} Site" if pin in ("A", "B") and not name else f"{pin}, {name}" if pin and name else name or pin


def by_callout(a: dict, mode: str, who: str, won, lost, hills=None, sites=None, when: str = "") -> None:
    """One player's fights by callout: bubbles on the map, and under it their best spots and where to catch them."""
    fc = callout_fights(a, won, lost)
    n = len(won) + len(lost)
    least = 3 if n >= 60 else 2
    show = {i: v for i, v in fc.items() if sum(v) >= least}
    if not show:
        ui.html(ui.empty_box("Not Enough Fights Yet", "A callout needs at least two fights to be on the map. It fills in as VODs are added.", 12))
        return
    nm = lambda i: spot_name(a, i)  # noqa: E731
    tip_ = lambda i, v: ui.tip(nm(i), f"Won {v[0]}, lost {v[1]} there", f"{round(100 * v[0] / sum(v))}% of the fights there")  # noqa: E731
    at = {c["name"]: tuple(c["spot"][:2]) for c in hills or []}
    a = {**a, "spots": [(p, t, *(at.get(p, (x, y)))) for p, t, x, y in a["spots"]]}
    m_ = tall(CM.html(a, mode=mode, w=(630, 340), fs=(12, 10), hills=hills, sites=sites, fights={i: (*v, tip_(i, v)) for i, v in show.items()}, label=f"{who}'s fights by callout on {a['name']}"), a["name"])
    share = lambda v: v[0] / sum(v)  # noqa: E731
    best = sorted((i for i, v in show.items() if v[0] > v[1]), key=lambda i: (-(show[i][0] - show[i][1]), -share(show[i])))[:5]
    worst = sorted((i for i, v in show.items() if v[1] > v[0]), key=lambda i: (share(show[i]), -sum(show[i])))[:3]

    def rows(ids, bad):
        return "".join(f"<div class='cb-tap cb-bc-r' tabindex='0'><span data-sc>{nm(i)}</span><span class='v' style='{'color:' + M.a if bad else ''}'>{show[i][0]}–{show[i][1]}</span>"
                       f"{ui.tip(nm(i), f'Won {show[i][0]}, lost {show[i][1]} there', align='r')}</div>" for i in ids)
    none = f"<div class='cb-bc-r' style='color:{ui.MUTED}; font-size:13px'>%s</div>"
    lab = f"{ui.LIST}; color:{ui.INK}; padding-bottom:8px; border-bottom:1px solid {ui.STEEL}"
    ui.html(f"<div class='cb-bc'><div class='cb-bc-m'>{pick_head(f'{len(won)} kills, {len(lost)} deaths{when}', f'A spot needs {least} fights')}{m_}</div>"
            f"<div class='cb-bc-l'><div><div style='{lab}'>Best Spots</div>{rows(best, False) or none % 'None won more than lost yet'}</div>"
            f"<div><div style='{lab}'>Where to Catch Them</div>{rows(worst, True) or none % 'Nowhere they lose more than they win'}</div></div></div>"
            f"<style>.cb-bc {{ display:grid; grid-template-columns:minmax(0,1fr); gap:24px; margin-top:6px; }} .cb-bc-m {{ min-width:0; padding:16px 18px 18px; background:{ui.GLASS}; border:1px solid {ui.RULE2}; }}"
            f" .cb-bc-l {{ display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:26px 34px; }} .cb-bc-r {{ display:flex; justify-content:space-between; align-items:center; gap:12px; min-height:40px; border-bottom:1px solid {ui.RULE}; font-size:15px; }}"
            f" .cb-bc-r .v {{ font-variant-numeric:tabular-nums; font-weight:600; }}"
            " @media (max-width: 1100px) { .cb-bc { gap:20px; } .cb-bc-m { padding:14px 10px 16px; } .cb-bc-l { grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:18px; } .cb-bc-r { font-size:14px; min-height:36px; } }</style>")


def everyone_by_callout(a: dict, mode: str, ks: list[dict], team: str | None = None, name: str = "", hills=None, sites=None, when: str = "") -> None:
    """Every fight on a map by callout: the kills made from each one and the deaths there, for everyone or one team."""
    won = [e["kat"][:2] for e in ks if e.get("kat") and e["k"] and team in (None, e["kt"])]
    lost = [e["vat"][:2] for e in ks if e.get("vat") and e["v"] and team in (None, e["vt"])]
    fc = callout_fights(a, won, lost)
    n = len(won) + len(lost)
    least = 2 if n < 40 else 3 if n < 150 else 5
    show = {i: v for i, v in fc.items() if sum(v) >= least}
    if not show:
        ui.html(ui.empty_box("Not Enough Fights Yet", "It fills in as VODs are added.", 12))
        return
    at = {c["name"]: tuple(c["spot"][:2]) for c in hills or []}
    a = {**a, "spots": [(p, t, *(at.get(p, (x, y)))) for p, t, x, y in a["spots"]]}
    top = max(sum(v) for v in show.values())
    nm = lambda i: spot_name(a, i)  # noqa: E731
    tip_ = lambda i, v, **kw: ui.tip(nm(i), f"{v[0]} kill{'' if v[0] == 1 else 's'} made from there", f"{v[1]} death{'' if v[1] == 1 else 's'} there", **kw)  # noqa: E731
    look = lambda v: (M.b, M.on) if v[0] > v[1] else (M.a, M.on) if v[1] > v[0] else (M.even, "#0B1428")  # noqa: E731
    marks = [(*a["spots"][i][2:], a["spots"][i][1] or (f"{a['spots'][i][0]} Site" if a["spots"][i][0] in ("A", "B") else a["spots"][i][0]), f"{v[0]}–{v[1]}", .35 + .65 * (sum(v) / top) ** .5, *look(v), tip_(i, v)) for i, v in show.items()]
    pic = CM.html(a, mode=mode, w=(620, 345), fs=(12, 9.5), hills=hills, sites=sites, marks=marks, nudge=True, label=f"Kills and deaths by callout on {a['name']}")
    best = sorted((i for i, v in show.items() if v[0] > v[1]), key=lambda i: (-(show[i][0] - show[i][1]), -show[i][0] / sum(show[i])))[:6]
    worst = sorted((i for i, v in show.items() if v[1] > v[0]), key=lambda i: (show[i][0] - show[i][1], show[i][0] / sum(show[i])))[:6]
    rows = lambda ids, c: [(nm(i), [f"{show[i][0]}–{show[i][1]}"], tip_(i, show[i], align="l"), None, c) for i in ids]  # noqa: E731
    ui.html(callout_card(pic, a["name"], [callout_list("Spots Worth Holding", [], rows(best, None), "Nowhere has more kills than deaths yet"),
                                          callout_list("Where They Die", [], rows(worst, M.a), "Nowhere has more deaths than kills yet")],
                         f"{len(won)} kills, {len(lost)} deaths{when}", f"A spot needs {least}", two=True))


def _one_side(here, ks, side: str) -> list[dict]:
    """SnD kills with only what one side did: where its players killed from, and where they died. Ones neither goes for are left out."""
    rd = {m["id"]: [r for r in F.snd([m])["maps"].get(m["id"], []) if r["attack"]] for m in here}
    out = []
    for m in here:
        mine = {id(e) for e in m["kills"]}
        for e in (e for e in ks if id(e) in mine):
            r = next((r for r in rd[m["id"]] if r["end0"] < e["t"] <= r["t1"] + .5), None)
            if not r:
                continue
            on = lambda t: ("attack" if t == r["attack"] else "defense") == side  # noqa: E731, B023
            q = {**e, "kat": e.get("kat") if on(e["kt"]) else None, "vat": e.get("vat") if on(e["vt"]) else None}
            if q["kat"] or q["vat"]:
                out.append(q)
    return out


def _side_presence(here, who, side, team=None):
    out = {"attack": [], "defense": []}
    for m in here:
        for r in F.snd([m])["maps"].get(m["id"], []):
            if not r["attack"]:
                continue
            for p, t in m["team"].items():
                if (who and p != who) or (team and t != team):
                    continue
                sd = "attack" if t == r["attack"] else "defense"
                if side and sd != side:
                    continue
                out[sd] += [(x, y) for tt, x, y in m["pos"].get(p) or [] if r["t0"] < tt <= r["t1"]]
    return out


def overlay(here, mp, key, names_=None, title: str = "Heatmaps", top: int = 56, fixed: str | None = None, hills=None, sites=None, cols=None, drop=()) -> None:
    """The minimap with one of five views over it. Its pickers sit on the section header's right: who (everyone, either
    team when it's one game, or one player), and in SnD the side or in Hardpoint the hill; the view switch runs under
    the caption. here: the map entries (all on map `mp`, one mode); names_: the two team names when it's one game;
    fixed: always this player (no who picker); hills / sites: marked on the map; cols: header columns the caller drew; drop:
    views to leave out (ones the caller has a page of its own for)."""
    mode = here[0]["mode"] if len({m["mode"] for m in here}) == 1 else None
    PL = sorted(F.players_of(here), key=lambda p: (here[0]["team"].get(p, "A") if len(here) == 1 else "", p))
    one = len(here) == 1 and names_
    snd_only = mode == "SND"
    hp = mode == "HP" and hills
    n_pick = (0 if fixed else 1) + (1 if snd_only or hp else 0)
    if cols is not None:                    # the caller drew the header (and its own pickers) already
        pass
    elif n_pick:
        # one game: the who picker lists the teams by name (three or four players each), so it gets the room for them
        cols = head(title, max(n_pick, 1), top, widths=([1.5, 1, 1.6] if n_pick > 1 else [1.6, 1.6]) if one else None)
    else:
        ui.html(h2(title, top=top, rule=False)); cols = []
    who = fixed or "ALL"
    if not fixed:
        opts = ["ALL"] + (["T:A", "T:B"] if one else []) + PL
        with cols[-1]:
            who = st.selectbox("Who", opts, key=f"{key}_who", label_visibility="collapsed",
                               format_func=lambda o: "Everyone" if o == "ALL" else f"Team · {names_[o[2]]}" if o.startswith("T:") else o)
    side = hill = None
    if snd_only and cols:
        with cols[0]:
            side = st.selectbox("Side", ["both", "attack", "defense"], key=f"{key}_side", label_visibility="collapsed",
                                format_func={"both": "Both Sides", "attack": "Attacking", "defense": "Defending"}.get)
        side = None if side == "both" else side
    if hp and cols:
        opens = F.opening_windows(here)
        with cols[0]:
            hill = st.selectbox("Hill", ["ALL"] + (["OPEN"] if opens else []) + [c["name"] for c in hills], key=f"{key}_hill", label_visibility="collapsed",
                                format_func=lambda o: "Every Hill" if o == "ALL" else "Opening Break" if o == "OPEN" else f"While {o} Is Up")
        hill = None if hill == "ALL" else hill
    ui.html(rule() + "<div style='height:16px'></div>")
    team = who[2] if who.startswith("T:") else None
    pl_ = None if who == "ALL" or team else who
    art_ = CM.art(mp)
    views = [v for v in VIEW if (v != "call" or art_) and v not in drop]
    view = st.segmented_control("Show", views, default=views[0], required=True, key=f"{key}_view", label_visibility="collapsed", format_func=VIEW.get) or views[0]
    whose = pl_ or (names_[team] if team else "Everyone")
    # Hardpoint, one hill: only while it was up (routes: the run to it)
    shown = here
    if hill == "OPEN":
        shown = F.during(here, F.opening_windows(here))
    elif hill:
        shown = F.during(here, F.hill_windows(here, mp).get(hill, {}))
    when = f" in the opening break (the game's first {F.OPENING_SEC:.0f} seconds)" if hill == "OPEN" else f" while {hill} was up" if hill else ""
    hill_nm = "P1" if hill == "OPEN" else hill
    what = {"call": (f"{pl_}'s fights at each callout, won–lost{when}: kills count where they stood, deaths where they died.",
                     "Blue: they win most there", "Orange: they lose most there", "Bigger: more fights") if pl_ else
                    (f"Every fight by callout{when}: {'their' if team else 'the'} kills made from each spot, then {'their' if team else 'the'} deaths there.",
                     "Blue: more kills than deaths", "Orange: more deaths than kills", "Bigger: more of both"),
            "kd": ((f"{pl_}: where they got their kills from (blue dot) and where they died (orange ×){when}.",) if pl_ else
                   (f"{'Every kill and death at once' if whose == 'Everyone' else whose}: where kills were made from (dot) and where players died (×){when}.",)),
            "pres": (f"Every spot {'they were' if pl_ or team else 'players were'} seen{when}, once a second while alive: the stronger the color, the more time there.",),
            "routes": {"SND": ("Every round's start: from the spawn (open circle) to where they were 25 seconds after the round went live (dot), or where they died (×).",
                               "Each route has its own shade, so they tell apart."),
                       "HJ": ("Every Spike carry, from the pick-up (open circle) to where it ended: a dot when it scored or was dropped, an × when the carrier died.",),
                       "HP": (("The opening break: each player's run from their spawn at the start of the game (open circle) to stepping onto P1 (dot), "
                               f"or to where they died (×), {F.OPENING_SEC:.0f} seconds at most.") if hill == "OPEN" else
                              (f"The run to {hill}: from 10 seconds before it came up (open circle) to stepping onto it (dot), or to where they died (×)."
                               if hill else "The run to each new hill: from 10 seconds before it comes up (open circle) to stepping onto it (dot), or to where they died (×). "
                               "The first hill's run is from the start of the game (Opening Break)."),
                              "" if hill else "Pick a hill above to see the routes to just that one.")}.get(mode, ("Routes need one mode: pick a mode above.",)),
            "zones": (("Where they win and lose fights: each bubble is a zone of the map, bigger where more fights happened.",
                       "Blue: they won most fights there (counted from where they stood). Orange: they lost most (where they died).")
                      if pl_ else
                      (f"Where {(names_ or {}).get(team or 'A', 'Team A')} win and lose fights{when}: each bubble is a zone of the map, bigger where more fights happened.",
                       "Blue: won most fights there. Orange: lost most. In between: about even.") if (team or len(here) == 1) else
                      ("Pick a player to see where they win and lose fights: with everyone, each game's teams are different.",))}[view]
    ui.html(intro(*what) + "<div style='height:6px'></div>")
    ks = [e for m in shown for e in m["kills"]]
    if side:                                       # one side of SnD: what that side's players did
        ks = _one_side(shown, ks, side)
    if view == "call" and not pl_:
        everyone_by_callout(art_, mode or here[0]["mode"], ks, team, names_[team] if team else "", hills=hills, sites=sites,
                            when=when or (f" {'attacking' if side == 'attack' else 'defending'}" if side else ""))
        return
    if view == "call":
        by_callout(art_, mode or here[0]["mode"], pl_, [e["kat"][:2] for e in ks if e.get("kat") and e["k"] == pl_], [e["vat"][:2] for e in ks if e.get("vat") and e["v"] == pl_],
                   hills=hills, sites=sites, when=when or (f" {'attacking' if side == 'attack' else 'defending'}" if side else ""))
        return
    fig, W, Hh = minimap(mp, mode or here[0]["mode"])
    if fig is None:
        ui.html(no_map())
        return
    if hills:
        hill_marks(fig, [c for c in hills if hill_nm in (None, c["name"])], alpha=0.55, size=28)
        if hill:
            hill_marks(fig, [c for c in hills if c["name"] != hill_nm], alpha=0.25, size=28, cover=True)
    if sites:
        site_marks(fig, sites, alpha=0.45)
    team_of = {}
    for m in here:
        for p, t in m["team"].items():
            team_of.setdefault(p, t)
    nm = names_ or {"A": "Team A", "B": "Team B"}
    if pl_:
        nm = {team_of.get(pl_, "A"): pl_}
    elif team:
        nm = {team: nm[team]}
    key_items = []
    if view == "kd" and pl_:
        player_fights(fig, ks, pl_)
        key_items = [(dot_key(M.b), "Their kills"), (cross_key(M.a), "Their deaths")]
    elif view == "kd":
        fights_on_map(fig, [e for e in ks if team is None or team in (e["kt"], e["vt"])], None, team, teams=len(here) == 1)
        key_items = fight_keys(nm if len(here) == 1 else None)
    elif view == "pres":
        if snd_only:
            sp = _side_presence(shown, pl_, side, team)
            presence(fig, [(sp[sd], SIDE_COL[sd]) for sd in ("attack", "defense")], one=bool(pl_))
            key_items = [(ui.swatch(SIDE_COL[s_], 12, 12), "Attacking" if s_ == "attack" else "Defending") for s_ in ("attack", "defense") if not side or side == s_]
        else:
            one_col = bool(fixed) or len(here) > 1            # several games: the teams change, so one colour for everyone
            presence(fig, [([(x, y) for m in shown for p, pp in m["pos"].items() if m["team"].get(p) in ts_ and (pl_ is None or p == pl_) for _, x, y in pp], c_)
                           for ts_, c_ in (((("A", "B"), M.b),) if one_col else tuple(((t,), map_team()[t]) for t in ("A", "B") if not (team and t != team)))], one=bool(pl_))
            key_items = [(ui.swatch(M.b, 12, 12), pl_ or "Everyone")] if one_col else [(ui.swatch(map_team()[t], 12, 12), nm[t]) for t in ("A", "B") if nm.get(t)]
    elif view == "routes":
        rts = F.routes(here, mp, pl_, side, hill=hill, team=team) if mode else []
        rts = [r for r in rts if r.get("ts")]
        if rts:
            zero = {"SND": "the Round Going Live", "HJ": "the Pick-Up", "HP": "the Start of the Game" if hill == "OPEN" else "the Hill Coming Up"}[mode]
            rts = route_slider(rts, f"{key}_t_{mode}_{hill}_{side}", zero)
        for r in rts:
            r["tip"] = f"{r['player']}" + (f" · round {r['round']}" if r.get("round") else "") + (f" · {ui.mmss(r['t'])}" if r.get("t") is not None else "")
            if mode == "HJ":
                r["end_tip"] = r["kind"]
            elif r.get("died"):
                r["end_tip"] = "died"
        shades = {t: ROUTE_WARM if map_side(t) == "a" else ROUTE_COOL for t in ("A", "B")}
        if snd_only:
            pal = lambda r, i: (ROUTE_WARM if r["kind"] == "attack" else ROUTE_COOL)[i % 8]  # noqa: E731
        elif mode == "HJ":
            pal = lambda r, i: {"planted": HEAT["B"], "thrown in": HEAT["B"], "carrier killed": HEAT["A"]}.get(r["kind"], M.grey)  # noqa: E731
        elif len(here) > 1 or fixed:                     # several games (the teams change), or a player's own page: a shade each
            pal = lambda r, i: ROUTE_COOL[i % 8]  # noqa: E731
        else:
            pal = lambda r, i: shades[r["team"]][i % 8]  # noqa: E731
        draw_routes(fig, rts, pal, end_of=lambda r: "now" if r.get("now") else "x" if r["kind"] == "carrier killed" or r.get("died") else "dot")
        if snd_only:
            key_items = [(line_key(ROUTE_WARM[0]) + line_key(ROUTE_WARM[1]), "Attacking"), (line_key(ROUTE_COOL[0]) + line_key(ROUTE_COOL[1]), "Defending")]
            key_items = [k for k in key_items if not side or (side == "attack") == (k[1] == "Attacking")]
        elif mode == "HJ":
            key_items = [(line_key(HEAT["B"]), "Scored"), (line_key(HEAT["A"]), "Carrier killed (×)"), (line_key(M.grey), "Dropped, thrown or handed over")]
        elif len(here) > 1 or fixed:
            key_items = [(line_key(ROUTE_COOL[0]) + line_key(ROUTE_COOL[1]), "A run each, in its own shade")]
        else:
            key_items = [(line_key(shades[t][0]) + line_key(shades[t][1]), nm.get(t, "")) for t in ("A", "B")]
            key_items = [k for k in key_items if k[1]]
        key_items += [(f"<span style='display:inline-block; width:9px; height:9px; border-radius:50%; border:2px solid {ui.INK}; box-sizing:border-box'></span>",
                       "Start" if mode != "HJ" else "Pick-up")] + ([(cross_key(ui.INK), "Died on the way")] if any(r.get("died") and not r.get("now") for r in rts) else [])
        if any(r.get("now") for r in rts):
            key_items += [(f"<span style='display:inline-block; width:11px; height:11px; border-radius:50%; background:{ui.INK}; box-shadow:0 0 0 2px #fff, 0 0 0 3px {ui.INK}'></span>",
                           "Where they were at that moment")]
        key_items += [("", plural_(len(rts), "route"))]
        if not rts:
            ui.html(ui.note("No routes to draw with these filters.", 4, 12))
    else:
        by_team = pl_ is None
        if by_team and not team and len(here) > 1:
            won, lost = [], []                          # (nothing to draw until a player is picked: the line over the map says so)
        else:
            me = team or (None if pl_ else "A")
            won = [(*e["kat"][:2], e["k"]) for e in ks if e.get("kat") and ((pl_ and e["k"] == pl_) or (not pl_ and e["kt"] == me))]
            lost = [(*e["vat"][:2], e["v"]) for e in ks if e.get("vat") and ((pl_ and e["v"] == pl_) or (not pl_ and e["vt"] == me))]
        # zones: the fights pooled into squares of the map, one bubble each, sized by how many fights and coloured by
        # how they went (blue: mostly won, orange: mostly lost), hoverable: the zones, not the single kills (that's Kills & Deaths)
        zone_bubbles(fig, won, lost, HEAT["B"], HEAT["A"])
        who_ = pl_ or (nm.get(team) if team else nm.get("A", "Team A"))
        key_items = [(ui.swatch(HEAT["B"], 12, 12, round_=True), f"{who_}: won most fights there ({len(won)} won in all)"),
                     (ui.swatch(M.even, 12, 12, round_=True), "About even"),
                     (ui.swatch(HEAT["A"], 12, 12, round_=True), f"Lost most ({len(lost)} lost in all)"), ("", "Bigger: more fights in that zone.")] if won or lost else []
    plot(fig)
    ui.html(map_foot(key_items))


# ---------------------------------------------------------------- head to head grid
def plural_(n: int, w: str) -> str:
    return f"{n} {w}{'' if n == 1 else 's'}"


# a grid with a player to a column, on a phone: names and cells just wide enough to read, so all the players fit the screen
GRID_CSS = ("<style>@media (max-width: 1000px) { .cb-pg table { min-width: calc(120px + 44px * var(--n)) !important; } }"
            " @media (max-width: 640px) { .cb-pg table { min-width: calc(54px + 35px * var(--n)) !important; border-spacing: 2px !important; }"
            " .cb-pg col { width: 54px !important; } .cb-pg.wide col { width: 66px !important; } .cb-pg.wide tbody th div { font-size: 10.5px !important; white-space: nowrap; }"
            " .cb-pg thead th { padding-left: 0 !important; padding-right: 0 !important; font-size: 11px !important; letter-spacing: 0 !important; }"
            " .cb-pg thead th span span { margin-right: 4px !important; height: 11px !important; }"
            " .cb-pg tbody th { font-size: 13px !important; padding-right: 4px !important; white-space: normal !important; } }</style>")


def h2h_grid(PL, H, tm: dict, O=None, vs=None, team=None, OL=None, CL=None):
    """Kills between every pair of players: each cell is the row player's kills on the column player (big) and, under it,
    every kill between the two either way (small), shaded by who wins that matchup. Rows and columns carry the team stripe when the teams are fixed. team: {player: side} to
    blank out teammates (one map). CL: the column players, when they differ from the rows (one game: one team down the
    side, the other across the top, so every cell is a real matchup)."""
    CL = CL or PL
    th = "".join(f"<th style='padding:6px 4px; font-size:12px; color:{ui.MUTED}; font-weight:600; text-align:center; line-height:1.25'>"
                 f"<span style='display:inline-flex; align-items:center'>{pname(p, tm)}</span></th>" for p in CL)
    trs = ""
    for ri, a in enumerate(PL):
        tds = ""
        for ci, b in enumerate(CL):
            al = "l" if ci == 0 else "r" if ci == len(CL) - 1 else ""
            ab, ba = H.get(a, {}).get(b, 0), H.get(b, {}).get(a, 0)
            mates = a == b or (team and team.get(a) == team.get(b))
            if mates or ab + ba == 0:
                msg = "" if mates else ("Never on opposite teams in these maps" if vs is not None and not vs[(a, b)] else "No kills either way")
                tp = ui.tip(f"{a} vs {b}", msg, align=al, below=ri == 0) if msg else ""
                tds += f"<td {ui.TAP if msg else ''} style='background:{ui.TRACK}; padding:10px 2px'>{tp}</td>"
                continue
            share = ab / (ab + ba); bg, fg_ = ui.shade((share - 0.25) / 0.5)
            small = vs is not None and ab + ba < 5
            if small:
                bg = ui.mix(bg, ui.BG, 0.6); fg_ = ui.INK
            extra = []
            if O is not None:
                ow_, ol_ = O.get(a, {}).get(b, 0), (OL or {}).get(a, {}).get(b, 0)
                if ow_ + ol_:
                    extra.append(f"{a}'s opening duels against {b}: won {ow_}, lost {ol_}")
            if vs is not None:
                extra.append(f"{vs[(a, b)]} map{'s' if vs[(a, b)] != 1 else ''} on opposite teams")
            tp = ui.tip(f"{a} vs {b}", f"{a} killed {b} {ab} time{'s' if ab != 1 else ''}", f"{b} killed {a} {ba} time{'s' if ba != 1 else ''}",
                        " · ".join(extra), "Small sample: under 5 kills" if small else "", align=al, below=ri == 0)
            tds += (f"<td class='cb-tap cb-cellin' tabindex='0' style='animation-delay:{.1 + (ri + ci) * .035:.2f}s; text-align:center; padding:9px 2px; "
                    f"background:{bg}; color:{fg_}; white-space:nowrap; line-height:1.1'><span class='cbn' style='display:block; font-size:16px; font-weight:600'>{ab}</span>"
                    f"<span class='cbn' style='display:block; font-size:10px; opacity:.8; margin-top:1px'>of {ab + ba}</span>{tp}</td>")
        trs += (f"<tr><th style='text-align:left; padding:6px 10px 6px 0; font-size:14px; font-weight:600; white-space:nowrap'>"
                f"<span style='display:inline-flex; align-items:center'>{pname(a, tm)}</span></th>{tds}</tr>")
    lab = f"font-size:12.5px; font-weight:500; color:{ui.MUTED}"
    return (GRID_CSS + f"<div class='cb-pg' style='overflow-x:auto; margin-top:{FIG_TOP - 6}px'><table style='width:100%; min-width:{120 + 70 * len(CL)}px; border-collapse:separate; "
            f"border-spacing:3px; table-layout:fixed; --n:{len(CL)}'><colgroup><col style='width:120px'></colgroup><thead>"
            f"<tr><th style='text-align:left; padding:0 0 2px; {lab}'><span style='white-space:nowrap'>Player ↓</span></th><th colspan='{len(CL)}' style='text-align:center; padding:0 0 2px; {lab}'>"
            f"Against →</th></tr><tr><th></th>{th}</tr></thead><tbody>{trs}</tbody></table></div>"
            + ui.legend([("".join(ui.swatch(ui.ramp(t_), 14, 12) for t_ in (0, .25, .5, .75, 1)), "Loses the matchup → wins it")]
                        + ([(ui.swatch(ui.mix(ui.ramp(0.5), ui.BG, 0.6), 14, 12), "Faded: under 5 kills between them")] if vs is not None else [])))

# ---------------------------------------------------------------- weapons
# the guns' pictures are in cbl/ui/guns.py
GUN_KEYS = ["HAN 86", "VEL 46", "SANG 9MM", "Other"]           # the bar's parts, by gun (Other: knife, grenades, rarer guns)
GUN_LABEL = {"HAN 86": "HAN 86", "VEL 46": "VEL 46", "SANG 9MM": "Sang 9MM", "Other": "Other"}


def gun_icon(gun: str, h: int = 14, colour: str | None = None) -> str:
    """A gun's outline, h pixels tall, in colour (default: the text colour). '' for Other."""
    b64 = GUN_ICONS.get(gun)
    if not b64:
        return ""
    import base64, struct
    w_, h_ = struct.unpack(">II", base64.b64decode(b64[:44])[16:24])
    w = round(h * w_ / h_)
    url = f"url(data:image/png;base64,{b64})"
    return (f"<span aria-label='{GUN_LABEL.get(gun, gun)}' style='display:inline-block; width:{w}px; height:{h}px; background:{colour or 'currentColor'}; "
            f"-webkit-mask:{url} center / contain no-repeat; mask:{url} center / contain no-repeat; vertical-align:middle; flex:none'></span>")


def gun_photo(gun: str, h: int = 54, vw: int = 0) -> str:
    """The gun itself, about h pixels tall: a long one less and a short one more, so they look the same size (its outline, a little smaller, for one there's no photo of). On the dark theme it's lit a little, so its dark parts still show. vw: never wider than this share of the screen."""
    b64 = GUN_PHOTOS.get(gun)
    if not b64:
        return gun_icon(gun, round(h * .7))
    w_, h_ = GUN_SIZE[gun]
    h = round(h * (2.4 * h_ / w_) ** .5)
    light = "filter:brightness(1.75) contrast(.92) drop-shadow(0 0 1px rgba(238,240,234,.35));" if ui.is_dark() else "filter:drop-shadow(0 2px 3px rgba(31,47,55,.22));"
    w = round(h * w_ / h_)
    size = f"height:auto; margin:-9px 0; width:min({w}px, {vw}vw)" if vw else f"height:{h}px; width:{w}px"
    return f"<img src='data:image/webp;base64,{b64}' alt='{GUN_LABEL.get(gun, gun)}' width='{w}' height='{h}' style='{size}; max-width:none; display:block; flex:none; {light}'>"


def gun_colours() -> dict:
    """Each gun's colour in the weapon bars: the app's ramp, light → dark, fixed per gun (bars are sorted per player,
    so the colour, not the place in the bar, says which gun it is)."""
    return dict(zip(GUN_KEYS, seq(len(GUN_KEYS))))


def weapon_bars(rows, tm: dict, name_w: int = 150) -> str:
    """Kills by gun, one bar per player: rows [(player, {gun: kills}, tip, maps)]. Each bar is the player's own split,
    biggest part first, so their main gun always leads. Each part shows as much as fits its width on this screen (the
    part measures itself, so it works at any width): the gun's icon with 'kills · share', then both smaller, then 'kills ·
    share' alone, then just the kills; the tip always has everything. On a phone the bar
    runs the full width under the name, and the parts too thin to write on are listed beside it. The icon goes in first, so
    the HAN 86 and VEL 46 are pictured on nearly every bar."""
    cs = gun_colours()
    every = all_small(n for *_, n in rows)
    out = ""
    for i, (p, by, tp, n) in enumerate(rows):
        d = .15 + min(i, 14) * .06
        tot = sum(by.values()) or 1
        parts = sorted(((g, v) for g, v in by.items() if v), key=lambda gv: (-gv[1], GUN_KEYS.index(gv[0])))
        segs = ""
        for j, (g, v) in enumerate(parts):
            w = v / tot; c = cs[g]; fg = ui.on(c)
            full_, pct_ = f"{int(v)} · {round(100 * w)}%", f"{round(100 * w)}%"
            num = lambda t, sz: f"<span class='cbn' style='font-size:{sz}px; font-weight:600; white-space:nowrap'>{t}</span>"  # noqa: E731
            if g in GUN_ICONS:
                lab = (f"<span class='wq wq1'>{gun_icon(g, 13, fg)}{num(full_, 12)}</span>"
                       f"<span class='wq wq2'>{gun_icon(g, 9, fg)}{num(full_, 10.5)}</span>"
                       f"<span class='wq wq3'>{num(full_, 10.5)}</span>"
                       f"<span class='wq wq4'>{num(int(v), 10.5)}</span>")
            else:
                lab = (f"<span class='wq wq1 wq2'>{num(full_, 11)}</span><span class='wq wq3'>{num(full_, 10.5)}</span><span class='wq wq4'>{num(int(v), 10.5)}</span>")
            segs += (f"<div class='cb-gx cb-wq' style='width:{100 * w:.2f}%; background:{c}; color:{fg}; animation-delay:{d + j * .1:.2f}s; "
                     f"display:flex; align-items:center; justify-content:center; overflow:hidden'>{lab}</div>")
        thin = "".join(f"<span style='display:inline-flex; align-items:center; gap:5px'>{ui.swatch(cs[g], 10, 10)}{GUN_LABEL[g]} {int(v)}</span>" for g, v in parts if v / tot < .055)
        out += (f"<div class='cb-tap cb-sr' tabindex='0' style='display:grid; grid-template-columns:minmax(0,{name_w}px) minmax(0,1fr); align-items:center; gap:10px; min-height:42px'>"
                f"<span class='n' style='font-size:14px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; display:flex; align-items:center'>{pname(p, tm)}"
                f"{ui.small_sample() if n < SMALL and not every else ''}</span>"
                f"<div class='b' style='display:flex; gap:2px; height:26px'>{segs}</div>"
                f"<span class='r sm' style='gap:12px; font-size:12px; color:{ui.MUTED}; white-space:nowrap'>{thin}</span>{tp}</div>")
    key = ui.legend([(f"<span style='display:inline-flex; align-items:center; gap:6px'>{ui.swatch(cs[g], 14, 12)}{gun_icon(g, 12)}</span>", GUN_LABEL[g])
                     for g in GUN_KEYS])
    # each part is a size container: what it shows depends on its own width (icon 43 px wide at 13 px tall)
    css = ("<style>.cb-wq { container-type: inline-size; } .cb-wq .wq { display: none; align-items: center; gap: 6px; }"
           " @container (min-width: 112px) { .cb-wq .wq1 { display: inline-flex; } }"
           " @container (min-width: 86px) and (max-width: 111.98px) { .cb-wq .wq2 { display: inline-flex; gap: 4px; } }"
           " @container (min-width: 52px) and (max-width: 85.98px) { .cb-wq .wq3 { display: inline-flex; } }"
           " @container (min-width: 16px) and (max-width: 51.98px) { .cb-wq .wq4 { display: inline-flex; } }</style>")
    return f"<div style='margin-top:{FIG_TOP - 6}px'>{out}</div>" + key + css + SR_CSS


def spot_bubbles(fig, groups, cell: float = 9.0, max_size: float = 22.0) -> None:
    """Seconds spent around the map as bubbles you can hover: the spots are pooled into small squares (cell minimap
    pixels), and each square with time in it gets one bubble, sized by its seconds (the biggest square across every
    group sets the scale), with who it was in the tip. groups: [(pts, colour, label)], pts (x, y, player)."""
    pooled = []
    for pts, col, lab in groups:
        cells: dict = {}
        for x, y, who in pts:
            k = (int(x // cell), int(y // cell))
            c = cells.setdefault(k, {"n": 0, "x": 0.0, "y": 0.0, "who": {}})
            c["n"] += 1; c["x"] += x; c["y"] += y; c["who"][who] = c["who"].get(who, 0) + 1
        pooled.append((cells, col, lab))
    top = max((c["n"] for cells, *_ in pooled for c in cells.values()), default=1)
    for cells, col, lab in pooled:
        if not cells:
            continue
        cs = sorted(cells.values(), key=lambda c: c["n"])
        fig.add_scatter(x=[c["x"] / c["n"] for c in cs], y=[c["y"] / c["n"] for c in cs], mode="markers", showlegend=False,
                        marker=dict(size=[5 + (max_size - 5) * (c["n"] / top) ** 0.5 for c in cs], color=col, opacity=0.78, line=dict(width=1, color=M.halo)),
                        hovertext=[f"{lab} · {c['n']} s · " + ", ".join(f"{w} {n}" for w, n in sorted(c["who"].items(), key=lambda kv: -kv[1])[:4]) for c in cs],
                        hoverinfo="text")


def _lean(c_lost: str, c_won: str, share: float) -> str:
    """lost colour → grey (even) → won colour, by the share of fights won (a straight blend muddies the middle)."""
    return ui.mix(c_lost, M.even, share * 2) if share < 0.5 else ui.mix(M.even, c_won, (share - 0.5) * 2)


def zone_bubbles(fig, won, lost, c_won: str, c_lost: str, cell: float = 30.0, max_size: float = 34.0) -> None:
    """Fight zones: wins (from where the winner stood) and losses (where they died) pooled into squares of the map
    (cell minimap pixels), one bubble per square at the middle of its fights, sized by how many and coloured from
    c_lost (all lost) through even to c_won (all won). won / lost: [(x, y, player)]. Hover a zone for its record."""
    cells: dict = {}
    for pts, w in ((won, True), (lost, False)):
        for x, y, who in pts:
            k = (int(x // cell), int(y // cell))
            c = cells.setdefault(k, {"w": 0, "l": 0, "x": 0.0, "y": 0.0, "who": {}})
            c["w" if w else "l"] += 1; c["x"] += x; c["y"] += y; c["who"][who] = c["who"].get(who, 0) + 1
    if not cells:
        return
    top = max(c["w"] + c["l"] for c in cells.values())
    cs = sorted(cells.values(), key=lambda c: -(c["w"] + c["l"]))
    n = lambda c: c["w"] + c["l"]  # noqa: E731
    fig.add_scatter(x=[c["x"] / n(c) for c in cs], y=[c["y"] / n(c) for c in cs], mode="markers", showlegend=False,
                    marker=dict(size=[8 + (max_size - 8) * (n(c) / top) ** 0.5 for c in cs], color=[_lean(c_lost, c_won, c["w"] / n(c)) for c in cs],
                                opacity=0.82, line=dict(width=1.2, color=M.halo)),
                    hovertext=[f"Won {c['w']} · lost {c['l']} here · " + ", ".join(f"{w} {k}" for w, k in sorted(c["who"].items(), key=lambda kv: -kv[1])[:4])
                               for c in cs], hoverinfo="text")


# ---------------------------------------------------------------- watch: a map's YouTube video with its moments to jump to
def yt_id(url: str | None) -> str | None:
    """The video id in a YouTube link (youtu.be/…, youtube.com/watch?v=…, /shorts/…, /live/…, /embed/…), or None."""
    import re
    m_ = re.search(r"(?:youtu\.be/|youtube\.com/(?:watch\?(?:[^#]*&)?v=|shorts/|live/|embed/))([\w-]{6,})", url or "")
    return m_.group(1) if m_ else None


# the app's own controls, for the embedded panels: square corners, a thin rule, the picked one filled with the ink
# colour (like the mode pickers), Title Case labels
CTL_CSS = (".seg{display:inline-flex;flex-wrap:wrap} .seg>button{margin:0 -1px -1px 0}"
           " .tab,.b{border:1px solid var(--rule2);background:transparent;color:var(--ink);padding:7px 14px;font:inherit;font-size:14px;line-height:1.25;"
           "cursor:pointer;border-radius:2px;white-space:nowrap;position:relative}"
           " .tab:hover,.b:hover{border-color:var(--ink);z-index:1} .tab.on,.b.on{background:var(--ink);border-color:var(--ink);color:var(--bg);font-weight:600;z-index:2}"
           " .tab .n{opacity:.6;font-weight:400;margin-left:6px;font-size:12.5px}")
SMALL_WORDS = {"a", "an", "the", "and", "but", "or", "nor", "for", "so", "at", "by", "in", "of", "on", "to", "as", "vs", "it's"}


def tc(t: str) -> str:
    """Title Case the app's way: every word capitalised except short joining words (a, the, of, on…), which stay
    lower case unless they start the text or follow a colon. Words with capitals already (P1, VEL, HAN) are kept."""
    out, start = [], True
    for w in str(t or "").split(" "):
        core = w.lstrip("([\"'")
        if core and not any(ch.isupper() for ch in core) and core[0].isalpha() and (start or core.lower() not in SMALL_WORDS):
            w = w[:len(w) - len(core)] + core[0].upper() + core[1:]
        out.append(w)
        start = w.endswith(":") or w.endswith("·") or w == "·"
    return " ".join(out)


def _watch_palette() -> dict:
    """The app's own colours for the Watch panel (it's an embedded page, so it can't use the app's stylesheet): taken
    from the styles module for the theme in use. If the module's colours don't suit the theme (dark text in dark
    mode), a matching set is used instead, so the text always reads."""
    def hex_(c, d):
        return c if isinstance(c, str) and c.startswith("#") and len(c) == 7 else d

    def lum(c):
        return sum(w * int(c[i:i + 2], 16) for w, i in ((.3, 1), (.59, 3), (.11, 5))) / 255
    try:
        dark = bool(ui.is_dark())
    except Exception:
        dark = False
    p_ = {k: hex_(getattr(ui, k.upper(), None), d) for k, d in
          (("bg", "#F6F5F1"), ("panel", "#FFFFFF"), ("ink", "#14213D"), ("muted", "#6B7280"), ("rule", "#E5E3DC"), ("rule2", "#C9C6BC"),
           ("track", "#ECEAE3"), ("blue", "#2F5DA8"))}
    if dark and lum(p_["ink"]) < .5:          # the module gave light-theme colours: use dark ones
        p_ = {"bg": "#0F1522", "panel": "#161D2C", "ink": "#E8ECF2", "muted": "#9AA6B6", "rule": "#273142", "rule2": "#3A4659", "track": "#1E2737",
              "blue": "#7DA8E8"}
    if not dark and lum(p_["ink"]) > .5:
        p_ = {"bg": "#F6F5F1", "panel": "#FFFFFF", "ink": "#14213D", "muted": "#6B7280", "rule": "#E5E3DC", "rule2": "#C9C6BC", "track": "#ECEAE3",
              "blue": "#2F5DA8"}
    p_["on"] = ui.mix(p_["ink"], p_["bg"], 0.88) if hasattr(ui, "mix") else p_["track"]
    p_["field"] = "rgba(255,255,255,.05)" if dark else "rgba(255,255,255,.4)"
    p_["dark"] = dark
    return p_


def watch(url: str, moments: dict, team_names: dict, key: str, title: str = "Watch", top: int = 56, *lines, story: dict | None = None, link: str = "", at: int = 0) -> bool:
    """A map's video (a YouTube link, Unlisted is fine) with its moments beside it: click one and the video jumps there,
    without the page reloading (the player and the list live in one embedded panel, since a Streamlit button would
    redraw the page and restart the video). Tabs pick the kind of moment (rounds, clutches, hills, plants…, in the
    order moments["groups"] gives), and Kills lists every kill, which a player picker narrows to one player's kills or
    deaths. The moment playing is highlighted as the video runs. The panel takes the app's colours and font, and sizes
    itself to its content. Returns False (and draws nothing) when the link isn't a YouTube video.
    story: {"T": seconds, "lines": {"A": [(t, score)], "B": [...]}, "final": {"A": score, "B": score}}: the Match Story,
    a score line under the video with the score along the way written above it, the picked tab's moments marked along
    it and a playhead; click it to jump there, or drag along it to scrub (it then stands in for the time bar).
    link: the map's id, for the Copy Link button: the Film Room's address with that map and the second the video is on. at: the second to start
    from, when somebody opens such a link."""
    import json
    import streamlit.components.v1 as components
    vid = yt_id(url)
    if not vid:
        return False
    pal = _watch_palette()
    ch = moments.get("chapters") or []
    kills = moments.get("kills") or []
    groups = moments.get("groups") or list(dict.fromkeys(c["group"] for c in ch))
    font = getattr(ui, "FONT", "Hanken Grotesk, sans-serif")
    fam = font.split(",")[0].strip().strip("'\"")
    ch = [{**c, "title": tc(c.get("title")), "sub": tc(c.get("sub"))} for c in ch]
    at = max(0, int(at or 0)); at = 0 if story and at >= story["T"] else at             # (a second past the end is no second)
    data_ = json.dumps({"vid": vid, "groups": groups, "ch": ch, "kills": kills, "story": story,
                        "teams": {t: team_names.get(t) or f"Team {t}" for t in ("A", "B")},
                        "tcol": st.session_state.get("_team_col") or map_team(), "pal": pal, "link": link, "at": at})
    ui.html(h2(title, right=f"{len(ch)} Moments · {len(kills)} Kills", top=top)
            + intro(*(lines or ("Skip to certain moments below.",)))
            + "<div style='height:12px'></div>" if title else f"<div style='height:{top}px'></div>")          # (no title: the page around it has one)
    font_link = (f"<link rel='stylesheet' href='https://fonts.googleapis.com/css2?family={fam.replace(' ', '+')}:wght@300;400;500;600;700&display=swap'>"
                 if fam and fam.lower() not in ("sans-serif", "system-ui") else "")
    auto = hasattr(st, "iframe")              # newer Streamlit sizes the frame to its content itself
    html = (WATCH_HTML.replace("__DATA__", data_.replace("</", "<\\/")).replace("__FONTLINK__", font_link)
            .replace("__FONT__", font.replace("<", "")).replace("__AUTO__", "true" if auto else "false").replace("__CTL__", CTL_CSS))
    # full screen sits on the app's own painted background for the theme in use
    try:
        dark_ = bool(ui.is_dark())
    except Exception:
        dark_ = False
    css_, air_ = ui.ground("#gnd", dark_)
    html = html.replace("__GROUND__", css_).replace("__AIR__", air_)
    # a phone without full screen of its own (iPhone): the panel's frame grows over the whole page instead (solo() in the page)
    st.html("<style>iframe[data-cbv-solo] { position: fixed !important; inset: 0 !important; margin: 0 !important; width: 100vw !important; height: 100dvh !important;"
            " max-width: none !important; max-height: none !important; z-index: 2147483000 !important; }"
            " html.cbv-lock, html.cbv-lock body, html.cbv-lock [data-testid='stMain'] { overflow: hidden !important; }"
            " html.cbv-lock [data-testid='stMain'] { z-index: 2147483000 !important; }"
            " html.cbv-lock [data-testid='stHeader'], html.cbv-lock [data-testid='stSidebar'] { visibility: hidden !important; }</style>")
    if auto:
        st.iframe(html, height="content")
    else:                                     # older Streamlit: the panel sets its own frame's height (see fit() in the page)
        components.html(html, height=1000, scrolling=False)
    return True


WATCH_HTML = r"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
__FONTLINK__
<style>
:root{--bg:#F6F5F1;--panel:#fff;--ink:#14213D;--muted:#6B7280;--rule:#E5E3DC;--rule2:#C9C6BC;--track:#ECEAE3;--blue:#2F5DA8;--on:#E4EAF3;--field:rgba(255,255,255,.4)}
*{box-sizing:border-box} html,body{margin:0;background:transparent;color:var(--ink);font:400 14px/1.45 __FONT__;-webkit-font-smoothing:antialiased;overflow:hidden}
body{padding:0 2px 6px 0}
.vid{position:relative;width:100%;aspect-ratio:16/9;background:#000;overflow:hidden}
.vid iframe,#player{position:absolute;inset:0;width:100%;height:100%;border:0}
.shield{position:absolute;inset:0;z-index:3;cursor:pointer;background:transparent}
.veil{position:absolute;inset:0;z-index:2;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;background:rgba(6,10,20,.62);-webkit-backdrop-filter:blur(14px);backdrop-filter:blur(14px);color:#fff;transition:opacity .25s;pointer-events:none}
.veil.off{opacity:0}
.veil .vp{width:64px;height:64px;border:2px solid rgba(255,255,255,.9);border-radius:50%;display:flex;align-items:center;justify-content:center}
.veil .vp:after{content:'';margin-left:5px;border-style:solid;border-width:11px 0 11px 18px;border-color:transparent transparent transparent #fff}
.veil .vt{font-size:15px;font-weight:500;opacity:.92}
.ctl{display:flex;flex-wrap:wrap;align-items:center;gap:6px 6px;margin-top:8px}
.ctl .b{padding:6px 11px;font-size:13px} .ctl .tm{margin-left:auto;font-variant-numeric:tabular-nums;color:var(--muted);font-size:13px}
.seek{width:100%;margin:10px 0 0;accent-color:var(--ink);height:18px;cursor:pointer;display:block}
/* full screen: the page's own ground behind it all (ui.ground) */
__GROUND__
#vwrap:not(.fs):not(.ph) #gnd,#vwrap.ph .cb-shim{display:none}
#vwrap.fs{background:var(--bg);isolation:isolate;display:grid;grid-template-columns:minmax(0,1fr) auto;grid-template-rows:minmax(0,1fr) auto auto;
  column-gap:16px;padding:12px 22px 6px;color:var(--ink);overflow:hidden}
#vwrap.fs .vid{grid-column:1;grid-row:1;aspect-ratio:auto;min-height:0;background:transparent;container-type:size}
/* a screen wider than the video would get black bars from YouTube: size the player to the video's own 16:9, centred */
#vwrap.fs .vid > *{inset:auto;left:50%;top:50%;transform:translate(-50%,-50%);
  width:min(100cqw,calc(100cqh * 16 / 9));height:min(100cqh,calc(100cqw * 9 / 16))}
#vwrap.fs .ctl{grid-column:1;grid-row:2} #vwrap.fs .story,#vwrap.fs .seek{grid-column:1;grid-row:3}
/* full screen: the moments sit in a slim column down the right, the same controls as under the video */
#vwrap.fs .side{grid-column:2;grid-row:1 / span 3;width:clamp(210px,15vw,270px);margin:0;min-height:0;display:flex;flex-direction:column}
#vwrap.fs.noside .side{display:none}
#vwrap.fs .side .bar{gap:10px;margin-bottom:12px}
#vwrap.fs .side .seg{display:grid;grid-template-columns:1fr 1fr;gap:5px;width:100%}
#vwrap.fs .side .seg>button{margin:0}
#vwrap.fs .side .tab{display:flex;align-items:baseline;justify-content:space-between;gap:6px;padding:8px 10px;font-size:13px;
  white-space:normal;text-align:left;background:var(--field)} #vwrap.fs .side .tab.on{background:var(--ink)}
#vwrap.fs .side .tab .n{margin-left:0;font-size:12px}
#vwrap.fs .side .dd{width:100%} #vwrap.fs .side .dd-b{min-width:0;width:100%}
#vwrap.fs .side .list{flex:1;height:auto;min-height:0;border-top-width:1px}
#vwrap.fs .side .row{grid-template-columns:38px minmax(0,1fr);gap:8px;padding:7px 4px}
#vwrap.fs .side .t{font-size:12px} #vwrap.fs .side .ti{font-size:13px} #vwrap.fs .side .su{font-size:12px}
.fsonly{display:none} #vwrap.fs .fsonly{display:inline-block}
@media (max-width:700px){ #vwrap.fs{grid-template-columns:minmax(0,1fr);grid-template-rows:minmax(0,1fr) auto auto auto}
  #vwrap.fs .side{grid-column:1;grid-row:4;width:auto;max-height:36vh;margin-top:8px} }
#vwrap.fs .ctl .b{background:var(--field)}
#vwrap.fs .ctl{margin-top:6px} #vwrap.fs .story{margin-top:2px} #vwrap.fs .story .sto-h{display:none}
.tm .sc{margin-left:10px;padding-left:10px;border-left:1px solid var(--rule2);font-weight:600}
.story.drag{cursor:ew-resize}
__CTL__
.side{display:flex;flex-direction:column;min-width:0;margin-top:18px}
.bar{display:flex;flex-wrap:wrap;align-items:center;gap:10px 16px;margin-bottom:12px}
/* the Kills picker: drawn here rather than the browser's own list, so it matches the app's dropdowns */
.dd{position:relative}
.dd-b{display:flex;align-items:center;justify-content:space-between;gap:14px;min-width:220px;padding:8px 12px;border:1px solid var(--rule2);border-radius:2px;
  background:var(--field);color:var(--ink);font:inherit;font-size:14px;cursor:pointer;text-align:left}
.dd-b:hover,.dd.open .dd-b{border-color:var(--ink)} .dd-b i{font-style:normal;color:var(--muted);font-size:12px;transition:transform .15s}
.dd.open .dd-b i{transform:rotate(180deg)}
.dd-m{display:none;position:absolute;left:0;right:0;top:calc(100% + 4px);z-index:20;max-height:300px;overflow-y:auto;padding:4px 0;
  background:var(--panel);border:1px solid var(--rule2);border-radius:2px;box-shadow:0 8px 24px rgba(0,0,0,.18);scrollbar-width:thin}
.dd.open .dd-m{display:block}
.dd-o{padding:9px 14px;font-size:14px;line-height:1.3;cursor:pointer;color:var(--ink)}
.dd-o:hover,.dd-o.kb{background:color-mix(in srgb,var(--ink) 8%,transparent)} .dd-o.on{font-weight:600}
.dd-o.first{border-top:1px solid var(--rule);margin-top:4px;padding-top:11px}
.list{overflow-y:auto;height:380px;border-top:2px solid var(--ink);scrollbar-width:thin}
.row{display:grid;grid-template-columns:52px minmax(0,1fr);gap:12px;padding:10px 8px 10px 6px;border-bottom:1px solid var(--rule);cursor:pointer;align-items:start}
.row:hover{background:var(--track)} .row.now{background:var(--on);box-shadow:inset 3px 0 0 var(--ink)}
.t{font-variant-numeric:tabular-nums;color:var(--muted);font-size:13px;padding-top:1px}
.ti{font-weight:600;font-size:14.5px;display:flex;align-items:center;gap:8px;min-width:0} .ti span.x{overflow:hidden;text-overflow:ellipsis}
.su{color:var(--muted);font-size:13px;margin-top:2px}
.dot{width:9px;height:9px;border-radius:50%;flex:none}
.empty{color:var(--muted);padding:16px 6px;font-size:13px}
.note{color:var(--muted);font-size:13px;margin-top:8px}
.now-line{font-size:13.5px;color:var(--muted);font-weight:500;margin:10px 0 0}
.story{position:relative;margin-top:12px;cursor:pointer;user-select:none;-webkit-user-select:none;touch-action:pan-y}
.story svg{display:block;width:100%;overflow:visible}
.sto-h{display:flex;justify-content:space-between;align-items:baseline;gap:6px 16px;flex-wrap:wrap;font-size:13.5px;color:var(--muted);font-weight:500}
.sto-h .k{display:inline-flex;align-items:center;gap:6px;margin-left:14px;font-size:13px;font-weight:500;color:var(--ink)}
.sto-h .k i{display:inline-block;width:14px;height:3px}
.sto-tip{position:absolute;top:var(--tipy,22px);transform:translateX(-50%);background:var(--ink);color:var(--bg);font-size:12px;padding:2px 6px;pointer-events:none;white-space:nowrap;display:none}
.now-line b{color:var(--ink);font-size:14px;margin-left:8px}
/* ---- full screen on a phone: the video as big as the screen allows, on the app's own background (as on a computer), with
   the controls floating over it (tap to show or hide them). Opening the moments slides the video over to the left, so the
   column at the right covers little or none of it. Held upright, the panel itself is turned, so it works with the phone's
   own rotation switched off too. place() in the page works out the sizes. What sits on the video is always light on dark */
html.phfs{background:var(--bg)} html.phfs body{padding:0;background:var(--bg)} html.phfs body > :not(#vwrap){display:none !important}
#vwrap.ph{position:fixed;left:0;top:0;width:100vw;height:100vh;background:var(--bg);isolation:isolate;overflow:hidden;color:var(--ink);cursor:pointer}
@media (orientation:portrait){ #vwrap.ph{left:100vw;width:100vh;height:100vw;transform-origin:0 0;transform:rotate(90deg)}
  #vwrap.ph .list,#vwrap.ph .dd-m{touch-action:none} }
#vwrap.ph .ctl,#vwrap.ph .story,#vwrap.ph .seek{color:var(--ink);--ink:#F3F5F6;--bg:#0B1118;--panel:#141C25;--muted:rgba(243,245,246,.74);--rule:rgba(255,255,255,.14);
  --rule2:rgba(255,255,255,.36);--track:rgba(255,255,255,.1);--on:rgba(255,255,255,.17);--field:rgba(8,12,18,.55)}
#vwrap.ph .vid{position:absolute;left:0;top:0;width:var(--vw);height:var(--vh);aspect-ratio:auto;transform-origin:0 0;
  transform:translate(var(--vx),var(--vy)) scale(var(--vs));transition:transform .28s cubic-bezier(.2,.7,.2,1)}
#vwrap.ph .shield{touch-action:manipulation}
#vwrap.ph::after{content:'';position:absolute;left:var(--vx);width:var(--cw);bottom:var(--vy);height:min(190px,60%);z-index:4;pointer-events:none;
  background:linear-gradient(transparent,rgba(4,7,12,.86) 62%);transition:opacity .25s}
#vwrap.ph .ctl,#vwrap.ph .story,#vwrap.ph .seek{position:absolute;z-index:5;left:calc(var(--vx) + 14px);width:calc(var(--cr) - 28px);margin:0;transition:opacity .25s}
#vwrap.ph .ctl{bottom:calc(var(--vy) + 104px);gap:8px;pointer-events:none} #vwrap.ph .ctl .b{pointer-events:auto}
#vwrap.ph.nostory .ctl{bottom:calc(var(--vy) + 44px)}
#vwrap.ph .ctl .b{background:var(--field);min-height:38px;padding:6px 13px} #vwrap.ph .ctl .tm{margin:0 auto 0 6px;color:var(--ink)}
#vwrap.ph .ctl #bside{order:8} #vwrap.ph .ctl #bfull{order:9} #vwrap.ph .fsonly{display:inline-block}
#vwrap.ph .story,#vwrap.ph .seek{bottom:calc(var(--vy) + 10px);touch-action:none}
#vwrap.ph .story .sto-h{display:none}
#vwrap.ph.idle::after,#vwrap.ph.idle .ctl,#vwrap.ph.idle .story,#vwrap.ph.idle .seek{opacity:0;pointer-events:none}
#vwrap.ph.idle .ctl .b{pointer-events:none}
/* the moments: see-through, in the app's own colours */
#vwrap.ph .side{position:absolute;z-index:6;top:0;right:0;bottom:0;width:clamp(222px,29%,272px);margin:0;padding:12px max(12px,env(safe-area-inset-right)) 0 14px;min-height:0;cursor:auto;
  background:color-mix(in srgb,var(--bg) 58%,transparent);-webkit-backdrop-filter:blur(14px);backdrop-filter:blur(14px);transition:transform .28s cubic-bezier(.2,.7,.2,1),visibility .28s}
#vwrap.ph.noside .side{transform:translateX(100%);visibility:hidden}
#vwrap.ph:not(.noside) .ctl .tm,#vwrap.ph:not(.noside) .ctl #bmute{display:none} #vwrap.ph:not(.noside) .ctl #bside{margin-left:auto}
#vwrap.ph .side .bar{gap:8px;margin-bottom:8px} #vwrap.ph .side .seg{display:grid;grid-template-columns:1fr 1fr;gap:5px;width:100%} #vwrap.ph .side .seg>button{margin:0}
#vwrap.ph .side .tab{display:flex;align-items:center;justify-content:space-between;gap:4px;padding:5px 8px;font-size:12.5px;min-height:34px;white-space:normal;text-align:left;background:var(--field)}
#vwrap.ph .side .tab.on{background:var(--ink)} #vwrap.ph .side .tab .n{margin-left:0;font-size:12px}
#vwrap.ph .side .dd,#vwrap.ph .side .dd-b{width:100%;min-width:0} #vwrap.ph .side .list{flex:1;height:auto;min-height:0;border-top-width:1px;overscroll-behavior:contain}
#vwrap.ph .side .row{grid-template-columns:38px minmax(0,1fr);gap:8px;padding:9px 4px}
#vwrap.ph .side .t{font-size:12px} #vwrap.ph .side .ti{font-size:13.5px} #vwrap.ph .side .su{font-size:12px}
.jump{position:absolute;z-index:4;top:50%;transform:translate(-50%,-50%);padding:10px 16px;background:rgba(6,10,20,.6);color:#fff;font-weight:600;font-size:15px;opacity:0;pointer-events:none;transition:opacity .2s}
.jump.show{opacity:1}
/* the keys that work it, for a computer */
.keys{display:none;flex-wrap:wrap;gap:6px 18px;margin-top:12px;font-size:12.5px;color:var(--muted)} .keys span{display:inline-flex;align-items:center;gap:7px}
.keys kbd{font:inherit;font-size:11.5px;line-height:1;color:var(--ink);border:1px solid var(--rule2);border-radius:2px;padding:4px 6px;min-width:22px;text-align:center}
.keys span kbd + kbd{margin-left:-4px}
@media (hover:hover) and (pointer:fine){ .keys{display:flex} }
#blink{display:none} .links #blink{display:inline-block;min-width:88px} #vwrap.ph #blink{display:none}
@media (pointer:coarse){ .ctl .b{min-height:38px} .seg .tab{min-height:38px} }
</style></head><body>
<div id="vwrap"><div id="gnd">__AIR__</div><div class="vid" id="vid"><div id="player"></div><div class="veil" id="veil"><span class="vp"></span><span class="vt" id="veilt">Play</span></div><div class="shield" id="shield" title="Play or Pause"></div><div class="jump" id="jump"></div></div><div class="ctl"><button class="b" id="bplay">Play</button><button class="b" id="bback">− 10s</button><button class="b" id="bfwd">+ 10s</button><button class="b" id="bmute">Mute</button><button class="b" id="bfull">Full Screen</button><button class="b" id="blink">Copy Link</button><button class="b fsonly" id="bside">Hide Moments</button><span class="tm"><span id="tm">0:00</span><span class="sc" id="tsc" style="display:none"></span></span></div><input class="seek" id="seek" type="range" min="0" max="1000" value="0" step="1" aria-label="Video time"><div class="story" id="story" style="display:none"></div></div><div class="now-line" id="nowl"></div><div class="keys" aria-label="Keyboard shortcuts"><span><kbd>Space</kbd>Play or Pause</span><span><kbd>←</kbd><kbd>→</kbd>5 Seconds</span><span><kbd>↑</kbd><kbd>↓</kbd>Moments</span><span><kbd>F</kbd>Full Screen</span><span><kbd>M</kbd>Mute</span></div><div class="note" id="note"></div>
<div class="side" id="side"><div class="bar"><div class="seg" id="tabs"></div><select id="who" hidden></select><div class="dd" id="whodd" style="display:none"><button class="dd-b" id="whob" type="button" aria-haspopup="listbox"><span id="whol">Every Kill</span><i>▾</i></button><div class="dd-m" id="whom" role="listbox"></div></div></div><div class="list" id="list"></div></div>
<script>
const D = __DATA__;
for (const [k,v] of Object.entries(D.pal)) if (typeof v === 'string') document.documentElement.style.setProperty('--'+k, v);
// no dark colour-scheme here: a frame whose scheme differs from the page's gets an opaque backdrop, so it wouldn't blend in
const mmss = t => { t = Math.max(0, Math.round(t)); return Math.floor(t/60) + ':' + String(t%60).padStart(2,'0'); };
const groups = (D.groups && D.groups.length ? D.groups : [...new Set(D.ch.map(c => c.group))]).slice(); if (D.kills.length) groups.push('Kills');
const count = g => g === 'Kills' ? D.kills.length : D.ch.filter(c => c.group === g).length;
let tab = groups[0] || 'Kills', player = null, ready = false, rows = [], pending = null, begun = false;
// where the video is: until it has played, the second a link asked for
const pos = () => !begun && D.at ? D.at : player.getCurrentTime();
const tabs = document.getElementById('tabs'), list = document.getElementById('list'), who = document.getElementById('who'), side = document.getElementById('side');
const players = [...new Set(D.kills.flatMap(k => [k.k, k.v]))].sort();
function esc(s){ return String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
who.innerHTML = '<option value="">Every Kill</option>' + players.map(p => `<option value="k:${esc(p)}">${esc(p)}'s Kills</option><option value="d:${esc(p)}">${esc(p)}'s Deaths</option>`).join('');
// the Kills picker: a button and a list styled like the app's own dropdowns; the hidden select above keeps the value
const dd = document.getElementById('whodd'), ddm = document.getElementById('whom');
ddm.innerHTML = [...who.options].map((o, i) => `<div class="dd-o${o.value.startsWith('k:') ? ' first' : ''}" role="option" data-v="${esc(o.value)}">${esc(o.text)}</div>`).join('');
const ddOpts = [...ddm.querySelectorAll('.dd-o')]; let ddKb = -1;
function ddMark(){ ddOpts.forEach((o, i) => { o.classList.toggle('on', o.dataset.v === who.value); o.classList.toggle('kb', i === ddKb); }); }
function ddOpen(on){ dd.classList.toggle('open', on); if (on) { ddKb = ddOpts.findIndex(o => o.dataset.v === who.value); ddMark();
  const cur = ddOpts[ddKb]; if (cur) ddm.scrollTop = cur.offsetTop - 60; } }
function ddPick(v){ who.value = v; document.getElementById('whol').textContent = who.options[who.selectedIndex].text; ddOpen(false); drawList(); }
document.getElementById('whob').onclick = e => { e.stopPropagation(); ddOpen(!dd.classList.contains('open')); };
ddOpts.forEach(o => o.onclick = e => { e.stopPropagation(); ddPick(o.dataset.v); });
document.addEventListener('click', () => ddOpen(false));
dd.addEventListener('keydown', e => {
  if (e.key === 'Escape') { ddOpen(false); return; }
  if (!dd.classList.contains('open')) { if (e.key === 'ArrowDown') { ddOpen(true); e.preventDefault(); } return; }
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { ddKb = Math.max(0, Math.min(ddOpts.length - 1, ddKb + (e.key === 'ArrowDown' ? 1 : -1))); ddMark();
    ddOpts[ddKb].scrollIntoView({block: 'nearest'}); e.preventDefault(); }
  if (e.key === 'Enter' && ddKb >= 0) { ddPick(ddOpts[ddKb].dataset.v); e.preventDefault(); } });
// the time shown is when the moment happens (c.at); clicking starts the video a few seconds before it (c.t)
function drawTabs(){ tabs.innerHTML = groups.map(g => `<button class="tab${g===tab?' on':''}" data-g="${esc(g)}">${esc(g)}<span class="n">${count(g)}</span></button>`).join('');
  tabs.querySelectorAll('.tab').forEach(b => b.onclick = () => { tab = b.dataset.g; drawTabs(); drawList(); fit(); }); }
function items(){
  if (tab !== 'Kills') return D.ch.filter(c => c.group === tab);
  const f = who.value; return D.kills.filter(k => !f || (f[0]==='k' ? k.k === f.slice(2) : k.v === f.slice(2)))
    .map(k => ({t:k.t, at:k.at, title:`${k.k} → ${k.v}`, sub: k.w || '', team:k.kt}));
}
function drawList(){
  dd.style.display = tab === 'Kills' ? '' : 'none'; if (tab !== 'Kills') ddOpen(false);
  rows = items();
  list.innerHTML = rows.length ? rows.map((c,i) => `<div class="row" data-i="${i}"><span class="t">${mmss(c.at ?? c.t)}</span><span><span class="ti">`
      + (c.team ? `<span class="dot" style="background:${D.tcol[c.team]}"></span>` : '') + `<span class="x">${esc(c.title)}</span></span><div class="su">${esc(c.sub)}</div></span></div>`).join('')
    : '<div class="empty">Nothing Here for This Map.</div>';
  list.querySelectorAll('.row').forEach(r => r.onclick = () => go(rows[+r.dataset.i]));
  list.scrollTop = 0; mark(); if (typeof drawStory === 'function' && D.story) drawStory();
}
who.onchange = drawList;   // (set through the picker above)
function go(c){ document.getElementById('nowl').innerHTML = 'Playing<b>' + esc(c.title) + '</b>';
  if (!ready) { pending = c.t; return; }
  // already playing: just move the playhead (calling play again is what wakes YouTube's top and bottom bars)
  const playing = player.getPlayerState && player.getPlayerState() === 1;
  player.seekTo(c.t, true); if (!playing) player.playVideo(); setTimeout(mark, 300); }
function mark(){
  if (!ready || !player.getCurrentTime) return;
  const now = pos(); let best = -1;
  rows.forEach((c,i) => { if (c.t <= now + 0.5) best = i; });
  list.querySelectorAll('.row').forEach((r,i) => r.classList.toggle('now', i === best));
}
setInterval(mark, 1000);
// the veil: while the video isn't playing (before it starts, paused, ended) a blurred cover sits over it, hiding
// YouTube's own title, share and suggestion overlays; it lifts the moment the video plays
function veil(state){
  const v = document.getElementById('veil'); if (!v) return;
  if (state === 1 || state === 3) { v.classList.add('off'); return; }
  v.classList.remove('off');
  document.getElementById('veilt').textContent = state === 2 ? 'Paused · ' + mmss(player.getCurrentTime ? player.getCurrentTime() : 0)
    : state === 0 ? 'Watch Again' : D.at && !begun ? 'Play From ' + mmss(D.at) : 'Play';
}
// the video's own buttons
const $ = id => document.getElementById(id);
function toggle(){ if (!ready) { pending = pending ?? D.at; return; } const s = player.getPlayerState ? player.getPlayerState() : -1;
  if (s === 0 && D.at) player.seekTo(0, true);                                             // (again from the top, not from the linked second)
  s === 1 ? player.pauseVideo() : player.playVideo(); }
// back or on by d seconds. Pressed again before the video has caught up, it counts from where the last press was going
let aim = 0, aimAt = 0;
function nudge(d){ if (!ready) return; const now = Date.now(), end = player.getDuration ? player.getDuration() : 0;
  aim = Math.max(0, (now - aimAt < 900 ? aim : pos()) + d); if (end) aim = Math.min(aim, end - 1); aimAt = now; player.seekTo(aim, true); }
function flash(txt, x){ const j = $('jump'); j.textContent = txt; j.style.left = x; j.classList.add('show'); clearTimeout(j._t); j._t = setTimeout(() => j.classList.remove('show'), 500); }
$('shield').onclick = ev => mode === 'ph' ? tapped(ev) : toggle(); $('bplay').onclick = toggle;
$('bback').onclick = () => nudge(-10); $('bfwd').onclick = () => nudge(10);
document.querySelectorAll('.b').forEach(b => b.addEventListener('click', ev => { if (ev.detail) b.blur(); }));      // clicked with a mouse: Space is the video's again
// a link to this second: the Film Room's own address, with the map and the time
function linkNow(){ let L = location; try { L = window.parent.location; } catch (e) {}
  return L.origin + L.pathname.replace('/~/+', '').replace(/[^\/]*$/, '') + 'Film_Room?map=' + encodeURIComponent(D.link) + '&at=' + Math.floor(ready ? pos() : D.at); }
if (D.link) document.body.classList.add('links');
$('blink').onclick = async () => { const t = linkNow(), b = $('blink'); let ok = false;
  for (const w of [window, window.parent]) { if (ok) break; try { await w.navigator.clipboard.writeText(t); ok = true; } catch (e) {} }
  if (!ok) { const a = document.createElement('textarea'); a.value = t; a.style.cssText = 'position:fixed;left:0;top:0;opacity:0'; vidEl.appendChild(a); a.select(); try { ok = document.execCommand('copy'); } catch (e) {} a.remove(); }
  b.textContent = ok ? 'Copied ' + mmss(+t.split('at=')[1]) : 'Can’t Copy'; clearTimeout(b._t); b._t = setTimeout(() => b.textContent = 'Copy Link', 1800); };
$('bmute').onclick = () => { if (!ready) return; if (player.isMuted()) { player.unMute(); $('bmute').textContent = 'Mute'; } else { player.mute(); $('bmute').textContent = 'Unmute'; } };
// No captions, whatever somebody's own YouTube setting is. YouTube can bring them in a while after the video starts, and tells (onApiChange):
// they're taken out again each time, but not over and over
let capAt = 0, capN = 0;
function noCaps(){ if (!ready || capN >= 20 || Date.now() - capAt < 300) return; capAt = Date.now(); capN++;
  try { const t = player.getOption('captions', 'track'); if (t && t.languageCode) player.setOption('captions', 'track', {}); } catch (e) {}
  try { player.unloadModule('captions'); } catch (e) {} }
const vidEl = $('vwrap');
// Full screen comes in two shapes. On a computer or a tablet the panel itself goes full screen, with the moments in a
// column down the right ('fs'). On a phone the video fills the screen on its side with the controls over it ('ph'): by
// the phone's own full screen where it has one (Android), else by letting this frame grow over the whole page (iPhone)
let mode = '', own = null, idleT = 0, lastTap = 0, hid = false, pageH = 0, pageY = null; try { own = window.frameElement; } catch (e) {}
const PHONE = matchMedia('(pointer: coarse)').matches && Math.min(screen.width, screen.height) < 600;
const canFs = !!(document.fullscreenEnabled && vidEl.requestFullscreen);
const turned = () => mode === 'ph' && matchMedia('(orientation: portrait)').matches;       // the panel is turned: across is down
if (!canFs && !(PHONE && own)) $('bfull').style.display = 'none';
function setMode(m){
  if (m === mode) return;
  if (m === 'ph') { hid = vidEl.classList.contains('noside'); vidEl.classList.add('noside');       // a phone starts with just the video
    document.body.style.minHeight = pageH + 'px'; }                                          // and the frame keeps its height, so the page under it stays put
  else if (mode === 'ph') { vidEl.classList.toggle('noside', hid); document.body.style.minHeight = ''; }
  mode = m;
  vidEl.classList.toggle('fs', m === 'fs'); vidEl.classList.toggle('ph', m === 'ph'); document.documentElement.classList.toggle('phfs', m === 'ph');
  vidEl.classList.toggle('nostory', !(D.story && D.story.lines && (D.story.lines.A || D.story.lines.B)));
  $('bfull').textContent = m ? (m === 'ph' ? 'Exit' : 'Exit Full Screen') : 'Full Screen';
  $('bside').textContent = m === 'ph' ? 'Moments' : vidEl.classList.contains('noside') ? 'Show Moments' : 'Hide Moments';
  // the moments go along, and back under the video after
  if (m) vidEl.appendChild(side); else $('note').after(side);
  place(); awake();
  // the moment that's playing is brought into sight inside its list (only the list moves, never the page), and leaving
  // full screen on a phone puts the page back where it was, with the video in sight
  const main = own && own.ownerDocument.querySelector('[data-testid="stMain"]');
  requestAnimationFrame(() => { place(); if (D.story) drawStory(); nowInSight();
    fit(); if (!m && main && pageY !== null) { const y = pageY; pageY = null; [0, 120, 350].forEach(ms => setTimeout(() => { if (!mode) main.scrollTop = y; }, ms)); } });
}
// on a phone: how big the video is and where. As big as fits, in the middle; with the moments open it moves over to the
// left and gives up at most a seventh of its size, so the column stands beside it instead of on top of it
function place(){
  if (mode !== 'ph') return;
  const W = vidEl.clientWidth, H = vidEl.clientHeight, w = Math.min(W, H * 16 / 9), open = !vidEl.classList.contains('noside'), sw = open ? side.offsetWidth : 0;
  const k = open ? Math.max(.86, Math.min(1, (W - sw) / w)) : 1, x = Math.max(0, (W - sw - w * k) / 2), y = (H - w * k * 9 / 16) / 2;
  for (const [n, v] of [['--vw', w + 'px'], ['--vh', w * 9 / 16 + 'px'], ['--vs', k], ['--vx', x + 'px'], ['--vy', y + 'px'], ['--cw', w * k + 'px'], ['--cr', Math.min(w * k, W - sw - x) + 'px']]) vidEl.style.setProperty(n, v); }
function nowInSight(){ const r = list.querySelector('.row.now'); if (!r) return; const y = r.offsetTop - list.firstElementChild.offsetTop;
  if (y < list.scrollTop || y + r.offsetHeight > list.scrollTop + list.clientHeight) list.scrollTop = Math.max(0, y - 60); }
function solo(on){                                                                        // no full screen of its own: grow over the page
  if (!own) return; own.toggleAttribute('data-cbv-solo', on);     // (an attribute: Streamlit rewrites the frame's classes when it resizes it)
  try { own.ownerDocument.documentElement.classList.toggle('cbv-lock', on); } catch (e) {}
  setMode(on ? 'ph' : ''); }
function landscape(){                                                                     // turn the phone's screen where it lets a page do that
  const tryLock = w => { try { return w.screen.orientation.lock('landscape'); } catch (e) { return Promise.reject(e); } };
  tryLock(window).catch(() => tryLock(window.parent)).catch(() => {}); }
// the controls over the video leave after a few seconds of playing; any touch brings them back
function playing(){ return !!(ready && player.getPlayerState && player.getPlayerState() === 1); }
function awake(){ clearTimeout(idleT); vidEl.classList.remove('idle'); if (mode === 'ph') idleT = setTimeout(rest, 3500); }
function rest(){ if (mode !== 'ph' || !playing() || dragging || !vidEl.classList.contains('noside')) return; vidEl.classList.add('idle'); }
vidEl.addEventListener('pointerdown', ev => { if (mode === 'ph' && !ev.target.closest('.shield')) awake(); });
function tapped(ev){                                                                      // tap: controls on or off. Twice at a side: 10 seconds back or on
  const r = $('shield').getBoundingClientRect(), f = turned() ? (ev.clientY - r.top) / r.height : (ev.clientX - r.left) / r.width, now = Date.now();
  if (now - lastTap < 320 && ready && (f < .35 || f > .65)) {
    const d = f < .5 ? -10 : 10; nudge(d); lastTap = now; flash(d < 0 ? '− 10s' : '+ 10s', d < 0 ? '18%' : '82%');
    awake(); return; }
  lastTap = now;
  if (!vidEl.classList.contains('noside')) { moments(false); return; }
  if (!playing()) { toggle(); awake(); return; }
  if (vidEl.classList.contains('idle')) awake(); else vidEl.classList.add('idle'); }
// a browser won't scroll a list that has been turned on its side, so while it's turned the finger moves it from here,
// and it glides to a stop after a flick
[list, ddm].forEach(el => { let at = null, v = 0, last = 0, g = 0;
  el.addEventListener('pointerdown', ev => { cancelAnimationFrame(g); if (!turned()) { at = null; return; } at = ev.clientX; v = 0; last = ev.timeStamp; });
  el.addEventListener('pointermove', ev => { if (at === null || !ev.buttons && ev.pointerType === 'mouse') return; const d = ev.clientX - at, dt = Math.max(1, ev.timeStamp - last);
    at = ev.clientX; last = ev.timeStamp; el.scrollTop += d; v = .7 * v + .3 * d / dt * 16; awake(); });
  const end = ev => { if (at === null) return; at = null; if (ev.timeStamp - last > 80) return;
    const glide = () => { if (Math.abs(v) < .4) return; el.scrollTop += v; v *= .95; g = requestAnimationFrame(glide); }; glide(); };
  el.addEventListener('pointerup', end); el.addEventListener('pointercancel', () => { at = null; }); });
function moments(on){ vidEl.classList.toggle('noside', !on); $('bside').textContent = on ? 'Hide Moments' : mode === 'ph' ? 'Moments' : 'Show Moments';
  place(); awake(); requestAnimationFrame(() => { if (D.story) drawStory(); if (on) nowInSight(); }); }
vidEl.addEventListener('click', ev => { if (mode === 'ph' && ev.target === vidEl) tapped(ev); });                    // beside the video counts too
document.addEventListener('fullscreenchange', () => { const el = document.fullscreenElement;
  setMode(!el ? '' : el === vidEl ? 'fs' : 'ph'); if (el && el !== vidEl) landscape(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && own && own.hasAttribute('data-cbv-solo')) solo(false); });
// the keyboard: Space (or K) plays and pauses, left and right move 5 seconds (J and L 10), up and down go through the moments in the list,
// F is full screen and M is mute
function step(d){ const now = (Date.now() - aimAt < 900 ? aim : pos()) + .5; let i = -1; rows.forEach((c, n) => { if (c.t <= now) i = n; });
  i = d > 0 ? i + 1 : i >= 0 && now - rows[i].t > 3 ? i : i - 1; if (!rows[i]) return; aim = rows[i].t; aimAt = Date.now(); go(rows[i]); setTimeout(nowInSight, 350); }
const KEY = {' ': toggle, k: toggle, ArrowLeft: () => { nudge(-5); flash('− 5s', '18%'); }, ArrowRight: () => { nudge(5); flash('+ 5s', '82%'); },
  j: () => { nudge(-10); flash('− 10s', '18%'); }, l: () => { nudge(10); flash('+ 10s', '82%'); }, ArrowUp: () => step(-1), ArrowDown: () => step(1),
  f: () => $('bfull').click(), m: () => $('bmute').click()};
const keyOf = e => e.key && e.key.length === 1 ? e.key.toLowerCase() : e.key;
function keyed(e){ const k = keyOf(e), fn = KEY[k];
  if (!fn || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || (e.repeat && !k.startsWith('Arrow') && k !== 'j' && k !== 'l')) return;
  e.preventDefault(); if (ready || k === ' ' || k === 'k') fn(); awake(); }
document.addEventListener('keydown', e => { const t = e.target;
  if (dd.contains(t) || (t.closest('.b,.tab') && (e.key === ' ' || e.key === 'Enter') && t.matches(':focus-visible')) || (t === sk && e.key.startsWith('Arrow'))) return;
  keyed(e); });
// and just the same while the page around it has the keyboard (nobody has clicked on the video, or they've clicked somewhere else since), as long as
// some of the video is on the screen. What's being used on the page keeps its own keys: a box being typed in, all of them; a menu, a slider or a row
// of choices, the arrows; a button or a link, Space. Space and the arrows also scroll a page, so those are the video's once it has been played, and
// up and down only while the middle of the video is in sight
if (own && matchMedia('(pointer: fine)').matches) { const P = own.ownerDocument;
  const up = e => { if (!own.isConnected) { P.removeEventListener('keydown', up); return; }
    const k = keyOf(e), arrow = /^Arrow/.test(k), a = P.activeElement, H = P.documentElement.clientHeight, r = own.getBoundingClientRect(), h = $('vid').offsetHeight, mid = r.top + h / 2;
    if (!KEY[k] || r.top + h < 60 || r.top > H - 60 || ((arrow || k === ' ') && !begun) || ((k === 'ArrowUp' || k === 'ArrowDown') && (mid < 0 || mid > H))) return;
    if (a && a !== P.body && a !== own) {
      if (a.isContentEditable || a.matches('textarea, select, [role=textbox], input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=button])')) return;
      if (arrow && a.closest('[role=listbox], [role=menu], [role=slider], [role=radiogroup], [role=tablist], [role=combobox], [role=radio], input')) return;
      if (k === ' ' && a.closest('button, a, summary, input, [role=button], [role=radio], [role=tab], [role=option]')) return; }
    keyed(e); if (k === 'f') window.focus(); };
  P.addEventListener('keydown', up); window.addEventListener('pagehide', () => P.removeEventListener('keydown', up)); }
$('bside').onclick = () => moments(vidEl.classList.contains('noside'));
$('bfull').onclick = () => {
  if (!mode) { pageH = document.body.scrollHeight; const m = PHONE && own && own.ownerDocument.querySelector('[data-testid="stMain"]'); pageY = m ? m.scrollTop : null; }
  if (own && own.hasAttribute('data-cbv-solo')) { solo(false); return; }
  if (document.fullscreenElement) { document.exitFullscreen(); return; }
  if (!PHONE) { vidEl.requestFullscreen().catch(() => {}); return; }
  // a phone: the whole frame goes full screen (a full-screen element itself can't be turned), and the panel fills it
  if (canFs) document.documentElement.requestFullscreen({navigationUI: 'hide'}).catch(() => solo(true)); else solo(true); };
// the time bar under the buttons: drag to scrub. Maps with a Match Story hide it: the story takes the drag instead
let dragging = false;
const sk = $('seek');
sk.addEventListener('input', () => { dragging = true; const d = player && player.getDuration ? player.getDuration() : 0; if (d) $('tm').textContent = mmss(sk.value / 1000 * d) + ' / ' + mmss(d); });
sk.addEventListener('change', () => { const d = player && player.getDuration ? player.getDuration() : 0; if (ready && d) player.seekTo(sk.value / 1000 * d, true); dragging = false; });
setInterval(() => { if (ready && !dragging && player.getDuration && player.getDuration()) sk.value = Math.round(1000 * pos() / player.getDuration()); }, 500);
// the clock, and beside it the score at that moment (on maps with a Match Story)
function showTime(t){ const d = player && player.getDuration ? player.getDuration() : 0; $('tm').textContent = mmss(t) + (d ? ' / ' + mmss(d) : '');
  const sc = D.story && D.story.lines ? scoreAt(t) : null, el = $('tsc'); if (!sc) return;
  el.style.display = ''; el.innerHTML = `<span style="color:${tcolText('A')}">${sc.A}</span>–<span style="color:${tcolText('B')}">${sc.B}</span>`; }
setInterval(() => { if (ready && player.getCurrentTime && !dragging) showTime(pos()); }, 500);
// the Match Story: each team's score through the map, the score along the way written above the lines, the picked
// tab's moments along the bottom, and a playhead. Click it to jump (a few seconds early), or drag along it to scrub
const story = document.getElementById('story'); let SW = 0;
const tcolText = t => `color-mix(in srgb, ${D.tcol[t]} 72%, var(--ink))`;     // team colour, deep enough to read as text
function scoreAt(t){
  const S = D.story; if (!S || !S.lines) return null;
  if (S.final && t >= S.T - 0.5) return S.final;                                  // the end: the official final score
  const at = ln => { let v = 0; for (const [x, s] of ln || []) { if (x > t) break; v = s; } return v; };
  return {A: at(S.lines.A), B: at(S.lines.B)};
}
const scoreTxt = sc => sc ? sc.A + '–' + sc.B : '';
function drawStory(){
  const S = D.story; if (!S || !S.lines || !(S.lines.A || S.lines.B)) return;
  story.style.display = ''; sk.style.display = 'none';
  const W = story.clientWidth || 600; SW = W;
  const fs = !!mode, narrow = W < 520;
  // full screen keeps the strip low so the video gets the room; the band at the top holds the checkpoint scores
  const short = mode === 'ph' || (fs && window.innerHeight < 500);                 // a phone on its side
  const H = fs ? (short ? 84 : 104) : (narrow ? 118 : 140), top = fs ? 24 : 30, base = H - 26, T = Math.max(S.T, 1);
  story.style.setProperty('--tipy', (top - 8) + 'px');
  const mx = Math.max(1, ...['A','B'].flatMap(t => (S.lines[t] || []).map(p => p[1])), ...(S.final ? [S.final.A, S.final.B] : []));
  const X = t => Math.max(0, Math.min(W, t / T * W)), Y = v => base - (base - top) * v / mx;
  const step = ln => { if (!ln || !ln.length) return ''; let d = `M0,${Y(0).toFixed(1)}`, y = 0;
    for (const [t, v] of ln) { d += ` L${X(t).toFixed(1)},${Y(y).toFixed(1)} L${X(t).toFixed(1)},${Y(v).toFixed(1)}`; y = v; }
    return d + ` L${W},${Y(y).toFixed(1)}`; };
  const fin = t => S.final ? S.final[t] : ((S.lines[t] || []).slice(-1)[0] || [0, 0])[1];
  let ticks = ''; const tstep = T > 700 ? (narrow ? 240 : 120) : (narrow ? 120 : 60);
  for (let t = 0; t <= T; t += tstep) ticks += `<line x1="${X(t)}" x2="${X(t)}" y1="${top}" y2="${base}" stroke="var(--rule)" stroke-width="1"/>`
      + (X(t) > W - 22 ? '' : `<text x="${X(t)}" y="${H - 2}" font-size="11" fill="var(--muted)" text-anchor="${t === 0 ? 'start' : 'middle'}">${mmss(t)}</text>`);
  // checkpoints as on the Series' Map by Map: a quarter-ish, halfway and three-quarters through, the final at the right end,
  // each number in its team's colour (full screen has no key). They sit in their own band above the lines
  const cps = [.22, .46, .70, 1].map(f => { const end = f === 1, sc = end ? {A: fin('A'), B: fin('B')} : scoreAt(f * T);
    return {f, end, sc, x: end ? W : X(f * T)}; });
  const ly = top - 12;
  const cpText = c => `<text class="cp" data-f="${c.f}" x="${c.x.toFixed(1)}" y="${ly}" font-size="${c.end ? 12 : 11}" font-weight="${c.end ? 600 : 400}" `
      + `text-anchor="${c.end ? 'end' : 'middle'}" style="font-variant-numeric:tabular-nums">`
      + `<tspan fill="${tcolText('A')}">${c.sc.A}</tspan><tspan fill="var(--muted)">–</tspan><tspan fill="${tcolText('B')}">${c.sc.B}</tspan></text>`
      + (c.end ? '' : `<line class="cpl" data-f="${c.f}" x1="${c.x.toFixed(1)}" x2="${c.x.toFixed(1)}" y1="${ly + 4}" y2="${Math.min(Y(c.sc.A), Y(c.sc.B)).toFixed(1)}" stroke="var(--rule2)" stroke-width="1"/>`);
  const marks = rows.map(c => `<circle cx="${X(c.at ?? c.t).toFixed(1)}" cy="${base + 7}" r="${tab === 'Kills' ? 2.6 : 4}" fill="${c.team ? D.tcol[c.team] : 'var(--muted)'}"/>`).join('');
  story.innerHTML = `<div class="sto-h"><span>Match Story · Click or Drag to Jump</span><span>`
    + ['A','B'].map(t => `<span class="k"><i style="background:${D.tcol[t]}"></i>${esc(D.teams[t])} ${fin(t)}</span>`).join('') + `</span></div>`
    + `<svg viewBox="0 0 ${W} ${H}" height="${H}">${ticks}<line x1="0" x2="${W}" y1="${base}" y2="${base}" stroke="var(--rule2)"/>`
    + cps.map(cpText).join('')
    + ['A','B'].map(t => `<path d="${step(S.lines[t])}" fill="none" stroke="${D.tcol[t]}" stroke-width="2.5" stroke-linejoin="round"/>`).join('')
    + marks + `<line id="ph" x1="0" x2="0" y1="${top - 4}" y2="${base + 12}" stroke="var(--ink)" stroke-width="2" style="display:none"/>`
    + `<line id="hv" x1="0" x2="0" y1="${top - 4}" y2="${base}" stroke="var(--muted)" stroke-width="1" stroke-dasharray="3 3" style="display:none"/></svg>`
    + `<div class="sto-tip" id="stip"></div>`;
  // no two scores may touch: keep the final, then the outer checkpoints, then the middle one, dropping any that would meet
  const keep = [], pad = 10;
  for (const f of [1, .22, .70, .46]) {
    const el = story.querySelector(`text.cp[data-f="${f}"]`); if (!el) continue;
    const bb = el.getBBox(), box = [bb.x - pad / 2, bb.x + bb.width + pad / 2];
    if (bb.x < -1 || keep.some(k => box[0] < k[1] && box[1] > k[0])) { el.remove(); const l = story.querySelector(`line.cpl[data-f="${f}"]`); if (l) l.remove(); }
    else keep.push(box);
  }
  playhead();
}
function storyT(ev){ const r = story.querySelector('svg').getBoundingClientRect(), f = turned() ? (ev.clientY - r.top) / r.height : (ev.clientX - r.left) / r.width;
  return Math.max(0, Math.min(1, f)) * Math.max(D.story.T, 1); }
const along = ev => turned() ? ev.clientY : ev.clientX;
function hoverAt(t){ const hv = document.getElementById('hv'), tp = document.getElementById('stip'); if (!hv) return;
  const x = t / Math.max(D.story.T, 1) * SW; hv.setAttribute('x1', x); hv.setAttribute('x2', x); hv.style.display = '';
  tp.textContent = mmss(t) + ' · ' + scoreTxt(scoreAt(t)); tp.style.display = 'block';
  tp.style.left = Math.max(tp.offsetWidth / 2, Math.min(SW - tp.offsetWidth / 2, x)) + 'px'; }
function hoverOff(){ const hv = document.getElementById('hv'), tp = document.getElementById('stip'); if (hv) { hv.style.display = 'none'; tp.style.display = 'none'; } }
let drag = null;
story.addEventListener('pointerdown', ev => { if (!D.story || ev.button > 0 || !story.querySelector('svg')) return;
  drag = {x: along(ev), moved: false}; try { story.setPointerCapture(ev.pointerId); } catch (e) {} });
story.addEventListener('pointermove', ev => { if (!D.story || !story.querySelector('svg')) return; const t = storyT(ev);
  if (drag) {
    if (!drag.moved && Math.abs(along(ev) - drag.x) > 4) { drag.moved = true; dragging = true; story.classList.add('drag'); }
    if (drag.moved) { setPlayhead(t); showTime(t); }
  }
  if (ev.pointerType === 'mouse' || drag) hoverAt(t); });
story.addEventListener('pointerup', ev => { if (!drag) return; const t = storyT(ev), moved = drag.moved; drag = null; dragging = false; story.classList.remove('drag');
  if (ev.pointerType !== 'mouse') hoverOff();
  if (!moved) { go({t: Math.max(0, t - 3), title: 'From ' + mmss(t)}); return; }
  document.getElementById('nowl').innerHTML = 'Playing<b>From ' + esc(mmss(t)) + '</b>';
  if (!ready) { pending = t; return; }
  player.seekTo(t, true); setTimeout(() => { mark(); if (player.getPlayerState && player.getPlayerState() !== 1) veil(player.getPlayerState()); }, 300); });
story.addEventListener('pointercancel', () => { drag = null; dragging = false; story.classList.remove('drag'); hoverOff(); });
story.addEventListener('mouseleave', () => { if (!drag) hoverOff(); });
function setPlayhead(t){ const ph = document.getElementById('ph'); if (!ph) return;
  const x = Math.min(SW, t / Math.max(D.story.T, 1) * SW); ph.setAttribute('x1', x); ph.setAttribute('x2', x); ph.style.display = ''; }
function playhead(){ if (dragging || !ready || !player.getCurrentTime) return; setPlayhead(pos()); }
setInterval(playhead, 500);
window.addEventListener('resize', () => { place(); if (Math.abs((story.clientWidth || 0) - SW) > 4) drawStory(); });
// the video on top at full width, the moments under it; the panel's frame takes the content's height
function fit(){
  if (mode) return;                                                                       // full screen: the frame isn't the page's to size
  try { const fe = window.frameElement; if (fe) { const h = Math.ceil(document.body.scrollHeight) + 4; if (Math.abs(fe.offsetHeight - h) > 2) fe.style.height = h + 'px'; } } catch (e) {}
}
window.addEventListener('resize', fit); try { new ResizeObserver(fit).observe(document.body); } catch (e) {}
window.onYouTubeIframeAPIReady = function(){
  // no YouTube controls: the buttons under the video and the Match Story do that job, and the clear shield over the
  // video keeps YouTube's title and control bars from popping up on hover or on every jump
  player = new YT.Player('player', {videoId: D.vid, playerVars: {rel:0, playsinline:1, modestbranding:1, controls:0, disablekb:1, iv_load_policy:3, fs:0, ...(D.at ? {start: D.at} : {})},
    events: {onReady: () => { ready = true; if (pending !== null) { player.seekTo(pending, true); player.playVideo(); } },
             onStateChange: e => { if (e.data === 1) begun = true; document.getElementById('bplay').textContent = e.data === 1 ? 'Pause' : 'Play'; veil(e.data); awake(); if (e.data === 1) { capN = 0; [400, 1500, 4000].forEach(w => setTimeout(noCaps, w)); } },
             onApiChange: () => setTimeout(() => { try { if ((player.getOptions() || []).includes('captions')) noCaps(); } catch (e) {} }, 320),
             onError: e => { document.getElementById('note').textContent = 'YouTube Couldn\'t Play This Video Here (Error ' + e.data + '). Check It Is Unlisted or Public and That Embedding Is Allowed.'; fit(); }}});
};
const s = document.createElement('script'); s.src = 'https://www.youtube.com/iframe_api'; document.head.appendChild(s);
veil(-1); drawTabs(); drawList(); fit(); setTimeout(fit, 300); setTimeout(fit, 1500);
</script></body></html>"""


def _embed(html: str, height: int) -> None:
    """Draw a self-contained page (the Watch panel, the pace replay) at its content's height: newer Streamlit sizes the
    frame itself; older Streamlit gets `height` and the page resizes its own frame (__AUTO__ tells it which)."""
    import streamlit.components.v1 as components
    auto = hasattr(st, "iframe")
    html = html.replace("__AUTO__", "true" if auto else "false")
    if auto:
        st.iframe(html, height="content")
    else:
        components.html(html, height=height, scrolling=False)


def _font_bits() -> tuple[str, str]:
    font = getattr(ui, "FONT", "Hanken Grotesk, sans-serif")
    fam = font.split(",")[0].strip().strip("'\"")
    link = (f"<link rel='stylesheet' href='https://fonts.googleapis.com/css2?family={fam.replace(' ', '+')}:wght@300;400;500;600;700&display=swap'>"
            if fam and fam.lower() not in ("sans-serif", "system-ui") else "")
    return font.replace("<", ""), link


def _zoom_box(pts_all: list, W: int, Hh: int, crop: tuple) -> tuple:
    """A view of the minimap that fits these spots (with a margin), never tighter than about a third of the map, and
    between square and 2:1 in shape."""
    mx0, mx1, my0, my1 = crop
    xs = [q[0] for q in pts_all]; ys = [q[1] for q in pts_all]
    pad = 28
    bx0, bx1, by0, by1 = min(xs) - pad, max(xs) + pad, min(ys) - pad, max(ys) + pad
    minw, minh = (mx1 - mx0) * .38, (my1 - my0) * .38
    if bx1 - bx0 < minw:
        c = (bx0 + bx1) / 2; bx0, bx1 = c - minw / 2, c + minw / 2
    if by1 - by0 < minh:
        c = (by0 + by1) / 2; by0, by1 = c - minh / 2, c + minh / 2
    asp = (bx1 - bx0) / max(by1 - by0, 1)
    if asp < 1:
        c = (bx0 + bx1) / 2; w_ = by1 - by0; bx0, bx1 = c - w_ / 2, c + w_ / 2
    elif asp > 2:
        c = (by0 + by1) / 2; h_ = (bx1 - bx0) / 2; by0, by1 = c - h_ / 2, c + h_ / 2
    sx = max(0, mx0 - bx0) - max(0, bx1 - mx1); sy = max(0, my0 - by0) - max(0, by1 - my1)
    bx0, bx1, by0, by1 = bx0 + sx, bx1 + sx, by0 + sy, by1 + sy
    return (max(0, bx0), min(W, bx1), max(0, by0), min(Hh, by1))


def life_replay(sides: list) -> bool:
    """Two players' typical lives replayed side by side on the minimap, both starting at the spawn: sides [(player,
    life, pace row)], life from F.typical_lives. A dot each with a fading trail and a dashed line of where they go
    next; when a life ends in a death the dot becomes an × and stays while the other plays on. The bar under each
    fills with ground covered. Loops (Pause, Replay, 1×/2×/4×). Same map: the same view for both, so the scale
    matches. False if there's no map to draw them on."""
    import json
    pics = {}                                             # {(map, mode): (its picture, width, height, the part of it with the map, its callouts)}
    for _, lf, _ in sides:
        k = (lf["map"], lf["mode"])
        if k not in pics:
            a = CM.art(k[0])
            if a:
                x0, y0, x1, y1 = a["box"]
                pics[k] = (CM.picture(a), *CM.PIC, (x0 - 5, x1 + 5, y0 - 5, y1 + 5), [(n or p, x, y) for p, n, x, y in a["spots"] if n or p[0] in {"HP": "P", "SND": "AB"}.get(k[1], "")])
                continue
            pic = data.vod_minimap(*k)
            if not pic:
                return False
            W, Hh = pic.get("w") or 630, pic.get("h") or 372
            pics[k] = (_source(pic), W, Hh, _crop_box(pic["img"], W, Hh), [])
    boxes = {}
    for k, (_, W, Hh, crop, _) in pics.items():
        pts = [q for _, lf, _ in sides if (lf["map"], lf["mode"]) == k for q in lf["pts"]]
        boxes[k] = _zoom_box(pts, W, Hh, crop)
    keys = list(pics)
    font, link = _font_bits()
    d_ = {"imgs": [{"src": pics[k][0], "w": pics[k][1], "names": pics[k][4]} for k in keys], "ink": M.ink, "halo": M.halo, "floor": M.floor, "ring": M.ring,
          "step": sides[0][1].get("step", .25) if isinstance(sides[0][1], dict) else .25,
          "p": [{"name": p, "pts": lf["pts"], "secs": lf["secs"], "died": lf["died"], "dist": lf["dist"], "img": keys.index((lf["map"], lf["mode"])),
                 "box": boxes[(lf["map"], lf["mode"])], "line": f"Pace {pr['pace']:.2f} · This Life {lf['pace']:.2f}", "col": c_}
                for (p, lf, pr), c_ in zip(sides, (HEAT["A"], HEAT["B"]))],
          "pal": _watch_palette()}
    d_["step"] = 0.25
    html = (REPLAY_HTML.replace("__DATA__", json.dumps(d_).replace("</", "<\\/")).replace("__FONTLINK__", link).replace("__FONT__", font)
            .replace("__CTL__", CTL_CSS))
    _embed(html, 640)
    return True


REPLAY_HTML = r"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
__FONTLINK__
<style>
:root{--bg:#F6F5F1;--panel:#fff;--ink:#14213D;--muted:#6B7280;--rule:#E5E3DC;--rule2:#C9C6BC;--track:#ECEAE3;--blue:#2F5DA8;--on:#E4EAF3}
*{box-sizing:border-box} html,body{margin:0;background:transparent;color:var(--ink);font:400 14px/1.45 __FONT__;-webkit-font-smoothing:antialiased;overflow:hidden}
body{padding:0 2px 6px 0}
.ctl{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin-bottom:12px}
__CTL__
.clock{margin-left:auto;font-variant-numeric:tabular-nums;color:var(--muted);font-size:13px}
.grid{display:grid;grid-template-columns:minmax(0,1fr);gap:18px}
@media (min-width:620px){.grid{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}}
canvas{display:block;width:100%}
.nm{display:flex;align-items:baseline;gap:10px;margin-top:10px} .nm b{font-size:16px;font-weight:600} .nm span{color:var(--muted);font-size:13px}
.dot{width:10px;height:10px;border-radius:50%;display:inline-block;margin-right:2px;transform:translateY(-1px)}
.bar{height:10px;background:var(--track);margin-top:8px;position:relative} .bar i{position:absolute;left:0;top:0;bottom:0;width:0}
.cov{display:flex;justify-content:space-between;color:var(--muted);font-size:12.5px;margin-top:4px;font-variant-numeric:tabular-nums}
</style></head><body>
<div class="ctl"><span class="seg"><button class="b" id="pp">Pause</button><button class="b" id="rs">Replay</button></span>
<span class="seg" id="sp"></span><span class="clock" id="clk">0:00 / 0:20</span></div>
<div class="grid" id="grid"></div>
<script>
const D = __DATA__;
for (const [k,v] of Object.entries(D.pal)) if (typeof v === 'string') document.documentElement.style.setProperty('--'+k, v);
// no dark colour-scheme here: a frame whose scheme differs from the page's gets an opaque backdrop, so it wouldn't blend in
const T = Math.max(...D.p.map(p => p.secs)), most = Math.max(...D.p.map(p => p.dist)) || 1;
const imgs = D.imgs.map(q => { const im = new Image(); im.src = q.src; im.onload = () => { size(); draw(); }; return im; });
if (document.fonts && document.fonts.load) document.fonts.load(`500 12px __FONT__`).catch(() => 0);
const grid = document.getElementById('grid'), panes = [];
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const mmss = s => Math.floor(s/60) + ':' + String(Math.floor(s%60)).padStart(2,'0');
for (const p of D.p) {
  const d = document.createElement('div');
  d.innerHTML = `<canvas></canvas><div class="nm"><b><span class="dot" style="background:${p.col}"></span> ${esc(p.name)}</b><span>${esc(p.line)}</span></div>`
    + `<div class="bar"><i style="background:${p.col}"></i></div><div class="cov"><span>Ground Covered</span><span class="v"></span></div>`;
  grid.appendChild(d);
  const cum = [0]; for (let i = 1; i < p.pts.length; i++) cum.push(cum[i-1] + Math.hypot(p.pts[i][0]-p.pts[i-1][0], p.pts[i][1]-p.pts[i-1][1]));
  panes.push({p, cv: d.querySelector('canvas'), bar: d.querySelector('.bar i'), v: d.querySelector('.v'), cum});
}
let t = 0, speed = 1, playing = true, last = null, hold = 0;
const sp = document.getElementById('sp');
sp.innerHTML = [1,2,4].map(s => `<button class="b${s===1?' on':''}" data-s="${s}">${s}×</button>`).join('');
sp.querySelectorAll('.b').forEach(b => b.onclick = () => { speed = +b.dataset.s; sp.querySelectorAll('.b').forEach(x => x.classList.toggle('on', x === b)); });
const pp = document.getElementById('pp');
pp.onclick = () => { playing = !playing; pp.textContent = playing ? 'Pause' : 'Play'; last = null; };
document.getElementById('rs').onclick = () => { t = 0; hold = 0; playing = true; pp.textContent = 'Pause'; last = null; };
function size(){ for (const q of panes) { const [x0,x1,y0,y1] = q.p.box, w = q.cv.clientWidth, h = Math.round(w * (y1-y0) / (x1-x0)), r = window.devicePixelRatio || 1;
  q.cv.style.height = h + 'px'; q.cv.width = Math.round(w*r); q.cv.height = Math.round(h*r); } fit(); }
// the callouts in view, none over another
function names(q, c, X, Y, r){
  const fs = (q.cv.clientWidth < 380 ? 10 : 11.5) * r, seen = [];
  c.font = `500 ${fs}px __FONT__`; c.textAlign = 'center'; c.textBaseline = 'middle';
  for (const [t, x, y] of D.imgs[q.p.img].names) {
    const px = X(x), py = Y(y), w = c.measureText(t).width;
    if (px - w/2 < 4*r || px + w/2 > q.cv.width - 4*r || py < fs || py > q.cv.height - fs) continue;
    if (seen.some(b => Math.abs(b[0]-px) < (b[2]+w)/2 + 3*r && Math.abs(b[1]-py) < fs*1.15)) continue;
    seen.push([px, py, w]);
    c.lineWidth = 3*r; c.strokeStyle = D.halo; c.strokeText(t, px, py); c.fillStyle = D.ink; c.fillText(t, px, py);
  }
}
function draw(){
  const r_ = window.devicePixelRatio || 1;
  for (const q of panes) {
    const P = q.p.pts, N = P.length, [x0,x1,y0,y1] = q.p.box, c = q.cv.getContext('2d'), s = q.cv.width / (x1-x0);
    const X = x => (x - x0) * s, Y = y => (y - y0) * s;
    const k = Math.min(t, q.p.secs) / D.step, i = Math.min(N-1, Math.floor(k)), f = Math.min(1, k - i), over = t >= q.p.secs;
    c.globalAlpha = 1; c.clearRect(0,0,q.cv.width,q.cv.height);
    const im = imgs[q.p.img], meta = D.imgs[q.p.img], g = im.naturalWidth / meta.w;        // the picture's own pixels to a minimap pixel
    if (im.complete && im.naturalWidth) c.drawImage(im, x0*g, y0*g, (x1-x0)*g, (y1-y0)*g, 0, 0, q.cv.width, q.cv.height);
    c.lineCap = c.lineJoin = 'round';
    names(q, c, X, Y, r_);
    c.strokeStyle = q.p.col;
    c.globalAlpha = .4; c.lineWidth = 1.5*r_; c.setLineDash([4*r_, 5*r_]); c.beginPath();
    P.forEach((pt,j) => j ? c.lineTo(X(pt[0]),Y(pt[1])) : c.moveTo(X(pt[0]),Y(pt[1]))); c.stroke(); c.setLineDash([]);
    const tail = Math.round(5 / D.step);
    for (let j = Math.max(1, i - tail); j <= i; j++) {
      c.globalAlpha = .2 + .8 * (1 - (i - j) / tail); c.lineWidth = 3.5*r_;
      c.beginPath(); c.moveTo(X(P[j-1][0]),Y(P[j-1][1])); c.lineTo(X(P[j][0]),Y(P[j][1])); c.stroke();
    }
    const a = P[i], b = P[Math.min(N-1,i+1)], px = X(a[0] + (b[0]-a[0])*f), py = Y(a[1] + (b[1]-a[1])*f);
    c.globalAlpha = 1;
    if (over && q.p.died) {                       // the life ended in a death: an × where it happened
      const z = 7*r_; c.strokeStyle = D.halo; c.lineWidth = 5*r_; c.beginPath(); c.moveTo(px-z,py-z); c.lineTo(px+z,py+z); c.moveTo(px+z,py-z); c.lineTo(px-z,py+z); c.stroke();
      c.strokeStyle = q.p.col; c.lineWidth = 3*r_; c.beginPath(); c.moveTo(px-z,py-z); c.lineTo(px+z,py+z); c.moveTo(px+z,py-z); c.lineTo(px-z,py+z); c.stroke();
    } else {
      c.fillStyle = q.p.col; c.strokeStyle = D.halo; c.lineWidth = 2*r_; c.beginPath(); c.arc(px, py, 6.5*r_, 0, 2*Math.PI); c.fill(); c.stroke();
    }
    const done = q.cum[i] + (q.cum[Math.min(N-1,i+1)] - q.cum[i]) * f;
    q.bar.style.width = (100 * done / most).toFixed(1) + '%';
    q.v.textContent = over ? (q.p.died ? 'Died at ' : 'Survived ') + mmss(q.p.secs) : Math.round(100 * done / most) + '%';
  }
  document.getElementById('clk').textContent = mmss(t) + ' / ' + mmss(T);
}
function tick(now){
  if (playing) {
    if (last !== null) { const dt = (now - last) / 1000;
      if (t >= T) { hold += dt; if (hold > 2) { t = 0; hold = 0; } } else t = Math.min(T, t + dt * speed); }
    last = now;
  }
  draw(); requestAnimationFrame(tick);
}
function fit(){ if (__AUTO__) return;
  try { const fe = window.frameElement; if (fe) { const h = Math.ceil(document.body.scrollHeight) + 4; if (Math.abs(fe.offsetHeight - h) > 2) fe.style.height = h + 'px'; } } catch (e) {} }
window.addEventListener('resize', size); size(); requestAnimationFrame(tick); setTimeout(fit, 300);
</script></body></html>"""


def spawn_replay(a: dict, sc: dict, side, hills: list, hill: dict | None, old: dict, new: dict | None, steps: list, team: str, by: str | None = None, who: str = "", zone: float = 0, sure: bool = True, hold: dict | None = None, vod: str = "") -> None:
    """A spawn change (F.flip_scene) or a hold (F.hold_scene) played on the callout map: everyone moving, and what each spawn is doing. Under it, a bar
    to drag and the steps it's told in, each lighting up as it happens (tap one to jump to it).
      a change: each spawn is Open until an enemy gets near enough to shut it, and the new one lights up as the first player comes back there.
      a hold: every spawn lights up as it comes in, with the count of them in a row; it plays faster, being longer.
    side: a team ("A"/"B") -> "a" or "b", its colour; hills: the map's; hill: the one that mattered (ringed); old, new: {name, at}: the spawn left and the one it
    moved to (a hold: the one held, and where the other team came back); steps: [(when, title, words)]; team: whose spawn; by: who moved it (or held it);
    who: the first to come back at the new one; zone: seconds of sprinting round a spawn an enemy shuts it from (0: don't draw it); hold: {n, out (words beside the other team's spawn)}.
    vod: the map's id when it has a video: a button in the figure opens the Film Room on it at this moment, or at the one the replay is paused on."""
    import json
    to_vod = None
    if vod:
        if at_ := st.session_state.pop("_to_vod", None):
            st.switch_page("pages/9_Film_Room.py", query_params={"map": at_[0], "at": str(at_[1])})
        secs = range(int(sc["t0"]), int(sc["t0"] + sc["secs"]) + 1)
        presser("vod", secs, lambda s_: st.session_state.__setitem__("_to_vod", (vod, s_)))          # (a second of the replay each; the figure presses one)
        to_vod = _slug("cbpr_vod")
    x0, y0, x1, y1 = a["box"]
    bx = (x0 - 4, x1 + 4, y0 - 4, y1 + 4)                      # the whole map, so nothing is cut off and every replay is at one scale
    font, link = _font_bits()
    short = lambda t: t.split(" (")[0]  # noqa: E731
    d_ = {"src": CM.picture(a), "w": CM.PIC[0], "box": bx, "names": [(n, x, y) for p, n, x, y in a["spots"] if n], "step": sc["step"], "secs": sc["secs"], "flip": sc.get("flip", 1e9),
          "run": sc["run"], "zone": zone, "col": {"a": M.a, "b": M.b, "ink": M.ink, "halo": M.halo, "floor": M.floor, "on": M.on}, "os": sc.get("old_shut", []), "ns": sc.get("new_shut", []),
          "p": [{"n": p["name"], "c": side(p["team"]), "parts": p["parts"]} for p in sc["players"]], "kills": [{**k, "c": side(k["vt"]), "kc": side(k["kt"]) if k["kt"] else "ink"} for k in sc["kills"]], "blind": sc["blind"],
          "old": {"n": short(old["name"]), "at": old["at"]}, "new": {"n": short(new["name"]), "at": new["at"]} if new else None, "me": side(team), "foe": side("B" if team == "A" else "A"),
          "hills": [(c["name"], *c["spot"]) for c in hills], "hill": (*hill["spot"], hill.get("r") or 24) if hill else None, "t0": sc["t0"], "vod": to_vod,
          "by": by, "who": who, "steps": [{"at": s_[0], "t": tc(s_[1]), "d": tc(s_[2])} for s_ in steps], "pal": _watch_palette(),
          "hold": {**hold, "s": [{**s_, "c": side(s_["team"])} for s_ in sc["spawns"]]} if hold else None}
    html = (FLIP_HTML.replace("__DATA__", json.dumps(d_).replace("</", "<\\/")).replace("__FONTLINK__", link).replace("__FONT__", font).replace("__CTL__", CTL_CSS))
    _embed(html, 620)


FLIP_HTML = r"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
__FONTLINK__
<style>
:root{--bg:#F6F5F1;--ink:#14213D;--muted:#6B7280;--rule:#E5E3DC;--rule2:#C9C6BC;--track:#ECEAE3;--blue:#2F5DA8}
*{box-sizing:border-box} html,body{margin:0;background:transparent;color:var(--ink);font:400 14px/1.45 __FONT__;-webkit-font-smoothing:antialiased;overflow:hidden}
body{padding:0 1px 6px}
.ctl{display:flex;flex-wrap:wrap;align-items:center;gap:8px 10px;margin-bottom:12px}
__CTL__
#vod{display:inline-flex;align-items:center;gap:8px;font-variant-numeric:tabular-nums} #vod svg{width:10px;height:10px;flex:none} #vod[hidden]{display:none}
.clock{margin-left:auto;font-variant-numeric:tabular-nums;font-size:14px;font-weight:600} .nb{font-size:13px;color:var(--muted)}
canvas{display:block;margin:0 auto;touch-action:pan-y}
.sc{position:relative;height:34px;margin-top:12px;cursor:pointer;touch-action:none}
.sc .bar{position:absolute;left:0;right:0;top:12px;height:8px;background:var(--track)} .sc .bar i{position:absolute;left:0;top:0;bottom:0;width:0;background:var(--ink)}
.sc .k{position:absolute;top:5px;width:22px;height:22px;margin-left:-11px;border-radius:50%;background:var(--bg);border:2px solid var(--ink);color:var(--ink);font-size:12px;font-weight:600;display:flex;align-items:center;justify-content:center}
.sc .k.on{background:var(--ink);color:var(--bg)}
.sc:focus-visible{outline:2px solid var(--ink);outline-offset:2px}
.st{display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));gap:16px 18px;margin-top:10px}
.st button{all:unset;box-sizing:border-box;cursor:pointer;display:grid;grid-template-columns:24px minmax(0,1fr);gap:10px;opacity:.42;transition:opacity .25s} .st button.on{opacity:1}
.st button:focus-visible{outline:2px solid var(--ink);outline-offset:3px}
.st i{font-style:normal;width:24px;height:24px;border-radius:50%;border:2px solid var(--ink);font-size:12.5px;font-weight:600;display:flex;align-items:center;justify-content:center} .st .on i{background:var(--ink);color:var(--bg)}
.st b{display:block;font-size:15px;font-weight:600;line-height:1.3} .st span{display:block;font-size:13px;color:var(--muted);line-height:1.42;margin-top:2px}
@media (max-width:560px){.st{grid-template-columns:minmax(0,1fr);gap:12px} .clock{font-size:13.5px} .b{padding:7px 11px;font-size:13.5px}}
</style></head><body>
<div class="ctl"><span class="seg"><button class="b" id="pp">Pause</button><button class="b" id="rs">Replay</button></span><span class="seg" id="sp"></span><button class="b" id="vod" hidden><svg viewBox="0 0 10 10" aria-hidden="true"><path d="M1.5 .8v8.4L9 5z" fill="currentColor"/></svg><span></span></button><span class="nb" id="nb" role="status"></span><span class="clock" id="clk"></span></div>
<canvas id="cv"></canvas>
<div class="sc" id="sc" tabindex="0" role="slider" aria-label="Where in the replay"><div class="bar"><i id="fill"></i></div></div>
<div class="st" id="st"></div>
<script>
const D = __DATA__, C = D.col, $ = i => document.getElementById(i);
for (const [k,v] of Object.entries(D.pal)) if (typeof v === 'string') document.documentElement.style.setProperty('--'+k, v);
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const calm = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
const zc = document.createElement('canvas'), T = D.secs, cv = $('cv'), c = cv.getContext('2d'), im = new Image(); im.src = D.src; im.onload = () => { size(); };
if (document.fonts && document.fonts.load) Promise.all([500,600].map(w => document.fonts.load(`${w} 12px __FONT__`))).then(() => draw()).catch(() => 0);
const HO = D.hold, fast = HO ? (T > 45 ? 4 : 2) : 1, rates = HO ? [fast/2, fast, fast*2] : [.5, 1, 2];
let t = calm ? (HO ? T : D.flip + .6) : 0, speed = fast, playing = false, begun = false, last = null, hold = 0, S = 1, R = 1, W = 0, H = 0, L = null;
const within = (I, u) => I.some(([a,b]) => u >= a && u < b);                 // is a spawn shut at a moment
$('sp').innerHTML = rates.map(s => `<button class="b${s===fast?' on':''}" data-s="${s}">${s === .5 ? '½' : s}×</button>`).join('');
$('sp').querySelectorAll('.b').forEach(b => b.onclick = () => { speed = +b.dataset.s; $('sp').querySelectorAll('.b').forEach(x => x.classList.toggle('on', x === b)); });
const play = on => { playing = on; begun = true; last = null; $('pp').textContent = on ? 'Pause' : 'Play'; if (on) requestAnimationFrame(tick); };
$('pp').onclick = () => { if (!playing && t >= T) t = 0; hold = 0; play(!playing); draw(); };
$('rs').onclick = () => { t = 0; hold = 0; play(true); };
// the video: from where the replay starts, or from the moment it's paused on
const vodAt = () => Math.floor(D.t0 + (begun && !playing && t < T ? t : 0)), vod = $('vod');
const vodSay = () => { if (D.vod) vod.lastChild.textContent = 'Watch the VOD at ' + Math.floor(vodAt()/60) + ':' + String(vodAt()%60).padStart(2,'0'); };
if (D.vod) { vod.hidden = false; vod.onclick = () => { try { const b = window.frameElement.ownerDocument.querySelectorAll('.st-key-' + D.vod + ' button')[vodAt() - Math.floor(D.t0)]; if (b) { play(false); b.click(); } } catch (e) {} }; }
const st = $('st'); st.style.setProperty('--n', D.steps.length > 4 ? 3 : D.steps.length);
st.innerHTML = D.steps.map((s,i) => `<button type="button" data-t="${s.at}"><i>${i+1}</i><div><b>${esc(s.t)}</b><span>${esc(s.d)}</span></div></button>`).join('');
st.querySelectorAll('button').forEach(b => b.onclick = () => { play(false); t = Math.min(T, +b.dataset.t + .05); draw(); });
const sc = $('sc'), marks = [];
D.steps.forEach((s,i) => { const k = document.createElement('span'); k.className = 'k'; k.textContent = i+1; sc.appendChild(k); marks.push(k); });
function place(){ const w = sc.clientWidth; let at = D.steps.map(s => 11 + (w - 22) * Math.min(1, s.at / T));       // the numbers along the bar, never on each other
  for (let i = 1; i < at.length; i++) at[i] = Math.max(at[i], at[i-1] + 24);
  for (let i = at.length - 1, m = w - 11; i >= 0; i--, m -= 24) at[i] = Math.min(at[i], m);
  marks.forEach((k,i) => k.style.left = at[i] + 'px'); }
const seek = ev => { const r = sc.getBoundingClientRect(); t = Math.max(0, Math.min(T, (ev.clientX - r.left - 11) / (r.width - 22) * T)); draw(); };
let drag = false;
sc.addEventListener('pointerdown', ev => { drag = true; play(false); try { sc.setPointerCapture(ev.pointerId); } catch (e) {} seek(ev); });
sc.addEventListener('pointermove', ev => { if (drag) seek(ev); });
['pointerup','pointercancel'].forEach(e => sc.addEventListener(e, () => { drag = false; }));
sc.addEventListener('keydown', ev => { const d = {ArrowLeft:-.5, ArrowRight:.5}[ev.key]; if (!d) return; ev.preventDefault(); play(false); t = Math.max(0, Math.min(T, t + d)); draw(); });
function size(){ const [x0,x1,y0,y1] = D.box, full = document.body.clientWidth - 2, w = Math.min(full, 440 * (x1-x0) / (y1-y0)); R = window.devicePixelRatio || 1;
  W = Math.round(w); H = Math.round(w * (y1-y0) / (x1-x0)); cv.style.width = W + 'px'; cv.style.height = H + 'px'; cv.width = Math.round(W*R); cv.height = Math.round(H*R); S = W / (x1-x0); lay(); place(); draw(); fit(); }
const X = x => (x - D.box[0]) * S, Y = y => (y - D.box[2]) * S;
// where a player is (and has just been) at a moment: null when they're down, or weren't on the minimap
function at(p, u){ const k = u / D.step; for (const g of p.parts) { const i = k - g.k; if (i < -.01 || i > g.pts.length - 1 + .99) continue;
    const a = g.pts[Math.max(0, Math.min(g.pts.length-1, Math.floor(i)))], b = g.pts[Math.min(g.pts.length-1, Math.floor(i)+1)], f = Math.max(0, Math.min(1, i - Math.floor(i)));
    return {x: a[0] + (b[0]-a[0])*f, y: a[1] + (b[1]-a[1])*f, d: a[2], g, i, u: a[3]}; } return null; }
function text(s, x, y, fs, w, col, halo){ c.font = `${w} ${fs}px __FONT__`; c.textAlign = 'center'; c.textBaseline = 'middle'; if (halo) { c.lineWidth = 3.4; c.lineJoin = 'round'; c.strokeStyle = C.halo; c.strokeText(s, x, y); } c.fillStyle = col; c.fillText(s, x, y); }
const wide = (s, fs, w) => { c.font = `${w} ${fs}px __FONT__`; return c.measureText(s).width; };
// what stays put is given its place once: the pins, the two spawns and their labels, then every callout, a little off its spot or smaller where it's tight rather than left out
const said = (n, on, shut) => D.zone ? n + (shut ? ' · Shut' : on ? ' · Open' : '') : n;
const outer = () => D.new ? D.new.n + (HO && HO.out ? ' · ' + HO.out : '') : '';
const count = u => HO ? HO.s.filter(s => s.held && s.t <= u).length + HO.before : 0;
function lay(){ const fs = W < 430 ? 10 : 12, r = W < 430 ? 5 : 6.5, taken = [], O = [X(D.old.at[0]), Y(D.old.at[1])], N = D.new && [X(D.new.at[0]), Y(D.new.at[1])];
  const pins = D.hills.map(([n,x,y]) => [n, X(x), Y(y)]).filter(([,x,y]) => x >= 0 && x <= W && y >= 0 && y <= H);
  for (const [,x,y] of pins) taken.push([x, y, fs*1.9, fs*1.9]);
  taken.push([...O, r*4, r*4]); if (N) taken.push([...N, r*4, r*4]);
  const oldAt = spot(HO ? `${D.old.n} · ${HO.n} in a Row` : D.zone ? D.old.n + ' · Shut' : D.old.n, ...O, fs, taken), newAt = N && spot(HO ? outer() : D.zone && D.ns.length ? D.new.n + ' · Shut' : D.new.n, ...N, fs, taken), names = [];
  for (const [n,x,y] of D.names) { if (n === D.old.n || D.new && n === D.new.n) continue; const px = X(x), py = Y(y); let got = null;
    for (const f of [fs, fs*.84, fs*.74]) { const w = wide(n, f, 500);
      for (const [a,b] of [[0,0],[0,.75],[0,-.75],[0,1.35],[0,-1.35],[.5,0],[-.5,0],[.5,1.1],[-.5,1.1],[.5,-1.1],[-.5,-1.1],[0,2],[0,-2]]) { const cx = px + a*(w+f), cy = py + b*f;
        if (cx - w/2 < 2 || cx + w/2 > W - 2 || cy < f*.6 || cy > H - f*.6 || taken.some(q => Math.abs(q[0]-cx) < (q[2]+w)/2 + 1.5 && Math.abs(q[1]-cy) < (q[3]+f)/2 + .5)) continue; got = [n, cx, cy, f, w]; break; }
      if (got) break; }
    if (got) { names.push(got); taken.push([got[1], got[2], got[4], got[3]]); } }
  L = {pins, oldAt, newAt, names}; }
const ring = (x, y, r) => { c.beginPath(); c.arc(x, y, r, 0, 2*Math.PI); };
// a label in a box, kept on the map and off the other labels: where it goes, then drawing it
function spot(s, x, y, fs, taken){ const w = wide(s, fs, 600) + fs * 1.1, h = fs * 1.75;
  const tries = [[0,-1],[0,1],[1,0],[-1,0],[.8,-1],[-.8,-1],[.8,1],[-.8,1]];
  let best = null;
  for (const [i,[a,b]] of tries.entries()) { let cx = x + a * (w/2 + fs * 1.15), cy = y + b * (h/2 + fs * 1.15);
    cx = Math.max(w/2 + 2, Math.min(W - w/2 - 2, cx)); cy = Math.max(h/2 + 2, Math.min(H - h/2 - 2, cy));
    const bad = taken.reduce((n,q) => n + Math.max(0, (w+q[2])/2 + 2 - Math.abs(cx-q[0])) * Math.max(0, (h+q[3])/2 + 2 - Math.abs(cy-q[1])), 0) + i * .4;
    if (!best || bad < best[0]) best = [bad, cx, cy]; if (bad < 4) break; }
  const [, cx, cy] = best; taken.push([cx, cy, w, h]); return [cx, cy, w, h]; }
function box(s, [cx, cy, room, h], fs, col, solid){ const w = Math.min(room, wide(s, fs, 600) + fs * 1.1);
  c.fillStyle = solid ? col : C.halo; c.strokeStyle = solid ? C.halo : col; c.lineWidth = 1.5; c.beginPath(); c.rect(cx - w/2, cy - h/2, w, h); c.fill(); c.stroke(); text(s, cx, cy + .5, fs, 600, solid ? (col === C.ink ? C.halo : C.on) : col); }
function draw(){
  if (!W) return;
  const fs = W < 430 ? 10 : 12, r = W < 430 ? 5 : 6.5, me = C[D.me], foe = C[D.foe], taken = [];
  c.setTransform(R,0,0,R,0,0); c.globalAlpha = 1; c.clearRect(0,0,W,H);
  if (im.complete && im.naturalWidth) { const g = im.naturalWidth / D.w, [x0,x1,y0,y1] = D.box; c.drawImage(im, x0*g, y0*g, (x1-x0)*g, (y1-y0)*g, 0, 0, W, H); }
  const O = [X(D.old.at[0]), Y(D.old.at[1])], N = D.new && [X(D.new.at[0]), Y(D.new.at[1])], open = !within(D.os, t), nopen = !within(D.ns, t), back = t >= D.flip;
  if (D.hill) { ring(X(D.hill[0]), Y(D.hill[1]), D.hill[2]*S); c.globalAlpha = .13; c.fillStyle = C.ink; c.fill(); c.globalAlpha = 1; c.lineWidth = 1.5; c.strokeStyle = C.ink; c.stroke(); }
  // the ground round a spawn: an enemy in it shuts it
  const ground = (P, ok, faint) => { if (!im.complete || !im.naturalWidth) return; const o = zc.getContext('2d'), g = im.naturalWidth / D.w, [x0,x1,y0,y1] = D.box;          // (only on the map itself, not over its edge)
    zc.width = cv.width; zc.height = cv.height; o.setTransform(R,0,0,R,0,0); o.beginPath(); o.arc(...P, D.zone * D.run * S, 0, 2*Math.PI); o.globalAlpha = (ok ? .12 : .2) * (faint ? .8 : 1); o.fillStyle = o.strokeStyle = ok ? me : foe; o.fill();
    o.globalAlpha = faint ? .7 : .9; o.setLineDash([5,5]); o.lineWidth = 1.7; o.stroke(); o.globalAlpha = 1; o.globalCompositeOperation = 'destination-in'; o.drawImage(im, x0*g, y0*g, (x1-x0)*g, (y1-y0)*g, 0, 0, W, H);
    c.drawImage(zc, 0, 0, W, H); };
  if (D.zone) { if (N && D.ns.length) ground(N, nopen, true); ground(O, open); }
  for (const [n,px,py] of L.pins) { ring(px, py, fs*.88); c.fillStyle = C.ink; c.fill(); c.lineWidth = 1.5; c.strokeStyle = C.halo; c.stroke(); text(n, px, py + .5, fs*.78, 600, C.halo); taken.push([px, py, fs*1.8, fs*1.8]); }
  taken.push([...O, r*4, r*4], L.oldAt); if (N) taken.push([...N, r*4, r*4], L.newAt);
  // every player's label gets its place; a callout one passes over fades back for that moment
  const on = D.p.map(p => ({p, q: at(p, t)})).filter(z => z.q).sort((a,b) => (a.p.n === D.by || a.p.n === D.who) - (b.p.n === D.by || b.p.n === D.who)), star = z => z.p.n === D.by || z.p.n === D.who && back, seen = [];
  for (const {q} of on) { taken.push([X(q.x), Y(q.y), r*2.6, r*2.6]); seen.push([X(q.x), Y(q.y), r*2, r*2]); }
  for (const z of on.filter(star)) { const d = Math.hypot(z.q.x - D.old.at[0], z.q.y - D.old.at[1]) / D.run;
    z.s = z.p.n + (D.zone && z.p.c === D.foe && z.p.n === D.by && !back && d < 9 ? ` · ${d.toFixed(1)}s Away` : ''); z.at = spot(z.s, X(z.q.x), Y(z.q.y), fs, taken); seen.push(z.at); }
  for (const z of on.filter(z => !star(z))) { const {p,q} = z, w = wide(p.n, fs*.94, 600), x = Math.max(w/2+2, Math.min(W-w/2-2, X(q.x)));
    const hit = y => taken.some(b => (Math.abs(b[0]-X(q.x)) > .5 || Math.abs(b[1]-Y(q.y)) > .5) && Math.abs(b[0]-x) < (b[2]+w)/2 && Math.abs(b[1]-y) < (b[3]+fs)/2 - 1);
    const y = [Y(q.y) - r - fs*.72, Y(q.y) + r + fs*.78].find(y => y > fs*.7 && y < H - fs*.6 && !hit(y)); if (y === undefined) continue;
    z.at = [x, y, w, fs]; taken.push(z.at); seen.push(z.at); }
  for (const [n,px,py,f,w] of L.names) { c.globalAlpha = seen.some(b => Math.abs(b[0]-px) < (b[2]+w)/2 && Math.abs(b[1]-py) < (b[3]+f)/2 - 1) ? .22 : .82; text(n, px, py, f, 500, C.ink, true); c.globalAlpha = 1; }
  // the spawns
  const pad = (P, col, full, cross) => { ring(...P, r*2); c.fillStyle = full ? col : C.halo; c.globalAlpha = full ? .35 : .9; c.fill(); c.globalAlpha = 1; c.lineWidth = 2.4; c.strokeStyle = col; c.stroke();
    if (cross) { const z = r*1.05; c.beginPath(); c.moveTo(P[0]-z,P[1]-z); c.lineTo(P[0]+z,P[1]+z); c.moveTo(P[0]+z,P[1]-z); c.lineTo(P[0]-z,P[1]+z); c.stroke(); } };
  if (HO) { pad(O, me, true); if (N) pad(N, foe, false);
    for (const s of HO.s) { const f = (t - s.t) / 2.2; if (f < 0 || f > 1) continue; ring(X(s.at[0]), Y(s.at[1]), r + 26*f); c.globalAlpha = 1 - f; c.lineWidth = 3; c.strokeStyle = C[s.c]; c.stroke(); c.globalAlpha = 1; } }
  else { pad(O, me, open && !back, !open && D.zone);
    if (!back) { c.setLineDash([3,3]); ring(...N, r*2); c.lineWidth = 1.8; c.strokeStyle = me; c.stroke(); c.setLineDash([]); if (!nopen && D.zone) { const z = r*.9; c.beginPath(); c.moveTo(N[0]-z,N[1]-z); c.lineTo(N[0]+z,N[1]+z); c.moveTo(N[0]+z,N[1]-z); c.lineTo(N[0]-z,N[1]+z); c.stroke(); } }
    else { const f = Math.min(1, (t - D.flip) / 1.1); if (f < 1) { ring(...N, r*2 + 34*f); c.globalAlpha = 1 - f; c.lineWidth = 3; c.strokeStyle = me; c.stroke(); c.globalAlpha = 1; } pad(N, me, true); } }
  if (back) { const a = Math.atan2(N[1]-O[1], N[0]-O[0]), g = Math.min(1, (t - D.flip) / .7), len = Math.hypot(N[0]-O[0], N[1]-O[1]) - r*4 - 6;                // the spawn moving
    if (len > 10) { const sx = O[0] + Math.cos(a)*(r*2+3), sy = O[1] + Math.sin(a)*(r*2+3), ex = sx + Math.cos(a)*len*g, ey = sy + Math.sin(a)*len*g; c.lineCap = 'round';
      for (const [w,k] of [[6.5,C.halo],[3.4,me]]) { c.lineWidth = w; c.strokeStyle = k; c.fillStyle = k; c.beginPath(); c.moveTo(sx,sy); c.lineTo(ex - Math.cos(a)*8, ey - Math.sin(a)*8); c.stroke(); const q = w > 5 ? 11 : 9.5; c.beginPath(); c.moveTo(ex + Math.cos(a)*(w>5?2:0), ey + Math.sin(a)*(w>5?2:0)); c.lineTo(ex - q*Math.cos(a-.5), ey - q*Math.sin(a-.5)); c.lineTo(ex - q*Math.cos(a+.5), ey - q*Math.sin(a+.5)); c.closePath(); c.fill(); } } }
  // who's where
  c.lineCap = c.lineJoin = 'round';
  for (const {p,q} of on) { const n = Math.round((p.n === D.by ? 5 : 1.75) / D.step), i = Math.floor(q.i), col = C[p.c];
    for (let j = Math.max(1, i - n); j <= i; j++) { if (j >= q.g.pts.length) break; if (q.g.pts[j][3]) continue; c.globalAlpha = (p.n === D.by ? .9 : .5) * (1 - (i - j) / (n+1)); c.lineWidth = p.n === D.by ? 3.4 : 2.2; c.strokeStyle = col; c.beginPath(); c.moveTo(X(q.g.pts[j-1][0]),Y(q.g.pts[j-1][1])); c.lineTo(X(q.g.pts[j][0]),Y(q.g.pts[j][1])); c.stroke(); } c.globalAlpha = 1; }
  for (const k of D.kills) { const e = t - k.t; if (e < 0 || e > 3.2) continue; const x = X(k.at[0]), y = Y(k.at[1]), z = r*.95;          // a death: an × where it happened, and for a moment where it came from
    if (k.by && e < .7) { c.globalAlpha = 1 - e/.7; c.lineWidth = 1.6; c.strokeStyle = C[k.kc]; c.beginPath(); c.moveTo(X(k.by[0]),Y(k.by[1])); c.lineTo(x,y); c.stroke(); }
    c.globalAlpha = Math.min(1, (3.2 - e) / 1.2); for (const [w,col] of [[5,C.halo],[2.8,C[k.c]]]) { c.lineWidth = w; c.strokeStyle = col; c.beginPath(); c.moveTo(x-z,y-z); c.lineTo(x+z,y+z); c.moveTo(x+z,y-z); c.lineTo(x-z,y+z); c.stroke(); } c.globalAlpha = 1; }
  const mover = on.find(z => z.p.n === D.by);
  if (D.zone && mover && mover.p.c === D.foe && !back) { const x = X(mover.q.x), y = Y(mover.q.y), d = Math.hypot(mover.q.x - D.old.at[0], mover.q.y - D.old.at[1]) / D.run;                 // how far the one pushing still is
    if (d < 9) { c.setLineDash([3,5]); c.lineWidth = 1.8; c.strokeStyle = C[mover.p.c]; c.beginPath(); c.moveTo(x,y); c.lineTo(...O); c.stroke(); c.setLineDash([]); } }
  for (const {p,q} of on) { const x = X(q.x), y = Y(q.y), col = C[p.c], big = p.n === D.by || p.n === D.who && back;
    if (q.d !== null) { const a = q.d * Math.PI / 180; for (const [w,k] of [[5,C.halo],[2.6,col]]) { c.lineWidth = w; c.strokeStyle = k; c.beginPath(); c.moveTo(x,y); c.lineTo(x + Math.cos(a)*r*2.3, y + Math.sin(a)*r*2.3); c.stroke(); } }
    if (q.u) { c.globalAlpha = .75; ring(x, y, r*.9); c.fillStyle = C.halo; c.fill(); c.lineWidth = 2; c.setLineDash([2.5,2.5]); c.strokeStyle = col; c.stroke(); c.setLineDash([]); c.globalAlpha = 1; continue; }          // not on the minimap just then: where they probably were
    ring(x, y, big ? r*1.25 : r); c.fillStyle = col; c.fill(); c.lineWidth = 2; c.strokeStyle = C.halo; c.stroke(); }
  if (HO) { box(count(t) ? `${D.old.n} · ${count(t)} in a Row` : D.old.n, L.oldAt, fs, me, true); if (N) box(outer(), L.newAt, fs, foe, false); }
  else { box(back ? said(D.old.n, false, !open) : said(D.old.n, true, !open), L.oldAt, fs, me, open && !back); box(back || !D.ns.length ? D.new.n : said(D.new.n, true, !nopen), L.newAt, fs, me, back); }
  for (const z of on) if (z.at) { if (z.s) box(z.s, z.at, fs, C[z.p.c], true); else { c.globalAlpha = z.q.u ? .7 : 1; text(z.p.n, z.at[0], z.at[1], fs*.94, 600, C[z.p.c], true); c.globalAlpha = 1; } }
  const dark = D.blind.some(([a,b]) => t > a && t < b); $('nb').textContent = dark ? 'The Video Has No Minimap Here' : '';
  $('fill').style.width = 'calc(11px + ' + (100 * t / T).toFixed(2) + '% - ' + (22 * t / T).toFixed(2) + 'px)';
  const gone = D.flip - t, now = Math.floor(D.t0 + t); $('clk').textContent = HO ? `${Math.floor(now/60)}:${String(now%60).padStart(2,'0')}` : gone > .05 ? `${gone.toFixed(1)}s Before` : gone > -.8 ? 'The Spawn' : `${(-gone).toFixed(1)}s After`;
  D.steps.forEach((s,i) => { const o = t >= s.at - .001; st.children[i].classList.toggle('on', o); marks[i].classList.toggle('on', o); });
  vodSay();
  sc.setAttribute('aria-valuemin', 0); sc.setAttribute('aria-valuemax', T); sc.setAttribute('aria-valuenow', t.toFixed(1)); sc.setAttribute('aria-valuetext', $('clk').textContent);
}
function tick(now){ if (!playing) return;
  if (last !== null) { const dt = Math.min(.1, (now - last) / 1000); if (t >= T) { hold += dt; if (hold > 2.4) { t = 0; hold = 0; } } else t = Math.min(T, t + dt * speed); }
  last = now; draw(); requestAnimationFrame(tick); }
function fit(){ if (__AUTO__) return;
  try { const fe = window.frameElement; if (fe) { const h = Math.ceil(document.body.scrollHeight) + 4; if (Math.abs(fe.offsetHeight - h) > 2) fe.style.height = h + 'px'; } } catch (e) {} }
$('pp').textContent = 'Play'; window.addEventListener('resize', size); size(); setTimeout(fit, 300);
// it starts by itself the first time it's on screen
if (!calm) { const go = () => { if (!begun) play(true); }; if ('IntersectionObserver' in window) new IntersectionObserver((e, o) => { if (e.some(x => x.isIntersecting)) { o.disconnect(); go(); } }, {threshold: .35}).observe(cv); else go(); }
</script></body></html>"""


# ---------------------------------------------------------------- networks (Head to Head, Player) and the role radar
# Network colours come from the theme: each player in their team's colour (the app's ink or blue, in a few steps so
# teammates still tell apart), lines blending from one end's colour to the other's, and the theme's rust only for the
# strongest links and the player being hovered.
def net_colours(players, team_of: dict | None = None) -> dict:
    tc = team_col()
    if team_of:
        out, seen = {}, Counter()
        for p in players:
            t = team_of.get(p, "A")
            out[p] = ui.mix(tc.get(t, tc["A"]), ui.BG, min(.12 * seen[t], .42))
            seen[t] += 1
        return out
    n = max(len(players) - 1, 1)
    return {p: ui.ramp(1 - .6 * i / n) for i, p in enumerate(players)}


def show_svg(h: str) -> None:
    """Draw markup that holds an inline SVG drawing. st.html strips SVG, so these go through markdown's raw HTML,
    as one line (a blank line or an indent would turn part of it into text)."""
    st.markdown(re.sub(r"\s*\n\s*", " ", h), unsafe_allow_html=True)


def _slug(p: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(p))




def _net_svg(uid, W, layers, edges, col, sizes, lab_fs, r_max, top_n=3):
    """One drawing of the network at width W. layers: [(title, [nodes])]; edges: [(li, a, b, n, tags, tip)] from layer
    li to li + 1; sizes: {(li, node): total}. tags: players the edge belongs to (hovering any of them keeps it lit)."""
    nmax = max(len(ns) for _, ns in layers)
    row = 54 if W > 600 else 50
    H = 46 + nmax * row + 10
    padl = 92 if W > 600 else 70
    xs = [padl + i * (W - 2 * padl) / max(len(layers) - 1, 1) for i in range(len(layers))]
    pos = {}
    for li, (_, ns) in enumerate(layers):
        off = 46 + (nmax - len(ns)) * row / 2 + row / 2
        for j, p in enumerate(ns):
            pos[(li, p)] = (xs[li], off + j * row)
    emax = max((e[3] for e in edges), default=1)
    smax = max(sizes.values(), default=1)
    defs, paths, nodes = [], [], []
    tops = {(e[0], e[1], e[2]) for e in sorted(edges, key=lambda e: -e[3])[:top_n]}
    for k, (li, a, b, n_, tags, tip_) in enumerate(sorted(edges, key=lambda e: e[3])):
        (x1, y1), (x2, y2) = pos[(li, a)], pos[(li + 1, b)]
        gid = f"{uid}g{W}_{k}"
        ca, cb = (ui.INK, ui.INK) if (li, a, b) in tops else (col[a], col[b])
        defs.append(f"<linearGradient id='{gid}' gradientUnits='userSpaceOnUse' x1='{x1:.0f}' y1='0' x2='{x2:.0f}' y2='0'>"
                    f"<stop offset='0' stop-color='{ca}'/><stop offset='1' stop-color='{cb}'/></linearGradient>")
        w_ = .7 + 3.6 * (n_ / emax)
        op = .16 + .5 * (n_ / emax) if (li, a, b) not in tops else .95
        cx = (x2 - x1) * .45
        cls = " ".join(f"t-{_slug(t)}" for t in tags)
        paths.append(f"<path class='ed {cls}' d='M{x1:.1f},{y1:.1f} C{x1 + cx:.1f},{y1:.1f} {x2 - cx:.1f},{y2:.1f} {x2:.1f},{y2:.1f}' "
                     f"stroke='url(#{gid})' stroke-width='{w_:.1f}' stroke-opacity='{op:.2f}' fill='none' stroke-linecap='round' "
                     f"pathLength='1' style='animation-delay:{.15 + k * .012:.2f}s'><title>{tip_}</title></path>")
    for li, (title, ns) in enumerate(layers):
        anchor = "end" if li == 0 else "start"
        for p in ns:
            x, y = pos[(li, p)]
            r = 3.5 + (r_max - 3.5) * (sizes.get((li, p), 0) / smax) ** .5
            lx = x - r - 9 if li == 0 else x + r + 9
            if 0 < li < len(layers) - 1:
                lx, anchor_ = x, "middle"
                ly = y - r - 7
            else:
                anchor_, ly = anchor, y + lab_fs * .36
            nodes.append(f"<g class='nd t-{_slug(p)}' tabindex='0'><circle cx='{x:.1f}' cy='{y:.1f}' r='{r + 9:.1f}' fill='transparent'/>"
                         f"<circle cx='{x:.1f}' cy='{y:.1f}' r='{r:.1f}' fill='{col[p]}'/>"
                         f"<text x='{lx:.1f}' y='{ly:.1f}' text-anchor='{anchor_}' font-size='{lab_fs}' font-weight='600' fill='{ui.INK}' "
                         f"paint-order='stroke' stroke='{ui.BG}' stroke-width='4' stroke-linejoin='round'>{p}</text>"
                         f"<title>{p} · {title}: {int(sizes.get((li, p), 0))}</title></g>")
        nodes.append(f"<text x='{xs[li]:.1f}' y='18' text-anchor='middle' font-size='{lab_fs - 2}' font-weight='500' "
                     f"fill='{ui.MUTED}'>{title}</text>")
    return (f"<svg viewBox='0 0 {W} {H:.0f}' width='100%' style='display:block; overflow:visible; font-family:inherit'>"
            f"<defs>{''.join(defs)}</defs><g>{''.join(paths)}</g>{''.join(nodes)}</svg>")


def network(uid, layers, edges, players, legend_note: str = "", colours: dict | None = None, team_of: dict | None = None) -> str:
    """A layered network in the style of a neural-network diagram: columns of player nodes (sized by how much flows
    through them), curved edges between neighbouring columns, thicker and brighter the more often that link
    happened, coloured from one player's colour to the other's. Hover or tap a player to light up only their links.
    A wide drawing and a phone drawing are both built; the container width picks one. colours: extra node colours
    (a middle layer that isn't players); team_of: {player: "A"/"B"} for the team colours."""
    col = {**net_colours(players, team_of), **(colours or {})}
    sizes = Counter()
    for li, a, b, n_, *_ in edges:
        sizes[(li, a)] += n_; sizes[(li + 1, b)] += n_
    wide = _net_svg(uid, 900, layers, edges, col, sizes, 16, 8)
    narrow = _net_svg(uid, 400, layers, edges, col, sizes, 14, 6)
    hl = "".join(f".{uid}:has(.nd.t-{q}:hover) .ed:not(.t-{q}), .{uid}:has(.nd.t-{q}:focus) .ed:not(.t-{q}) {{ stroke-opacity:.05; }}"
                 f".{uid}:has(.nd.t-{q}:hover) .nd:not(.t-{q}), .{uid}:has(.nd.t-{q}:focus) .nd:not(.t-{q}) {{ opacity:.45; }}"
                 f".{uid}:has(.nd.t-{q}:hover) .ed.t-{q}, .{uid}:has(.nd.t-{q}:focus) .ed.t-{q} {{ stroke-opacity:.9; }}"
                 for q in (_slug(p) for p in players))
    css = (f"<style>.{uid} {{ container-type:inline-size; }} .{uid} .nw-n {{ display:none; }}"
           f"@container (max-width: 600px) {{ .{uid} .nw-w {{ display:none; }} .{uid} .nw-n {{ display:block; }} }}"
           f".{uid} .ed {{ stroke-dasharray:1; stroke-dashoffset:1; animation:cbnet 1.1s cubic-bezier(.2,.7,.2,1) forwards; transition:stroke-opacity .2s; }}"
           f".{uid} .nd {{ cursor:pointer; outline:none; transition:opacity .2s; }}"
           f"@keyframes cbnet {{ to {{ stroke-dashoffset:0; }} }}"
           f"@media (prefers-reduced-motion: reduce) {{ .{uid} .ed {{ animation:none; stroke-dashoffset:0; }} }}{hl}</style>")
    return (f"{css}<div class='{uid}' style='margin-top:{FIG_TOP}px'><div class='nw-w'>{wide}</div><div class='nw-n'>{narrow}</div></div>"
            + ui.legend([(f"<svg width='34' height='10' style='vertical-align:middle'><line x1='1' y1='5' x2='33' y2='5' stroke='{ui.MUTED}' stroke-width='.8'/></svg>"
                          f"<svg width='34' height='10' style='vertical-align:middle'><line x1='1' y1='5' x2='33' y2='5' stroke='{ui.MUTED}' stroke-width='4'/></svg>",
                          "Rarely → Often"), (ui.swatch(ui.INK, 18, 3), "The 3 Strongest Links")]) + (foot(legend_note) if legend_note else ""))


def top_links(items, n: int = 4) -> str:
    """The strongest links under a network, as a short ranked line each: items [(text, count)]."""
    items = sorted(items, key=lambda x: -x[1])[:n]
    if not items:
        return ""
    cells = "".join(f"<div style='display:flex; justify-content:space-between; gap:12px; padding:7px 0; border-bottom:1px solid {ui.RULE}'>"
                    f"<span>{t}</span><span class='cbn' style='font-weight:600'>{c}</span></div>" for t, c in items)
    return (f"<div style='margin-top:18px; margin-bottom:4px; {ui.LIST}; color:{ui.INK}'>Strongest Links</div>"
            f"<div style='display:grid; grid-template-columns:repeat(auto-fit, minmax(260px, 1fr)); gap:0 28px; font-size:14px'>{cells}</div>")


def circle_net(uid, players, team_of: dict, pairs: dict, tip, ends: tuple = ("", ""), legend: list | None = None, top_n: int = 3) -> str:
    """Every player once, around a circle (one team down the left, the other down the right), and one ribbon for each
    pair: its width at each end is how often that end's player did the thing to the other (kills on them, trades for
    them), so the wider end is who leads the pair. pairs: {(a, b): (a_to_b, b_to_a)}; tip(a, b, ab, ba): the hover
    line. The strongest ribbons are in the theme's rust."""
    col = net_colours(players, team_of)
    S, cx, cy, R = 560, 280, 280, 190
    n = max(len(players), 1)
    ang = {p: math.pi / 2 + (i + .5) * 2 * math.pi / n for i, p in enumerate(players)}
    pt = lambda p, r=R: (cx + r * math.cos(ang[p]), cy + r * math.sin(ang[p]))  # noqa: E731
    mx = max([max(v) for v in pairs.values()] or [1]) or 1
    tot = Counter()
    for (a, b), (ab, ba) in pairs.items():
        tot[a] += ab + ba; tot[b] += ab + ba
    tmax = max(tot.values() or [1])
    tops = {k for k, _ in sorted(pairs.items(), key=lambda kv: -sum(kv[1]))[:top_n]}
    defs, rib = [], []
    for k, ((a, b), (ab, ba)) in enumerate(sorted(pairs.items(), key=lambda kv: sum(kv[1]))):
        (ax, ay), (bx, by) = pt(a, R - 8), pt(b, R - 8)
        mxp, myp = (ax + bx) / 2, (ay + by) / 2
        Cx, Cy = cx + .22 * (mxp - cx), cy + .22 * (myp - cy)
        wa, wb = 1 + 11 * ab / mx, 1 + 11 * ba / mx
        def perp(px, py):
            dx, dy = Cx - px, Cy - py; L_ = math.hypot(dx, dy) or 1
            return -dy / L_, dx / L_
        nax, nay = perp(ax, ay); nbx, nby = perp(bx, by)
        mdx, mdy = by - ay, -(bx - ax); L_ = math.hypot(mdx, mdy) or 1; mdx, mdy = mdx / L_, mdy / L_
        if mdx * nax + mdy * nay < 0:
            mdx, mdy = -mdx, -mdy
        h_ = (wa + wb) / 4
        d = (f"M{ax + nax * wa / 2:.1f},{ay + nay * wa / 2:.1f} Q{Cx + mdx * h_:.1f},{Cy + mdy * h_:.1f} {bx - nbx * wb / 2:.1f},{by - nby * wb / 2:.1f} "
             f"L{bx + nbx * wb / 2:.1f},{by + nby * wb / 2:.1f} Q{Cx - mdx * h_:.1f},{Cy - mdy * h_:.1f} {ax - nax * wa / 2:.1f},{ay - nay * wa / 2:.1f} Z")
        gid = f"{uid}c{k}"
        top = (a, b) in tops
        ca, cb = (ui.INK, ui.INK) if top else (col[a], col[b])
        defs.append(f"<linearGradient id='{gid}' gradientUnits='userSpaceOnUse' x1='{ax:.0f}' y1='{ay:.0f}' x2='{bx:.0f}' y2='{by:.0f}'>"
                    f"<stop offset='0' stop-color='{ca}'/><stop offset='1' stop-color='{cb}'/></linearGradient>")
        op = .9 if top else .18 + .4 * (ab + ba) / (2 * mx)
        rib.append(f"<path class='ed rb t-{_slug(a)} t-{_slug(b)}' d='{d}' fill='url(#{gid})' fill-opacity='{op:.2f}' style='animation-delay:{.1 + k * .02:.2f}s'>"
                   f"<title>{tip(a, b, ab, ba)}</title></path>")
    nodes = []
    for p in players:
        x, y = pt(p)
        r = 4 + 5 * (tot[p] / tmax) ** .5
        lx, ly = pt(p, R + r + 14)
        c_ = math.cos(ang[p])
        anc = "middle" if abs(c_) < .3 else ("start" if c_ > 0 else "end")
        nodes.append(f"<g class='nd t-{_slug(p)}' tabindex='0'><circle cx='{x:.1f}' cy='{y:.1f}' r='{r + 10:.1f}' fill='transparent'/>"
                     f"<circle cx='{x:.1f}' cy='{y:.1f}' r='{r:.1f}' fill='{col[p]}'/>"
                     f"<text x='{lx:.1f}' y='{ly + 5:.1f}' text-anchor='{anc}' font-size='16' font-weight='600' fill='{ui.INK}'>{p}</text>"
                     f"<title>{p}: {int(tot[p])}</title></g>")
    hl = "".join(f".{uid}:has(.nd.t-{q}:hover) .ed:not(.t-{q}), .{uid}:has(.nd.t-{q}:focus) .ed:not(.t-{q}) {{ fill-opacity:.04; }}"
                 f".{uid}:has(.nd.t-{q}:hover) .nd:not(.t-{q}), .{uid}:has(.nd.t-{q}:focus) .nd:not(.t-{q}) {{ opacity:.45; }}"
                 f".{uid}:has(.nd.t-{q}:hover) .ed.t-{q}, .{uid}:has(.nd.t-{q}:focus) .ed.t-{q} {{ fill-opacity:.85; }}"
                 for q in (_slug(p) for p in players))
    css = (f"<style>.{uid} .rb {{ transform-origin:{cx}px {cy}px; animation:cbrib .9s cubic-bezier(.2,.7,.2,1) both; transition:fill-opacity .2s; }}"
           f".{uid} .nd {{ cursor:pointer; outline:none; transition:opacity .2s; }}"
           f"@keyframes cbrib {{ from {{ opacity:0; transform:scale(.6); }} }}"
           f"@media (prefers-reduced-motion: reduce) {{ .{uid} .rb {{ animation:none; }} }}{hl}</style>")
    svg = (f"<svg viewBox='-40 50 {S + 80} {S - 100}' width='100%' style='display:block; max-width:680px; margin:0 auto; overflow:visible; font-family:inherit'>"
           f"<defs>{''.join(defs)}</defs><g>{''.join(rib)}</g>{''.join(nodes)}</svg>")
    keys = legend if legend is not None else []
    return (css + f"<div class='{uid}' style='margin-top:{FIG_TOP}px'>{svg}</div>"
            + ui.legend(keys + [(ui.swatch(ui.INK, 18, 4), f"The {top_n} Strongest Pairs")]))


def radar(axes_, vals, raw_txt, colour, who: str, role: str = "") -> str:
    """The role fingerprint: one six-sided shape, each corner how far up the league the player ranks on that thing
    (centre: lowest, edge: highest), over the league's middle (dashed). raw_txt: the player's own number per corner."""
    W, H, cx, cy, R = 460, 330, 230, 168, 104
    k = len(axes_)
    ang = [-math.pi / 2 + 2 * math.pi * i / k for i in range(k)]
    pt = lambda i, f: (cx + R * f * math.cos(ang[i]), cy + R * f * math.sin(ang[i]))  # noqa: E731
    rings = "".join(f"<polygon points='{' '.join(f'{x:.1f},{y:.1f}' for x, y in (pt(i, f) for i in range(k)))}' fill='none' stroke='{ui.RULE}' stroke-width='1'/>"
                    for f in (.25, .5, .75, 1))
    spokes = "".join(f"<line x1='{cx}' y1='{cy}' x2='{pt(i, 1)[0]:.1f}' y2='{pt(i, 1)[1]:.1f}' stroke='{ui.RULE}' stroke-width='1'/>" for i in range(k))
    mid = f"<polygon points='{' '.join(f'{x:.1f},{y:.1f}' for x, y in (pt(i, .5) for i in range(k)))}' fill='none' stroke='{ui.MUTED}' stroke-width='1.2' stroke-dasharray='4 4'/>"
    shape = " ".join(f"{x:.1f},{y:.1f}" for x, y in (pt(i, max(v, .04)) for i, v in enumerate(vals)))
    poly = (f"<polygon class='cb-rad' points='{shape}' fill='{colour}' fill-opacity='.22' stroke='{colour}' stroke-width='2.5' stroke-linejoin='round'/>"
            + "".join(f"<circle cx='{pt(i, max(v, .04))[0]:.1f}' cy='{pt(i, max(v, .04))[1]:.1f}' r='4.5' fill='{colour}'/>" for i, v in enumerate(vals)))
    labs = ""
    for i, a in enumerate(axes_):
        x, y = pt(i, 1.16)
        anc = "middle" if abs(math.cos(ang[i])) < .3 else ("start" if math.cos(ang[i]) > 0 else "end")
        dy = -8 if math.sin(ang[i]) < -.5 else (14 if math.sin(ang[i]) > .5 else 0)
        labs += (f"<text x='{x:.1f}' y='{y + dy:.1f}' text-anchor='{anc}' font-size='16' font-weight='600' fill='{ui.INK}'>{a}</text>"
                 f"<text x='{x:.1f}' y='{y + dy + 18:.1f}' text-anchor='{anc}' font-size='14' fill='{ui.MUTED}'>{raw_txt[i]}</text>")
    svg = (f"<svg viewBox='0 0 {W} {H}' width='100%' style='display:block; max-width:520px; margin:0 auto; overflow:visible; font-family:inherit'>"
           f"{rings}{spokes}{mid}{poly}{labs}</svg>")
    css = ("<style>.cb-rad { transform-origin: 230px 168px; animation: cbrad .9s cubic-bezier(.2,.7,.2,1) both; }"
           "@keyframes cbrad { from { transform: scale(.2); opacity: 0; } } @media (prefers-reduced-motion: reduce) { .cb-rad { animation: none; } }</style>")
    return css + f"<div style='margin-top:{FIG_TOP}px'>{svg}</div>"


# ---------------------------------------------------------------- the explorer: a menu down the left, one view at a time on the right
class _Drawing(threading.local):
    """What's being drawn right now, kept apart for each visitor (every page run has its own thread): two people on the site
    at once must not change each other's spacing."""
    exploring = False      # True while a view inside the explorer draws: wide tables shrink to fit beside the menu
    first_h2 = False       # its first title is still to come


_DRAW = _Drawing()


def _roomy(bk: str) -> str:
    """The styles that give a view's title and its pickers a line each on a small laptop or a tablet."""
    return f"""/* a short row of choices beside a title ends where the line under it ends */
@media (min-width: 1240.02px) {{
  .st-key-{bk} [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:first-child .cb-h2) > [data-testid="stColumn"]:last-child [data-testid="stElementContainer"]:has(> [data-testid="stButtonGroup"]) {{ margin-left: auto !important; }}
}}
/* a small laptop or a tablet: a view's title (or its row of choices) has the line to itself, and its pickers the next one, or their words wouldn't fit */
@media (min-width: 641px) and (max-width: 1240px) {{
  .st-key-{bk} [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:first-child [data-testid="stButtonGroup"]):has(> [data-testid="stColumn"]:nth-child(3)) {{ flex-wrap: wrap !important; row-gap: 10px !important; }}
  .st-key-{bk} [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:first-child [data-testid="stButtonGroup"]):has(> [data-testid="stColumn"]:nth-child(3)) > [data-testid="stColumn"]:first-child {{ flex: 1 1 100% !important; width: 100% !important; min-width: 100% !important; }}
  .st-key-{bk} [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:first-child [data-testid="stButtonGroup"]):has(> [data-testid="stColumn"]:nth-child(3)) > [data-testid="stColumn"]:not(:first-child) {{ flex: 1 1 0 !important; width: auto !important; min-width: 0 !important; }}
  .st-key-{bk} [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:first-child .cb-h2) {{ flex-wrap: wrap !important; row-gap: 6px !important; }}
  .st-key-{bk} [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:first-child .cb-h2) > [data-testid="stColumn"]:first-child {{ flex: 1 1 100% !important; width: 100% !important; min-width: 100% !important; }}
  .st-key-{bk} [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:first-child .cb-h2) > [data-testid="stColumn"]:first-child [data-testid="stMarkdownContainer"] {{ margin-bottom: 0 !important; }}
  .st-key-{bk} [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:first-child .cb-h2) > [data-testid="stColumn"]:not(:first-child) {{ flex: 1 1 0 !important; width: auto !important; min-width: 0 !important; }}
  .st-key-{bk} [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:first-child .cb-h2) > [data-testid="stColumn"]:nth-child(3) {{ flex: 1.4 1 0 !important; }}
}}
"""


# every figure of the Stat Explorer, for a page with one menu of its own (a tournament's Stats): (group, view, the modes it reads)
FILM_VIEWS = ([("Gunfights", v, ("HP", "SND", "HJ")) for v in ("All Gunfight Stats", "K/D")] + [("Gunfights", "Opening Duels", ("HP", "SND"))]
              + [("Gunfights", v, ("HP", "SND", "HJ")) for v in ("Deaths Traded", "Teammates Traded", "Trading", "Fighting With Backup", "Fight Range", "Multi-Kills")]
              + [("Objective", v, ("HP",)) for v in ("New Hill Duels", "Rotations", "Hill Time by Phase")]
              + [("Objective", "SnD Overview", ("SND",)), ("Objective", "Hijack Overview", ("HJ",)), ("Objective", "Spike Reset Duels", ("HJ",)), ("Objective", "Spawns", ("HP", "HJ")),
                 *(("Movement", v, ("HP", "SND", "HJ")) for v in ("Pace and Aggression", "Movement Mix", "Watch the Difference")), ("Weapons", "Weapons and Headshots", ("HP", "SND", "HJ"))])

# the same for Advanced's other three tabs (Visualizations' search box lists them; film.py draws them, and leaves out one that has nothing to show yet)
PLAYER_VIEWS = [("", v, ("HP", "SND", "HJ")) for v in ("What Stands Out", "Map by Map", "Opponents", "Weapon Identity")] + [
    ("On the Map", "Map Habits", ("HP", "SND", "HJ")), ("On the Map", "Where They Play", ("HP", "SND", "HJ")), ("On the Map", "Opening Spots", ("SND",)), ("On the Map", "Hill Spots", ("HP",)), ("On the Map", "Spike Openings", ("HJ",))]
H2H_VIEWS = [("Everyone", "Kills Grid"), ("Everyone", "Who Kills Who"), ("Everyone", "Trade Network"), ("Everyone", "Unanswered Runs"), ("Two Players", "Matchup")]
MAP_VIEWS = [("Map Views", "Callouts", ("HP", "SND", "HJ")), ("Map Views", "Heatmaps", ("HP", "SND", "HJ")), ("Map Views", "Spawns", ("HP", "HJ")), ("Map Views", "Spawn Traps", ("HP", "HJ"))] + [
    ("Map Views", v, ("HP",)) for v in ("Who Took Each Hill", "Usual Spots", "Setting Up", "Power Spots", "Hill Breaks")] + [("Numbers", v, ("HP",)) for v in ("Spawn Sheet", "Rotations by Hill")] + [
    ("Map Views", "Opening Spots", ("SND", "HJ"))] + [("Map Views", v, ("SND",)) for v in ("Opening Routes", "First Bloods", "After the Plant")] + [("Numbers", v, ("SND",)) for v in ("Bomb Sites", "Site Hit Timing")] + [
    ("Map Views", v, ("HJ",)) for v in ("Spike Routes", "Pick-Ups and Carrier Deaths")] + [("Numbers", "Carry Survival", ("HJ",))]


def goers(name, items, fn):
    """Out-of-sight buttons the pictures' links press (motion.js), so a click changes the page without loading the app again."""
    items = list(items)
    with st.container(key=f"cbgo_{name}"):
        for k, x in enumerate(items):
            st.button(f"{name} {x}", key=f"gotvk_{name}_{k}", on_click=fn, args=(x,))
    return lambda x: f"gotvk_{name}_{items.index(x)}"


def presser(name: str, items, fn):
    """goers() for a long list: one out-of-sight control with an option for each, instead of a button each (the page has that much less to redraw on
    every click). Returns item -> the attributes its link carries: <a class='cbgo' {press(x)}>."""
    items = list(items); k = f"cbpr_{name}"

    def pressed():
        i = st.session_state.get(k)
        st.session_state[k] = None                     # (ready for the same one again)
        if i is not None and i < len(items):
            fn(items[i])
    if items:
        st.segmented_control(name, range(len(items)), key=k, on_change=pressed, label_visibility="collapsed")
    at = {x: i for i, x in enumerate(items)}
    return lambda x: f"data-g='{_slug(k)}' data-n='{at[x]}'"


def part(fn) -> None:
    """@K.part over a function draws it right there, as a part of the page of its own (st.fragment): a click inside it redraws that part and leaves
    the rest of the page alone, which is most of the wait. Nothing outside the part may depend on what's picked in it."""
    drawn = []

    @st.fragment
    def _part():
        if not drawn:
            drawn.append(1); fn()
            return
        try:                                       # on its own: ending early ends this part, as it would end the page
            fn()
        except (page.Stop, embed.Done):
            pass
    _part()


def explorer(key: str, items, title: str = "", accordion: bool = False, sections: bool = False):
    """A menu of views down the left, the picked view on the right. On a phone or a small tablet the menu is a row of wrapping buttons above the view.
    items: [(group, label)]. Returns (label, body): the label picked, and the column to draw it in (use `with body:`). The pick is remembered per key, so
    each tab and filter keeps its own. accordion: the groups open and close; on a phone they are one row of buttons, with the open group's views under it.
    sections: a view with no group, or alone in one, stands as a row of its own beside the groups.
    The menu is one piece of HTML that never changes (motion.js opens the groups and lights up what's pressed at once, then presses the view's button in a
    control out of sight), so a click has only the view itself to redraw. Draw it in a part() of its own."""
    vals = [f"{g}|{l}" for g, l in items]
    cur = st.session_state.get(key)
    asked = st.session_state.get("_found") == (key, cur)      # (the search box asked for this one: if it has nothing to show here, say so rather than open another without a word)
    if asked:
        st.session_state.pop("_found")
    miss = cur.split("|")[-1] if asked and cur not in vals else ""
    if cur not in vals:
        cur = st.session_state[key] = vals[0]
    mk, bk, pk = f"cbxm_{key}", f"cbxb_{key}", f"cbxp_{key}"
    mc, bc, pc_ = ("st-key-" + re.sub(r"[^\w-]", "-", k) for k in (mk, bk, pk))          # (the keys as Streamlit writes them into a class name)
    q = lambda t: escape(t, quote=True)  # noqa: E731
    of_g: dict = {}
    for n, (g, lab) in enumerate(items):
        of_g.setdefault(g, []).append((n, lab))
    alone = lambda g: sections and (not g or len(of_g[g]) == 1)  # noqa: E731
    row = lambda n, lab, icon="", cls="": f"<button type='button' class='cbx-v{cls}' data-n='{n}' data-v='{q(vals[n])}'>{icon}<span>{escape(lab)}</span></button>"  # noqa: E731
    out, open_g = "", None
    for k, (g, vv) in enumerate(of_g.items()):
        if alone(g):
            out += "".join(row(n, g or lab, icons.of(g or lab), " top") for n, lab in vv)
            continue
        here = any(vals[n] == cur for n, _ in vv)
        open_g = k if here else open_g
        if accordion:
            out += (f"<div class='cbx-g' data-k='{k}'><button type='button' class='cbx-h'>{icons.of(g)}<span>{escape(g)}</span><small>{len(vv)}</small><i></i></button>"
                    f"<div class='cbx-w'><div>{''.join(row(n, lab) for n, lab in vv)}</div></div></div>")
        else:
            out += (f"<div class='cbx-s'>{escape(g)}</div>" if g else "") + "".join(row(n, lab, icons.of(lab), " top") for n, lab in vv)

    def pressed():
        n = st.session_state.get(pk); st.session_state[pk] = None
        if n is not None and n < len(vals):
            st.session_state[key] = vals[n]
    m, on = f".{mc}", f"[data-n='{vals.index(cur)}']"
    st.html(f"<style>{explorer_css()}{_roomy(bk)}</style>")
    st.html(f"<style>{m} .cbx:not(.busy) button{on} {{ {_ON} }} {m} .cbx:not(.busy) {on}::before {{ opacity:1; }}"
            + (f" {m} .cbx-g[data-k='{open_g}']:not(.shut) {{ {_OPEN} }}" if open_g is not None else "") + "</style>")
    menu, body = st.columns([1, 3.5], gap="medium")
    with menu, st.container(key=mk):
        st.markdown(f"<nav class='cbx{' fold' if accordion else ''}' data-for='{q(key)}' data-p='{pc_}' data-b='{bc}' aria-label='{q(title or 'Views')}'>"
                + (f"<div class='cbx-t'>{escape(title)}</div>" if title else "") + f"<div class='cbx-l'>{out}</div></nav>", unsafe_allow_html=True)
        st.segmented_control(title or "View", range(len(vals)), key=pk, on_change=pressed, label_visibility="collapsed")
    _DRAW.exploring = _DRAW.first_h2 = True
    out = body.container(key=bk)
    if miss:
        out.markdown(ui.note(f"Nothing under {escape(miss)} with these picks yet. Another player, mode or map may have it.", 0, 14), unsafe_allow_html=True)
    g_cur, l_cur = cur.split("|", 1)
    where = g_cur if g_cur != l_cur else ""
    if sections and not where:                       # (its title says it all)
        with out:
            ui.screen(key, cur)
        return l_cur, out
    out.markdown(f"<div class='cbx-loc'>{escape(where or title) + '<i>›</i>' if where or title else ''}<b>{escape(l_cur)}</b>{ui.mark(key, cur)}</div>", unsafe_allow_html=True)
    return l_cur, out


_ON = "background:var(--cb-navon); color:var(--cb-ink); font-weight:600;"
_OPEN = "--o:1fr; --t:225deg; --d:block; --s:visible; --hb:var(--cb-ink);"


def explorer_css() -> str:
    """The menu of views (explorer): one quiet panel. Rows are 38 pixels, words start on one line down the whole menu, and the view that's open has the sidebar's
    own marking with a bar at its left edge."""
    I, R2, MU = ui.INK, ui.RULE2, ui.MUTED
    tint = f"color-mix(in srgb, {I} 7%, transparent)"
    return f"""
[class*="st-key-cbxp_"] {{ position:absolute !important; width:1px !important; height:1px !important; overflow:hidden !important; clip-path:inset(50%); pointer-events:none; }}
[class*="st-key-cbxm_"] {{ gap:0 !important; }}
.cbx {{ position:relative; border:1px solid {R2}; background:{ui.GLASS2}; color:{I}; font-size:14.5px; line-height:1.25; }}
.cbx-t {{ padding:14px 16px 13px; border-bottom:1px solid {R2}; font-size:15px; font-weight:600; line-height:1.25; }}
.cbx-l {{ padding:6px; }}
.cbx button {{ all:unset; box-sizing:border-box; position:relative; display:flex; align-items:center; gap:11px; width:100%; min-height:38px; padding:8px 10px 8px 12px; cursor:pointer; -webkit-tap-highlight-color:transparent; transition:background .12s; }}
.cbx button:hover {{ background:{tint}; }} .cbx button:focus-visible {{ outline:2px solid {I}; outline-offset:-2px; }}
.cbx svg {{ flex:none; width:18px; height:18px; opacity:.72; }} .cbx svg.w {{ width:27px; height:16px; margin:0 -5px 0 -4px; opacity:.9; }} .cbx button:hover svg, .cbx .go svg, .cbx [aria-current] svg {{ opacity:1; }}
.cbx span {{ flex:1; min-width:0; }}
.cbx-v::before {{ content:""; position:absolute; left:0; top:0; bottom:0; width:3px; background:var(--cb-ink); opacity:0; }}
.cbx button.go {{ {_ON} }} .cbx .go::before {{ opacity:1; }}
.cbx-s {{ padding:14px 12px 7px; font-size:12.5px; font-weight:500; line-height:1.3; color:{MU}; }} .cbx-s:first-child {{ padding-top:6px; }}
.cbx-v + .cbx-s {{ margin-top:8px; border-top:1px solid {ui.RULE}; }}
.cbx-g {{ --o:0fr; --t:45deg; --d:none; --s:hidden; --hb:var(--cb-rule2); }} .cbx-g.open {{ {_OPEN} }}
.cbx-h {{ gap:9px !important; }} .cbx-h svg {{ margin-right:2px; }} .cbx-h small {{ font-size:12.5px; color:{MU}; font-variant-numeric:tabular-nums; }}
.cbx-h i {{ flex:none; width:7px; height:7px; margin:0 3px 0 1px; border:solid {MU}; border-width:0 1.5px 1.5px 0; transform:translateY(-2px) rotate(var(--t)); transform-origin:60% 60%; transition:transform .18s; }}
.cbx-w {{ display:grid; grid-template-rows:var(--o); transition:grid-template-rows .18s ease-out; }}
.cbx-w > div {{ position:relative; min-height:0; overflow:hidden; visibility:var(--s); transition:visibility .18s; }}
.cbx-w .cbx-v {{ min-height:34px; padding:6px 6px 6px 39px; font-size:14px; }} .cbx-w .cbx-v:last-child {{ margin-bottom:6px; }}
.cbx-w > div::before {{ content:""; position:absolute; left:20px; top:2px; bottom:8px; width:1px; background:{R2}; }}
/* the view while the next one is on its way */
[class*="st-key-cbxb_"] {{ transition:opacity .15s; }} [class*="st-key-cbxb_"][data-wait] {{ opacity:.45; }}
[class*="st-key-cbxb_"] th {{ white-space:normal !important; }}
/* where you are, over the view */
.cbx-loc {{ font-size:13px; color:{MU}; font-weight:500; line-height:1.2; margin:2px 0 -6px; }}
.cbx-loc b {{ color:{I}; font-weight:600; }} .cbx-loc i {{ font-style:normal; margin:0 7px; }}
[data-testid="stElementContainer"]:has(.cbx-loc) {{ margin:0 !important; }}
/* beside its view the menu stays in sight as the page scrolls. Only there: on a phone (or one on its side) the view sits under it */
@media (min-width:1001px) and (min-height:560px) {{ [data-testid="stColumn"]:has([class*="st-key-cbxm_"]) {{ position:sticky; top:56px; align-self:flex-start; }}
  .cbx-l {{ max-height:calc(100vh - 128px); overflow-y:auto; overscroll-behavior:contain; scrollbar-width:thin; }} }}
/* a small laptop: the menu is narrow there, so its padding gives way before its words do */
@media (min-width:1001px) and (max-width:1240px) {{ [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:has(> * [class*="st-key-cbxm_"]) {{ flex:0 0 164px !important; width:164px !important; min-width:164px !important; }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:has(> * [class*="st-key-cbxm_"]) + [data-testid="stColumn"] {{ flex:1 1 0 !important; width:auto !important; min-width:0 !important; }} .cbx {{ font-size:14px; }} .cbx-l {{ padding:6px 5px; }} .cbx-t {{ padding:13px 13px 12px; }} .cbx button {{ gap:9px; padding:8px 7px 8px 9px; }} .cbx svg {{ width:16px; height:16px; }} .cbx svg.w {{ width:26px; height:15px; margin:0 -5px; }}
  .cbx-w .cbx-v {{ padding:6px 6px 6px 34px; font-size:13.5px; }} .cbx-w > div::before {{ left:16px; }} .cbx-s {{ padding-left:9px; }} }}
/* a phone, a phone on its side, a small tablet: the menu goes on top, a row of buttons (and the open group's views in a row under it) */
@media (max-width:1000px) {{
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [class*="st-key-cbxm_"]) {{ flex-wrap:wrap !important; row-gap:32px !important; }}
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [class*="st-key-cbxm_"]) > [data-testid="stColumn"] {{ flex:1 1 100% !important; width:100% !important; min-width:100% !important; }}
  .cbx {{ border:0; background:none; font-size:14px; }} .cbx-t {{ padding:0 0 10px; }}
  .cbx-l {{ display:flex; flex-wrap:wrap; gap:6px; padding:12px 0 0; }} .cbx-s {{ flex:1 1 100%; padding:8px 0 2px; }} .cbx-s:first-child {{ padding-top:0; }} .cbx-v + .cbx-s {{ margin-top:2px; border:0; }}
  .cbx button {{ width:auto; min-height:38px; gap:8px; padding:7px 12px 7px 10px; border:1px solid {R2}; }} .cbx span {{ flex:none; }} .cbx svg {{ width:16px; height:16px; }} .cbx svg.w {{ width:26px; height:15px; margin:0; }}
  .cbx-v::before {{ display:none; }} .cbx .go, .cbx-v[aria-current] {{ border-color:{I}; }}
  .cbx-h small {{ display:none; }} .cbx-h i {{ margin-left:1px; }}
  .cbx-g {{ display:contents; }} .cbx-g .cbx-h {{ border-color:var(--hb); }} .cbx-w {{ display:var(--d); order:2; flex:1 1 100%; margin-top:2px; padding-top:8px; border-top:1px solid {R2}; }}
  .cbx-w > div {{ display:flex; flex-wrap:wrap; gap:6px; visibility:visible; overflow:visible; }} .cbx-w > div::before {{ display:none; }}
  .cbx-w .cbx-v {{ min-height:34px; padding:5px 11px; font-size:13.5px; }} .cbx-w .cbx-v:last-child {{ margin-bottom:0; }}
  .cbx-loc {{ margin-bottom:6px; }} [class*="st-key-cbxb_"] .cb-pc0 td {{ white-space:normal !important; }}
}}
"""


def explored() -> None:
    """Call once the explorer's view has drawn (the page goes back to full-width tables)."""
    _DRAW.exploring = _DRAW.first_h2 = False


def team_legend(ms, team_of: dict) -> list:
    """Legend items for the networks' team colours: each side's colour and its players (or the team names, for one game)."""
    tc = team_col()
    one = len(ms) == 1
    out = []
    for t in ("A", "B"):
        pl = [p for p, s_ in team_of.items() if s_ == t]
        if not pl:
            continue
        lab = (ms[0].get(f"team_{t.lower()}") or f"Team {t}") if one else " · ".join(pl)
        out.append((ui.swatch(tc[t], 14, 10), lab))
    return out
