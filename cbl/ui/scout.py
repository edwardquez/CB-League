"""One player on film: what they keep doing on the maps, how they play in a word, and their main gun, each with what shows it.
Two places draw it: Visualizations → Player (cbl/views/film.py), in full, and the Players page, in brief. ALL: every VOD'd map
of the season (film.maps() entries), which is what hills, bomb sites and callouts are placed from."""
from __future__ import annotations

import streamlit as st

from cbl import data
from cbl.stats import film as F, reads as R
from cbl.ui import film_kit as K, styles as ui

FIG_TOP = K.FIG_TOP


def version(idx: list[dict] | None = None) -> str:
    """Changes when a VOD's results do: what's kept below is kept until then."""
    return str(sorted((v["_id"], str(v.get("updated") or v.get("uploaded") or "")) for v in (data.vod_index() if idx is None else idx)))


@st.cache_data(show_spinner=False, max_entries=64)
def player_reads(who: str, ids: tuple, version: str, _ms: list, _all: list) -> list[dict]:
    """R.player_reads(), kept until the player, the filters or the VODs change (it goes through every map)."""
    return R.player_reads(who, _ms, _all)


@st.cache_data(show_spinner=False)
def player_habits(who: str, ids: tuple, version: str, _ms: list, _all: list) -> list[dict]:
    """R.habits(), kept the same way."""
    return R.habits(who, _ms, _all)


# ---------------------------------------------------------------- how they play, in a word
TITLES = {"Entry": ("The Door Kicker", "First through the door, and usually the one still standing after the opening fight."),
          "Hill Anchor": ("The Landlord", "Owns the hill, collects the rent, and isn't moving out."),
          "Rotator": ("The Fast Lane", "Already at the next hill while everyone else is still on their way there."),
          "Support": ("The Bodyguard", "Never far from a teammate, and makes whoever touches one pay for it."),
          "Flex": ("The Swiss Army Knife", "No one corner of the chart: a bit of everything, whatever the map needs.")}


def share(a, b):
    """a out of a + b, or None without either."""
    return a / (a + b) if a + b else None


def rates(P: dict) -> dict:
    """The four numbers the nickname goes by, everyone's. P: F.fights()["players"]."""
    g = lambda p, k: P[p].get(k, 0)  # noqa: E731
    return {"kd": {p: g(p, "k_off") / max(g(p, "d_off"), 1) for p in P}, "open": {p: share(g(p, "open_k"), g(p, "open_d")) for p in P},
            "traded": {p: g(p, "traded") / P[p]["deaths"] if P[p].get("deaths") else None for p in P},
            "avenged": {p: g(p, "avenged") / P[p]["avenge_n"] if P[p].get("avenge_n") else None for p in P}}


def place(vals: dict, who: str, low: bool = False) -> int | None:
    """Where one player stands among everyone with a value (1: first), or None."""
    v = {p: x for p, x in vals.items() if x is not None}
    return 1 + sum(1 for x in v.values() if (x < v[who] if low else x > v[who])) if who in v and len(v) > 1 else None


def nickname(who: str, P: dict, role: str) -> tuple[str, str]:
    """(The Headliner, a line on it): the shape of how they play (F.fingerprint's role), sharpened by the headline numbers."""
    r = rates(P); kd, op, tk, tr = (place(r[k], who) for k in ("kd", "open", "avenged", "traded"))
    if kd == 1 and op and op <= 2:
        return "The Headliner", "Top of the kill feed and first to every fight. Everyone else is the opening act."
    if tk == 1 and tr and tr <= 3:
        return "The Avenger", "Kill a teammate and you're next. Usually within five seconds."
    return TITLES.get(role, TITLES["Flex"])


# ---------------------------------------------------------------- guns
def gun_by(by: dict) -> dict:
    """{gun: kills} on the weapon bars' parts: HAN 86, VEL 46, Sang 9MM, and everything else as Other."""
    out = {g: by.get(g, 0) for g in F.GUNS}
    out["Other"] = sum(v for k, v in by.items() if k not in F.GUNS)
    return out


