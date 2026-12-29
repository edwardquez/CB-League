"""The detail behind the scoreboard, from the VOD results attached to saved maps (Scorekeeper → League Admin → VOD Results). Three
pages show parts of it (cbl/ui/embed.py), each with its own tabs:
  Film Room (pages/9)                   Overview: how it works (the clip), the latest VOD'd games
                                        VOD/Breakdown: what happened in one game (pick the series, then the map)
  Visualizations → Advanced (pages/8)   Tendencies: how everyone plays, compared, metric by metric
                                        Player: one player in full
                                        Head to Head: who against whom
                                        Maps & Modes: one map at a time (hills, sites, routes, heatmaps), or Every Map (last in the list)
  Tournaments (pages/10)                one match's maps (ONLY), or one figure over all of its maps (VIEW)

Advanced's tabs have the same filter row under them: mode on the left, map on the right. Only maps
with a VOD count, and every figure says how many. The saved scoreboard stays the official stats: K/D, kills, hill time,
plants, dunks and throw-ins come from it; the rest is what only the video shows. Numbers: cbl/stats/film.py; building
blocks: cbl/ui/film_kit.py.
"""
from collections import Counter
import math
import statistics

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from cbl import data
from cbl.stats import film as F, reads as R
from cbl.ui import embed, film_kit as K, map_views as V, tourney_view as TV
from cbl.ui import page, styles as ui
from cbl.ui.film_kit import (FIG_TOP, HEAT, MAP_H2, MN, SHORT, SIDE_COL, SMALL, axes, f1, f2, fig_gap, foot, from_maps, h2, head, intro, plot,
                             pname, rule, secs, sub)

EMBED = globals()["EMBED"]                  # what the page showing this asked for (cbl/ui/embed.py)
PRACTICE = data.practice_here()             # practice mode on: show the VOD results attached in practice (nothing is saved)
season = EMBED.season
TAB = EMBED.key                             # where the picked tab is kept
MAPS_AT = EMBED.maps_at                     # where the map views are, for the captions that point there
ADV = EMBED.key != "fr_tab"                 # this is Visualizations → Advanced (or a tournament's stats)
VIEW = getattr(EMBED, "view", None)          # just this one figure of the Stat Explorer (or "HEADLINES")
FILM = bool(getattr(EMBED, "film", False))   # the Film Room itself: the league's games, one at a time
ONLY = getattr(EMBED, "only", None)          # just these maps (a tournament): the page around it has the title, the pickers and the score
if PRACTICE and not ONLY:
    ui.html(ui.note("Practice Mode · showing the VOD results attached in practice. "
                    "Nothing here is saved; leave practice in the Scorekeeper to see the real data.", 4, 13))
tid = page.title_id(season)
TEAM_COL = K.team_col()
pc = ui.pct

# ---------------------------------------------------------------- the data
idx = data.vod_index()
meta = {m["id"]: m for m in data.vod_targets()}
kinds = {v.get("kind") for v in idx if v["_id"] in meta}
if not idx or not kinds:
    ui.splash("No VOD Results Yet",
              f"{'This half' if ADV else 'The Film Room'} fills in once a map's VOD is attached. Run the VOD reader on the recording, then attach its results "
              "in the Scorekeeper (League Admin → VOD Results) to the map it belongs to.", "Waiting for the tape")
    page.stop()


def in_season(v):
    return tid is None or v.get("title") == tid


ids_all = [v["_id"] for v in idx if v["_id"] in meta and (v["_id"] in ONLY if ONLY else in_season(v))]
kind = "league"
if (to_ := meta.get(st.query_params.get("map") or "")) and to_["id"] in ids_all:          # a link to one game: the league's or a tournament's
    st.session_state["fr_kind"] = to_["kind"]
if "tournament" in {meta[i]["kind"] for i in ids_all} and "league" in {meta[i]["kind"] for i in ids_all}:
    kind = st.segmented_control("Games", ["league", "tournament"], default="league", required=True, key="fr_kind", label_visibility="collapsed",
                                format_func={"league": "League", "tournament": "Tournaments"}.get) or "league"
elif ids_all:
    kind = meta[ids_all[0]]["kind"]
ids = [i for i in ids_all if meta[i]["kind"] == kind]
if not ids:
    # a season with no film at all (Black Ops 7 came before the VOD reader): say so, and offer the latest one with film
    ts_ = data.titles()
    with_film = [t for t in ts_ if any(meta[v["_id"]].get("title") == t for v in idx if v["_id"] in meta)]
    if tid and with_film and tid not in with_film:
        name_, latest_ = ts_.get(tid, {}).get("name", tid), with_film[-1]
        lname_ = ts_.get(latest_, {}).get("name", latest_)
        def _to_latest():
            st.session_state["season"] = latest_; st.session_state["_pick_season"] = latest_
        ui.splash(f"{name_} Was Played Before the VOD Reader",
                  (f"The advanced stats start with {lname_}: every map recorded from then on. Everything {name_} has is under Traditional." if ADV else
                   f"The Film Room starts with {lname_}: every map recorded from then on. Its stats are all on the other pages."),
                  "Oreo checked. No tape.", f"Show {lname_}", _to_latest)
    else:
        ui.splash(f"No VOD Results in {data.season_label(season)}", "Pick another season, or attach a VOD to one of this season's maps.", "Oreo checked. No tape.")
    page.stop()
ALL = F.maps([d for d in (data.vod(i) for i in ids) if d], meta)
K.learn_maps(ALL)
if tid:                                     # one season: "Series 1 · Map 3", as the Series Log names them
    for m_ in ALL:
        m_["label"] = meta[m_["id"]].get("short") or m_["label"]

# coverage: how much of the season has a VOD
cov = F.coverage(ALL)["by_mode"]
modes = [m for m in ("HP", "SND", "HJ") if cov.get(m)]
if kind == "league":
    e = data.engine(tid)
    total = 0 if e.empty else int(e.maps[e.maps["mode"].isin(list(MN))].shape[0])
    of = f"{len(ALL)} of {total}" if tid and total else str(len(ALL))
else:
    of = str(len(ALL))
ui.html(K.CM.CSS if ONLY else
        "<div style='display:flex; justify-content:space-between; align-items:baseline; gap:8px'>" + ui.label("Maps with a VOD", margin_top=8)
        + f"<span style='font-size:13px; color:{ui.MUTED}'>{of} {'maps' if kind == 'league' else 'tournament maps'}</span></div>"
        + ui.mode_bar({k: cov[k] for k in modes}, SHORT, "Maps with a VOD") + "<div style='height:28px'></div>" + K.CM.CSS)


def open_map(mid):
    """Show one game in VOD/Breakdown (from Overview's cards or the Series Log's link)."""
    m_ = meta[mid]
    g_ = m_.get("series_id") or (m_.get("short") or m_.get("label") or "").split(" · Map")[0]
    st.session_state[TAB] = "map"; st.session_state["fr_mb_series"] = g_
    st.session_state[f"fr_mb_map_{g_}"] = mid


q = st.query_params.get("map")          # the Series Log's link to one map: open its breakdown
if q in ids:
    open_map(q)
    del st.query_params["map"]
qg = st.query_params.get("series")      # the Series Log's Advanced Recap: that series in VOD/Breakdown, its first VOD'd map
if qg:
    first = sorted((mid for mid in ids if meta[mid].get("series_id") == qg), key=lambda mid: meta[mid].get("short") or "")
    if first:
        open_map(first[0])
    del st.query_params["series"]
qs = st.query_params.get("scout")       # a player's page: scout them
if qs:
    st.session_state[TAB] = "scout"; st.session_state["fr_scout"] = qs; page.forget("frs_mode")
    del st.query_params["scout"]
qh = st.query_params.get("h2h")         # Rivalries: the two teams' matchup, as "Player~Player"
if qh and "~" in qh:
    a_, b_ = qh.split("~", 1)
    st.session_state[TAB] = "h2h"; st.session_state["fr_ma"] = a_; st.session_state[f"fr_mb_{a_}"] = b_; st.session_state["fr_h2hx"] = "Two Players|Matchup"
    del st.query_params["h2h"]
qm = st.query_params.get("onmap")       # Maps & Modes: one map's Map Explorer, as "MODE~Map"
if qm and "~" in qm:
    mo_, mp_ = qm.split("~", 1)
    st.session_state[TAB] = "maps"; st.session_state["frm_mode"] = mo_; st.session_state[f"frm_map_{mo_}"] = mp_
    del st.query_params["onmap"]
tab = EMBED.tabs()


def filter_row(key, allow_all=True, pick_map=False, every=False, map_picker=True, key_line=True, also=None):
    """The filter row every tab shares, directly under the tabs: mode on the left, map on the right.
    pick_map: one map must be picked (no All Maps), the one with the most VOD games first; every: with pick_map, an
    Every Map option last. map_picker=False: mode only (the section that needs a map has its own picker). Returns (mode or None, map or None, maps, teams). Teams (the stripe
    beside names) only show when the filters come down to one game: across games, line-ups change. also: {mode: [maps]}, more
    maps to pick from that have no VOD yet."""
    opts = (["ALL"] if allow_all and len(modes) > 1 else []) + modes
    c1, c2 = st.columns([1.4, 1], vertical_alignment="center")
    page.keep_to(f"{key}_mode", opts)
    with c1:
        mo = st.segmented_control("Mode", opts, default=opts[0], required=True, key=f"{key}_mode", label_visibility="collapsed",
                                  format_func=lambda o: "All Modes" if o == "ALL" else SHORT[o]) or opts[0]
    mo = None if mo == "ALL" else mo
    pool = [m for m in ALL if mo is None or m["mode"] == mo]
    names = sorted({m["map"] for m in pool})
    with c2:
        if not map_picker:
            mp = None
        elif pick_map:
            names = sorted(names, key=lambda x: (-sum(1 for m in pool if m["map"] == x), x))
            more = [x for x in (also or {}).get(mo, []) if x not in names]
            k_, now = f"{key}_map_{mo}", (tid, kind)
            if st.session_state.get(f"{k_}_in", now) != now and (was := st.session_state.get(k_)) in names + more:      # league to tournaments, or another season: a map with a
                st.session_state[k_] = was if was in names or not names else names[0]                                         # VOD there (set either way, so the picker says what's so there)
            st.session_state[f"{k_}_in"] = now; page.keep_to(k_, names + more + (["ALL"] if every else []))
            mp = st.selectbox("Map", names + more + (["ALL"] if every else []), key=k_, label_visibility="collapsed",
                              format_func=lambda o: f"Every {SHORT[mo]} Map" if o == "ALL" else f"{o} (no VOD yet)" if o in more else o)
            mp = None if mp == "ALL" else mp
        else:
            page.keep_to(f"{key}_map_{mo}", ["ALL"] + names)
            mp = st.selectbox("Map", ["ALL"] + names, key=f"{key}_map_{mo}", label_visibility="collapsed",
                              format_func=lambda o: "All Maps" if o == "ALL" else o)
            mp = None if mp == "ALL" else mp
    ms = [m for m in pool if mp is None or m["map"] == mp]
    tm = dict(ms[0]["team"]) if len(ms) == 1 else {}
    ui.screen(f"{key}_mode", f"{mo}|{pick_map and mp is None}")
    if key_line:              # the Maps tab puts the two teams in its map card instead (key_line=False)
        ui.html(K.team_key(ms, tm))
    return mo, mp, ms, tm


def figure_row(among):
    """The choices over one figure of a tournament's stats: only the modes that can be picked for it, and no choice that has one
    answer. All Modes is every map, as in the Stat Explorer. Returns what filter_row does."""
    have = [x for x in modes if x in among]
    opts = (["ALL"] if len(have) > 1 else []) + have
    of = lambda o: [m for m in ALL if o in ("ALL", m["mode"])]  # noqa: E731
    n_maps = {o: len({m["map"] for m in of(o)}) for o in opts}
    mo, mp = opts[0], "ALL"
    if len(opts) > 1 or n_maps[mo] > 1:
        c1, c2 = st.columns([1.7, 1], vertical_alignment="center")
        if len(opts) > 1:
            with c1:
                mo = st.segmented_control("Mode", opts, default=opts[0], required=True, key="tnf_mode", label_visibility="collapsed",
                                          format_func=lambda o: "All Modes" if o == "ALL" else SHORT[o]) or opts[0]
        if n_maps[mo] > 1:
            with (c2 if len(opts) > 1 else c1):
                mp = st.selectbox("Map", ["ALL"] + sorted({m["map"] for m in of(mo)}), key=f"tnf_map_{mo}",
                                  label_visibility="collapsed", format_func=lambda o: "All Maps" if o == "ALL" else o)
    ms = [m for m in of(mo) if mp in ("ALL", m["map"])]
    tm = dict(ms[0]["team"]) if len(ms) == 1 else {}
    if len({(m["team_a"], m["team_b"]) for m in ms}) == 1:              # down to one match: its two teams in the colors they have on the page
        global TEAM_COL
        EMBED.lend(ms[0]["id"]); TEAM_COL = K.team_col()
    if tm:
        ui.html(K.team_key(ms, tm))
    return None if mo == "ALL" else mo, None if mp == "ALL" else mp, ms, tm


def rank_of(vals: dict, who, low=False):
    """'#2 of 6' for one player among everyone with a value, 'T2 of 6' when somebody has the same."""
    v = {p: x for p, x in vals.items() if x is not None}
    if who not in v or len(v) < 2:
        return ""
    r = 1 + sum(1 for x in v.values() if (x < v[who] if low else x > v[who]))
    return f"{'T' if sum(x == v[who] for x in v.values()) > 1 else '#'}{r} of {len(v)}"


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def med(v):
    return statistics.median(v) if v else None


def off_spawn(rts, r=70, keep=10):
    """Route points with the spawn toned down: everyone starts there, so near the spawn (the middle of where routes begin)
    only one point in `keep` counts. The spawn still glows, just not brightest."""
    starts = [r_["pts"][0] for r_ in rts if r_["pts"]]
    if not starts:
        return []
    cx, cy = statistics.median(x for x, _ in starts), statistics.median(y for _, y in starts)
    out, n_ = [], 0
    for r_ in rts:
        for x, y in r_["pts"]:
            if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                n_ += 1
                if n_ % keep:
                    continue
            out.append((x, y))
    return out


def where_(mo, mp, ms):
    """'in all modes', 'in Hardpoint', 'on Lithium' (one map), for captions."""
    if len({m["map"] for m in ms}) == 1 and mp:
        return f"on {mp}"
    return "in " + (MN[mo] if mo else "all modes")


SHORT_TAG = (f"<span style='display:inline-block; font-size:11px; font-weight:600; letter-spacing:1px; text-transform:uppercase; color:{ui.MUTED}; "
             f"border:1px solid {ui.RULE2}; padding:1px 6px; vertical-align:1px; white-space:nowrap'>Short-Handed</span>")


def short_html(m) -> str:
    """The Short-Handed note under a game card: who was away, when, and what that leaves out."""
    note = F.short_note(m)
    if not note:
        return ""
    return (f"<div style='margin-top:12px; font-size:13px; line-height:1.55; max-width:720px'>{SHORT_TAG}"
            f"<span style='margin-left:8px'>{note}.</span><br><span style='color:{ui.MUTED}'>Their spots then are left out of heatmaps, routes, "
            "pace and spacing. Every kill and death still counts.</span></div>")


def card_html(m_img, eyebrow, title, lines_html, sub_line="", side_html="", side_note=""):
    """The game card (Overview, Maps, Map Breakdown): picture, then mode, title and teams with room between them. side_html:
    a second picture on the right (the Maps tab's minimap with its hills, sites or stations), the same size as the first."""
    if side_html:
        return (f"<div class='cb-fig fr-card3' style='display:grid; grid-template-columns:minmax(0,240px) minmax(0,1fr) minmax(0,240px); gap:20px; align-items:center; "
                f"margin-top:18px; padding:14px; background:{ui.PANEL}; border:1px solid {ui.RULE}'>"
                f"<div class='fr-cimg'>{ui.img_tag(m_img, 'card')}</div><div style='min-width:0'>"
                f"<div class='cb-lab' style='font-size:12px; font-weight:600; letter-spacing:1.6px; text-transform:uppercase; color:{ui.MUTED}'>{eyebrow}</div>"
                f"<div style='font-size:22px; margin-top:6px; line-height:1.2'>{title}</div>"
                + (f"<div style='font-size:13px; color:{ui.MUTED}; margin-top:4px'>{sub_line}</div>" if sub_line else "")
                + (f"<div style='font-size:12px; color:{ui.MUTED}; margin-top:12px; line-height:1.45'>{side_note}</div>" if side_note else "")
                + (f"<div style='margin-top:6px'>{lines_html}</div>" if lines_html else "")
                + f"</div><div class='fr-cimg fr-cmap'>{side_html}</div></div>"
                "<style>.fr-cimg { height: 150px; display: flex; align-items: center; justify-content: center; overflow: hidden; }"
                " .fr-cimg img { width: 100%; height: 150px; object-fit: cover; display: block; }"
                " .fr-cmap > div { width: 100% !important; max-width: none !important; }"
                " @media (max-width: 1100px) { .fr-card3 { grid-template-columns: minmax(0,1fr) minmax(0,1fr) !important; }"
                " .fr-card3 > div:nth-child(2) { grid-column: 1 / -1; order: -1; } }"
                " @media (max-width: 760px) { .fr-cimg { height: 120px; } .fr-cimg img { height: 120px; }"
                " .fr-cmap { height: auto; } }</style>")
    return (f"<div class='cb-fig fr-card' style='display:grid; grid-template-columns:minmax(0,220px) minmax(0,1fr); gap:22px; align-items:center; margin-top:18px; "
            f"padding:16px; background:{ui.PANEL}; border:1px solid {ui.RULE}'>{ui.img_tag(m_img, 'card')}<div style='min-width:0'>"
            f"<div class='cb-lab' style='font-size:12px; font-weight:600; letter-spacing:1.6px; text-transform:uppercase; color:{ui.MUTED}'>{eyebrow}</div>"
            f"<div style='font-size:24px; margin-top:8px; line-height:1.2'>{title}</div>"
            + (f"<div style='font-size:13px; color:{ui.MUTED}; margin-top:4px'>{sub_line}</div>" if sub_line else "")
            + (f"<div style='display:grid; gap:10px; margin-top:16px'>{lines_html}</div>" if lines_html else "")
            + "</div></div><style>@media (max-width: 640px) { .fr-card { grid-template-columns: minmax(0,1fr) !important; gap:14px !important; } }</style>")


def pill(txt, bg, fg=None, w=600):
    """A coloured cell value for the logs (works in any table)."""
    return (f"<span style='display:inline-block; padding:3px 8px; background:{bg}; color:{fg or ui.on(bg)}; font-weight:{w}; "
            f"white-space:nowrap; font-variant-numeric:tabular-nums'>{txt}</span>")


def share_pill(txt, share):
    """A pill shaded by a share (0.5 is even): darker is better, on the app's ramp."""
    if share is None:
        return txt
    bg, fg = ui.shade(min(max((share - 0.2) / 0.6, 0), 1))
    return pill(txt, bg, fg)


def records(a, b):
    """Every saved map (VOD or not) this season with a and b on opposite teams: ({mode: [a's wins, losses]},
    [series a's side won, lost]): a series counts for whoever won more of those maps in it."""
    d = data.load_docs()
    mt = {x["_id"]: x for x in d.get("matches") or [] if tid is None or x.get("title") == tid}
    team = {}
    for r in d.get("player_matches") or []:
        if r.get("match_id") in mt and r.get("player") in (a, b):
            team.setdefault(r["match_id"], {})[r["player"]] = r.get("team")
    by_mode, ser = {}, {}
    for mid, tt in team.items():
        x = mt[mid]
        if len(tt) < 2 or tt[a] == tt[b] or x.get("winner") not in ("A", "B"):
            continue
        won = x["winner"] == tt[a]
        by_mode.setdefault(x.get("mode"), [0, 0])[0 if won else 1] += 1
        ser.setdefault(x.get("series_id"), [0, 0])[0 if won else 1] += 1
    sw = [sum(1 for w, l_ in ser.values() if w > l_), sum(1 for w, l_ in ser.values() if l_ > w)]
    return by_mode, sw


# on a phone the label sits over its bar, so the bar gets the whole width between the two counts
DU_CSS = ("<style>@media (max-width: 640px) { .fr-du5 { grid-template-columns: 22px auto minmax(0,1fr) auto 22px !important; gap: 6px 8px !important; }"
          " .fr-du7 { grid-template-columns: 22px auto minmax(0,1fr) auto 22px !important; gap: 6px 8px !important; } .fr-du5 > span:first-child { grid-column: 1 / -1; }"
          " .fr-du7 > span:first-child { grid-column: 1 / -2; } .fr-du7 > .w { grid-column: -3 / -1; grid-row: 1; } .fr-du { grid-template-columns: auto minmax(0,1fr) auto !important; gap: 6px 12px !important; }"
          " .fr-du > span:first-child { grid-column: 1 / -1; } }</style>")


def duel_bar(lab_, x, y, a, b, sub_=""):
    """One record as a tug of war: a's side (ink) against b's (blue), with the counts at each end."""
    tot = x + y
    return (DU_CSS + f"<div class='cb-tap fr-du' tabindex='0' style='display:grid; grid-template-columns:minmax(0,150px) 40px minmax(0,1fr) 40px; align-items:center; gap:12px; "
            f"padding:10px 0; border-bottom:1px solid {ui.RULE}'><span style='font-size:14px; font-weight:600'>{lab_}"
            + (f"<span style='display:block; font-size:12px; font-weight:400; color:{ui.MUTED}'>{sub_}</span>" if sub_ else "") + "</span>"
            f"<span class='cbn' style='text-align:right; font-size:18px; font-weight:{600 if x > y else 300}'>{x}</span>"
            f"<div style='display:flex; gap:2px; height:12px; background:{ui.TRACK}'>"
            + (f"<div class='cb-gx fromr' style='flex:{x} 1 0; background:{ui.INK}'></div><div class='cb-gx' style='flex:{y} 1 0; background:{ui.BLUE}'></div>" if tot else "")
            + f"</div><span class='cbn' style='font-size:18px; font-weight:{600 if y > x else 300}'>{y}</span>"
            + ui.tip(lab_, f"{a} won {x}", f"{b} won {y}", align="l") + "</div>")


@st.cache_data(show_spinner=False, max_entries=64)
def player_reads(who: str, ids: tuple, version: str, _ms: list) -> list[dict]:
    """R.player_reads(), kept until the player, the filters or the VODs change (it goes through every map)."""
    return R.player_reads(who, _ms, ALL)


@st.cache_data(show_spinner=False)
def player_habits(who: str, ids: tuple, version: str, _ms: list) -> list[dict]:
    """R.habits(), kept the same way."""
    return R.habits(who, _ms, ALL)


@st.cache_data(show_spinner=False, max_entries=64)
def life_pairs(a: str, b: str, ids: tuple, version: str, _ms: list) -> list:
    """Two players' lives to watch side by side (F.life_pair), kept the same way."""
    return F.life_pair(_ms, a, b)["pairs"]


@st.cache_data(show_spinner=False)
def usual_spots(ids: tuple, version: str, mp: str, mo: str, group: str, _ms: list) -> list[dict]:
    """Where each player plays one Hardpoint hill from, or opens a fresh Hijack Spike, kept the same way."""
    return R.hill_plays(_ms, mp, group, R.spots_of(ALL, mp)) if mo == "HP" else R.spike_openings(_ms, mp, group, R.spots_of(ALL, mp))


@st.cache_data(show_spinner=False)
def spawn_play(ids: tuple, version: str, _ms: list) -> dict:
    """Spawns across maps, kept the same way: {player: {maps, n (spawns they moved), flips (those that flipped), good, bad, stops, back}, near / clear: (kept, n)}."""
    out: dict = {"near": [0, 0], "clear": [0, 0]}
    for mp_, mo_ in sorted({(m["map"], m["mode"]) for m in _ms if m["mode"] in ("HP", "HJ")}):
        on_ = [m for m in ALL if m["map"] == mp_]
        fl_ = [f for g in F.spawns(on_, mp_, mo_) for f in g["flips"]]
        H_ = F.holding(on_, mp_, mo_)
        for p, v_ in F.flip_tally(fl_).items():
            for k_ in ("n", "flips", "good", "bad"):
                out.setdefault(p, Counter())[k_] += v_[k_]
        for p, v_ in H_["players"].items():
            for k_ in ("maps", "stops", "back"):
                out.setdefault(p, Counter())[k_] += v_[k_]
        for k_ in ("near", "clear"):
            out[k_][0] += H_["stays"][k_][0]; out[k_][1] += H_["stays"][k_][1]
    return {p: dict(v_) | {k_: v_[k_] for k_ in ("maps", "n", "flips", "good", "bad", "stops", "back")} if isinstance(v_, Counter) else v_ for p, v_ in out.items()}


VODS = str(sorted((v_["_id"], str(v_.get("updated") or v_.get("uploaded") or "")) for v_ in idx))


def map_marks(mp: str, mo: str) -> dict:
    """What a callout map needs to be drawn for a mode: its hills, its bomb sites, or neither (the stations go on as chips)."""
    here_ = [m for m in ALL if m["map"] == mp and m["mode"] == mo]
    return {"mode": mo, "hills": F.hill_map(here_, mp)} if mo == "HP" else {"mode": mo, "sites": F.site_spots(here_, mp)} if mo == "SND" else {"mode": None}


def map_chips(mp: str, mo: str, on: str = "") -> list:
    return [(x, y, n_, "ink", n_ == on, "") for n_, (x, y) in K.stations(mp).items()] if mo == "HJ" else []


def map_rings(mp: str, mo: str, group: str) -> list:
    """The hill it's about, ringed."""
    return [(*c["spot"], c.get("r") or F.HILL_R, "ink") for c in F.hill_map([m for m in ALL if m["map"] == mp and m["mode"] == "HP"], mp) if c["name"] == group] if mo == "HP" else []


DONE = {"SND": ("round won", "round lost"), "HP": ("hill won", "hill lost"), "HJ": ("they scored it", "they didn't score it")}


def one_tip(q: dict, mo: str) -> str:
    return ui.tip((q.get("what") or f"Round {q['round']}") + (f" · {q['label']}" if q.get("label") else ""), f"{q['name'] or 'No callout'} · {DONE[mo][0 if q['won'] else 1]}")


def spot_picture(o: dict, mp: str, side: str, w=(630, 340), fs=(12, 10), usual: bool = False, least: int = 4, mo: str = "SND") -> str:
    """One player's first seconds on one side of one SnD map: a line for every round from their spawn to where they were, solid
    to their usual spot and dashed to anywhere else, on the callout map. usual: show that spot even when it isn't a habit
    yet. mo: the same for a Hardpoint hill or a Hijack station (side: which). '' for a map that isn't drawn."""
    a = K.CM.art(mp)
    if not a:
        return ""
    c = "a" if side == "attack" else "b"
    set_ = bool(R.settled(o, least) and o["name"]); usual = usual and o["name"] and o["k"] > 1
    return K.CM.html(a, w=w, fs=fs, **map_marks(mp, mo),
                     rings=map_rings(mp, mo, side) + ([(*o["at"], min(max(o["r"], 24), 40), c)] if set_ or usual else []), routes=[(q["path"], c, q["usual"] and (set_ or usual)) for q in o["rounds"]],
                     dots=[(q["x"], q["y"], c, q["won"], one_tip(q, mo)) for q in o["rounds"]],
                     chips=([(o["at"][0], o["at"][1] + min(max(o["r"], 24), 40) + 12, f"{o['name']} · {o['k']} of {o['n']}", c, set_, "")] if set_ or usual else []) + map_chips(mp, mo, side),
                     label=f"{o['player']} on {mp}")


def way_picture(o: dict, mp: str, side: str, w=(630, 340), fs=(12, 10)) -> str:
    """One player's way through one side of an SnD map: a line a round, solid when it went past the callouts named, which are ringed."""
    a = K.CM.art(mp)
    if not a:
        return ""
    c = "a" if side == "attack" else "b"
    return K.CM.html(a, w=w, fs=fs, **map_marks(mp, "SND"), rings=[(*xy, 17, c) for xy in o["at"]], routes=[(q["path"], c, q["usual"]) for q in o["rounds"]],
                     dots=[(q["x"], q["y"], c, q["won"], one_tip(q, "SND")) for q in o["rounds"]],
                     chips=[(xy[0], xy[1] - 27, n_ if len(o["via"]) > 1 and i_ == 0 else f"{n_} · {o['k']} of {o['n']}", c, True, "") for i_, (n_, xy) in enumerate(zip(o["via"], o["at"]))],
                     label=f"{o['player']}'s way on {mp}")


def spot_key(side: str, some: bool = True, lines: bool = True, mo: str = "SND", way: bool = False) -> str:
    """The key under those maps."""
    c = SIDE_COL.get(side, K.M.b)
    ring_ = lambda f: f"<span style='display:inline-block; flex:none; width:11px; height:11px; border-radius:50%; border:2px solid {c}; background:{c if f else K.M.floor}; box-sizing:border-box'></span>"  # noqa: E731
    return K.map_foot([*([(K.line_key(c), "Went this way" if way else "To their usual spot")] if lines else []), *([(f"<span style='display:inline-block; width:16px; border-top:2px dashed {c}'></span>", "Another way" if way else "Went elsewhere")] if some else []),
                       (ring_(True), DONE[mo][0].capitalize()), (ring_(False), DONE[mo][1].capitalize())])


def habit_card(q: dict) -> str:
    """What shows a map habit: the map with every round (or life, or Spike) of it."""
    o, mo_ = q["at"], q["mode"]; way = q["kind"] == "way"
    n_ = f"{o['n']} {'life' if o['n'] == 1 else 'lives'}" if mo_ == "HP" else plural(o["n"], "Spike" if mo_ == "HJ" else "round")
    pic = way_picture(o, q["map"], q["side"]) if way else spot_picture(o, q["map"], q["side"], mo=mo_)
    return K.pick_head(q["title"], n_) + (tall(pic, q["map"]) if pic else opening_rows([(q["map"], " to ".join(o["via"]) if way else o["name"], o)])) + spot_key(q["side"], o["k"] < o["n"], mo=mo_, way=way)


def map_habits(hs: list[dict], who: str, key: str) -> None:
    """Map Habits: what a player keeps doing on the maps, mode by mode, each with its map."""
    have = [m_ for m_ in ("SND", "HP", "HJ") if any(q["mode"] == m_ for q in hs)]
    c1, = head("Map Habits", 1, top=40, widths=[1, 1.25]) if len(have) > 1 else (None,)
    pick_ = have[0]
    if c1 is None:
        ui.html(h2("Map Habits", top=40))
    else:
        with c1:
            pick_ = st.segmented_control("Mode", have, default=have[0], required=True, key=f"{key}_mo", label_visibility="collapsed", format_func=lambda o: f"{SHORT[o]} {sum(q['mode'] == o for q in hs)}") or have[0]
        ui.html(rule())
    mine_ = [q for q in hs if q["mode"] == pick_]
    ui.html(intro({"SND": f"Where {who} goes round after round.", "HP": f"Where {who} plays each hill from, life after life.", "HJ": f"Where {who} is {R.OPEN_AT:.0f} seconds after a fresh Spike comes up, time after time."}[pick_])
            + K.picks([(q["text"], q["sub"], habit_card(q)) for q in mine_], f"{key}_{pick_}", start=int(mine_[0] is hs[0]), wide=True)   # (the first of all is already open above, in What Stands Out)
            + foot("A habit: four times or more, and at least six in ten" + (". A way counts when the others on that side mostly go another." if pick_ == "SND" else ".")))


def stands_out(reads: list[dict], who: str, n_maps: int, key: str) -> None:
    """What Stands Out: each finding, and what shows it."""
    items = []
    for q in reads:
        k_ = q["kind"]
        if k_ in ("bars", "pace"):
            h = K.pick_head(q["title"], plural(n_maps, "map")) + K.pick_bars(q["rows"], who, centre=1.0 if k_ == "pace" else None)
            if k_ == "pace":
                h += foot("The line is the map's average (1.00): right of it covers more ground.")
        elif k_ == "modes":
            h = K.pick_head(q["title"], plural(n_maps, "map")) + K.pick_bars(
                sorted(((SHORT[m_], a_ / max(b_, 1), f"{a_ / max(b_, 1):.2f}", f"{a_:.0f} kills, {b_:.0f} deaths") for m_, a_, b_ in q["rows"]), key=lambda x: -x[1]), None, name_w=80)
        elif k_ == "duel":
            h = K.pick_head(q["title"], f"{who}'s kills – {q['other']}'s") + K.pick_duel(
                [(f"{m_} {({'HP': 'HP', 'SND': 'SnD', 'HJ': 'HJ'})[mo_]}", a_, b_, f"{who} {a_}, {q['other']} {b_}") for m_, mo_, a_, b_ in q["rows"][:9]], who, q["other"])
        else:
            h = habit_card(q)
        items.append((q["text"], q["sub"], h))
    ui.html(h2("What Stands Out", top=40) + K.picks(items, key, wide=True))


tall = K.tall


def where_they_open(snd_: list[dict], who: str, key: str) -> None:
    """A player's first seconds of every SnD round, one map at a time at full width: attacking and defending together, or one of them."""
    items = []; some = False
    names_ = sorted({m["map"] for m in snd_}, key=lambda x: (-sum(m["map"] == x for m in snd_), x))
    for x in names_:
        a = K.CM.art(x)
        here = [m for m in snd_ if m["map"] == x]
        sp = R.spots_of(ALL, x)
        os_ = {s_: next((o for o in R.openings(here, x, s_, sp) if o["player"] == who), None) for s_ in ("attack", "defense")}
        if not any(os_.values()):
            continue
        rings, routes, dots, chips, lines = [], [], [], [], ""
        for s_, o in os_.items():
            c = "a" if s_ == "attack" else "b"; cls = f"sd-{c}"
            lab_ = "Attacking" if s_ == "attack" else "Defending"
            say = "No round read yet"
            if o:
                set_ = bool(R.settled(o) and o["name"]); some |= o["k"] < o["n"] or not set_
                say = f"{o['name']}, {o['k']} of {o['n']}" if set_ else f"Most often {o['name']}, {o['k']} of {o['n']}" if o["name"] and o["k"] > 1 else f"No usual spot, {plural(o['n'], 'round')}"
                routes += [(q["path"], c, q["usual"] and set_, cls) for q in o["rounds"]]
                dots += [(q["x"], q["y"], c, q["won"], ui.tip(f"{lab_}, round {q['round']}" + (f" · {q['label']}" if q.get("label") else ""), f"{q['name'] or 'No callout'} · round {'won' if q['won'] else 'lost'}"), cls) for q in o["rounds"]]
                if set_:
                    r_ = min(max(o["r"], 20), 34)
                    rings.append((*o["at"], r_, c, cls)); chips.append((o["at"][0], o["at"][1] + r_ + 11, f"{o['name']} · {o['k']} of {o['n']}", c, True, "", cls))
            lines += (f"<span style='display:inline-flex; gap:8px; align-items:baseline'><span style='flex:none; width:9px; height:9px; border-radius:50%; background:{SIDE_COL[s_]}'></span>"
                      f"<span><b style='font-weight:600'>{lab_}</b> <span style='color:{ui.MUTED}'>{say}</span></span></span>")
        lines = f"<span style='display:flex; flex-wrap:wrap; gap:3px 24px'>{lines}</span>"
        if a:
            pic = K.sides(tall(K.CM.html(a, mode="SND", w=(630, 340), fs=(12, 10), sites=F.site_spots([m for m in ALL if m["map"] == x and m["mode"] == "SND"], x), rings=rings, routes=routes, dots=dots,
                                         chips=chips, label=f"Where {who} opens on {x}"), x), f"{key}-{len(items)}", ("Attacking", "Defending"))
        else:                              # a map that isn't drawn yet
            pic = K.no_map(0)
        items.append((x, plural(len(here), "game"), lines, pic))
    if not items:
        return
    ring_ = lambda on: f"<span style='display:inline-block; flex:none; width:11px; height:11px; border-radius:50%; border:2px solid {ui.INK};{f' background:{ui.INK};' if on else ''} box-sizing:border-box'></span>"  # noqa: E731
    ui.html(h2("Where They Open in SnD", right=f"<span style='font-size:13px; color:{ui.MUTED}'>{R.OPEN_AT:.0f} seconds into every round</span>")
            + K.deck(items, f"wo-{key}", " ".join(q[0] for q in items)) + K.map_foot([
                (K.line_key(SIDE_COL["attack"]), "Attacking"), (K.line_key(SIDE_COL["defense"]), "Defending")]
                + ([(f"<span style='display:inline-block; width:16px; border-top:2px dashed {ui.INK}'></span>", "Not at a set spot")] if some else []) + [(ring_(True), "Round won"), (ring_(False), "Round lost")])
            + foot("A set spot (named on the map): four rounds or more there, and at least six in ten."))
    rows_ = [(f"{x} · {'Attack' if s_ == 'attack' else 'Defense'}", o["name"], o) for x in names_ for s_ in ("attack", "defense")
             for o in R.openings([m for m in snd_ if m["map"] == x], x, s_, R.spots_of(ALL, x)) if o["player"] == who]
    ui.html(sub("Every Map and Side", FIG_TOP + 10) + opening_rows(rows_))


