"""What the Home page's live figures are drawn from (pages/0_Home_Page.py lays the page out, cbl/ui/home.js draws them):

    numbers()   from the scoreboards: every kill by series, player and mode; the projections; the win chances
    film()      from the VODs: the routes, a stretch of one game, the Gunfights figure

Both are worked out once and kept until a game or a VOD is saved, so opening Home costs nothing but sending them."""
from __future__ import annotations

import base64
from itertools import combinations

import streamlit as st

from cbl import data
from cbl.stats import film as F, profile as pf, projections as pj

MODES = [("HP", "Hardpoint"), ("SND", "SnD"), ("OVL", "Overload"), ("HJ", "Hijack")]
GAMES = 4          # a map's routes: its newest games, this many at most
MAPS = 4           # and this many maps, the most played first
SPAN = 75          # seconds of the game the Film Room figure plays
Q = 6              # positions are sent in sixths of a minimap pixel


def has_film() -> bool:
    """Is there a league VOD at all? (The index is small and cached.)"""
    return bool(_title())


def _title() -> str | None:
    """The newest season with a league VOD."""
    meta = {m["id"]: m for m in data.vod_targets() if m["kind"] == "league"}
    here = {meta[v["_id"]]["title"] for v in data.vod_index() if v["_id"] in meta}
    ts = data.titles()
    return max(here, key=lambda t: ts.get(t, {}).get("order", 0)) if here else None


def stamp() -> str:
    """Changes when a game or a VOD does."""
    return data.version() + "|" + ";".join(sorted(f"{v['_id']}:{v.get('uploaded')}:{v.get('reader')}:{len(v.get('away') or [])}" for v in data.vod_index()))


# ---------------------------------------------------------------- from the scoreboards
def numbers() -> dict:
    return _numbers(stamp())


@st.cache_data(show_spinner=False, max_entries=2)
def _numbers(_stamp_: str) -> dict:
    e, ts = data.engine(None), data.titles()
    pm = e.pm
    who = list(pm.groupby("player").kills.sum().sort_values(ascending=False).index)
    s = e.series.assign(o=[ts.get(t, {}).get("order", 0) for t in e.series.title]).sort_values(["o", "series_no"])
    seasons = list(dict.fromkeys(s.title)); modes = [k for k, _ in MODES if k in set(pm["mode"])]
    kills, ser = [], []
    for r in s.itertuples():
        g = pm[(pm.title == r.title) & (pm.series_no == r.series_no)].groupby(["player", "mode"]).kills.sum()
        here = [[who.index(p), modes.index(m), seasons.index(r.title), len(ser), int(c)] for (p, m), c in g.items() if c]
        if here:
            kills += here; ser.append([ts.get(r.title, {}).get("short", r.title), int(r.series_no), sum(x[4] for x in here)])
    out = {"dots": {"who": who, "modes": [n for k, n in MODES if k in modes], "seasons": [ts.get(t, {}).get("name", t) for t in seasons], "k": kills, "ser": ser}}
    now = data.engine(seasons[-1])
    for name, make in (("proj", _proj), ("match", _match)):
        x = make(now)
        if x:
            out[name] = x
    return out


def _proj(e) -> dict | None:
    """Everyone's likely range on this season's most played Hardpoint map (or whatever mode it has), one stat after another."""
    mode = next((k for k, _ in MODES if k in set(e.maps["mode"])), None)
    if not mode:
        return None
    n = e.maps[e.maps["mode"] == mode]["map"].value_counts(); mp = sorted(n[n == n.max()].index)[0]
    fits = pj.fit(e.pm, e.prior); rows = {}
    for p in e.players:
        r = pj.project(e.pm, p, mode, mp, n=4000, fits=fits, prior=e.prior)
        if r and r.get("kills"):
            rows[p] = r
    if len(rows) < 2:
        return None
    who = sorted(rows, key=lambda p: -rows[p]["kills"]["e"])[:8]
    m = []
    for k, name, f in (("kills", "Kills", "f1"), ("damage", "Damage", "n0"), ("hill_time", "Hill Time", "ms")):
        if all(rows[p].get(k) for p in who):
            v = [[round(float(rows[p][k][x]), 1) for x in ("e", "lo", "hi")] for p in who]
            m.append([name, f, round(max(x[2] for x in v) * 1.15, 1), v])
    return {"who": who, "map": mp, "m": m}