def main_gun(w: dict | None) -> tuple[str, float] | None:
    """(gun, share of their kills) from F.weapons()' entry for one player; None when there's nothing to say."""
    if not w or not w.get("read"):
        return None
    g, n = max(gun_by(w["by"]).items(), key=lambda x: x[1])
    return None if g == "Other" else (g, n / w["read"])


# ---------------------------------------------------------------- a habit, and its map
DONE = {"SND": ("round won", "round lost"), "HP": ("hill won", "hill lost"), "HJ": ("they scored it", "they didn't score it")}


def map_marks(ALL: list, mp: str, mo: str) -> dict:
    """What a callout map needs to be drawn for a mode: its hills, its bomb sites, or neither (the stations go on as chips)."""
    here = [m for m in ALL if m["map"] == mp and m["mode"] == mo]
    return {"mode": mo, "hills": F.hill_map(here, mp)} if mo == "HP" else {"mode": mo, "sites": F.site_spots(here, mp)} if mo == "SND" else {"mode": None}


def map_chips(mp: str, mo: str, on: str = "") -> list:
    return [(x, y, n, "ink", n == on, "") for n, (x, y) in K.stations(mp).items()] if mo == "HJ" else []


def map_rings(ALL: list, mp: str, mo: str, group: str) -> list:
    """The hill it's about, ringed."""
    return [(*c["spot"], c.get("r") or F.HILL_R, "ink") for c in F.hill_map([m for m in ALL if m["map"] == mp and m["mode"] == "HP"], mp) if c["name"] == group] if mo == "HP" else []


def one_tip(q: dict, mo: str) -> str:
    return ui.tip((q.get("what") or f"Round {q['round']}") + (f" · {q['label']}" if q.get("label") else ""), f"{q['name'] or 'No callout'} · {DONE[mo][0 if q['won'] else 1]}")


def spot_picture(ALL: list, o: dict, mp: str, side: str, w=(630, 340), fs=(12, 10), usual: bool = False, least: int = 4, mo: str = "SND") -> str:
    """One player's first seconds on one side of one SnD map: a line for every round from their spawn to where they were, solid
    to their usual spot and dashed to anywhere else, on the callout map. usual: show that spot even when it isn't a habit
    yet. mo: the same for a Hardpoint hill or a Hijack station (side: which). '' for a map that isn't drawn."""
    a = K.CM.art(mp)
    if not a:
        return ""
    c = "a" if side == "attack" else "b"
    set_ = bool(R.settled(o, least) and o["name"]); usual = usual and o["name"] and o["k"] > 1
    return K.CM.html(a, w=w, fs=fs, **map_marks(ALL, mp, mo),
                     rings=map_rings(ALL, mp, mo, side) + ([(*o["at"], min(max(o["r"], 24), 40), c)] if set_ or usual else []), routes=[(q["path"], c, q["usual"] and (set_ or usual)) for q in o["rounds"]],
                     dots=[(q["x"], q["y"], c, q["won"], one_tip(q, mo)) for q in o["rounds"]],
                     chips=([(o["at"][0], o["at"][1] + min(max(o["r"], 24), 40) + 12, f"{o['name']} · {o['k']} of {o['n']}", c, set_, "")] if set_ or usual else []) + map_chips(mp, mo, side),
                     label=f"{o['player']} on {mp}")


def way_picture(ALL: list, o: dict, mp: str, side: str, w=(630, 340), fs=(12, 10)) -> str:
    """One player's way through one side of an SnD map: a line a round, solid when it went past the callouts named, which are ringed."""
    a = K.CM.art(mp)
    if not a:
        return ""
    c = "a" if side == "attack" else "b"
    return K.CM.html(a, w=w, fs=fs, **map_marks(ALL, mp, "SND"), rings=[(*xy, 17, c) for xy in o["at"]], routes=[(q["path"], c, q["usual"]) for q in o["rounds"]],
                     dots=[(q["x"], q["y"], c, q["won"], one_tip(q, "SND")) for q in o["rounds"]],
                     chips=[(xy[0], xy[1] - 27, n_ if len(o["via"]) > 1 and i_ == 0 else f"{n_} · {o['k']} of {o['n']}", c, True, "") for i_, (n_, xy) in enumerate(zip(o["via"], o["at"]))],
                     label=f"{o['player']}'s way on {mp}")