def opening_section(here, mp, key):
    """SnD: where each player is a few seconds into a round, as spots on the map with their callouts. Everyone at once, each
    at their usual spot; or one player, every round a dot."""
    c1, c2 = head("Opening Spots", 2)
    with c1:
        sd = st.selectbox("Side", ["attack", "defense"], key=f"{key}_side", label_visibility="collapsed",
                          format_func={"attack": "Attacking", "defense": "Defending"}.get)
    spots = R.spots_of(ALL, mp)
    op = R.openings(here, mp, sd, spots)
    with c2:
        one_ = st.selectbox("Who", ["ALL"] + sorted(o["player"] for o in op), key=f"{key}_who", label_visibility="collapsed",
                            format_func=lambda o: "Everyone" if o == "ALL" else o)
    shown = [o for o in op if one_ in ("ALL", o["player"])]
    set_ = [o for o in shown if R.settled(o) and o["name"]]
    ui.html(rule() + K.read([] if one_ == "ALL" else R.openings_said(set_[:1], sd)) + intro(
        f"Where {'each player is' if one_ == 'ALL' else one_ + ' is'} {R.OPEN_AT:.0f} seconds after the round goes live, "
        f"{'attacking' if sd == 'attack' else 'defending'}, from {plural(len(here), 'game')} on {mp}.",
        "Set Spot: four rounds or more there, and at least six in ten."))
    if not shown:
        ui.html(ui.empty_box("Nothing Here Yet", "No round on this side has been read for them on this map.", 12))
        return
    art_ = K.CM.art(mp)
    if art_:                                                  # on the callout map
        c_ = "a" if sd == "attack" else "b"; col = SIDE_COL[sd]
        if one_ == "ALL":
            chips_ = []
            for o in shown:
                tip_ = ui.tip(f"{o['player']} · {o['name'] or 'Usual spot'}", f"{o['k']} of {plural(o['n'], 'round')}, won {o['won']}",
                              f"Also {', '.join(f'{a} ({n_})' for a, n_ in o['other'][:3])}" if o["other"] else "")
                chips_.append((*o["at"], f"{o['player']}, {'all ' + str(o['n']) if o['k'] == o['n'] else str(o['k']) + ' of ' + str(o['n'])}", c_, R.settled(o), tip_))
            pic_ = K.CM.html(art_, mode="SND", w=(669, 361), fs=(12, 9.5), sites=F.site_spots([m for m in ALL if m["map"] == mp and m["mode"] == "SND"], mp), chips=chips_, label=f"Opening spots on {mp}")
            box_ = lambda on_: f"<span style='display:inline-block; flex:none; width:16px; height:11px; border:1.5px solid {col}; background:{col if on_ else K.M.halo}; box-sizing:border-box'></span>"  # noqa: E731
            key_ = K.map_foot([(box_(True), "Set spot"), (box_(False), "Usual spot, not settled yet"), ("", "Rounds there, of the rounds seen")])
        else:
            o = shown[0]
            pic_ = spot_picture(o, mp, sd, w=(669, 361), fs=(12, 10), usual=True)
            key_ = spot_key(sd, o["k"] < o["n"])
        ui.html(tall(pic_, mp, pad=16) + key_)
        fig = None
    else:
        fig, W, Hh = K.minimap(mp, "SND")
    if art_:
        pass
    elif fig is None:
        ui.html(K.no_map(8))
    else:                                                     # a map that isn't drawn yet: on the picture its VOD left
        col = SIDE_COL[sd]
        K.site_marks(fig, F.site_spots([m for m in ALL if m["map"] == mp and m["mode"] == "SND"], mp), alpha=0.7)
        taken = []                                            # what a place's name has to keep clear of: (x, y, half width, half height)
        if one_ == "ALL":
            # initials at each player's usual spot, eased apart where two share one
            pos = {o["player"]: list(o["at"]) for o in shown}
            need = 33
            for _ in range(60):
                for i_, a_ in enumerate(shown):
                    for b_ in shown[i_ + 1:]:
                        p_, q_ = pos[a_["player"]], pos[b_["player"]]
                        dx, dy = q_[0] - p_[0], q_[1] - p_[1]; d_ = math.hypot(dx, dy)
                        if d_ < need:
                            ux, uy = (dx / d_, dy / d_) if d_ > .5 else (1.0, 0.0)
                            g_ = (need - d_) / 2
                            p_[0] -= ux * g_; p_[1] -= uy * g_; q_[0] += ux * g_; q_[1] += uy * g_
            for o in shown:
                on_ = R.settled(o); x_, y_ = pos[o["player"]]
                tip_ = (f"<b>{o['player']}</b> · {o['name'] or 'usual spot'}<br>{o['k']} of {plural(o['n'], 'round')}, won {o['won']}"
                        + (f"<br>Also {', '.join(f'{a} ({n_})' for a, n_ in o['other'][:3])}" if o["other"] else ""))
                fig.add_scatter(x=[x_], y=[y_], mode="markers+text", text=[o["player"][:2].upper()], showlegend=False, hovertext=[tip_], hoverinfo="text",
                                textfont=dict(size=11, color=K.MAP_INK if on_ else col, family=ui.FONT),
                                marker=dict(size=26, color=col if on_ else ui.rgba(K.MAP_INK, .82), line=dict(width=2, color=col)))
                taken.append((x_, y_, 12, 12))
            want = {o["name"]: o["at"] for o in shown if o["name"]}
        else:
            o = shown[0]
            K.radius_ring(fig, o["at"][0], o["at"][1], o["r"], colour=col)
            taken += [(q["x"], q["y"], 7, 7) for q in o["rounds"]]
            want = {}
            if o["name"]:
                top_ = min(fig.layout.yaxis.range)               # above the ring, or under it when that's off the picture
                want[o["name"]] = (o["at"][0], o["at"][1] + (o["r"] + 12) * (-1 if o["at"][1] - o["r"] - 22 > top_ else 1))
            want.update({q["name"]: (q["x"], q["y"]) for q in o["rounds"] if q["name"] and not q["usual"] and q["name"] != o["name"]})
            for us_ in (False, True):
                pts = [q for q in o["rounds"] if q["usual"] == us_]
                if pts:
                    fig.add_scatter(x=[q["x"] for q in pts], y=[q["y"] for q in pts], mode="markers", showlegend=False, hoverinfo="text",
                                    hovertext=[f"<b>Round {q['round']}</b>{' · ' + q['label'] if q.get('label') else ''}<br>{q['name'] or 'No callout'} · round {'won' if q['won'] else 'lost'}" for q in pts],
                                    marker=dict(size=14, color=col if us_ else ui.rgba(K.MAP_INK, .7), line=dict(width=2, color=col if not us_ else K.MAP_INK)))
        put, xr_, yr_ = [], sorted(fig.layout.xaxis.range), sorted(fig.layout.yaxis.range)
        for n_, (x_, y_) in want.items():                       # each place's name beside its dots, wherever there's room for it
            hw_ = 5 * len(n_) + 3
            out_ = lambda a, b: max(0, xr_[0] - a + hw_, a + hw_ - xr_[1], yr_[0] - b + 11, b + 11 - yr_[1])      # how far off the picture  # noqa: E731, B023
            free = lambda a, b: sum(max(0, hw_ + w_ - abs(a - u_)) * max(0, 11 + h_ - abs(b - v_)) for u_, v_, w_, h_ in taken)  # noqa: E731, B023
            a, b = min(((x_ + dx, y_ + dy) for dy in ((0,) if one_ != "ALL" and n_ == shown[0]["name"] else (-25, 25, 0, -36, 36, -50, 50)) for dx in (0, hw_ + 20, -hw_ - 20)),
                       key=lambda q: free(*q) + .6 * math.hypot(q[0] - x_, q[1] - y_) + 40 * out_(*q))  # noqa: B023
            put.append((n_, a, b)); taken.append((a, b, hw_, 11))
        for n_, a, b in put:
            fig.add_annotation(x=a, y=b, text=n_, showarrow=False, font=dict(size=12, color=K.M.ink, family=ui.FONT), bgcolor=ui.rgba(K.MAP_INK, .72), borderpad=2)
        fig_gap(); plot(fig)
        ui.html(K.map_foot([(f"<span style='display:inline-block; flex:none; width:12px; height:12px; border-radius:50%; background:{col}'></span>",
                             "Set spot" if one_ == "ALL" else "A round at the usual spot"),
                            (f"<span style='display:inline-block; flex:none; width:12px; height:12px; border-radius:50%; border:2px solid {col}; box-sizing:border-box'></span>",
                             "Usual spot, not settled yet" if one_ == "ALL" else "A round somewhere else")]
                           + ([] if one_ == "ALL" else [(f"<span style='display:inline-block; width:16px; border-top:2px dashed {col}'></span>", "The usual spot")])))
    ui.html(opening_rows([(o["player"], o["name"], o) for o in shown]))


def usual_section(here, mp, mo, key) -> None:
    """Hardpoint's Usual Spots (where each player plays a hill from, a life at a time) and Hijack's Opening Spots (where each is a
    few seconds after a fresh Spike comes up): everyone at once, or one player with a line for each."""
    hp = mo == "HP"
    c1, c2 = head("Usual Spots" if hp else "Opening Spots", 2, widths=None if hp else [1.2, 1, .8])
    opts_ = [c["name"] for c in F.hill_map(here, mp)] if hp else ["Alpha", "Bravo"]
    with c1:
        g_ = st.selectbox("Hill" if hp else "Going for", opts_, key=f"{key}_grp", label_visibility="collapsed", format_func=lambda o: f"While {o} Is Up" if hp else f"Going for {o}")
    op = usual_spots(tuple(m["id"] for m in here), VODS, mp, mo, g_, here)
    with c2:
        one_ = st.selectbox("Who", ["ALL"] + sorted(o["player"] for o in op), key=f"{key}_who", label_visibility="collapsed", format_func=lambda o: "Everyone" if o == "ALL" else o)
    shown = [o for o in op if one_ in ("ALL", o["player"])]
    set_ = [o for o in shown if R.settled(o) and o["name"]]
    say_ = [f"<b>{o['player']}</b> {('plays ' if hp else 'opens ') if not i else ''}{'on' if o['name'] == R.ON_HILL else 'around'} <b>{'the hill' if o['name'] == R.ON_HILL else o['name']}</b> in <b>{R._of(o)}</b>{(' lives' if hp else ' openings') if not i else ''}" for i, o in enumerate(set_[:3])]
    lead = [f"{'While <b>' + g_ + '</b> is up' if hp else 'Going for <b>' + g_ + '</b>'}, " + (say_[0] if len(say_) == 1 else ", ".join(say_[:-1]) + " and " + say_[-1]) + "."] if say_ and one_ != "ALL" else []
    who_ = "each player" if one_ == "ALL" else one_
    ui.html(rule() + K.read(lead) + intro(f"Where {who_} spends most of a life while {g_} is up, life by life." if hp else f"Where {who_} is {R.OPEN_AT:.0f} seconds after a fresh Spike comes up (a new half, a score or a reset), heading for the {g_} station.",
                                          "Set Spot: four or more there, and at least six in ten."))
    if not shown:
        ui.html(ui.empty_box("Nothing Here Yet", "It fills in with this map's next VOD.", 12))
        return
    art_ = K.CM.art(mp); unit_ = "life" if hp else "opening"
    many_ = lambda n_: f"{n_} {'lives' if hp and n_ != 1 else unit_ + ('' if n_ == 1 else 's')}"  # noqa: E731
    if one_ != "ALL":
        o = shown[0]
        if art_:
            ui.html(K.lists_css() + f"<div class='cb-cm'>{tall(spot_picture(o, mp, g_, w=(669, 361), fs=(12, 9.5), usual=True, mo=mo), mp)}</div>" + spot_key(g_, o["k"] < o["n"], mo=mo))
        ui.html(sub("Every Hill" if hp else "Both Stations", FIG_TOP + 10) + opening_rows([(f"While {x} Is Up" if hp else f"Going for {x}", p_["name"], p_) for x in opts_
                for p_ in usual_spots(tuple(m["id"] for m in here), VODS, mp, mo, x, here) if p_["player"] == one_], word=(unit_, "lives" if hp else "openings")))
        return
    if art_:
        chips_ = [(*o["at"], f"{o['player']}, {R._of(o)}", "b", bool(R.settled(o) and o["name"]),
                   ui.tip(f"{o['player']} · {o['name'] or 'Usual spot'}", f"{o['k']} of {many_(o['n'])}, {DONE[mo][0]} on {o['won']}", f"Also {', '.join(f'{a} ({n_})' for a, n_ in o['other'][:3])}" if o["other"] else ""), f"us{i}") for i, o in enumerate(shown)]
        pic_ = K.CM.html(art_, w=(669, 361), fs=(12, 9.5), **map_marks(mp, mo), rings=map_rings(mp, mo, g_), chips=chips_ + map_chips(mp, mo, g_), label=f"Usual spots on {mp}")
        box_ = lambda on_: f"<span style='display:inline-block; flex:none; width:16px; height:11px; border:1.5px solid {K.M.b}; background:{K.M.b if on_ else K.M.halo}; box-sizing:border-box'></span>"  # noqa: E731
        ui.html(K.switches(f"<div class='cb-cm'>{tall(pic_, mp)}</div>" + K.map_foot([(box_(True), "Set spot"), (box_(False), "Usual spot, not settled yet"), ("", f"{'Lives' if hp else 'Times'} there, of those seen")]), "Player and Spot", "Lives" if hp else "Openings",
                           [(f"us{i}", f"{o['player']} <span style='color:{ui.MUTED}; font-size:.9em'>{o['name'] or 'No callout'}</span>", f"{o['k']} of {o['n']}", o["k"] / o["n"], K.M.b if R.settled(o) else K.M.grey) for i, o in enumerate(shown)],
                           ""))
    else:
        ui.html(opening_rows([(o["player"], o["name"], o) for o in shown], word=(unit_, "lives" if hp else "openings")))


def where_they_play(games: list[dict], who: str, mo: str, key: str) -> None:
    """A player's own Hardpoint hills, or Hijack openings, one map at a time at full width, with their spot for every hill (or station)."""
    items = []
    for x in sorted({m["map"] for m in games}, key=lambda x: (-sum(m["map"] == x for m in games), x)):
        here_ = [m for m in games if m["map"] == x]; a = K.CM.art(x)
        gs_ = [c["name"] for c in F.hill_map(here_, x)] if mo == "HP" else ["Alpha", "Bravo"]
        rows_ = [(g_, o) for g_ in gs_ for o in usual_spots(tuple(m["id"] for m in here_), VODS, x, mo, g_, here_) if o["player"] == who and o["n"] >= 2]
        if not rows_:
            continue
        chips_ = [(*o["at"], f"{g_} · {o['k']} of {o['n']}", "b", bool(R.settled(o) and o["name"]), ui.tip(f"{'While ' + g_ + ' is up' if mo == 'HP' else 'Going for ' + g_}: {o['name'] or 'no callout'}", f"{R._of(o)}, {DONE[mo][0]} on {o['won']}")) for g_, o in rows_ if o["k"] > 1]
        if a:                                                 # (a callout's own name makes way for a label on it)
            a = {**a, "spots": [(p_, "" if any(math.hypot(x_ - c_[0], y_ - c_[1]) < 22 for c_ in chips_) else n_, x_, y_) for p_, n_, x_, y_ in a["spots"]]}
        pic_ = tall(K.CM.html(a, w=(630, 340), fs=(12, 10), **map_marks(x, mo), chips=chips_ + map_chips(x, mo), label=f"Where {who} plays on {x}"), x) if a else ""
        tip_ = lambda g_, o: ui.tip(f"{'While ' + g_ + ' is up' if mo == 'HP' else 'Going for ' + g_}", f"{o['name'] or 'No callout'}: {R._of(o)}, {DONE[mo][0]} on {o['won']}", f"Also {', '.join(f'{a_} ({n_})' for a_, n_ in o['other'][:3])}" if o["other"] else "", align="l")  # noqa: E731
        L = [(f"<b style='font-weight:600; display:inline-block; min-width:{30 if mo == 'HP' else 52}px'>{g_}</b> <span style='{'' if R.settled(o) else 'color:' + ui.MUTED}'>{o['name'] or 'No callout'}</span>", [f"{o['k']} of {o['n']}"], tip_(g_, o), o["k"] / o["n"], None) for g_, o in rows_]
        half = (len(L) + 1) // 2 if len(L) > 3 else len(L)
        t_ = "Hill" if mo == "HP" else "Going For"
        lists_ = [K.callout_list(t_, ["Lives" if mo == "HP" else "Openings"], q) for q in (L[:half], L[half:]) if q]
        n_set = sum(bool(R.settled(o) and o["name"]) for _, o in rows_)
        items.append((x, plural(len(here_), "game"), f"<span style='color:{ui.MUTED}; font-size:13px'>{plural(n_set, 'set spot') if n_set else 'No set spots yet'}</span>", pic_ + K.callout_lists(lists_, 14)))
    ui.html(h2("Where They Play Each Hill From" if mo == "HP" else "Where They Open a Fresh Spike", right=f"<span style='font-size:13px; color:{ui.MUTED}'>{'Life by life' if mo == 'HP' else f'{R.OPEN_AT:.0f} seconds after it comes up'}</span>")
            + (K.deck(items, f"wp-{key}", " ".join(q[0] for q in items)) + foot("Filled: a set spot, four or more there and at least six in ten.") if items else ui.empty_box("Nothing Here Yet", "It fills in with their next VODs in this mode.", 12)))


def opening_rows(rows, least: int = 4, word: tuple = ("round", "rounds")) -> str:
    """How often each one is at their usual spot. rows: [(label, callout, R.openings()'s entry)]."""
    out = ""
    for i, (lab_, nm_, o) in enumerate(rows):
        on_ = R.settled(o, least)
        also = ", ".join(f"{a} {n_}" for a, n_ in o["other"][:3])
        tp = ui.tip(f"{lab_} · {nm_ or 'No callout'}", f"{o['k']} of {o['n']} {word[0 if o['n'] == 1 else 1]} there, {o['won']} of them won", f"Also: {also}" if also else "Nowhere else yet", align="l")
        out += (f"<div class='cb-tap cb-sr' tabindex='0' style='display:grid; grid-template-columns:minmax(0,300px) minmax(0,1fr) 76px; align-items:center; gap:16px; padding:11px 0; "
                f"border-bottom:1px solid {ui.RULE}'><span class='n' style='min-width:0; font-size:15px'><b style='font-weight:600'>{lab_}</b> "
                f"<span style='margin-left:8px; {'' if on_ else 'color:' + ui.MUTED}'>{nm_ or 'No callout here'}</span>"
                f"<span style='display:block; font-size:12px; color:{ui.MUTED}; margin-top:2px'>{'Also ' + also if also else 'Nowhere else yet'}</span></span>"
                f"<div class='b' style='height:8px; background:{ui.TRACK}'><div class='cb-gx' style='width:{100 * o['k'] / o['n']:.0f}%; height:100%; background:{ui.BLUE if on_ else ui.RULE2}; "
                f"animation-delay:{.1 + i * .05:.2f}s'></div></div>"
                f"<span class='cbn r' style='text-align:right; font-size:15px; font-weight:{600 if on_ else 400}'>{o['k']} of {o['n']}</span>{tp}</div>")
    return f"<div style='margin-top:{FIG_TOP - 4}px'>{out}</div>" + K.SR_CSS


def reset_board(ms, tm, mode, title, what, key):
    """The fights for a fresh objective (Hardpoint: the rotation fights for the next hill; Hijack: each player's first
    fight after each fresh Spike): who wins them on the left, and where they happen on the right (a map picker and a
    hill or player picker for the picture). On a phone the two stack."""
    rd = [r for r in F.reset_duels(ms) if r["mode"] == mode]
    if not rd:
        return
    rec = {}
    for r in rd:
        e = r["kill"]
        if e["k"] in r["firsts"]:
            rec.setdefault(e["k"], [0, 0])[0] += 1
        if e["v"] in r["firsts"]:
            rec.setdefault(e["v"], [0, 0])[1] += 1
    nmap = {p: sum(1 for m in ms if p in m["team"] and m["mode"] == mode) for p in rec}
    rows = [(p, w / (w + l), nmap[p]) for p, (w, l) in rec.items() if w + l >= 1]
    ui.html(h2(title, right=from_maps(sum(1 for m in ms if m["mode"] == mode), small=K.all_small(x[2] for x in rows)))
            + intro(*what))
    ui.html(sub("Who Wins Them", FIG_TOP - 4)
            + K.leaders(sorted(rows, key=lambda r: -r[1]), pc, tm, subs={p: plural(sum(rec[p]), "duel") for p in rec},
                        more={p: f"Won {rec[p][0]} · lost {rec[p][1]}" for p in rec}))
    # the picture, under the board: one map, every duel on it (or one hill's, or one player's)
    maps_ = sorted({r["map"] for r in rd}, key=lambda x: -sum(1 for r in rd if r["map"] == x))
    if True:
        cw_ = head("Where They Happen", 2, top=40)
        c1, c2 = cw_
        with c1:
            mp_ = st.selectbox("Map", maps_, key=f"{key}_map", label_visibility="collapsed")
        here_ = [r for r in rd if r["map"] == mp_]
        gm_ = [m for m in ms if m["map"] == mp_ and m["mode"] == mode]                  # one game: in its teams' colours
        one_ = len(gm_) == 1; tn_ = {"A": gm_[0]["team_a"], "B": gm_[0]["team_b"]} if one_ else None
        hm_ = F.hill_map([m for m in ms if m["map"] == mp_ and m["mode"] == "HP"], mp_) if mode == "HP" else []
        with c2:
            if mode == "HP":
                pick = st.selectbox("Hill", ["ALL"] + [c["name"] for c in hm_], key=f"{key}_hill_{mp_}", label_visibility="collapsed",
                                    format_func=lambda o: "Every Hill" if o == "ALL" else f"For {o}")
                here_ = [r for r in here_ if pick in ("ALL", r["hill"])]
            else:
                pick = st.selectbox("Player", ["ALL"] + sorted({p for r in here_ for p in r["firsts"]}), key=f"{key}_who_{mp_}", label_visibility="collapsed",
                                    format_func=lambda o: "Everyone" if o == "ALL" else o)
                here_ = [r for r in here_ if pick == "ALL" or pick in r["firsts"]]
        ui.html(rule())
        fig, W, Hh = K.minimap(mp_, mode, MAP_H2)
        if fig is None:
            ui.html(K.no_map())
            return
        fig_gap()
        if mode == "HP":
            K.hill_marks(fig, [c for c in hm_ if pick in ("ALL", c["name"])], alpha=0.8)
            if pick != "ALL":
                K.hill_marks(fig, [c for c in hm_ if c["name"] != pick], alpha=0.3)
            for c in hm_:
                if pick in ("ALL", c["name"]):
                    K.radius_ring(fig, c["spot"][0], c["spot"][1], (c.get("r") or F.HILL_R) + F.DUEL_PAD)
            K.fights_on_map(fig, [r["kill"] for r in here_], teams=one_)
            keys_ = [(f"<span style='display:inline-block; width:16px; border-top:2px dashed {ui.INK}'></span>", "The new hill and the ground around it"),
                     *K.fight_keys(tn_), ("", plural(len(here_), "duel"))]
        else:
            spots = {tuple(round(v) for v in r["spot"]) for r in here_ if r["spot"]}
            K.dots(fig, list(spots), K.M.ink, ["Where the Spike was first picked up"] * len(spots), size=9, symbol="circle-open")
            if pick == "ALL":
                K.fights_on_map(fig, [r["kill"] for r in here_], teams=one_)
                keys_ = K.fight_keys(tn_)
            else:
                K.player_fights(fig, [r["kill"] for r in here_], pick)
                keys_ = [(K.dot_key(K.KILL_COL), f"{pick} won it"), (K.cross_key(K.DEATH_COL), f"{pick} lost it")]
            keys_ += [(f"<span style='display:inline-block; width:9px; height:9px; border-radius:50%; border:2px solid {ui.INK}; box-sizing:border-box'></span>",
                       "Where the Spike was first picked up"), ("", plural(len(here_), "duel"))]
        plot(fig)
        ui.html(K.map_foot(keys_))


def hill_tables(here, mp, tm):
    """Hardpoint, one game: each player's hill time on each hill (Hill Control), and how each new hill gets taken
    (First to the Hill)."""
    games = len(here)
    one = games == 1
    hm, acc = F.hill_control(here, mp)
    if not hm:
        return
    PLh = sorted(F.players_of(here), key=lambda p: (here[0]["team"].get(p, "") if one else "", p))
    th = "".join(f"<th style='padding:6px 4px; font-size:12px; color:{ui.MUTED}; font-weight:600; text-align:center'>"
                 f"<span style='display:inline-flex; align-items:center'>{pname(p, tm)}</span></th>" for p in PLh)
    best = {p: max((acc[(c['key'], p)]["per"] for c in hm if (c["key"], p) in acc), default=1) or 1 for p in PLh}
    trs = ""
    for ri, c in enumerate(hm):
        tds = ""
        for ci, p in enumerate(PLh):
            a_ = acc.get((c["key"], p))
            al_ = "l" if ci == 0 else "r" if ci == len(PLh) - 1 else ""
            if not a_:
                tds += f"<td style='background:{ui.TRACK}; padding:10px 2px'></td>"; continue
            bg, fgc = ui.shade(a_["per"] / best[p])
            tp = ui.tip(f"{p} on {c['name']}", f"{ui.mmss(a_['per'])} of hill time per full rotation",
                        f"{ui.mmss(a_['got'])} in {ui.mmss(a_['up'])} while it was up · {plural(a_['rot'], 'rotation')}", align=al_, below=ri == 0)
            tds += (f"<td class='cb-tap cb-cellin' tabindex='0' style='animation-delay:{.1 + (ri + ci) * .035:.2f}s; text-align:center; padding:10px 2px; "
                    f"background:{bg}; color:{fgc}; font-size:14px'>{ui.mmss(a_['per'])}{tp}</td>")
        trs += (f"<tr><th style='text-align:left; padding:6px 10px 6px 0; font-size:14px; font-weight:600; white-space:nowrap'>{c['name']}"
                f"<div style='font-size:11px; font-weight:400; color:{ui.MUTED}'>{plural(len(c['ups']), 'rotation')}</div></th>{tds}</tr>")
    grid = (K.GRID_CSS + f"<div class='cb-pg wide' style='overflow-x:auto; margin-top:{FIG_TOP - 8}px'><table style='width:100%; min-width:{120 + 66 * len(PLh)}px; "
            f"border-collapse:separate; border-spacing:3px; table-layout:fixed; --n:{len(PLh)}'><colgroup><col style='width:120px'></colgroup><thead><tr><th></th>{th}</tr></thead><tbody>{trs}</tbody></table></div>")
    ui.html(h2("Hill Control", right=from_maps(games, "Game")) + intro("Hill time on each hill, for every minute it was up.",
                                                                      f"Read down a column: {K.strong().lower()} is that player's best hill.")
            + grid + ui.legend([("".join(ui.swatch(ui.ramp(t), 14, 12) for t in (0, .25, .5, .75, 1)), "Less → more of that player's hill time")])
            + foot("A hill the game ended on early counts only the time it was up; a first hill the recording joined late takes the hill time "
                   "already on the scoreboard."))

    # first to the hill, and setting up for it
    rot = F.rotations(here, mp)
    hl_by = {(m["id"], h["t0"]): h for m in here for h in F.hills(m)}
    cards = ""
    for i, c in enumerate(hm):
        rr = [r for r in rot if r["hill"] == c["name"]]
        firsts = [min(r["players"].values()) for r in rr if r["players"]]
        who_first = {}
        for r in rr:
            if r["players"]:
                p = min(r["players"], key=r["players"].get); who_first[p] = who_first.get(p, 0) + 1
        won_first = [r for r in rr if r["first"] and hl_by.get((r["id"], r["t0"]), {}).get("winner")]
        wf = sum(1 for r in won_first if hl_by[(r["id"], r["t0"])]["winner"] == r["first"])
        edge = [(sum(1 if r["team"][p] == "A" else -1 for p, s in r["players"].items() if s <= F.ROT_AFTER), r["winner"]) for r in rr if r["winner"]]
        edge = [(e_ > 0) == (w_ == "A") for e_, w_ in edge if e_]                # one team had more players on it by then: did they win it?
        topn = max(who_first.values()) if who_first else 0
        tops = sorted(p for p, v in who_first.items() if v == topn)
        on_it = sum(bool(r["on"]) for r in rr)
        avg_ = sum(firsts) / len(firsts) if firsts else None
        hi_ = max(firsts + [15])
        strip = "".join(f"<i style='position:absolute; left:calc({100 * f_ / hi_:.1f}% - 4px); top:3px; width:8px; height:8px; border-radius:50%; "
                        f"background:{ui.BLUE}; opacity:.7'></i>" for f_ in firsts)
        mark_ = (f"<i style='position:absolute; left:calc({100 * avg_ / hi_:.1f}% - 1px); top:-2px; width:2px; height:18px; background:{ui.INK}'></i>"
                 if avg_ is not None else "")
        def frac_row(lab, k_, n_):
            w_ = 100 * k_ / n_ if n_ else 0
            return (f"<div style='display:flex; justify-content:space-between; font-size:12.5px; color:{ui.MUTED}; margin-top:9px'><span>{lab}</span>"
                    f"<span class='cbn' style='color:{ui.INK}; font-weight:600'>{f'{k_} of {n_}' if n_ else '—'}</span></div>"
                    f"<div style='height:4px; background:{ui.TRACK}; margin-top:4px'><div class='cb-gx' style='width:{w_:.0f}%; height:100%; background:{ui.INK}'></div></div>")
        cards += (f"<div class='cb-rise' style='animation-delay:{.1 + i * .05:.2f}s; border:1px solid {ui.RULE2}; padding:12px 14px 14px; "
                  f"background:{ui.GLASS}'>"
                  f"<div style='display:flex; justify-content:space-between; align-items:baseline'><span style='font-size:18px; font-weight:600'>{c['name']}</span>"
                  f"<span style='font-size:12px; color:{ui.MUTED}'>{plural(len(c['ups']), 'rotation')}</span></div>"
                  f"<div style='display:flex; align-items:baseline; gap:8px; margin-top:8px'><span class='cbn' style='font-size:30px; font-weight:300; line-height:1'>"
                  f"{secs(avg_) if avg_ is not None else '—'}</span><span style='font-size:12.5px; color:{ui.MUTED}'>first there, on average</span></div>"
                  f"<div style='position:relative; height:14px; background:{ui.TRACK}; margin-top:8px'>{strip}{mark_}</div>"
                  f"<div style='display:flex; justify-content:space-between; font-size:10.5px; color:{ui.MUTED}; margin-top:3px'><span>0s</span><span>{secs(hi_)}</span></div>"
                  f"<div style='font-size:12.5px; color:{ui.MUTED}; margin-top:9px'>Most often first</div>"
                  f"<div style='font-size:14px; font-weight:600; margin-top:2px; display:flex; flex-wrap:wrap; gap:2px 8px'>"
                  + (" ".join(f"<span style='display:inline-flex; align-items:center'>{pname(p, tm)}</span>" for p in tops)
                     + f"<span style='font-weight:400; color:{ui.MUTED}'>{plural(topn, 'time')}{' each' if len(tops) > 1 else ''}</span>" if tops else "—")
                  + "</div>"
                  + frac_row("First team there won it", wf, len(won_first)) + frac_row("More players won it", sum(edge), len(edge)) + frac_row("Someone already on it", on_it, len(rr)) + "</div>")
    if cards:
        ui.html(h2("First to the Hill", right=from_maps(games, "Game")) + intro(
            "First There: seconds until someone stepped on it, a dot each time; the tall tick is the average.",
            "First Team Won It: the team there first went on to win it.",
            f"More Players Won It: the team with more players on it after {F.ROT_AFTER:.0f} seconds went on to win it.",
            "Someone Already on It: standing on the hill as it came up.")
            + f"<div style='display:grid; grid-template-columns:repeat(auto-fill, minmax(200px, 1fr)); gap:10px; margin-top:{FIG_TOP - 6}px'>{cards}</div>"
            + foot("Ties for Most Often First list everyone tied. Getting there: their hill time starting to go up, or their spot inside the hill."))


