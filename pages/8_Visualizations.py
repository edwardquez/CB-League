"""Visualizations: pick a season, then Traditional (from the scoreboards) or Advanced (from the match VODs).

This file is the way in: the season cards, the two halves and their tabs. The figures are drawn by cbl/views/traditional.py,
cbl/views/film.py and pages/7_Maps_&_Modes.py (see cbl/ui/embed.py)."""
from collections import Counter
from html import escape

import streamlit as st

from cbl import data
from cbl.ui import embed, film_kit as K, find, page, styles as ui

HALVES = {"trad": "Traditional", "adv": "Advanced"}
TRAD = {"value": "Value", "slaying": "Slaying", "objective": "Objective", "form": "Form & Clutch", "h2h": "Teammates & Opponents", "maps": "Maps & Modes"}
ADV = {"players": "Tendencies", "scout": "Player", "h2h": "Head to Head", "maps": "Maps & Modes"}
MN = {"HP": "Hardpoint", "SND": "SnD", "OVL": "Overload", "HJ": "Hijack"}
WHOLE = ("SnD Overview", "Hijack Overview")          # (in Tendencies these two are rows of their own, and only under their mode)
S = st.session_state

page.start("Visualizations")

# ---------------------------------------------------------------- links from other pages come straight to the right place
qp = st.query_params
if qp.get("season") in [v for v, _ in data.season_options(True)]:
    S["season"] = S["_pick_season"] = qp["season"]; S["_vn_in"] = True
if "season" in qp:
    del st.query_params["season"]
if any(k in qp for k in ("scout", "h2h", "onmap")) or qp.get("view") == "advanced":       # (the Film Room part reads the first three)
    S["_vn_in"] = True; S["_kept_vn_half"] = "adv"; S.pop("vn_half", None)
if to_ := {"maps": "maps", "value": "value", "objective": "objective", "teammates": "h2h"}.get(qp.get("view")):       # (maps: Maps & Modes' old address; the others: the Players page's links)
    S["_vn_in"] = True; S["_kept_vn_half"] = "trad"; S["_kept_vn_trad"] = to_; S.pop("vn_half", None); S.pop("vn_trad", None)
if "view" in qp:
    del st.query_params["view"]


# ---------------------------------------------------------------- first: which season
def _enter(season):
    S["season"] = season; S["_pick_season"] = season; S["_vn_in"] = True


def _leave():
    S["_vn_in"] = False


def season_cards():
    """One card a season, newest first, then every season together. The picture is the season's most played map."""
    meta = {m["id"]: m for m in data.vod_targets()}
    film = Counter(v.get("title") for v in data.vod_index() if v["_id"] in meta and meta[v["_id"]]["kind"] == "league")
    ts = data.titles()
    out = []
    for sid, _ in data.season_options(True):
        e = data.engine(page.title_id(sid))
        top = [] if e.empty else list(e.maps["map"].value_counts().index)
        if sid == "ALL":            # the most played map of each season, side by side
            top = [t for t in (x[2][0] if x[2] else None for x in out) if t]
        out.append((sid, e, top, sum(film.values()) if sid == "ALL" else film.get(sid, 0), ts.get(sid, {})))
    return out