def _match(e) -> dict | None:
    """The last even series' players, split every way that keeps the first of them where they are, with each split's win chance."""
    s = e.series.sort_values("series_no", ascending=False)
    last = next((r for r in s.itertuples() if len(r.team_a) == len(r.team_b) and 2 <= len(r.team_a) <= 4), None)
    R = e.ratings()[0]
    if last is None or any(p not in R for p in [*last.team_a, *last.team_b]):
        return None
    six = sorted([*last.team_a, *last.team_b], key=lambda p: -R[p]); k = len(last.team_a); mean = lambda t: sum(R[p] for p in t) / len(t)  # noqa: E731
    ways = []
    for a in combinations(six[1:], k - 1):
        a = [six[0], *a]; b = [p for p in six if p not in a]
        ways.append([a, b, round(100 * pf.chance(mean(a), mean(b)))])
    first = next((w for w in ways if set(w[0]) in (set(last.team_a), set(last.team_b))), ways[0])          # (it opens on the sides that really played)
    order, left = [first], [w for w in ways if w is not first]
    while left and len(order) < 8:             # then the split that moves the fewest players each time
        w = min(left, key=lambda x: (-len(set(x[0]) & set(order[-1][0])), abs(x[2] - order[-1][2]) < 3, ways.index(x))); order.append(w); left.remove(w)
    return {"rate": {p: round(R[p]) for p in six}, "ways": order}


# ---------------------------------------------------------------- from the VODs
def film() -> dict:
    return _film(stamp())


@st.cache_data(show_spinner=False, max_entries=2)
def _film(_stamp_: str) -> dict:
    from cbl.ui import film_kit as K
    meta = {m["id"]: m for m in data.vod_targets() if m["kind"] == "league"}; tid = _title()
    by: dict = {}
    for m in sorted((meta[v["_id"]] for v in data.vod_index() if meta.get(v["_id"], {}).get("title") == tid), key=lambda m: (str(m["date"] or ""), m["id"]), reverse=True):
        by.setdefault(m["map"], []).append(m["id"])          # (newest first)
    top = sorted(by, key=lambda n: (-len(by[n]), n))[:MAPS]          # (only the games it draws are fetched, however many VODs a season has)
    ms = F.maps([d for n in top for i in by[n][:GAMES] if (d := data.vod(i))], meta)
    if not ms:
        return {}
    K.learn_maps(ms)
    out = {"routes": _routes([m for m in ms if m.get("pos")], {n: len(by[n]) for n in by})}
    for name, x in (("film", _stretch(ms, out["routes"])), ("lines", _lines(ms))):
        if x:
            out[name] = x
    return out


def _track(pts: list) -> tuple[int, str] | None:
    """A player's positions, one a second, as (the first second, base64: three bytes a second, 12 bits each way; all ones where they weren't on the map)."""
    if len(pts) < 5:
        return None
    t0 = pts[0][0]; last = round(pts[-1][0] - t0); at = [0xFFFFFF] * (last + 1)
    for q in pts:
        i = round(q[0] - t0); x, y = round(q[1] * Q), round(q[2] * Q)
        if 0 <= i <= last and 0 <= x < 4095 and 0 <= y < 4095:
            at[i] = x << 12 | y
    return round(t0, 2), base64.b64encode(b"".join(v.to_bytes(3, "big") for v in at)).decode()