def _spark(m, w=220, h=62, cols=None, first="A") -> str:
    """A small score line for one map (both teams), for the series' map-by-map list. The score is written in a band of
    its own above the lines (so it never sits on them): about a quarter, half and three quarters through, and the final
    score at the right end, each joined to its moment on the line by a hairline. first: the side whose score is first."""
    L = F.score_lines(m); T = max(m["seconds"], 1)
    band = 15
    mx = max([v for t in ("A", "B") for _, v in (L.get(t) or [])] + [1])
    Y = lambda v: h - 2 - (h - 4 - band - 4) * v / mx  # noqa: E731
    out = ""
    for t in ("A", "B"):
        ln = L.get(t) or []
        if not ln:
            continue
        d, y = f"M0,{h - 2}", 0
        for x_, v in ln:
            X = w * min(x_ / T, 1)
            d += f" L{X:.1f},{Y(y):.1f} L{X:.1f},{Y(v):.1f}"; y = v
        d += f" L{w},{Y(y):.1f}"
        out += f"<path d='{d}' fill='none' stroke='{(cols or TEAM_COL)[t]}' stroke-width='2' stroke-linejoin='round' vector-effect='non-scaling-stroke'/>"

    def at(t, tt):
        v = 0
        for x_, s_ in L.get(t) or []:
            if x_ <= tt:
                v = s_
        return v
    second = "B" if first == "A" else "A"
    labs = ticks_ = ""
    # checkpoints at 22%, 46% and 70% leave the right end free for the final score, so no two labels can meet
    for f_ in (.22, .46, .70, 1):
        tt = f_ * T
        fin = f_ == 1
        # the end: the official final score (the line's last read can trail it by a few points)
        a_, b_ = (m["score_" + first.lower()], m["score_" + second.lower()]) if fin else (at(first, tt), at(second, tt))
        hi_ = max(a_, b_)
        pos_ = "right:0; text-align:right" if fin else f"left:{100 * f_:.0f}%; transform:translateX(-50%)"
        labs += (f"<span class='cbn' style='position:absolute; top:0; {pos_}; font-size:{10.5 if fin else 9.5}px; line-height:1; white-space:nowrap; "
                 f"font-weight:{600 if fin else 400}; color:{ui.INK if fin else ui.MUTED}'>{a_}–{b_}</span>")
        if not fin:
            ticks_ += (f"<i style='position:absolute; left:{100 * f_:.0f}%; top:{band - 2}px; width:1px; height:{max(Y(hi_) - band + 2, 0):.0f}px; "
                       f"background:{ui.RULE2}'></i>")
    return (f"<div style='position:relative; height:{h}px'>{ticks_}<svg viewBox='0 0 {w} {h}' width='100%' height='{h}' preserveAspectRatio='none' "
            f"style='display:block; position:absolute; inset:0'>{out}</svg>{labs}</div>")


def series_overview(pool, title_):
    """VOD/Breakdown → a whole series at once: its result, each map in order, how the kills swung across every map end to end,
    and every player's numbers over the series."""
    pool = sorted(pool, key=lambda m_: m_["label"] or "")
    t1 = pool[0]["team_a"] or "Team A"
    t2 = next((x for m_ in pool for x in (m_["team_a"], m_["team_b"]) if x and x != t1), pool[0]["team_b"] or "Team B")
    side_of = lambda m_, nm: "A" if (m_["team_a"] or "Team A") == nm else "B" if (m_["team_b"] or "Team B") == nm else None  # noqa: E731
    wins = {t1: 0, t2: 0}
    for m_ in pool:
        wn = m_["team_" + m_["winner"].lower()] if m_.get("winner") else None
        if wn in wins:
            wins[wn] += 1
    col = {t1: TEAM_COL["A"], t2: TEAM_COL["B"]}
    fg = F.fights(pool); P = fg["players"]
    items = [("Story", "Map by Map"), ("Story", "Kill Swing"), ("Players", "Scoreboard"), ("Players", "Standouts"),
             ("Players", "Head to Head Kills"), ("Players", "Weapons")]
    ui.html("<div style='height:28px'></div>")

    @K.part
    def series_views():
        _v, _b = K.explorer("fr_srx", items, title="Series")
        with _b:
            if _v == "Map by Map":
                rows = ""
                for i, m_ in enumerate(pool):
                    w = m_.get("winner")
                    wn = m_["team_" + w.lower()] if w else "—"
                    s1 = side_of(m_, t1) or "A"; s2 = "B" if s1 == "A" else "A"
                    sc1, sc2 = m_["score_" + s1.lower()], m_["score_" + s2.lower()]
                    rows += (f"<div class='cb-rise fr-srow' style='animation-delay:{.1 + i * .06:.2f}s; display:grid; grid-template-columns:minmax(0,1.1fr) minmax(0,1fr) minmax(0,1.2fr); "
                             f"gap:8px 22px; align-items:center; padding:14px 0; border-bottom:1px solid {ui.RULE}'>"
                             f"<div><div style='font-size:12px; letter-spacing:1px; text-transform:uppercase; color:{ui.MUTED}; font-weight:600'>"
                             f"Map {(m_['label'] or '').split(' · Map ')[-1]} · {MN[m_['mode']]}</div><div style='font-size:19px; margin-top:3px'>{m_['map']}</div></div>"
                             f"<div><div class='cbn' style='font-size:22px; font-weight:300'><span style='color:{col[t1]}'>{sc1}</span>–"
                             f"<span style='color:{col[t2]}'>{sc2}</span></div><div style='font-size:12.5px; color:{ui.MUTED}; margin-top:2px'>Won by {wn}</div></div>"
                             f"<div>{_spark(m_, cols={s1: col[t1], s2: col[t2]}, first=s1)}</div></div>")
                ui.html(h2("Map by Map", right=from_maps(len(pool))) + "<div style='height:4px'></div>"
                        + f"<div style='margin-top:{FIG_TOP - 10}px'>{rows}</div>"
                        + ui.legend([(ui.swatch(col[t1], 14, 10), t1), (ui.swatch(col[t2], 14, 10), t2)])
                        + "<style>@media (max-width: 640px) { .fr-srow { grid-template-columns: minmax(0,1fr) minmax(0,1fr) !important; } .fr-srow > div:last-child { grid-column: 1 / -1; } }</style>")
            elif _v == "Kill Swing":
                xs_, ys_, diff, off_, marks, hov, seg_tot = [0], [0], 0, 0, [], [""], []
                for m_ in pool:
                    marks.append((off_, f"Map {(m_['label'] or '').split(' · Map ')[-1]} · {SHORT[m_['mode']]}"))
                    d_start = diff
                    s1 = side_of(m_, t1)
                    for e_ in sorted(m_["kills"], key=lambda e: e["t"]):
                        if e_["kt"] not in ("A", "B"):
                            continue
                        diff += 1 if e_["kt"] == s1 else -1
                        xs_ += [off_ + e_["t"], off_ + e_["t"]]; ys_ += [ys_[-1], diff]
                        hov += ["", f"{m_['map']} {ui.mmss(e_['t'])} · {e_['k']} killed {e_['v'] or '?'}"]
                    off_ += max(m_["seconds"], 1)
                    seg_tot.append((off_, diff - d_start, diff))
                xs_.append(off_); ys_.append(diff); hov.append("")
                fig = go.Figure()
                fig.add_scatter(x=xs_, y=[max(v, 0) for v in ys_], mode="lines", line=dict(width=0), fill="tozeroy", fillcolor=ui.rgba(col[t1], .8), hoverinfo="skip", showlegend=False)
                fig.add_scatter(x=xs_, y=[min(v, 0) for v in ys_], mode="lines", line=dict(width=0), fill="tozeroy", fillcolor=ui.rgba(col[t2], .8), hoverinfo="skip", showlegend=False)
                fig.add_scatter(x=xs_, y=ys_, mode="lines", line=dict(color=ui.INK, width=1), hovertext=hov, hoverinfo="text", showlegend=False)
                for x0, lab in marks:
                    fig.add_vline(x=x0, line=dict(color=ui.STEEL, width=1, dash="dot"))
                    fig.add_annotation(x=x0, y=1, yref="paper", text=lab, showarrow=False, xanchor="left", yanchor="bottom", font=dict(size=11, color=ui.MUTED))
                # each map's own swing and the running total, written low in that map's stretch (one label a map, so none overlap)
                for (x0, _), (x1, d_map, d_run) in zip(marks, seg_tot):
                    sg = lambda v: f"{'+' if v > 0 else '−' if v < 0 else '±'}{abs(v)}"  # noqa: E731
                    fig.add_annotation(x=(x0 + x1) / 2, y=0, yref="paper", yanchor="bottom", showarrow=False,
                                       text=f"<b>{sg(d_map)}</b> this map · {sg(d_run)} total", font=dict(size=11, color=ui.INK),
                                       bgcolor=ui.rgba(ui.BG, .7), borderpad=3)
                ui.plotly_layout(fig, height=270)
                fig.add_hline(y=0, line=dict(color=ui.STEEL, width=1))
                fig.update_xaxes(visible=False, range=[0, off_])
                fig.update_layout(margin=dict(l=8, r=8, t=30, b=8))
                # the same reach above and below, so even means the middle of the chart whichever side led by more
                lim_ = max(abs(min(ys_)), abs(max(ys_)), 3) + 2
                fig.update_yaxes(range=[-lim_, lim_], zeroline=False)
                K.axes(fig, x=False)
                ui.html(h2("Kill Swing", right=from_maps(len(pool))) + intro(f"{t1}'s kills minus {t2}'s, across the whole series.",
                                                                        "Dotted Lines: a new map starts. Under each map: its own difference, then the series total."))
                # a phone is too narrow for a label over every map: the chart drops them and the maps are listed under it instead
                sg_ = lambda v: f"{'+' if v > 0 else '−' if v < 0 else '±'}{abs(v)}"  # noqa: E731
                ph_rows = "".join(f"<div style='display:flex; justify-content:space-between; gap:12px; padding:7px 0; border-bottom:1px solid {ui.RULE}'>"
                                  f"<span>{lab}</span><span class='cbn' style='white-space:nowrap'><b>{sg_(d_map)}</b> this map · {sg_(d_run)} total</span></div>"
                                  for (_, lab), (_, d_map, d_run) in zip(marks, seg_tot))
                ui.html("<style>.fr-ks-ph { display: none; } @media (max-width: 640px) { .st-key-fr_ks .annotation { display: none; }"
                        " .fr-ks-ph { display: block; } }</style>")
                fig_gap()
                with st.container(key="fr_ks"):
                    plot(fig)
                ui.html(f"<div class='fr-ks-ph' style='font-size:13px; color:{ui.INK}; border-top:1px solid {ui.RULE2}; margin:4px 0 12px'>{ph_rows}</div>"
                        + ui.legend([(ui.swatch(col[t1], 14, 10), f"{t1} ahead"), (ui.swatch(col[t2], 14, 10), f"{t2} ahead")])
                        + foot(f"Final: {t1} {'+' if diff >= 0 else '−'}{abs(diff)} in kills over the series."))
            elif _v == "Scoreboard":
                n = lambda p: int(P[p].get("maps", 0))  # noqa: E731
                rows = []
                for p in sorted(P, key=lambda p: -P[p].get("k_off", 0) / max(P[p].get("d_off", 0), 1)):
                    v = P[p]; k, d = v.get("k_off", 0), v.get("d_off", 0); ok, od = v.get("open_k", 0), v.get("open_d", 0)
                    mk = v.get("doubles", 0) + v.get("triples", 0) + v.get("quads", 0)
                    rows.append((p, n(p), {"kd": (k / max(d, 1), f"{k / max(d, 1):.2f}"), "kdn": (k - d, f"{int(k)}–{int(d)}"),
                                            "open": ((ok / (ok + od)) if ok + od else None, f"{int(ok)}–{int(od)}"),
                                            "traded": ((v.get("traded", 0) / v["deaths"]) if v.get("deaths") else None, pc(v.get("traded", 0) / v["deaths"]) if v.get("deaths") else "—"),
                                            "tkr": ((v.get("avenged", 0) / v["avenge_n"]) if v.get("avenge_n") else None, pc(v.get("avenged", 0) / v["avenge_n"]) if v.get("avenge_n") else "—"),
                                            "multi": (mk, str(int(mk))), "life": (v.get("life"), ui.mmss(v["life"]) if v.get("life") is not None else "—")}))
                cols = [("kd", "K/D"), ("kdn", "Kills–Deaths"), ("open", "Opening Won–Lost"), ("traded", "Deaths Traded"), ("tkr", "Teammates Traded"),
                        ("multi", "Multi-Kills"), ("life", "Avg Life")]
                ui.html(h2("Scoreboard", right=from_maps(len(pool))) + K.defs(("K/D", "kills divided by deaths, from the saved scoreboards"),
                                                                            ("Teammates Traded", "when a teammate died near them, how often they got the killer"),
                                                                            ("Multi-Kills", "two or more kills within 4 seconds"))
                        + K.heat_table(cols, rows, "fr_series_sb", {}, min_width=760)
                        + foot("Shaded by rank: " + ui.better() + "."))
            elif _v == "Standouts":
                def best(key_fn, fmt, lab, sub_fn):
                    vals = {p: key_fn(p) for p in P}
                    vals = {p: x for p, x in vals.items() if x is not None}
                    if not vals:
                        return ""
                    p = max(vals, key=vals.get)
                    return (f"<div class='cb-rise' style='border:1px solid {ui.RULE2}; border-left:3px solid {ui.BLUE}; padding:12px 14px; "
                            f"background:{ui.GLASS}'><div style='font-size:12px; letter-spacing:1px; text-transform:uppercase; "
                            f"color:{ui.MUTED}; font-weight:600'>{lab}</div><div style='font-size:22px; font-weight:600; margin-top:6px'>{p}</div>"
                            f"<div class='cbn' style='font-size:28px; font-weight:300; line-height:1.1'>{fmt(vals[p])}</div>"
                            f"<div style='font-size:12.5px; color:{ui.MUTED}; margin-top:4px'>{sub_fn(p)}</div></div>")
                hp_ = [m_ for m_ in pool if m_["mode"] == "HP"]; snd_ = [m_ for m_ in pool if m_["mode"] == "SND"]
                cards = [best(lambda p: P[p].get("k_off", 0), lambda x: str(int(x)), "Most Kills", lambda p: f"{int(P[p].get('d_off', 0))} deaths"),
                         best(lambda p: P[p].get("k_off", 0) / max(P[p].get("d_off", 0), 1), f2, "Best K/D", lambda p: f"{int(P[p].get('k_off', 0))}–{int(P[p].get('d_off', 0))}"),
                         best(lambda p: P[p].get("open_k", 0), lambda x: str(int(x)), "Most Opening Kills", lambda p: f"Won {int(P[p].get('open_k', 0))}, lost {int(P[p].get('open_d', 0))}"),
                         best(lambda p: P[p].get("trade_kills", 0), lambda x: str(int(x)), "Most Trade Kills", lambda p: "Killed a teammate's killer within 5 seconds"),
                         best(lambda p: P[p].get("doubles", 0) + P[p].get("triples", 0) + P[p].get("quads", 0), lambda x: str(int(x)), "Most Multi-Kills",
                              lambda p: f"{int(P[p].get('triples', 0) + P[p].get('quads', 0))} of them triples or more")]
                if hp_:
                    cards.append(best(lambda p: sum(x for x in (F.off(m_, p, "hill_time") for m_ in hp_ if p in m_["team"]) if x) or None, ui.mmss, "Most Hill Time",
                                      lambda p: f"Over {plural(sum(1 for m_ in hp_ if p in m_['team']), 'Hardpoint map')}"))
                if snd_:
                    cards.append(best(lambda p: sum(int(F.off(m_, p, "bombs_planted") or 0) for m_ in snd_ if p in m_["team"]) or None, lambda x: str(int(x)),
                                      "Most Plants", lambda p: "Search and Destroy"))
                ui.html(h2("Standouts", right=from_maps(len(pool)))
                        + f"<div style='display:grid; grid-template-columns:repeat(auto-fill, minmax(200px, 1fr)); gap:10px; margin-top:{FIG_TOP - 6}px'>{''.join(cards)}</div>")
            elif _v == "Head to Head Kills":
                r1 = [p for p in sorted(P) if all(side_of(m_, t1) == m_["team"].get(p) for m_ in pool if p in m_["team"])]
                r2 = [p for p in sorted(P) if p not in r1]
                ui.html(h2("Head to Head Kills", right=from_maps(len(pool))) + intro("Big Number: the kills by the player on the left on the player above.",
                                                                                "Small Number: every kill between the two, either way.",
                                                                                f"{K.strong()} cells: the player on the left wins that matchup.")
                        + K.h2h_grid(r1, fg["h2h"], {}, fg["open_h2h"], OL=fg["open_l2h"], CL=r2))
            elif _v == "Weapons":
                weapon_section(pool, sorted(P), {}, key="fr_series_w", top=0)
        K.explored()


def callouts_view(mo: str, mp: str, here: list[dict]) -> None:
    """Maps → Callouts: what every part of the map is called, and under it who plays the map best."""
    a = K.CM.art(mp, loose=True)
    hills_ = F.hill_map([m for m in ALL if m["map"] == mp and m["mode"] == "HP"], mp) if mo == "HP" and K.CM.art(mp) else None
    sites_ = F.site_spots([m for m in ALL if m["map"] == mp and m["mode"] == "SND"], mp) if mo == "SND" and K.CM.art(mp) else None
    st_ = K.stations(mp) if mo == "HJ" and K.CM.art(mp) else {}
    ui.html(h2("Callouts", top=48 if here else 36) + "<div style='height:12px'></div>"
            + tall(K.CM.html(a, mode=mo if mo in ("HP", "SND") else None, w=(669, 361), fs=(12, 9), hills=hills_, sites=sites_, nudge=True,
                             chips=[(x, y, nm, "ink", False, "") for nm, (x, y) in st_.items()]), mp, pad=16))
    rows = map_scores(mo, mp, here)
    if rows:
        games_ = len({i for r in rows for i in r["maps"]})
        extra = {"HP": "Hill Time", "SND": "First Bloods"}.get(mo)
        every_ = all(len(r["maps"]) < SMALL for r in rows)
        fade = lambda r, t: t if every_ or len(r["maps"]) >= SMALL else f"<span style='opacity:.6'>{t}</span>"  # noqa: E731
        nb = lambda t: f"<span style='white-space:nowrap'>{t}</span>"  # noqa: E731
        body = []
        for r in rows:
            g = len(r["maps"]); kd_ = r["k"] / max(r["d"], 1)
            row = [fade(r, r["p"]), fade(r, str(g)), (r["w"] / g, nb(f"{r['w']}–{g - r['w']}")), (kd_, nb(f"{r['k']:.0f}–{r['d']:.0f}")), (kd_, f"{kd_:.2f}"),
                   (r["dmg"] / g, f"{r['dmg'] / g:,.0f}") if r["dmg"] else (None, "—")]
            if extra:
                row.append((None, "—") if r["x"] is None else (r["x"] / g, ui.mmss(r["x"] / g)) if mo == "HP" else (r["x"], f"{r['x']:.0f}"))
            body.append(row)
        ui.html(h2("Who Plays It Best", right=from_maps(games_, "Game", small=every_)) + intro(
            ("Damage and hill time are per map." if mo == "HP" else "Damage is per map.") + f" Shaded by rank: {ui.better()}.")
            + K.shaded_table([("Player", "left"), ("Games", "right"), ("W\u2060–\u2060L", "right"), ("K–D", "right"), ("K/D", "right"), ("Damage", "right")] + ([(extra, "right")] if extra else []),
                             body, {2, 3, 4, 5, 6} if extra else {2, 3, 4, 5}, f"frm_best_{mo}_{K._slug(mp)}", min_width=600))


def map_scores(mo: str, mp: str, here: list[dict]) -> list[dict]:
    """Everyone's saved scoreboard numbers on one map in one mode, best K/D first: [{p, maps, w, k, d, dmg, x (hill time, or
    first bloods)}]. In league play every saved game counts, whether it has a VOD or not."""
    by: dict = {}
    num = lambda v: None if v is None or v != v else float(v)  # noqa: E731

    def add(p, mid, won, k, d, dmg, x):
        r = by.setdefault(p, {"p": p, "maps": set(), "w": 0, "k": 0.0, "d": 0.0, "dmg": 0.0, "x": None})
        r["maps"].add(mid); r["w"] += bool(won); r["k"] += num(k) or 0; r["d"] += num(d) or 0; r["dmg"] += num(dmg) or 0
        if num(x) is not None:
            r["x"] = (r["x"] or 0) + num(x)
    key = {"HP": "hill_time", "SND": "first_bloods"}.get(mo)
    if kind == "league":
        q = data.engine(tid)
        if not q.empty:
            f = q.pm[(q.pm["mode"] == mo) & (q.pm["map"] == mp)]
            for r in f.to_dict("records"):
                add(r["player"], r["match_id"], r["result"] == "W", r["kills"], r["deaths"], r.get("damage"), r.get(key) if key else None)
    else:
        for m in here:
            for p, t in m["team"].items():
                add(p, m["id"], m["winner"] == t, *(F.off(m, p, c) for c in ("kills", "deaths", "damage")), F.off(m, p, key) if key else None)
    return sorted((r for r in by.values() if r["k"] + r["d"]), key=lambda r: (-r["k"] / max(r["d"], 1), r["p"]))


def hills_taken(here: list[dict], mp: str) -> None:
    """Maps → Who Took Each Hill: the points each team scored on every hill, on the map. One game at a time; games with the
    same two teams can be added up."""
    games_ = sorted((m for m in here if F.hills(m)), key=lambda m: (str(m["date"] or ""), m["id"]), reverse=True)
    if not games_:
        ui.html(h2("Who Took Each Hill") + ui.empty_box("Nothing Here Yet", "No hill of these games has been read.", 12))
        return
    side = lambda m: frozenset(p for p, t in m["team"].items() if t == "A")  # noqa: E731
    pair_ = lambda m: frozenset((side(m), frozenset(m["team"]) - side(m)))  # noqa: E731
    same = len(games_) > 1 and len({pair_(m) for m in games_}) == 1
    pick = games_[0]["id"]
    if len(games_) > 1:
        c1, = head("Who Took Each Hill", 1)
        with c1:
            pick = st.selectbox("Game", (["ALL"] if same else []) + [m["id"] for m in games_], key=f"frm_took_{mp}", label_visibility="collapsed",
                                format_func=lambda o: "Every Game Together" if o == "ALL" else next(m["label"] or m["id"] for m in games_ if m["id"] == o))
        ui.html(rule())
    ms_ = games_ if pick == "ALL" else [m for m in games_ if m["id"] == pick]
    first = ms_[0]
    nm = {"A": first["team_a"] or "Team A", "B": first["team_b"] or "Team B"}
    hm_ = F.hill_map(here, mp)
    n_ = sum(1 for m in ms_ for _ in F.hills(m))
    if len(games_) == 1:
        ui.html(h2("Who Took Each Hill", right=f"<span style='font-size:13px; color:{ui.MUTED}'>{plural(n_, 'hill')} · 1 Game</span>"))
    got = []
    for c in hm_:
        ups = [(m, h) for m, h in c["ups"] if any(m["id"] == x["id"] for x in ms_)]
        if not ups:
            continue
        turn = lambda m: side(m) != side(first)  # noqa: E731
        pts = [((h["b"], h["a"]) if turn(m) else (h["a"], h["b"])) for m, h in ups]
        got.append((c, sum(a for a, _ in pts), sum(b for _, b in pts), pts, any(h["joined"] and not (h["exact"] or h["p"] == 1) for _, h in ups)))
    a_, b_ = sum(1 for g in got if g[1] > g[2]), sum(1 for g in got if g[2] > g[1])
    art_ = K.CM.art(mp)
    word = {p: n for p, n, *_ in art_["spots"] if p and n} if art_ else {}
    lead = (f"<b>{nm['A'] if a_ > b_ else nm['B']}</b> took <b>{max(a_, b_)} of {len(got)}</b> hills" if a_ != b_ else f"<b>{a_} hills each</b>") + (
        "" if a_ + b_ == len(got) else f", {len(got) - a_ - b_} level") + "."
    ui.html(K.read([lead]) + intro(f"Points on each hill, {nm['A']} first.", f"Orange: {nm['A']} won it", f"Blue: {nm['B']} won it"))
    tip_ = lambda c, pts, late: ui.tip(c["name"] + (f", {word[c['name']]}" if c["name"] in word else ""),  # noqa: E731
                                       *(f"Time {i + 1}: {x}–{y}" for i, (x, y) in enumerate(pts)), "The video starts partway through its first time up" if late else "")
    if art_:
        ui.html(tall(K.CM.html(art_, mode=None, w=(669, 361), fs=(12, 10), chips=[(c["spot"][0], c["spot"][1], f"{c['name']} · {x}–{y}", "a" if x > y else "b" if y > x else "ink", True, tip_(c, pts, late))
                                                                                 for c, x, y, pts, late in got], label=f"Points on each hill of {mp}"), mp, pad=16))
    ui.html("<div style='height:14px'></div>" + K.pick_duel([(c["name"] + (f", {word[c['name']]}" if c["name"] in word else ""), x, y, " · ".join(f"{p}–{q}" for p, q in pts) + (" each time it was up" if len(pts) > 1 else "")) for c, x, y, pts, _ in got],
                                                        nm["A"], nm["B"], name_w=130, cols=(K.M.a, K.M.b), what="{}", num_w=32))


def map_items(mo, here, mp, hm=None, spx=None, sk=None):
    """What a map's menu holds: only the views its games can fill. hm, spx, sk: worked out already, or left to this."""
    called_ = [("Map Views", "Callouts")] if K.CM.art(mp) else []          # (a map that isn't drawn has no names to show)
    if mo == "HP":
        hm = F.hill_control(here, mp)[0] if hm is None else hm
        has_mm = K.has_map(mp, "HP")
        return (called_ + ([("Map Views", "Who Took Each Hill")] if hm else []) + [("Map Views", "Heatmaps")] + ([("Map Views", "Usual Spots")] if hm else []) + ([("Map Views", "Setting Up"), ("Map Views", "Power Spots")] if hm and has_mm else [])
                 + ([("Map Views", "Spawns"), ("Map Views", "Hill Breaks"), ("Map Views", "Spawn Traps"),
                     ("Numbers", "Spawn Sheet"), ("Numbers", "Rotations by Hill")] if hm else []))
    if mo == "SND":
        spx = F.snd_spots(here, mp) if spx is None else spx
        fb, pls = spx["fb"], spx["plants"]
        return (called_ + [("Map Views", "Heatmaps"), ("Map Views", "Opening Spots"), ("Map Views", "Opening Routes")] + ([("Map Views", "First Bloods")] if fb else [])
                 + ([("Map Views", "After the Plant")] if pls else []) + [("Numbers", "Bomb Sites"), ("Numbers", "Site Hit Timing")])
    sk = F.spawn_kills(here, mp) if sk is None else sk
    return (called_ + [("Map Views", "Heatmaps")] + ([("Map Views", "Opening Spots")] if any(m.get("hj") for m in here) else []) + [("Map Views", "Spike Routes"), ("Map Views", "Pick-Ups and Carrier Deaths"), ("Map Views", "Spawns")]
             + ([("Map Views", "Spawn Traps")] if sk else []) + [("Numbers", "Carry Survival")])


def every_map(mo, ms, tm):
    """Maps → Every Map: how a mode's games go, across every map in it."""
    if mo == "HP":
        hills_ = [h for m in ms for h in F.hills(m) if not h["joined"]]
        decided = [h for h in hills_ if h["winner"]]
        rot_ = [r for mp_ in sorted({m["map"] for m in ms}) for r in F.rotations([m for m in ms if m["map"] == mp_], mp_)]
        hl_ = {(m["id"], h["t0"]): h for m in ms for h in F.hills(m)}
        fw = [r for r in rot_ if r["first"] and hl_.get((r["id"], r["t0"]), {}).get("winner")]
        brk_ = sum(len(F.breaks([m], m["map"])) for m in ms)
        lc = [F.leads(m)["changes"] for m in ms]
        ui.html(h2("Overview", right=from_maps(len(ms)), rule=False, top=40) + ui.kpis(
            [(str(len(hills_)), "Hills Seen"),
             (pc(sum(1 for r in fw if hl_[(r["id"], r["t0"])]["winner"] == r["first"]) / len(fw)) if fw else "—", "First Team There Wins the Hill"),
             (f1(brk_ / len(ms)) if ms else "—", "Hill Breaks per Game"),
             (f1(sum(lc) / len(lc)) if lc else "—", "Lead Changes per Game")], size=40)
            + foot(f"{len(decided)} of {len(hills_)} hills had a winner (more points on it); the rest finished level."))
        body = []
        for m in ms:
            L = F.leads(m); w = m["winner"]
            lw = L["lead"][w] / L["of"]
            names = {"A": m["team_a"], "B": m["team_b"]}
            hl = F.hills(m)
            won = {"A": sum(1 for h in hl if h["winner"] == "A"), "B": sum(1 for h in hl if h["winner"] == "B")}
            tie = sum(1 for h in hl if h["winner"] is None)
            rot = F.rotations([m], m["map"])
            fa = {"A": sum(1 for r in rot if r["first"] == "A"), "B": sum(1 for r in rot if r["first"] == "B")}
            body.append([{"v": f"{m['map']}<div style='font-size:12px; font-weight:400; color:{ui.MUTED}'>{m['label']}</div>", "w": 600},
                         f"{m['score_a']}–{m['score_b']}", pill(names[w] or f"Team {w}", TEAM_COL[w]), share_pill(pc(lw), lw),
                         str(L["changes"]), pill(str(L["comeback"]), ui.mix(ui.BG, ui.BLUE, .35), ui.INK) if L["comeback"] else "—",
                         (f"{won['A']}–{won['B']}" + (f"–{tie}" if tie else "")) if hl else "—", f"{fa['A']}–{fa['B']}" if rot else "—"])
        ui.html(h2("Leads and Comebacks", right=from_maps(len(ms))) + intro(
            "Led: how long the winner was ahead. Comeback: the biggest deficit they came back from.",
            "Hills Won and First to Hill: Team A–Team B. A third number: hills that finished level.")
            + "<div style='height:10px'></div>")
        with st.expander(f"See All {plural(len(body), 'Game')}"):
            ui.html(ui.table([("Game", "left"), ("Score", "right"), ("Winner", "left"), ("Led", "right"), ("Lead Changes", "right"),
                              ("Comeback", "right"), ("Hills Won", "right"), ("First to Hill", "right")], body, min_width=780))
    elif mo == "SND":
        sn = F.snd(ms)
        rounds_n = sum(len(r) for r in sn["maps"].values())
        plants = sum(s["n"] for s in sn["sites"].values()); won_after = sum(s["won"] for s in sn["sites"].values())
        ui.html(h2("Rounds", right=from_maps(len(ms)), rule=False, top=40) + ui.kpis(
            [(str(rounds_n), "Rounds"), (pc(sn["fb_won"] / sn["fb_rounds"]) if sn["fb_rounds"] else "—", "First Blood Wins the Round"),
             (str(plants), "Plants"), (pc(won_after / plants) if plants else "—", "Planting Team Wins the Round")], size=40))
        ma = F.man_advantage(ms)
        if ma:
            order_ = sorted(ma, key=lambda k: (-int(k.split("v")[0]), int(k.split("v")[1])))
            rows_ = [(k, plural(ma[k][1], "round"), pc(ma[k][0] / ma[k][1]), ma[k][0] / ma[k][1], ui.BLUE if i == 0 else ui.STEEL,
                      ui.tip(k, f"The team a player up won {ma[k][0]} of {ma[k][1]} rounds", align="l")) for i, k in enumerate(order_)]
            ui.html(h2("Player Advantage", right=from_maps(len(ms))) + intro(
                "How often the team with more players alive goes on to win the round.",
                "A round counts once for every situation it goes through.") + K.bars(rows_, name_w=90))
        if sn["sites"]:
            rr = ""
            for i, (mname, s) in enumerate(sorted(sn["sites"].items(), key=lambda x: -x[1]["n"])):
                d = .15 + i * .07
                pt = [p_["t"] for p_ in F.snd_spots(ms, mname)["plants"]]
                tp = ui.tip(mname, f"Site A: {plural(s['A'], 'plant')} · Site B: {plural(s['B'], 'plant')}",
                            f"The planting team won {s['won']} of {s['n']} rounds", f"Plants land {secs(med(pt))} into a round, typically" if pt else "", align="l")
                rr += (f"<div class='cb-tap fr-du7' tabindex='0' style='display:grid; grid-template-columns:minmax(0,110px) 22px 26px minmax(0,1fr) 26px 22px 56px; align-items:center; gap:8px; "
                       f"padding:10px 0; border-bottom:1px solid {ui.RULE}'>"
                       f"<span style='font-size:14px; font-weight:600'>{mname}</span>{K.site_badge('A')}<span class='cbn' style='text-align:right; font-size:15px'>{s['A']}</span>"
                       f"<div style='display:flex; gap:2px; height:12px; background:{ui.TRACK}'><div class='cb-gx fromr' style='flex:{s['A']} 1 0; background:{ui.BLUE}; animation-delay:{d:.2f}s'></div>"
                       f"<div class='cb-gx' style='flex:{s['B']} 1 0; background:{ui.STEEL}; animation-delay:{d:.2f}s'></div></div>"
                       f"<span class='cbn' style='font-size:15px'>{s['B']}</span>{K.site_badge('B')}"
                       f"<span class='cbn w' style='text-align:right; font-size:15px'>{pc(s['won'] / s['n'])}</span>{tp}</div>")
            ui.html(h2("Plant Sites", right=from_maps(len(ms))) + intro("Plants at site A and site B on each map.",
                                                                        "Right: how often the planting team went on to win the round.")
                    + f"<div style='margin-top:{FIG_TOP - 8}px'>{rr}</div>" + DU_CSS
                    + ui.legend([(ui.swatch(ui.BLUE, 14, 10), "Site A"), (ui.swatch(ui.STEEL, 14, 10), "Site B")]))
    else:
        hj = F.hijack(ms)
        H = hj["players"]; pl = hj["plants"]
        ui.html(h2("Overview", right=from_maps(len(ms)), rule=False, top=40) + ui.kpis(
            [(str(sum(int(v.get("carries", 0)) for v in H.values())), "Carries"),
             (pc(hj["converted"] / hj["past_half"]) if hj["past_half"] else "—", "Pushes Past Halfway That Scored"),
             (str(len(pl)), "Plants"), (f1(np.mean([p["points"] for p in pl if p.get("points") is not None])) if pl else "—", "Points per Plant While Uploading")], size=40))
        es = F.escorts(ms)
        if sum(v[1] for v in es.values()):
            a_, b_ = f"{F.ALONE:.1f}", f"{2 * F.ALONE:.1f}"
            bands = (("with", "Teammate Close", f"Within {a_} seconds of sprinting on average: the usual gap between teammates"),
                     ("near", "Teammate in Range", f"{a_} to {b_} seconds: a teammate a lane ahead or behind, e.g. pushed up to block"),
                     ("alone", "Carrying Alone", f"Nobody within {b_} seconds on average"))
            rows_ = [(lab_, plural(es[k][1], "carry").replace("carrys", "carries"), pc(es[k][0] / es[k][1]) if es[k][1] else "—",
                      (es[k][0] / es[k][1]) if es[k][1] else 0, ui.BLUE if k == "with" else ui.STEEL,
                      ui.tip(lab_, d_, f"{es[k][0]} of {es[k][1]} carries scored", align="l")) for k, lab_, d_ in bands]
            ui.html(h2("Escorts", right=from_maps(len(ms))) + intro(
                "How often a carry scores, by how close the nearest teammate stays.",
                f"Close: within {a_} seconds' sprint. In range: up to {b_}.",
                "Carries of 2 seconds or more.")
                + K.bars(rows_, name_w=190))
        body = []
        for m in ms:
            game_ = {"v": f"{m['map']}<div style='font-size:12px; font-weight:400; color:{ui.MUTED}'>{m['label']}</div>", "w": 600}
            if not m.get("hj"):         # an early recording, from before the reader followed the Spike
                body.append([game_, f"{m['score_a']}–{m['score_b']}", f"<span style='color:{ui.MUTED}'>The Spike wasn't read on this one</span>", "—"])
                continue
            po = F.possession(m)
            cell = (f"<div style='display:grid; grid-template-columns:40px minmax(80px,1fr) 40px; gap:8px; align-items:center'>"
                    f"<span class='cbn' style='text-align:right'>{ui.mmss(po['A'])}</span><div style='display:flex; gap:2px; height:10px'>"
                    f"<div class='cb-gx fromr' style='flex:{po['A']} 1 0; background:{TEAM_COL['A']}'></div><div class='cb-gx' style='flex:{po['B']} 1 0; background:{TEAM_COL['B']}'></div></div>"
                    f"<span class='cbn'>{ui.mmss(po['B'])}</span></div>")
            np_ = {"A": sum(1 for p in m["hj"]["plants"] if p.get("team") == "A"), "B": sum(1 for p in m["hj"]["plants"] if p.get("team") == "B")}
            body.append([game_, f"{m['score_a']}–{m['score_b']}", cell, f"{np_['A']}–{np_['B']}"])
        ui.html(h2("Possession by Map", right=from_maps(sum(1 for m in ms if m.get("hj")))) + intro("Time each team held the Spike, and plants (Team A–Team B).")
                + f"<div style='margin-top:{FIG_TOP - 14}px'>"
                + ui.table([("Game", "left"), ("Score", "right"), ("Holding the Spike · Team A vs Team B", "left"), ("Plants", "right")],
                           body, min_width=620) + "</div>"
                + ui.legend([(ui.swatch(TEAM_COL["A"], 14, 10), "Team A"), (ui.swatch(TEAM_COL["B"], 14, 10), "Team B")]))


