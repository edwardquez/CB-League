"""Film Room numbers: everything built from the VOD results attached to saved maps (cbl/vod_store.py).

Plain Python on top of the stored VOD documents, so it can be tested without Streamlit. Every function takes the
list from `maps()` (one entry per VOD'd map, already filtered by the page) and works only from what the video saw.
The saved scoreboards stay the source of every official stat; these are the details the scoreboard can't give.

Teams: a VOD knows Alpha and Bravo; each map entry is turned round to the saved Team A / Team B (vod_store.team_of),
so "A" and "B" here always mean the saved teams.

Away time (a player AFK or gone, see vod_store.away_guess): maps() drops that player's minimap spots inside it, so every
figure built from movement (heatmaps, routes, pace, spacing, rotations, setups, escorts) leaves it out on its own, and
their deaths in it lose their spot. Life length, first fights and spawn kills skip lives that overlap it; in SnD, the
rounds they were away don't count toward their own round numbers. Kills, deaths and everyone else's numbers count as
played. m["away"]: {player: [(t0, t1)]}; m["away_list"]: [{player, t0, t1, how, rounds}] for the Short-Handed note.
"""
from __future__ import annotations

import bisect
import io
import math
from collections import Counter, defaultdict

import numpy as np

from cbl import vod_store as VS
from cbl.stats import callouts

TRADE_SEC = 5        # a kill avenges a teammate's death this soon after it (the same window the reader uses)
QUIET_SEC = 8        # a kill with no other kill this long before it opens a new fight (Hardpoint, Hijack)
SMALL = 3            # fewer VOD'd maps than this and a player's numbers are a small sample
FREEZE_SEC = 9       # SnD: the countdown before a round goes live, after the players are back on the minimap
PHASES = ("Early", "Middle", "Late")


# ---------------------------------------------------------------- one map, turned to saved teams and player names
def maps(docs: list[dict], meta: dict) -> list[dict]:
    """docs: full VOD documents; meta: {map id: the saved map (data.vod_targets row)}. Newest first."""
    out = []
    for d in docs:
        m = meta.get(d["_id"])
        if not m:
            continue
        P = d.get("players") or {}
        team = {p: VS.team_of(d, s) for s, p in P.items()}
        side = lambda s: VS.team_of(d, s) if s else None  # noqa: E731
        nm = lambda s: P.get(s) if s else None  # noqa: E731
        x = d.get("data") or {}
        kills = []
        team_kills = []
        for e in x.get("kills") or []:
            k, v = e.get("killer"), e.get("victim")
            if e.get("team_kill"):              # a teammate killed them: their death counts, but nobody's kill (as on the scoreboard)
                team_kills.append({"t": float(e["t"]), "k": nm(k), "v": nm(v), "team": side(v), "w": e.get("weapon")})
                k = None
            kills.append({"t": float(e["t"]), "k": nm(k), "v": nm(v), "kt": side(k), "vt": side(v), "traded": bool(e.get("traded")),
                          "kat": e.get("killer_at") if k else None, "vat": e.get("victim_at"), "by": e.get("by"),
                          "w": e.get("weapon"), "hs": bool(e.get("headshot")), "wb": bool(e.get("wallbang"))})
        kills.sort(key=lambda e: e["t"])
        sc = x.get("score") or {}
        a_is = d.get("alpha", "A")
        score = {a_is: [tuple(p) for p in sc.get("sa") or []], ("B" if a_is == "A" else "A"): [tuple(p) for p in sc.get("sb") or []]}
        banners = [{"t": float(b["t"]), "event": b["event"], "player": nm(b.get("player")),
                    "team": side(b["player"]) if b.get("player") else (side(b["team"] + "1") if b.get("team") in ("A", "B") else None)}
                   for b in x.get("banners") or []]
        hj = x.get("hijack")
        if hj:
            hj = _hijack(hj, nm, side, a_is)
        away, away_list = {}, []
        spans = VS.round_spans(x) if d.get("mode") == "SND" else []
        for w in VS.clean_away(d.get("away")):
            p_ = P.get(w["slot"])
            if p_:
                away.setdefault(p_, []).append((w["t0"], w["t1"]))
                away_list.append({"player": p_, "t0": w["t0"], "t1": w["t1"], "how": w["how"], "rounds": VS.rounds_in(spans, w["t0"], w["t1"])})
        pos = {P[s]: v for s, v in (x.get("positions") or {}).items() if s in P}
        if away:
            pos = {p_: [q for q in v if not _in(away.get(p_), q[0])] for p_, v in pos.items()}
            for k in kills:
                if k["v"] and _in(away.get(k["v"]), k["t"]):
                    k["vat"] = None; k["v_away"] = True             # killed while away: not a fight they were in
        out.append({"id": d["_id"], "kind": d.get("kind"), "title": d.get("title"), "mode": d.get("mode"), "map": d.get("map"),
                    "series_id": m.get("series_id"),
                    "date": m.get("date"), "label": m.get("label"), "team_a": m.get("team_a"), "team_b": m.get("team_b"),
                    "score_a": m.get("score_a"), "score_b": m.get("score_b"),
                    "winner": "A" if (m.get("score_a") or 0) > (m.get("score_b") or 0) else "B",
                    "seconds": float(x.get("seconds") or (kills[-1]["t"] if kills else 0)), "team": team, "kills": kills, "score": score,
                    "banners": banners, "carriers": [{"player": nm(c["player"]), "t0": c["t0"], "t1": c["t1"]} for c in x.get("carriers") or [] if nm(c.get("player"))],
                    "lines": {P[s]: v for s, v in (x.get("lines") or {}).items() if s in P},
                    "pos": pos, "tracked": str(d.get("reader") or x.get("reader") or "") >= TRACKED, "away": away, "away_list": away_list,
                    "multi": [{"t": mk["t"], "player": nm(mk["player"]), "kills": mk["kills"]} for mk in x.get("multi_kills") or [] if nm(mk.get("player"))],
                    "hj": hj, "alpha": a_is, "verdict": d.get("verdict"), "gaps": d.get("gaps") or [], "team_kills": team_kills,
                    "guns_seen": {P[s]: v for s, v in (x.get("guns_seen") or {}).items() if s in P},
                    "facing": {P[s]: v for s, v in (x.get("facing") or {}).items() if s in P},
                    "hill_states": [(float(a), float(b), (side(st + "1") if st in ("A", "B") else st)) for a, b, st in x.get("hill_states") or []],
                    "official": {r["player"]: r for r in m.get("rows") or [] if r.get("player")},
                    "_kept": _KEPT.setdefault(_reading(d), {})})
    out.sort(key=lambda m: (str(m["date"] or ""), m["id"]), reverse=True)
    while len(_KEPT) > 200:
        _KEPT.pop(next(iter(_KEPT)))
    return out


def _in(ws, t: float) -> bool:
    """Is time t inside one of these away stretches?"""
    return bool(ws) and any(a <= t <= b for a, b in ws)


def away_overlap(m: dict, p: str, t0: float, t1: float) -> float:
    """How much of t0..t1 player p was away for (0 to 1)."""
    ws = (m.get("away") or {}).get(p)
    if not ws or t1 <= t0:
        return 0.0
    return min(1.0, sum(max(0.0, min(b, t1) - max(a, t0)) for a, b in ws) / (t1 - t0))


def short_note(m: dict) -> str:
    """'Jason was AFK for rounds 2–4 (0:42–5:56 of the video)' for each away stretch, joined; '' when there are none."""
    out = []
    for w in m.get("away_list") or []:
        r = w["rounds"]
        when = (f"round {r[0]}" if len(r) == 1 else f"rounds {r[0]}–{r[-1]}") if r else ""
        span = f"{VS.mmss(w['t0'])}–{VS.mmss(w['t1'])} of the video"
        what = "left the game" if w["how"] == "left" else "was AFK"
        dur = VS.mmss(w["t1"] - w["t0"])
        if not when and m["mode"] == "HP":
            hs = [h for h in hills(m) if (min(h["t1"], w["t1"]) - max(h["t0"], w["t0"])) >= 0.5 * max(h["t1"] - h["t0"], 1)]
            when = f"{len(hs)} hill{'s' if len(hs) != 1 else ''}" + (f" ({', '.join(sorted({hh['names'][0] for hh in hs if hh['names']})[:4])})" if any(hh["names"] for hh in hs) else "") if hs else ""
        if not when and m["mode"] == "HJ":
            half = halftime(m)
            if half is not None:
                when = "the first half" if w["t1"] <= half + 5 else "the second half" if w["t0"] >= half - 5 else "both halves"
        out.append(f"{w['player']} {what} for {dur}" + (f": {when}" if when else "") + f" ({span})")
    return "; ".join(out)


def _hijack(h: dict, nm, side, a_is: str) -> dict:
    """The reader's Hijack results with player names and saved teams. Track positions become Team A's progress
    (0 = Team A's own station, 1 = scoring); the reader's track runs Alpha's way."""
    flip = a_is != "A"
    track = [(t, (1 - p) if flip else p, side(w + "1") if w in ("A", "B") else None) for t, p, w in h.get("track") or []]
    carries = [{**c, "player": nm(c["player"]), "team": side(c["player"]), "killer": nm(c.get("killer")), "next": nm(c.get("next"))}
               for c in h.get("carries") or [] if nm(c.get("player"))]
    plants = [{**p, "player": nm(p.get("player")), "team": side(p["player"]) if p.get("player") else None,
               "cleared_by": nm(p.get("cleared_by")), "also_clearing": [nm(s) for s in p.get("also_clearing") or [] if nm(s)]}
              for p in h.get("plants") or []]
    players = {nm(s): v for s, v in (h.get("players") or {}).items() if nm(s)}
    return {"track": track, "carries": carries, "plants": plants, "resets": h.get("resets") or [], "players": players}


def players_of(ms: list[dict]) -> list[str]:
    c = Counter(p for m in ms for p in m["team"])
    return [p for p, _ in c.most_common()]


def off(m: dict, p: str, key: str):
    """A stat from the saved scoreboard (the official number), or None when the map has no saved row for it."""
    v = (m.get("official") or {}).get(p, {}).get(key)
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def teams_of(ms: list[dict]) -> dict:
    """{player: "A"/"B"} when every map here has the same two teams (one series, say), else {}: across different
    line-ups a player's team colour wouldn't mean anything."""
    out = {}
    for m in ms:
        for p, t in m["team"].items():
            if out.setdefault(p, t) != t:
                return {}
    return out


def coverage(ms: list[dict]) -> dict:
    """{mode: VOD'd maps} and per player {player: maps}."""
    return {"by_mode": Counter(m["mode"] for m in ms), "by_player": Counter(p for m in ms for p in m["team"])}


# ---------------------------------------------------------------- fights (every mode)
def rounds(m: dict) -> list[dict]:
    """Search and Destroy rounds from the score: [{n, t0, t1, winner, end0}]. A round ends when either score goes up
    (t1); end0 is when the round before ended. In between come the killcam and the next round's countdown (about 25 and
    9 seconds), so the round starts (t0) when it goes live: the "Has Bomb" banner the game shows then, or else the
    countdown after play is back on the minimap. Kills and banners belong to a round from end0 on; times into the round
    (kill time, routes, first fights) count from t0. back: when the players are back on the minimap, in their spawn."""
    ends = []
    for tm, line in m["score"].items():
        for (t0, v0), (t1, v1) in zip(line, line[1:]):
            if v1 > v0:
                ends += [(t1, tm)] * (v1 - v0)
    ends.sort()
    seen = sorted(q[0] for v in m["pos"].values() for q in v)
    bombs = sorted(b["t"] for b in m["banners"] if b["event"] == "Has Bomb")
    prev = min((ln[0][0] for ln in m["score"].values() if ln), default=0.0)
    out = []
    for i, (t, w) in enumerate(ends):
        j = bisect.bisect_right(seen, prev + 2)
        back = seen[j] if j < len(seen) and seen[j] < t else None          # play back on the minimap
        live = next((b for b in bombs if prev < b < t and (back is None or b <= back + 20)), None)
        t0 = live if live is not None else min(back + FREEZE_SEC, t) if back is not None else prev
        out.append({"n": i + 1, "t0": t0, "t1": t, "winner": w, "end0": prev, "back": back if back is not None and back <= t0 else t0})
        prev = t
    return out


def openings(m: dict) -> list[dict]:
    """The kills that open a fight: in SnD the first kill of each round, elsewhere a kill after a quiet spell."""
    ks = [e for e in m["kills"] if e["k"] and e["v"]]
    if m["mode"] == "SND":
        out = []
        for r in rounds(m):
            first = next((e for e in ks if r["end0"] < e["t"] <= r["t1"] + 0.5), None)
            if first:
                out.append(first)
        return out
    out, last = [], -99.0
    for e in m["kills"]:
        if e["k"] and e["v"] and e["t"] - last >= QUIET_SEC:
            out.append(e)
        last = e["t"]
    return out


def opening_fights(m: dict) -> list[dict]:
    """The opening duels on one map, one rule per mode, as [{p, opp, won, kill}] from each player's side:
      SnD: each round's first blood (the killer won it, the player killed lost it).
      Hardpoint: each player's first fight after each new hill comes up (their first kill or death while it's up).
      Hijack: each player's first fight after each fresh Spike (the start of each half, after every plant, and when it
        resets because nobody picked it up), until the next one.
    A kill can be one player's opening and not the other's (they'd already fought); only the opener's side counts."""
    out = []
    ks = [e for e in m["kills"] if e["k"] and e["v"]]
    if m["mode"] == "SND":
        for e in openings(m):
            out += [{"p": e["k"], "opp": e["v"], "won": True, "kill": e}, {"p": e["v"], "opp": e["k"], "won": False, "kill": e}]
        return out
    if m["mode"] == "HP":
        spans = [(h["t0"], h["t1"]) for h in hills(m)]
    elif m["mode"] == "HJ" and m.get("hj"):
        spans = [(sp["t"], sp["next"]) for sp in spike_spawns([m])]
    else:
        spans = []
    for a, b in spans:
        seen = set()
        for e in ks:
            if not a <= e["t"] < b:
                continue
            for p, opp, won in ((e["k"], e["v"], True), (e["v"], e["k"], False)):
                if p not in seen:
                    seen.add(p)
                    out.append({"p": p, "opp": opp, "won": won, "kill": e, "t0": a})
    return out


def _dist(e, m: dict) -> float | None:
    """How far apart the two were, in seconds of sprinting (see run_speed): maps are drawn at different sizes, so minimap
    pixels don't compare from one to the next."""
    a, b = e.get("kat"), e.get("vat")
    return math.hypot(a[0] - b[0], a[1] - b[1]) / run_speed(m) if a and b else None


def fights(ms: list[dict]) -> dict:
    """Per player across the maps: {player: {maps, kills, deaths (the kills the video saw), k_off, d_off (the saved
    scoreboard's), traded, trade_kills, avenge_n, avenged (teammates killed with them close enough to trade, and how many of those
    they avenged), open_k, open_d, doubles, triples, quads, life, close, mid, long (kills at each range), close_d, mid_d, long_d}} plus h2h {killer: {victim: n}}, open_h2h {player: {opponent: their opening duels against them won}} and open_l2h (lost), runs (longest unanswered streaks) and
    the fight-range cut points."""
    P = defaultdict(lambda: defaultdict(float))
    h2h = defaultdict(Counter); oh2h = defaultdict(Counter); ol2h = defaultdict(Counter); trade_h2h = defaultdict(Counter)
    runs = []
    dists = [d for m in ms for e in m["kills"] if e["k"] and e["v"] for d in [_dist(e, m)] if d is not None]
    cuts = _terciles(dists)
    for m in ms:
        for p in m["team"]:
            P[p]["maps"] += 1
            ok, od = off(m, p, "kills"), off(m, p, "deaths")
            fk = sum(1 for e in m["kills"] if e["k"] == p); fd = sum(1 for e in m["kills"] if e["v"] == p)
            P[p]["k_off"] += fk if ok is None else ok          # K/D from the saved scoreboard (the video can start late)
            P[p]["d_off"] += fd if od is None else od
        ks = m["kills"]; run = run_speed(m)
        for i, e in enumerate(ks):
            if e["k"]:
                P[e["k"]]["kills"] += 1
            if e["k"] and e["v"] and e["kt"] != e["vt"] and e.get("vat"):
                # a teammate died: everyone close enough to trade had the chance, and somebody may have taken it
                by = {f["k"] for f in ks[i + 1:i + 14] if f["v"] == e["k"] and 0 <= f["t"] - e["t"] <= TRADE_SEC}
                for q in _mates(m, e["v"]):
                    s = _near(m["pos"].get(q) or [], e["t"], 1.6)
                    if s and math.hypot(e["vat"][0] - s[1], e["vat"][1] - s[2]) / run <= BACKUP:
                        P[q]["avenge_n"] += 1; P[q]["avenged"] += q in by
            if e["v"]:
                P[e["v"]]["deaths"] += 1
                P[e["v"]]["traded"] += e["traded"]
            if e["k"] and e["v"]:
                h2h[e["k"]][e["v"]] += 1
                # a trade kill: this victim had just killed one of the killer's teammates
                if any(f["k"] == e["v"] and f["vt"] == e["kt"] and f["v"] != e["k"] and 0 <= e["t"] - f["t"] <= TRADE_SEC for f in ks[max(0, i - 12):i]):
                    P[e["k"]]["trade_kills"] += 1
                    trade_h2h[e["k"]][e["v"]] += 1
                d = _dist(e, m)
                if d is not None and cuts:
                    r_ = ("close", "mid", "long")[0 if d <= cuts[0] else 1 if d <= cuts[1] else 2]
                    P[e["k"]][r_] += 1; P[e["v"]][r_ + "_d"] += 1
        for o in opening_fights(m):
            P[o["p"]]["open_k" if o["won"] else "open_d"] += 1
            (oh2h if o["won"] else ol2h)[o["p"]][o["opp"]] += 1
        for mk in m["multi"]:
            P[mk["player"]]["doubles" if mk["kills"] == 2 else "triples" if mk["kills"] == 3 else "quads"] += 1
        if m["mode"] != "SND" and m["seconds"]:
            for p, L in lives(m).items():                        # each life, spawn to death, as the video saw it
                done = [b - a for a, b, how in L if how == "died" and b > a]
                P[p]["life_sum"] += sum(done); P[p]["life_n"] += len(done)
        # unanswered runs: kills by one team with no reply
        cur, start, who = 0, None, None
        for e in ks + [{"t": 1e9, "kt": None}]:
            if e.get("kt") and e["kt"] == who:
                cur += 1
                continue
            if cur >= 4:
                runs.append({"n": cur, "team": who, "players": sorted(p for p, t in m["team"].items() if t == who), "map": m["map"],
                             "mode": m["mode"], "label": m["label"], "t0": start, "id": m["id"]})
            cur, start, who = (1, e["t"], e["kt"]) if e.get("kt") else (0, None, None)
    out = {}
    for p, v in P.items():
        v = dict(v)
        v["life"] = v["life_sum"] / v["life_n"] if v.get("life_n") else None
        out[p] = v
    runs.sort(key=lambda r: (-r["n"], str(r["label"])))
    return {"players": out, "h2h": {k: dict(v) for k, v in h2h.items()}, "open_h2h": {k: dict(v) for k, v in oh2h.items()},
            "open_l2h": {k: dict(v) for k, v in ol2h.items()},
            "trade_h2h": {k: dict(v) for k, v in trade_h2h.items()}, "runs": runs, "cuts": cuts}