def _routes(ms: list, of: dict) -> list:
    """The maps with the most games: everyone's routes in each, the frame they fill, and where players fell."""
    by: dict = {}
    for m in ms:
        by.setdefault(m["map"], []).append(m)          # (newest first)
    out = []
    for name, g in sorted(by.items(), key=lambda x: (-len(x[1]), x[0]))[:MAPS]:
        xs, ys = zip(*((q[1], q[2]) for m in g[:GAMES] for v in m["pos"].values() for q in v))
        cut = lambda v: (sorted(v)[int(len(v) * .001)], sorted(v)[int(len(v) * .999) - 1])  # noqa: E731
        (x0, x1), (y0, y1) = cut(xs), cut(ys); games = []
        for m in g[:GAMES]:
            runs = [[p, 0 if m["team"].get(p) == "A" else 1, *t] for p, v in m["pos"].items() if (t := _track(v))]
            games.append({"s": round(m["seconds"]), "p": runs, "k": [[round(k["t"], 1), *(round(v) for v in k["vat"][:2])] for k in m["kills"] if k.get("vat") and k["k"]]})
        out.append({"n": name, "of": of.get(name, len(g)), "box": [round(v) for v in (x0, y0, x1, y1)], "g": games})
    return out


def _stretch(ms: list, routes: list) -> dict | None:
    """The busiest stretch of one game on a map the app has drawn: a Hardpoint game if there is one, on the routes' first map that has it."""
    from cbl.ui import callout_map as CM
    names = [r["n"] for r in routes]
    pool = [m for m in ms if m.get("pos") and m["map"] in names and CM.art(m["map"])]
    if not pool:
        return None
    m = min(pool, key=lambda m: (m["mode"] != "HP", names.index(m["map"]))); a = CM.art(m["map"])
    ks = [k for k in m["kills"] if k.get("kat") and k.get("vat") and k["k"] and k["v"]]; end = int(m["seconds"]) - SPAN
    t0 = max(range(10, max(end, 11)), key=lambda t: sum(t <= k["t"] < t + SPAN for k in ks))
    return {"map": m["map"], "t0": t0, "span": SPAN, "team": {p: 0 if t == "A" else 1 for p, t in m["team"].items()}, "box": [round(float(v), 1) for v in a["box"]], "mat": [round(float(v), 5) for v in a["mat"]] if a["mat"] else None,
            "art": {k: a["paths"][k] for k in ("floor", "inner", "line", "solid", "wall")},
            "pos": {p: [[round(q[0], 1), round(q[1]), round(q[2])] for q in v if t0 - 6 <= q[0] <= t0 + SPAN + 3] for p, v in m["pos"].items()},
            "kills": [[round(k["t"], 1), k["k"], k["v"], *(round(v) for v in k["kat"][:2]), *(round(v) for v in k["vat"][:2])] for k in ks if t0 <= k["t"] < t0 + SPAN]}


def _lines(ms: list) -> dict | None:
    """The Gunfights figure: where each player stands on five stats, worst to best."""
    P = F.fights(ms)["players"]; rows = []; n = lambda v: max(int(v.get("maps", 0)), 1)  # noqa: E731
    for name, f in (("K/D", lambda v: v.get("k_off", 0) / max(v.get("d_off", 0), 1)), ("Opening Win %", lambda v: v["open_k"] / (v["open_k"] + v.get("open_d", 0)) if v.get("open_k") else 0),
                    ("Deaths Traded", lambda v: v.get("traded", 0) / max(v.get("deaths", 0), 1)), ("Teammates Traded", lambda v: v.get("avenged", 0) / max(v.get("avenge_n", 0), 1)),
                    ("Multi-Kills", lambda v: (v.get("doubles", 0) + v.get("triples", 0) + v.get("quads", 0)) / n(v))):
        x = {p: f(v) for p, v in P.items()}; lo, hi = min(x.values()), max(x.values())
        rows.append([name, {p: round(100 * (v - lo) / ((hi - lo) or 1), 1) for p, v in x.items()}])
    who = sorted(P, key=lambda p: -sum(r[1][p] for r in rows))
    return {"who": who, "rows": rows} if len(who) > 1 else None