HOLD_COL, PASS_COL = K.M.b, K.M.grey      # Setting Up / Power Spots, every second: holding a spot (blue), passing through (grey)


def every_second(kind, sus, hm, mp, hpick, wpick):
    """Setting Up for the Next Hill / Power Spots in full: every second a player spent inside a hill's set-up range (before
    it came up, or while it was up), as bubbles you can hover (K.spot_bubbles: one per small square of the map, sized by the
    seconds there), blue for seconds holding a spot and grey for seconds passing through."""
    ui.html(intro("Every second players spent at or around a hill in the 12 seconds before it comes up. Bigger: more time there." if kind == "su" else
                  "Every second players spent anywhere on the map while a hill is up. Bigger: more time there.") + "<div style='height:6px'></div>")
    show = st.segmented_control("Show", ["both", "hold", "pass"], default="both" if kind == "su" else "hold", required=True, key=f"frm_{kind}_show2_{mp}", label_visibility="collapsed",
                                format_func={"both": "All of It", "hold": "Standing Still", "pass": "On the Move"}.get) or "both"
    pts = [p_ for s_ in sus if hpick in ("ALL", s_["hill"]) for p_ in s_["pts"] if wpick in ("ALL", p_[3])]
    held = [p_ for p_ in pts if p_[4]]; passing = [p_ for p_ in pts if not p_[4]]
    ui.html("<div style='height:8px'></div>")
    fig, W, Hh = K.minimap(mp, "HP")
    if fig is None:
        ui.html(K.no_map())
        return
    K.hill_marks(fig, [c_ for c_ in hm if hpick in ("ALL", c_["name"])], alpha=0.9)
    if hpick != "ALL":
        K.hill_marks(fig, [c_ for c_ in hm if c_["name"] != hpick], alpha=0.3)
        c_ = next(c_ for c_ in hm if c_["name"] == hpick)
        K.radius_ring(fig, c_["spot"][0], c_["spot"][1], c_.get("r") or F.HILL_R)
        K.radius_ring(fig, c_["spot"][0], c_["spot"][1], (c_.get("r") or F.HILL_R) + F.DUEL_PAD, colour=K.M.dim)
    K.spot_bubbles(fig, ([([(p_[0], p_[1], p_[3]) for p_ in passing], PASS_COL, "On the move")] if show != "hold" else [])
                   + ([([(p_[0], p_[1], p_[3]) for p_ in held], HOLD_COL, "Standing still")] if show != "pass" else []))
    plot(fig)
    ui.html(K.map_foot(([(V.ring_key(), "The hill (where hill time counts)"), (V.dash_key(K.M.dim), "The hill and the ground around it")] if hpick != "ALL" else [])
                       + ([(ui.swatch(HOLD_COL, 12, 12, round_=True), f"Standing still: {plural(len(held), 'second')}")] if show != "pass" else [])
                       + ([(ui.swatch(PASS_COL, 12, 12, round_=True), f"On the move: {plural(len(passing), 'second')}")] if show != "hold" else [])))


def _gun_by(by: dict) -> dict:
    """{gun: kills} on the weapon bars' parts: HAN 86, VEL 46, Sang 9MM, and everything else as Other."""
    out = {g: by.get(g, 0) for g in F.GUNS}
    out["Other"] = sum(v for k, v in by.items() if k not in F.GUNS)
    return out


def _gun_tip(name, by, read=None, kills=None):
    tot = sum(by.values()) or 1
    other = ", ".join(f"{F.GUN_NAMES.get(k_, k_)} {n_}" for k_, n_ in sorted(by.items(), key=lambda kv: -kv[1]) if k_ not in F.GUNS and n_)
    return ui.tip(name, *(f"{K.GUN_LABEL[g]}: {int(v)} ({round(100 * v / tot)}%)" for g, v in sorted(_gun_by(by).items(), key=lambda gv: -gv[1]) if v),
                  (f"Other: {other}" if other else ""), (f"Weapon read on {read} of {kills} kills" if read is not None else ""), align="l")


def weapon_section(ms, order, tm, key, title="Weapons", top=48, one_game=False):
    """Weapons: what each player's kills came with, from the kill feed. Each bar is a player's own split, biggest part
    first, so their main gun leads; the colour (and icon) says which gun. Then headshots, wallbangs, knife and
    grenade kills, and team kills."""
    wp = F.weapons(ms)
    # VEL 46 players at the top, HAN 86 players at the bottom, by their share (to the whole percent)
    vel_ = lambda p: round(100 * _gun_by(wp[p]["by"])["VEL 46"] / max(sum(wp[p]["by"].values()), 1))  # noqa: E731
    han_ = lambda p: round(100 * _gun_by(wp[p]["by"])["HAN 86"] / max(sum(wp[p]["by"].values()), 1))  # noqa: E731
    rows_p = sorted((p for p in order if wp.get(p, {}).get("read")), key=lambda p: (-vel_(p), han_(p), p))
    if not rows_p:
        return
    small_ = (not one_game) and K.all_small(wp[p]["maps"] for p in rows_p)
    rr = [(p, _gun_by(wp[p]["by"]), _gun_tip(p, wp[p]["by"], wp[p]["read"], wp[p]["kills"]), wp[p]["maps"]) for p in rows_p]
    ui.html(h2(title, top=top) + ("" if one_game else K.read(R.main_gun(wp)))
            + K.weapon_bars(rr, tm))
    # the extras: headshots, wallbangs, knife and grenade kills, team kills
    hrow = []
    for p in rows_p:
        v_ = wp[p]
        if not v_["read"]:
            continue
        vals = {"hs": (v_["hs"] / v_["read"], f"{pc(v_['hs'] / v_['read'])} ({v_['hs']})"),
                "wb": (v_["wb"], str(v_["wb"])),
                "melee": (v_["by"].get("Knife", 0) + v_["by"].get("Grenade", 0), f"{v_['by'].get('Knife', 0)} · {v_['by'].get('Grenade', 0)}"),
                "tk": (v_["team_kills"], str(v_["team_kills"]) if v_["team_kills"] else "—")}
        hrow.append((p, v_["maps"], vals))
    hrow.sort(key=lambda r: (-r[1], -r[2]["hs"][0]))      # most maps first; level on maps, the higher headshot rate first
    if hrow:
        any_wb = any(v_["wb"][0] for _, _, v_ in hrow)
        cols_ = [("hs", "Headshots")] + ([("wb", "Wallbangs")] if any_wb else []) + [("melee", "Knife · Grenade"), ("tk", "Team Kills")]
        if one_game:                                            # one game: the plain numbers (nothing to rank them against)
            body_ = [[{"v": K.pname(p, tm), "w": 600}] + [v_[k_][1] for k_, _ in cols_] for p, _, v_ in hrow]
            ui.html(sub("Headshots, Wallbangs and More", FIG_TOP + 10)
                    + f"<div style='margin-top:{FIG_TOP - 8}px'>" + ui.table([("Player", "left")] + [(lab_, "right") for _, lab_ in cols_], body_, min_width=480, cls="cb-fit") + "</div>"
                    + foot("Headshots: share of their kills with the skull in the kill feed." + ("" if any_wb else " No wallbangs read in this game.")))
            return
        ui.html(sub("Headshots, Wallbangs and More", FIG_TOP + 10)
                + K.heat_table(cols_, hrow,
                               f"{key}_hs", tm, lows=("tk",), min_width=560, plain=("melee", "tk"),
                               tips={"hs": "Share of their kills that were headshots.",
                                     "wb": "Kills through a wall: the wallbang mark in the kill feed.",
                                     "melee": "Knife kills · grenade kills (frag and semtex).",
                                     "tk": "Teammates they killed (it counts as the teammate's death, nobody's kill)."})
                + foot("" if any_wb else "No wallbangs read in these maps yet.", "Every player here is a small sample so far." if small_ else ""))


# ---------------------------------------------------------------- mode panels (Maps/Modes): one new read per mode, full width
def _strip(vals, lo, hi, colr, med_=None, h=22):
    """Every value as a small dot along a track from lo to hi, with the median as a tall tick."""
    dots = "".join(f"<span style='position:absolute; left:calc({100 * (min(max(v, lo), hi) - lo) / (hi - lo):.2f}% - 4px); top:{(h - 8) / 2 + ((i * 7) % 3 - 1) * 4:.0f}px; "
                   f"width:8px; height:8px; border-radius:50%; background:{colr}; opacity:.55'></span>" for i, v in enumerate(vals))
    mk = (f"<span style='position:absolute; left:calc({100 * (min(max(med_, lo), hi) - lo) / (hi - lo):.2f}% - 1.5px); top:-3px; width:3px; height:{h + 6}px; "
          f"background:{ui.INK}'></span>") if med_ is not None else ""
    return f"<div style='position:relative; height:{h}px; background:{ui.TRACK}'>{dots}{mk}</div>"


def site_hit_panel(here, mp, top=56):
    """SnD: how quickly attackers first get onto a bomb site each round, and which one."""
    sh = [r for r in F.site_hits(here) if r["map"] == mp]
    if len(sh) < 4:
        return
    hit = [r for r in sh if r["hit"] is not None]
    by = {k: [r["hit"] for r in hit if r["site"] == k] for k in ("A", "B")}
    fig = go.Figure()
    for yi, k in ((1, "A"), (0, "B")):
        rs = [r for r in hit if r["site"] == k]
        if not rs:
            continue
        colr = ui.BLUE if k == "A" else ui.STEEL
        for won in (True, False):
            sel = [r for r in rs if r["won"] == won]
            if not sel:
                continue
            fig.add_scatter(x=[r["hit"] for r in sel], y=[yi + ((i * 37) % 7 - 3) * .06 for i, r in enumerate(sel)], mode="markers",
                            marker=dict(size=13, color=colr if won else "rgba(0,0,0,0)", line=dict(color=colr, width=2)),
                            name=f"Site {k} · {'Won' if won else 'Lost'}", showlegend=False,
                            hovertext=[f"Round {r['round']} · {r['first']} first on {k} at {r['hit']:.0f}s<br>{'Attackers won' if won else 'Attackers lost'}"
                                       + (" · planted" if r["plant"] else "") for r in sel], hoverinfo="text")
        md = statistics.median(by[k])
        fig.add_shape(type="line", x0=md, x1=md, y0=yi - .32, y1=yi + .32, line=dict(color=ui.INK, width=3))
    ui.plotly_layout(fig, height=250)
    hi = max([r["hit"] for r in hit] + [40])
    xt = list(range(0, int(hi) + 5, 10))
    fig.update_xaxes(range=[0, hi + 4], title=None, tickvals=xt, ticktext=[f"{t}s" for t in xt])
    fig.update_yaxes(tickvals=[1, 0], ticktext=["Site A", "Site B"], range=[-.6, 1.6], showgrid=False)
    fig.update_layout(margin=dict(l=8, r=8, t=10, b=8))
    K.axes(fig)
    nohit = len(sh) - len(hit)
    early = [r for r in hit if r["hit"] <= 30]; late = [r for r in hit if r["hit"] > 30]
    ui.html(h2("Site Hit Timing", right=from_maps(len(here), "Game"), top=top) + K.read(R.site_hits(hit))
            + K.defs(("Site Hit", "an attacker's first step onto a bomb site"),
                     ("Dots", "one a round · filled: attackers won it · open: they lost it"),
                     ("Tall Tick", "the middle one for that site"))
            + spawn_kpis([(f"{statistics.median(by['A']):.0f}s" if by["A"] else "—", f"Median to Site A · {plural(len(by['A']), 'round')}", None),
                          (f"{statistics.median(by['B']):.0f}s" if by["B"] else "—", f"Median to Site B · {plural(len(by['B']), 'round')}", None),
                          (f"{sum(r['won'] for r in early)}–{len(early) - sum(r['won'] for r in early)}", "Hit by 30s · attackers won–lost", None),
                          (f"{sum(r['won'] for r in late)}–{len(late) - sum(r['won'] for r in late)}", "Hit after 30s · won–lost", None)]))
    fig_gap(); plot(fig)
    ui.html(foot(f"{plural(nohit, 'round')} with no attacker on a site before the round ended." if nohit else "An attacker reached a site in every round."))


def carry_panel(here, top=56):
    """Hijack: how long a Spike carrier lives once they pick it up."""
    cs = F.carry_survival(here)
    if cs["n"] < 8:
        return
    at = dict(cs["all"])
    pl = sorted(cs["players"], key=lambda p: -cs["players"][p][1])
    if not pl:
        return
    ui.html(h2("Carry Survival", right=from_maps(len(here), "Game"), top=top) + K.read(R.carries(cs))
            + K.defs(("Carry Survival", "the share of carriers still alive this long after picking the Spike up"),
                     ("Counted", "a carry that ends in a plant or a throw drops out there; only a killed carrier brings the line down"))
            + spawn_kpis([(str(cs["n"]), "Carries", None), (str(cs["killed"]), "Carriers killed", None),
                          (pc(at.get(4, 0)), "Still alive at 4s", None), (pc(at.get(10, 0)), "Still alive at 10s", None)])
            + "<div style='height:14px'></div>")
    who = st.segmented_control("Player", pl, default=pl[0], required=True, key="frm_carry_who", label_visibility="collapsed") or pl[0]
    fig = go.Figure()
    for p in pl:
        if p != who:                          # the others stay in the background, for the range everyone falls in
            cv, n_ = cs["players"][p]
            fig.add_scatter(x=[t for t, _ in cv], y=[a * 100 for _, a in cv], mode="lines", line=dict(color=ui.RULE2, width=1.5, shape="hv"), hoverinfo="skip")
    fig.add_scatter(x=[t for t, _ in cs["all"]], y=[a * 100 for _, a in cs["all"]], mode="lines", line=dict(color=ui.INK, width=2.5, shape="hv", dash="dot"),
                    name="Every carry", hovertemplate="Every carry: %{y:.0f}% still alive<extra></extra>")
    cv, n_ = cs["players"][who]
    fig.add_scatter(x=[t for t, _ in cv], y=[a * 100 for _, a in cv], mode="lines", line=dict(color=ui.BLUE, width=4, shape="hv"),
                    name=who, hovertemplate=f"{who}: %{{y:.0f}}% still alive<extra></extra>")
    ui.plotly_layout(fig, height=320)
    fig.update_xaxes(range=[0, 30], tickvals=[0, 5, 10, 15, 20, 25, 30], ticktext=[f"{t}s" for t in (0, 5, 10, 15, 20, 25, 30)])
    fig.update_yaxes(range=[0, 102], tickvals=[0, 25, 50, 75, 100], ticktext=[f"{t}%" for t in (0, 25, 50, 75, 100)])
    fig.update_layout(margin=dict(l=8, r=8, t=10, b=8), hovermode="x unified", showlegend=False)
    K.axes(fig)
    fig_gap(); plot(fig)
    dot_ = f"<span style='display:inline-block; width:18px; border-top:3px dotted {ui.INK}'></span>"
    ui.html(ui.legend([(ui.swatch(ui.BLUE, 18, 4), f"{who}: {plural(n_, 'carry').replace('carrys', 'carries')}"), (dot_, "Every carry"),
                       (ui.swatch(ui.RULE2, 18, 2), "Everyone else")])
            + (foot("Under 5 carries: one death moves the line a long way.") if n_ < 5 else ""))


def spawn_kpis(items) -> str:
    """The Spawns numbers: the app's big-number row, without its own heavy top rule (the section's rule is just above)."""
    cells = "".join(f"<div class='cb-kpi cb-rise' style='padding:16px 0 4px'><div class='cb-kpi-n cbn' style='font-weight:300; font-size:34px; line-height:1;"
                    f"{f' color:{c};' if c else ''}'>{v}</div><div style='font-size:13px; color:{ui.MUTED}; margin-top:8px; line-height:1.4'>{lab}</div></div>"
                    for v, lab, c in items)
    return f"<div style='display:grid; grid-template-columns:repeat(auto-fit, minmax(max(140px, 22%), 1fr)); column-gap:24px; margin-top:4px'>{cells}</div>"


# ============================================================================ OVERVIEW
def scout_maps(who, games, picked=None):
    """The Player tab's scouting tables: for each mode they've played, every map in it (with a small map picture), their
    record, K/D and that mode's own numbers, best K/D first, shaded like the other tables (each column by rank, darker
    is better). Every map of the mode shows, whatever the map picker says (the one picked is marked)."""
    cols_mode = {
        "HP": [("ht", "Hill Time / Game"), ("ow", "Opening Won–Lost"), ("tr", "Deaths Traded"), ("life", "Avg Life")],
        "SND": [("surv", "Survival %"), ("ow", "First Bloods Won–Lost"), ("cl", "Clutches Won"), ("pl", "Plants")],
        "HJ": [("cs", "Carry Time / Game"), ("sc", "Carries Scored"), ("ck", "Carrier Kills"), ("dt", "Dunks · Throw-Ins")],
    }
    blocks = ""
    for mode_ in ("HP", "SND", "HJ"):
        gm = [m for m in games if m["mode"] == mode_]
        if not gm:
            continue
        rows_ = []
        for mname in sorted({m["map"] for m in gm}):
            here = [m for m in gm if m["map"] == mname]
            f_ = F.fights(here)["players"].get(who, {})
            k_, d_ = int(f_.get("k_off", 0)), int(f_.get("d_off", 0))
            kd_ = k_ / max(d_, 1)
            ok_, od_ = int(f_.get("open_k", 0)), int(f_.get("open_d", 0))
            won_ = sum(1 for m in here if m["winner"] == m["team"][who])
            ng = len(here)
            dash = (None, "—")
            ow_ = (ok_ / (ok_ + od_), f"{ok_}–{od_}") if ok_ + od_ else dash
            if mode_ == "HP":
                ht = [x for x in (F.off(m, who, "hill_time") for m in here) if x is not None]
                tr_, dd_ = int(f_.get("traded", 0)), int(f_.get("deaths", 0))
                vals = {"ht": (sum(ht) / len(ht), ui.mmss(sum(ht) / len(ht))) if ht else dash, "ow": ow_,
                        "tr": (tr_ / dd_, pc(tr_ / dd_)) if dd_ else dash,
                        "life": (f_["life"], ui.mmss(f_["life"])) if f_.get("life") is not None else dash}
            elif mode_ == "SND":
                s_ = F.snd(here)["players"].get(who, {})
                pl_ = sum(int(F.off(m, who, "bombs_planted") or 0) for m in here)
                sv = (s_.get("survived", 0) / s_["rounds"]) if s_.get("rounds") else None
                cl_ = sum(1 for m in here for r in F.snd([m])["maps"].get(m["id"], []) for x in r["situations"]
                          if x["player"] == who and x["won"] and x["vs"] >= 2)
                vals = {"surv": (sv, pc(sv)) if sv is not None else dash, "ow": ow_, "cl": (cl_, str(cl_)), "pl": (pl_, str(pl_))}
            else:
                h_ = F.hijack(here)["players"].get(who, {})
                ca_, sc_ = int(h_.get("carries", 0)), int(h_.get("scored", 0))
                vals = {"cs": (h_.get("carry_s", 0) / ng, ui.mmss(h_.get("carry_s", 0) / ng)),
                        "sc": (sc_ / ca_ if ca_ else None, f"{sc_} of {ca_}"), "ck": (int(h_.get("carrier_kills", 0)), str(int(h_.get("carrier_kills", 0)))),
                        "dt": (int(h_.get("dunks", 0)) + int(h_.get("thrown_in", 0)), f"{int(h_.get('dunks', 0))} · {int(h_.get('thrown_in', 0))}")}
            name_ = (f"<span style='display:flex; align-items:center; gap:10px; min-width:0'><span class='fr-mthumb'>{ui.img_tag(mname, 'card')}</span>"
                     f"<span style='white-space:nowrap'>{mname}</span>"
                     + (f"<span style='font-size:10.5px; font-weight:600; letter-spacing:1px; text-transform:uppercase; color:{ui.BLUE}'>Picked</span>"
                        if picked == mname else "") + "</span>")
            rows_.append((kd_, [name_, str(ng), (won_ / ng, f"{won_}–{ng - won_}"), (kd_, f"{kd_:.2f}"), (kd_, f"{k_}–{d_}")]
                          + [vals[c] for c, _ in cols_mode[mode_]]))
        rows_.sort(key=lambda r: -r[0])
        shade = {2, 3, 4} | {5 + i for i in range(len(cols_mode[mode_]))}       # Kills–Deaths shades with K/D; W–L by win share
        nm_ = len(rows_)
        blocks += (f"<details class='fr-mm'{' open' if not blocks else ''}><summary><span>{MN[mode_]}</span>"
                   f"<span class='fr-mm-n'>{plural(nm_, 'map')} · {plural(len(gm), 'game')}</span></summary>"
                   + K.shaded_table([("Map", "left"), ("Games", "right"), ("W\u2060–\u2060L", "right"), ("K/D", "right"), ("Kills–Deaths", "right")]
                                    + [(lab_, "right") for _, lab_ in cols_mode[mode_]], [r for _, r in rows_], shade, f"fr_scoutmaps_{mode_}",
                                    min_width=860, lows=set()) + "</details>")
    if blocks:
        ui.html(h2("Map by Map", right=from_maps(len(games))) + intro(
            f"Shaded by rank: {ui.better()}.")
            + blocks
            + f"<style>.fr-mm {{ border-bottom: 1px solid {ui.RULE}; }} .fr-mm summary {{ list-style: none; cursor: pointer; display: flex; align-items: center; "
              f"gap: 12px; padding: 14px 2px 12px; font-size: 12px; letter-spacing: 1.2px; text-transform: uppercase; font-weight: 600; color: {ui.INK}; }}"
              " .fr-mm summary::-webkit-details-marker { display: none; }"
              f" .fr-mm summary::before {{ content: ''; width: 7px; height: 7px; border-right: 2px solid {ui.MUTED}; border-bottom: 2px solid {ui.MUTED};"
              " transform: rotate(-45deg); transition: transform .2s; margin-right: 2px; }"
              " .fr-mm[open] summary::before { transform: rotate(45deg); }"
              f" .fr-mm-n {{ margin-left: auto; font-size: 12px; letter-spacing: 0; text-transform: none; font-weight: 400; color: {ui.MUTED}; }}"
              " .fr-mm[open] { padding-bottom: 14px; }</style>"
            + "<style>.fr-mthumb { width: 46px; height: 26px; flex: none; overflow: hidden; display: flex; align-items: center; }"
              " .fr-mthumb img, .fr-mthumb > div { width: 100%; height: 100%; object-fit: cover; }</style>"
            + ui.legend([("".join(ui.swatch(c, 14, 12) for c in ui.pal()["ramp"]), "Lowest → highest")]))


def watch_the_difference(ms, pac, mo, mp):
    """Pace made visible: two players' typical lives (spawn to death; in SnD a round), replayed side by side on the
    minimap from the spawn, quickest and slowest by Pace to start. 'Another Life' steps through their other typical
    lives."""
    pl_ = sorted((p for p in pac if pac[p]["n"] >= 120), key=lambda p: -pac[p]["pace"])
    ui.html(h2("Watch the Difference", right=from_maps(len(ms)), top=28) + intro("Two players' typical lives, side by side.", "Pace: ground covered a second, where 1.00 is the map's average."))
    if len(pl_) < 2:
        ui.html(ui.empty_box("Not Enough Yet", "This needs two players with enough time on the minimap. Pick another mode or map."))
        return
    k_ = f"frpace_rep_{mo}_{mp}"
    for j, dflt in ((0, pl_[0]), (1, pl_[-1])):
        if st.session_state.get(f"{k_}_{j}") not in pl_:
            st.session_state[f"{k_}_{j}"] = dflt
    ui.html("<div style='height:6px'></div>")
    ca, cv, cb, cn = st.columns([1, 0.16, 1, 0.9], vertical_alignment="center")
    a = ca.selectbox("Player", pl_, key=f"{k_}_0", label_visibility="collapsed")
    with cv:
        ui.html(f"<div class='fr-vs cb-by' style='white-space:nowrap; margin:0 -6px; text-align:center; font-size:13px; font-weight:600; letter-spacing:1.5px; text-transform:uppercase; color:{ui.MUTED}'>vs</div>"
                        "<style>@media (max-width: 640px) { .fr-vs { line-height: 1; padding: 2px 0 16px; } }</style>")
    b = cb.selectbox("Against", [p for p in pl_ if p != a], key=f"{k_}_1" if st.session_state.get(f"{k_}_1") != a else f"{k_}_1b",
                     label_visibility="collapsed")
    pairs = life_pairs(a, b, tuple(m["id"] for m in ms), VODS, ms)
    n_ = len(pairs)
    ik = f"{k_}_i_{a}_{b}"
    # it opens on the first pair that shows what their seasons do: the quicker one quicker here too, by enough to see
    far = lambda x: (x[0]["pace"] / max(x[1]["pace"], .01)) ** (1 if pac[a]["pace"] >= pac[b]["pace"] else -1)  # noqa: E731
    first_ = next((i for i, x in enumerate(pairs) if far(x) >= 1.15 and min(x[0]["secs"], x[1]["secs"]) >= 8), 0)
    with cn:
        if st.button("Another Life", key=f"{k_}_next", disabled=n_ < 2):
            st.session_state[ik] = (st.session_state.get(ik, first_) + 1) % max(n_, 1)
    if not n_:
        ui.html(foot(f"No lives of {a} and {b} seen the whole way on the minimap to compare yet. Pick another two."))
        return
    i_ = st.session_state.get(ik, first_) % n_
    la, lb = pairs[i_]
    ui.html("<div style='height:10px'></div>")
    # what the two lives show, in words and three numbers
    def still_(lf):
        """How much of a life was spent standing still: under a fifth of running speed, second by second."""
        p_, k_s = lf["pts"], max(1, round(1 / (lf.get("step") or .25)))
        run_ = next((F.run_speed(m_) for m_ in ms if m_["id"] == lf.get("id")), None) or next((F.run_speed(m_) for m_ in ms if m_["map"] == lf["map"]), 25.0)
        q_ = [math.dist(p_[i][:2], p_[i + k_s][:2]) for i in range(0, len(p_) - k_s, k_s)]
        return sum(x < .2 * run_ for x in q_) / len(q_) if q_ else 0
    x_ = la["pace"] / max(lb["pace"], .01)
    f_, l_, x_ = (a, b, x_) if x_ >= 1 else (b, a, 1 / x_)
    say_ = f"In these two lives <b>{f_}</b> covers <b>{x_:.1f}×</b> the ground <b>{l_}</b> does every second." if x_ >= 1.15 else f"In these two lives <b>{a}</b> and <b>{b}</b> move at about the same pace."
    nums_ = [("Pace in This Life", f"{la['pace']:.2f}", f"{lb['pace']:.2f}"), ("Pace Over the Season", f"{pac[a]['pace']:.2f}", f"{pac[b]['pace']:.2f}"),
             ("Standing Still", pc(still_(la)), pc(still_(lb))), ("Time Alive", ui.mmss(la["secs"]), ui.mmss(lb["secs"]))]
    ui.html(K.read([say_], top=4) + "<style>.fr-wd { display:grid; grid-template-columns:minmax(0,1fr) 84px 84px; font-size:14.5px; max-width:460px; margin:10px 0 4px; } .fr-wd > * { padding:7px 0; border-bottom:1px solid " + ui.RULE + "; }"
            " .fr-wd .v { text-align:right; font-variant-numeric:tabular-nums; font-weight:600; } @media (max-width: 640px) { .fr-wd { max-width:none; font-size:14px; } }</style>"
            + f"<div class='fr-wd'><span></span><b data-sc class='v' style='color:{HEAT['A']}'>{a}</b><b data-sc class='v' style='color:{HEAT['B']}'>{b}</b>" + "".join(f"<span>{t_}</span><span class='v'>{u_}</span><span class='v'>{w_}</span>" for t_, u_, w_ in nums_) + "</div>")
    ui.html("<div style='height:12px'></div>")
    if not K.life_replay([(a, la, pac[a]), (b, lb, pac[b])]):
        ui.html(K.no_map())
        return
    ink_ = ui.INK
    where_ = lambda lf: f"{lf['map']} · {SHORT[lf['mode']]}{' · ' + lf['label'] if lf.get('label') else ''}, {ui.mmss(lf['t0'])} of the video"  # noqa: E731
    ui.html(K.map_foot([(f"<span style='display:inline-block; width:10px; height:10px; border-radius:50%; background:{ink_}'></span>", "Where they are"),
                        (f"<span style='display:inline-block; width:18px; border-top:3px solid {ink_}'></span>", "Last 5 seconds"),
                        (f"<span style='display:inline-block; width:18px; border-top:2px dashed {ink_}'></span>", "Still to come"),
                        (K.cross_key(ink_), "Died"), ("", "Bar: ground covered so far, against the one who covers more")])
            + foot(f"{a}: {where_(la)}.", f"{b}: {where_(lb)}.", f"Pair {i_ + 1} of {n_}; Another Life brings up the next." if n_ > 1 else ""))




INSPIRATION = ("https://youtu.be/DQJddK-OB3A",          # the talk the Film Room grew out of (Overview, under How It Works)
               "an MIT Sloan Sports Analytics Conference presentation on tracking data")


def headlines(ms):
    """The standout numbers across every VOD'd map, each opening its view in Tendencies."""
    fg = F.fights(ms); P = fg["players"]
    n = lambda p: int(P[p].get("maps", 0))  # noqa: E731
    heads = []      # (number, player, what it is, leaderboard view or None)
    od = {p: P[p].get("open_k", 0) / (P[p].get("open_k", 0) + P[p].get("open_d", 0)) for p in P if P[p].get("open_k", 0) + P[p].get("open_d", 0) >= 3}
    if od:
        p = max(od, key=od.get); heads.append((pc(od[p]), p, "Opening duels won", "Gunfights|Opening Duels"))
    mk = {p: (P[p].get("doubles", 0) + P[p].get("triples", 0) + P[p].get("quads", 0)) / max(n(p), 1) for p in P}
    if mk and max(mk.values()) > 0:
        p = max(mk, key=mk.get); heads.append((f2(mk[p]), p, "Multi-kills a map", "Gunfights|Multi-Kills"))
    spc = F.spacing(ms)
    al = {p: 1 - v["alone"] / v["deaths"] for p, v in spc.items() if v["deaths"] >= 5}
    if al:
        p = max(al, key=al.get); heads.append((pc(al[p]), p, "Deaths with backup close", "Gunfights|Fighting With Backup"))
    sn = F.snd(ms)["players"] if "SND" in modes else {}
    cw = {p: v.get("clutch_wins", 0) for p, v in sn.items()}
    hj = F.hijack(ms)["players"] if "HJ" in modes else {}
    ck = {p: v.get("carrier_kills", 0) for p, v in hj.items()}
    if cw and max(cw.values()) >= 2:
        p = max(cw, key=cw.get); heads.append((str(int(cw[p])), p, "SnD clutches won", None))
    elif ck and max(ck.values()) > 0:
        p = max(ck, key=ck.get); heads.append((str(int(ck[p])), p, "Spike carriers stopped", None))
    ff = {p: med(v) for p, v in F.first_fight(ms).items() if len(v) >= 8}
    if ff and len(heads) < 4:
        p = min(ff, key=ff.get); heads.append((secs(ff[p]), p, "Spawn to first fight", "Movement|Pace and Aggression"))

    def _go_lb(view):
        if VIEW:                # a tournament's stats: its menu has the view
            EMBED.go(view)
            return
        st.session_state[TAB] = "players"
        st.session_state[f"fr_lbx_{st.session_state.get('fr_mode')}"] = view
    if heads:
        ui.html(("" if VIEW else h2("Headlines", right=from_maps(len(ms), small=len(ms) < SMALL), top=30))
                + f"""<style>[class*="st-key-frhl_"] {{ position: relative; gap: 0 !important; height: 100%; }}
[class*="st-key-frhl_"] [data-testid="stElementContainer"]:has([data-testid="stButton"]) {{ position: absolute; inset: 0; z-index: 3; margin: 0 !important; height: 100%; }}
[class*="st-key-frhl_"] [data-testid="stButton"], [class*="st-key-frhl_"] [data-testid="stButton"] button {{ width: 100%; height: 100%; }}
[class*="st-key-frhl_"] [data-testid="stButton"] button {{ opacity: 0; cursor: pointer; }}
[class*="st-key-frhl_"] .fr-hl .cbn {{ transition: opacity .2s; }}
[class*="st-key-frhl_"]:hover .fr-hl .cbn {{ opacity: .75; }}
[class*="st-key-frhl_"]:hover .fr-hl-go {{ color: {ui.INK} !important; }}
@media (max-width: 640px) {{
  [data-testid="stHorizontalBlock"]:has([class*="st-key-frhl_"]) {{ flex-direction: row !important; flex-wrap: wrap !important; gap: 0 16px !important; }}
  [data-testid="stHorizontalBlock"]:has([class*="st-key-frhl_"]) > [data-testid="stColumn"] {{ flex: 1 1 40% !important; width: auto !important; min-width: 40% !important; }}
  .fr-hl .cbn {{ font-size: 32px !important; }}
}}</style>""")
        hc = st.columns(len(heads[:4]), gap="medium")
        for i, (c, (v, p, what, view)) in enumerate(zip(hc, heads[:4])):
            with c:
                body_ = (f"<div class='cb-rise fr-hl' style='animation-delay:{.1 + i * .07:.2f}s; padding:6px 0 12px; margin-top:{10 if VIEW else FIG_TOP - 8}px'>"
                         f"<div class='cbn' style='font-size:38px; font-weight:300; line-height:1; color:{ui.BLUE}'>{v}</div>"
                         f"<div style='font-size:16px; font-weight:600; margin-top:10px'>{p}</div>"
                         f"<div style='font-size:13px; color:{ui.MUTED}; margin-top:2px'>{what}</div>"
                         + (f"<div class='fr-hl-go' style='font-size:12px; color:{ui.MUTED}; margin-top:8px'>{'See everyone →' if VIEW else 'Tendencies →'}</div>" if view else "")
                         + "</div>")
                if view:
                    with st.container(key=f"frhl_{i}"):
                        ui.html(body_)
                        st.button(f"{what}: open it in Tendencies", key=f"fr_hl_go_{i}", on_click=_go_lb, args=(view,))
                else:
                    ui.html(body_)