if not S.get("_vn_in"):
    ui.screen("vn", "cards")
    st.html(f"""<style>
[class*="st-key-vn_pick_"] {{ position: relative; gap: 0 !important; height: 100%; }}
[class*="st-key-vn_pick_"] [data-testid="stElementContainer"]:has([data-testid="stButton"]) {{ position: absolute; inset: 0; z-index: 3; margin: 0 !important; width: 100% !important; height: 100%; }}
[class*="st-key-vn_pick_"] [data-testid="stButton"], [class*="st-key-vn_pick_"] [data-testid="stButton"] button {{ width: 100%; height: 100%; }}
[class*="st-key-vn_pick_"] [data-testid="stButton"] button {{ opacity: 0; cursor: pointer; }}
.vn-c {{ background: {ui.PANEL}; border: 1px solid {ui.RULE}; transition: border-color .2s, transform .2s; }}
[class*="st-key-vn_pick_"]:hover .vn-c {{ border-color: {ui.INK}; transform: translateY(-3px); }}
[class*="st-key-vn_pick_"]:has(button:focus-visible) .vn-c {{ outline: 2px solid {ui.INK}; outline-offset: 2px; }}
.vn-p {{ display: flex; gap: 2px; aspect-ratio: 16 / 9; overflow: hidden; }}
.vn-p > * {{ flex: 1 1 0; min-width: 0; width: 100% !important; height: 100%; aspect-ratio: auto !important; object-fit: cover; }}
.vn-t {{ padding: 20px 20px 8px; }}
.vn-n {{ font-size: 28px; font-weight: 300; line-height: 1.12; margin-top: 8px; }}
.vn-r {{ display: flex; justify-content: space-between; gap: 12px; padding: 10px 0; border-top: 1px solid {ui.RULE}; font-size: 13.5px; }}
/* less room than three cards need (a tablet with the menu open): one under the other, the picture beside the words; a phone: above them */
.st-key-vn_cards {{ container: vncards / inline-size; }}
@container vncards (max-width: 760px) {{
  .st-key-vn_cards [data-testid="stHorizontalBlock"] {{ flex-direction: column !important; gap: 14px !important; }}
  .st-key-vn_cards [data-testid="stColumn"] {{ width: 100% !important; flex: none !important; min-width: 0 !important; }}
  .st-key-vn_cards [data-testid="stColumn"] + [data-testid="stColumn"] {{ margin-top: 16px; }}
  .vn-c {{ display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr); }} .vn-p {{ aspect-ratio: auto; height: 100%; position: relative; }}
}}
@container vncards (max-width: 480px) {{
  .vn-c {{ display: block; }} .vn-p {{ aspect-ratio: 16 / 7; height: auto; }} .vn-t {{ padding: 16px 16px 6px; }} .vn-n {{ font-size: 25px; }}
}}
</style>""")
    ui.html(ui.eyebrow("CB League") + ui.h1("Visualizations")
            + f"<div style='display:flex; justify-content:space-between; align-items:baseline; gap:6px 16px; flex-wrap:wrap; margin-top:44px; padding-bottom:8px; border-bottom:2px solid {ui.INK}'>"
              f"<div role='heading' class='cb-h2' style='font-weight:300; font-size:34px'>Pick a Season</div></div><div style='height:20px'></div>")
    with st.container(key="vn_cards"):
        cols = st.columns(len(data.season_options(True)), gap="medium")
    for c, (sid, e, top, vods, cfg) in zip(cols, season_cards()):
        with c, st.container(key=f"vn_pick_{sid}"):
            name = "All Time" if sid == "ALL" else cfg.get("name", sid)
            pics = "".join(ui.img_tag(m, "card") for m in (top if sid == "ALL" else top[:1])) or f"<div style='background:{ui.TRACK}'></div>"
            n_s, n_m = (0, 0) if e.empty else (len(e.series), len(e.maps))
            quiet = f"color:{ui.MUTED}"
            ui.html(f"<div class='cb-rise vn-c'><div class='vn-p'>{pics}</div><div class='vn-t'>"
                    + ui.eyebrow("Every title" if sid == "ALL" else str(cfg.get("year", ""))) + f"<div class='vn-n'>{escape(name)}</div>"
                    f"<div style='font-size:13.5px; {quiet}; margin:6px 0 18px'>{f'{n_s} series · {n_m} maps · {len(e.players)} players' if n_s else 'No games yet'}</div>"
                    f"<div class='vn-r'><span style='font-weight:600'>Traditional</span><span style='{quiet}'>{f'{n_m} maps' if n_m else 'After the first series'}</span></div>"
                    f"<div class='vn-r'><span style='font-weight:600{'' if vods else '; ' + quiet}'>Advanced</span><span style='{quiet}'>{f'{vods} maps with a VOD' if vods else 'No VODs'}</span></div>"
                    "</div></div>")
            st.button(f"Open {name}", key=f"vn_go_{sid}", on_click=_enter, args=(sid,))
    page.stop()


# ---------------------------------------------------------------- then: the two halves
def _swapped():
    """On Maps & Modes the switch stays on Maps & Modes, and on the same mode; any other tab, each half is where it was left."""
    now = S.get("vn_half")
    here, there, a, b = ("trad", "adv", "mm_mode", "frm_mode") if now == "adv" else ("adv", "trad", "frm_mode", "mm_mode")
    if S.get(f"_kept_vn_{here}") == "maps":
        S[f"_kept_vn_{there}"] = "maps"
        if S.get(a):
            S[b] = S[a]