def spot_key(side: str, some: bool = True, lines: bool = True, mo: str = "SND", way: bool = False) -> str:
    """The key under those maps."""
    c = K.SIDE_COL.get(side, K.M.b)
    ring_ = lambda f: f"<span style='display:inline-block; flex:none; width:11px; height:11px; border-radius:50%; border:2px solid {c}; background:{c if f else K.M.floor}; box-sizing:border-box'></span>"  # noqa: E731
    return K.map_foot([*([(K.line_key(c), "Went this way" if way else "To their usual spot")] if lines else []), *([(f"<span style='display:inline-block; width:16px; border-top:2px dashed {c}'></span>", "Another way" if way else "Went elsewhere")] if some else []),
                       (ring_(True), DONE[mo][0].capitalize()), (ring_(False), DONE[mo][1].capitalize())])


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


def _n(n, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def habit(ALL: list, q: dict, height: int = 460) -> tuple[str, str, str]:
    """What shows a map habit: (how many rounds, lives or Spikes it's from, the map with every one of them, the map's key)."""
    o, mo = q["at"], q["mode"]; way = q["kind"] == "way"
    n = f"{o['n']} {'life' if o['n'] == 1 else 'lives'}" if mo == "HP" else _n(o["n"], "Spike" if mo == "HJ" else "round")
    pic = way_picture(ALL, o, q["map"], q["side"]) if way else spot_picture(ALL, o, q["map"], q["side"], mo=mo)
    return n, K.tall(pic, q["map"], height) if pic else opening_rows([(q["map"], " to ".join(o["via"]) if way else o["name"], o)]), spot_key(q["side"], o["k"] < o["n"], mo=mo, way=way)


def finding(ALL: list, q: dict, who: str, n_maps: int, height: int = 460) -> tuple[str, str, str]:
    """What shows any finding (a habit, or one of R.player_reads()): (how much is in it, the figure, what goes under it)."""
    k, SHORT = q["kind"], K.SHORT
    if k in ("bars", "pace"):
        return (_n(n_maps, "map"), K.pick_bars(q["rows"], who, centre=1.0 if k == "pace" else None),
                K.foot("The line is the map's average (1.00): right of it covers more ground.") if k == "pace" else "")
    if k == "modes":
        return _n(n_maps, "map"), K.pick_bars(sorted(((SHORT[m], a / max(b, 1), f"{a / max(b, 1):.2f}", f"{a:.0f} kills, {b:.0f} deaths") for m, a, b in q["rows"]), key=lambda x: -x[1]), None, name_w=80), ""
    if k == "duel":
        return f"{who}'s kills – {q['other']}'s", K.pick_duel([(f"{m} {({'HP': 'HP', 'SND': 'SnD', 'HJ': 'HJ'})[mo]}", a, b, f"{who} {a}, {q['other']} {b}") for m, mo, a, b in q["rows"][:9]], who, q["other"]), ""
    return habit(ALL, q, height)


# ---------------------------------------------------------------- the Players page: everyone's, in brief
@st.cache_data(show_spinner=False, max_entries=16)
def brief(ids: tuple, version: str, _ms: list) -> dict:
    """What the Players page says of each player from the film, kept until a VOD changes: {player: {tag, quip, gun: (name, share) or None, axes, v (0 to 1 on
    each), raw}}."""
    fg, fp, wp = F.fights(_ms)["players"], F.fingerprint(_ms), F.weapons(_ms)
    out = {}
    for p in fg:
        tag, quip = nickname(p, fg, fp["role"].get(p, "Flex"))
        out[p] = {"tag": tag, "quip": quip, "gun": main_gun(wp.get(p)), "axes": fp["axes"], "v": fp["v"][p], "raw": fp["raw"][p]}
    return out


def raw_text(raw: list) -> list[str]:
    """fingerprint()'s six numbers as they're written on the shape."""
    fmt = [lambda x: ui.mmss(x) + " / Map", ui.pct, lambda x: f"{x:.2f}", lambda x: f"{x:.2f}× Avg", ui.pct, lambda x: f"{ui.pct(x)} On Time"]
    return [f(x) if x is not None else "—" for f, x in zip(fmt, raw)]