if FILM:
    st.html(TV.css())                                  # on every tab, so the series list never shows for a moment without its styles


def how_it_works(how, top):
    """The reader at work on a real map: the clip, and the five things it shows under it."""
    inspired = f"Inspired by <a href='{INSPIRATION[0]}' target='_blank' style='color:{ui.BLUE}'>{INSPIRATION[1]}</a>."
    if not how:
        ui.html(f"<div style='margin-top:40px; font-size:13px; color:{ui.MUTED}; line-height:1.5'>{inspired}</div>")
        return
    ui.html(h2("How It Works", top=top) + intro("A real map, with what the VOD reader sees drawn on top.") + f"<div style='height:{FIG_TOP - 6}px'></div>")
    with st.container(key=f"cbvid_{abs(hash(how)) % 10 ** 8}"):
        st.video(how, autoplay=True, loop=True, muted=True)
    keys = [("Outlines", "Every number it reads. Amber: it wasn't sure, so it kept the last sure one."), ("Scoreboard", "Each team's K/D and mode stat, and what each player is doing."),
            ("Kill Feed", "Each line turned into who killed whom."), ("Radar", "Every player's spot, and their last 4 seconds."), ("Reader Log", "What it just counted: kills, trades, openers.")]
    ui.html(f"<style>.fr-hw {{ display:grid; grid-template-columns:repeat(5, minmax(0,1fr)); gap:14px 22px; margin-top:16px; }} .fr-hw b {{ display:block; font-size:14px; font-weight:600; }} .fr-hw span {{ display:block; font-size:13px; line-height:1.45; color:{ui.MUTED}; margin-top:3px; }}"
            " @media (max-width:900px) { .fr-hw { grid-template-columns:repeat(auto-fit, minmax(min(100%,150px),1fr)); } }</style>"
            f"<div class='fr-hw'>{''.join(f'<div><b>{a_}</b><span>{b_}</span></div>' for a_, b_ in keys)}</div><div style='margin-top:18px; font-size:13px; color:{ui.MUTED}; line-height:1.5'>{inspired}</div>")


def ticker(games: list) -> None:
    """The latest games along the top, newest first: a strip that moves by itself (motion.js), waits under a pointer or a finger, and can be dragged or
    swiped either way. Each game opens its breakdown. The games stand in it twice, so it goes round without a seam; the second set is out of reach of
    the keyboard and of screen readers, and is only there while the strip moves."""
    press = K.presser("lg", [m["id"] for m in games], open_map)
    out = ""
    names = [(m["label"] or "").split(" · Map")[0] for m in games]
    if kind == "tournament" and len({n.split(" · ")[0] for n in names}) == 1:          # one tournament: its name says nothing a card needs, the match does
        names = [n.split(" · ", 1)[-1] for n in names]
    for m, ser in zip(games, names):
        d0 = pd.Timestamp(m["date"]) if m["date"] else None
        side = lambda t: (f"<div class='s{' w' if m['winner'] == t else ''}'><i style='background:{TEAM_COL[t]}'></i><span data-sc>{m['team_' + t.lower()] or 'Team ' + t}</span><b class='cbn'>{m['score_' + t.lower()]}</b></div>")  # noqa: E731, B023
        out += (f"<a href='#' class='cbgo' draggable='false' {press(m['id'])} aria-label='Open {m['map']}, {ser}'><div class='p'>{ui.img_tag(m['map'], 'thumb')}</div><div class='x'><div class='d'><span>{ser}</span><span>{d0.strftime('%b') + ' ' + str(d0.day) if d0 is not None else ''}</span></div>"
                f"{side('A')}{side('B')}<div class='m'>{m['map']} · {SHORT[m['mode']]}{' · Short-Handed' if m.get('away_list') else ''}</div></div></a>")
    ui.html(f"""<style>.cbtk {{ overflow-x:auto; overflow-y:hidden; scrollbar-width:none; overscroll-behavior-x:contain; }} .cbtk::-webkit-scrollbar {{ display:none; }}
.cbtk.go {{ overflow:hidden; touch-action:pan-y pinch-zoom; -webkit-mask:linear-gradient(90deg, transparent, #000 26px, #000 calc(100% - 26px), transparent); mask:linear-gradient(90deg, transparent, #000 26px, #000 calc(100% - 26px), transparent); }}
.cbtk-s, .cbtk-c {{ display:flex; width:max-content; }} .cbtk.go .cbtk-s {{ will-change:transform; }} .cbtk:not(.go) .cbtk-c + .cbtk-c {{ display:none; }}
.cbtk a {{ box-sizing:border-box; flex:none; width:316px; margin-right:12px; display:grid; grid-template-columns:88px minmax(0,1fr); height:116px; border:1px solid {ui.RULE2}; background:{ui.GLASS2}; color:{ui.INK} !important; text-decoration:none !important;
  user-select:none; -webkit-user-select:none; -webkit-touch-callout:none; transition:background .15s, border-color .15s; }}
@media (hover:hover) {{ .cbtk a:hover {{ background:color-mix(in srgb, {ui.INK} 9%, transparent); border-color:{ui.INK}; }} .cbtk a:hover .p img {{ transform:scale(1.05); }} }} .cbtk a:focus-visible {{ outline:2px solid {ui.INK}; outline-offset:-2px; }}
.cbtk .p {{ overflow:hidden; border-right:1px solid {ui.RULE2}; }} .cbtk .p img {{ display:block; width:100% !important; height:100% !important; object-fit:cover; aspect-ratio:auto !important; transition:transform .5s; }}
.cbtk .x {{ min-width:0; padding:11px 13px 10px; display:flex; flex-direction:column; gap:5px; }} .cbtk .d {{ display:flex; justify-content:space-between; gap:8px; font-size:12px; line-height:1.2; color:{ui.MUTED}; white-space:nowrap; }} .cbtk .d span:first-child {{ overflow:hidden; text-overflow:ellipsis; }}
.cbtk .s {{ display:grid; grid-template-columns:8px minmax(0,1fr) auto; gap:8px; align-items:center; font-size:13px; line-height:1.35; }} .cbtk .s i {{ width:8px; height:8px; }} .cbtk .s span {{ overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }} .cbtk .s b {{ font-size:15px; font-weight:400; }} .cbtk .s.w span, .cbtk .s.w b {{ font-weight:600; }}
.cbtk .m {{ margin-top:auto; font-size:12px; line-height:1.2; color:{ui.MUTED}; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
@media (max-width:640px) {{ .cbtk.go {{ margin:0 -4px; }} .cbtk a {{ width:292px; margin-right:10px; grid-template-columns:72px minmax(0,1fr); height:112px; }} .cbtk .x {{ padding:11px 12px 10px; }} .cbtk.go {{ -webkit-mask-image:linear-gradient(90deg, transparent, #000 14px, #000 calc(100% - 14px), transparent); mask-image:linear-gradient(90deg, transparent, #000 14px, #000 calc(100% - 14px), transparent); }} }}</style>
<div class='cbtk' data-nocu role='region' aria-label='Latest games'><div class='cbtk-s'><div class='cbtk-c'>{out}</div><div class='cbtk-c' aria-hidden='true'>{out.replace("<a href", "<a tabindex='-1' href")}</div></div></div>""")


if tab == "overview":
    how = K.how_clip()
    ticker(ALL[:12])
    if how:
        how_it_works(how, 40)
    EMBED.more()                # the stats across games are in Visualizations → Advanced
    if not how:
        how_it_works(how, 56)

# ============================================================================ PLAYERS
elif tab == "players":
    if VIEW == "HEADLINES":
        headlines(ALL)
        raise embed.Done
    if ADV and not VIEW:
        ui.html("<div style='height:8px'></div>")
    mo, mp, ms, tm = figure_row(next(x[2] for x in K.FILM_VIEWS if x[1] == VIEW)) if VIEW else filter_row("fr")
    where = where_(mo, mp, ms)
    fg = F.fights(ms)
    P = fg["players"]
    order = sorted(P, key=lambda p: (-P[p].get("maps", 0), -P[p].get("k_off", 0) / max(P[p].get("d_off", 0), 1)))
    n = lambda p: int(P[p].get("maps", 0))  # noqa: E731
    small_all = K.all_small(n(p) for p in order)
    spc, pac, ffs = F.spacing(ms), F.pace(ms), F.first_fight(ms)
    avg_ = {p: P[p].get("avenged", 0) / P[p]["avenge_n"] if P[p].get("avenge_n") else None for p in order}        # teammates avenged
    tq = {p: ((P[p].get("traded", 0) / P[p]["deaths"]) if P[p].get("deaths") else None, avg_[p]) for p in order}
    opener = {"SND": "each round's first blood", "HP": "each player's first fight after a new hill comes up",
              "HJ": "each player's first fight after a fresh Spike"}.get(mo, "an SnD round's first blood, a player's first fight after a new hill, "
                                                                           "or after a fresh Spike")

    # ---- every view the Stat Explorer can show: each is one of the Tendencies tab's sections
    def per_map(rows, counts):
        """The rows with these stats as so many a map, so players with more maps don't lead for that alone (the table under the figure has the totals)."""
        return [(p, k, {c: ((x[0] / k, f1(x[0] / k)) if c in counts and x[0] is not None else x) for c, x in v.items()}) for p, k, v in rows]

    def stat_lines(title_, cols, rows, key, table, lows=(), plain=()):
        """A group's stats at once: every player on every stat with one of them followed (K.player_lines), and the same numbers as a table, folded away."""
        ui.html(h2(title_, right=from_maps(len(ms), small=small_all), top=28)
                + K.player_lines(cols, rows, key, tm, lows, plain, intro("Best to the right.") + "<div style='height:18px'></div>"))
        ui.html("<div style='height:10px'></div>")
        with st.expander("See It as a Table"):
            ui.html(table())

    def _v_mode():
        if mo == "SND":
            sn = F.snd(ms); S = sn["players"]
            cols = [("surv", "Survival %", "Rounds alive at the end"), ("ow", "Opening Win %", "First bloods won"), ("cl", "Clutch Wins", "Per map, against two or more"),
                    ("ct", "Last Alive", "Per map, as the last one up"), ("pl", "Plants", "Per map"), ("kt", "Avg Kill Time", "Into the round, later to the right")]
            rows = []
            for p in sorted(S, key=lambda p: -S[p].get("rounds", 0)):
                v = S[p]; okk, odd = P.get(p, {}).get("open_k", 0), P.get(p, {}).get("open_d", 0)
                plants_p = sum(int(F.off(m, p, "bombs_planted") or 0) for m in ms)
                nm_ = sum(1 for m in ms if p in m["team"])
                rows.append((p, nm_, {"surv": (v["survived"] / v["rounds"], pc(v["survived"] / v["rounds"])) if v.get("rounds") else (None, "—"),
                                      "ow": ((okk / (okk + odd)) if okk + odd else None, pc(okk / (okk + odd)) if okk + odd else "—"),
                                      "cl": (v.get("clutch_wins", 0), f"{int(v.get('clutch_wins', 0))}"), "ct": (v.get("clutch_tries", 0), f"{int(v.get('clutch_tries', 0))}"),
                                      "kt": (v.get("kill_time"), ui.mmss(v["kill_time"]) if v.get("kill_time") else "—"), "pl": (plants_p, str(plants_p))}))
            stat_lines("SnD Overview", cols, per_map(rows, ("cl", "ct", "pl")), f"gf-snd-{mp}", lambda: K.heat_table([(c, t) for c, t, _ in cols], rows, f"frsnd_{mp}", tm, plain=("kt",))
                       + foot("Avg Kill Time isn't shaded: early or late, a kill wins the round about as often."), plain=("kt",))
        elif mo == "HJ":
            hj = F.hijack(ms); H = hj["players"]
            st_note = "100%&nbsp;is reaching the enemy station; a carry that scored counts as 100%."
            rows, rows2 = [], []
            for p in sorted(H, key=lambda p: -H[p].get("carry_s", 0)):
                v = H[p]; nm_ = int(v.get("maps", 0)) or 1
                g = lambda k: v.get(k, 0)  # noqa: E731
                rows.append((p, nm_, {"cs": (g("carry_s") / nm_, ui.mmss(g("carry_s") / nm_)), "sc": (g("scored"), f"{int(g('scored'))} of {int(g('carries'))}"),
                                      "ad": (v.get("avg_deep"), pc(v.get("avg_deep"))),
                                      "sp": (v.get("speed"), f"<span data-sc>{100 * v['speed']:.0f}%/s</span>" if v.get("speed") is not None else "—"),
                                      "kc": (g("killed_carrying"), str(int(g("killed_carrying")))), "du": (g("dunks"), str(int(g("dunks")))),
                                      "ti": (g("thrown_in"), str(int(g("thrown_in"))))}))
                rows2.append((p, nm_, {"ck": (g("carrier_kills"), str(int(g("carrier_kills")))), "st": (v.get("stopped_at"), pc(v.get("stopped_at"))),
                                       "cl": (g("clears"), str(int(g("clears")))), "hc": (g("helped"), str(int(g("helped"))))}))
            cols = [("cs", "Carry Time", "With the Spike, per map"), ("sc", "Carries Scored", "Per map, dunked or thrown in"), ("ad", "Avg Push", "How far a carry gets"), ("sp", "Push Speed", "Of the way, each second"),
                    ("kc", "Killed Carrying", "Per map, fewest to the right"), ("du", "Dunks", "Per map"), ("ti", "Throw-Ins", "Per map"), ("ck", "Carrier Kills", "Per map"),
                    ("st", "Stopped At", "The carrier's push, least to the right"), ("cl", "Clears", "Per map, plants they cleared"), ("hc", "Helped Clear", "Per map, on the station for one")]
            both = {p: v for p, _, v in rows2}
            lines = per_map([(p, nm_, {**v, **both.get(p, {})}) for p, nm_, v in rows], ("sc", "kc", "du", "ti", "ck", "cl", "hc"))
            stat_lines("Hijack Overview", cols, lines, f"gf-hj-{mp}", lambda: K.heat_table([("cs", "Carry Time / Map"), ("sc", "Carries Scored"), ("ad", "Avg Push"), ("sp", "Push Speed"), ("kc", "Killed Carrying"),
                                                                                           ("du", "Dunks"), ("ti", "Throw-Ins")], rows, f"frhj_{mp}", tm, lows=("kc",), min_width=800)
                       + "<div style='height:22px'></div>" + K.heat_table([("ck", "Carrier Kills"), ("st", "Stopped At"), ("cl", "Clears"), ("hc", "Helped Clear")], rows2, f"frhj2_{mp}", tm, lows=("st",), min_width=560)
                       + foot("Avg Push: " + st_note), lows=("kc", "st"))
            dr = [(f"<span style='display:inline-flex; align-items:center'>{pname(p, tm)}</span>", H[p]["avg_deep"], H[p]["best_deep"],
                   f"{pc(H[p]['avg_deep'])} <span style='color:{ui.MUTED}'>· {pc(H[p]['best_deep'])}</span>", False,
                   ui.tip(p, f"Average push {pc(H[p]['avg_deep'])}", f"Best push {pc(H[p]['best_deep'])}",
                          f"{int(H[p].get('carries', 0))} carries, {int(H[p].get('scored', 0))} scored", align="l"))
                  for p in sorted(H, key=lambda p: -(H[p].get("avg_deep") or 0)) if H[p].get("avg_deep") is not None]
            if dr:
                ui.html(h2("Push Depth", right=from_maps(len(ms))) + intro(
                    st_note)
                    + f"<div style='margin-top:{FIG_TOP - 6}px'>" + K.dumbbell(dr, 0, 1, ["0%", "50%", "Enemy Station"],
                                                                                 [(K.open_dot(), "Average push"), (ui.swatch(ui.BLUE, 10, 10, True), "Best push")],
                                                                                 name_w=110, right_w=96) + "</div>")
            th_rows = []
            for p in sorted(H, key=lambda p: -H[p].get("throws", 0)):
                v = H[p]
                if not v.get("throws"):
                    continue
                tt = v["throws"]
                th_rows.append((p, int(v.get("maps", 0)) or 1, {
                    "n": (tt, str(int(tt))), "mate": (v.get("throw_teammate", 0) / tt, pc(v.get("throw_teammate", 0) / tt)),
                    "self": (v.get("throw_self", 0) / tt, pc(v.get("throw_self", 0) / tt)), "enemy": (v.get("throw_enemy", 0) / tt, pc(v.get("throw_enemy", 0) / tt)),
                    "loose": (v.get("throw_loose", 0) / tt, pc(v.get("throw_loose", 0) / tt)),
                    "scored": (v.get("throw_in", 0) / tt, pc(v.get("throw_in", 0) / tt)),
                    "gain": (v.get("throw_gain"), (f"{100 * v['throw_gain']:+.0f}%" if v.get("throw_gain") is not None else "—")),
                    "in": (v.get("thrown_in", 0), str(int(v.get("thrown_in", 0))))}))
            if th_rows:
                ui.html(h2("Throwing the Spike", right=from_maps(len(ms))) + intro(
                    "To a Teammate: a teammate had it next, caught or picked up off the floor.",
                    "Left Loose: nobody had it within 8 seconds.",
                    "Gain: how much further along the track the next pick-up was.",
                    "Throw-Ins: throws that scored.")
                    + K.heat_table([("n", "Throws"), ("mate", "To a Teammate"), ("self", "Picked Up Again"), ("enemy", "To the Enemy"), ("loose", "Left Loose"),
                                    ("scored", "Scored"), ("gain", "Gain"), ("in", "Throw-Ins")], th_rows, f"frthrow_{mp}", tm, lows=("enemy", "loose"),
                                   min_width=940))

    def _v_gunfights():
        cols = [("kd", "K/D", "Kills per death"), ("open", "Opening Win %", {"SND": "First bloods won", "HP": "First fight on a new hill", "HJ": "First fight after a new Spike"}.get(mo, "First fights won")),
                ("okm", "Opening Kills", "Per map"), ("traded", "Deaths Traded", "Avenged within 5 seconds"), ("tk", "Teammates Traded", "Avenging a teammate"),
                ("multi", "Multi-Kills", "Per map, 2+ in 4 seconds")] + ([("life", "Avg Life", "Spawn to death")] if mo != "SND" else [])
        rows = []
        for p in order:
            v = P[p]; k, d = v.get("k_off", 0), v.get("d_off", 0)
            ok, od = v.get("open_k", 0), v.get("open_d", 0)
            mkn = v.get("doubles", 0) + v.get("triples", 0) + v.get("quads", 0)
            vals = {"kd": (k / max(d, 1), f"{k / max(d, 1):.2f}"), "open": ((ok / (ok + od)) if ok + od else None, pc(ok / (ok + od)) if ok + od else "—"),
                    "okm": (ok / n(p), f1(ok / n(p))), "traded": ((v.get("traded", 0) / v["deaths"]) if v.get("deaths") else None,
                                                                 pc(v.get("traded", 0) / v["deaths"]) if v.get("deaths") else "—"),
                    "tk": (avg_[p], pc(avg_[p]) if avg_[p] is not None else "—"), "multi": (mkn / n(p), f2(mkn / n(p)))}
            if v.get("life") is not None:
                vals["life"] = (v["life"], ui.mmss(v["life"]))
            rows.append((p, n(p), vals))
        stat_lines("Gunfights", cols, rows, f"gf-{mo}", lambda: K.heat_table([(c, {"okm": "Opening Kills / Map", "multi": "Multi-Kills / Map"}.get(c, t)) for c, t, _ in cols], rows, f"frgun_{mo}_{mp}", tm, min_width=820)
                   + foot("Shaded by rank: " + ui.better() + ".", f"An opening duel is {opener}."))

    def _v_opening():
        odl = [(p, P[p].get("open_k", 0) / (P[p].get("open_k", 0) + P[p].get("open_d", 0)), n(p)) for p in order
               if P[p].get("open_k", 0) + P[p].get("open_d", 0) >= 1]
        if True:
            ui.html(h2("Opening Duels", right=from_maps(len(ms), small=K.all_small(x[2] for x in odl))) + K.read(R.first_fights(ms) if mo == "SND" else []) + intro(
                f"Share of their opening duels won: {opener}.", "Under each name: how many they were in.")
                + K.leaders(sorted(odl, key=lambda r: -r[1]), pc, tm,
                            subs={p: plural(int(P[p].get("open_k", 0) + P[p].get("open_d", 0)), "duel") for p in order},
                            more={p: f"{int(P[p].get('open_k', 0))} opening kills · {int(P[p].get('open_d', 0))} opening deaths" for p in order}))

    def _v_trading():
        d_ = pd.DataFrame({p: {"x": tq[p][0] * 100 if tq[p][0] is not None else np.nan, "y": tq[p][1] * 100 if tq[p][1] is not None else np.nan, "n": n(p)} for p in order}).T.astype(float).dropna()
        if len(d_) >= 2:
            xs_pad = max((d_.x.max() - d_.x.min()) * .12, 8); ys_pad = max((d_.y.max() - d_.y.min()) * .16, 6)
            x0, x1 = d_.x.min() - xs_pad, d_.x.max() + xs_pad; y0, y1 = d_.y.min() - ys_pad, d_.y.max() + ys_pad
            mx, my = d_.x.mean(), d_.y.mean()
            px_, py_ = d_.x.copy(), d_.y.copy()                       # nudge dots that would sit on top of each other apart
            idx_ = list(d_.index)
            for i in range(len(idx_)):
                for j in range(i + 1, len(idx_)):
                    a_, b_ = idx_[i], idx_[j]
                    dx = (px_[a_] - px_[b_]) / (x1 - x0); dy = (py_[a_] - py_[b_]) / (y1 - y0)
                    if (dx * dx + dy * dy) ** .5 < 0.07:
                        sh = (x1 - x0) * 0.035
                        px_[a_] -= sh; px_[b_] += sh
            BEST, WORST = ui.mix(ui.BG, ui.BLUE, 0.55), ui.ramp(0)
            MIDQ, MIDW = ui.mix(ui.BG, ui.STEEL, 0.6), ui.ramp(0.2)
            fig = go.Figure()
            for (a, b, c, dd), colr in (((x0, mx, my, y1), MIDQ), ((mx, x1, my, y1), BEST), ((x0, mx, y0, my), WORST), ((mx, x1, y0, my), MIDW)):
                fig.add_shape(type="rect", x0=a, x1=b, y0=c, y1=dd, fillcolor=colr, line_width=0, layer="below")
            fig.add_shape(type="line", x0=mx, x1=mx, y0=y0, y1=y1, line=dict(color=ui.INK, width=1, dash="dash"))
            fig.add_shape(type="line", x0=x0, x1=x1, y0=my, y1=my, line=dict(color=ui.INK, width=1, dash="dash"))
            nn = d_.n; sz = 24 + (nn - nn.min()) / max(nn.max() - nn.min(), 1) * 12
            dot_col = [TEAM_COL.get(tm.get(p), ui.INK) for p in d_.index]
            fig.add_scatter(x=px_, y=py_, mode="markers+text", text=[p[:2].upper() for p in d_.index], textfont=dict(color=[ui.on(c) for c in dot_col], size=10),
                            marker=dict(size=sz, color=dot_col, line=dict(color=ui.BG, width=2)),
                            hovertext=[f"<b>{p} · {ui.one(str(int(d_.loc[p, 'n'])) + ' maps')}</b><br>Deaths traded: {d_.loc[p, 'x']:.0f}%<br>"
                                       f"Teammates traded: {d_.loc[p, 'y']:.0f}% of those who died near them" for p in d_.index], hoverinfo="text")
            ui.plotly_layout(fig, height=400)
            fig.update_xaxes(range=[x0, x1], title=dict(text="Their Deaths Traded by a Teammate →", font=dict(size=12, color=ui.MUTED)),
                             showgrid=False, showticklabels=False, ticks="")
            fig.update_yaxes(range=[y0, y1], title=dict(text="Teammates They Trade →", font=dict(size=12, color=ui.MUTED)),
                             showgrid=False, showticklabels=False, ticks="")
            ui.html(h2("Trading", right=from_maps(len(ms), small=small_all)) + intro("Across: how often a teammate trades their death.",
                                                                                     "Up: how often they trade a teammate who dies near them.")
                    + ui.corners([(MIDQ, "Trades teammates, but dies alone"), (BEST, "Plays with the team"),
                                  (WORST, "Rarely trades either way"), (MIDW, "Gets traded, rarely trades")]))
            plot(fig, K.QUAD_BOX)
            ui.html(foot("Dots are player initials, sized by VOD maps. Dashed lines are the average."))

    def _v_backup():
        al_rows = [(p, 1 - spc[p]["alone"] / spc[p]["deaths"], n(p)) for p in order if spc.get(p, {}).get("deaths", 0) >= 3]
        if al_rows:
            ui.html(h2("Fighting With Backup", right=from_maps(len(ms), small=K.all_small(x[2] for x in al_rows)))
                    + intro("How often a teammate was close enough to trade when they died.",
                                                                          f"Close: within {F.BACKUP:.0f} seconds of sprinting. Further than that, a death gets traded half as often.")
                    + K.leaders(sorted(al_rows, key=lambda r: -r[1]), pc, tm,
                                subs={p: plural(spc[p]["deaths"], "death") for p in order if p in spc},
                                more={p: f"{spc[p]['deaths'] - spc[p]['alone']} of {spc[p]['deaths']} deaths with a teammate close" for p in order if p in spc}))

    def _v_range():
        if fg["cuts"]:
            rr, fr_n = [], {}
            for p in sorted(order, key=K.share_order(lambda p: [P[p].get(k, 0) for k in ("close", "mid", "long")])):
                c, m_, l_ = (P[p].get(k, 0) for k in ("close", "mid", "long")); t_ = c + m_ + l_
                if t_ < 5:
                    continue
                tp = ui.tip(p, f"Close: {int(c)} kills ({round(100 * c / t_)}%)", f"Mid: {int(m_)} kills ({round(100 * m_ / t_)}%)",
                            f"Long: {int(l_)} kills ({round(100 * l_ / t_)}%)", f"{int(t_)} kills", align="l")
                rr.append((p, [c / t_, m_ / t_, l_ / t_], "", tp, n(p)))
                fr_n[p] = [f"{int(v)} ({round(100 * v / t_)}%)" if v else "" for v in (c, m_, l_)]
            ui.html(h2("Fight Range", right=from_maps(len(ms), small=K.all_small(x[4] for x in rr)))
                    + intro("Close, Mid and Long each hold a third of everyone's kills.")
                    + K.stack_rows(rr, ["Close", "Mid", "Long"], tm, name_w=130, counts=fr_n, full=True))
            wr = []
            for p, *_ in rr:
                kd_ = {k: (P[p].get(k, 0), P[p].get(k + "_d", 0)) for k in ("close", "mid", "long")}
                wr.append((p, n(p), {k: (a / max(b, 1), f"{a / max(b, 1):.2f} <span style='opacity:.72; font-size:12px'>{int(a)}–{int(b)}</span>") if a + b >= 5 else (None, "—") for k, (a, b) in kd_.items()}))
            ui.html(sub("Who Wins at Each Range", 34)
                    + K.heat_table([("close", "Close"), ("mid", "Mid"), ("long", "Long")], wr, f"frrng_{mo}_{mp}", tm, min_width=460))

    def _v_multi():
        mkl = [(p, (P[p].get("doubles", 0) + P[p].get("triples", 0) + P[p].get("quads", 0)) / n(p), n(p)) for p in order]
        ui.html(h2("Multi-Kills", right=from_maps(len(ms), small=small_all)) + intro("Two or more kills within 4 seconds, per map.")
                + K.leaders(sorted(mkl, key=lambda r: -r[1]), f2, tm, more={p: f"{int(P[p].get('doubles', 0))} doubles · {int(P[p].get('triples', 0))} triples · "
                                                                          f"{int(P[p].get('quads', 0))} quads or more" for p in order}))

    def _v_weapons():
        weapon_section(ms, order, tm, key=f"frw_{mo}_{mp}")

    def _v_pace():
        gaps_ = [spc[p]["gap"] for p in order if spc.get(p, {}).get("gap")]
        gavg = sum(gaps_) / len(gaps_) if gaps_ else 1
        hp_only = mo == "HP"                                 # Hardpoint: pace off the hill too, so holding a hill isn't 'slow'
        prow = []
        for p in order:
            a_ = pac.get(p); f_ = med(ffs.get(p))
            vals = {"pace": (a_["pace"], f"{a_['pace']:.2f}") if a_ else (None, "—"),
                    "off": (a_["off"], f"{a_['off']:.2f}") if a_ and a_.get("off") is not None else (None, "—"),
                    "ff": (f_, secs(f_)), "gap": (spc[p]["gap"] / gavg, f"{spc[p]['gap'] / gavg:.2f}") if spc.get(p, {}).get("gap") else (None, "—")}
            prow.append((p, n(p), vals))
        cols_ = [("pace", "Pace")] + ([("off", "Off the Hill")] if hp_only else []) + [("ff", "Into a Fight"), ("gap", "Spacing")]
        ui.html(h2("Pace and Aggression", right=from_maps(len(ms))) + K.defs(
            ("Pace", "ground covered a second (1.00 = map average)"),
            *((("Off the Hill", "the same, only while off the hill that's up"),) if hp_only else ()),
            ("Into a Fight", "seconds from spawning to their first fight"), ("Spacing", "gap to the nearest teammate (1.00 = average)"))
            + K.heat_table(cols_, prow, f"frpace_{mo}_{mp}", tm, lows=("ff",), min_width=560, plain=("gap",),
                           tips={"pace": "Ground covered per second alive, stops included, against everyone on the same map: 1.00 is that map's average, "
                                         "1.10 covers 10% more. Fast rotations and long sprints push it up; holding angles pulls it down.",
                                 "off": "Their pace only while away from the hill that's up (rotating, flanking, spawning back in), against everyone's "
                                        "average off the hill. An anchor who holds the hill can be slow overall and quick here.",
                                 "ff": "Typical seconds from spawning (or a round starting) to their first kill or death. Lower is quicker into the action.",
                                 "gap": "Their average gap to the nearest teammate, against these players' average (1.00). Higher plays further apart."})
            + foot("Spacing isn't shaded: it's a style, not better or worse."))

    def _v_mix():
        """How they spend their time alive: one bar a player, every part named with its share."""
        mix_cols = K.seq(3)                                  # holding → walking → sprinting, light → dark
        mrows = sorted((p for p in order if pac.get(p)), key=lambda p: -pac[p]["sprint"])
        if mrows:
            names_ = ("Holding", "Walking", "Sprinting")
            bars = ""
            for i, p in enumerate(mrows):
                a_ = pac[p]
                segs = "".join(f"<i class='fr-mx cb-gx' style='width:{100 * a_[k]:.1f}%; background:{c}; color:{ui.on(c)}; animation-delay:{.1 + i * .05:.2f}s'>"
                               f"<b class='l'>{lab} {round(100 * a_[k])}%</b><b class='s'>{round(100 * a_[k])}%</b></i>"
                               for k, c, lab in zip(("hold", "walk", "sprint"), mix_cols, names_))
                tp = ui.tip(p, *(f"{lab}: {pc(a_[k])}" for k, lab in zip(("hold", "walk", "sprint"), names_)), align="l", below=i < 2)
                bars += (f"<div class='cb-tap cb-sr' tabindex='0' style='display:grid; grid-template-columns:minmax(0,110px) minmax(0,1fr); align-items:center; gap:14px; padding:6px 0'>"
                         f"<span class='n' style='font-size:14px; font-weight:600'>{p}</span><div class='b' style='display:flex; gap:2px; height:28px'>{segs}</div>{tp}</div>")
            ui.html(h2("Movement Mix", right=from_maps(len(ms)), top=28)
                    + K.defs(("Holding", "standing still"), ("Walking", "on the move below a sprint"), ("Sprinting", "near the map's top running speed"))
                    + f"<div style='margin-top:{FIG_TOP - 6}px'>{bars}</div>"
                    + ui.legend([(ui.swatch(c, 14, 12), lab) for c, lab in zip(mix_cols, names_)])
                    + ("<style>.fr-mx { container-type: inline-size; display: flex; align-items: center; justify-content: center; font-style: normal; overflow: hidden; }"
                       " .fr-mx b { display: none; font-size: 12px; font-weight: 600; font-variant-numeric: tabular-nums; white-space: nowrap; }"
                       " @container (min-width: 30px) { .fr-mx b.s { display: inline; } }"
                       " @container (min-width: 104px) { .fr-mx b.s { display: none; } .fr-mx b.l { display: inline; } }</style>")
                    + K.SR_CSS)
        else:
            ui.html(h2("Movement Mix", right=from_maps(len(ms)), top=28) + ui.empty_box("Nothing Here Yet", "No one has enough time on the minimap with these filters. Pick another mode or map."))

    def _v_lives():
        watch_the_difference(ms, pac, mo, mp)

    def _v_phase():
        hpm = [m for m in ms if m["mode"] == "HP"]
        hp_ = F.hill_phases(hpm) if hpm else {}
        if hp_:
            rr, cn = [], {}
            for p in sorted(hp_, key=lambda p: (-sum(hp_[p][ph] for ph in F.PHASES), p)):          # (the most hill time first, as the numbers on the right go)
                v_ = hp_[p]; tot = sum(v_[ph] for ph in F.PHASES) or 1
                tp = ui.tip(p, *(f"{ph}: {ui.mmss(v_[ph])} per map ({round(100 * v_[ph] / tot)}%)" for ph in F.PHASES), plural(v_["n"], "VOD map"), align="l")
                rr.append((p, [v_[ph] for ph in F.PHASES], ui.mmss(tot), tp, v_["n"]))
                cn[p] = [f"{ui.mmss(v_[ph])} ({round(100 * v_[ph] / tot)}%)" for ph in F.PHASES]
            ui.html(h2("Hill Time by Phase", right=from_maps(len(hpm), small=K.all_small(x[4] for x in rr))) + intro(
                "The first, middle and last third of a map: the average, and the share of theirs.",
                "Right: their total hill time per map.")
                + K.stack_rows(rr, list(F.PHASES), tm, name_w=150, counts=cn, right_w=56, full=True, keep_right=True))

    def _v_newhill():
        reset_board(ms, tm, "HP", "New Hill Duels",
                    (f"The rotation fights: every kill near a new hill, from {F.ROT_BEFORE:.0f} seconds before it comes up to {F.ROT_AFTER:.0f} seconds after.",
                     "Near: the killer or the player killed inside the hill's dashed ring on the map."), f"frd_hp_{mp}")

    def _v_reset():
        reset_board(ms, tm, "HJ", "Spike Reset Duels",
                    ("Each player's first fight after every fresh Spike: the start of each half, after a plant, and when it resets untouched.",),
                    f"frd_hj_{mp}")

    def _v_kd():
        rows_ = [(p, P[p].get("k_off", 0) / max(P[p].get("d_off", 0), 1), n(p)) for p in order]
        ui.html(h2("K/D", right=from_maps(len(ms), small=small_all), top=28) + K.defs(("K/D", "their kills divided by their deaths, from the saved scoreboard"))
                + K.leaders(sorted(rows_, key=lambda r: -r[1]), f2, tm, subs={p: f"{int(P[p].get('k_off', 0))}–{int(P[p].get('d_off', 0))}" for p in order},
                            more={p: f"{int(P[p].get('k_off', 0))} kills · {int(P[p].get('d_off', 0))} deaths" for p in order}))

    def _v_traded():
        rows_ = [(p, P[p].get("traded", 0) / P[p]["deaths"], n(p)) for p in order if P[p].get("deaths")]
        ui.html(h2("Deaths Traded", right=from_maps(len(ms), small=small_all), top=28) + K.defs(("Deaths Traded", "when they die, how often a teammate kills the killer within 5 seconds"))
                + K.leaders(sorted(rows_, key=lambda r: -r[1]), pc, tm, subs={p: plural(int(P[p]["deaths"]), "death") for p in order if P[p].get("deaths")},
                            more={p: f"{int(P[p].get('traded', 0))} of {int(P[p]['deaths'])} deaths traded" for p in order if P[p].get("deaths")}))

    def _v_avenged():
        rows_ = [(p, avg_[p], n(p)) for p in order if avg_[p] is not None]
        ui.html(h2("Teammates Traded", right=from_maps(len(ms), small=small_all), top=28)
                + K.defs(("Teammates Traded", "when a teammate dies near them, how often they kill the killer within 5 seconds"),
                         ("Near Them", f"within {F.BACKUP:.0f} seconds' sprint"))
                + K.leaders(sorted(rows_, key=lambda r: -r[1]), pc, tm, subs={p: plural(int(P[p]["avenge_n"]), "chance") for p, *_ in rows_},
                            more={p: f"Traded {int(P[p].get('avenged', 0))} of {int(P[p]['avenge_n'])} teammates · {int(P[p].get('trade_kills', 0))} trade kills in all" for p, *_ in rows_}))

    def _v_rotation():
        """Every new hill, and where its fight found each player: on it, killed for it, or somewhere else."""
        hpm = [m for m in ms if m["mode"] == "HP"]
        by = {}
        for r in F.rotation_states(hpm):
            by.setdefault(r["player"], []).append(r)
        lab = {"there": "Already There", "ontime": "On Time", "killed": "Killed First", "late": "Late"}
        on_ = {p: sum(r["state"] in ("there", "ontime") for r in v) / len(v) for p, v in by.items()}
        runs = {p: [r["run"] for r in v if r["run"] is not None] for p, v in by.items()}; run_ = {p: med(v) for p, v in runs.items()}
        rr, cn = [], {}
        for p in sorted(by, key=lambda p: (-on_[p], -len(by[p]))):
            v_ = by[p]; c_ = [sum(r["state"] == s for r in v_) for s in F.STATES]; t_ = len(v_)
            tp = ui.tip(f"{p} · {plural(t_, 'rotation')}", *(f"{lab[s]}: {k} ({round(100 * k / t_)}%)" for s, k in zip(F.STATES, c_)),
                        f"Their run, when they weren't there already: {run_[p]:.0f}s typically" if run_[p] is not None else "", align="l", below=len(rr) < 2)
            rr.append((p, c_, f"<b style='font-weight:600'>{pc(on_[p])}</b>", tp, sum(1 for m in hpm if p in m["team"])))
            cn[p] = [f"{k} ({round(100 * k / t_)}%)" if k else "" for k in c_]
        ui.html(h2("Rotations", right=from_maps(len(hpm)), top=28) + K.read(R.rotation(F.numbers_on_hill(hpm))) + K.defs(
            ("Already There", "on the hill as it came up"), ("On Time", f"on it within {F.ROT_AFTER:.0f} seconds"),
            ("Killed First", "died before they could get there"), ("Late", f"alive, but not on it after {F.ROT_AFTER:.0f} seconds"),
            lead=f"The percentage: there within {F.ROT_AFTER:.0f} seconds.")
            + K.stack_rows(rr, [lab[s] for s in F.STATES], tm, right_w=48, counts=cn, full=True, keep_right=True, cols=[ui.ramp(t) for t in (1, .74, .46, .22)]))
        rows_ = [(p, run_[p], sum(1 for m in hpm if p in m["team"])) for p in by if len(runs[p]) >= 2]
        if rows_:
            ui.html(sub("The Run", 38) + intro("How long they typically take to get there, when they aren't there already and nobody stops them.")
                    + K.leaders(sorted(rows_, key=lambda r: r[1]), lambda v: f"{v:.1f}s", tm, low=True, subs={p: plural(len(runs[p]), "run") for p, *_ in rows_},
                                more={p: f"Quickest {min(runs[p]):.1f}s · slowest {max(runs[p]):.1f}s" for p, *_ in rows_}))

    def _v_spawns():
        """Who moves the other team's spawns, and who keeps enemies out of their own."""
        T_ = spawn_play(tuple(m["id"] for m in ms), VODS, ms)
        hp_ = any(m["mode"] == "HP" for m in ms)
        rows_ = []
        for p in order:
            t_ = T_.get(p)
            if not t_ or not t_["maps"]:
                continue
            k_ = t_["maps"]
            rows_.append((p, k_, {"n": (t_["n"] / k_, f"{t_['n'] / k_:.1f}"), "flips": (t_["flips"] / k_, f"{t_['flips'] / k_:.1f}"), "good": (t_["good"], str(t_["good"])), "bad": (t_["bad"], str(t_["bad"])),
                                  "stops": (t_["stops"] / k_, f"{t_['stops'] / k_:.1f}"), "back": (t_["back"] / k_, ui.mmss(t_["back"] / k_))}))
        rows_.sort(key=lambda r: -r[2]["n"][0])
        near_, clear_ = T_.get("near", [0, 0]), T_.get("clear", [0, 0])
        lead_ = [f"With an enemy within {F.SHUT_SEC:.0f} seconds of it, a spawn holds <b>{pc(near_[0] / near_[1])}</b> of the time; with nobody that close, <b>{pc(clear_[0] / clear_[1])}</b>."] if near_[1] >= 20 and clear_[1] >= 20 else []
        ui.html(h2("Spawns", right=from_maps(sum(m["mode"] in ("HP", "HJ") for m in ms)), top=28) + K.read(lead_) + intro(
            "Moved: spawns they made a team leave, by pushing up, a kill, or leaving one open.",
            "Flips: those that went to the other side of the map.",
            "Good, Backfired: in Hardpoint, whether that sent the other team further from the hill or handed them a better spawn." if hp_ else "",
            "Pushes Stopped: enemies killed right by their own team's spawn.",
            "Stayed Back: time as the one teammate staying near the spawn.")
            + K.heat_table([("n", "Moved / Map"), ("flips", "Flips / Map")] + ([("good", "Good"), ("bad", "Backfired")] if hp_ else []) + [("stops", "Pushes Stopped / Map"), ("back", "Stayed Back / Map")], rows_, "fr_spawnplay", tm, lows=("bad",), min_width=620)
            + foot(f"Each map's own Spawns view ({MAPS_AT}) plays each one back."))

    # ---- the Stat Explorer: a group, then a stat in it, then that one view at full width
    hp_on, hj_on = mo in (None, "HP"), mo in (None, "HJ")
    views = []
    if mo == "SND":
        views.append(("SnD Overview", "SnD Overview", _v_mode))
    if mo == "HJ":
        views.append(("Hijack Overview", "Hijack Overview", _v_mode))
    views += [("Gunfights", "All Gunfight Stats", _v_gunfights), ("Gunfights", "K/D", _v_kd)]
    if mo != "HJ":
        views.append(("Gunfights", "Opening Duels", _v_opening))
    views += [("Gunfights", "Deaths Traded", _v_traded), ("Gunfights", "Teammates Traded", _v_avenged), ("Gunfights", "Trading", _v_trading), ("Gunfights", "Fighting With Backup", _v_backup),
              ("Gunfights", "Fight Range", _v_range), ("Gunfights", "Multi-Kills", _v_multi)]
    if hp_on:
        views += [("Objective", "New Hill Duels", _v_newhill), ("Objective", "Rotations", _v_rotation), ("Objective", "Hill Time by Phase", _v_phase)]
    if hj_on:
        views.append(("Objective", "Spike Reset Duels", _v_reset))
    if hp_on or hj_on:
        views.append(("Objective", "Spawns", _v_spawns))
    views += [("Movement", "Pace and Aggression", _v_pace), ("Movement", "Movement Mix", _v_mix), ("Movement", "Watch the Difference", _v_lives), ("Weapons", "Weapons and Headshots", _v_weapons)]
    if VIEW:                            # one figure, asked for by the page around this one
        (_v_mode if VIEW in ("SnD Overview", "Hijack Overview") else next(fn for g, lab, fn in views if lab == VIEW))()
        raise embed.Done
    ui.html("<div style='height:22px'></div>")

    @K.part
    def stat_views():
        item, body_ = K.explorer(f"fr_lbx_{mo}", [(g, lab) for g, lab, _ in views], title="Stat Explorer", accordion=True, sections=True)
        with body_:
            next(fn for g, lab, fn in views if lab == item)()
        K.explored()