def everything(sid) -> list:
    """Every figure there is for this season, for the search box: what it's called, where it is, and how to open it."""
    e = data.engine(page.title_id(sid)); out = []
    if e.empty:
        return out
    def trad(tab, *names, **to):
        out.extend(find.entry(n, f"Traditional › {TRAD[tab]}", f"h:{n.replace('SnD Maps', 'Search and Destroy Maps')}", {"half": "trad", "tab": tab, **to}) for n in names)
    played = [m for m in MN if m in set(e.maps["mode"])]; fin = e.finishing_frame()
    trad("value", "Percentile Rankings", "Playstyle", "MAR Race")
    trad("slaying", "Kills per Map", "K/D in Wins vs Losses", "Consistency · Kills per Map", *(["Finishing · Kills vs Damage"] if not fin.empty else []), "Fight Profile", "Kills vs Deaths")
    trad("objective", *(n for m, col, n in (("HP", "hill", "Hill Time vs K/D"), ("HP", "cont", "Time on the Hill"), ("SND", "fb", "First Bloods vs First Deaths"), ("HJ", "hjp", "Plants vs K/D"), ("OVL", "ovl", "Scoring vs Stopping")) if col in (t_ := e.standings(m)) and t_[col].notna().any()))
    trad("form", "Form by Month", "Who Steps Up"); trad("h2h", "Teammate Chemistry", "Player vs Player")
    for m in played:
        trad("maps", f"{MN[m]} Maps", mode=m)
    trad("maps", "Rivalry Record by Map", "Who Plays Each Map Best")

    film = film_modes(sid)
    if film:
        def adv(tab, views, key, at, words="", **to):
            for g, v, *m_ in views:
                fit = [m for m in (m_[0] if m_ else film) if m in film]
                if fit:
                    deep = MN[fit[0]] if tab == "maps" and len(m_[0]) == 1 else "" if tab == "maps" else g
                    out.append(find.entry(v, f"Advanced › {at}" + (f" › {deep}" if deep and deep != v else ""), f"x:{key}|{g}|{v}", {"half": "adv", "tab": tab, "view": (g, v), "modes": fit, **to}, words=words))
        whole = [(v, v, m_) for g, v, m_ in K.FILM_VIEWS if v in WHOLE]
        adv("players", whole + [x for x in K.FILM_VIEWS if x[1] not in WHOLE], "fr_lbx_*", "Tendencies")
        if "SND" in film:                    # (drawn under the SnD Overview)
            out.append(find.entry("Round Impact", "Advanced › Tendencies › SnD Overview", "h:Round Impact", {"half": "adv", "tab": "players", "view": ("SnD Overview", "SnD Overview"), "modes": ["SND"]}))
        adv("scout", K.PLAYER_VIEWS, "frs_x", "Player", "scout scouting report")
        adv("h2h", K.H2H_VIEWS, "fr_h2hx", "Head to Head")
        adv("maps", sorted(K.MAP_VIEWS, key=lambda x: (len(x[2]) == 1, list(MN).index(x[2][0]) if len(x[2]) == 1 else 0)), "frm_x_*", "Maps & Modes")
    return out


def film_modes(sid) -> list:
    """The modes with a VOD this season, among the games Advanced is showing (the league's or a tournament's)."""
    meta = {m["id"]: m for m in data.vod_targets()}; tid = page.title_id(sid)
    of = [meta[v["_id"]] for v in data.vod_index() if v["_id"] in meta and tid in (None, v.get("title"))]
    kinds = {m["kind"] for m in of}; kind = S.get("fr_kind") if S.get("fr_kind") in kinds else "league" if "league" in kinds else None
    return [m for m in MN if any(x["mode"] == m and kind in (None, x["kind"]) for x in of)]


def open_it(x):
    """A pick in the search box: puts the page's own choices where that figure is, changing no more of them than it has to."""
    to = x.to; S["vn_half"] = S["_kept_vn_half"] = to["half"]; k = "vn_trad" if to["half"] == "trad" else "vn_adv"
    S[k] = S[f"_kept_{k}"] = to["tab"]
    if to["half"] == "trad":
        if to.get("mode"):
            S["mm_mode"] = to["mode"]
        return
    film, (g, v), fit = film_modes(S["season"]), to["view"], to["modes"]
    if to["tab"] == "players":
        now = S.get("fr_mode"); every = "ALL" if len(film) > 1 else film[0]
        mo = fit[0] if v in WHOLE else now if now in fit or now == "ALL" and every == "ALL" else every
        S["fr_mode"] = mo; key = f"fr_lbx_{None if mo == 'ALL' else mo}"
    elif to["tab"] == "scout":
        if len(fit) < len(film) and S.get("frs_mode") not in (None, "ALL", *fit):
            S["frs_mode"] = "ALL"
        key = "frs_x"
    elif to["tab"] == "h2h":
        key = "fr_h2hx"
    else:
        mo = S["frm_mode"] if S.get("frm_mode") in fit else fit[0]
        S["frm_mode"] = mo; S["_frm_want"] = (mo, (g, v)); key = f"frm_x_{mo}"
    S[key] = f"{g}|{v}"; S["_found"] = (key, f"{g}|{v}")