def _terciles(xs: list[float]):
    if len(xs) < 9:
        return None
    s = sorted(xs)
    return s[len(s) // 3], s[2 * len(s) // 3]


# ---------------------------------------------------------------- Hardpoint
def score_lines(m: dict) -> dict:
    """{"A": [(t, score)], "B": [...]} cleaned to changes only."""
    out = {}
    for tm, line in m["score"].items():
        o = []
        for t, v in line:
            if not o or v != o[-1][1]:
                o.append((t, v))
        out[tm] = o
    return out


def _at(line, t):
    v = 0
    for tt, vv in line:
        if tt > t:
            break
        v = vv
    return v


def leads(m: dict) -> dict:
    """Seconds each team led, lead changes, the biggest deficit the winner came back from, and of: the seconds that is out of.
    A Hardpoint or SnD game is over with its last point (what the recording runs on for isn't a lead); a Hijack game goes
    on to its clock."""
    L = score_lines(m)
    ts = sorted({t for ln in L.values() for t, _ in ln} | ({m["seconds"]} if m["mode"] == "HJ" else set()))
    lead = {"A": 0.0, "B": 0.0}; changes = 0; last = None; worst = 0
    for t0, t1 in zip(ts, ts[1:] + ts[-1:]):
        a, b = _at(L.get("A", []), t0), _at(L.get("B", []), t0)
        if a != b:
            ahead = "A" if a > b else "B"
            lead[ahead] += t1 - t0
            if last and ahead != last:
                changes += 1
            last = ahead
            if ahead != m["winner"]:
                worst = max(worst, abs(a - b))
    return {"lead": lead, "changes": changes, "comeback": worst, "of": max(ts[-1] - ts[0], 1.0) if ts else 1.0}


HILL_SEC = 60        # a Hardpoint hill is up this long


_KEPT: dict = {}         # {one game's reading: what's been worked out from it}: a page asks for the same things of the same games over and over


def _kept(m: dict, name: str, make):
    """Something worked out from one game alone, worked out once. (Not to be changed by whoever asks for it.)"""
    c = m.setdefault("_kept", {})
    if name not in c:
        c[name] = make()
    return c[name]


def _reading(d: dict) -> tuple:
    """What tells one game's reading from another: a new reading, or an edit to who was who or who was away, starts over."""
    x = d.get("data") or {}
    ks, ps = x.get("kills") or [], x.get("positions") or {}
    return (d["_id"], str(d.get("reader") or x.get("reader")), d.get("uploaded") and str(d["uploaded"]), d.get("alpha"), repr(d.get("players")), repr(d.get("away")), x.get("seconds"),
            len(ks), round(sum(float(e["t"]) for e in ks), 2), sum(len(v) for v in ps.values()), len(x.get("banners") or []), len(x.get("hill_states") or []),
            repr([v[-1] for v in ps.values() if v]), repr([(k, v[-1:]) for k, v in (x.get("score") or {}).items() if isinstance(v, list)]))


def hills(m: dict) -> list[dict]:
    """_hills(), worked out once a game."""
    return list(_kept(m, "hills", lambda: _hills(m)))


def _hills(m: dict) -> list[dict]:
    """Hardpoint hill by hill: [{n, p, t0, t1, a, b, winner, spot, names, partial, exact}].

    Rotations come from the "Hardpoint Available" banners, with any the video missed filled in a minute apart.
    p: which rotation of the game it is (1 = the game's first hill), so a recording that starts late still lines up:
      - the recording starts at 0–0: the first rotation it sees is the game's first (exact);
      - it starts with points on the board: the stretch before the first banner is the end of a rotation already
        under way (partial), and the points scored so far say how many rotations have passed (a rotation can't give
        out more than 60). When only the first rotation had passed, all the earlier points belong to it, so its
        a/b are the real totals for that hill.
    a/b: points each team scored while the hill was up. spot: where the hill is on the minimap (the middle of where
    players stood while their hill time went up). names: the hill banners read for it."""
    av = sorted({b["t"] for b in m["banners"] if b["event"].lower().startswith("hardpoint available")})
    if not av:
        return []
    # a hill is up exactly a minute, so the banners fall on one beat. One that's behind it had to wait for another
    # message to clear (never early): it goes back on the beat
    late = [t - av[0] - HILL_SEC * round((t - av[0]) / HILL_SEC) for t in av]
    beat = sorted(late)[len(late) // 2]
    av = sorted({round(t - (d - beat) if .8 < d - beat <= 8 else t) for t, d in zip(av, late)})
    marks = [av[0]] + [t for i, t in enumerate(av[1:]) if t - av[i] > 20]
    L = score_lines(m)
    firsts = [ln[0] for ln in m["score"].values() if ln]
    start = min((t for t, _ in firsts), default=marks[0])
    pts0 = sum(v for _, v in firsts)                                 # points already on the board when the video starts
    exact = pts0 == 0
    while marks[0] - HILL_SEC >= start - 5:                         # whole rotations before the first banner the video caught
        marks.insert(0, marks[0] - HILL_SEC)
    full = []
    for t in marks:                                                 # a missed banner in the middle
        while full and t - full[-1] > HILL_SEC * 1.5:
            full.append(full[-1] + HILL_SEC)
        full.append(t)
    rows = [(t, False) for t in full]
    p0 = 1
    if not exact:
        at_first = _at(L.get("A", []), full[0]) + _at(L.get("B", []), full[0])
        passed = max(1, math.ceil(at_first / HILL_SEC))             # rotations finished before the first banner
        p0 = passed + 1
        if full[0] - start > 3:
            rows.insert(0, (start, True)); p0 = passed
    out = []
    for i, (t0, part) in enumerate(rows):
        t1 = rows[i + 1][0] if i + 1 < len(rows) else m["seconds"]
        base_a, base_b = _at(L.get("A", []), t0), _at(L.get("B", []), t0)
        if part and p0 == 1:                                         # the video joined the first hill: every earlier point was scored on it
            base_a = base_b = 0
        a = _at(L.get("A", []), t1) - base_a
        b = _at(L.get("B", []), t1) - base_b
        pts = []
        for pl, ln in m["lines"].items():
            pos = m["pos"].get(pl) or []
            c4 = ln.get("c4") or []
            for (_, v0), (tt, v1) in zip(c4, c4[1:]):
                if t0 <= tt <= t1 and v1 > v0:
                    q = _near(pos, tt, 1.5)
                    if q:
                        pts.append((q[1], q[2]))
        spot = _zone_centre(pts) if len(pts) >= 4 else None
        zone = pts
        names = [b_["event"].split(":", 1)[1].strip() for b_ in m["banners"] if b_["event"].startswith("Hill:") and t0 - 1 <= b_["t"] <= t0 + 20]
        out.append({"n": i + 1, "p": p0 + i, "t0": t0, "t1": t1, "a": a, "b": b, "winner": "A" if a > b else "B" if b > a else None,
                    "spot": spot, "zone": zone, "names": names, "joined": part, "exact": exact,
                    "cut": i == len(rows) - 1 and not part and t1 - t0 < HILL_SEC - 3})       # the game ended while it was up
    return out


def _zone_centre(pts) -> tuple[float, float]:
    """The middle of a hill from where players stood on it: halfway across the spread of their spots (ignoring the
    farthest 5% each way). Players hug cover inside a hill, so the plain middle of their spots leans to one side;
    halfway across the spread lands on the hill's centre (within a few minimap pixels on Lithium)."""
    xs, ys = sorted(x for x, _ in pts), sorted(y for _, y in pts)
    q = lambda v, f: v[min(len(v) - 1, int(f * (len(v) - 1) + .5))]  # noqa: E731
    return ((q(xs, .05) + q(xs, .95)) / 2, (q(ys, .05) + q(ys, .95)) / 2)


def hill_map(ms: list[dict], map_name: str) -> list[dict]:
    """The hills on one Hardpoint map, found by where they are on the minimap across every VOD'd game on it:
    [{key, name ("P1"...), spot, ups: [(map entry, hill)], read}]. A map's hills come round in a fixed order, so each
    hill is named by its place in that order (P1 is the game's first hill). Games recorded from the start fix the order;
    a game that started late is turned to line up with them (or, with nothing to go on, by its score). `read` is the
    hill banner as the video read it (the reader can mix those names up; the spot can't). r: the hill's size, how far
    from its spot players stood while their hill time went up (most of them), in minimap pixels."""
    games = sorted([m for m in ms if m["mode"] == "HP" and m["map"] == map_name], key=lambda m: (str(m["date"] or ""), m["id"]))
    per = [(m, [h for h in hills(m) if h["spot"]]) for m in games]
    cl: list[dict] = []
    for m, hs in per:
        for h in hs:
            x, y = h["spot"]
            c = next((c for c in cl if math.hypot(c["spot"][0] - x, c["spot"][1] - y) <= 32), None)
            if c is None:
                c = {"spot": (x, y), "ups": [], "pts": []}; cl.append(c)
            c["ups"].append((m, h)); c["pts"].append((x, y))
            c["spot"] = (sum(p[0] for p in c["pts"]) / len(c["pts"]), sum(p[1] for p in c["pts"]) / len(c["pts"]))
    if not cl:
        return []
    K = len(cl)
    slot = lambda p, shift=0: (p - 1 + shift) % K  # noqa: E731
    vote = defaultdict(Counter)
    exact_games = [(m, hs) for m, hs in per if hs and hs[0]["exact"]]
    for m, hs in exact_games:
        for h in hs:
            vote[id(next(c for c in cl if (m, h) in [(a, b) for a, b in c["ups"]]))][slot(h["p"])] += 10
    shifts = {}
    for m, hs in per:
        if not hs or hs[0]["exact"]:
            shifts[id(m)] = 0
            continue
        best, best_s = -1, 0
        for sh in range(K):                                          # line this game up with the games that started on time
            agree = sum(vote[id(c)][slot(h["p"], sh)] for h in hs for c in cl if any(x is h for _, x in c["ups"]))
            if agree > best or (agree == best and sh == 0):
                best, best_s = agree, sh
        shifts[id(m)] = best_s
    for c in cl:
        votes = Counter()
        for m, h in c["ups"]:
            votes[slot(h["p"], shifts[id(m)])] += 10 if h["exact"] else 1
        c["slot"] = votes.most_common(1)[0][0]
        reads = Counter(n for _, h in c["ups"] for n in h["names"] if sum(ch.isalpha() for ch in n) >= 5)
        c["read"] = reads.most_common(1)[0][0] if reads else None
    # two clusters claiming one slot: the one with fewer votes takes the nearest free slot
    used = {}
    for c in sorted(cl, key=lambda c: -len(c["ups"])):
        sl = c["slot"]
        while sl in used:
            sl = (sl + 1) % K
        used[sl] = c; c["slot"] = sl
    for c in cl:
        c["key"] = c["slot"]; c["name"] = f"P{c['slot'] + 1}"
        d = sorted(math.hypot(x - c["spot"][0], y - c["spot"][1]) for _, h in c["ups"] for x, y in h.get("zone") or [])
        c["r"] = min(max(d[int(.85 * (len(d) - 1))] if len(d) >= 6 else HILL_R, 16.0), 48.0)
    return sorted(cl, key=lambda c: c["key"])


def hill_phases(ms: list[dict]) -> dict:
    """{player: {Early, Middle, Late: average hill seconds per map in that third}, n}. Hill time the recording didn't see
    still counts: what the scoreboard showed when the video started goes to Early (it was earned before), and anything
    the saved scoreboard has beyond the video's last reading goes to Late, so the three add up to the official total."""
    acc = defaultdict(lambda: defaultdict(float))
    for m in ms:
        if m["mode"] != "HP" or not m["seconds"]:
            continue
        T = m["seconds"]
        for p, ln in m["lines"].items():
            c4 = ln.get("c4") or []
            if not c4:
                continue
            edges = [c4[0][0], T / 3, 2 * T / 3, T + 1]
            got = [_at(c4, edges[i + 1]) - _at(c4, edges[i]) for i in range(3)]
            got[0] += c4[0][1]                                       # already on the scoreboard when the recording started
            o = off(m, p, "hill_time")
            if o is not None and o > sum(got):
                got[2] += o - sum(got)
            for i, ph in enumerate(PHASES):
                acc[p][ph] += got[i]
            acc[p]["n"] += 1
    return {p: {ph: v[ph] / v["n"] for ph in PHASES} | {"n": int(v["n"])} for p, v in acc.items() if v["n"]}


def hill_control(ms: list[dict], map_name: str) -> tuple[list[dict], dict]:
    """Each player's hill time on each hill of one map, as seconds per full rotation: the time they got while a hill was
    up, scaled to a whole minute of it. A hill the game ended on early counts only the seconds it was up; a first hill
    the recording joined late gets the hill time already on the scoreboard (all earned on it). Returns (hills from
    hill_map, {(hill key, player): {got, up, rot, per}})."""
    hm = hill_map(ms, map_name)
    acc: dict = {}
    for c in hm:
        for m, h in c["ups"]:
            up = h["t1"] - h["t0"]
            for p in m["team"]:
                if away_overlap(m, p, h["t0"], h["t1"]) >= 0.5:      # away for this hill: not one of their rotations
                    continue
                c4 = (m["lines"].get(p) or {}).get("c4") or []
                got = _at(c4, h["t1"]) - _at(c4, h["t0"])
                if h["joined"] and h["p"] == 1 and c4:
                    got += c4[0][1]; up = HILL_SEC                    # the whole first hill, mostly before the video
                a = acc.setdefault((c["key"], p), {"got": 0.0, "up": 0.0, "rot": 0})
                a["got"] += got; a["up"] += max(up, 1.0); a["rot"] += 1
    for a in acc.values():
        a["per"] = a["got"] / a["up"] * HILL_SEC
    return hm, acc


# ---------------------------------------------------------------- Search and Destroy
# What a player did for their team in a round, the first of these that's true: they got a kill, they were alive at the end of it, or a teammate
# killed whoever killed them (within TRADE_SEC). Or they got an assist, as in Valorant's KAST. The scoreboard has how many assists they had on the
# map but nothing says when, so a round with none of the first three counts for as much as the chance that one of them was in it (assist_chances)
IMPACT = ("kill", "alive", "traded")


def assist_chances(m: dict, p: str, rs: list[dict]) -> list[float]:
    """The chance, for each round (rs: snd()'s), that at least one of this player's assists on the map was in it. An assist is on a teammate's kill, made
    while they were alive or within TRADE_SEC of their death (what they'd done to the enemy has healed after that), and one kill gives them one
    assist at most. With nothing more to go on, any of those kills is as likely as another to be one of them."""
    n = int(off(m, p, "assists") or 0); mine = m["team"].get(p); could = []
    for r in rs:
        died = next((e["t"] for e in r["kills"] if e["v"] == p), None)
        could.append(sum(1 for e in r["kills"] if e["k"] and e["k"] != p and e["kt"] == mine and (died is None or e["t"] <= died + TRADE_SEC)) if p in r["did"] else 0)
    of = sum(could); n = min(n, of)
    return [0.0 if not n or not c else 1 - math.comb(of - c, n) / math.comb(of, n) for c in could]


def last_alive(m: dict, r: dict) -> list[dict]:
    """The players left as the last of their team in a round: [{player, team, vs, t}], vs = the enemies alive then.
    Read from the kill feed, to the moment. The game's own "Last Alive" message comes about 3 seconds later, or never
    when the round is over by then, so it only fills in what the feed can't show (a teammate who left the match)."""
    inr = [e for e in m["kills"] if r["end0"] < e["t"] <= r["t1"] + 0.5]
    alive = {s: {p for p, x in m["team"].items() if x == s} for s in ("A", "B")}
    out = {}
    for i, e in enumerate(inr):
        mine, foes = alive.get(e["vt"]), alive.get("B" if e["vt"] == "A" else "A")
        if not mine or e["v"] not in mine:
            continue
        mine.discard(e["v"])
        if len(mine) != 1 or not foes:
            continue
        p = next(iter(mine))
        if r["t1"] - e["t"] >= 3 or any(p in (x["k"], x["v"]) for x in inr[i + 1:]):     # not a round that just ended there and then
            out[p] = {"player": p, "team": e["vt"], "vs": len(foes), "t": e["t"]}
    for b in m["banners"]:
        if b["event"] == "Last Alive" and b["player"] and b["player"] not in out and r["end0"] < b["t"] <= r["t1"] + 0.5:
            me = m["team"].get(b["player"]); foe = "B" if me == "A" else "A"
            left = sum(x == foe for x in m["team"].values()) - sum(e["vt"] == foe and e["t"] <= b["t"] + 0.5 for e in inr)
            out[b["player"]] = {"player": b["player"], "team": me, "vs": max(left, 1), "t": b["t"]}
    return sorted(out.values(), key=lambda s: s["t"])


def snd(ms: list[dict]) -> dict:
    """Per player: rounds, survived, impact (rounds with a kill, a survival, a traded death or, by its chance, an assist: IMPACT), clutch_tries, alive_wins (of those tries), clutch_n and clutch_wins (against two or more), kill_time (avg seconds into the round), plants.
    Per map: rounds with first blood and conversion; plants by site and how those rounds ended."""
    P = defaultdict(lambda: defaultdict(float))
    fb_rounds = fb_won = 0
    sites = defaultdict(lambda: {"A": 0, "B": 0, "won": 0, "n": 0})
    per_map = []
    for m in ms:
        if m["mode"] != "SND":
            continue
        R = rounds(m)
        firsts = {id(e) for e in openings(m)}
        rows = []
        for r in R:
            inr = [e for e in m["kills"] if r["end0"] < e["t"] <= r["t1"] + 0.5]
            dead = {e["v"] for e in inr if e["v"]}
            gone = {p for p in m["team"] if away_overlap(m, p, r["t0"], r["t1"]) >= 0.5}     # away this round: not their round
            did = {}
            for p in m["team"]:
                if p in gone:
                    continue
                P[p]["rounds"] += 1
                P[p]["survived"] += p not in dead
                did[p] = {"kills": sum(e["k"] == p for e in inr), "alive": p not in dead, "traded": any(e["v"] == p and e["traded"] for e in inr)}
                did[p]["as"] = next((w for w, yes in zip(IMPACT, (did[p]["kills"], did[p]["alive"], did[p]["traded"])) if yes), None)
                P[p]["impact"] += did[p]["as"] is not None
                if did[p]["as"]:
                    P[p]["by_" + did[p]["as"]] += 1
            for e in inr:
                if e["k"] and e["k"] not in gone:
                    P[e["k"]]["kill_t"] += max(0.0, e["t"] - r["t0"]); P[e["k"]]["kill_n"] += 1
            fb = next((e for e in inr if id(e) in firsts), None)
            if fb:
                fb_rounds += 1; fb_won += fb["kt"] == r["winner"]
            # clutches: a last player standing, and how many enemies were still alive at that moment
            sits = [{**s, "won": s["team"] == r["winner"]} for s in last_alive(m, r) if s["player"] not in gone]
            for s in sits:
                P[s["player"]]["clutch_tries"] += 1; P[s["player"]]["alive_wins"] += s["won"]        # (every round they were the last one up, a 1v1 too)
                P[s["player"]]["clutch_n"] += s["vs"] >= 2                      # the chances at a clutch among them
                P[s["player"]]["clutch_wins"] += s["won"] and s["vs"] >= 2      # a clutch: won against two or more
            pl = next((b for b in m["banners"] if b["event"].startswith("Bomb Planted") and r["end0"] < b["t"] <= r["t1"] + 0.5), None)
            site = pl["event"][-1] if pl else None
            planter = None
            if pl:
                planter = next((c["player"] for c in m["carriers"] if c["t0"] - 1 <= pl["t"] <= c["t1"] + 6), None)
                if planter:
                    P[planter]["plants"] += 1
                s = sites[m["map"]]; s[site] += 1; s["n"] += 1; s["won"] += pl["team"] == r["winner"]
            hb = next((b for b in m["banners"] if b["event"] == "Has Bomb" and r["end0"] - 2 < b["t"] <= r["t1"] and b.get("team")), None)
            attack = hb["team"] if hb else (pl["team"] if pl else None)
            rows.append({**r, "fb": fb, "clutch": [s["player"] for s in sits], "situations": sits, "away": sorted(gone), "plant": site, "planter": planter,
                         "plant_t": pl["t"] if pl else None,
                         "plant_team": pl["team"] if pl else None, "attack": attack, "kills": inr, "did": did})
        for p in m["team"]:
            for r, c in zip(rows, assist_chances(m, p, rows)):
                if (d := r["did"].get(p)) and d["as"] is None:
                    d["assist"] = c; P[p]["impact"] += c; P[p]["by_assist"] += c
        per_map.append({"id": m["id"], "rounds": rows})
    out = {}
    for p, v in P.items():
        out[p] = {**v, "kill_time": v["kill_t"] / v["kill_n"] if v.get("kill_n") else None}
    return {"players": out, "fb_rounds": fb_rounds, "fb_won": fb_won, "sites": dict(sites), "maps": {x["id"]: x["rounds"] for x in per_map}}


# ---------------------------------------------------------------- Hijack
def hijack(ms: list[dict]) -> dict:
    """Per player across Hijack maps: carry seconds, carries, carries scored, average and best push (against the
    stations, see carries()), deaths carrying (and how far they'd got), carrier kills (and how far the enemy had got),
    clears, helped clears, dunks and throw-ins (the saved scoreboard's when it has them), push speed and throws.
    Overall: conversion (carries past halfway that scored) and plants."""
    P = defaultdict(lambda: defaultdict(float))
    deep_all = defaultdict(list); speed = defaultdict(list)
    past = conv = 0
    plants = []
    for m in ms:
        h = m.get("hj")
        if m["mode"] != "HJ" or not h:
            continue
        for p in m["team"]:
            P[p]["maps"] += 1
        for pl in h["plants"]:
            plants.append({**pl, "map": m["map"], "id": m["id"]})
            if pl.get("cleared_by"):
                P[pl["cleared_by"]]["clears"] += 1
            for q in pl.get("also_clearing") or []:
                P[q]["helped"] += 1
        for p in m["team"]:                                          # dunks and throw-ins: the scoreboard's count when saved
            od, orp = off(m, p, "dunks"), off(m, p, "remote_plants")
            vd = sum(1 for pl in h["plants"] if pl.get("player") == p and pl.get("how") == "dunk")
            vt = sum(1 for pl in h["plants"] if pl.get("player") == p and pl.get("how") == "thrown in")
            P[p]["dunks"] += vd if od is None else od
            P[p]["thrown_in"] += vt if orp is None else orp
    for c in carries(ms):
        p = c["player"]
        P[p]["carry_s"] += c["seconds"]; P[p]["carries"] += 1; P[p]["scored"] += c["scored"]
        if c["push"] is not None:
            deep_all[p].append(c["push"])
            if c["push"] >= 0.5:
                past += 1; conv += c["scored"]
        if c["speed"] is not None:
            speed[p].append(c["speed"])
        if c["ended"] == "carrier killed":
            P[p]["killed_carrying"] += 1
            if c["end_push"] is not None:
                P[p]["killed_at_sum"] += c["end_push"]; P[p]["killed_at_n"] += 1
            if c.get("killer"):
                P[c["killer"]]["carrier_kills"] += 1
                if c["end_push"] is not None:
                    P[c["killer"]]["stopped_at_sum"] += c["end_push"]; P[c["killer"]]["stopped_at_n"] += 1
        if c["throw"]:
            P[p]["throws"] += 1
            P[p]["throw_" + c["throw"]["to"]] += 1
            if c["throw"]["gain"] is not None:
                P[p]["throw_gain_sum"] += c["throw"]["gain"]; P[p]["throw_gain_n"] += 1
            if c["throw"]["dist"] is not None:
                P[p]["throw_dist_sum"] += c["throw"]["dist"]; P[p]["throw_dist_n"] += 1
    for p, v in P.items():       # a throw-in is a throw: the scoreboard's throw-ins the video missed count among the throws
        extra = int(v.get("thrown_in", 0) - v.get("throw_in", 0))
        if extra > 0:
            v["throws"] += extra; v["throw_in"] += extra
    out = {}
    for p, v in P.items():
        d = deep_all.get(p, [])
        g = lambda k: v[k + "_sum"] / v[k + "_n"] if v.get(k + "_n") else None  # noqa: E731
        out[p] = {**v, "avg_deep": sum(d) / len(d) if d else None, "best_deep": max(d) if d else None,
                  "killed_at": g("killed_at"), "stopped_at": g("stopped_at"), "throw_gain": g("throw_gain"), "throw_dist": g("throw_dist"),
                  "speed": sum(speed[p]) / len(speed[p]) if speed.get(p) else None}
    return {"players": out, "past_half": past, "converted": conv, "plants": plants}


def escorts(ms: list[dict]) -> dict:
    """Carries by how close the nearest teammate stayed (average gap over the carry): within ALONE ("with"), within twice
    that ("near": a teammate a lane away, like a blocker pushed up) or further ("alone"). {key: [scored, n]}."""
    out = {"with": [0, 0], "near": [0, 0], "alone": [0, 0]}
    for c in carries(ms):
        if c["gap"] is None or c["seconds"] < 2:
            continue
        k = "with" if c["gap"] <= ALONE else "near" if c["gap"] <= 2 * ALONE else "alone"
        out[k][0] += c["scored"]; out[k][1] += 1
    return out


def possession(m: dict) -> dict:
    """Seconds each saved team held the Spike on one Hijack map."""
    h = m.get("hj") or {}
    out = {"A": 0.0, "B": 0.0}
    for c in h.get("carries") or []:
        if c.get("team") in out:
            out[c["team"]] += c["seconds"]
    return out


# ---------------------------------------------------------------- heatmaps
def spots(ms: list[dict], map_name: str, who: str | None = None, team: str | None = None) -> dict:
    """Minimap spots on one map: kills (where the killer stood), deaths (where they died), presence (once a second).
    who: one player; team: "A"/"B" (saved team) for a team view; neither: everyone."""
    kills, deaths, pres = [], [], []
    for m in ms:
        if m["map"] != map_name:
            continue
        keep = (lambda p, t: p == who) if who else (lambda p, t: t == team) if team else (lambda p, t: True)  # noqa: E731
        for e in m["kills"]:
            if e["k"] and e.get("kat") and keep(e["k"], e["kt"]):
                kills.append(e["kat"])
            if e["v"] and e.get("vat") and keep(e["v"], e["vt"]):
                deaths.append(e["vat"])
        for p, pts in m["pos"].items():
            if keep(p, m["team"].get(p)):
                pres += [(x, y) for _, x, y in pts]
    return {"kills": kills, "deaths": deaths, "presence": pres}


# ---------------------------------------------------------------- halves, routes and fight zones
def halftime(m: dict) -> float | None:
    """When the half ended on a Hijack map: a plant cut short by the half, or else the longest stretch with no Spike
    reading near the middle of the map."""
    h = m.get("hj") or {}
    cut = next((p["t"] for p in h.get("plants") or [] if p.get("ended") == "half ended"), None)
    if cut is not None:
        return cut
    tr = [t for t, _, _ in h.get("track") or []]
    gaps = [(b - a, a) for a, b in zip(tr, tr[1:]) if b - a > 10 and 0.25 * m["seconds"] < a < 0.75 * m["seconds"]]
    return max(gaps)[1] if gaps else None


def _path(pos, t0, t1):
    return [(x, y) for t, x, y in pos if t0 <= t <= t1]


JUMP_PX = 30.0       # minimap pixels: further than this (plus JUMP_PPS a second) from the spot before is a misread, not a move
JUMP_PPS = 45.0
GAP_SEC = 3.0        # unseen this long mid-route (dead, or off screen): the route ends there


def clean_path(pts_t) -> list[tuple]:
    """A route with its misreads taken out: [(t, x, y)] in, [(x, y)] out (clean_path_t keeps the times)."""
    return [(x, y) for _, x, y in clean_path_t(pts_t)]


def clean_path_t(pts_t) -> list[tuple]:
    """A route with its misreads taken out: [(t, x, y)] in and out. A spot that jumps far from the one before
    and the one after (which are close to each other) is a misread number and is dropped; a jump that stays (a misread
    run, or a respawn) ends the route there, so a route never shoots across the map."""
    q = list(pts_t)
    keep = []
    for i, p in enumerate(q):
        if 0 < i < len(q) - 1:
            a, b = q[i - 1], q[i + 1]
            far = lambda u, v: math.hypot(u[1] - v[1], u[2] - v[2]) > JUMP_PX + JUMP_PPS * abs(u[0] - v[0])  # noqa: E731
            if far(p, a) and far(p, b) and not far(a, b):
                continue
        keep.append(p)
    out = keep[:1]
    for p in keep[1:]:
        a = out[-1]
        if p[0] - a[0] > GAP_SEC or math.hypot(p[1] - a[1], p[2] - a[2]) > JUMP_PX + JUMP_PPS * abs(p[0] - a[0]):
            break
        out.append(p)
    return out


def hill_windows(ms: list[dict], map_name: str) -> dict:
    """When each hill on one Hardpoint map was up: {hill name: {map id: [(t0, t1)]}} (hill_map's names, P1...)."""
    out: dict = {}
    for c in hill_map(ms, map_name):
        for m, h in c["ups"]:
            out.setdefault(c["name"], {}).setdefault(m["id"], []).append((h["t0"], h["t1"]))
    return out


def opening_windows(ms: list[dict]) -> dict:
    """Hardpoint's opening break on each map that has the start on the recording: {map id: [(start, start + OPENING_SEC)]}."""
    out = {}
    for m in ms:
        if m["mode"] == "HP":
            hs = hills(m)
            if hs and hs[0]["t0"] >= 3 and not hs[0]["joined"]:
                out[m["id"]] = [(hs[0]["t0"], hs[0]["t0"] + OPENING_SEC)]
    return out


def during(ms: list[dict], wins: dict) -> list[dict]:
    """The map entries cut down to some stretches of time: wins {map id: [(t0, t1)]}. Kills, minimap spots and hill
    time outside them are left out, so every map figure can be drawn for "while this hill was up"."""
    out = []
    for m in ms:
        w = wins.get(m["id"])
        if not w:
            continue
        inn = lambda t: any(a <= t <= b for a, b in w)  # noqa: E731
        out.append({**m, "kills": [e for e in m["kills"] if inn(e["t"])], "pos": {p: [q for q in v if inn(q[0])] for p, v in m["pos"].items()}})
    return out


ROUTE_BEFORE, ROUTE_AFTER = 10.0, 12.0   # Hardpoint: a route to a hill runs from 10 s before it comes up until they reach it (12 s after, at most)
OPENING_SEC = 30.0   # Hardpoint's opening break: the first 30 seconds of the game, the run to (and fight for) the first hill


def routes(ms: list[dict], map_name: str, who: str | None = None, side: str | None = None, hill: str | None = None,
           team: str | None = None) -> list[dict]:
    """Paths on the minimap: [{team, player, pts, kind, t}], misreads taken out (clean_path).
    SnD: each player's start of every round, from their spawn (play back on the minimap) to 25 seconds after the round
      goes live, or to where they died before that (side: "attack"/"defense" keeps one side).
    Every route ends where the player died (died: True), never running on from their respawn.
    Hijack: every Spike carry, from pick-up to where it ended; a carry that scored runs on to the plant (the carrier
      badge goes a moment before the plant counts, with the carrier on the station).
    Hardpoint: each player's run to a new hill: from 10 seconds before it comes up until they step onto it (inside its
      size, or their hill time starting), 12 seconds after it came up at most. The opening break (the game's first
      hill, from the start, when the recording has the start) runs from the start for up to OPENING_SEC instead, and
      is marked opening: True. hill: one hill (P name) only, its later rotations (not the opening break); "OPEN": only
      the opening breaks.
    who: one player; team: one team (A/B).
    Each route also has ts: the seconds of each point, from its moment t (the hill coming up, the round going live, the
    pick-up); negative before it. That's what a time slider steps through."""
    out = []
    keep = lambda p, t: (who is None or p == who) and (team is None or t == team)  # noqa: E731
    for m in ms:
        if m["map"] != map_name:
            continue
        if m["mode"] == "SND":
            for r in snd([m])["maps"].get(m["id"], []):
                for p, t in m["team"].items():
                    if not keep(p, t):
                        continue
                    att = r["attack"] == t
                    if side and r["attack"] and (side == "attack") != att:
                        continue
                    end = min([e["t"] for e in m["kills"] if e["v"] == p and r["back"] <= e["t"] <= r["t0"] + 25] or [r["t0"] + 25])
                    tp = clean_path_t(q for q in m["pos"].get(p) or [] if r["back"] - 0.5 <= q[0] <= end + 0.3)
                    if len(tp) >= 3:
                        out.append({"team": t, "player": p, "pts": [(x, y) for _, x, y in tp], "ts": [q[0] - r["t0"] for q in tp], "id": m["id"], "label": m.get("label"),
                                    "kind": "attack" if att else "defense" if r["attack"] else None, "t": r["t0"], "round": r["n"], "died": end < r["t0"] + 25})
        elif m["mode"] == "HJ" and m.get("hj"):
            plants = sorted(m["hj"]["plants"], key=lambda q: q["t"])
            for c in m["hj"]["carries"]:
                if not keep(c["player"], c["team"]):
                    continue
                t1 = c["t1"]
                if c["ended"] in ("planted", "thrown in"):
                    pl = next((q for q in plants if c["t1"] - 1 <= q["t"] <= c["t1"] + 5 and q.get("team") == c["team"]), None)
                    if pl:
                        t1 = max(t1, pl["t"] + 0.5)
                tp = clean_path_t(q for q in m["pos"].get(c["player"]) or [] if c["t0"] <= q[0] <= t1)
                if len(tp) >= 2:
                    out.append({"team": c["team"], "player": c["player"], "pts": [(x, y) for _, x, y in tp], "ts": [q[0] - c["t0"] for q in tp],
                                "kind": c["ended"], "t": c["t0"], "goal": goal_of(m, c["team"], c["t0"])})
        elif m["mode"] == "HP":
            cl = hill_map([x for x in ms if x["map"] == map_name and x["mode"] == "HP"], map_name)
            hm = {(id(m_), h_["n"]): c_ for c_ in cl for m_, h_ in c_["ups"]}
            for i, h in enumerate(hills(m)):
                c = hm.get((id(m), h["n"]))
                name = c["name"] if c else None
                opening = i == 0 and h["t0"] >= 3          # the game's first hill, with the start on the recording
                if h["joined"] or not c or (hill == "OPEN" and not opening) or (hill and hill != "OPEN" and (name != hill or opening)):
                    continue
                if opening:
                    a, b = h["t0"], h["t0"] + OPENING_SEC
                else:
                    a, b = max(0.0, h["t0"] - ROUTE_BEFORE), h["t0"] + ROUTE_AFTER
                x0, y0 = c["spot"]; R = c.get("r") or HILL_R
                for p, t in m["team"].items():
                    if not keep(p, t):
                        continue
                    c4 = (m["lines"].get(p) or {}).get("c4") or []
                    tick = next((t1 for (_, v0), (t1, v1) in zip(c4, c4[1:]) if v1 > v0 and h["t0"] + 0.5 <= t1 <= b), None)
                    died = [e["t"] for e in m["kills"] if e["v"] == p and a <= e["t"] <= b]
                    a_ = max([d + 0.5 for d in died if d < h["t0"] - 3] or [a])    # died early on: the run starts from their respawn
                    end = min([d for d in died if d >= a_] or [b])                  # killed on the way: the run ends there
                    seg, reached = [], False
                    for q in m["pos"].get(p) or []:
                        if a_ <= q[0] <= end + 0.3:
                            seg.append(q)
                            if q[0] >= h["t0"] and (math.hypot(q[1] - x0, q[2] - y0) <= R or (tick is not None and q[0] >= tick)):
                                reached = True
                                break                         # they're on it
                    tp = clean_path_t(seg)
                    if len(tp) >= 3:
                        out.append({"team": t, "player": p, "pts": [(x, y) for _, x, y in tp], "ts": [q[0] - h["t0"] for q in tp],
                                    "kind": f"to {name}", "t": h["t0"], "hill": name, "opening": opening, "died": not reached and end < b})
    return out


def zones(ms: list[dict], map_name: str, who: str | None = None, team: str | None = None, cell: float = 26.0) -> list[dict]:
    """Fights won and lost by area of the minimap: [{x, y, won, lost}] for squares `cell` wide. A fight is won where the
    player (or team) got a kill, from where they stood, and lost where they died."""
    acc = defaultdict(lambda: [0, 0])
    for m in ms:
        if m["map"] != map_name:
            continue
        for e in m["kills"]:
            if e["k"] and e.get("kat") and ((who and e["k"] == who) or (not who and (team is None or e["kt"] == team))):
                acc[(int(e["kat"][0] // cell), int(e["kat"][1] // cell))][0] += 1
            if e["v"] and e.get("vat") and ((who and e["v"] == who) or (not who and (team is None or e["vt"] == team))):
                acc[(int(e["vat"][0] // cell), int(e["vat"][1] // cell))][1] += 1
    return [{"x": (i + .5) * cell, "y": (j + .5) * cell, "won": w, "lost": lo} for (i, j), (w, lo) in acc.items()]


# ---------------------------------------------------------------- positions: spacing, pace and fights
ALONE = 2.4         # seconds of sprinting: a Spike carrier with a teammate this close is escorted (about the usual gap between teammates)
BACKUP = 3.0        # seconds of sprinting: a teammate this close can trade (a death is avenged 40% of the time inside it, 18% past it)
MOVING = 4.0        # minimap pixels a second: slower than this is holding still
ROT_BEFORE = 10.0   # seconds before a hill comes up that its rotation fight starts (killed earlier than that, a player is back for it)
ROT_AFTER = 12.0    # and after: by now both teams have come and one is settling in. Of 0 to 20 s, the kills up to here say the most
                    # about who takes the hill, and so does who has more players on it (more players on it by then: won 27 of 36; first on it: 23 of 41)


def _near(pts: list, t: float, within: float = 0.9):
    """The spot in a player's 1-a-second track closest in time to t, if one is close enough."""
    best = None
    lo, hi = 0, len(pts)
    while lo < hi:                                   # tracks are in time order
        mid = (lo + hi) // 2
        if pts[mid][0] < t:
            lo = mid + 1
        else:
            hi = mid
    for i in (lo - 1, lo):
        if 0 <= i < len(pts) and abs(pts[i][0] - t) <= within and (best is None or abs(pts[i][0] - t) < abs(best[0] - t)):
            best = pts[i]
    return best


def _mates(m: dict, p: str) -> list[str]:
    return [q for q, t in m["team"].items() if q != p and t == m["team"].get(p)]


def spacing(ms: list[dict]) -> dict:
    """Per player: average gap to the nearest teammate (seconds of sprinting, so every map counts alike), seconds counted,
    and deaths with no teammate within BACKUP: {player: {gap, n, deaths, alone}}."""
    acc = defaultdict(lambda: defaultdict(float))
    for m in ms:
        run = run_speed(m)

        def gaps():                                  # (added up player by player, in this game's pixels)
            out = {}
            for p, pts in m["pos"].items():  # noqa: B023
                mates = [m["pos"].get(q) or [] for q in _mates(m, p)]  # noqa: B023
                near = [min(d) for t, x, y in pts for d in [[math.hypot(x - q[1], y - q[2]) for tr in mates for q in [_near(tr, t)] if q]] if d]
                if near:
                    out[p] = (sum(d / run for d in near), len(near))  # noqa: B023
            return out
        for p, (gap, n) in _kept(m, "gaps", gaps).items():
            acc[p]["gap"] += gap; acc[p]["n"] += n
        for e in m["kills"]:
            if not e["v"] or not e.get("vat"):
                continue
            mates = [m["pos"].get(q) or [] for q in _mates(m, e["v"])]
            d = [math.hypot(e["vat"][0] - q[1], e["vat"][1] - q[2]) for tr in mates for q in [_near(tr, e["t"], 1.6)] if q]
            acc[e["v"]]["deaths"] += 1
            acc[e["v"]]["alone"] += (min(d) / run > BACKUP) if d else 1       # no teammate on the map at all: alone
    return {p: {"gap": v["gap"] / v["n"] if v["n"] else None, "n": int(v["n"]), "deaths": int(v["deaths"]), "alone": int(v["alone"])}
            for p, v in acc.items()}


SPRINT_OF_TOP = 0.78   # sprinting: at least this share of the map's top running speed (its 90th-percentile speed)


def _speeds(pts: list) -> list[tuple]:
    """A track's speeds, one per reading: [(t, x, y, minimap pixels a second)] at the midpoint of each step (jumps too
    big to be running, a misread or a respawn, are dropped)."""
    out = []
    for a, b in zip(pts, pts[1:]):
        dt = b[0] - a[0]
        if 0 < dt <= 1.6:
            v = math.hypot(b[1] - a[1], b[2] - a[2]) / dt
            if v < 60:
                out.append(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2, v))
    return out


def _all_speeds(m: dict) -> dict:
    """{player: _speeds() of their track}, worked out once a game."""
    return _kept(m, "speeds", lambda: {p: _speeds(pts) for p, pts in m["pos"].items()})


def run_speed(m: dict) -> float:
    """A full sprint on this map, in minimap pixels a second (the lobby's 90th-percentile moving speed). Everyone sprints
    about as fast in the game, but maps are drawn at different sizes (a sprint covers 23 pixels on Lotus, 28 on Lithium), so
    distances between players are measured in seconds of it."""
    def work():
        v = sorted(x[3] for sp in _all_speeds(m).values() for x in sp if x[3] >= MOVING)
        return v[int(.9 * (len(v) - 1))] if len(v) >= 50 else 18.0 / SPRINT_OF_TOP
    return _kept(m, "run", work)


def sprint_speed(m: dict) -> float:
    """The speed (minimap pixels a second) above which a player on this map counts as sprinting: SPRINT_OF_TOP of a full
    sprint there."""
    return SPRINT_OF_TOP * run_speed(m)


def pace(ms: list[dict]) -> dict:
    """How much they move. Per player: speed against everyone else on the same map (1.00 = that map's average, so maps
    of different sizes compare), share of time moving, and seconds counted: {player: {pace, moving, n, hold, walk,
    sprint, off}}. hold / walk / sprint: the movement mix, shares of their time holding still (under MOVING), on the
    move, and sprinting (sprint_speed()). off: Hardpoint only, their pace while off the hill that's up (so holding a
    hill doesn't count against them), 1.00 = everyone's average off the hill; None without Hardpoint."""
    acc = defaultdict(lambda: defaultdict(float))
    spots = {}
    for m in ms:
        sp = {p: v for p, v in _all_speeds(m).items() if len(v) >= 20}
        if not sp:
            continue
        lobby = sum(x[3] for v in sp.values() for x in v) / sum(len(v) for v in sp.values())
        fast = sprint_speed(m)
        up = []
        if m["mode"] == "HP":                        # the hill that's up at each moment, and its spot
            if m["map"] not in spots:
                spots[m["map"]] = hill_map([x for x in ms if x["map"] == m["map"] and x["mode"] == "HP"], m["map"])
            byn = {}
            for c in spots[m["map"]]:
                for m_, h in c["ups"]:
                    if m_["id"] == m["id"]:
                        byn[h["n"]] = (c["spot"], c.get("r") or HILL_R)
            up = [(h["t0"], h["t1"]) + byn[h["n"]] for h in hills(m) if h["n"] in byn]
        off = {}
        if up:                                       # speeds while off the hill that's up (or between hills)
            for p, v in sp.items():
                off[p] = [x[3] for x in v if not any(u[0] <= x[0] <= u[1] and math.hypot(x[1] - u[2][0], x[2] - u[2][1]) <= u[3] for u in up)]
            o_all = [x for v in off.values() for x in v]
            lobby_off = sum(o_all) / len(o_all) if o_all else 1.0      # 1.00 = everyone's average off the hill
        for p, v in sp.items():
            n = len(v)
            acc[p]["pace"] += (sum(x[3] for x in v) / n) / max(lobby, 1e-6) * n
            acc[p]["moving"] += sum(1 for x in v if x[3] >= MOVING)
            acc[p]["sprint"] += sum(1 for x in v if x[3] >= fast)
            acc[p]["n"] += n
            for sv in off.get(p, []):
                acc[p]["off_sum"] += sv / max(lobby_off, 1e-6); acc[p]["off_n"] += 1
    out = {}
    for p, v in acc.items():
        if not v["n"]:
            continue
        mv, sr = v["moving"] / v["n"], v["sprint"] / v["n"]
        out[p] = {"pace": v["pace"] / v["n"], "moving": mv, "n": int(v["n"]), "hold": 1 - mv, "walk": mv - sr, "sprint": sr,
                  "off": v["off_sum"] / v["off_n"] if v["off_n"] >= 30 else None}
    return out


def lives(m: dict) -> dict:
    """_lives(), worked out once a game."""
    return _kept(m, "lives", lambda: _lives(m))


def _lives(m: dict) -> dict:
    """{player: [(spawn, end, how)]}: each life on a respawn map (Hardpoint, Hijack). A life starts at the map's start
    or when the player respawns (their marker can stay where they died for a few seconds: that isn't them back yet); it ends
    with their death (or the map's end)."""
    out = {}
    for p in m["team"]:
        pts = m["pos"].get(p) or []
        deaths = [(e["t"], e) for e in m["kills"] if e["v"] == p]
        L, start = [], (pts[0][0] if pts else 0.0)
        for d, e in deaths + [(m["seconds"], None)]:
            if start is not None and d > start and not away_overlap(m, p, start, d):
                L.append((start, d, "died" if d != m["seconds"] else "end"))
            back = _respawn(m, p, e) if e else None
            start = back[0] if back else next((q[0] for q in pts if q[0] > d + 1.0), None)
        out[p] = L
    return out


def first_fight(ms: list[dict]) -> dict:
    """Seconds from spawning (or a round starting, in SnD) to the player's first kill or death: {player: [seconds]}."""
    out = defaultdict(list)
    for m in ms:
        if m["mode"] == "SND":
            for r in snd([m])["maps"].get(m["id"], []):
                for p in m["team"]:
                    if p in r["away"]:
                        continue
                    t = next((e["t"] for e in r["kills"] if p in (e["k"], e["v"])), None)
                    if t is not None:
                        out[p].append(t - r["t0"])
            continue
        for p, L in lives(m).items():
            for a, b, _ in L:
                t = next((e["t"] for e in m["kills"] if a <= e["t"] <= b + 0.3 and p in (e["k"], e["v"])), None)
                if t is not None and t - a <= 90:
                    out[p].append(t - a)
    return dict(out)


def spawn_kills(ms: list[dict], map_name: str | None = None, within: float = 4.0) -> list[dict]:
    """Kills of a player within `within` seconds of them spawning (Hardpoint, Hijack): the spawn traps."""
    out = []
    for m in ms:
        if m["mode"] == "SND" or (map_name and m["map"] != map_name):
            continue
        L = lives(m)
        for e in m["kills"]:
            if not e["v"]:
                continue
            life = next((a for a, b, _ in L.get(e["v"], []) if abs(b - e["t"]) < 0.3), None)
            if life is not None and e["t"] - life <= within and life > 1:
                out.append({**e, "after": e["t"] - life, "map": m["map"], "id": m["id"]})
    return out


# ---------------------------------------------------------------- Hardpoint: rotations and breaks
HILL_R = 24.0       # minimap pixels: this close to a hill's spot is on it


def rotations(ms: list[dict], map_name: str) -> list[dict]:
    """For every new hill on one map: when each team (and player) first got to it.
    [{hill (P name), id, t0, first: team, arrive: {A: s, B: s}, players: {player: s}}] (seconds after it came up;
    a team that never got there in the first 30 seconds has None). A player has got there at whichever comes first:
    their hill time starting to go up (it ticks as they step onto the hill's edge), or their minimap spot
    inside the hill (within its size, hill_map's r, of its spot)."""
    out = []
    for c in hill_map(ms, map_name):
        for m, h in c["ups"]:
            if h["joined"]:
                continue
            x, y = c["spot"]; R = c.get("r") or HILL_R
            pl, on = {}, set()
            for p in m["team"]:
                if any(h["t0"] - 1 <= q[0] <= h["t0"] + .5 and math.hypot(q[1] - x, q[2] - y) <= R for q in m["pos"].get(p) or []):
                    on.add(p)                        # standing on it as it came up (the minimap is read about once a second)
                t = next((q[0] for q in m["pos"].get(p) or [] if h["t0"] <= q[0] <= h["t0"] + 30 and math.hypot(q[1] - x, q[2] - y) <= R), None)
                c4 = (m["lines"].get(p) or {}).get("c4") or []
                tick = next((t1 for (t0_, v0), (t1, v1) in zip(c4, c4[1:]) if v1 > v0 and h["t0"] + 0.5 <= t1 <= h["t0"] + 31), None)
                tick = None if tick is None else max(h["t0"], tick - 0.5)          # it ticks as they step on (read every half second)
                got = [v for v in (t, tick) if v is not None]
                if got:
                    pl[p] = min(got) - h["t0"]
            arr = {t: min((v for p, v in pl.items() if m["team"].get(p) == t), default=None) for t in ("A", "B")}
            got = [t for t in ("A", "B") if arr[t] is not None]
            first = min(got, key=lambda t: arr[t]) if got else None
            out.append({"hill": c["name"], "id": m["id"], "t0": h["t0"], "first": first, "arrive": arr, "players": pl, "on": on, "team": m["team"],
                        "winner": h["winner"], "opening": h["exact"] and h["n"] == 1, "whole": h["t1"] - h["t0"] >= 40})
    return out


STATES = ("there", "ontime", "killed", "late")


def rotation_states(ms: list[dict]) -> list[dict]:
    """Every player at every rotation (the game's first hill is the opening break, not one): where the fight for it found them.
    [{player, team, id, map, hill, secs (to the hill, None if not in its first 30 s), run (the same, when they made it in one
    life: not there already, and not killed since the fight for it started), state}]:
      there   already on it as it came up;
      ontime  on it within ROT_AFTER;
      killed  not on it by then, and killed in the rotation fight (from ROT_BEFORE on);
      late    not on it by then, alive the whole time."""
    out = []
    for mp in sorted({m["map"] for m in ms if m["mode"] == "HP"}):
        games = {m["id"]: m for m in ms if m["map"] == mp and m["mode"] == "HP"}
        for r in rotations(list(games.values()), mp):
            if r["opening"]:
                continue
            m = games[r["id"]]
            for p, t in r["team"].items():
                if away_overlap(m, p, r["t0"] - ROT_BEFORE, r["t0"] + ROT_AFTER) >= 0.5:
                    continue
                s = 0.0 if p in r["on"] else r["players"].get(p)
                ds = [e["t"] - r["t0"] for e in m["kills"] if e["v"] == p and -ROT_BEFORE <= e["t"] - r["t0"] <= 31]
                died = any(d <= ROT_AFTER for d in ds)
                out.append({"player": p, "team": t, "id": r["id"], "map": mp, "hill": r["hill"], "secs": s,
                            "run": s if s is not None and s > .5 and not any(d < s for d in ds) else None,
                            "state": "there" if s is not None and s <= .5 else "ontime" if s is not None and s <= ROT_AFTER else "killed" if died else "late"})
    return out


def numbers_on_hill(ms: list[dict]) -> dict:
    """What a rotation is worth: of the hills one team had more players on by ROT_AFTER, how many it won; and the same for the team
    that got there first. {more: (won, of), first: (won, of)}."""
    more, first = [0, 0], [0, 0]
    for mp in sorted({m["map"] for m in ms if m["mode"] == "HP"}):
        for r in rotations([m for m in ms if m["map"] == mp and m["mode"] == "HP"], mp):
            if r["opening"] or not r["whole"] or not r["winner"]:
                continue
            n = Counter(r["team"][p] for p, s in r["players"].items() if s <= ROT_AFTER)
            if n["A"] != n["B"]:
                more[1] += 1; more[0] += (n["A"] > n["B"]) == (r["winner"] == "A")
            if r["first"] and r["arrive"]["A"] != r["arrive"]["B"]:
                first[1] += 1; first[0] += r["first"] == r["winner"]
    return {"more": tuple(more), "first": tuple(first)}


def breaks(ms: list[dict], map_name: str) -> list[dict]:
    """Hills won back: the moments the team scoring on a hill changed, with the kills the new team made in the 6 seconds
    before. [{t, team (who broke it), hill, kills: [kill]}]."""
    out = []
    for m in ms:
        if m["mode"] != "HP" or m["map"] != map_name:
            continue
        L = score_lines(m)
        steps = sorted([(t, tm) for tm, ln in L.items() for (t0, v0), (t, v) in zip(ln, ln[1:]) if v > v0])
        hs = hills(m)
        last = None                                                  # (team scoring, hill, since when)
        for t, tm in steps:
            h = next((h for h in hs if h["t0"] <= t < h["t1"]), None)
            if h is None:
                continue
            if last and last[1] == h["n"] and last[0] != tm and t - last[2] >= 6:     # they'd held it a while: a real break
                ks = [e for e in m["kills"] if e["kt"] == tm and t - 6 <= e["t"] <= t and e.get("vat")]
                out.append({"t": t, "team": tm, "hill": h["n"], "t0": h["t0"], "id": m["id"], "kills": ks})
            if not last or last[0] != tm or last[1] != h["n"]:
                last = (tm, h["n"], t)
    return out


# ---------------------------------------------------------------- Search and Destroy: sides and sites
def site_spots(ms: list[dict], map_name: str) -> dict:
    """{"A": (x, y), "B": (x, y)}: where each bomb site is, from where planters stood when they planted there."""
    acc = defaultdict(list)
    for m in ms:
        if m["mode"] != "SND" or m["map"] != map_name:
            continue
        for r in snd([m])["maps"].get(m["id"], []):
            if not r["plant"] or r["plant_t"] is None:
                continue
            who = r["planter"]
            if not who and r["plant_team"]:                          # planter unknown: the attacker who stood stillest just before
                still = []
                for p, t in m["team"].items():
                    pts = [q for q in m["pos"].get(p) or [] if r["plant_t"] - 4.5 <= q[0] <= r["plant_t"] + 0.5]
                    if t == r["plant_team"] and len(pts) >= 3:
                        still.append((sum(math.hypot(b[1] - a[1], b[2] - a[2]) for a, b in zip(pts, pts[1:])), p))
                who = min(still)[1] if still else None
            q = _near(m["pos"].get(who) or [], r["plant_t"], 3) if who else None
            if q:
                acc[r["plant"]].append((q[1], q[2]))
    return {k: (sum(x for x, _ in v) / len(v), sum(y for _, y in v) / len(v)) for k, v in acc.items() if v}


def man_advantage(ms: list[dict]) -> dict:
    """How often a team a player up wins the round: {"3v2": [won, rounds], ...} counting each situation once per round,
    keyed from the side with more players alive."""
    acc = defaultdict(lambda: [0, 0])
    for m in ms:
        if m["mode"] != "SND":
            continue
        size = Counter(m["team"].values())
        for r in snd([m])["maps"].get(m["id"], []):
            alive = {"A": size["A"], "B": size["B"]}
            seen = set()
            for e in r["kills"]:
                if e["vt"] in alive:
                    alive[e["vt"]] -= 1
                a, b = alive["A"], alive["B"]
                if a != b and min(a, b) >= 1:
                    up = "A" if a > b else "B"
                    key = f"{max(a, b)}v{min(a, b)}"
                    if key not in seen:
                        seen.add(key); acc[key][1] += 1; acc[key][0] += r["winner"] == up
    return dict(acc)


def snd_spots(ms: list[dict], map_name: str) -> dict:
    """Where SnD rounds are decided on one map: first bloods (with the killer's side), plants (time into the round), the
    attackers' and defenders' spots after a plant, and where defenders stood 25 seconds in (and which site they leaned to)."""
    fb, plants, post_att, post_def, lean = [], [], [], [], {"A": 0, "B": 0}
    sites = site_spots(ms, map_name)
    for m in ms:
        if m["mode"] != "SND" or m["map"] != map_name:
            continue
        for r in snd([m])["maps"].get(m["id"], []):
            e = r["fb"]
            if e and e.get("kat"):
                fb.append({**e, "side": ("attack" if e["kt"] == r["attack"] else "defense") if r["attack"] else None, "won": e["kt"] == r["winner"]})
            if r["plant_t"] is not None:
                plants.append({"site": r["plant"], "t": r["plant_t"] - r["t0"], "won": r["plant_team"] == r["winner"], "planter": r["planter"]})
                for p, t in m["team"].items():
                    pts = [(x, y) for tt, x, y in m["pos"].get(p) or [] if r["plant_t"] <= tt <= r["t1"]]
                    (post_att if t == r["attack"] else post_def).extend(pts)
            if r["attack"] and len(sites) == 2:
                for p, t in m["team"].items():
                    if t == r["attack"]:
                        continue
                    q = _near(m["pos"].get(p) or [], r["t0"] + 25, 2)
                    if q:
                        da, db = (math.hypot(q[1] - sites[k][0], q[2] - sites[k][1]) for k in ("A", "B"))
                        lean["A" if da < db else "B"] += 1
    return {"fb": fb, "plants": plants, "post_att": post_att, "post_def": post_def, "lean": lean, "sites": sites}


# ---------------------------------------------------------------- Hijack: carries, throws and escorts
def station(ms: list[dict], map_name: str) -> float:
    """Where the stations sit on the Spike's track on one map (the median spot carries were planted from). The widget's
    track runs past them, so pushes are measured against this: 100% means the carrier reached the enemy station."""
    v = sorted(c.get("end") if c.get("end") is not None else c.get("deepest") for m in ms if m["mode"] == "HJ" and m["map"] == map_name and m.get("hj")
               for c in m["hj"]["carries"] if c["ended"] in ("planted",) and (c.get("end") is not None or c.get("deepest") is not None))
    return v[len(v) // 2] if v else 0.9


def _prog(m: dict, t: float, team: str):
    """The Spike's place on the track at time t, as the carrying team's progress (0 own station side, 1 the far end)."""
    tr = (m.get("hj") or {}).get("track") or []
    q = min(tr, key=lambda r: abs(r[0] - t), default=None)
    if q is None or abs(q[0] - t) > 2:
        return None
    return q[1] if team == "A" else 1 - q[1]


def goal_of(m: dict, team: str, t: float) -> str:
    """Which station a Hijack team is attacking at time t: "Alpha" or "Bravo". The stations are named by who defends
    them in the first half (Alpha's is the one Alpha starts at, on the left of the score's track); teams swap at half
    time, so after it each team attacks the station it started at."""
    half = halftime(m)
    first = half is None or t < half
    att_alpha = team == m.get("alpha", "A")
    return ("Bravo" if att_alpha else "Alpha") if first else ("Alpha" if att_alpha else "Bravo")


# Hijack's two stations on each map's minimap, read off the game's own badges on it (either order). A map that isn't here is
# read from the minimap picture its first VOD leaves (find_stations)
STATION_AT: dict = {"Lithium": [(122.5, 192.0), (424.5, 236.5)], "Lotus": [(168.0, 232.5), (339.0, 214.5)]}


def find_stations(map_name: str, png: bytes) -> None:
    """The two station badges on a Hijack VOD's minimap picture: the one big patch of each team's colour."""
    from PIL import Image
    a = np.asarray(Image.open(io.BytesIO(png)).convert("RGB")).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    got = []
    for mask in ((b > 170) & (g > 150) & (r < 110), (r > 170) & (g < 110) & (b < 90)):
        ys, xs = np.nonzero(mask)
        if len(xs) < 150:
            return
        cx, cy = np.median(xs), np.median(ys)
        k = (abs(xs - cx) < 22) & (abs(ys - cy) < 22)
        if k.sum() < 150:
            return
        got.append(((xs[k].min() + xs[k].max()) / 2, (ys[k].min() + ys[k].max()) / 2))
    STATION_AT[map_name] = got


def hj_stations(ms: list[dict], map_name: str) -> dict:
    """Where the two Hijack stations are on one map's minimap: {"Alpha": (x, y), "Bravo": (x, y)}: the game's own badges
    (STATION_AT), each named by which one the scoring carries ended nearest; without those, the median of where they ended, or
    {} without plants at both."""
    by = {"Alpha": [], "Bravo": []}
    for c in carries([m for m in ms if m["map"] == map_name and m["mode"] == "HJ"]):
        if c["scored"] and c.get("drop"):
            m = next(x for x in ms if x["id"] == c["id"])
            by[goal_of(m, c["team"], c["t1"])].append(c["drop"])
    med_ = lambda v: sorted(v)[len(v) // 2]  # noqa: E731
    mid = {k: (med_([p[0] for p in v]), med_([p[1] for p in v])) for k, v in by.items() if v}
    if map_name in STATION_AT and mid:
        a, b = (tuple(q) for q in STATION_AT[map_name])
        off = lambda x, y: sum(math.dist(v, x if k == "Alpha" else y) for k, v in mid.items())  # noqa: E731
        return {"Alpha": a, "Bravo": b} if off(a, b) <= off(b, a) else {"Alpha": b, "Bravo": a}
    return mid if len(mid) == 2 else {}


THROWN = ("thrown", "to a teammate", "to an enemy", "thrown in")     # how a carry can end with the Spike thrown


def carries(ms: list[dict]) -> list[dict]:
    """Every Spike carry with its push measured against the stations (0-1, 1 = reached them; a carry that scored is 1),
    where it started on the track, push speed (track per second), where it was picked up and where it ended on the
    minimap, the teammates' average gap to the carrier (seconds of sprinting), and what a throw led to."""
    out = []
    for m in ms:
        if m["mode"] != "HJ" or not m.get("hj"):
            continue
        st_ = station(ms, m["map"])
        cs = m["hj"]["carries"]
        for i, c in enumerate(cs):
            scored = c["ended"] in ("planted", "thrown in")
            deep = 1.0 if scored else (None if c.get("deepest") is None else min(c["deepest"] / st_, 1.0))
            endp = None if c.get("end") is None else min(c["end"] / st_, 1.0)
            s0 = _prog(m, c["t0"] + 0.25, c["team"])
            s0 = None if s0 is None else min(s0 / st_, 1.0)
            pos = m["pos"].get(c["player"]) or []
            a, b = _near(pos, c["t0"], 1.5), _near(pos, c["t1"], 1.5)
            gaps = []
            for t, x, y in [q for q in pos if c["t0"] <= q[0] <= c["t1"]]:
                d = [math.hypot(x - q[1], y - q[2]) for mt in _mates(m, c["player"]) for q in [_near(m["pos"].get(mt) or [], t)] if q]
                if d:
                    gaps.append(min(d))
            throw = None
            # a throw: thrown and left on the track, a hand-off picked up within 3 s (the video can't tell a catch from a
            # pick-up, so a pass shows as "to a teammate" or "to an enemy"), or a throw-in that scored
            if c["ended"] in THROWN:
                nx = next((n for n in cs[i + 1:i + 3] if 0 <= n["t0"] - c["t1"] <= 8), None)
                kind = ("in" if c["ended"] == "thrown in" else "loose" if nx is None else "self" if nx["player"] == c["player"]
                        else "teammate" if nx["team"] == c["team"] else "enemy")
                if kind == "in":                # it scored: the next pick-up is a fresh Spike, so no gain to measure
                    nx = None
                gain = dist = None
                if nx is not None:
                    p1 = _prog(m, nx["t0"] + 0.25, c["team"]); p0 = _prog(m, c["t1"] - 0.25, c["team"])
                    if p1 is not None and p0 is not None:
                        gain = (p1 - p0) / st_
                    q1 = _near(m["pos"].get(nx["player"]) or [], nx["t0"], 1.5)
                    if b and q1:
                        dist = math.hypot(q1[1] - b[1], q1[2] - b[2])
                throw = {"to": kind, "gain": gain, "dist": dist}
            out.append({**c, "id": m["id"], "map": m["map"], "scored": scored, "push": deep, "end_push": endp, "start": s0,
                        "speed": (deep - s0) / c["seconds"] if deep is not None and s0 is not None and c["seconds"] >= 1.5 else None,
                        "pick": (a[1], a[2]) if a else None, "drop": (b[1], b[2]) if b else None,
                        "gap": sum(gaps) / len(gaps) / run_speed(m) if gaps else None, "throw": throw})
    return out


# ---------------------------------------------------------------- fresh fights: the duels after a reset
DUEL_PAD = 40.0      # minimap pixels: a new hill duel is a kill within the hill's size plus this of the new hill
SPIKE_R = 60.0       # minimap pixels: a Spike reset duel is a kill this close to where the Spike came back
SPIKE_DUEL = 30.0    # seconds after a Spike reset that its duels can come


def _near_spot(e, x, y, r) -> bool:
    """Was the killer or the player killed within r of (x, y)?"""
    return any(q and math.hypot(q[0] - x, q[1] - y) <= r for q in (e.get("kat"), e.get("vat")))


def spike_spawns(ms: list[dict]) -> list[dict]:
    """Every fresh Spike on the Hijack maps here: the start of each half, when it comes back after a plant, and when it
    resets because nobody picked it up.
    [{id, map, t, spot, next}]: spot is where it was first picked up after the reset (where it came back; it isn't always
    the middle), or None if nobody was seen picking it up; next: when the next reset (or the map's end) comes."""
    out = []
    for m in ms:
        if m["mode"] != "HJ" or not m.get("hj"):
            continue
        pl = sorted(m["hj"]["plants"], key=lambda p: p["t"])
        half = halftime(m)
        idle = {float(r if not isinstance(r, (list, tuple, dict)) else (r.get("t") if isinstance(r, dict) else r[0]))
                for r in m["hj"].get("resets") or []}                 # back to its spot because nobody picked it up
        resets = sorted({0.0} | {p["t1"] for p in pl if p.get("t1") is not None and p.get("ended") != "half ended"} | ({half} if half else set()) | idle)
        resets = [r for i, r in enumerate(resets) if i == 0 or r - resets[i - 1] > 3]
        cs = sorted(m["hj"]["carries"], key=lambda c: c["t0"])
        for i, r in enumerate(resets):
            nxt = resets[i + 1] if i + 1 < len(resets) else m["seconds"]
            c = next((c for c in cs if r <= c["t0"] < min(nxt, r + 45)), None)
            spot = None
            if c:
                q = _near(m["pos"].get(c["player"]) or [], c["t0"], 1.5)
                spot = (q[1], q[2]) if q else None
            out.append({"id": m["id"], "map": m["map"], "t": r, "spot": spot, "next": nxt})
    return out


def reset_duels(ms: list[dict]) -> list[dict]:
    """The fights for a fresh objective, where both teams come at it at once. One entry per kill:
      Hardpoint: a kill from ROT_BEFORE a hill comes up to ROT_AFTER it has, by or on a player near it (within the hill's size
        plus DUEL_PAD of its spot): the rotation fight for that hill, however many kills it takes. The game's first hill has the
        opening break instead.
      Hijack: each player's first fight after each fresh Spike (the start of each half, after every plant, and when it
        resets because nobody picked it up), until the next one: the same as their Hijack opening duels.
    Each: {mode, map, id, t (the reset or the hill coming up), after (seconds since it; negative before it), kill, spot,
    r (the radius used), hill (Hardpoint's P name), won_after (did the kill's team win that hill / score the next
    plant; None if nothing was decided), firsts (the players it counts for: both on Hardpoint; on Hijack, whoever it
    was the first fight of since the Spike came back)}.
    Resets the recording joined part-way through are left out."""
    out = []
    for mp in sorted({m["map"] for m in ms if m["mode"] == "HP"}):
        for c in hill_map(ms, mp):
            x, y = c["spot"]; R = (c.get("r") or HILL_R) + DUEL_PAD
            for m, h in c["ups"]:
                if h["joined"] or (h["exact"] and h["n"] == 1):
                    continue
                for e in m["kills"]:
                    if e["k"] and e["v"] and h["t0"] - ROT_BEFORE <= e["t"] <= h["t0"] + ROT_AFTER and _near_spot(e, x, y, R):
                        out.append({"mode": "HP", "map": mp, "id": m["id"], "t": h["t0"], "after": e["t"] - h["t0"], "kill": e, "spot": (x, y),
                                    "r": R, "hill": c["name"], "won_after": None if h["winner"] is None else h["winner"] == e["kt"],
                                    "firsts": {e["k"], e["v"]}})
    byid = {m["id"]: m for m in ms}
    for sp in spike_spawns(ms):
        m = byid[sp["id"]]
        pl = sorted(m["hj"]["plants"], key=lambda p: p["t"])
        sc = next((p for p in pl if sp["t"] < p["t"] < sp["next"]), None)
        seen = set()
        for e in sorted(m["kills"], key=lambda e: e["t"]):
            if not (e["k"] and e["v"] and sp["t"] <= e["t"] < sp["next"]):
                continue
            firsts = {p for p in (e["k"], e["v"]) if p not in seen}
            seen |= {e["k"], e["v"]}
            if firsts:
                out.append({"mode": "HJ", "map": m["map"], "id": m["id"], "t": sp["t"], "after": e["t"] - sp["t"], "kill": e, "spot": sp["spot"],
                            "r": SPIKE_R, "hill": None, "won_after": None if sc is None else sc["team"] == e["kt"], "firsts": firsts})
    return out


def setups(ms: list[dict], map_name: str, before: float = 12.0, near: float | None = None) -> list[dict]:
    """Setting up for the next hill: who was already near a hill in the `before` seconds before it came up (within
    `near` minimap pixels of it; by default the set-up range, the hill's own size plus DUEL_PAD, the same ring the new
    hill duels use). One entry per rotation the recording saw from its start: {hill, id, t0, team,
    players: {player: (x, y) closest spot}, pts: [(x, y, team, player, still)], winner}. still: they'd moved less than
    2 × MOVING since the second before (the minimap jitters a few pixels), i.e. holding a spot rather than running past. Most
    of setting up isn't still: 4 of every 5 seconds players spend by the next hill they're on the move, so both count."""
    out = []
    for c in hill_map(ms, map_name):
        x0, y0 = c["spot"]
        rng = near if near is not None else (c.get("r") or HILL_R) + DUEL_PAD
        for m, h in c["ups"]:
            if h["joined"] or h["t0"] < before / 2:            # (a recording that starts partway still counts, with what it saw)
                continue
            pl, pts = {}, []
            for p, tr in m["pos"].items():
                prev = None
                for t, x, y in tr:
                    if h["t0"] - before <= t < h["t0"] and math.hypot(x - x0, y - y0) <= rng:
                        still = prev is not None and t - prev[0] <= 1.6 and math.hypot(x - prev[1], y - prev[2]) / max(t - prev[0], .25) < 2 * MOVING
                        pts.append((x, y, m["team"].get(p), p, still))
                        if p not in pl or math.hypot(x - x0, y - y0) < math.hypot(pl[p][0] - x0, pl[p][1] - y0):
                            pl[p] = (x, y)
                    prev = (t, x, y)
            out.append({"hill": c["name"], "id": m["id"], "t0": h["t0"], "team": m["team"], "players": pl, "pts": pts, "winner": h["winner"]})
    return out


HOLD_SEC = 6.0       # SnD after a plant: staying this long within HOLD_PX of one spot is holding it
HOLD_PX = 22.0


def holds(pts_t) -> list[tuple]:
    """The spots a player held: stretches of at least HOLD_SEC within HOLD_PX of where they stopped. [(x, y, seconds)]
    (the middle of each stretch)."""
    q = list(pts_t)
    out, i = [], 0
    while i < len(q):
        j = i
        while j + 1 < len(q) and math.hypot(q[j + 1][1] - q[i][1], q[j + 1][2] - q[i][2]) <= HOLD_PX:
            j += 1
        if q[j][0] - q[i][0] >= HOLD_SEC:
            seg = q[i:j + 1]
            out.append((sum(p[1] for p in seg) / len(seg), sum(p[2] for p in seg) / len(seg), q[j][0] - q[i][0]))
        i = j + 1
    return out


def power_spots(ms: list[dict], map_name: str) -> list[dict]:
    """Power spots: where players stand while each hill is up, on it or around it (within the set-up range, the hill's
    size plus DUEL_PAD). One entry per rotation the recording saw: {hill, id, t0, team, pts: [(x, y, team, player,
    still)], winner}, one point a second; still as in setups()."""
    out = []
    for c in hill_map(ms, map_name):
        x0, y0 = c["spot"]
        rng = (c.get("r") or HILL_R) + DUEL_PAD
        for m, h in c["ups"]:
            pts = []
            for p, tr in m["pos"].items():
                prev = None
                for t, x, y in tr:
                    if h["t0"] <= t < h["t1"] and math.hypot(x - x0, y - y0) <= rng:
                        still = prev is not None and t - prev[0] <= 1.6 and math.hypot(x - prev[1], y - prev[2]) / max(t - prev[0], .25) < 2 * MOVING
                        pts.append((x, y, m["team"].get(p), p, still))
                    prev = (t, x, y)
            out.append({"hill": c["name"], "id": m["id"], "t0": h["t0"], "team": m["team"], "pts": pts, "winner": h["winner"]})
    return out


def power(ms: list[dict], map_name: str) -> list[dict]:
    """While each hill was up, across the whole map: the kills made and the spots players held. One entry per rotation, as in
    power_spots(), with kills: [kill] and pts from everywhere, not only around the hill."""
    out = []
    for c in hill_map(ms, map_name):
        for m, h in c["ups"]:
            pts = []
            for p, tr in m["pos"].items():
                prev = None
                for t, x, y in tr:
                    if h["t0"] <= t < h["t1"]:
                        still = prev is not None and t - prev[0] <= 1.6 and math.hypot(x - prev[1], y - prev[2]) / max(t - prev[0], .25) < 2 * MOVING
                        pts.append((x, y, m["team"].get(p), p, still))
                    prev = (t, x, y)
            out.append({"hill": c["name"], "id": m["id"], "t0": h["t0"], "team": m["team"], "pts": pts, "winner": h["winner"],
                        "kills": [e for e in m["kills"] if h["t0"] <= e["t"] < h["t1"] and e["k"] and e["v"]]})
    return out


def retakes(ms: list[dict], map_name: str) -> list[dict]:
    """After each plant on one SnD map: every player's path from the plant to the end of the round, with their side
    (hold: the planting team, retake: the other) and how it ended. [{player, team, id, label, round, side, pts, died_at, won, holds, site, raw}].
    holds: the spots they held for 6 seconds or more (holds()); site: where the bomb went down; raw: every spot they
    were seen at after the plant, once a second (for the where-they-were picture)."""
    out = []
    for m in ms:
        if m["mode"] != "SND" or m["map"] != map_name:
            continue
        for r in snd([m])["maps"].get(m["id"], []):
            if r["plant_t"] is None or not r["plant_team"]:
                continue
            for p, t in m["team"].items():
                raw = [q for q in m["pos"].get(p) or [] if r["plant_t"] <= q[0] <= r["t1"]]
                pts = clean_path(raw)
                d = next((e for e in r["kills"] if e["v"] == p and e["t"] >= r["plant_t"] and e.get("vat")), None)
                if pts:
                    out.append({"player": p, "team": t, "id": m["id"], "label": m.get("label"), "round": r.get("n"), "side": "hold" if t == r["plant_team"] else "retake", "pts": pts, "died_at": d["vat"] if d else None,
                                "won": r["winner"] == t, "holds": holds(raw), "site": r.get("plant"), "raw": [(q[1], q[2]) for q in raw]})
    return out


def spike_lanes(every: list[dict], ms: list[dict], map_name: str, spots: list) -> dict:
    """Spike carries by the lane they took: the callout each crossed the middle of the map at, on the straight line from one
    station to the other. spots: the map's callouts [(pin, name, x, y)]; every: the games the stations' places come from.
    {goal: {lanes: {which callout: [carries, scored, carrier killed]}, at: {which callout: the middle of where they crossed},
    routes: [(points, scored, which callout, or None: never seen at the middle)], short: how many of those, short_won}}, by
    the station they were heading for."""
    stn = hj_stations(every, map_name)
    if len(stn) < 2:
        return {}
    out = {}
    for r in routes(ms, map_name):
        goal = r.get("goal")
        if goal not in stn:
            continue
        g = out.setdefault(goal, {"lanes": {}, "pts": defaultdict(list), "routes": [], "short": 0, "short_won": 0})
        (x0, y0), (x1, y1) = stn["Bravo" if goal == "Alpha" else "Alpha"][:2], stn[goal][:2]
        L2 = (x1 - x0) ** 2 + (y1 - y0) ** 2 or 1
        far = [((x - x0) * (x1 - x0) + (y - y0) * (y1 - y0)) / L2 for x, y in r["pts"]]
        ok = r["kind"] in ("planted", "thrown in")
        # where it crossed halfway: between the two readings either side of it, or (picked up or stopped there) within a step of it
        hit = next(((u[0] + (v[0] - u[0]) * (.5 - a) / (b - a), u[1] + (v[1] - u[1]) * (.5 - a) / (b - a)) for u, v, a, b in zip(r["pts"], r["pts"][1:], far, far[1:]) if a <= .5 < b), None)
        if hit is None:
            i = min(range(len(far)), key=lambda i: abs(far[i] - .5))
            hit = r["pts"][i] if abs(far[i] - .5) <= .1 else None
        if hit is None:
            g["short"] += 1; g["short_won"] += ok
            g["routes"].append((r["pts"], ok, None))
            continue
        i = min(range(len(spots)), key=lambda i: math.dist(spots[i][2:], hit))
        g["routes"].append((r["pts"], ok, i))
        n = g["lanes"].setdefault(i, [0, 0, 0])
        n[0] += 1; n[1] += ok; n[2] += r["kind"] == "carrier killed"
        g["pts"][i].append(hit)
    for g in out.values():
        g["at"] = {i: (sum(p[0] for p in v) / len(v), sum(p[1] for p in v) / len(v)) for i, v in g.pop("pts").items()}
    return out


def pickup_kind(c: dict) -> str:
    """How a Spike pick-up came about, from where it was on the track for the team picking it up: "goal" right by the
    station they score at (a teammate grabbing it to finish), "home" right by their own station (a defender grabbing
    it to push it back out), or "field" anywhere else."""
    s0 = c.get("start")
    if s0 is None:
        return "field"
    return "goal" if s0 >= 0.85 else "home" if s0 <= 0.12 else "field"


# ---------------------------------------------------------------- spawns: where teams come back in, and what moves them
SPAWN_GAP = 11.0     # seconds: a respawn shows on the minimap this soon after the death (it's 3-6 s in game), or it isn't one
SPAWN_OFF = 45.0     # minimap pixels: the first dot this far from where they died is the respawn (closer is the death marker lingering)
SPAWN_OFF_NEW = 14.0 # the same for recordings read since TRACKED, which never take a death marker for a player
TRACKED = "2026.12.27"      # the reader version that got players' spots right after a respawn (older readings lag a few seconds)
AREA_SEC = 2.4       # seconds of sprinting: spawns closer together than about this are one spawn area
AREA_LEAST = 4       # spawns: fewer than this at a place and it isn't an area of its own
FLIP_SEC = 5.0       # seconds of sprinting: a team's next spawn this far from their last is a spawn change (a flip, a deeper one…: see _kind)
FLIP_ANGLE = 100     # degrees, seen from the hill: a new spawn this far round from the old one is the other side of it
BASE_SEC = 6.0       # seconds of sprinting: two areas up to this far apart can be one base (see _bases)
IN_SPAWN = 1.8       # seconds of sprinting: an enemy this close to a spawn area when it flips was in the spawn itself
SHUT_SEC = 4.0       # seconds of sprinting: an enemy this close to a spawn mostly shuts it (across our maps it gets used a quarter as often)
# How much more (or less) the game wanted to use a spawn with one more player near it: (seconds of sprinting away, how much). Fitted to every
# respawn on our Hardpoint and Hijack recordings (1,212 of them; half a second before each works best, so it's where people are right then
# that counts), and checked on games left out of the fit: it picks the spawn used 4 times in 10 out of about a dozen, and has it in its first three 7 in 10.
FOE_PULL = ((1, -2.3), (3, -1.7), (5, -.5), (7.5, .1), (9, 0.0))
MATE_PULL = ((1, 1.5), (3, .85), (5, .8), (7.5, .55), (10, 0.0))
CLEAR = .4           # of that: what one player has to have changed to be called a cause
SAME_RUN = 3.0       # seconds: a flip that changes the run to the hill by less than this helped nobody


def _respawn(m: dict, p: str, e: dict) -> tuple | None:
    """(t, x, y) where a player first showed on the minimap after one death, or None if that wasn't seen. The first dot
    after a death can still be at the death spot (the reader keeps their last spot until the new one shows), so the respawn
    is the first dot away from it; one that jumps away again a second later is a misread and is dropped."""
    pts = m["pos"].get(p) or []
    d = e["t"]
    i = bisect.bisect_left(pts, d - 3, key=lambda q: q[0])
    before = [q for q in pts[i:i + 20] if q[0] <= d + 0.5]
    ds = e.get("vat") or (tuple(before[-1][1:]) if before else None)
    for r in pts[bisect.bisect_right(pts, d + 1, key=lambda q: q[0]):]:
        if r[0] > d + SPAWN_GAP:
            return None
        if ds is None or math.hypot(r[1] - ds[0], r[2] - ds[1]) > (SPAWN_OFF_NEW if m.get("tracked") else SPAWN_OFF):
            k = bisect.bisect_left(pts, r[0] + 0.5, key=lambda q: q[0])
            fol = [q for q in pts[k:k + 8] if q[0] <= r[0] + 1.6]
            return None if fol and min(math.hypot(q[1] - r[1], q[2] - r[2]) for q in fol) > 40 else tuple(r)
    return None


def spawn_points(m: dict) -> list[dict]:
    """Every respawn on a Hardpoint or Hijack map: where the player first showed on the minimap after dying.
    [{t, player, team, x, y, died, late}], in time order. late: first seen a second or more after spawns usually show, so
    they'd already run some way from where they spawned. Away time is skipped."""
    out = []
    for p, team in m["team"].items():
        gone = (m.get("away") or {}).get(p)
        for e in m["kills"]:
            if e["v"] != p or _in(gone, e["t"]) or _in(gone, e["t"] + SPAWN_GAP):
                continue
            q = _respawn(m, p, e)
            if q:
                out.append({"t": q[0], "player": p, "team": team, "x": q[1], "y": q[2], "died": e["t"]})
    usual = sorted(s["t"] - s["died"] for s in out)
    for s in out:
        s["late"] = s["t"] - s["died"] > usual[len(usual) // 2] + 1.0
    return sorted(out, key=lambda s: s["t"])


_AREAS: dict = {}      # spawn_areas() already worked out: {(map, the games on it): areas}


def spawn_areas(ms: list[dict], map_name: str) -> list[dict]:
    """The places teams spawn on one map, from every respawn seen on it (Hardpoint and Hijack together, both teams): spawns
    close together are one area, named by the callout it's at. [{name, at: (x, y), n}], most used first; [] with too few."""
    games = sorted((m for m in ms if m["map"] == map_name and m["mode"] in ("HP", "HJ")), key=lambda m: m["id"])
    if not games:
        return []
    sp = [spawn_points(m) for m in games]
    key = (map_name, tuple((m["id"], len(S), round(sum(s["x"] + s["y"] for s in S))) for m, S in zip(games, sp)))
    if key in _AREAS:
        return _AREAS[key]
    runs = sorted(run_speed(m) for m in games)
    cut = AREA_SEC * runs[len(runs) // 2]
    # spawns land on the same few points again and again: start from those (a few pixels wide), then join the closest groups
    # until none are within AREA_SEC of each other (on average, spawn to spawn)
    cells: dict = {}
    for s in (s for S in sp for s in S if not s["late"]):
        c = cells.setdefault((round(s["x"] / 6), round(s["y"] / 6)), [0.0, 0.0, 0])
        c[0] += s["x"]; c[1] += s["y"]; c[2] += 1
    G = [(x / n, y / n, n) for x, y, n in cells.values()]
    if sum(n for *_, n in G) < 2 * AREA_LEAST:
        return []
    P = np.array(G); D = np.hypot(P[:, None, 0] - P[None, :, 0], P[:, None, 1] - P[None, :, 1]); W = P[:, 2].copy()
    np.fill_diagonal(D, np.inf)
    group = [[i] for i in range(len(G))]
    while len(W) > 1:
        i, j = divmod(int(D.argmin()), D.shape[1])
        if D[i, j] > cut:
            break
        i, j = min(i, j), max(i, j)
        row = (D[i] * W[i] + D[j] * W[j]) / (W[i] + W[j]); row[i] = np.inf
        D[i], D[:, i] = row, row; W[i] += W[j]; group[i] += group.pop(j)
        D = np.delete(np.delete(D, j, 0), j, 1); W = np.delete(W, j)
    out = []
    for g in group:
        n = sum(G[i][2] for i in g)
        if n >= AREA_LEAST:
            out.append({"at": (sum(G[i][0] * G[i][2] for i in g) / n, sum(G[i][1] * G[i][2] for i in g) / n), "n": int(n)})
    hp, sn = [m for m in ms if m["map"] == map_name and m["mode"] == "HP"], [m for m in ms if m["map"] == map_name and m["mode"] == "SND"]
    names = callouts.placed(callouts.on(map_name, hill_map(hp, map_name) if hp else None, site_spots(sn, map_name) if sn else None), [a["at"] for a in out])
    for a, nm in zip(out, names):
        a["name"] = nm
    out.sort(key=lambda a: -a["n"])
    if len(_AREAS) > 60:
        _AREAS.clear()
    _AREAS[key] = out
    return out


def _area(areas: list[dict], x: float, y: float, far: float) -> int | None:
    """Which spawn area a spot is in, or None when it's further than `far` from all of them."""
    d, i = min(((math.dist(a["at"], (x, y)), i) for i, a in enumerate(areas)), default=(1e9, None))
    return i if d <= far else None


def _bases(games: list[dict], sp: dict, areas: list[dict]) -> set:
    """Pairs of spawn areas that are two halves of one base: a team that holds it comes back at either one in turn
    (Fire and Market on Lotus in Hijack: 78 switches in 188 spawns), so going from one to the other isn't a flip. They're
    under BASE_SEC apart, and teams went between them at least 10 times and 4 in every 10 times the quieter one was used, or
    each is one base with the same third area."""
    went, used = Counter(), Counter()
    for m in games:
        for tm in "AB":
            q = [s["area"] for s in sp.get(m["id"]) or [] if s["team"] == tm and s["area"] is not None]
            used.update(q); went.update(frozenset(x) for x in zip(q, q[1:]) if x[0] != x[1])
    runs = sorted(run_speed(m) for m in games)
    far = BASE_SEC * runs[len(runs) // 2] if runs else 0
    near = lambda a, b: math.dist(areas[a]["at"], areas[b]["at"]) < far  # noqa: E731
    out = {k for k, n in went.items() for a, b in [tuple(k)] if n >= 10 and n >= .4 * min(used[a], used[b]) and near(a, b)}
    # two areas that are each one base with a third, and close enough to each other, are all the same base
    return out | {frozenset((a, b)) for a in range(len(areas)) for b in range(a) if near(a, b)
                  and any(frozenset((a, c)) in out and frozenset((b, c)) in out for c in range(len(areas)) if c not in (a, b))}


def _flips(m: dict, seq: list[dict], areas: list[dict], bases: set = frozenset()) -> list[dict]:
    """One team's spawns in order (one hill, or one half): a flip is a spawn FLIP_SEC or more of sprinting from their last
    one, that their next spawn doesn't go straight back from (or that is their last). A lone one the next doesn't follow is a
    stray, and a move between two halves of one base (_bases) isn't one. What moved each one is worked out by _why()."""
    out, run, cur, used = [], run_speed(m), None, None                       # used: when they last came back there
    seq = [s for s in seq if s["area"] is not None]
    for i, s in enumerate(seq):
        if cur is None:
            cur, used = s["area"], s["t"]
            continue
        old, new = areas[cur]["at"], areas[s["area"]]["at"]
        if math.dist(old, new) < FLIP_SEC * run or frozenset((cur, s["area"])) in bases:
            cur, used = s["area"], s["t"]
            continue
        nxt = seq[i + 1] if i + 1 < len(seq) else None
        if nxt is not None and math.dist(areas[nxt["area"]]["at"], old) < math.dist(areas[nxt["area"]]["at"], new):
            s["stray"] = True
            continue
        snap = []
        for p, t in m["team"].items():
            q = _near(m["pos"].get(p) or [], s["t"], 1.0)
            if q and p != s["player"]:                            # everyone on the map at that moment
                snap.append({"player": p, "team": t, "x": q[1], "y": q[2]})
        out.append({"t": s["t"], "id": m["id"], "team": s["team"], "player": s["player"], "from": cur, "to": s["area"], "spawn": (s["x"], s["y"]), "from_at": old, "to_at": new, "used": used, "snap": snap})
        s["flip"] = True
        cur, used = s["area"], s["t"]
    return out


def _pull(tab: tuple, d: float) -> float:
    if d <= tab[0][0]:
        return tab[0][1]
    for (a, u), (b, v) in zip(tab, tab[1:]):
        if d <= b:
            return u + (v - u) * (d - a) / (b - a)
    return 0.0


def _kind(f: dict, spot, S: list[dict], areas: list[dict], run: float, gain: float) -> str:
    """What sort of change a team's new spawn was:
      flip    the other side: at least FLIP_ANGLE round the hill from the old one, or the two teams swapped sides (the new one was the other team's, and
              they'd just moved off it, or did with their next spawn).
      deeper  the same side, and SAME_RUN seconds or more further from the hill.
      closer  the same side, nearer to it.
      shift   the same side, about as far.
    spot: the hill (Hijack: the middle, between the two goals)."""
    by = lambda s, z: math.dist(areas[s["area"]]["at"], z) < SHUT_SEC * run  # noqa: E731
    T = [s for s in S if s["team"] != f["team"] and s["area"] is not None and f["t"] - 45 <= s["t"] < f["t"] + 25]
    was, then = [s for s in T if s["t"] < f["t"]], [s for s in T if s["t"] >= f["t"]]
    if was and (by(was[-1], f["to_at"]) and then and not by(then[0], f["to_at"]) or by(was[-1], f["from_at"]) and any(by(s, f["to_at"]) for s in was if f["t"] - s["t"] < 30)):
        return "flip"
    if spot:
        a, b = (math.atan2(q[1] - spot[1], q[0] - spot[0]) for q in (f["from_at"], f["to_at"]))
        if abs((math.degrees(a - b) + 180) % 360 - 180) >= FLIP_ANGLE:
            return "flip"
    return "deeper" if gain <= -SAME_RUN else "closer" if gain >= SAME_RUN else "shift"


def _why(m: dict, f: dict, areas: list[dict], S: list[dict], flips: list[dict], L: dict) -> None:
    """What moved a team's spawn, and who. The game brings a player back where enemies aren't, and near teammates. So: where was everyone when the
    team last came back at the old spawn, and where were they just before the next one came back at the new? Whatever each player did in between
    (moved, died, came back in) made the old spawn worse or the new one better by so much (FOE_PULL, MATE_PULL). Those that did most are the reasons:
      push   an enemy moved up on the old spawn.
      swap   an enemy came back in there: the other team has that side now.
      clear  the enemy keeping the new one shut was killed (act: who killed them).
      open   the enemy keeping the new one shut moved off it.
      left   a teammate moved off the old one, so there was one fewer holding it.
      lost   a teammate back at the old one was killed (act: who killed them).
      join   a teammate had gone up to the new one, or just come back near it.
      near   (only when there's none of those) an enemy had been close to the old one all along.
    Only where people are at that moment counts: someone who pushed the old spawn but was dead by then didn't move it.
    Adds reasons [{k, p (whose), act (who did it), v (how much), t (when), old, new (seconds from each, then), was_old, was_new (before)}], most first;
    by (whoever did most of it), why (the kind of the main thing they did, or with nobody to name, of the main reason; None: nothing clear), by_team, also (others on their team who did at least half as much), push (where
    they were), dist (seconds from the old spawn), blocked (right in it), trail (their way there), since (when the first of it happened), behind (the new spawn is
    right by the other team's own). S: every spawn of the game with its area; flips: the game's, in time order; L: its lives()."""
    run, old, new = run_speed(m), f["from_at"], f["to_at"]
    t0, t1 = f["used"] - .25, f["t"] - .25
    D = lambda q, z: math.dist(q[:2], z) / run  # noqa: E731
    pts = m["pos"]
    last = lambda p, u: max((s["t"] for s in S if s["player"] == p and s["t"] <= u), default=-1e9)  # noqa: E731

    def at(p, u):                                      # where someone was; None: dead; False: not on the minimap
        if not any(a - .01 <= u <= b + .05 for a, b, _ in L.get(p) or []):
            return None
        q = _near(pts.get(p) or [], u, 1.5) or _near(pts.get(p) or [], u, 4.0)
        return q[1:3] if q else False

    def since(p, ok, u, back=20.0):                    # how long something had been so: back from u while ok(where they were)
        s = u
        P, lo = pts.get(p) or [], max(u - back, last(p, u))
        for i in range(bisect.bisect_right(P, u, key=lambda q: q[0]) - 1, -1, -1):
            q = P[i]
            if q[0] < lo or not ok(q[1:3]):
                break
            s = q[0]
        return s
    R = []
    for p, tm in m["team"].items():
        if p == f["player"]:
            continue
        mate = tm == f["team"]; T = MATE_PULL if mate else FOE_PULL
        va, vb = (lambda q: _pull(T, D(q, old))), (lambda q: _pull(T, D(q, new)))  # noqa: E731, B023
        cur, end = at(p, t0), at(p, t1)
        if cur is False or end is False:
            continue

        def moved(a, b, u):
            """They went from a to b, and were there at u."""
            less, more = va(a) - va(b), vb(b) - vb(a)  # noqa: B023
            v = less + more
            if v < .15:
                return
            if mate:  # noqa: B023
                k = "join" if D(b, new) <= SHUT_SEC and more > .25 or more > less else "left"
            else:
                k = "push" if less >= more else "open"
            w = {"push": lambda q: D(q, old) <= max(SHUT_SEC, D(b, old) + .7), "left": lambda q: D(q, old) > min(SHUT_SEC, max(D(b, old) - .5, 1)),
                 "join": lambda q: D(q, new) <= max(SHUT_SEC, D(b, new) + .7), "open": lambda q: D(q, new) > min(5.0, max(D(b, new) - .5, 1))}[k]
            R.append({"k": k, "p": p, "act": p, "v": v * (.5 if k == "open" else 1), "t": max(t0, since(p, w, u)), "old": D(b, old), "new": D(b, new), "was_old": D(a, old), "was_new": D(a, new), "at": tuple(b[:2])})  # noqa: B023
        for e in m["kills"]:
            if e["v"] != p or not t0 < e["t"] <= t1:
                continue
            q = tuple(e["vat"][:2]) if e.get("vat") else cur
            if cur and q:
                moved(cur, q, e["t"])
            if q and (v := va(q) - vb(q)) >= .15:
                R.append({"k": "lost" if mate else "clear", "p": p, "act": e["k"] or None, "v": v, "t": e["t"], "old": D(q, old), "new": D(q, new), "was_old": D(q, old), "was_new": D(q, new), "at": tuple(e["kat"][:2]) if e.get("kat") else q})
            r = _respawn(m, p, e); cur = r[1:3] if r and r[0] <= t1 + .01 else None
            if cur and (v := vb(cur) - va(cur)) >= .15:
                R.append({"k": "join" if mate else "swap", "p": p, "act": p if mate else None, "v": v, "t": r[0], "old": D(cur, old), "new": D(cur, new), "was_old": None, "was_new": None, "at": tuple(cur)})
        if cur and end:
            moved(cur, end, t1)
    R.sort(key=lambda r: -r["v"])
    f["reasons"] = R
    f.update(why=None, by=None, by_team=None, push=None, dist=None, blocked=False, also=[], trail=[], since=None)
    other = "B" if f["team"] == "A" else "A"
    # the other team's own spawn at that moment: come back in there, and they're behind the team that was pushing
    theirs = next((s["area"] for s in reversed(S) if s["team"] == other and s["area"] is not None and f["t"] - 45 <= s["t"] < f["t"]), None)
    f["behind"] = theirs is not None and math.dist(areas[theirs]["at"], new) < SHUT_SEC * run
    f["held"] = [p for p, tm in m["team"].items() if tm == f["team"] and p != f["player"] for q in [at(p, t1)] if q and D(q, old) <= SHUT_SEC]          # teammates still back at the old one
    if not R or R[0]["v"] < CLEAR:                     # nobody did anything since, but an enemy who was there all along is still what shuts it
        E = sorted((D(q, old), p, q) for p, tm in m["team"].items() if tm != f["team"] for q in [at(p, t1)] if q and D(q, old) <= SHUT_SEC and D(q, old) < D(q, new) - .5)
        if not E:
            return
        R[:] = [{"k": "near", "p": p, "act": p, "v": max(CLEAR, _pull(FOE_PULL, d)), "t": max(t0, since(p, lambda q: D(q, old) <= SHUT_SEC + .5, t1)), "old": d, "new": D(q, new), "was_old": d, "was_new": D(q, new), "at": tuple(q[:2])} for d, p, q in E[:2]]
    f["why"] = R[0]["k"]
    did: dict = defaultdict(float)
    for r in R:
        if r["act"]:
            did[r["act"]] += r["v"]
    top = max(did, key=did.get) if did else None
    if top and did[top] >= CLEAR:
        r = next(r for r in R if r["act"] == top)
        f.update(why=r["k"], by=top, by_team=m["team"].get(top), push=r["at"], dist=r["old"], blocked=r["k"] == "push" and r["old"] <= IN_SPAWN,
                 also=[p for p, v in sorted(did.items(), key=lambda q: -q[1]) if p != top and m["team"].get(p) == m["team"].get(top) and v >= max(CLEAR, .5 * did[top])])
        end = min(t1, r["t"] if r["k"] in ("clear", "lost") else t1)
        f["trail"] = [(x, y) for u, x, y, *_ in pts.get(top) or [] if max(end - 9, last(top, end)) <= u <= end]
    f["since"] = min(r["t"] for r in told(f))


def told(f: dict, most: int = 3) -> list[dict]:
    """The reasons for a spawn change worth telling, in the order they happened: those that did a good part of it."""
    R = f.get("reasons") or []
    if not R or R[0]["v"] < CLEAR:
        return []
    keep, seen = [], []
    for r in R:
        if r["v"] < max(CLEAR * .8, .3 * R[0]["v"]):
            break
        if (r["k"], r["p"]) in seen:
            continue
        seen.append((r["k"], r["p"])); keep.append(r)
    kinds = list(dict.fromkeys(r["k"] for r in keep))[:most]
    return sorted((r for r in keep if r["k"] in kinds), key=lambda r: r["t"])


def _to_hill(groups: list[dict], speeds: dict, areas: list[dict]):
    """(area, hill) -> the seconds from spawning there to that hill: what players took, or for a run nobody has made, the
    straight line stretched by how much longer the real ones are."""
    v = sorted(speeds.values())[len(speeds) // 2]
    line = lambda i, h: math.dist(areas[i]["at"], h["spot"]) / v  # noqa: E731
    bend = sorted(sorted(r)[len(r) // 2] / line(i, g) for g in groups for i, r in g["runs"].items() if len(r) >= 3 and line(i, g) > 2)
    k = bend[len(bend) // 2] if bend else 1.4
    by = {g["key"]: g for g in groups}

    def secs(i, key):
        r = sorted(by[key]["runs"].get(i, []))
        return float(r[len(r) // 2]) if len(r) >= 3 else k * line(i, by[key])
    return secs


def spawns(ms: list[dict], map_name: str, mode: str, only: str | None = None) -> list[dict]:
    """Where teams spawn on one Hardpoint or Hijack map, in groups: one per hill (Hardpoint, while it's up), or one per side
    a team spawns from for a half (Hijack). [{key, spot, areas, bases, spawns, flips, times, runs, n_games}]:
      key: the hill's P name, or 'Alpha Side' / 'Bravo Side'; spot: the hill's.
      areas: the map's spawn areas (spawn_areas), the same in every group. bases: pairs of them that are one base (_bases).
      spawns: [{t, id, player, team, x, y, area (which one, None: at none of them), flip?, stray?}]
      flips: the moments a team's spawns jumped across the map (see _flips), each with what moved it and who (see _why). Hardpoint
        adds hill (the one that mattered: the next one in its last 12 seconds), gain (seconds closer to it the new spawn is; below
        zero: further) and good (did that help the team of whoever caused it: True, False, or None when it changed little; a push
        that brings the other team back in behind the pusher's own didn't).
      times: Hardpoint, each time the hill was up: {id, label, t0, t1, a, b (points), names, joined, A: [spawns], B: [spawns]}.
      runs: Hardpoint, {area: [seconds from spawning there to stepping onto the hill]}, by those who got there.
    ms: every game there is on the map, whatever the mode (the areas come from all of them); mode: whose spawns ("HP" or
    "HJ"); only: just this game's (a game's breakdown)."""
    games = [m for m in ms if m["map"] == map_name and m["mode"] == mode]
    areas = spawn_areas(ms, map_name) if mode in ("HP", "HJ") else []
    if not games or not areas:
        return []

    def tagged(m, S):
        return [dict(s, id=m["id"], area=_area(areas, s["x"], s["y"], 1.35 * AREA_SEC * run_speed(m))) for s in S]
    out = []
    whole = {m["id"]: tagged(m, spawn_points(m)) for m in games}
    bases = _bases(games, whole, areas)                          # (from every game on the map, so one game's view agrees with the rest)
    if mode == "HP":
        sp = {i: S for i, S in whole.items() if only in (None, i)}
        for c in hill_map(games, map_name):
            g = {"key": c["name"], "spot": tuple(c["spot"]), "areas": areas, "bases": bases, "spawns": [], "flips": [], "times": [], "runs": defaultdict(list), "n_games": len(sp)}
            x0, y0 = c["spot"]; R = c.get("r") or HILL_R
            for m, h in c["ups"]:
                if m["id"] not in sp:
                    continue
                S = [s for s in sp[m["id"]] if h["t0"] <= s["t"] < h["t1"]]
                T = {"id": m["id"], "label": m.get("label"), "t0": h["t0"], "t1": h["t1"], "a": h["a"], "b": h["b"], "joined": h["joined"], "names": {"A": m.get("team_a"), "B": m.get("team_b")}}
                for tm in ("A", "B"):
                    T[tm] = [s for s in S if s["team"] == tm]
                    g["flips"] += [dict(f, t1=h["t1"]) for f in _flips(m, T[tm], areas, bases)]
                g["spawns"] += S; g["times"].append(T)
                for s in S:
                    if s["area"] is None:
                        continue
                    end = min((e["t"] for e in m["kills"] if e["v"] == s["player"] and e["t"] > s["t"]), default=h["t1"])
                    t = next((q[0] for q in m["pos"].get(s["player"]) or [] if s["t"] <= q[0] < min(end, h["t1"]) and math.hypot(q[1] - x0, q[2] - y0) <= R), None)
                    if t is not None:
                        g["runs"][s["area"]].append(t - s["t"])
            g["runs"] = dict(g["runs"]); g["flips"].sort(key=lambda f: (f["id"], f["t"])); g["times"].sort(key=lambda t: (t["id"], t["t0"]))
            if g["spawns"]:
                out.append(g)
        by = {m["id"]: m for m in games}
        for i, S in sp.items():
            fl = sorted((f for g in out for f in g["flips"] if f["id"] == i), key=lambda f: f["t"])
            L = lives(by[i]) if fl else {}
            for f in fl:
                _why(by[i], f, areas, S, fl, L)
        ups = {i: sorted((t["t0"], t["t1"], g["key"]) for g in out for t in g["times"] if t["id"] == i) for i in sp}
        secs_ = _to_hill(out, {i: run_speed(by[i]) for i in sp}, areas)
        for g in out:
            for f in g["flips"]:
                nxt = next((k for a, _, k in ups[f["id"]] if a >= f["t1"] - 1), None)
                f["hill"] = nxt if nxt and f["t1"] - f["t"] < 12 else g["key"]
                f["was"], f["now"] = secs_(f["from"], f["hill"]), secs_(f["to"], f["hill"])
                f["gain"] = f["was"] - f["now"]
                f["kind"] = _kind(f, g["spot"], sp[f["id"]], areas, run_speed(by[f["id"]]), f["gain"])
                f["good"] = None if not f["by"] or abs(f["gain"]) < SAME_RUN else (f["gain"] > 0) == (f["by_team"] == f["team"])
                if f["behind"] and f["why"] == "push" and f["gain"] > -SAME_RUN:       # no further from the hill, and now behind them
                    f["good"] = False
    else:
        stn = hj_stations(ms, map_name)
        mid = tuple((a + b) / 2 for a, b in zip(*(stn[k][:2] for k in ("Alpha", "Bravo")))) if all(stn.get(k) for k in ("Alpha", "Bravo")) else None
        side = {k: {"key": f"{k} Side", "spot": stn.get(k), "areas": areas, "bases": bases, "spawns": [], "flips": [], "times": [], "runs": {}, "n_games": 0} for k in ("Alpha", "Bravo")}
        for m in games:
            if only not in (None, m["id"]):
                continue
            S, half = whole[m["id"]], halftime(m)
            for a, b in [(0.0, half if half else m["seconds"] + 1)] + ([(half, m["seconds"] + 1)] if half else []):
                for tm in ("A", "B"):
                    seq = [s for s in S if s["team"] == tm and a <= s["t"] < b]
                    if not seq:
                        continue
                    g = side["Bravo" if goal_of(m, tm, a + 1) == "Alpha" else "Alpha"]      # they defend the one they aren't attacking
                    fl = _flips(m, seq, areas, bases)
                    for f in fl:
                        f["kind"] = _kind(f, mid, S, areas, run_speed(m), (math.dist(f["from_at"], mid) - math.dist(f["to_at"], mid)) / run_speed(m) if mid else 0)
                        f["spike"] = _prog(m, f["t"], "B" if tm == "A" else "A")     # how far the other team had the Spike then
                    g["spawns"] += seq; g["flips"] += fl; g["n_games"] += 1
            fl = sorted((f for g in side.values() for f in g["flips"] if f["id"] == m["id"]), key=lambda f: f["t"])
            L = lives(m) if fl else {}
            for f in fl:
                _why(m, f, areas, S, fl, L)
        out += [g for g in side.values() if g["spawns"]]
    return out


def all_spawns(groups: list[dict]) -> dict:
    """Every hill (or both sides) at once: the groups' spawns and flips put together."""
    return {"key": "ALL", "spot": None, "areas": groups[0]["areas"], "spawns": [s for g in groups for s in g["spawns"]],
            "flips": sorted((f for g in groups for f in g["flips"]), key=lambda f: (f["id"], f["t"])), "times": [], "runs": {},
            "n_games": max(g["n_games"] for g in groups)}


def _and(names: list) -> str:
    names = list(dict.fromkeys(names))
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else ""


CAUSE_OF = {"push": "push", "near": "push", "swap": "swap", "clear": "open", "open": "open", "left": "left", "lost": "left", "join": "join", None: None}      # the kinds of reason, as they're counted


def reason_words(rs: list[dict], f: dict, a: str, b: str) -> tuple[str, str]:
    """Reasons of one kind in words: (a few words that say what happened, a line on why that moves a spawn). a, b: the old and the new spawn."""
    k, who = rs[0]["k"], _and([r["p"] for r in rs]); many = len({r["p"] for r in rs}) > 1
    s = lambda v: f"{max(round(v), 1)}s"  # noqa: E731

    def secs(key):
        v = [s(r[key]) for r in sorted(rs, key=lambda r: r[key])[:2]]
        return " and ".join(v) if len(set(v)) == len(v) else f"both {v[0]}"
    up = lambda t: t[:1].upper() + t[1:]  # noqa: E731
    d = min(r["old"] for r in rs)
    if k == "push":
        t = f"{who} {'got into' if d <= IN_SPAWN else 'pushed up to' if d <= SHUT_SEC + .3 else 'pushed toward'} {a}"
        return t, ("Right on top of the spawn, so the game stopped using it." if d <= IN_SPAWN else up(f"{secs('old')} from the spawn: close enough to shut it.") if d <= SHUT_SEC + .3 else up(f"{secs('old')} from the spawn when {f['player']} came back."))
    if k == "near":
        return f"{who} {'were' if many else 'was'} up by {a}", up(f"{secs('old')} from the spawn: close enough to shut it.")
    if k == "swap":
        return f"{who} came back at {a}" if d <= SHUT_SEC else f"{who} came back near {a}", "The other team had that side by then."
    if k == "clear":
        by = _and([r["act"] for r in rs if r["act"]]) or "Someone"; n = min(r["new"] for r in rs)
        return f"{by} killed {who}", f"{who} {'were' if many else 'was'} {secs('new')} from {b}{', keeping it shut' if n <= SHUT_SEC + .3 else ''}. That opened it up."
    if k == "open":
        return f"{who} moved off {b}", f"From {secs('was_new')} away to {secs('new')}, which opened it up."
    if k == "left":
        near = any(r["was_old"] <= SHUT_SEC for r in rs)
        return f"{who} {'moved up off' if near else 'moved away from'} {a}", f"That left only {_and(stay)} back there." if (stay := [p for p in f.get("held") or [] if p not in {r["p"] for r in rs}]) else "Nobody was left back there to hold it."
    if k == "lost":
        by = _and([r["act"] for r in rs if r["act"]]) or "Someone"
        return f"{by} killed {who}", (f"{who} {'were' if many else 'was'} holding {a}." if d <= SHUT_SEC + 1 else f"{'They were' if many else 'That was'} the closest teammate{'s' if many else ''} to {a}.")
    return (f"{who} {'were' if many else 'was'} already up by {b}", "The game brings players back near their teammates.")


def change_steps(f: dict, areas: list[dict], team: str = "") -> list[tuple]:
    """How a spawn change came about, in steps: [(when, in the game's seconds, a few words, a line under them)], ending with the spawn itself. team: whose spawn it was."""
    a, b = areas[f["from"]]["name"], areas[f["to"]]["name"]
    out, R = [], told(f)
    for k in dict.fromkeys(r["k"] for r in R):
        rs = [r for r in R if r["k"] == k]
        if k in ("clear", "lost") and len({r["act"] for r in rs}) > 1 and rs[-1]["t"] - rs[0]["t"] > 8:          # (two kills some way apart are two steps)
            out += [(r["t"], *reason_words([r], f, a, b)) for r in rs]
        else:
            out.append((rs[-1]["t"] if k in ("clear", "lost") else rs[0]["t"], *reason_words(rs, f, a, b)))
    if not out:
        out = [(None, "Nothing clear moved it", f"{team or 'They'} had been coming back at {a}, and nobody's move explains the change.")]
    x = flip_words(f, areas)
    return sorted(out, key=lambda s: s[0] or 0) + [(f["t"], f"{f['player']} came back at {b}", x["so"] + ("" if f.get("good") is None or not f["by"] else f" That helped {f['by']}'s team." if f["good"] else f" That hurt {f['by']}'s own team."))]


KINDS = {"flip": "Flip", "deeper": "Deeper", "closer": "Closer", "shift": "Shift"}


def flip_words(f: dict, areas: list[dict]) -> dict:
    """A spawn change in words: {what (from → to), kind, cause (what did most of it), so (what sort of change it was, and in Hardpoint how much further or closer)}."""
    a, b = areas[f["from"]]["name"], areas[f["to"]]["name"]
    R = [r for r in told(f) if r["k"] == f["why"]] if f["why"] else []
    cause = reason_words(R, f, a, b)[0] if R else "Nothing clear moved it"
    hill = f.get("hill"); n = abs(round(f.get("gain") or 0))
    run = "" if not hill else f"{n}s {'closer to' if f['gain'] > 0 else 'further from'} {hill}" if abs(f["gain"]) >= SAME_RUN else f"about as far from {hill}"
    kind = f.get("kind")
    so = {"flip": f"A flip: the other side{', ' + run if run else ' of the map'}.", "deeper": f"A deeper spawn on the same side{': ' + run if run else ''}.",
          "closer": f"A closer spawn on the same side{': ' + run if run else ''}."}.get(kind, f"Another spawn on the same side{', ' + run if run else ''}.")
    if f["behind"] and f.get("good") is False and f["why"] == "push":
        so += " It put them behind the team that pushed."
    return {"what": f"{a} → {b}", "kind": KINDS.get(kind, ""), "cause": cause, "so": so}


GHOST_SEC = 12.0     # seconds: the longest a living player is shown where they probably were while the minimap didn't have them


def _played(m: dict, t0: float, t1: float, step: float) -> tuple:
    """Everyone on the minimap from t0 to t1, for a replay: (players, kills, blind). See flip_scene."""
    n = int((t1 - t0) / step + 1e-6)
    L, P = lives(m), []
    for p, tm in m["team"].items():
        parts = []
        for a, b, how in L.get(p) or []:
            if b < t0 or a > t1:
                continue
            Q = [tuple(q[:3]) for q in m["pos"].get(p) or [] if a - .01 <= q[0] <= b + .01 and t0 - GHOST_SEC <= q[0] <= t1 + GHOST_SEC]
            end = next((e["vat"] for e in m["kills"] if e["v"] == p and e.get("vat") and abs(e["t"] - b) < .6), None)
            if Q and end and b - Q[-1][0] > 1.0:
                Q.append((b, *end[:2]))                    # the last anyone knows of them: where they were killed
            at, cur, i = None, None, 0
            for k in range(n + 1):
                u = t0 + k * step
                if not Q or u < a - step / 2 or u > b + step / 2:
                    at = None
                    continue
                while i + 1 < len(Q) and Q[i + 1][0] <= u:
                    i += 1
                q, r, guess = Q[i], Q[i + 1] if i + 1 < len(Q) else None, 0
                if u < q[0]:
                    ok, x, y = q[0] - u <= 1.0, q[1], q[2]
                elif r is None:
                    ok, x, y, guess = u - q[0] <= GHOST_SEC, q[1], q[2], int(u - q[0] > 1.5)
                else:
                    e = (u - q[0]) / (r[0] - q[0])
                    ok, x, y, guess = r[0] - q[0] <= GHOST_SEC, q[1] + (r[1] - q[1]) * e, q[2] + (r[2] - q[2]) * e, int(r[0] - q[0] > 2.0 and u - q[0] > .3 and r[0] - u > .3)
                if not ok:
                    at = None
                    continue
                if at is None:
                    cur = {"k": k, "pts": []}; parts.append(cur)
                at = k
                d = None if guess else facing_at(m, p, u)
                cur["pts"].append((round(x, 1), round(y, 1), None if d is None else round(d), guess))
        P.append({"name": p, "team": tm, "parts": parts})
    K = [{"t": round(e["t"] - t0, 2), "k": e["k"], "v": e["v"], "kt": e["kt"], "vt": e["vt"], "at": tuple(e["vat"][:2]), "by": tuple(e["kat"][:2]) if e.get("kat") else None}
         for e in m["kills"] if e["v"] and e.get("vat") and t0 <= e["t"] <= t1]
    S = sorted({q[0] for v in m["pos"].values() for q in v if t0 - 6 <= q[0] <= t1 + 6})
    blind = [(round(max(0.0, a - t0), 2), round(min(t1, b) - t0, 2)) for a, b in zip(S, S[1:]) if b - a > 1.5 and b > t0 and a < t1]
    return P, K, blind


def flip_scene(m: dict, f: dict, step: float = .25) -> dict:
    """One spawn flip as it happened, to replay: from 8 seconds before it (or from just before whatever caused it, up to 20)
    until 2.5 after. Times in it are seconds from its start. {secs, flip, since (when the first reason for it began; None: nothing clear), old_shut, new_shut (when an
    enemy was close enough to each of the two spawns to shut it: [(from, to)]), step, run (minimap
    pixels a second at a sprint), players: [{name, team, parts: [{k (which step it starts at), pts: [(x, y, facing or None, 1 when that's a
    guess)]}]}] (a part for each life in it), kills: [{t, k, v, kt, at, by}] (by: where from), blind: [(from, to)] (no minimap in the
    video at all: a menu over the game, say)}.
    A living player the minimap doesn't have for a while doesn't vanish: they go from where they were last seen to where they're next
    seen (or were killed), marked as a guess."""
    t, since = f["t"], f.get("since")
    t0 = max(0.0, t - 8.0 if since is None else min(t - 8.0, max(since - 1.5, t - 21.5)))
    t1 = min(float(m["seconds"]), t + 2.5)
    n = int((t1 - t0) / step + 1e-6)
    P, K, blind = _played(m, t0, t1, step)

    def near(z):                                        # when an enemy was close enough to a spawn to shut it: [(from, to)]
        on = [any(math.dist(g["pts"][k - g["k"]][:2], z) <= SHUT_SEC * run_speed(m) for q in P if q["team"] != f["team"] for g in q["parts"] if 0 <= k - g["k"] < len(g["pts"])) for k in range(n + 1)]
        out: list = []
        for k, v in enumerate(on):
            if v and out and k * step - out[-1][1] <= 1.0:                      # (someone on the edge of it for a moment isn't open, then shut, then open)
                out[-1][1] = k * step
            elif v:
                out.append([k * step, k * step])
        return [(round(a, 2), round(b + step, 2) if b < n * step - .01 else 1e6) for a, b in out if b - a >= .5]
    return {"t0": t0, "secs": round(t1 - t0, 2), "flip": round(t - t0, 2), "since": None if since is None else round(max(0.0, since - t0), 2), "blind": blind,
            "old_shut": near(f["from_at"]), "new_shut": near(f["to_at"]), "step": step, "run": run_speed(m), "players": P, "kills": K}


def past_hill(m: dict, f: dict, spot: tuple) -> tuple:
    """(how many of the other team were past the hill, on the old spawn's side of it, when a spawn flipped; how many of them were seen)."""
    run = run_speed(m); vx, vy = f["from_at"][0] - spot[0], f["from_at"][1] - spot[1]; d = math.hypot(vx, vy) or 1
    en = [((q["x"] - spot[0]) * vx + (q["y"] - spot[1]) * vy) / d / run for q in f["snap"] if q["team"] != f["team"]]
    return sum(e > LINE_SEC for e in en), len(en)


def flip_tally(flips: list[dict]) -> dict:
    """Who moves spawns: {player: {n (changes they caused), flips (those that were flips), good, bad (Hardpoint: how it went for their own team), first (times
    they were the first to come up somewhere new)}}."""
    out: dict = defaultdict(lambda: {"n": 0, "flips": 0, "good": 0, "bad": 0, "first": 0})
    for f in flips:
        out[f["player"]]["first"] += 1
        if f["by"]:
            out[f["by"]]["n"] += 1; out[f["by"]]["flips"] += f.get("kind") == "flip"
            if f.get("good") is not None:
                out[f["by"]]["good" if f["good"] else "bad"] += 1
    return {p: dict(v) for p, v in out.items()}


BACK_SEC = 9.0       # seconds of sprinting: a player holding their team's spawn is no further from it than this
HOLD_RUN = 3         # spawns in a row at one place: that many and it's a hold
HOLD_TAIL = 15.0     # seconds a hold lasts past its last spawn, when nothing moved it


def holding(ms: list[dict], map_name: str, mode: str, only: str | None = None, hill: str | None = None) -> dict:
    """Holding spawns: a team coming back on the side it holds, spawn after spawn, because someone stays back there and enemies are kept
    off it; in Hardpoint, the closer side to the hill, with the other team left the long way round. A team's spawn is wherever it last
    spawned (in the last 45 seconds).
      holds: each time a team came back at one place HOLD_RUN times or more in a row, best first: [{id, team, hill, area, run (seconds from
        there to the hill), n (spawns), t0, t1, flip (what ended it, or None), out: {area, run, n} (where the other team mostly came back
        meanwhile), edge (seconds closer than them; None outside Hardpoint), pts (Hardpoint: points the team scored in it), anchor: {player, sec, at} (who
        stayed back, and their usual spot), block: {player, sec, area} (who sat on a closer spawn the other team could have had), stops: [...]}]
      players: {p: {maps, back (seconds as the one who stayed back: the closest teammate to their spawn, alive a while, with a teammate further
        up), block (Hardpoint: seconds near a spawn that would have brought the other team in closer to the hill), stops (enemies they
        killed within a few seconds' sprint of their own team's spawn)}}
      stops: [{t, id, player, victim, x, y, home, hill}]: those kills, where the enemy was.
      closer: Hardpoint, {"in": (n closer, n), "out": (…)}: how often a team's spawns came in closer to the hill than the other team's last
        ones, for the team in the hill and for the one trying to break it.
      stays: {"near": (kept, n), "clear": (kept, n)}: how often a team's next spawn was the same side again, with an enemy
        within SHUT_SEC of it and without; stays_at: {area: the same}. worth: Hardpoint, {area: [seconds a team was coming back there, points it scored in them, points the
        other team did]}. secs: Hardpoint, {(area, hill): seconds from one to the other}.
    hill: only while this one is up."""
    groups = spawns(ms, map_name, mode, only=only)
    out: dict = {"holds": [], "players": {}, "stops": [], "closer": {"in": [0, 0], "out": [0, 0]}, "stays": {"near": [0, 0], "clear": [0, 0]}, "stays_at": {}, "worth": {},
                 "areas": groups[0]["areas"] if groups else [], "secs": {}}
    if not groups:
        return out
    areas, by, bases = out["areas"], {m["id"]: m for m in ms}, groups[0]["bases"]
    hp = mode == "HP"
    if hp:
        games = [m for m in ms if m["map"] == map_name and m["mode"] == mode]
        secs = _to_hill(groups, {m["id"]: run_speed(m) for m in games if only in (None, m["id"])}, areas)
        out["secs"] = {(i, g["key"]): secs(i, g["key"]) for g in groups for i in range(len(areas))}
        spot = {g["key"]: g["spot"] for g in groups}
        # where a team could come back while each hill is up: anywhere someone has, but not the hill itself
        usable = {g["key"]: sorted(i for i, n in Counter(s["area"] for s in g["spawns"] if s["area"] is not None).items()) for g in groups}
    P: dict = defaultdict(lambda: {"maps": 0, "stops": 0, "back": 0, "block": 0})
    S: dict = defaultdict(list)
    ups: dict = defaultdict(list)
    for g in groups:
        for s in g["spawns"]:
            if s["area"] is not None:
                S[(s["id"], s["team"])].append(s)
        for t in g["times"]:
            ups[t["id"]].append((t["t0"], t["t1"], g["key"]))
    for i in sorted({i for i, _ in S}):
        m = by[i]; run = run_speed(m)
        when = lambda t: next((k for a, b, k in ups[i] if a <= t < b), None)  # noqa: E731, B023
        seen = {t: sorted(S[(i, t)], key=lambda s: s["t"]) for t in ("A", "B")}
        at = {t: [s["t"] for s in v] for t, v in seen.items()}

        def home(t, u):
            k = bisect.bisect_left(at[t], u) - 1  # noqa: B023
            return seen[t][k]["area"] if k >= 0 and u - at[t][k] <= 45 else None  # noqa: B023
        born = {p: sorted(s["t"] for t in ("A", "B") for s in seen[t] if s["player"] == p) for p in m["team"]}
        old = lambda p, u: u - max((b for b in born[p] if b <= u), default=-1e9)  # noqa: E731, B023
        LV = lives(m)
        alive = lambda p, u: any(a - .01 <= u <= b + .5 for a, b, _ in LV.get(p) or [])  # noqa: E731, B023
        same = lambda a, b: math.dist(areas[a]["at"], areas[b]["at"]) < SHUT_SEC * run  # noqa: E731, B023
        for p in m["team"]:
            P[p]["maps"] += 1
        line = {t: (lambda u, v=m["score"].get(t) or []: _at(v, u)) for t in ("A", "B")}
        stops, backs, blocks = [], [], []              # [(t, …)] of this game, for its holds
        for e in m["kills"]:
            if not e["k"] or not e["v"] or not e.get("vat") or e["kt"] == e["vt"] or old(e["v"], e["t"]) < 6 or hill and when(e["t"]) != hill:
                continue
            h, theirs = home(e["kt"], e["t"]), home(e["vt"], e["t"])
            if h is None or math.dist(e["vat"], areas[h]["at"]) > 5 * run or theirs is not None and same(h, theirs):
                continue
            P[e["k"]]["stops"] += 1
            stops.append({"t": e["t"], "id": i, "team": e["kt"], "player": e["k"], "victim": e["v"], "x": e["vat"][0], "y": e["vat"][1], "home": h, "hill": when(e["t"])})
        out["stops"] += stops
        for u in range(5, int(m["seconds"])):
            k_ = when(u)
            if hill and k_ != hill or hp and k_ is None:
                continue
            here = {p: q for p in m["team"] for q in [_near(m["pos"].get(p) or [], u, .8)] if q and alive(p, u)}
            for t, o in (("A", "B"), ("B", "A")):
                h, theirs = home(t, u), home(o, u)
                if hp and h is not None:                              # what a second of coming back there was worth
                    w = out["worth"].setdefault(h, [0, 0, 0]); w[0] += 1; w[1] += line[t](u + 1) - line[t](u); w[2] += line[o](u + 1) - line[o](u)  # noqa: B023
                if h is not None:
                    L = [(math.dist(q[1:3], areas[h]["at"]) / run, p) for p, q in here.items() if m["team"][p] == t]
                    if len(L) > 1 and min(L)[0] <= BACK_SEC and max(L)[0] - min(L)[0] > 3 and old(min(L)[1], u) > 8:
                        p = min(L)[1]; P[p]["back"] += 1; backs.append((u, t, p, here[p][1:3]))
                if hp and theirs is not None:
                    # the spawns that would bring the other team in closer than the one they're on, away from the hill and from our own side
                    far = secs(theirs, k_)
                    close = [a for a in usable[k_] if far - secs(a, k_) >= SAME_RUN and math.dist(areas[a]["at"], spot[k_]) > 3 * run and not same(a, theirs) and (h is None or not same(a, h))]
                    for p, q in here.items():
                        if close and m["team"][p] == t and old(p, u) > 6:
                            d, a = min((math.dist(q[1:3], areas[a]["at"]) / run, a) for a in close)
                            if d <= SHUT_SEC:
                                P[p]["block"] += 1; blocks.append((u, t, p, a))
        for t, o in (("A", "B"), ("B", "A")):
            for a, b in zip(seen[t], seen[t][1:]):
                if b["t"] - a["t"] > 45 or hill and when(b["t"]) != hill or hp and when(a["t"]) != when(b["t"]):
                    continue
                O = areas[a["area"]]["at"]
                en = [math.dist(q[1:3], O) / run for p, x in m["team"].items() if x != t for q in [_near(m["pos"].get(p) or [], b["t"] - .5, 1.0)] if q and alive(p, b["t"] - .5)]
                if en:
                    kept = math.dist(O, areas[b["area"]]["at"]) < FLIP_SEC * run or frozenset((a["area"], b["area"])) in bases
                    for box in (out["stays"], out["stays_at"].setdefault(a["area"], {"near": [0, 0], "clear": [0, 0]})):
                        c = box["near" if min(en) <= SHUT_SEC else "clear"]
                        c[0] += kept; c[1] += 1
            # closer in than the other team, or further out, for the team that has the hill and for the one that doesn't
            for s in seen[t] if hp else ():
                k_ = when(s["t"]); has = _on_hill(m, s["t"]); theirs = home(o, s["t"])
                if k_ is None or hill and k_ != hill or has not in ("A", "B") or theirs is None:
                    continue
                d = secs(theirs, k_) - secs(s["area"], k_)
                if abs(d) >= 1:
                    c = out["closer"]["in" if has == t else "out"]; c[0] += d > 0; c[1] += 1
            # the holds: spawns in a row at one place, until something moved them or the hill changed
            flips = {round(f["t"], 2): f for g in groups for f in g["flips"] if f["id"] == i and f["team"] == t}
            half = halftime(m) if not hp else None
            row: list = []

            def close_(end, f=None):
                if len(row) < HOLD_RUN:  # noqa: B023
                    return
                k_ = when(row[0]["t"])  # noqa: B023
                if hill and k_ != hill:
                    return
                a = Counter(s["area"] for s in row).most_common(1)[0][0]; t0 = row[0]["t"]; t1 = min(end, row[-1]["t"] + HOLD_TAIL)  # noqa: B023
                th = Counter(s["area"] for s in seen[o] if t0 - 5 <= s["t"] <= t1).most_common(1)  # noqa: B023
                H = {"id": i, "team": t, "hill": k_, "area": a, "run": secs(a, k_) if hp else None, "n": len(row), "t0": t0, "t1": t1, "flip": f, "out": None, "edge": None, "pts": None, "against": None,  # noqa: B023
                     "who": [(s["t"], s["player"]) for s in row], "anchor": None, "block": None, "stops": [q for q in stops if q["team"] == t and t0 <= q["t"] <= t1 and same(q["home"], a)]}  # noqa: B023
                if th:
                    H["out"] = {"area": th[0][0], "n": th[0][1], "run": secs(th[0][0], k_) if hp else None}
                    if hp:
                        H["edge"] = H["out"]["run"] - H["run"]
                if hp:
                    at_ = lambda u: max((v for x, v in m["score"].get(t) or [] if x <= u), default=0)  # noqa: E731, B023
                    H["pts"] = int(at_(t1) - at_(t0))
                    at_o = lambda u: max((v for x, v in m["score"].get(o) or [] if x <= u), default=0)  # noqa: E731, B023
                    H["against"] = int(at_o(t1) - at_o(t0))
                bk = [(p, xy) for u, tm, p, xy in backs if tm == t and t0 <= u <= t1]  # noqa: B023
                if bk:
                    p, n = Counter(p for p, _ in bk).most_common(1)[0]
                    if n >= 4:
                        xy = sorted(q for z, q in bk if z == p)
                        H["anchor"] = {"player": p, "sec": n, "at": min(xy, key=lambda c: sum(math.dist(c, d) for d in xy)), "t": min(u for u, tm, z, _ in backs if tm == t and z == p and t0 <= u <= t1)}  # noqa: B023
                bl = Counter((p, z) for u, tm, p, z in blocks if tm == t and t0 <= u <= t1 and not same(z, a))  # noqa: B023
                if bl:
                    (p, z), n = bl.most_common(1)[0]
                    if n >= 4:
                        H["block"] = {"player": p, "sec": n, "area": z, "t": min(u for u, tm, w, y in blocks if tm == t and w == p and y == z and t0 <= u <= t1)}  # noqa: B023
                out["holds"].append(H)
            for s in seen[t]:
                if row and (hp and when(s["t"]) != when(row[0]["t"]) or half and (s["t"] < half) != (row[0]["t"] < half)):
                    close_(next((b for a, b, _ in ups[i] if a <= row[0]["t"] < b), half or m["seconds"])); row = []
                if s.get("stray"):
                    continue
                if round(s["t"], 2) in flips:
                    close_(s["t"], flips[round(s["t"], 2)]); row = []
                row.append(s)
            close_(next((b for a, b, _ in ups[i] if row and a <= row[0]["t"] < b), m["seconds"]))
    # best first: the ones closer in than the other team, then by how long
    out["holds"].sort(key=lambda H: (not (H["edge"] is None or H["edge"] >= 1), -(H["t1"] - H["t0"]), H["id"], H["t0"]))
    out["players"] = {p: dict(v) for p, v in P.items()}
    return out


def hold_scene(m: dict, H: dict, areas: list[dict]) -> dict:
    """One hold, to replay from just before its first spawn until it ended (a long one, in Hijack: its last minute): like flip_scene, with spawns: [{t, team, at, held (one of the hold's own)}]."""
    t0, t1 = max(0.0, H["t0"] - 5.0), min(float(m["seconds"]), H["t1"] + 1.5)
    if t1 - t0 > 90:
        t0 = t1 - 60
    step = .25 if t1 - t0 <= 75 else .5
    P, K, blind = _played(m, t0, t1, step)
    mine = {round(t, 2) for t, _ in H["who"]}
    S = [{"t": round(s["t"] - t0, 2), "team": s["team"], "at": (s["x"], s["y"]), "p": s["player"], "held": s["team"] == H["team"] and round(s["t"], 2) in mine} for s in spawn_points(m) if t0 <= s["t"] <= t1]
    return {"t0": t0, "secs": round(t1 - t0, 2), "step": step, "run": run_speed(m), "players": P, "kills": K, "blind": blind, "spawns": S}


def hold_steps(H: dict, areas: list[dict]) -> list[tuple]:
    """How a hold went, in steps: [(when, in the game's seconds, a few words, a line under them)]."""
    a, hill, hp = areas[H["area"]]["name"], H["hill"], H["run"] is not None
    ms_ = lambda v: f"{int(v // 60)}:{int(v % 60):02d}"  # noqa: E731
    out = [(H["who"][0][0], f"{H['who'][0][1]} came back at {a}", f"The first of {H['n']} in a row there" + (f", {H['run']:.0f}s from {hill}." if hp else "."))]
    far = areas[H["out"]["area"]]["name"] if H["out"] and H["out"]["area"] != H["area"] else None
    if b := H["block"]:
        out.append((b["t"], f"{b['player']} blocked {areas[b['area']]['name']}", f"{b['sec']}s near the closer spawn the other team could have had" + (f", so they kept coming in from {far}{f', {H_run(H)}s out' if hp else ''}." if far else ".")))
    elif far:
        t = next((s for s, _ in H["who"][1:2]), H["t0"])
        out.append((t, f"The other team was left {far}", f"{H_run(H)}s out from {hill}, the long way round." if hp else "That's where they mostly came back meanwhile."))
    if (n := H["anchor"]) and (not b or n["player"] != b["player"]):
        out.append((n["t"], f"{n['player']} stayed back", f"The last one near {a} for {n['sec']}s, with the others further up."))
    if q := H["stops"]:
        who = Counter(x["player"] for x in q).most_common()
        out.append((q[0]["t"], f"{q[0]['player']} stopped {q[0]['victim']}" if len(q) == 1 else f"{len(q)} pushes stopped", f"Killed on the way into {a}." if len(q) == 1 else _and([p + (f" ({k})" if k > 1 else "") for p, k in who]) + f" killed them on the way into {a}."))
    f = H["flip"]; for_ = f"{H['n']} spawns in {ms_(H['t1'] - H['t0'])}" + (f", and {H['pts']}–{H['against']} on points." if hp and H["pts"] is not None else ".")
    if f:
        out.append((H["t1"], flip_words(f, areas)["cause"] if f["why"] else "Their spawn moved", f"That ended it: {for_}"))
    else:
        out.append((H["t1"], "The hill moved" if hp else "The half ended", f"It held until then: {for_}"))
    first, *mid, last = out
    return [first, *sorted(sorted(mid, key=lambda s: s[0])[:3]), last]


def H_run(H: dict) -> str:
    return f"{H['out']['run']:.0f}" if H.get("out") and H["out"]["run"] is not None else ""


def _on_hill(m: dict, t: float, back: float = 4.0) -> str | None:
    """Who had the hill in the seconds before a moment: "A", "B", or whatever the hill showed most (contested, empty). A recording read
    before the hill's own marker was: whoever last scored in it, just then."""
    if not m["hill_states"]:
        last = {x: max((q[0] for p, q in zip(v, v[1:]) if q[0] <= t and q[1] > p[1]), default=-1e9) for x, v in m["score"].items()}
        x = max(last, key=last.get) if last else None
        return x if x and t - last[x] <= back - .5 else None
    c: Counter = Counter()
    for a, b, s in m["hill_states"]:
        o = min(b, t) - max(a, t - back)
        if o > 0:
            c[s] += o
    return c.most_common(1)[0][0] if c else None


LINE_SEC = 1.0       # seconds of sprinting: this far past the hill, toward a team's spawn, is past the line


def past_line(ms: list[dict]) -> dict:
    """The line through the middle of the hill: how often a team's spawn moves by how many of the other team are past it (on the spawn's side
    of the hill) against how many are behind it, half a second before the next one of them comes back. {"past" (more of them past it), "even", "back":
    (flips, spawns)}, over every Hardpoint map."""
    out = {k: [0, 0] for k in ("past", "even", "back")}
    for name in sorted({m["map"] for m in ms if m["mode"] == "HP"}):
        for g in spawns([m for m in ms if m["map"] == name], name, "HP"):
            areas, by, (hx, hy) = g["areas"], {m["id"]: m for m in ms}, g["spot"]
            for T in g["times"]:
                m = by[T["id"]]; run = run_speed(m); LV = lives(m)
                for t in "AB":
                    S = [s for s in T[t] if s["area"] is not None]
                    for a, b in zip(S, S[1:]):
                        O, u = areas[a["area"]]["at"], b["t"] - .5
                        vx, vy = O[0] - hx, O[1] - hy; d = math.hypot(vx, vy)
                        if d < 1:
                            continue
                        en = [((q[1] - hx) * vx + (q[2] - hy) * vy) / d / run for p, x in m["team"].items() if x != t for q in [_near(m["pos"].get(p) or [], u, 1.0)]
                              if q and any(z0 <= u <= z1 + .5 for z0, z1, _ in LV.get(p) or [])]
                        if len(en) < 2:
                            continue
                        past, back = sum(e > LINE_SEC for e in en), sum(e < -LINE_SEC for e in en)
                        c = out["past" if past > back else "back" if back > past else "even"]
                        c[0] += math.dist(O, areas[b["area"]]["at"]) >= FLIP_SEC * run and frozenset((a["area"], b["area"])) not in g["bases"]; c[1] += 1
    return out


SPAWN_BANDS = ((0, 2), (2, 4), (4, 6), (6, None))      # seconds of sprinting: how far the nearest enemy or teammate is from a spawn area


def spawn_rules(ms: list[dict]) -> dict:
    """What moves a spawn: at every respawn, each of the map's spawn areas was used or not, with the nearest enemy (and
    teammate) some way from it. {n (respawns), enemy: [(lo, hi, how often an area that far from one gets used, against an
    average area, times seen)], mate: the same}."""
    acc = {k: [[0, 0] for _ in SPAWN_BANDS] for k in ("enemy", "mate")}
    n = seen = 0
    for m in ms:
        if m["mode"] not in ("HP", "HJ"):
            continue
        areas, run = spawn_areas(ms, m["map"]), run_speed(m)
        if len(areas) < 3:
            continue
        for s in spawn_points(m):
            i = _area(areas, s["x"], s["y"], 1.35 * AREA_SEC * run)
            if i is None:
                continue
            t = s["t"] - (1.5 if s["late"] else .5)
            at = {q: _near(m["pos"].get(q) or [], t, 1.6) for q in m["team"] if q != s["player"]}
            who = {"enemy": [v for q, v in at.items() if v and m["team"][q] != s["team"]], "mate": [v for q, v in at.items() if v and m["team"][q] == s["team"]]}
            if not who["enemy"]:
                continue
            n += 1; seen += len(areas)
            for k, L in who.items():
                if L:
                    for j, a in enumerate(areas):
                        d = min(math.dist(a["at"], (v[1], v[2])) for v in L) / run
                        b = next(b for b, (_, hi) in enumerate(SPAWN_BANDS) if hi is None or d < hi)
                        acc[k][b][0] += i == j; acc[k][b][1] += 1
    out = {"n": n}
    for k, v in acc.items():
        base = sum(u for u, _ in v) / max(sum(o for _, o in v), 1) or 1
        out[k] = [(lo, hi, (u / o) / base if o else None, o) for (lo, hi), (u, o) in zip(SPAWN_BANDS, v)]
    return out


# ---------------------------------------------------------------- weapons, loadouts, hill control
GUNS = ("HAN 86", "VEL 46", "SANG 9MM")          # the three guns; anything else (knife, grenade, a rare gun) is "Other"
GUN_NAMES = {"HAN 86": "HAN 86", "VEL 46": "VEL 46", "SANG 9MM": "Sang 9MM", "KRAIT P68": "Krait P68", "Knife": "Knife", "Grenade": "Grenade"}


def weapons(ms: list[dict]) -> dict:
    """{player: {kills, read, by: {weapon: n}, hs, wb, team_kills, maps, held: {gun: seconds}}} from the kill feed's
    weapon on each kill (kills with no weapon read count in kills, not in read), headshots and wallbangs, the team
    kills they made, and how long the video saw each gun in their hands (only while it was on their view)."""
    out: dict = defaultdict(lambda: {"kills": 0, "read": 0, "by": Counter(), "hs": 0, "wb": 0, "team_kills": 0, "maps": 0, "held": Counter()})
    for m in ms:
        for p in m["team"]:
            out[p]["maps"] += 1
        for e in m["kills"]:
            if not e["k"]:
                continue
            o = out[e["k"]]; o["kills"] += 1
            if e.get("w"):
                o["read"] += 1; o["by"][e["w"]] += 1
            o["hs"] += bool(e.get("hs")); o["wb"] += bool(e.get("wb"))
        for tk in m.get("team_kills") or []:
            if tk.get("k"):
                out[tk["k"]]["team_kills"] += 1
        for p, spans in (m.get("guns_seen") or {}).items():
            for a, b, g in spans:
                out[p]["held"][g] += max(0.0, float(b) - float(a))
    return {p: v for p, v in out.items() if v["kills"] or v["held"]}


def facing_at(m: dict, p: str, t: float, within: float = 1.0):
    """Which way player p was facing at time t (degrees on the minimap: 0 right, 90 down), or None."""
    fs = (m.get("facing") or {}).get(p) or []
    q = min(fs, key=lambda r: abs(r[0] - t), default=None)
    return float(q[1]) if q is not None and abs(q[0] - t) <= within else None


def hill_holds(m: dict) -> list[dict]:
    """Hardpoint, hill by hill: who held it through each rotation, from the hill's own marker on the broadcast.
    [{n, p, t0, t1, parts: [(t0, t1, state)]}], state "A"/"B" (the saved team holding it alone), "C" (both teams on it:
    contested) or "N" (nobody). Seconds the marker wasn't read are left out (a gap in the bar)."""
    hs = m.get("hill_states") or []
    if not hs:
        return []
    out = []
    for h in hills(m):
        parts = [(max(a, h["t0"]), min(b, h["t1"]), s) for a, b, s in hs if b > h["t0"] and a < h["t1"]]
        out.append({"n": h["n"], "p": h["p"], "t0": h["t0"], "t1": h["t1"], "parts": parts, "a": h["a"], "b": h["b"]})
    return out


# ---------------------------------------------------------------- watch: the moments to jump to in a map's video
MULTI_NAME = {2: "Double Kill", 3: "Triple Kill", 4: "Quad Kill"}
WATCH_GROUPS = {"SND": ["Rounds", "First Bloods", "Clutches", "Plants", "Multi-Kills", "Runs"],
                "HP": ["Hills", "Hill Breaks", "Spawn Changes", "Multi-Kills", "Runs"],
                "HJ": ["Halves", "Plants", "Clears", "Carrier Kills", "Long Carries", "Spawn Changes", "Multi-Kills", "Runs"]}
BREAK_HOLD = 5.0      # seconds: a hill break counts when the hill had been held this long, and the new team keeps it this long


def watch_moments(m: dict, ms: list[dict] | None = None) -> dict:
    """The moments in one map worth jumping to in its video, by kind: {"groups": [names in order], "chapters": [{group,
    t, title, sub, team}], "kills": [{t, k, v, kt, w}]}. Times are video seconds (what the reader read), a few seconds
    early so the moment plays in from its set-up. Groups by mode (WATCH_GROUPS):
      SnD: Rounds (from going live, who won, the score after), First Bloods, Clutches (won by the last player alive
        against two or more), Plants.
      Hardpoint: Hills (each rotation, with the points each team got on it), Hill Breaks (a team taking a hill the
        other had held, and whether they went on to win it), Spawn Changes.
      Hijack: Halves, Plants (dunk or throw-in, the score after, how the upload ended), Clears, Carrier Kills, Long
        Carries (20 seconds or more with the Spike), Spawn Changes.
      Every mode: Multi-Kills (who, and a double, triple…), Runs (5 or more kills in a row with no reply).
    ms: every game on the map (Hardpoint's P names and the spawn areas come from the map's games)."""
    ch = []
    sc = score_lines(m)
    score_at = lambda tm, t: _at(sc.get(tm) or [], t)  # noqa: E731
    tname = lambda t: m.get("team_a" if t == "A" else "team_b") or f"Team {t}"  # noqa: E731
    ms_ = ms or [m]
    if m["mode"] == "SND":
        R = snd([m])["maps"].get(m["id"]) or []
        for r in R:
            a_, b_ = score_at("A", r["t1"] + 0.5), score_at("B", r["t1"] + 0.5)
            ch.append({"group": "Rounds", "t": max(0.0, r["t0"] - 3), "at": r["t0"], "title": f"Round {r['n']}", "team": r["winner"],
                       "sub": f"score after: {a_}–{b_}"})
            fb = r.get("fb")
            if fb and fb.get("k"):
                ch.append({"group": "First Bloods", "t": max(0.0, fb["t"] - 4), "at": fb["t"], "title": f"Round {r['n']} · {fb['k']} → {fb['v']}", "team": fb.get("kt"),
                           "sub": " · ".join(x for x in (GUN_NAMES.get(fb.get("w"), fb.get("w")) or "",
                                                         "round won" if fb.get("kt") == r["winner"] else "round lost") if x)})
            for s_ in r["situations"]:          # a clutch: a last player alive winning the round against two or more
                if s_["won"] and s_["vs"] >= 2:
                    ch.append({"group": "Clutches", "t": max(0.0, s_["t"] - 2), "at": s_["t"], "title": f"Round {r['n']} · {s_['player']} 1v{s_['vs']}", "team": s_["team"],
                               "sub": f"won it · {score_at('A', r['t1'] + 0.5)}–{score_at('B', r['t1'] + 0.5)}"})
            if r.get("plant_t") is not None:
                ch.append({"group": "Plants", "t": max(0.0, r["plant_t"] - 6), "at": r["plant_t"], "title": f"Round {r['n']} · {r.get('planter') or 'Bomb'} plants {r['plant']}",
                           "team": r.get("plant_team"), "sub": "round won" if r.get("plant_team") == r["winner"] else "round lost"})
    elif m["mode"] == "HP":
        names = {}
        for c in hill_map(ms_, m["map"]):
            for m_, h in c["ups"]:
                if m_ is m or m_["id"] == m["id"]:
                    names[h["n"]] = c["name"]
        hs = hills(m)
        for h in hs:
            ch.append({"group": "Hills", "t": max(0.0, h["t0"] - 5), "at": h["t0"], "title": f"{names.get(h['n'], 'Hill')}", "team": h.get("winner"),
                       "sub": f"points on it {h['a']}–{h['b']}"})
        # hill breaks: inside one rotation, the hill going from one team's hands to the other's
        segs = [(a, b, st_) for a, b, st_ in m.get("hill_states") or [] if st_ in ("A", "B")]
        for h in hs:
            own, since = None, None
            for a, b, st_ in [x for x in segs if h["t0"] - 1 <= x[0] < h["t1"]]:
                if st_ == own:
                    continue
                if own is not None and a - since >= BREAK_HOLD and b - a >= BREAK_HOLD - 0.5:
                    won_ = h.get("winner") == st_
                    ch.append({"group": "Hill Breaks", "t": max(0.0, a - 8), "at": a, "title": f"{names.get(h['n'], 'Hill')} Break", "team": st_,
                               "sub": f"other team had it {round(a - since)}s · " + ("won the hill" if won_ else "lost the hill anyway")})
                if own is None or st_ != own:
                    own, since = st_, a
    elif m["mode"] == "HJ":
        half = halftime(m)
        ch.append({"group": "Halves", "t": 0.0, "at": 0.0, "title": "First Half", "team": None, "sub": "from the start"})
        if half is not None:
            ch.append({"group": "Halves", "t": max(0.0, half - 3), "at": half, "title": "Second Half", "team": None,
                       "sub": f"{score_at('A', half)}–{score_at('B', half)} at the half"})
        h = m.get("hj") or {}
        for p in h.get("plants") or []:
            t = p.get("t")
            if t is None:
                continue
            how = {"dunk": "dunks it", "thrown in": "throws it in"}.get(p.get("how"), "plants")
            end_ = {"cleared": f"cleared by {p['cleared_by']}" if p.get("cleared_by") else "cleared", "full upload": "full upload",
                    "half ended": "half ended on it", "map ended": "map ended on it"}.get(p.get("ended"), "")
            ch.append({"group": "Plants", "t": max(0.0, t - 8), "at": t, "title": f"{p.get('player') or 'Spike'} {how}", "team": p.get("team"),
                       "sub": " · ".join(x for x in (f"{score_at('A', t + 3)}–{score_at('B', t + 3)} after", end_, f"{p['points']} points" if p.get("points") else "") if x)})
            if p.get("ended") == "cleared" and p.get("t1") is not None:
                other = ("B" if p.get("team") == "A" else "A") if p.get("team") else None
                ch.append({"group": "Clears", "t": max(0.0, p["t1"] - 7), "at": p["t1"], "title": f"{p.get('cleared_by') or tname(other or 'A')} clears",
                           "team": other, "sub": f"{p.get('player') or 'the planter'}'s plant, {p.get('points') or 0} points in"
                           + (f" · with {', '.join(p['also_clearing'])}" if p.get("also_clearing") else "")})
        for c in carries([m]):
            if c["ended"] == "carrier killed" and c.get("killer"):
                ch.append({"group": "Carrier Kills", "t": max(0.0, c["t1"] - 5), "at": c["t1"], "title": f"{c['killer']} stops {c['player']}",
                           "team": "B" if c["team"] == "A" else "A",
                           "sub": ("right after the pick-up" if (c.get("end_push") or 0) < 0.05 else f"they'd pushed it {round(100 * c['end_push'])}% of the way")
                           if c.get("end_push") is not None else "carrier killed"})
            if c["seconds"] >= 20:
                ch.append({"group": "Long Carries", "t": max(0.0, c["t0"] - 2), "at": c["t0"], "title": f"{c['player']}", "team": c.get("team"),
                           "sub": f"{round(c['seconds'])} s with the Spike · {c['ended']}"})
    if m["mode"] in ("HP", "HJ"):
        for g in spawns(ms_, m["map"], m["mode"], only=m["id"]):
            for f in g["flips"]:
                w = flip_words(f, g["areas"])
                ch.append({"group": "Spawn Changes", "t": max(0.0, f["t"] - 8), "at": f["t"],
                           "title": (f"{g['key']} · " if m["mode"] == "HP" else "") + w["what"], "team": f["team"],
                           "sub": f"{w['kind']} · {w['cause']} · {f['player']} came back at {g['areas'][f['to']]['name']}"})
    # every mode: multi-kills and long runs
    for mk in m.get("multi") or []:
        ts_ = [e["t"] for e in m["kills"] if e["k"] == mk["player"] and mk["t"] - 6 <= e["t"] <= mk["t"] + 1]
        t0 = min(ts_) if ts_ else mk["t"]
        team_ = m["team"].get(mk["player"])
        ch.append({"group": "Multi-Kills", "t": max(0.0, t0 - 4), "at": t0, "title": f"{mk['player']} · {MULTI_NAME.get(mk['kills'], str(mk['kills']) + ' Kills')}",
                   "team": team_, "sub": ""})
    for r in fights([m])["runs"]:
        if r["n"] >= 5:
            ks = [e["k"] for e in m["kills"] if e["kt"] == r["team"] and e["t"] >= r["t0"] - 0.01 and e["k"]][:r["n"]]
            by = sorted({k: ks.count(k) for k in ks}.items(), key=lambda kv: -kv[1])        # who got them: "Carl 3 · Sal 2 · Vera 1"
            ch.append({"group": "Runs", "t": max(0.0, r["t0"] - 4), "at": r["t0"], "title": f"{r['n']} Kills in a Row", "team": r["team"],
                       "sub": " · ".join(f"{k} {v}" for k, v in by)})
    ch.sort(key=lambda c: c["t"])
    kills = [{"t": max(0.0, e["t"] - 4), "at": e["t"], "k": e["k"], "v": e["v"], "kt": e["kt"], "w": GUN_NAMES.get(e.get("w"), e.get("w"))}
             for e in m["kills"] if e["k"] and e["v"]]
    have = {c["group"] for c in ch}
    return {"groups": [g for g in WATCH_GROUPS.get(m["mode"], []) if g in have], "chapters": ch, "kills": kills}


def _track(pts: list, t0: float, t1: float, step: float = 0.25):
    """A player's minimap spot every `step` seconds from t0 to t1 (straight-line between readings), or None if they
    weren't seen steadily that whole time (a gap over 1.6 s, or a jump too big to be running)."""
    seg = [q for q in pts if t0 - 1.0 <= q[0] <= t1 + 1.0]
    if len(seg) < 4 or seg[0][0] > t0 + 0.5 or seg[-1][0] < t1 - 0.5:
        return None
    for a, b in zip(seg, seg[1:]):
        dt = b[0] - a[0]
        if dt > 1.6 or (dt > 0 and math.hypot(b[1] - a[1], b[2] - a[2]) / dt >= 60):
            return None
    out, j, t = [], 0, t0
    while t <= t1 + 1e-6:
        while j < len(seg) - 2 and seg[j + 1][0] < t:
            j += 1
        a, b = seg[j], seg[j + 1]
        f = 0.0 if b[0] == a[0] else min(1.0, max(0.0, (t - a[0]) / (b[0] - a[0])))
        out.append((round(a[1] + f * (b[1] - a[1]), 1), round(a[2] + f * (b[2] - a[2]), 1)))
        t += step
    return out


def _life_spans(m: dict, p: str) -> list[tuple]:
    """One player's lives on one map: [(start, end, died)]. Respawn modes: spawn to death (lives()); SnD: from the
    round going live to their death or the round's end."""
    if m["mode"] == "SND":
        out = []
        for r in snd([m])["maps"].get(m["id"], []):
            if p in r["away"]:
                continue
            d = next((e["t"] for e in r["kills"] if e["v"] == p), None)
            out.append((r["t0"], d if d is not None else r["t1"], d is not None))
        return out
    return [(a, b, how == "died") for a, b, how in lives(m).get(p, [])]


def typical_lives(ms: list[dict], p: str, map_name: str | None = None, step: float = 0.25, n: int = 5) -> list[dict]:
    """A player's most typical lives, to replay: each life seen the whole way on the minimap and 6 seconds or longer,
    ranked by how close its length is to their usual life and its pace to their usual Pace (so a clip shows how they
    normally play). [{id, map, mode, label, t0, secs, died, pts, dist, pace}], most typical first."""
    pc_ = pace(ms).get(p)
    if not pc_:
        return []
    c = []
    for m in ms:
        if p not in m["team"] or not m["pos"].get(p) or (map_name and m["map"] != map_name):
            continue
        sp = [x[3] for v in m["pos"].values() for x in _speeds(v)]
        lobby = sum(sp) / len(sp) if sp else 1.0
        for a, b, died in _life_spans(m, p):
            if b - a < 6:
                continue
            tr = _track(m["pos"][p], a + 0.5, b, step)
            if not tr:
                continue
            dist = sum(math.dist(u, w) for u, w in zip(tr, tr[1:]))
            c.append({"id": m["id"], "map": m["map"], "mode": m["mode"], "label": m.get("label"), "t0": a + 0.5, "secs": round(b - a - 0.5, 2),
                      "died": died, "pts": tr, "dist": round(dist), "pace": round(dist / max(b - a - 0.5, 1) / max(lobby, 1e-6), 2)})
    if not c:
        return []
    lens = sorted(x["secs"] for x in c)
    med = lens[len(lens) // 2]
    c.sort(key=lambda x: abs(math.log(x["secs"] / med)) + 2 * abs(math.log(max(x["pace"], .05) / max(pc_["pace"], .05))))
    return c[:n]


def life_pair(ms: list[dict], a: str, b: str, n: int = 5) -> dict:
    """Typical lives for two players to replay side by side, paired so each pair compares the way their overall Pace
    does (the quicker player's life is the quicker one, by about the same margin), on the same map when they've both
    played one (the map with the most games for both), so the picture's scale matches.
    {"map": name or None, "pairs": [(life a, life b)]}, best pair first."""
    pc_ = pace(ms)
    if a not in pc_ or b not in pc_:
        return {"map": None, "pairs": []}
    want = math.log(max(pc_[a]["pace"], .05) / max(pc_[b]["pace"], .05))
    cnt = lambda p: {k: sum(1 for m in ms if m["map"] == k and p in m["team"]) for k in sorted({m["map"] for m in ms})}  # noqa: E731
    ca, cb = cnt(a), cnt(b)
    both = sorted((k for k in ca if ca[k] and cb.get(k)), key=lambda k: (-min(ca[k], cb[k]), k))
    found = []
    for k in both + ([None] if not both else []):
        la, lb = typical_lives(ms, a, k, n=12), typical_lives(ms, b, k, n=12)
        if not (la and lb):
            continue
        def cum(lf):
            out, d = [0.0], 0.0
            for u, w in zip(lf["pts"], lf["pts"][1:]):
                d += math.dist(u, w); out.append(d)
            return out
        ca_, cb_ = [cum(x) for x in la], [cum(y) for y in lb]
        sc = []
        for i, x in enumerate(la):
            for j, y in enumerate(lb):
                r = math.log(max(x["pace"], .05) / max(y["pace"], .05))
                if (r > 0) != (want > 0) and abs(want) > .02:
                    continue                        # the quicker player has to look quicker
                # ...and be ahead on ground covered for most of the time both are alive, so the bars agree with Pace
                k_ = min(len(ca_[i]), len(cb_[j]))
                lead = sum(1 for q in range(4, k_) if (ca_[i][q] >= cb_[j][q]) == (want >= 0)) / max(k_ - 4, 1)
                if lead < .6 and abs(want) > .02:
                    continue
                sc.append((abs(r - want) * 3 + .08 * (i + j) + abs(math.log(x["secs"] / y["secs"])) * .5 + (1 - lead) * 2, i, j))
        sc.sort()
        # the first pair shown is the clearest one: over the stretch both are alive, the quicker player covers the most
        # ground compared with the other, leads nearly all the way, and the two lives last about as long
        # (picked from a wider pool of their lives, each still within a quarter of that player's usual Pace)
        near = lambda lf, p_: abs(math.log(max(lf["pace"], .05) / max(pc_[p_]["pace"], .05))) <= math.log(1.25)  # noqa: E731
        la2 = [x for x in typical_lives(ms, a, k, n=80) if near(x, a)]
        lb2 = [y for y in typical_lives(ms, b, k, n=80) if near(y, b)]
        ca2, cb2 = [cum(x) for x in la2], [cum(y) for y in lb2]
        clear = []
        for i, x in enumerate(la2):
            for j, y in enumerate(lb2):
                k_ = min(len(ca2[i]), len(cb2[j]))
                if k_ < 10:
                    continue
                da, db = ca2[i][k_ - 1], cb2[j][k_ - 1]
                if min(da, db) <= 0:
                    continue
                gap = math.log(da / db) * (1 if want >= 0 else -1)
                if gap <= 0:
                    continue
                lead = sum(1 for q in range(4, k_) if (ca2[i][q] >= cb2[j][q]) == (want >= 0)) / max(k_ - 4, 1)
                clear.append((gap * 2 + lead * 1.5 - abs(math.log(x["secs"] / y["secs"])) * .6 + min(k_ / 4, 25) / 10, i, j))
        clear.sort(reverse=True)
        used_a, used_b, pairs = set(), set(), []
        if clear:
            x0, y0 = la2[clear[0][1]], lb2[clear[0][2]]
            pairs.append((x0, y0))
            used_a = {i for i, x in enumerate(la) if (x["id"], x["t0"]) == (x0["id"], x0["t0"])}
            used_b = {j for j, y in enumerate(lb) if (y["id"], y["t0"]) == (y0["id"], y0["t0"])}
        for _, i, j in sc:
            if i in used_a or j in used_b:
                continue
            pairs.append((la[i], lb[j])); used_a.add(i); used_b.add(j)
            if len(pairs) >= n + 1:
                break
        if pairs:
            found.append((clear[0][0] if clear else -1e9, k, pairs))
            if k is None or len(found) >= 3:
                break
    if found:
        _, k, pairs = max(found, key=lambda f: f[0])     # the map with the clearest first pair
        return {"map": k, "pairs": pairs}
    return {"map": None, "pairs": []}


# ---------------------------------------------------------------- new: trades, rotations, spawn control, site hits, carry survival, roles
SITE_R = 38.0          # minimap pixels: an attacker this close to a bomb site's plant spot is on the site


def trade_pairs(ms):
    """Who avenges whom: {(avenger, avenged): n}. A trade: a teammate kills your killer within TRADE_SEC of your death."""
    out = defaultdict(int)
    for (v, k, a), n in trade_chains(ms).items():
        out[(a, v)] += n
    return dict(out)


def trade_chains(ms):
    """Every trade as its whole chain: {(went down, their killer, the teammate who killed the killer): n}. A trade: a
    teammate kills your killer within TRADE_SEC of your death (the first such kill counts, once)."""
    out = defaultdict(int)
    for m in ms:
        K = sorted(m["kills"], key=lambda e: e["t"])
        for i, e in enumerate(K):
            if not (e["k"] and e["v"]):
                continue
            for e2 in K[i + 1:]:
                if e2["t"] - e["t"] > TRADE_SEC:
                    break
                if e2["v"] == e["k"] and e2["k"] and e2["kt"] == e["vt"] and e2["k"] != e["v"]:
                    out[(e["v"], e["k"], e2["k"])] += 1
                    break
    return dict(out)


def site_hits(ms):
    """SnD: per attacking team-in-a-game: the seconds into each round until the first attacker is on a bomb site, and
    which site; rounds where no attacker got on a site before the round ended count as no hit."""
    out = []
    for mp in sorted({m["map"] for m in ms if m["mode"] == "SND"}):
        sites = site_spots(ms, mp)
        if len(sites) < 2:
            continue
        for m in [x for x in ms if x["map"] == mp and x["mode"] == "SND"]:
            for r in snd([m])["maps"].get(m["id"], []):
                if not r.get("attack"):
                    continue
                best = None
                for p, t in m["team"].items():
                    if t != r["attack"]:
                        continue
                    for q in m["pos"].get(p) or []:
                        if r["t0"] <= q[0] <= r["t1"]:
                            for k, sp in sites.items():
                                if math.hypot(q[1] - sp[0], q[2] - sp[1]) <= SITE_R:
                                    if best is None or q[0] < best[0]:
                                        best = (q[0], k, p)
                                    break
                out.append({"id": m["id"], "map": mp, "round": r["n"], "team": r["attack"], "hit": (best[0] - r["t0"]) if best else None,
                            "site": best[1] if best else None, "first": best[2] if best else None, "plant": r.get("plant"), "won": r["winner"] == r["attack"]})
    return out


def carry_survival(ms, grid=tuple(i / 2 for i in range(61))):
    """Hijack: share of carries still alive after t seconds, counting only the carrier being killed as the end (a carry
    that ended another way, a plant or a throw, leaves the count there: the standard survival-curve method)."""
    cs = carries(ms)
    def curve(sel):
        alive = 1.0; out = []
        times = sorted({round(c["seconds"], 1) for c in sel if c["ended"] == "carrier killed"})
        pts = [(0.0, 1.0)]
        for t in times:
            at_risk = sum(1 for c in sel if c["seconds"] >= t)
            died = sum(1 for c in sel if c["ended"] == "carrier killed" and round(c["seconds"], 1) == t)
            if at_risk:
                alive *= 1 - died / at_risk
            pts.append((t, alive))
        return [(g, next((a for t, a in reversed(pts) if t <= g), 1.0)) for g in grid]
    by_p = defaultdict(list)
    for c in cs:
        by_p[c["player"]].append(c)
    return {"all": curve(cs), "n": len(cs), "killed": sum(1 for c in cs if c["ended"] == "carrier killed"),
            "players": {p: (curve(v), len(v)) for p, v in by_p.items() if len(v) >= 3}}


def fingerprint(ms: list[dict]) -> dict:
    """Each player's role fingerprint: where they rank in the league (0 = lowest, 1 = highest) on six things that
    describe how they play: Hill Time (per Hardpoint map), Opening Duels (share won), Pace, Spacing (gap to the
    nearest teammate), Trading (share of their deaths avenged) and Rotations (share of new hills they were on in time).
    {"axes": [names], "v": {player: [ranks]}, "raw": {player: [values]}}. A player with no value on one axis sits in
    the middle (0.5) there. role: a rough label from the shape: Hill Anchor, Rotator, Entry, Support or Flex."""
    fg = fights(ms)["players"]; pc_ = pace(ms); sp = spacing(ms); ro = defaultdict(list)
    for r in rotation_states(ms):
        ro[r["player"]].append(r["state"] in ("there", "ontime"))
    hp = [m for m in ms if m["mode"] == "HP"]
    gaps = [v["gap"] for v in sp.values() if v.get("gap")]
    gavg = sum(gaps) / len(gaps) if gaps else 1
    P = sorted(fg)
    def ht(p):
        v = [x for x in (off(m, p, "hill_time") for m in hp if p in m["team"]) if x]
        return sum(v) / len(v) if v else None
    def med(v):
        return sum(v) / len(v) if len(v) >= 3 else None
    cols = [("Hill Time", {p: ht(p) for p in P}, False),
            ("Opening Duels", {p: fg[p].get("open_k", 0) / (fg[p].get("open_k", 0) + fg[p].get("open_d", 0)) if fg[p].get("open_k", 0) + fg[p].get("open_d", 0) >= 5 else None for p in P}, False),
            ("Pace", {p: pc_[p]["pace"] if p in pc_ else None for p in P}, False),
            ("Spacing", {p: sp[p]["gap"] / gavg if sp.get(p, {}).get("gap") else None for p in P}, False),
            ("Trading", {p: fg[p].get("traded", 0) / fg[p]["deaths"] if fg[p].get("deaths") else None for p in P}, False),
            ("Rotations", {p: med(ro.get(p, [])) for p in P}, False)]
    def rank(vals, p, low):
        xs = sorted(v for v in vals.values() if v is not None)
        if vals.get(p) is None or len(xs) < 2:
            return 0.5
        r = (sum(1 for x in xs if x < vals[p]) + (sum(1 for x in xs if x == vals[p]) - 1) / 2) / (len(xs) - 1)
        return 1 - r if low else r
    v = {p: [round(rank(c, p, low), 3) for _, c, low in cols] for p in P}
    def role(r):
        hill, opn, pce, spc_, trd, rot = r
        if hill >= .66 and pce <= .5:
            return "Hill Anchor"
        if rot >= .66 and pce >= .5:
            return "Rotator"
        if opn >= .66:
            return "Entry"
        if trd >= .66 and spc_ <= .5:
            return "Support"
        return "Flex"
    return {"axes": [a for a, _, _ in cols], "v": v, "raw": {p: [c[p] for _, c, _ in cols] for p in P}, "role": {p: role(v[p]) for p in P}}