# ============================================================================ SCOUT
elif tab == "scout":
    # a scouting profile: pick the player, then (if you like) narrow to one mode and one map, all on one level row
    tmx = {}
    for m in ALL:
        for p, t in m["team"].items():
            tmx.setdefault(p, t)
    everyone = sorted(tmx, key=lambda p: (-sum(1 for m in ALL if p in m["team"]), p))
    page.keep_to("fr_scout", everyone)
    mopts = (["ALL"] if len(modes) > 1 else []) + modes
    page.keep_to("frs_mode", mopts)
    ui.html("<div style='height:8px'></div>")
    c1, c2, c3 = st.columns([1.3, 1, 1], vertical_alignment="center")
    with c1:
        who = st.selectbox("Player", everyone, key="fr_scout", label_visibility="collapsed")
    with c2:
        mo = st.selectbox("Mode", mopts, key="frs_mode", label_visibility="collapsed",
                          format_func=lambda o: "All Modes" if o == "ALL" else SHORT[o])
    mo = None if mo == "ALL" else mo
    mine_all = [m for m in ALL if who in m["team"] and (mo is None or m["mode"] == mo)]
    with c3:
        mnames = sorted({m["map"] for m in mine_all}, key=lambda x: (-sum(1 for m in mine_all if m["map"] == x), x))
        page.keep_to(f"frs_map_{mo}", ["ALL"] + mnames)
        mp = st.selectbox("Map", ["ALL"] + mnames, key=f"frs_map_{mo}", label_visibility="collapsed",
                          format_func=lambda o: "All Maps" if o == "ALL" else o)
    mp = None if mp == "ALL" else mp
    ms = [m for m in ALL if (mo is None or m["mode"] == mo) and (mp is None or m["map"] == mp)]
    tm = {}
    ui.screen("frs_who", f"{who}|{mo}")
    where = where_(mo, mp, ms)
    fg = F.fights(ms); P = fg["players"]
    order = sorted(P)
    if who not in P:
        ui.html(ui.empty_box("Nothing Here Yet", f"{who} has no VOD'd maps with these filters. Pick another mode or map."))
        page.stop()
    n = lambda p: int(P[p].get("maps", 0))  # noqa: E731
    spc, pac, ffs = F.spacing(ms), F.pace(ms), F.first_fight(ms)
    # ---- the scouting portfolio: who they are, how they play (the shape in the middle), and their numbers around it
    mine_ = [m for m in ms if who in m["team"]]
    per_mode = " · ".join(f"{SHORT[k]} {c}" for k in ("HP", "SND", "HJ") if (c := sum(1 for m in mine_ if m["mode"] == k)))
    won_n = sum(1 for m in mine_ if m["winner"] == m["team"][who])
    wme_ = F.weapons(mine_).get(who) or {}
    v = P[who]
    mine = [m for m in ms if who in m["team"]]
    kd = {p: P[p].get("k_off", 0) / max(P[p].get("d_off", 0), 1) for p in order}
    ow = {p: (P[p].get("open_k", 0) / (P[p].get("open_k", 0) + P[p].get("open_d", 0))) if P[p].get("open_k", 0) + P[p].get("open_d", 0) else None for p in order}
    trd = {p: (P[p].get("traded", 0) / P[p]["deaths"]) if P[p].get("deaths") else None for p in order}
    tkr = {p: (P[p].get("avenged", 0) / P[p]["avenge_n"]) if P[p].get("avenge_n") else None for p in order}
    pce = {p: (pac.get(p) or {}).get("pace") for p in order}
    bk = {p: (1 - spc[p]["alone"] / spc[p]["deaths"]) if spc.get(p, {}).get("deaths") else None for p in order}
    fmed = {p: med(ffs.get(p)) for p in order}
    mkr = {p: (P[p].get("doubles", 0) + P[p].get("triples", 0) + P[p].get("quads", 0)) / max(n(p), 1) for p in order}

    def rank_n(vals, low=False):
        vv = {p: x for p, x in vals.items() if x is not None}
        if who not in vv or len(vv) < 2:
            return None, len(vv)
        return 1 + sum(1 for x in vv.values() if (x < vv[who] if low else x > vv[who])), len(vv)

    tiles = [("K/D", f"{kd[who]:.2f}", kd, False, f"{int(v.get('k_off', 0))} kills · {int(v.get('d_off', 0))} deaths (saved scoreboard)"),
             ("Opening Win %", pc(ow[who]) if ow[who] is not None else "—", ow, False,
              f"Won {int(v.get('open_k', 0))} of {int(v.get('open_k', 0) + v.get('open_d', 0))} opening duels"),
             ("Deaths Traded", pc(trd[who]) if trd[who] is not None else "—", trd, False, "A teammate killed their killer within 5 seconds"),
             ("Teammates Traded", pc(tkr[who]) if tkr[who] is not None else "—", tkr, False, "When a teammate dies near them, how often they kill the killer within 5 seconds"),
             ("Pace", f"{pce[who]:.2f}" if pce[who] else "—", pce, False, "Ground covered a second (1.00 = map average)"),
             ("Into a Fight", secs(fmed[who]) if fmed.get(who) is not None else "—", fmed, True, "Seconds from spawning to their first fight"),
             ("Multi-Kills / Map", f2(mkr[who]), mkr, False, "Two or more kills within 4 seconds"),
             ("Fighting With Backup", pc(bk[who]) if bk.get(who) is not None else "—", bk, False, "Deaths with a teammate close enough to help")]

    def tile(i, lab, val, vals, low, tip_):
        r, nn = rank_n(vals, low)
        frac = (nn - r) / max(nn - 1, 1) if r else 0
        rk = rank_of(vals, who, low)
        return (f"<div class='cb-tap fr-pt cb-rise' tabindex='0' style='animation-delay:{.15 + i * .06:.2f}s'>"
                f"<div class='fr-pt-v cbn'>{val}</div><div class='fr-pt-l'>{lab}</div>"
                f"<div class='fr-pt-r'><div class='fr-pt-b'><i class='cb-gx' style='width:{max(frac * 100, 3):.0f}%; animation-delay:{.3 + i * .06:.2f}s'></i></div>"
                f"<span>{rk}</span></div>{ui.tip(f'{who} · {lab}', tip_, rk, align='l', below=True)}</div>")

    # how they play, in a word (or three): from the shape, sharpened by the headline numbers
    fp = F.fingerprint(ms)
    role = fp["role"].get(who, "Flex")
    kd_r, _ = rank_n(kd); ow_r, _ = rank_n(ow); tk_r, _ = rank_n(tkr); tr_r, _ = rank_n(trd)
    TITLES = {"Entry": ("The Door Kicker", "First through the door, and usually the one still standing after the opening fight."),
              "Hill Anchor": ("The Landlord", "Owns the hill, collects the rent, and isn't moving out."),
              "Rotator": ("The Fast Lane", "Already at the next hill while everyone else is still on their way there."),
              "Support": ("The Bodyguard", "Never far from a teammate, and makes whoever touches one pay for it."),
              "Flex": ("The Swiss Army Knife", "No one corner of the chart: a bit of everything, whatever the map needs.")}
    title_, quip_ = TITLES.get(role, TITLES["Flex"])
    if kd_r == 1 and ow_r and ow_r <= 2:
        title_, quip_ = "The Headliner", "Top of the kill feed and first to every fight. Everyone else is the opening act."
    elif tk_r == 1 and tr_r and tr_r <= 3:
        title_, quip_ = "The Avenger", "Kill a teammate and you're next. Usually within five seconds."
    gun_html = ""
    if wme_.get("read"):
        g_, gn_ = max(_gun_by(wme_["by"]).items(), key=lambda gv: gv[1])
        if g_ != "Other":
            gun_html = (f"<div class='fr-pf-gun cb-rise' style='animation-delay:.1s'>{K.gun_photo(g_, 54)}"
                        f"<div><div class='fr-pf-gn'>{K.GUN_LABEL[g_]}</div><div class='fr-pf-gs'>Main gun · {pc(gn_ / wme_['read'])} of their kills</div></div></div>")
    # the extras under the shape: range, the fresh-objective duels, life length
    extras = []
    c_, m__, l_ = (v.get(k, 0) for k in ("close", "mid", "long")); t_ = c_ + m__ + l_
    if t_ >= 5:
        top_r = max((("Close", c_), ("Mid", m__), ("Long", l_)), key=lambda x: x[1])
        extras.append((pc(top_r[1] / t_), f"Kills at {top_r[0]} Range"))
    rd = F.reset_duels(ms)
    for mode_, lab_ in (("HP", "New Hill Duels"), ("HJ", "Spike Reset Duels")):
        w_ = sum(1 for r in rd if r["mode"] == mode_ and r["kill"]["k"] == who and who in r["firsts"])
        l__ = sum(1 for r in rd if r["mode"] == mode_ and r["kill"]["v"] == who and who in r["firsts"])
        if w_ + l__:
            extras.append((f"{w_}–{l__}", f"{lab_} Won–Lost"))
    if v.get("life") is not None and mo != "SND":
        lf = {p: P[p].get("life") for p in order}
        extras.append((ui.mmss(v["life"]), "Avg Life" + (f" · {rank_of(lf, who)}" if rank_of(lf, who) else "")))
    radar_ = ""
    if who in fp["v"]:
        fmt_ = [lambda x: ui.mmss(x) + " / Map", pc, lambda x: f"{x:.2f}", lambda x: f"{x:.2f}× Avg", pc, lambda x: f"{pc(x)} On Time"]
        raw_txt = [f(x) if x is not None else "—" for f, x in zip(fmt_, fp["raw"][who])]
        radar_ = K.radar(fp["axes"], fp["v"][who], raw_txt, ui.BLUE, who, role)
    meta_ = (f"{plural(len(mine_), 'VOD map')}{(' · ' + per_mode) if mo is None and per_mode else ''} · Won\u00a0{won_n}\u00a0of\u00a0{len(mine_)}")
    css_ = f"""<style>
.fr-pf {{ margin-top: 26px; }}
.fr-pf-head {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-end; gap: 18px 28px; padding-bottom: 16px; border-bottom: 2px solid {ui.INK}; }}
.fr-pf-name {{ font-size: 52px; font-weight: 300; line-height: 1; letter-spacing: -.5px; }}
.fr-pf-role {{ display: inline-block; margin-top: 12px; padding: 5px 10px; background: {ui.INK}; color: {ui.BG}; font-size: 13px; font-weight: 700;
  letter-spacing: 1.6px; text-transform: uppercase; }}
.fr-pf-quip {{ margin-top: 8px; font-size: 15px; color: {ui.MUTED}; font-style: italic; max-width: 520px; }}
.fr-pf-meta {{ margin-top: 8px; font-size: 13px; color: {ui.MUTED}; }}
.fr-pf-gun {{ display: flex; align-items: center; gap: 14px; color: {ui.INK}; }}
.fr-pf-gn {{ font-size: 22px; font-weight: 600; line-height: 1.1; }} .fr-pf-gs {{ font-size: 13px; color: {ui.MUTED}; margin-top: 2px; }}
.fr-pf-grid {{ display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.75fr) minmax(0, 1fr); gap: 12px 22px; align-items: center; margin-top: 18px; }}
.fr-pf-col {{ display: grid; gap: 10px; }}
.fr-pt {{ padding: 12px 2px 10px; }}
.fr-pt-v {{ font-size: 30px; font-weight: 300; line-height: 1; }}
.fr-pt-l {{ font-size: 12.5px; color: {ui.MUTED}; margin-top: 5px; }}
.fr-pt-r {{ display: flex; align-items: center; gap: 8px; margin-top: 8px; font-size: 11.5px; color: {ui.MUTED}; font-variant-numeric: tabular-nums; }}
.fr-pt-b {{ flex: 1; height: 3px; background: {ui.TRACK}; }} .fr-pt-b i {{ display: block; height: 100%; background: {ui.BLUE}; }}
.fr-pf-strip {{ display: flex; flex-wrap: wrap; gap: 8px 30px; padding-top: 12px; margin-top: 6px; border-top: 1px solid {ui.RULE}; }}
.fr-pf-strip div {{ font-size: 13px; color: {ui.MUTED}; }} .fr-pf-strip b {{ font-size: 17px; font-weight: 600; color: {ui.INK}; margin-right: 6px; font-variant-numeric: tabular-nums; }}
@media (max-width: 760px) {{
  .fr-pf-name {{ font-size: 40px; }}
  .fr-pf-grid {{ grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }}
  .fr-pf-mid {{ grid-column: 1 / -1; order: -1; }}
  .fr-pf-col {{ grid-column: 1 / -1; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }}
}}
</style>"""
    K.show_svg(css_ + f"<div class='cb fr-pf'><div class='fr-pf-head'><div><div role='heading' class='fr-pf-name'>{who}</div>"
               f"<div class='fr-pf-role cb-rise'>{title_}</div><div class='fr-pf-quip'>{quip_}</div><div class='fr-pf-meta'>{meta_}</div></div>{gun_html}</div>"
               f"<div class='fr-pf-grid'><div class='fr-pf-col'>{''.join(tile(i, *t) for i, t in enumerate(tiles[:4]))}</div>"
               f"<div class='fr-pf-mid'>{radar_}</div>"
               f"<div class='fr-pf-col'>{''.join(tile(i + 4, *t) for i, t in enumerate(tiles[4:]))}</div></div>"
               + (f"<div class='fr-pf-strip'>{''.join(f'<div><b>{a_}</b>{b_}</div>' for a_, b_ in extras)}</div>" if extras else "")
               + "</div>")

    # ---- the rest of the report, one part at a time from the menu: the takeaways (what sets them apart, in words, and only what the
    # sample backs up), their maps, their opponents, their guns, and where they play
    rp_ = player_reads(who, tuple(m["id"] for m in ms), VODS, ms)
    hb_ = player_habits(who, tuple(m["id"] for m in ms), VODS, ms)
    spots_ = ([("On the Map", "Map Habits")] if len(hb_) > 1 else []) + [("On the Map", "Where They Play")] + ([("On the Map", "Opening Spots")] if any(m["mode"] == "SND" for m in mine) else []) + (
        [("On the Map", "Hill Spots")] if any(m["mode"] == "HP" for m in mine) else []) + ([("On the Map", "Spike Openings")] if any(m["mode"] == "HJ" and m.get("hj") for m in mine) else [])
    ui.html("<div style='height:34px'></div>")

    @K.part
    def player_views():
        _v, _b = K.explorer("frs_x", ([("", "What Stands Out")] if rp_ or hb_ else []) + [("", "Map by Map"), ("", "Opponents"), ("", "Weapon Identity")] + spots_, title="Stat Explorer", accordion=True, sections=True)
        with _b:
            if _v == "What Stands Out":
                stands_out(hb_[:1] + rp_, who, len(mine_), f"ws_{K._slug(who)}_{mo or 'all'}_{K._slug(mp or 'all')}")

            elif _v == "Map Habits":
                map_habits(hb_, who, f"mh_{K._slug(who)}_{mo or 'all'}_{K._slug(mp or 'all')}")

            elif _v == "Map by Map":
                scout_maps(who, [m for m in ALL if who in m["team"] and (mo is None or m["mode"] == mo)], mp)

            elif _v == "Opponents":
                H, O, OL = fg["h2h"], fg["open_h2h"], fg["open_l2h"]
                opp = sorted({p for m in mine for p, t in m["team"].items() if t != m["team"][who]}, key=lambda p: -(H.get(who, {}).get(p, 0) + H.get(p, {}).get(who, 0)))
                if opp:
                    rws = ""
                    for i, p in enumerate(opp):
                        ab, ba = H.get(who, {}).get(p, 0), H.get(p, {}).get(who, 0)
                        oa, ob = O.get(who, {}).get(p, 0), OL.get(who, {}).get(p, 0)
                        d = .15 + i * .06
                        tp = ui.tip(f"{who} vs {p}", f"{who} killed {p} {ab} times · {p} killed {who} {ba} times",
                                    f"{who}'s opening duels against {p}: won {oa}, lost {ob}", align="l")
                        rws += (f"<div class='cb-tap fr-du' tabindex='0' style='display:grid; grid-template-columns:minmax(0,130px) 40px minmax(0,1fr) 40px; align-items:center; gap:12px; "
                                f"padding:10px 0; border-bottom:1px solid {ui.RULE}'><span style='font-size:15px; font-weight:600'>vs {p}"
                                f"<span style='display:block; font-size:12px; font-weight:400; color:{ui.MUTED}; margin-top:2px'>Opening duels {oa}–{ob}</span></span>"
                                f"<span class='cbn' style='text-align:right; font-size:18px; font-weight:{600 if ab > ba else 300}'>{ab}</span>"
                                f"<div style='display:flex; gap:2px; height:12px; background:{ui.TRACK}'><div class='cb-gx fromr' style='flex:{ab} 1 0; background:{ui.INK}; animation-delay:{d:.2f}s'></div>"
                                f"<div class='cb-gx' style='flex:{ba} 1 0; background:{ui.BLUE}; animation-delay:{d:.2f}s'></div></div>"
                                f"<span class='cbn' style='font-size:18px; font-weight:{600 if ba > ab else 300}'>{ba}</span>{tp}</div>")
                    ui.html(h2("Against Each Opponent", right=from_maps(len(mine))) + intro(
                        "Kills on each player they faced (left) and deaths to them (right).",
                        "Under each name: their opening duels against that player, won–lost.")
                            + f"<div style='margin-top:{FIG_TOP - 10}px'>{rws}</div>" + DU_CSS
                            + ui.legend([(ui.swatch(ui.INK, 14, 10), f"{who}'s kills"), (ui.swatch(ui.BLUE, 14, 10), "Their deaths to that player")]))

            elif _v == "Weapon Identity":
                wme = F.weapons(mine).get(who)
                if wme and wme["read"]:
                    wall = F.weapons(ms)
                    lg_by = Counter()
                    for p_, v_ in wall.items():
                        lg_by.update(v_["by"])
                    lg_read = sum(v_["read"] for v_ in wall.values()); lg_hs = sum(v_["hs"] for v_ in wall.values())
                    rows_ = [(who, _gun_by(wme["by"]), _gun_tip(f"{who} · every mode", wme["by"], wme["read"], wme["kills"]), n(who))]
                    for mo_ in ("HP", "SND", "HJ"):
                        v_ = F.weapons([m for m in mine if m["mode"] == mo_]).get(who)
                        if v_ and v_["read"]:
                            rows_.append((f"In {SHORT[mo_]}", _gun_by(v_["by"]), _gun_tip(f"{who} · {SHORT[mo_]}", v_["by"], v_["read"], v_["kills"]), SMALL))
                    rows_.append(("Everyone", _gun_by(lg_by), _gun_tip("Every player", lg_by, lg_read, None), SMALL))
                    main_g, main_n = max(_gun_by(wme["by"]).items(), key=lambda gv: gv[1])
                    hs_me = wme["hs"] / wme["read"]; hs_lg = lg_hs / lg_read if lg_read else None
                    ui.html(h2("Weapon Identity", right=from_maps(len(mine)))
                            + spawn_kpis([(f"<span style='display:inline-flex; align-items:center; gap:.3em; white-space:nowrap; font-size:.72em'>{K.gun_photo(main_g, 19, vw=15)}{K.GUN_LABEL[main_g]}</span>",
                                           f"Main gun: {pc(main_n / wme['read'])} of their kills", None),
                                          (pc(hs_me), f"Headshots ({wme['hs']})" + (f" · everyone {pc(hs_lg)}" if hs_lg is not None else ""), None),
                                          (f"{wme['by'].get('Knife', 0)} · {wme['by'].get('Grenade', 0)}", "Knife kills · grenade kills", None),
                                          (str(wme["team_kills"]), "Teammates killed", None)])
                            + K.weapon_bars(rows_, tm))

            elif _v == "Opening Spots":
                where_they_open([m for m in mine if m["mode"] == "SND"], who, K._slug(f"{who}_{mp}"))

            elif _v in ("Hill Spots", "Spike Openings"):
                mo_ = "HP" if _v == "Hill Spots" else "HJ"
                where_they_play([m for m in mine if m["mode"] == mo_], who, mo_, K._slug(f"{who}_{mo_}_{mp}"))

            elif _v == "Where They Play":
                games_ = {}
                for m in mine:
                    games_.setdefault(f"{m['mode']}|{m['map']}", []).append(m)
                if games_:
                    MODE_ORDER = {"HP": 0, "SND": 1, "HJ": 2}
                    gopts = sorted(games_, key=lambda k: (MODE_ORDER.get(k.split("|")[0], 9), -len(games_[k]), k.split("|")[1]))   # grouped by mode
                    cols_ = head("Where They Play", 2, widths=[1.75, 1.1, 1.95])
                    with cols_[1]:
                        gk_ = st.selectbox("Map", gopts, key=f"fr_scout_map_{who}_{mo}", label_visibility="collapsed",
                                           format_func=lambda k: (k.split("|")[1] if mo else f"{SHORT[k.split('|')[0]]} · {k.split('|')[1]} ({plural(len(games_[k]), 'game')})"))
                    here = games_[gk_]; mpick = here[0]["map"]; mode_ = here[0]["mode"]
                    K.overlay(here, mpick, f"frs_{who}_{mode_}_{mpick}", None, fixed=who, cols=[cols_[0]] if mode_ in ("SND", "HP") else [],
                              hills=F.hill_map([m for m in ALL if m["map"] == mpick and m["mode"] == "HP"], mpick) if mode_ == "HP" else None,
                              sites=F.site_spots([m for m in ALL if m["map"] == mpick and m["mode"] == "SND"], mpick) if mode_ == "SND" else None)
                    ui.html(foot(f"{who} on {mpick}, from {plural(len(here), 'game')}."))
        K.explored()