def _to_film(mode, mp):
    """Maps & Modes → On Film: that map in Advanced."""
    S["vn_half"] = "adv"; S["vn_adv"] = "maps"; S["frm_mode"] = mode; S[f"frm_map_{mode}"] = mp; S["_vn_land"] = True


ui.screen("vn", "in")
st.button("All Seasons", on_click=_leave, key="cbback_seasons")
season = page.header("Visualizations")
find.bar("vn", everything(season), open_it)

if "vn_half" not in S and S.get("_kept_vn_half") in HALVES:
    S["vn_half"] = S["_kept_vn_half"]
st.html(f"""<style>
.st-key-vn_halves {{ margin-bottom: 14px; }}
.st-key-vn_halves [data-testid="stElementContainer"], .st-key-vn_halves [data-testid="stButtonGroup"], .st-key-vn_halves [data-testid="stButtonGroup"] > div {{ width: 100% !important; max-width: none !important; }}
.st-key-vn_halves [role="radiogroup"] {{ display: grid !important; grid-template-columns: 1fr 1fr; gap: 0 !important; width: 100%; }}
.st-key-vn_halves button[data-variant="segmented_control"] {{ display: flex; flex-direction: column; align-items: flex-start !important; justify-content: center; gap: 3px; height: auto !important; min-height: 0 !important;
  width: 100% !important; padding: 15px 20px 14px !important; border: 1px solid {ui.RULE} !important; border-radius: 0 !important; background: transparent !important; box-shadow: none !important; margin: 0 !important; }}
.st-key-vn_halves button[data-variant="segmented_control"] > div, .st-key-vn_halves button[data-variant="segmented_control"] [data-testid="stMarkdownContainer"] {{ width: 100%; justify-content: flex-start !important; text-align: left !important; }}
.st-key-vn_halves button[data-variant="segmented_control"] p {{ text-align: left; font-size: 22px !important; font-weight: 300 !important; line-height: 1.15; color: {ui.MUTED} !important; }}
.st-key-vn_halves button[data-variant="segmented_control"]::after {{ font-size: 13px; line-height: 1.3; color: {ui.MUTED}; }}
.st-key-vn_halves button[data-variant="segmented_control"]:nth-of-type(1)::after {{ content: "From the Scoreboards"; }}
.st-key-vn_halves button[data-variant="segmented_control"]:nth-of-type(2)::after {{ content: "From the Match VODs"; }}
.st-key-vn_halves button[data-variant="segmented_control"][aria-checked="true"] {{ background: {ui.PANEL} !important; border-color: {ui.INK} !important; box-shadow: inset 0 -2px 0 {ui.INK} !important; z-index: 1; }}
.st-key-vn_halves button[data-variant="segmented_control"][aria-checked="true"] p {{ color: {ui.INK} !important; }}
.st-key-vn_halves button[data-variant="segmented_control"]:hover p {{ color: {ui.INK} !important; }}
</style>""")
K.land_here("vn_top", bool(S.pop("_vn_land", False)))
with st.container(key="vn_halves"):
    half = st.segmented_control("Stats", list(HALVES), default="trad", required=True, key="vn_half", format_func=HALVES.get, on_change=_swapped, label_visibility="collapsed") or "trad"
S["_kept_vn_half"] = half
ui.screen("vn_half", half)

if half == "trad":
    tab = embed.kept_tabs("vn_trad", TRAD)
    if tab == "maps":
        embed.show("7_Maps_&_Modes.py", season=season, to_film=_to_film)
    else:
        embed.show("traditional.py", season=season, tab=tab)
else:
    embed.show("film.py", season=season, key="vn_adv", tabs=lambda: embed.kept_tabs("vn_adv", ADV), maps_at="Maps & Modes")