# ============================================================================ HEAD TO HEAD
elif tab == "h2h":
    # no page-wide filter row: the grid has its own mode and map pickers beside its title; the matchup and the runs
    # take every VOD'd map
    ms = ALL
    # one pair of pickers for the whole tab (mode, then map); then a menu of views, one at a time
    ui.html("<div style='height:8px'></div>")
    hopts = (["ALL"] if len(modes) > 1 else []) + modes
    page.keep_to("fr_h2h_mode", hopts)
    cgm, cg = st.columns([1, 1.6], gap="medium")
    with cgm:
        gmo = st.selectbox("Mode", hopts, key="fr_h2h_mode", label_visibility="collapsed",
                           format_func=lambda o: "All Modes" if o == "ALL" else SHORT[o])
    gmo = None if gmo == "ALL" else gmo
    gpool = [m for m in ALL if gmo is None or m["mode"] == gmo]
    with cg:
        gnames = sorted({m["map"] for m in gpool})
        page.keep_to(f"fr_h2h_map_{gmo}", ["ALL"] + gnames)
        gmp = st.selectbox("Map", ["ALL"] + gnames, key=f"fr_h2h_map_{gmo}", label_visibility="collapsed",
                           format_func=lambda o: "All Maps" if o == "ALL" else o)
    gms = [m for m in gpool if gmp in ("ALL", m["map"])]
    gtm = dict(gms[0]["team"]) if len(gms) == 1 else {}
    gfg = F.fights(gms)
    fg = F.fights(ms)
    H, O, OL = fg["h2h"], fg["open_h2h"], fg["open_l2h"]
    tmx = {}
    for m in ms:
        for p, t in m["team"].items():
            tmx.setdefault(p, t)
    PL = sorted(F.players_of(ms), key=lambda p: (tmx.get(p, "A"), p))
    GPL = sorted(F.players_of(gms), key=lambda p: (tmx.get(p, "A"), p))
    vs_ = lambda ms_, pl_: {(a, b): sum(1 for m in ms_ if a in m["team"] and b in m["team"] and m["team"][a] != m["team"][b]) for a in pl_ for b in pl_}  # noqa: E731
    vs_maps = vs_(ms, PL)
    ms = gms           # everything below follows the pickers (the Matchup's records still use every saved map)
    fg = gfg
    H, O, OL = fg["h2h"], fg["open_h2h"], fg["open_l2h"]
    vs_maps = vs_(ms, PL)
    ui.html("<div style='height:26px'></div>")

    @K.part
    def h2h_views():
        _v, _b = K.explorer("fr_h2hx", K.H2H_VIEWS, title="Head to Head")
        with _b:
            if _v == "Kills Grid":
                ui.html(h2("Head to Head Kills", right=from_maps(len(gms))) + intro(
                    "Big Number: their kills on that player.", "Small Number: every kill between the two.",
                    f"{K.strong()} cells: the player on the left wins that matchup.")
                    + K.team_key(gms, gtm)
                    + K.h2h_grid(GPL, gfg["h2h"], gtm, gfg["open_h2h"], vs_(gms, GPL), OL=gfg["open_l2h"]))

            elif _v == "Matchup":
                # the matchup: its title and rule, what it is, then the two pickers on their own level row
                ui.html(h2("Matchup", top=56))
                page.keep_to("fr_ma", PL)
                ui.html("<div style='height:6px'></div>")
                ca, cv, cb = st.columns([1, 0.14, 1], vertical_alignment="center")
                a = ca.selectbox("Player", PL, key="fr_ma", label_visibility="collapsed")
                with cv:
                    ui.html(f"<div class='fr-vs cb-by' style='white-space:nowrap; margin:0 -6px; text-align:center; font-size:13px; font-weight:600; letter-spacing:1.5px; text-transform:uppercase; color:{ui.MUTED}'>vs</div>"
                            "<style>@media (max-width: 640px) { .fr-vs { line-height: 1; padding: 2px 0 16px; } }</style>")
                others = [p for p in PL if p != a and vs_maps[(a, p)]] or [p for p in PL if p != a]
                page.keep_to(f"fr_mb_{a}", others)
                b = cb.selectbox("Against", others, key=f"fr_mb_{a}", label_visibility="collapsed")
                mo = None
                if b:
                    ab, ba = H.get(a, {}).get(b, 0), H.get(b, {}).get(a, 0)
                    oa, ob = O.get(a, {}).get(b, 0), OL.get(a, {}).get(b, 0)
                    T_ = fg["trade_h2h"]; ta, tb = T_.get(a, {}).get(b, 0), T_.get(b, {}).get(a, 0)
                    ui.html("<div style='height:4px'></div>" + spawn_kpis([(f"{oa}–{ob}", f"{a}'s Opening Duels Won–Lost", None), (f"{ta}–{tb}", "Trade Kills on Each Other", None),
                                                                          (str(vs_maps[(a, b)]), "VOD Maps Against Each Other", None)])
                            + "<div style='height:6px'></div>" + duel_bar("Kills", ab, ba, a, b, "In these VOD maps"))
                    if kind == "league":
                        by_mode, sw = records(a, b)
                        rows_ = []
                        if mo:
                            x_, y_ = by_mode.get(mo, [0, 0])
                            rows_.append(duel_bar(f"{SHORT[mo]} Maps", x_, y_, a, b, "Maps won"))
                        else:
                            tot_ = [sum(v_[0] for v_ in by_mode.values()), sum(v_[1] for v_ in by_mode.values())]
                            rows_.append(duel_bar("Maps", tot_[0], tot_[1], a, b, "Every mode"))
                            rows_.append(duel_bar("Series", sw[0], sw[1], a, b, "Won more of their maps against each other"))
                            rows_ += [duel_bar(SHORT[k_], *by_mode[k_], a, b, "Maps won") for k_ in ("HP", "SND", "HJ") if k_ in by_mode]
                        if any(by_mode.values()):
                            ui.html(sub("Record Against Each Other", FIG_TOP + 6) + "".join(rows_)
                                    + ui.legend([(ui.swatch(ui.INK, 14, 10), a), (ui.swatch(ui.BLUE, 14, 10), b)])
                                    + foot(f"From every saved map {'this season' if tid else 'so far'} with the two on opposite teams, not only the VOD'd ones."))

            elif _v in ("Who Kills Who", "Trade Network"):
                # ---- the two networks, on the grid's mode and map: who kills whom, and who trades for whom
                net_pl = GPL
                team_of = {p_: tmx.get(p_, "A") for p_ in net_pl}
                kl = [(0, a_, b_, gfg["h2h"].get(a_, {}).get(b_, 0), (a_, b_), f"{a_} killed {b_} {gfg['h2h'].get(a_, {}).get(b_, 0)} times")
                      for a_ in net_pl for b_ in net_pl if a_ != b_ and gfg["h2h"].get(a_, {}).get(b_, 0)]
                if kl and _v == "Who Kills Who":
                    kv_opts = {"cols": "Killer → Killed", "gun": "Through the Gun", "circle": "Rivalry Circle"}
                    cnk = head("Who Kills Who", 1, widths=[1, 1.35])
                    with cnk[0]:
                        kv = st.segmented_control("View", list(kv_opts), default="cols", required=True, key="fr_h2h_kv", format_func=kv_opts.get,
                                                  label_visibility="collapsed") or "cols"
                    if kv == "circle":
                        pr = {}
                        for i_, a_ in enumerate(net_pl):
                            for b_ in net_pl[i_ + 1:]:
                                ab_, ba_ = gfg["h2h"].get(a_, {}).get(b_, 0), gfg["h2h"].get(b_, {}).get(a_, 0)
                                if ab_ + ba_:
                                    pr[(a_, b_)] = (ab_, ba_)
                        ui.html(rule() + intro("Wider End: more kills."))
                        K.show_svg(K.circle_net("cbnc", net_pl, team_of, pr, lambda a_, b_, x_, y_: f"{a_} {x_}–{y_} {b_}",
                                                legend=K.team_legend(gms, team_of)))
                        ui.html(K.top_links([(f"{a_} {x_}–{y_} {b_}", x_ + y_) for (a_, b_), (x_, y_) in pr.items()]))
                    elif kv == "gun":
                        gk_ = lambda w_: w_ if w_ in F.GUNS else "Other"  # noqa: E731
                        e1, e2 = Counter(), Counter()
                        unread = 0
                        for m_ in gms:
                            for e_ in m_["kills"]:
                                if not (e_.get("k") and e_.get("v")) or e_["k"] not in net_pl or e_["v"] not in net_pl:
                                    continue
                                if not e_.get("w"):
                                    unread += 1
                                    continue
                                g_ = gk_(e_["w"])
                                e1[(e_["k"], g_)] += 1; e2[(g_, e_["v"])] += 1
                        gl = [g_ for g_ in list(F.GUNS) + ["Other"] if any(k_[1] == g_ for k_ in e1)]
                        ed = ([(0, k_, g_, n_, [k_, g_], f"{k_}: {n_} kills with the {K.GUN_LABEL.get(g_, g_)}") for (k_, g_), n_ in e1.items()]
                              + [(1, g_, v_, n_, [g_, v_], f"{v_}: killed {n_} times by the {K.GUN_LABEL.get(g_, g_)}") for (g_, v_), n_ in e2.items()])
                        gcol = {g_: ui.mix(ui.STEEL, ui.BG, .1 * i_) for i_, g_ in enumerate(gl)}
                        ui.html(rule())
                        K.show_svg(K.network("cbng", [("Killer", [p_ for p_ in net_pl if any(k_[0] == p_ for k_ in e1)]),
                                                      ("With", [K.GUN_LABEL.get(g_, g_) for g_ in gl]),
                                                      ("Killed", [p_ for p_ in net_pl if any(k_[1] == p_ for k_ in e2)])],
                                             [(li_, K.GUN_LABEL.get(a_, a_), K.GUN_LABEL.get(b_, b_), n_, [K.GUN_LABEL.get(t_, t_) for t_ in tg_], tp_)
                                              for li_, a_, b_, n_, tg_, tp_ in ed],
                                             net_pl + [K.GUN_LABEL.get(g_, g_) for g_ in gl], team_of=team_of,
                                             colours={K.GUN_LABEL.get(g_, g_): c_ for g_, c_ in gcol.items()},
                                             legend_note=f"{plural(unread, 'kill')} without a gun read from the feed left out." if unread else ""))
                    else:
                        ui.html(rule())
                        K.show_svg(K.network("cbnk", [("Killer", net_pl), ("Killed", net_pl)], kl, net_pl, team_of=team_of))
                        ui.html(K.top_links([(f"{a_} → {b_}", n_) for _, a_, b_, n_, *_ in kl]))
                ch = F.trade_chains(gms)
                if ch and _v == "Trade Network":
                    tv_opts = {"chain": "Trade Chains", "web": "Partner Web"}
                    cnt = head("Trade Network", 1, widths=[1, 1])
                    with cnt[0]:
                        tv_ = st.segmented_control("View", list(tv_opts), default="chain", required=True, key="fr_h2h_tv", format_func=tv_opts.get,
                                                   label_visibility="collapsed") or "chain"
                    pairs_ = Counter()
                    for (v_, k_, a_), n_ in ch.items():
                        pairs_[(a_, v_)] += n_
                    if tv_ == "web":
                        pr = {}
                        for i_, a_ in enumerate(net_pl):
                            for b_ in net_pl[i_ + 1:]:
                                ab_, ba_ = pairs_.get((a_, b_), 0), pairs_.get((b_, a_), 0)
                                if ab_ + ba_:
                                    pr[(a_, b_)] = (ab_, ba_)
                        ui.html(rule() + intro("Wider End: trades the other more."))
                        K.show_svg(K.circle_net("cbnw", net_pl, team_of, pr,
                                                lambda a_, b_, x_, y_: f"{a_} traded {b_} {x_} times · {b_} traded {a_} {y_} times",
                                                legend=K.team_legend(gms, team_of)))
                    else:
                        e1, e2 = Counter(), Counter()
                        tags1, tags2 = {}, {}
                        for (v_, k_, a_), n_ in ch.items():
                            e1[(v_, k_)] += n_; e2[(k_, a_)] += n_
                            tags1.setdefault((v_, k_), set()).update((v_, k_, a_)); tags2.setdefault((k_, a_), set()).update((v_, k_, a_))
                        used = lambda i: [p_ for p_ in net_pl if any(k[i] == p_ for k in ch)]  # noqa: E731
                        ed = ([(0, v_, k_, n_, sorted(tags1[(v_, k_)]), f"{k_} killed {v_} and was traded {n_} times") for (v_, k_), n_ in e1.items()]
                              + [(1, k_, a_, n_, sorted(tags2[(k_, a_)]), f"{a_} traded a kill by {k_} {n_} times") for (k_, a_), n_ in e2.items()])
                        ui.html(rule() + intro("Traded: a teammate killed the killer within 5 seconds."))
                        K.show_svg(K.network("cbnt", [("Went Down", used(0)), ("Killed By", used(1)), ("Traded By", used(2))], ed, net_pl, team_of=team_of))
                    ui.html(K.top_links([(f"{a_} trades {v_}", n_) for (a_, v_), n_ in pairs_.items()]))
            elif _v == "Unanswered Runs":
                runs = [r for r in fg["runs"] if r["n"] >= 7]
                ui.html(h2("Longest Unanswered Runs", right=from_maps(len(ms))) + intro("7 or more kills by one team with no reply."))
                if runs:
                    body = [[(r["n"], str(r["n"])),
                             f"<span style='display:inline-flex; align-items:center; gap:8px'>{ui.swatch(TEAM_COL.get(r.get('team'), ui.STEEL), 10, 10)}"
                             f"{' · '.join(r['players'])}</span>", pill(SHORT[r["mode"]], ui.TRACK, ui.INK, 500) + f" {r['map']}", r["label"] or "", ui.mmss(r["t0"])]
                            for r in runs]
                    ui.html(f"<div style='height:{FIG_TOP - 8}px'></div>" + K.shaded_table([("Kills", "right"), ("Team", "left"), ("Map", "left"), ("Game", "left"),
                                                                                       ("Started", "right")], body, {0}, "fr_runs", min_width=560))
                else:
                    ui.html(ui.note("None of 7 kills or more in these maps.", 10, 13))

        K.explored()

# ============================================================================ MAPS (the playbook)
elif tab == "maps":
    # every map in the season's pool can be picked, also one with no VOD yet: its callouts and who has played it best are there from the start
    pool_ = {k_: sorted(x["name"] for x in ((data.titles().get(tid) or {}).get("modes") or {}).get(k_, {}).get("maps", [])
                        if isinstance(x, dict) and x.get("status") != "retired" and K.CM.art(x["name"], loose=True)) for k_ in modes} if tid else {}
    want_ = st.session_state.pop("_frm_want", None)
    if want_ and want_[0] in modes:
        games_ = [m for m in ALL if m["mode"] == want_[0]]; n_ = Counter(m["map"] for m in games_); k_ = f"frm_map_{want_[0]}"; was_ = st.session_state.get(k_)
        for x_ in sorted(n_, key=lambda x: (x != was_, -n_[x], x)):
            if want_[1] in map_items(want_[0], [m for m in games_ if m["map"] == x_], x_):
                st.session_state[k_] = x_; st.session_state[f"{k_}_in"] = (tid, kind)
                break
    mo, mp, ms, tm = filter_row("frm", allow_all=False, pick_map=True, every=True, key_line=False, also=pool_)
    if mp is None:
        every_map(mo, ms, tm)
        page.stop()
    if not ms:
        ui.html(card_html(mp, MN[mo], mp, "", "No VOD of this map in this mode yet", side_html=K.map_svg(mp, mo, height=168, cls="fr-cardmap", fit=240 / 150), side_note="The rest of the Map Explorer fills in with its first VOD."))
        callouts_view(mo, mp, [])
        page.stop()
    here = ms
    games = len(here)
    one = games == 1
    nm2 = {"A": here[0]["team_a"], "B": here[0]["team_b"]} if one else None
    hm = F.hill_map(here, mp) if mo == "HP" else []
    spx = F.snd_spots(here, mp) if mo == "SND" else None
    side_map = K.map_svg(mp, mo, hills=hm or None, sites=spx["sites"] if spx else None, height=168, cls="fr-cardmap", fit=240 / 150)
    ui.html(card_html(mp, MN[mo], mp, K.team_key(here, tm), f"{plural(games, 'VOD game')} on this map", side_html=side_map))

    if mo == "HP":
        hm, acc = F.hill_control(here, mp)
        sus = F.setups(here, mp) if hm else []
        hname = {(m_["id"], h_["t0"]): c_["name"] for c_ in hm for m_, h_ in c_["ups"]}
        items = map_items(mo, here, mp, hm=hm)
        ui.html("<div style='height:28px'></div>")

        @K.part
        def hp_views():
            _v, _b = K.explorer("frm_x_HP", items, title="Map Explorer")
            with _b:
                if _v == "Callouts":
                    callouts_view(mo, mp, here)
                elif _v == "Who Took Each Hill":
                    hills_taken(here, mp)
                elif _v == "Heatmaps":
                    K.overlay(here, mp, f"frm_{mp}", nm2, hills=hm)
                elif _v == "Usual Spots":
                    usual_section(here, mp, "HP", f"frm_us_{mp}")
                elif _v == "Setting Up":
                    V.hill_spots("su", here, mp, hm, lambda h_, p_: every_second("su", sus, hm, mp, h_, p_))
                elif _v == "Power Spots":
                    V.hill_spots("ps", here, mp, hm, lambda h_, p_: every_second("ps", F.power(here, mp), hm, mp, h_, p_))
                elif _v == "Spawns":
                    V.spawn_section(ALL, here, mp, "HP", one, nm2)
                elif _v == "Spawn Sheet":
                    V.spawn_sheet(ALL, mp)
                elif _v == "Rotations by Hill":
                    V.rotation_panel(here, mp, _strip)
                elif _v == "Hill Breaks":
                    V.hill_breaks(here, mp, hm, one, nm2)
                elif _v == "Spawn Traps":
                    V.spawn_traps(here, mp, "HP", hm, one, nm2)
            K.explored()

    elif mo == "SND":
        fb = spx["fb"]
        pls = spx["plants"]
        items = map_items(mo, here, mp, spx=spx)
        ui.html("<div style='height:28px'></div>")

        @K.part
        def snd_views():
            _v, _b = K.explorer("frm_x_SND", items, title="Map Explorer")
            with _b:
                if _v == "Callouts":
                    callouts_view(mo, mp, here)
                elif _v == "Heatmaps":
                    K.overlay(here, mp, f"frm_{mp}", nm2, sites=spx["sites"], drop=("routes",))          # (Opening Routes is a view of its own)
                elif _v == "Bomb Sites":
                    sn = F.snd(here)
                    site = sn["sites"].get(mp, {"A": 0, "B": 0, "won": 0, "n": 0})
                    lean = spx["lean"]; ln_n = lean["A"] + lean["B"]
                    ui.html(h2("Bomb Sites", right=from_maps(games, "Game")) + K.read(R.sites(site)) + intro(
                        "Defenders: the site they're nearer to, 25 seconds in."))
                    rows_ = []
                    for lab_, a_, b_, extra in (("Plants", site["A"], site["B"], f"Planting team won {site['won']} of {site['n']}" if site["n"] else ""),
                                                ("Defenders at 25s", lean["A"], lean["B"], f"{ln_n} defender-rounds" if ln_n else "")):
                        if a_ + b_ == 0:
                            continue
                        rows_.append(f"<div class='cb-tap fr-du5' tabindex='0' style='display:grid; grid-template-columns:minmax(0,140px) 22px 40px minmax(0,1fr) 40px 22px; align-items:center; gap:8px; "
                                     f"padding:10px 0; border-bottom:1px solid {ui.RULE}'>"
                                     f"<span style='font-size:14px; font-weight:600'>{lab_}</span>{K.site_badge('A')}<span class='cbn' style='text-align:right'>{pc(a_ / (a_ + b_))}</span>"
                                     f"<div style='display:flex; gap:2px; height:12px; background:{ui.TRACK}'><div class='cb-gx fromr' style='flex:{a_} 1 0; background:{ui.BLUE}'></div>"
                                     f"<div class='cb-gx' style='flex:{b_} 1 0; background:{ui.STEEL}'></div></div>"
                                     f"<span class='cbn'>{pc(b_ / (a_ + b_))}</span>{K.site_badge('B')}{ui.tip(lab_, f'Site A: {a_} · Site B: {b_}', extra, align='l')}</div>")
                    if rows_:
                        ui.html(f"<div style='margin-top:{FIG_TOP - 8}px'>{''.join(rows_)}</div>" + DU_CSS
                                + ui.legend([(ui.swatch(ui.BLUE, 14, 10), "Site A"), (ui.swatch(ui.STEEL, 14, 10), "Site B")]))
                    if len(spx["sites"]) < 2:
                        ui.html(foot("Defender lean shows once a plant has been seen at both sites."))
                elif _v == "Site Hit Timing":
                    site_hit_panel(here, mp)
                elif _v == "Opening Spots":
                    opening_section(here, mp, f"frm_os_{mp}")
                elif _v == "Opening Routes":
                    c1, c2 = head("Opening Routes", 2)
                    with c1:
                        osd = st.selectbox("Side", ["attack", "defense"], key=f"frm_or_side_{mp}", label_visibility="collapsed",
                                           format_func={"attack": "Attacking", "defense": "Defending"}.get)
                    with c2:
                        ow = st.selectbox("Who", ["ALL"] + sorted(F.players_of(here)), key=f"frm_or_who_{mp}", label_visibility="collapsed",
                                          format_func=lambda o: "Everyone" if o == "ALL" else o)
                    rts = [r for r in F.routes(here, mp, None if ow == "ALL" else ow, osd) if r.get("ts")]
                    ui.html(rule() + intro(
                        ("Every round's way off the spawn" if osd == "attack" else "Every round's way to set up") + ": from the spawn (open circle) to where they were 25 seconds in (dot), or where they died (×)."))
                    ui.html("<div style='height:8px'></div>")
                    rts = K.route_slider(rts, f"frm_or_t_{mp}_{osd}_{ow}", "the Round Going Live")
                    fig, W, Hh = K.minimap(mp, "SND")
                    if fig is None:
                        ui.html(K.no_map(8))
                    else:
                        for r in rts:
                            r["tip"] = f"{r['player']} · round {r['round']}"; r["end_tip"] = "died" if r.get("died") else "25 seconds in"
                        K.draw_routes(fig, rts, lambda r, i: (K.ROUTE_WARM if osd == "attack" else K.ROUTE_COOL)[i % 8],
                                      end_of=lambda r: "now" if r.get("now") else "x" if r.get("died") else "dot", width=1.8, alpha=0.8)
                        K.site_marks(fig, spx["sites"], alpha=0.7)
                        fig_gap(); plot(fig)
                        ui.html(K.map_foot([(K.line_key((K.ROUTE_WARM if osd == "attack" else K.ROUTE_COOL)[0]) + K.line_key((K.ROUTE_WARM if osd == "attack" else K.ROUTE_COOL)[1]),
                                             "A route each, in its own shade"),
                                            (f"<span style='display:inline-block; width:9px; height:9px; border-radius:50%; border:2px solid {ui.INK}; box-sizing:border-box'></span>",
                                             "Spawn"), (K.dot_key(ui.INK), "25 seconds in"), (K.cross_key(ui.INK), "Died before that")]
                                           + ([(f"<span style='display:inline-block; width:11px; height:11px; border-radius:50%; background:{ui.INK}; box-shadow:0 0 0 2px #fff, 0 0 0 3px {ui.INK}'></span>",
                                                "Where they were at that moment")] if any(r.get("now") for r in rts) else [])
                                           + [("", plural(len(rts), "route"))]))
                elif _v == "First Bloods":
                    att = [e for e in fb if e["side"] == "attack"]; dfn = [e for e in fb if e["side"] == "defense"]
                    ui.html(h2("First Bloods", right=from_maps(games, "Game")) + K.read(R.first_blood(fb)) + intro(
                        "Dot: the killer.", "×: the player killed.",
                        f"Attackers drew first blood in {len(att)} of {len(fb)} rounds; the team that got it won {sum(e['won'] for e in fb)} of {len(fb)}."))
                    ui.html("<div style='height:10px'></div>")
                    fbv = st.segmented_control("First bloods", ["all", "attack", "defense"], default="all", required=True, key=f"frm_fb_{mp}", label_visibility="collapsed",
                                               format_func={"all": "All First Bloods", "attack": "By Attackers", "defense": "By Defenders"}.get) or "all"
                    fig, W, Hh = K.minimap(mp, "SND")
                    if fig is not None:
                        fig_gap(); K.site_marks(fig, spx["sites"], alpha=0.6)
                        for side_, ee in (("attack", att), ("defense", dfn)):
                            if fbv not in ("all", side_):
                                continue
                            c_ = SIDE_COL[side_]
                            lx, ly = [], []
                            for e in ee:
                                if e.get("vat") and e.get("kat"):
                                    lx += [e["kat"][0], e["vat"][0], None]; ly += [e["kat"][1], e["vat"][1], None]
                            if lx:
                                fig.add_scatter(x=lx, y=ly, mode="lines", line=dict(color=ui.rgba(c_, 0.5), width=1), hoverinfo="skip", showlegend=False)
                            K.dots(fig, [e["vat"] for e in ee if e.get("vat")], c_, symbol="x-thin", size=10)
                            K.dots(fig, [e["kat"] for e in ee if e.get("kat")], c_, [f"{e['k']} killed {e['v']}" + (" · round won" if e["won"] else " · round lost") for e in ee if e.get("kat")], size=10)
                        plot(fig)
                        ui.html(K.map_foot([(K.dot_key(SIDE_COL["attack"]) + K.cross_key(SIDE_COL["attack"]), "First blood by an attacker"),
                                            (K.dot_key(SIDE_COL["defense"]) + K.cross_key(SIDE_COL["defense"]), "First blood by a defender")][
                                            0 if fbv == "attack" else 1 if fbv == "defense" else 0: 1 if fbv == "attack" else 2]))
                        V.first_blood_lists(mp, [e for e in fb if fbv in ("all", e["side"])])
                elif _v == "After the Plant":
                    def plant_card(o_, hold_):
                        """One player after the plant: their own map, a dot (and for a retake, a line) a round."""
                        sd_ = "attack" if hold_ else "defense"
                        ui.html(K.lists_css() + f"<div class='cb-cm'>{tall(spot_picture(o_, mp, sd_, w=(669, 361), fs=(12, 9.5), usual=True, least=3), mp)}</div>" + spot_key(sd_, o_["k"] < o_["n"] and not hold_, lines=not hold_) + opening_rows([(o_["player"], o_["name"], o_)], 3))
                    V.after_plant(here, ALL, mp, spx, plant_card)
                    span_ = max(max(p_["t"] for p_ in pls), 60)
                    strip = ""
                    for p_ in pls:
                        tip_ = ui.tip(f"Site {p_['site']} · {secs(p_['t'])} in", "Planting team won the round" if p_["won"] else "Planting team lost the round",
                                      f"Planted by {p_['planter']}" if p_.get("planter") else "")
                        strip += (f"<div {ui.TAP} style='position:absolute; left:calc((100% - 16px) * {p_['t'] / span_:.3f}); top:{9 if p_['site'] == 'A' else 49}px; "
                                  f"width:16px; height:16px; border-radius:50%; background:{ui.BLUE if p_['won'] else 'transparent'}; border:2px solid {ui.BLUE}; "
                                  f"box-sizing:border-box'>{tip_}</div>")
                    lanes = (f"<div style='position:absolute; left:0; right:0; top:17px; border-top:1px dashed {ui.RULE2}'></div>"
                             f"<div style='position:absolute; left:0; right:0; top:57px; border-top:1px dashed {ui.RULE2}'></div>")
                    ui.html(sub("When Plants Land", FIG_TOP + 8)
                            + f"<div style='display:grid; grid-template-columns:30px minmax(0,1fr); gap:12px; margin-top:12px'>"
                            f"<div style='position:relative; height:90px'><div style='position:absolute; top:6px'>{K.site_badge('A')}</div>"
                            f"<div style='position:absolute; top:46px'>{K.site_badge('B')}</div></div>"
                            f"<div style='position:relative; height:90px; border-bottom:1px solid {ui.INK}'>{lanes}{strip}</div></div>"
                            f"<div style='display:flex; justify-content:space-between; margin-left:42px; font-size:12px; color:{ui.INK}; margin-top:6px'>"
                            f"<span>0:00</span><span>{ui.mmss(span_ / 2)}</span><span>{ui.mmss(span_)}</span></div>"
                            + ui.legend([(ui.swatch(ui.BLUE, 12, 12, True), "Plant · round won"), (ui.swatch("transparent", 12, 12, True, f"2px solid {ui.BLUE}"), "Plant · round lost")])
                            + foot("Seconds into the round, by site."))
            K.explored()

    else:   # Hijack
        cs = [c for c in F.carries(here)]
        sk = F.spawn_kills(here, mp)
        items = map_items(mo, here, mp, sk=sk)
        ui.html("<div style='height:28px'></div>")

        @K.part
        def hj_views():
            _v, _b = K.explorer("frm_x_HJ", items, title="Map Explorer")
            with _b:
                if _v == "Callouts":
                    callouts_view(mo, mp, here)
                elif _v == "Heatmaps":
                    K.overlay(here, mp, f"frm_{mp}", nm2, drop=("routes",))          # (Spike Routes is a view of its own)
                elif _v == "Opening Spots":
                    usual_section(here, mp, "HJ", f"frm_us_{mp}")
                elif _v == "Spike Routes":
                    rc1, = head("Spike Routes", 1)
                    with rc1:
                        goal = st.selectbox("Goal", ["ALL", "Alpha", "Bravo"], key=f"frm_routes_goal_{mp}", label_visibility="collapsed",
                                            format_func=lambda o: "Both Goals" if o == "ALL" else f"To the {o} Station")
                    ui.html(rule() + "<div style='height:16px'></div>")
                    lanes_ = ["lane"] if K.CM.art(mp) and len(F.hj_stations(ALL, mp)) == 2 else []
                    rv = st.segmented_control("Carries", lanes_ + ["all", "scored", "killed", "other"], default=(lanes_ + ["all"])[0], required=True, key=f"frm_routes2_{mp}", label_visibility="collapsed",
                                              format_func={"lane": "By Lane", "all": "All Carries", "scored": "Scored", "killed": "Carrier Killed", "other": "Dropped or Thrown"}.get) or (lanes_ + ["all"])[0]
                    if goal != "ALL":
                        ui.html(foot(f"Carries heading for the {goal} station: {'Bravo' if goal == 'Alpha' else 'Alpha'} carrying in the first half, "
                                     f"{goal} in the second (teams swap at half time). Alpha's station is the one Alpha starts the game defending."))
                    fig = None if rv == "lane" else K.minimap(mp, "HJ")[0]
                    if rv == "lane":
                        V.spike_lanes(ALL, here, mp, goal)
                    elif fig is None:
                        ui.html(K.no_map())
                    else:
                        END = {"planted": HEAT["B"], "thrown in": HEAT["B"], "carrier killed": HEAT["A"]}
                        kind_of = lambda k: "scored" if k in ("planted", "thrown in") else "killed" if k == "carrier killed" else "other"  # noqa: E731
                        shown = [r for r in F.routes(here, mp) if (rv == "all" or kind_of(r["kind"]) == rv) and goal in ("ALL", r.get("goal"))]
                        for r in shown:
                            r["tip"] = f"{r['player']} · {ui.mmss(r['t'])}"; r["end_tip"] = r["kind"]
                        K.draw_routes(fig, shown, lambda r, i: END.get(r["kind"], K.M.grey), end_of=lambda r: "x" if r["kind"] == "carrier killed" else "dot", width=2, alpha=0.7)
                        if goal != "ALL":                                             # the station they're heading for
                            K.station_marks(fig, mp, goal)
                        for nm_, (x_, y_) in (F.hj_stations(ALL, mp) if not K.CM.art(mp) else {}).items():          # name the two stations on the map
                            on_ = goal in ("ALL", nm_)
                            fig.add_scatter(x=[x_], y=[y_], mode="markers+text", text=[nm_], textposition="top center", showlegend=False, hoverinfo="skip",
                                            textfont=dict(color=ui.rgba(K.M.ink, 1 if on_ else .45), size=12, family=ui.FONT),
                                            marker=dict(symbol="square-open", size=22, color=ui.rgba(K.M.ink, .9 if on_ else .35), line=dict(width=2)))
                        fig_gap(); plot(fig)
                        by_ = {m["id"]: m for m in here}          # the ones over too soon to draw: said, so this adds up with Pick-Ups and Carrier Deaths
                        short_ = sum((rv == "all" or kind_of(c["ended"]) == rv) and goal in ("ALL", F.goal_of(by_[c["id"]], c["team"], c["t0"])) for c in cs) - len(shown)
                        ui.html(K.map_foot([(K.line_key(HEAT["B"]), "Planted or thrown in"), (K.line_key(HEAT["A"]) + K.cross_key(HEAT["A"]), "Carrier killed"),
                                            (K.line_key(K.M.grey), "Dropped, thrown or handed over"),
                                            (f"<span style='display:inline-block; width:9px; height:9px; border-radius:50%; border:2px solid {ui.INK}; box-sizing:border-box'></span>",
                                             "Pick-up"),
                                            ("", f"{len(shown)} carries shown" + (f", {short_} over too soon to draw" if short_ > 0 else ""))]))
                elif _v == "Pick-Ups and Carrier Deaths":
                    picks = [c for c in cs if c["pick"]]
                    deaths = [c for c in cs if c["drop"] and c["ended"] == "carrier killed"]
                    KIND = {"goal": ("Grabbed by the goal", "Picked up right by the station they score at: a teammate finishing the job", HEAT["B"]),
                            "home": ("Grabbed at home", "Picked up right by their own station: a defender taking it back out", K.M.ink),
                            "field": ("Picked up in the field", "Anywhere else on the map", K.M.grey)}
                    art_ = bool(K.CM.art(mp))
                    ui.html(h2("Pick-Ups and Carrier Deaths", right=from_maps(games, "Game")))
                    ui.html("<div style='height:16px'></div>")
                    pv = st.segmented_control("Show", (["deaths", "picks", "all"] if art_ else ["all", "picks", "deaths"]), default="deaths" if art_ else "all", required=True, key=f"frm_pick2_{mp}", label_visibility="collapsed",
                                              format_func={"all": "Everything at Once" if art_ else "Both", "picks": "Pick-Ups", "deaths": "Carrier Deaths"}.get) or ("deaths" if art_ else "all")
                    by_ = art_ and pv != "all"
                    if by_ and not V.spike_drops(here, mp, cs, pv):
                        ui.html(ui.empty_box("None Here Yet", "None were seen in these games.", 12))
                    fig = None if by_ else K.minimap(mp, "HJ")[0]
                    if fig is not None:
                        fig_gap()
                        items_ = []
                        if pv in ("all", "picks"):
                            for k_, (lab_, tip_, col_) in KIND.items():
                                pp = [c for c in picks if F.pickup_kind(c) == k_]
                                K.dots(fig, [c["pick"] for c in pp], col_, [f"{c['player']} picked it up · {ui.mmss(c['t0'])} · {lab_.lower()}" for c in pp], size=9)
                                items_.append((K.dot_key(col_), f"{lab_} ({len(pp)}): {tip_[0].lower() + tip_[1:]}"))
                        if pv in ("all", "deaths"):
                            K.dots(fig, [c["drop"] for c in deaths], HEAT["A"], [f"{c['player']} killed carrying" + (f" by {c['killer']}" if c.get("killer") else "") for c in deaths],
                                   size=10, symbol="x-thin")
                            items_.append((K.cross_key(HEAT["A"]), f"Carrier killed ({len(deaths)})"))
                        plot(fig)
                        ui.html(K.map_foot(items_))
                elif _v == "Carry Survival":
                    carry_panel(here)
                elif _v == "Spawns":
                    V.spawn_section(ALL, here, mp, "HJ", one, nm2)
                elif _v == "Spawn Traps":
                    V.spawn_traps(here, mp, "HJ", None, one, nm2)
            K.explored()

# ============================================================================ MAP BREAKDOWN
else:
    def group_of(m_):
        """The series (or tournament round) a game belongs to: its label up to the map number."""
        return m_.get("series_id") or (m_["label"] or "").split(" · Map")[0]

    def pick_game():
        """The list of series, or one of them with its maps to choose from. The map picked (nothing past here is drawn for the list or a whole series)."""
        S_ = st.session_state
        order_ = list(dict.fromkeys(group_of(m_) for m_ in ALL)); have = set(order_)                      # newest first, as ALL is
        by_ = {}
        for x in meta.values():
            if x["kind"] == kind:
                by_.setdefault(x.get("series_id") or x["label"].split(" · Map")[0], []).append(x)
        if kind == "league":
            docs_ = {s_["_id"]: s_ for s_ in data.load_docs()["series"] if s_["_id"] in have}
            part_ = {g: "Series" for g in order_}
        else:                                       # a tournament's matches, in the shape of a series
            tours_ = {t_["_id"]: t_ for t_ in data.load_tdocs()["tournaments"]}; docs_, part_ = {}, {}
            for g in order_:
                x = by_[g][0]; t_ = tours_.get(x["tournament_id"], {}); bo_ = next((q["bo"] for q in t_.get("matches", []) if q["id"] == x["bmatch"]), len(by_[g]))
                won_ = Counter("A" if q["score_a"] > q["score_b"] else "B" for q in by_[g])
                part_[g] = t_.get("name", "Tournament")
                docs_[g] = {"_id": g, "label": g.removeprefix(part_[g] + " · "), "best_of": bo_, "team_a": [x["team_a"]], "team_b": [x["team_b"]], "date": x["date"], "status": "done" if max(won_.values()) > bo_ // 2 else "open"}
        L = TV.League([docs_[g] for g in order_], by_, TEAM_COL)
        when_ = {g: (lambda d: f"{d.strftime('%b')} {d.day}")(pd.Timestamp(docs_[g]["date"])) if docs_[g].get("date") else "Final" for g in order_}
        films_ = {x for x in ids if data.vod_links().get(x)}

        def open_(g, mid="SERIES"):
            own = [m_["id"] for m_ in ALL if group_of(m_) == g]
            S_["fr_mb_series"] = g; S_[f"fr_mb_map_{g}"] = own[0] if mid == "SERIES" and len(own) == 1 else mid; S_["_fr_land"] = True
        g = S_.get("fr_mb_series")
        ui.screen("fr_series", g if g in have else "list")
        if g not in have:
            k = K.goers("s", order_, open_)
            own = [(g_, x["_id"]) for g_ in order_ for x in L.R[g_]["maps"] if x["_id"] in ids]; kv = K.goers("v", own, lambda p: open_(*p))
            row_ = lambda g_: TV.match_row(L, L.ms[g_], L.best(g_), k(g_), lambda i: kv((g_, L.R[g_]["maps"][i]["_id"])) if L.R[g_]["maps"][i]["_id"] in ids else None, films_, when_[g_])  # noqa: E731
            for z, t_ in enumerate(dict.fromkeys(part_.values())):           # (the league's series, or each tournament's)
                mine_ = [g_ for g_ in order_ if part_[g_] == t_]
                ui.html(h2(t_, right=f"<span style='font-size:13px; color:{ui.MUTED}'>{len(mine_)} series · {plural(sum(g_ in mine_ for g_, _ in own), 'VOD map')}</span>", top=40 if z else 4) + "".join(row_(g_) for g_ in mine_))
            page.stop()
        maps_ = [x["_id"] for x in L.R[g]["maps"] if x["_id"] in ids]; whole = len(maps_) > 1
        pick = S_.get(f"fr_mb_map_{g}")
        pick = S_[f"fr_mb_map_{g}"] = pick if pick in maps_ or pick == "SERIES" and whole else "SERIES" if whole else maps_[0]
        land = bool(S_.pop("_fr_land", False)); film_ = pick in films_
        K.land_here("fr_top_of_series", land and not film_, hold=True)
        st.button("All Series", key="cbback_series", on_click=lambda: S_.__setitem__("fr_mb_series", None))
        K.land_here("fr_top_of_film", land and film_, hold=True)            # straight to a video: all of it on the screen
        ui.screen("fr_map", pick)
        k = K.goers("t", ["SERIES", *maps_], lambda v: S_.__setitem__(f"fr_mb_map_{g}", v))
        ui.html(TV.board(L, dict(L.ms[g], label=f"{L.ms[g]['label']} · {when_[g]}" if docs_[g].get("date") else L.ms[g]["label"]), pick,
                         lambda i: k(L.R[g]["maps"][i]["_id"]) if L.R[g]["maps"][i]["_id"] in maps_ else None, "", films_, k("SERIES") if whole else ""))
        if pick == "SERIES":
            series_overview(sorted((m_ for m_ in ALL if group_of(m_) == g), key=lambda m_: m_["label"] or ""), L.ms[g]["label"])
            page.stop()
        return pick

    if ONLY:
        if EMBED.pick == "SERIES":
            series_overview(ALL, "")
            page.stop()
        mid = EMBED.pick
    else:
        mid = pick_game()
    m = next(x for x in ALL if x["id"] == mid)
    A, B = m["team_a"] or "Team A", m["team_b"] or "Team B"
    names = {"A": A, "B": B}
    tm = dict(m["team"])
    win = m["winner"]
    xr = data.vod_links().get(m["id"])
    cs_, ct_ = st.columns([3.8, 1.2], vertical_alignment="center", gap="small")
    if FILM:
        sec_ = next((x.get("length_sec") for x in (data.load_docs()["matches"] if kind == "league" else data.load_tdocs()["t_matches"]) if x["_id"] == m["id"]), None)
        head_ = (f"<div style='margin-top:24px'><div role='heading' aria-level='2' style='font-size:28px; font-weight:300; line-height:1.15'>{m['map']}</div><div style='font-size:13.5px; color:{ui.MUTED}; margin-top:4px'>"
                 f"Map {(m['label'] or '').split(' · Map ')[-1]} · {MN[m['mode']]} · {m['score_a']}–{m['score_b']}{' · ' + ui.mmss(sec_) if sec_ else ''} · won by {names[win]}</div></div>")
    with cs_:
        ui.html((EMBED.head if ONLY else head_) + short_html(m))
    with ct_:
        ui.html("<style>@media (min-width: 641px) { [class*='st-key-fr_mb_view_'] { width: fit-content !important; margin-left: auto; } }</style>")
        gview = st.segmented_control("View", ["watch", "breakdown"], default="watch" if xr else "breakdown", required=True, key=f"fr_mb_view_{m['id']}",
                                     label_visibility="collapsed", format_func={"watch": "VOD", "breakdown": "Breakdown"}.get) or ("watch" if xr else "breakdown")
    ui.screen("fr_view", gview)
    if gview == "watch":
        if not xr:
            ui.splash("No Video for This Map Yet",
                      "Add its YouTube link (Unlisted is fine) in the Scorekeeper: VOD Results, this map's VOD button, then Save Link. "
                      "The moments to jump to come from this map's VOD results, so use the recording the reader ran on, untrimmed.", "Popcorn's ready, though")
        elif not K.watch(xr, F.watch_moments(m, [x for x in ALL if x["map"] == m["map"] and x["mode"] == m["mode"]]), names, f"mb_watch_{m['id']}", "", 6,
                         story={"T": max(m["seconds"], 1), "lines": F.score_lines(m),
                                "final": ({"A": m["score_a"], "B": m["score_b"]} if m.get("score_a") is not None and m.get("score_b") is not None else None)}):
            K.video(xr, "Video", "This map's recording. Jumping to moments needs a YouTube link; this one plays as it is.", top=28)
        page.stop()

    if ONLY:
        EMBED.board()                   # the map's scoreboard, which the page around this one has
    fg = F.fights([m]); P = fg["players"]
    ks = m["kills"]
    o = {t: int(sum(P.get(p, {}).get("open_k", 0) for p, tt in m["team"].items() if tt == t)) for t in "AB"}
    k_off = {t: int(sum(P.get(p, {}).get("k_off", 0) for p, tt in m["team"].items() if tt == t)) for t in "AB"}
    tr = {t: sum(1 for e in ks if e["vt"] == t and e["traded"]) for t in "AB"}
    run = max([r["n"] for r in fg["runs"]], default=0)
    cA, cB = TEAM_COL["A"], TEAM_COL["B"]
    ui.html(K.kpis_html([(K.pair(k_off["A"], k_off["B"], cA, cB), "Kills"), (K.pair(o["A"], o["B"], cA, cB), "Opening Duels Won"),
                         (K.pair(tr["A"], tr["B"], cA, cB), "Deaths Traded"), (str(run) if run else "—", "Longest Unanswered Run")], size=38)
            + foot(f"{A} first, {B} second, in their team colors."))
    T = max(m["seconds"], 1)
    tv, tt = K.ticks(T)
    TALL = 380                                                # the line charts: tall enough to read swings at a glance
    TEAM_KEY = ui.legend([(ui.swatch(TEAM_COL[t], 18, 3), names[t]) for t in ("A", "B")])

    def score_chart(marks=(), half=None):
        """Each team's score through the map, one line each (the lines draw in left to right as the chart scrolls into view)."""
        L = F.score_lines(m)
        fig = go.Figure()
        for t in ("A", "B"):
            ln = L.get(t) or []
            if ln:
                xs_, ys_ = [], []
                for x, y in ln:                                         # hold the score flat until it next changes (no slope across quiet spells)
                    if xs_ and x - xs_[-1] > 2:
                        xs_.append(x - 1); ys_.append(ys_[-1])
                    xs_.append(x); ys_.append(y)
                xs_.append(T); ys_.append(ys_[-1])
                fig.add_scatter(x=xs_, y=ys_, mode="lines", line=dict(color=TEAM_COL[t], width=3),
                                name=names[t], hovertemplate=f"{names[t]}: %{{y}}<extra></extra>")
        for x in marks:
            fig.add_vline(x=x, line=dict(color=ui.RULE2, width=1, dash="dot"))
        if half is not None:
            fig.add_vline(x=half, line=dict(color=ui.STEEL, width=1.5, dash="dash"))
            fig.add_annotation(x=half, y=1, yref="paper", text="Half", showarrow=False, yanchor="bottom", font=dict(size=12, color=ui.MUTED))
        ui.plotly_layout(fig, height=TALL)
        fig.update_layout(margin=dict(l=8, r=8, t=26, b=8), hovermode="x unified")
        fig.update_xaxes(tickvals=tv, ticktext=tt, range=[0, T])
        axes(fig)
        return fig

    def momentum():
        diff, xs_, ys_, hov = 0, [0], [0], [""]
        ka = kb = 0
        for e_ in ks:
            if e_["kt"] not in ("A", "B"):
                continue
            diff += 1 if e_["kt"] == "A" else -1
            ka += e_["kt"] == "A"; kb += e_["kt"] == "B"
            xs_ += [e_["t"], e_["t"]]; ys_ += [ys_[-1], diff]
            hov += ["", f"{ui.mmss(e_['t'])} · {e_['k']} killed {e_['v'] or '?'}<br>Kills {ka}–{kb}"]
        xs_.append(T); ys_.append(diff); hov.append("")
        fig = go.Figure()
        fig.add_scatter(x=xs_, y=[max(v, 0) for v in ys_], mode="lines", line=dict(width=0), fill="tozeroy", fillcolor=ui.rgba(TEAM_COL["A"], 0.85), hoverinfo="skip", showlegend=False)
        fig.add_scatter(x=xs_, y=[min(v, 0) for v in ys_], mode="lines", line=dict(width=0), fill="tozeroy", fillcolor=ui.rgba(TEAM_COL["B"], 0.85), hoverinfo="skip", showlegend=False)
        fig.add_scatter(x=xs_, y=ys_, mode="lines", line=dict(color=ui.INK, width=1), hovertext=hov, hoverinfo="text", showlegend=False)
        for mk_ in m["multi"]:
            if mk_["kills"] >= 3:
                fig.add_annotation(x=mk_["t"], y=0, text=f"{mk_['player']} ×{mk_['kills']}", showarrow=False, yshift=-16 if m["team"].get(mk_["player"]) == "B" else 16,
                                   font=dict(size=11, color=ui.INK), bgcolor=ui.rgba(ui.BG, .86), borderpad=2)
        if m["mode"] == "HP":
            for h in F.hills(m)[1:]:
                fig.add_vline(x=h["t0"], line=dict(color=ui.RULE2, width=1, dash="dot"))
        lim = max(abs(min(ys_)), abs(max(ys_)), 3) + 2
        ui.plotly_layout(fig, height=TALL)
        fig.add_hline(y=0, line=dict(color=ui.STEEL, width=1))
        fig.update_xaxes(tickvals=tv, ticktext=tt, range=[0, T], showgrid=False)
        step = max(2, int(round(lim / 3 / 2)) * 2)
        yv = [v for v in range(-lim, lim + 1) if v % step == 0 and abs(v) < lim]
        fig.update_yaxes(range=[-lim, lim], zeroline=False, tickvals=yv, ticktext=[("Even" if v == 0 else f"+{abs(v)}") for v in yv])
        axes(fig)
        for y_, txt in ((1, f"▲ {A} Ahead"), (0, f"▼ {B} Ahead")):   # which way is which, inside the chart's top and bottom edges
            fig.add_annotation(xref="paper", yref="paper", x=0.01, y=y_, xanchor="left", yanchor="top" if y_ else "bottom", yshift=-4 if y_ else 4,
                               showarrow=False, text=txt, font=dict(size=12, color=ui.MUTED))
        return fig

    # ---------------------------------------------------------------- the breakdown's views, one at a time from a menu
    hp_, snd_, hj_ = m["mode"] == "HP", m["mode"] == "SND", m["mode"] == "HJ" and bool(m.get("hj"))
    items = []
    if hp_:
        items += [("Story", "Score"), ("Story", "Kill Momentum"), ("Objective", "Hill by Hill"), ("Objective", "Who Held the Hill"),
                  ("Objective", "Hill Control"), ("Objective", "Hill Time Over the Map")]
    if snd_:
        items += [("Story", "Kill Timeline"), ("Objective", "Round by Round")]
    if hj_:
        items += [("Story", "Score"), ("Story", "Tug of War"), ("Objective", "Plants")]
    if m["mode"] in ("HP", "HJ"):
        items.append(("Objective", "Spawns"))
    items += [("Players", "Head to Head Kills"), ("Players", "Weapons"), ("Map", "Heatmaps")]
    ui.html("<div style='height:28px'></div>")

    @K.part
    def breakdown_views():
        _v, _b = K.explorer(f"fr_mbx_{m['mode']}", items, title="Breakdown")
        with _b:
            if hp_:
                hl = F.hills(m)
                hm = {(id(m_), h_["n"]): c for c in F.hill_map(ALL, m["map"]) for m_, h_ in c["ups"]}
                if _v == "Score":
                    ui.html(h2("Score") + K.read(R.score(m, names)) + intro("Dotted lines: a new hill comes up."))
                    fig_gap(); plot(score_chart([h["t0"] for h in hl[1:]])); ui.html(TEAM_KEY)
                elif _v == "Kill Momentum":
                    ui.html(h2("Kill Momentum") + K.read(R.swing(m, names)) + intro(f"{A}'s kills minus {B}'s through the map."))
                    fig_gap(); plot(momentum())
                    ui.html(ui.legend([(ui.swatch(TEAM_COL["A"], 14, 10), f"{A} ahead in kills"), (ui.swatch(TEAM_COL["B"], 14, 10), f"{B} ahead in kills")]))
                elif _v == "Hill by Hill":
                    if hl:
                        cells = ""
                        for i, h in enumerate(hl):
                            c = hm.get((id(m), h["n"]))
                            hname = c["name"] if c else f"Hill {h['p']}"
                            tie = h["winner"] is None
                            bg = TEAM_COL[h["winner"]] if not tie else "transparent"
                            fgc = ui.on(bg) if not tie else ui.INK
                            joined = h["joined"] and h["p"] != 1
                            note_ = ("The recording joined this hill part-way through" if h["joined"] else
                                     f"The game ended {ui.mmss(h['t1'] - h['t0'])} into this hill" if h.get("cut") else "")
                            tp = ui.tip(f"{hname} · from {ui.mmss(h['t0'])}", f"{A}: {h['a']} points", f"{B}: {h['b']} points",
                                        ("Won by " + names[h["winner"]]) if not tie else "Tied", note_, align="l" if i < 3 else "r" if i > len(hl) - 4 else "")
                            tied_lab = "<div style='font-size:10px; letter-spacing:.6px; text-transform:uppercase; margin-top:2px'>Tied</div>" if tie else ""
                            cells += (f"<div class='cb-tap cb-cellin' tabindex='0' style='animation-delay:{.1 + i * .05:.2f}s; min-width:0; padding:10px 4px; "
                                      f"text-align:center; background:{bg}; color:{fgc}; {'opacity:.75;' if joined else ''}"
                                      f"{'border:1.5px dashed ' + ui.STEEL + '; box-sizing:border-box;' if tie else ''}'><div style='font-size:13px; font-weight:600'>{hname}</div>"
                                      f"<div class='cbn' style='font-size:12px; opacity:.85; margin-top:2px'>{h['a']}–{h['b']}</div>"
                                      f"{tied_lab}{tp}</div>")
                        tot_a, tot_b = sum(h["a"] for h in hl), sum(h["b"] for h in hl)
                        ui.html(h2("Hill by Hill") + intro("Colored by the team that scored more on it.",
                                                           f"P1 is the map's first hill. {MAPS_AT} shows where each one is.")
                                + f"<div style='display:grid; grid-template-columns:repeat(auto-fill, minmax(66px, 1fr)); gap:3px; margin-top:{FIG_TOP - 4}px'>{cells}</div>"
                                + ui.legend([(ui.swatch(TEAM_COL["A"], 14, 10), A), (ui.swatch(TEAM_COL["B"], 14, 10), B),
                                             (ui.swatch("transparent", 14, 10, border=f"1.5px dashed {ui.STEEL}"), "Tied")])
                                + foot(f"Hills add up to {tot_a}–{tot_b}" + (" (the final score)." if (tot_a, tot_b) == (m["score_a"], m["score_b"]) else
                                                                             ": the recording started after some points were scored.")))
                elif _v == "Who Held the Hill":
                    hold = F.hill_holds(m)
                    if hold and any(h_["parts"] for h_ in hold):
                        CONT = f"repeating-linear-gradient(135deg, {TEAM_COL['A']} 0 4px, {TEAM_COL['B']} 4px 8px)"
                        rows_ = ""
                        for i, h_ in enumerate(hold):
                            c = hm.get((id(m), h_["n"]))
                            span_ = max(h_["t1"] - h_["t0"], 1.0)
                            segs, last = "", h_["t0"]
                            held = {"A": 0.0, "B": 0.0, "C": 0.0, "N": 0.0}
                            for a_, b_, st_ in h_["parts"]:
                                if a_ > last + 0.5:                         # not read: a gap
                                    segs += f"<div style='flex:{a_ - last:.2f} 1 0'></div>"
                                bg_ = TEAM_COL.get(st_) or (CONT if st_ == "C" else ui.TRACK)
                                segs += f"<div class='cb-gx' style='flex:{b_ - a_:.2f} 1 0; background:{bg_}; animation-delay:{.1 + i * .04:.2f}s'></div>"
                                held[st_] = held.get(st_, 0) + (b_ - a_); last = b_
                            if h_["t1"] > last + 0.5:
                                segs += f"<div style='flex:{h_['t1'] - last:.2f} 1 0'></div>"
                            tip_ = ui.tip(f"{c['name'] if c else 'Hill'} · {ui.mmss(h_['t0'])}", f"{A} held it {ui.mmss(held['A'])}", f"{B} held it {ui.mmss(held['B'])}",
                                          f"Contested {ui.mmss(held['C'])} · nobody on it {ui.mmss(held['N'])}", f"Points {h_['a']}–{h_['b']}", align="l")
                            rows_ += (f"<div class='cb-tap fr-wh' tabindex='0' style='display:grid; grid-template-columns:72px minmax(0,1fr) 64px; align-items:center; gap:10px; min-height:30px'>"
                                      f"<span style='font-size:13px; font-weight:600'>{c['name'] if c else 'Hill'} <span style='font-weight:400; color:{ui.MUTED}'>{ui.mmss(h_['t0'])}</span></span>"
                                      f"<div style='display:flex; height:14px; width:{min(100, 100 * span_ / F.HILL_SEC):.0f}%; background:transparent; "
                                      f"outline:1px solid {ui.RULE}'>{segs}</div>"
                                      f"<span class='cbn' style='text-align:right; font-size:13px'>{h_['a']}–{h_['b']}</span>{tip_}</div>")
                        ui.html(h2("Who Held the Hill") + intro("",
                                                                "A Gap: the hill's marker couldn't be read.")
                                + f"<div style='margin-top:{FIG_TOP - 6}px'>{rows_}</div>"
                                + "<style>@media (max-width: 640px) { .fr-wh { grid-template-columns: 60px minmax(0,1fr) 42px !important; gap: 6px !important; } }</style>"
                                + ui.legend([(ui.swatch(TEAM_COL["A"], 14, 10), f"{A} holding"), (ui.swatch(TEAM_COL["B"], 14, 10), f"{B} holding"),
                                             (f"<span style='display:inline-block; width:14px; height:10px; background:{CONT}'></span>", "Contested"),
                                             (ui.swatch(ui.TRACK, 14, 10), "Nobody on it")])
                                + foot("Right: the points each team scored on it."))
                elif _v == "Hill Control":
                    hill_tables([m], m["map"], tm)
                elif _v == "Hill Time Over the Map":
                    lines = {p: (m["lines"].get(p) or {}).get("c4") or [] for p in m["team"]}
                    if any(lines.values()):
                        ui.html(h2("Hill Time Over the Map") + intro(
                                                                     "Lines start where the recording did."))
                        have = [p for p in sorted(m["team"], key=lambda p: (m["team"][p], p)) if lines[p]]
                        ui.html("<div style='height:12px'></div>")
                        shown = st.pills("Players", have, selection_mode="multi", default=have, key=f"mb_ht_{m['id']}", label_visibility="collapsed") or have
                        fig = go.Figure()
                        for p in sorted(m["team"], key=lambda p: (m["team"][p], p)):
                            ln = lines[p]
                            if not ln or p not in shown:
                                continue
                            t = m["team"][p]
                            fig.add_scatter(x=[x for x, _ in ln] + [T], y=[y for _, y in ln] + [ln[-1][1]], mode="lines", name=p,
                                            line=dict(color=TEAM_COL[t], width=2.5, dash=K.DASH[sorted(x for x in m["team"] if m["team"][x] == t).index(p) % 4]),
                                            hovertemplate=f"{p}: %{{customdata}}<extra></extra>", customdata=[ui.mmss(y) for _, y in ln] + [ui.mmss(ln[-1][1])])
                        ui.plotly_layout(fig, height=TALL)
                        fig.update_layout(hovermode="x unified")
                        fig.update_xaxes(tickvals=tv, ticktext=tt, range=[0, T])
                        top_ = max((ln[-1][1] for ln in lines.values() if ln), default=60)
                        yt = list(range(0, int(top_) + 31, 30 if top_ <= 150 else 60))
                        fig.update_yaxes(tickvals=yt, ticktext=[ui.mmss(v) for v in yt])
                        axes(fig)
                        fig_gap(); plot(fig)
                        lk = {"solid": "", "dot": "1 3", "dash": "6 3", "dashdot": "6 3 1 3"}
                        ui.html(ui.legend([(f"<svg width='22' height='6' style='vertical-align:middle'><line x1='0' y1='3' x2='22' y2='3' stroke='{TEAM_COL[m['team'][p]]}' "
                                            f"stroke-width='2.5' stroke-dasharray='{lk[K.DASH[sorted(x for x in m['team'] if m['team'][x] == m['team'][p]).index(p) % 4]]}'/></svg>", p)
                                           for p in sorted(m["team"], key=lambda p: (m["team"][p], p)) if lines[p] and p in shown]))
            elif snd_:
                rnds = F.snd([m])["maps"].get(m["id"], [])
                order = sorted(m["team"], key=lambda p: (m["team"][p], p))
                fig = go.Figure()
                x = 0; bands = []
                sx, sy = [], []
                for r in rnds:
                    x0 = x
                    for e_ in r["kills"]:
                        if not (e_["k"] or e_["v"]):
                            continue
                        x += 1
                        if e_["k"] and e_["v"]:
                            sx += [x, x, None]; sy += [e_["k"], e_["v"], None]
                        if e_["v"]:
                            fig.add_scatter(x=[x], y=[e_["v"]], mode="markers", showlegend=False, hoverinfo="skip",
                                            marker=dict(symbol="x-thin", size=11, color=TEAM_COL[e_["vt"]], line=dict(color=TEAM_COL[e_["vt"]], width=2.5)))
                        if e_["k"]:
                            fig.add_scatter(x=[x], y=[e_["k"]], mode="markers", showlegend=False,
                                            hovertext=[f"Round {r['n']} · {ui.mmss(e_['t'] - r['t0'])} in · {e_['k']} killed {e_['v'] or '?'}"], hoverinfo="text",
                                            marker=dict(size=12, color=TEAM_COL[e_["kt"]], line=dict(color=ui.BG, width=1.5)))
                    x += 1.6
                    bands.append((r, x0 + 0.4, x - 1.0))
                fig.add_scatter(x=sx, y=sy, mode="lines", line=dict(color=ui.RULE2, width=1.2), hoverinfo="skip", showlegend=False)
                fig.data = (fig.data[-1],) + fig.data[:-1]                                      # the joining lines under the dots
                won_sits = {r["n"]: [s_ for s_ in r["situations"] if s_["won"] and s_["vs"] >= 2] for r in rnds}       # only the clutches that came off (1v2 or more)
                long_n, short_n = [], []
                for i, (r, a0, a1) in enumerate(bands):
                    w = r["winner"]
                    fig.add_vrect(x0=a0, x1=a1, fillcolor=ui.rgba(TEAM_COL[w], 0.10), line_width=0, layer="below")
                    fig.add_shape(type="line", x0=a0, x1=a1, y0=1.0, y1=1.0, yref="paper", line=dict(color=TEAM_COL[w], width=5))
                    fig.add_annotation(x=(a0 + a1) / 2, y=1.0, yref="paper", yshift=8, text=f"R{r['n']}", showarrow=False, yanchor="bottom",
                                       font=dict(size=12, color=ui.INK))
                    for s_ in won_sits[r["n"]]:                                 # ring the clutching player's row in this round
                        if s_["player"] in order:
                            yi = len(order) - 1 - order.index(s_["player"])
                            fig.add_shape(type="rect", x0=a0 - 0.15, x1=a1 + 0.15, y0=yi - 0.38, y1=yi + 0.38,
                                          line=dict(color=TEAM_COL[s_["team"]], width=2), fillcolor=ui.rgba(TEAM_COL[s_["team"]], 0.10))
                    notes = [(f"1v{s_['vs']} Clutch", True, f"{s_['player']} won a 1v{s_['vs']}") for s_ in won_sits[r["n"]]]
                    if r["plant"]:
                        notes.insert(0, (f"◆ {r['plant']}", False, f"Planted at {r['plant']}" + (f" by {r['planter']}" if r.get("planter") else "")))
                    for j, (nt, won_, hv) in enumerate(notes):
                        for txt in ((nt, nt.replace(" Clutch", "")) if won_ else (nt,)):        # the short one is the phone's (see kt_css)
                            fig.add_annotation(x=(a0 + a1) / 2, y=0, yref="paper", yshift=-24 - 15 * j, text=txt, showarrow=False, yanchor="top", hovertext=hv,
                                               font=dict(size=11, color=ui.INK if won_ else ui.MUTED))
                            if won_:
                                (long_n if txt == nt else short_n).append(len(fig.layout.annotations) - 1)
                pick_ = lambda ns: ", ".join(f".st-key-fr_kt .annotation[data-index='{i_}']" for i_ in ns)  # noqa: E731
                kt_css = (f"<style>@media (min-width: 641px) {{ {pick_(short_n)} {{ display: none; }} }} @media (max-width: 640px) {{ {pick_(long_n)} {{ display: none; }} }}</style>"
                          if long_n else "")
                extra = max([len(won_sits[r["n"]]) + bool(r["plant"]) for r in rnds], default=0)
                ui.plotly_layout(fig, height=110 + 52 * len(order) + 15 * extra)
                fig.update_layout(margin=dict(l=8, r=8, t=40, b=30 + 15 * extra))
                fig.update_xaxes(visible=False, range=[0, x])
                fig.update_yaxes(categoryorder="array", categoryarray=list(reversed(order)), showgrid=True, gridcolor=ui.TRACK)
                axes(fig, x=False)
                if _v == "Kill Timeline":
                    ui.html(h2("Kill Timeline") + intro("Top Bar: the round's winner.",
                                                        "Dot: the killer. ×: the player killed. A line joins them.",
                                                        "A boxed row is a clutch won (1v2 or more). ◆: the site planted."))
                    fig_gap()
                    with st.container(key="fr_kt"):
                        if kt_css:
                            st.html(kt_css)
                        plot(fig)
                    ui.html(ui.legend([(ui.swatch(TEAM_COL["A"], 10, 10, True), A), (ui.swatch(TEAM_COL["B"], 10, 10, True), B), ("", "● Killer · × Killed")]))
                elif _v == "Round by Round":
                    body = []
                    for r in rnds:
                        fb = r["fb"]
                        cl = "; ".join(f"{s_['player']} 1v{s_['vs']}" for s_ in won_sits[r["n"]]) or "—"
                        body.append([str(r["n"]), {"v": f"{ui.swatch(TEAM_COL[r['winner']], 10, 10)} {names[r['winner']]}", "w": 600},
                                     f"{fb['k']} → {fb['v']}" if fb else "—", (f"Site {r['plant']}" + (f" · {r['planter']}" if r["planter"] else "")) if r["plant"] else "—",
                                     cl, ui.mmss(r["t1"] - r["t0"])])
                    ui.html(h2("Round by Round") + intro("Clutch: a last player standing who won it against two or more.")
                            + f"<div style='margin-top:{FIG_TOP - 14}px'>"
                            + ui.table([("Round", "right"), ("Won By", "left"), ("First Blood", "left"), ("Plant", "left"), ("Clutch", "left"), ("Length", "right")],
                                       body, min_width=720, cls="cb-fit") + "</div>")
            elif hj_:
                h = m["hj"]
                half = F.halftime(m)
                if _v == "Score":
                    ui.html(h2("Score") + K.read(R.score(m, names)) + intro("Dashed line: half time."))
                    fig_gap(); plot(score_chart(half=half)); ui.html(TEAM_KEY)
                elif _v == "Tug of War":
                    sx, sy = [], []
                    buck = {}
                    for t_, p_, _w in h["track"]:                                   # every 2 seconds, the middle reading: quick flicks don't clutter it
                        buck.setdefault(int(t_ // 2) * 2, []).append(p_)
                    for sec in sorted(buck):
                        v = sorted(buck[sec])[len(buck[sec]) // 2]
                        if sx and sx[-1] is not None and sec - sx[-1] > 4:
                            sx.append(None); sy.append(None)
                        sx.append(sec); sy.append(round((v - 0.5) * 200))
                    fig = go.Figure()
                    fig.add_shape(type="rect", xref="paper", x0=0, x1=1, y0=0, y1=100, fillcolor=ui.rgba(TEAM_COL["A"], 0.07), line_width=0, layer="below")
                    fig.add_shape(type="rect", xref="paper", x0=0, x1=1, y0=-100, y1=0, fillcolor=ui.rgba(TEAM_COL["B"], 0.10), line_width=0, layer="below")
                    fx, fy = [], []
                    for i, (x_, v) in enumerate(zip(sx, sy)):
                        if i and x_ is not None and fx and fx[-1] is not None and v * fy[-1] < 0:
                            x0_, v0_ = fx[-1], fy[-1]
                            fx.append(x0_ + (x_ - x0_) * v0_ / (v0_ - v)); fy.append(0)
                        fx.append(x_); fy.append(v)
                    gx, gy = [], []
                    for i, (x_, v) in enumerate(zip(fx, fy)):
                        if x_ is None:
                            if gx:
                                gx.append(gx[-1]); gy.append(0)
                            continue
                        if i and fx[i - 1] is None:
                            gx.append(x_); gy.append(0)
                        gx.append(x_); gy.append(v)
                    fig.add_scatter(x=gx, y=[max(v, 0) for v in gy], mode="lines", line=dict(width=0), fill="tozeroy",
                                    fillcolor=ui.rgba(TEAM_COL["A"], 0.30), hoverinfo="skip", showlegend=False)
                    fig.add_scatter(x=gx, y=[min(v, 0) for v in gy], mode="lines", line=dict(width=0), fill="tozeroy",
                                    fillcolor=ui.rgba(TEAM_COL["B"], 0.40), hoverinfo="skip", showlegend=False)
                    fig.add_scatter(x=fx, y=fy, mode="lines", line=dict(color=ui.INK, width=1.6), connectgaps=False, showlegend=False,
                                    hovertext=[("" if x_ is None else f"{ui.mmss(x_)} · " + ("in the middle" if v == 0 else f"{abs(v)}% of the way to {B if v > 0 else A}'s station"))
                                               for x_, v in zip(fx, fy)], hoverinfo="text")
                    for t in ("A", "B"):
                        pp = [p for p in h["plants"] if p.get("team") == t]
                        if pp:
                            fig.add_scatter(x=[p["t"] for p in pp], y=[94 if t == "A" else -94] * len(pp), mode="markers", showlegend=False,
                                            marker=dict(symbol="triangle-down" if t == "A" else "triangle-up", size=13, color=TEAM_COL[t], line=dict(color=ui.BG, width=1)),
                                            hovertext=[f"{ui.mmss(p['t'])} · {p.get('player') or '?'} " + ("dunked" if p.get("how") == "dunk" else "threw it in")
                                                       + (f" · {p['points']} points uploaded" if p.get("points") is not None else "") for p in pp], hoverinfo="text")
                    if half is not None:
                        fig.add_vline(x=half, line=dict(color=ui.STEEL, width=1.5, dash="dash"))
                        fig.add_annotation(x=half, y=1, yref="paper", text="Half", showarrow=False, yanchor="bottom", font=dict(size=12, color=ui.MUTED))
                    ui.plotly_layout(fig, height=TALL)
                    fig.update_layout(margin=dict(l=8, r=8, t=26, b=8))
                    fig.add_hline(y=0, line=dict(color=ui.STEEL, width=1))
                    fig.update_xaxes(tickvals=tv, ticktext=tt, range=[0, T], showgrid=False)
                    fig.update_yaxes(range=[-124, 124], zeroline=False, tickvals=[0], ticktext=["Middle"], showgrid=False)
                    for y_, txt in ((1, f"▲ {B}'s Station"), (0, f"▼ {A}'s Station")):     # named inside the chart, as Kill Momentum names who's ahead
                        fig.add_annotation(xref="paper", yref="paper", x=0.01, y=y_, xanchor="left", yanchor="top" if y_ else "bottom", yshift=-2 if y_ else 2,
                                           showarrow=False, text=txt, font=dict(size=12, color=ui.MUTED))
                    axes(fig)
                    ui.html(h2("Tug of War") + intro(
                                                     f"Up: {A} pushing toward {B}'s station.",
                                                     f"Down: {B} pushing toward {A}'s station.",
                                                     "▼ ▲: a plant."))
                    fig_gap(); plot(fig)
                    ui.html(ui.legend([(ui.swatch(ui.rgba(TEAM_COL["A"], .5), 14, 10), f"{A} pushing"), (ui.swatch(ui.rgba(TEAM_COL["B"], .6), 14, 10), f"{B} pushing"),
                                       (f"<span style='color:{TEAM_COL['A']}'>▼</span>", f"{A} plant"), (f"<span style='color:{TEAM_COL['B']}'>▲</span>", f"{B} plant"),
                                       (ui.swatch(ui.STEEL, 14, 2), "Half time")]))
                elif _v == "Plants":
                    body = [[ui.mmss(p["t"]), {"v": f"<span style='white-space:nowrap'>{ui.swatch(TEAM_COL.get(p.get('team'), ui.STEEL), 10, 10)} {p.get('player') or '?'}</span>", "w": 600},
                             "Dunk" if p.get("how") == "dunk" else "Thrown In" if p.get("how") else "—", "—" if p.get("points") is None else str(p["points"]),
                             (f"Cleared by {p['cleared_by']}" + (f" (with {', '.join(p['also_clearing'])})" if p.get("also_clearing") else "")) if p.get("cleared_by")
                             else (p.get("ended") or "").title() or "—"] for p in h["plants"]]
                    if body:
                        ui.html(h2("Plants")
                                + f"<div style='margin-top:{FIG_TOP - 14}px'>"
                                + ui.table([("Time", "right"), ("Player", "left"), ("How", "left"), ("Points Uploading", "right"), ("Ended", "left")], body, min_width=600, cls="cb-fit") + "</div>")
            if _v == "Spawns":
                V.spawn_section(ALL, [m], m["map"], m["mode"], True, names, only=m["id"], key=f"mb_{m['id']}")
            elif _v == "Head to Head Kills":
                PL = sorted(m["team"], key=lambda p: (m["team"][p], -P.get(p, {}).get("kills", 0)))
                PA, PB = [p for p in PL if m["team"][p] == "A"], [p for p in PL if m["team"][p] == "B"]
                ui.html(h2("Head to Head Kills") + intro("Big Number: the kills by the player on the left on the player above.",
                                                          "Small Number: every kill between the two, either way.",
                                                          f"{K.strong()} cells: the player on the left wins that matchup.")
                        + K.h2h_grid(PA, fg["h2h"], tm, fg["open_h2h"], team=m["team"], OL=fg["open_l2h"], CL=PB))
            elif _v == "Weapons":
                weapon_section([m], sorted(m["team"], key=lambda p: (m["team"][p], p)), tm, key=f"mb_w_{m['id']}", top=56, one_game=True)
                if m.get("team_kills"):
                    ui.html(ui.note("Team kills: " + "; ".join(f"{ui.mmss(t_['t'])} {t_['k'] or '?'} killed teammate {t_['v'] or '?'}"
                                                               + (f" ({F.GUN_NAMES.get(t_['w'], t_['w'])})" if t_.get("w") else "") for t_ in m["team_kills"])
                                    + ". They count as the teammate's death and nobody's kill, as on the scoreboard.", 10, 13))
            elif _v == "Heatmaps":
                mates = [x for x in ALL if x["map"] == m["map"] and x["mode"] == m["mode"]]
                K.overlay([m], m["map"], f"mb_{m['id']}", names, hills=F.hill_map(mates, m["map"]) if m["mode"] == "HP" else None,
                          sites=F.site_spots(mates, m["map"]) if m["mode"] == "SND" else None)
        K.explored()