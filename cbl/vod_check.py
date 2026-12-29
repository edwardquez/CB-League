"""Data Check: the reader's results tested against everything else on the screen, on every read and every rebuild.

The end-of-map scoreboard proves the totals, but most of what the app shows (where players were, who killed whom, when
a hill changed hands) isn't on it, so a mistake there wouldn't show up in any total. The game shows nearly everything
twice, though: a kill is on the feed and in two players' counts, a hill's holder is a marker and a score ticking up, a
plant is a banner and a number. Each check here compares two of those, or asks for something impossible (a dead player
shooting, someone crossing the map in a quarter second). The limits come from the league's own recordings: a good
reading passes all of them with room to spare, and the readers before 2026.12.27 fail on player positions.

check(r, frames) -> [{name, ok (True, False, or None when there's nothing to compare), got, at (where to look)}]
"""
from __future__ import annotations

import math
import random
from collections import Counter, defaultdict

from cbl import vod


def mmss(t: float) -> str:
    return f"{int(t) // 60}:{int(t) % 60:02d}"


def _row(name: str, good: bool | None, got: str, at: list | None = None) -> dict:
    return {"name": name, "ok": good, "got": got, "at": [str(x) for x in (at or [])[:6]]}


def _share(a: float, n: float) -> str:
    return f"{100 * a / n:.1f}%" if n else "none"


def _steps(line: list, i: int = 1) -> list[tuple]:
    """(time, before, after) every time one of a line's numbers changes."""
    return [(b[0], a[i], b[i]) for a, b in zip(line, line[1:]) if b[i] != a[i]]


def _at(line: list, t: float) -> int:
    v = 0
    for q in line:
        if q[0] > t:
            break
        v = q[1]
    return v


def _scoreboard(r: dict, nm) -> dict:
    ck = r.get("checks") or []
    tol = {"hill_time": 3, "data_uploaded": 5}                         # the last seconds can tick after the overlay is gone
    bad = [c for c in ck if not c["ok"] and (c["video"] is None or abs(c["video"] - (c["scoreboard"] or 0)) > tol.get(c["stat"], 0))]
    return _row("Final Scoreboard", None if not ck else not bad, f"{len(ck) - len(bad)} of {len(ck)} player totals match" if ck else "not in the video",
                [f"{c['player']} {c['stat'].replace('_', ' ')} {c['video']} (scoreboard {c['scoreboard']})" for c in bad])


def _final_score(r: dict) -> dict:
    want = r.get("board_score")
    got = [(r.get("score") or {}).get(s) or [] for s in ("sa", "sb")]
    if not want or None in want or not all(got):
        return _row("Final Score", None, "not on the end-of-map scoreboard")
    have = [g[-1][1] for g in got]
    return _row("Final Score", have == list(want), f"read {have[0]}–{have[1]}, scoreboard {want[0]}–{want[1]}")


def _pairs(r: dict, nm) -> dict:
    """The killer's kills and the victim's deaths go up at the same moment on the scoreboard."""
    ups = {s: _steps(r["lines"][s]["kd"], 1) for s in r["players"]}; downs = {s: _steps(r["lines"][s]["kd"], 2) for s in r["players"]}
    n, bad = 0, []
    for e in r["kills"]:
        k, v = e.get("killer"), e.get("victim")
        if not k or not v or e.get("team_kill") or not downs.get(v) or not ups.get(k):
            continue
        n += 1
        d = min((t for t, *_ in downs[v]), key=lambda t: abs(t - e["t"]))
        if min(abs(t - d) for t, *_ in ups[k]) > 1.25:
            bad.append(e)
    return _row("Who Killed Whom", None if not n else len(bad) <= .01 * n, f"{n - len(bad)} of {n} kills: both players' counts moved together",
                [f"{mmss(e['t'])} {nm(e['killer'])} → {nm(e['victim'])}" for e in bad])


def _dead(r: dict, frames: list[dict], nm) -> dict:
    """Every death shows a skull by that player's name, and nobody shoots while theirs is up."""
    on = defaultdict(list)
    for s in r["players"]:
        t0 = None; last = None
        for f in frames:
            d = bool(f["dead"].get(s))
            if d and t0 is None:
                t0 = f["t"]
            if not d and t0 is not None:
                on[s].append((t0, last)); t0 = None
            last = f["t"]
        if t0 is not None:
            on[s].append((t0, last))
    ks = [e for e in r["kills"] if e.get("victim")]
    none = [e for e in ks if not any(a - 1 <= e["t"] <= b + 1 for a, b in on[e["victim"]])]
    after = [e for e in ks if e.get("killer") and not e.get("team_kill") and e.get("weapon") not in (None, "Grenade")
             and any(a + 1 < e["t"] <= b for a, b in on[e["killer"]])]
    return _row("Deaths", None if not ks else len(none) <= max(1, .01 * len(ks)) and len(after) <= max(1, .01 * len(ks)),
                f"{len(ks) - len(none)} of {len(ks)} seen on the scoreboard rows, {len(after)} kills by a player already dead",
                [f"{mmss(e['t'])} {nm(e['victim'])}: no skull" for e in none] + [f"{mmss(e['t'])} {nm(e['killer'])} was already dead" for e in after])


def _where(r: dict, up: list[dict], pos: dict, nm) -> list[dict]:
    """Where players were: how much was placed, whether anyone moved faster than the game allows, whether they come back
    somewhere other than where they fell, and a test with a known answer: numbers the reader did read are hidden for up
    to 3 seconds, as if a teammate stood on them, and its guess is compared with where they really were."""
    out = []; slots = list(r["players"])
    alive = sum(1 for f in up for s in slots if not f["dead"].get(s))
    placed = sum(len(v) for v in pos.values())
    out.append(_row("Players Placed", None if not alive else placed >= .85 * alive, f"{_share(min(placed, alive), alive)} of the time they were alive"))
    # a step a little over a sprint can be two players' arrows running together; one well over it can't be anything real
    jumps, quick = [], []
    for s in slots:
        for a, b in zip(pos[s], pos[s][1:]):
            dt, d = b[0] - a[0], math.dist(a[1:3], b[1:3])
            if dt <= 1.01 and d > 16 + 34 * dt and not any(a[0] - .5 <= e["t"] <= b[0] + .5 for e in r["kills"] if e.get("victim") == s):
                (jumps if d > 24 + 60 * dt else quick).append((b[0], s))
    # (SnD puts everyone back at their spawn as a round starts: that isn't running)
    if r["mode"] == "SND":
        ends = [q[0] for ln in (r.get("score") or {}).values() for q in ln]
        first = min((f["t"] for f in up), default=0) + 40                # (nor is the game putting everyone in place before the first one)
        jumps, quick = ([j for j in J if j[0] > first and not any(0 <= j[0] - t <= 25 for t in ends)] for J in (jumps, quick))
    out.append(_row("Impossible Moves", None if not placed else len(jumps) <= 1 and len(jumps) + len(quick) <= max(5, placed / 1500),
                    f"{len(jumps)} in {placed:,} positions, {len(quick)} a little fast", [f"{mmss(t)} {nm(s)}" for t, s in jumps + quick]))
    # the numbers read on the minimap against where each player was put: the route check leaves strays out quietly, so a
    # reader that misreads a lot would still draw smooth paths. This counts what had to be left out
    spots = {s: {p[0]: p for p in pos[s]} for s in slots}; n = 0; away = []
    for f in up:
        for k, x, y in f.get("mm") or []:
            s = next((q for q in slots if int(q[1]) == k), None)
            if s and not f["dead"].get(s):
                n += 1; p = spots[s].get(f["t"])
                if not p or math.dist(p[1:3], (x, y)) > 26:
                    away.append(f"{mmss(f['t'])} {nm(s)}")
    out.append(_row("Numbers Read", None if n < 200 else len(away) <= .02 * n, f"{n - len(away):,} of {n:,} numbers are where that player was", sorted(set(away))))
    # after each respawn: not still where they died
    T = [f["t"] for f in up]; back = stuck = 0; at = []
    for s in slots:
        P = pos[s]
        ds = [e for e in r["kills"] if e.get("victim") == s and e.get("victim_at")]
        for e in ds:
            nxt = next((p for p in P if p[0] > e["t"] + 1.5), None)
            if not nxt or nxt[0] - e["t"] > 40:
                continue
            back += 1
            near = [p for p in P if nxt[0] <= p[0] <= nxt[0] + 1]
            if near and math.dist(near[0][1:3], e["victim_at"]) <= 14 and math.dist(near[-1][1:3], near[0][1:3]) <= 60 and len(near) >= 2:
                # (someone can spawn beside where they died: only counted when they then jump away from it)
                far = next((p for p in P if near[0][0] < p[0] <= near[0][0] + 4 and math.dist(p[1:3], near[0][1:3]) > 45 + 45 * (p[0] - near[0][0])), None)
                if far:
                    stuck += 1; at.append(f"{mmss(nxt[0])} {nm(s)}")
    out.append(_row("Respawns", None if not back else stuck <= .02 * back, f"{back - stuck} of {back} start away from where they died", at))
    # the known-answer test
    rnd = random.Random(7); num = {int(s[1]): s for s in slots}; U = [dict(f) for f in up]; truth = {}
    for s in slots:
        n = int(s[1]); i = 40 + rnd.randint(0, 60)
        while i < len(U) - 40:
            L = rnd.choice((2, 4, 6, 8, 12))
            if all(any(q[0] == n for q in U[j].get("mm") or []) and not U[j]["dead"].get(s) for j in range(i - 2, i + L + 2)):
                for j in range(i, i + L):
                    q = next(q for q in U[j]["mm"] if q[0] == n); truth[(s, U[j]["t"])] = (q[1], q[2])
                    U[j]["mm"] = [q for q in U[j]["mm"] if q[0] != n]
                i += L + rnd.randint(30, 70)
            else:
                i += 1
    if len(truth) >= 100:
        G = vod._positions(U, slots); have = {(s, p[0]): p for s in slots for p in G[s]}
        D = sorted((math.dist(have[k][1:3], v), k) for k, v in truth.items() if k in have)
        off = [k for d, k in D if d > 40]
        out.append(_row("Hidden Numbers", len(off) <= .02 * len(D), f"{_share(len(off), len(D))} of guesses land in the wrong place ({len(D):,} tried, half within {D[len(D) // 2][0]:.0f} pixels)" if D else "none",
                        sorted({f"{mmss(t)} {nm(s)}" for s, t in off})))
    return out


def _facing(r: dict, pos: dict) -> dict:
    """A player running somewhere mostly faces the way they run."""
    n = good = back = 0
    for s, F in (r.get("facing") or {}).items():
        P = [p for p in pos.get(s) or [] if p[3] == "n"]; i = 0
        for f in F:
            if len(f) > 2:
                continue
            while i < len(P) and P[i][0] < f[0] - .6:
                i += 1
            j = i
            while j < len(P) and P[j][0] < f[0] + .6:
                j += 1
            if j >= len(P) or not .8 <= P[j][0] - P[i][0] <= 1.6:
                continue
            v = math.dist(P[i][1:3], P[j][1:3]) / (P[j][0] - P[i][0])
            if v < 14:
                continue
            turn = abs((f[1] - math.degrees(math.atan2(P[j][2] - P[i][2], P[j][1] - P[i][1])) + 180) % 360 - 180)
            n += 1; good += turn <= 45; back += turn > 135
    return _row("Facing", None if n < 100 else good >= .85 * n and back <= .02 * n, f"{_share(good, n)} of runners face the way they run, {_share(back, n)} the opposite way")


def _weapons(r: dict, nm) -> dict:
    ks = [e for e in r["kills"] if e.get("killer") and e.get("victim") and not e.get("team_kill")]
    named = [e for e in ks if e.get("weapon")]
    if not named:
        return _row("Weapons", None, "not read (an older recording: read the video again for them)")
    same = n = 0; bad = []
    for e in named:
        if e.get("weapon_from") or e["weapon"] in ("Grenade", "Knife"):
            continue
        held = {g for a, b, g in (r.get("guns_seen") or {}).get(e["killer"]) or [] if a - .1 <= e["t"] - .25 <= b + .1}
        if len(held) == 1:
            n += 1; ok = e["weapon"] in held; same += ok
            if not ok:
                bad.append(f"{mmss(e['t'])} {nm(e['killer'])}: feed {e['weapon']}, holding {held.pop()}")
    return _row("Weapons", len(named) >= .85 * len(ks) and n - same <= max(1, .03 * n), f"{len(named)} of {len(ks)} kills, {same} of {n} the same as the gun on screen", bad)


def _hills(r: dict, frames: list[dict], pos: dict, nm) -> list[dict]:
    """Hardpoint: the hill's marker against the score, everyone scoring standing in one place, and new hills a minute apart."""
    sa, sb = (r["score"] or {}).get("sa") or [], (r["score"] or {}).get("sb") or []
    n = 0; bad = []
    for a, b, st in r.get("hill_states") or []:
        if b - a < 4:
            continue
        da, db = _at(sa, b) - _at(sa, a), _at(sb, b) - _at(sb, a); L = b - a
        wa, wb = {"A": (L, 0), "B": (0, L)}.get(st, (0, 0))
        n += 1
        if abs(da - wa) > 2 or abs(db - wb) > 2:
            bad.append(f"{mmss(a)}–{mmss(b)}")
    out = [_row("Hill Holder", None if n < 5 else len(bad) <= max(1, .08 * n), f"{n - len(bad)} of {n} stretches match the score", bad)]
    P = {s: {round(p[0], 2): p for p in pos[s]} for s in r["players"]}; ticks = []
    for s in r["players"]:
        for t, v0, v1 in _steps(r["lines"][s]["c4"]):
            p = next((P[s][q] for q in (round(t - .25 * i, 2) for i in range(5)) if q in P[s]), None)
            if v1 - v0 == 1 and p:
                ticks.append((t, p[1], p[2], s))
    ticks.sort(); far = []; m = 0
    med = lambda v: sorted(v)[len(v) // 2]  # noqa: E731
    av = [b["t"] for b in r["banners"] if b["event"].lower().startswith("hardpoint available")]
    # a point is off the hill when hardly anyone else scored near that spot in the same minute (their own neighbouring
    # seconds don't count: a wrong spot agrees with itself)
    first = av[0] if av else 0.0; by = defaultdict(list)
    for q in ticks:
        by[math.floor((q[0] - first) / 60)].append(q)
    for Q in by.values():
        for t, x, y, s in Q:
            others = [q for q in Q if q[3] != s or abs(q[0] - t) > 6]
            if len(others) >= 8:
                m += 1
                if sum(1 for q in others if math.dist((x, y), q[1:3]) <= 25) < 2:
                    far.append(f"{mmss(t)} {nm(s)}")
    out.append(_row("On The Hill", None if m < 60 else len(far) <= .15 * m, f"{_share(m - len(far), m)} of points scored by players standing where others scored", far))
    if len(av) >= 2:
        d = [t - av[0] - 60 * round((t - av[0]) / 60) for t in av]; off = [mmss(t) for t, x in zip(av, d) if abs(x - med(d)) > 8]
        out.append(_row("New Hills", not off, f"{len(av) - len(off)} of {len(av)} banners a minute apart", off))
    return out


def _snd(r: dict, nm) -> list[dict]:
    """Search and Destroy: the game's own First Blood and Last Alive banners against the kills, and plants against the count."""
    ends = sorted(t for ln in (r.get("score") or {}).values() for t, a, b in _steps(ln))
    if not ends:
        return []
    ks = [e for e in r["kills"] if e.get("killer") and e.get("victim")]
    span = list(zip([0.0] + ends, ends)); out = []
    fb = [b for b in r["banners"] if b["event"] == "First Blood" and b.get("player")]; n = 0; bad = []
    for a, b in span:
        w = next((x for x in fb if a < x["t"] <= b + 5), None); K = [e for e in ks if a < e["t"] <= b + .5]
        if w and K:
            n += 1
            if K[0]["killer"] != w["player"]:
                bad.append(f"{mmss(w['t'])} {nm(w['player'])}")
    out.append(_row("First Bloods", None if not n else len(bad) <= max(1, .1 * n), f"{n - len(bad)} of {n} match the game's banner", bad))
    n = 0; bad = []
    for x in (b for b in r["banners"] if b["event"] == "Last Alive" and b.get("player")):
        q = next(((a, b) for a, b in span if a < x["t"] <= b + 4), None)
        if q:
            n += 1; gone = {e["victim"] for e in r["kills"] if e.get("victim") and q[0] < e["t"] <= x["t"] + .3}
            if [s for s in r["players"] if s[0] == x["player"][0] and s not in gone] != [x["player"]]:
                bad.append(f"{mmss(x['t'])} {nm(x['player'])}")
    out.append(_row("Last Alive", None if not n else len(bad) <= max(1, .1 * n), f"{n - len(bad)} of {n} match the game's banner", bad))
    pl = Counter(b["player"] for b in r["banners"] if b["event"].startswith("Bomb Planted")); want = {s: (ln["c4"][-1][1] if ln["c4"] else 0) for s, ln in r["lines"].items()}
    bad = [f"{nm(s)} {pl.get(s, 0)} of {v}" for s, v in want.items() if pl.get(s, 0) != v]
    out.append(_row("Bomb Plants", not bad, f"{sum(pl.values())} timed, {sum(want.values())} on the scoreboard", bad))
    return out


def _hj(r: dict, nm) -> list[dict]:
    """Hijack: plants against the scoreboard, and everyone the game says picked the Spike up is seen carrying it."""
    H = r.get("hijack") or {}; ck = H.get("checks") or []; bad = [c for c in ck if not c["ok"]]
    out = [_row("Spike Plants", None if not ck else not bad, f"{len(ck) - len(bad)} of {len(ck)} dunk and throw-in counts match", [f"{c['player']} {c['stat'].replace('_', ' ')} {c['video']} (scoreboard {c['scoreboard']})" for c in bad])]
    B = [b for b in r["banners"] if b["event"] == "Has Data Spike" and b.get("player")]
    miss = [b for b in B if not any(c["player"] == b["player"] and c["t0"] - 1.5 <= b["t"] <= c["t1"] + 2.5 for c in r.get("carriers") or [])]
    out.append(_row("Spike Carriers", None if not B else len(miss) <= .03 * len(B), f"{len(B) - len(miss)} of {len(B)} pick-ups the game names", [f"{mmss(b['t'])} {nm(b['player'])}" for b in miss]))
    return out


def _video(r: dict, frames: list[dict]) -> dict:
    """The video read at a steady pace: a reading every quarter second, nothing dropped."""
    T = [f["t"] for f in frames]; gaps = [(a, b) for a, b in zip(T, T[1:]) if b - a > .6 or b <= a]
    uneven = any("f" in f for f in frames[:400])
    return _row("Video Time", None if len(T) < 2 else not gaps, f"{len(T):,} readings, {len(gaps)} gaps" + (", uneven frame rate (timed by the video's own clock)" if uneven else ""), [mmss(a) for a, _ in gaps])


def check(r: dict, frames: list[dict]) -> list[dict]:
    """Every check that applies to this map, in the order above. A check that breaks says so instead of stopping the read."""
    P = r.get("players") or {}
    nm = lambda s: P.get(s, "?") if s else "?"  # noqa: E731
    out: list[dict] = []

    def add(fn, *a):
        try:
            got = fn(*a); out.extend(got if isinstance(got, list) else [got])
        except Exception as ex:
            out.append(_row(fn.__name__.strip("_").title(), False, f"the check itself failed ({type(ex).__name__}: {ex})"))
    if not P or not frames:
        return out
    seen = Counter(s for f in frames for s in vod._read_kds(f))
    up = [f for f in frames if len(vod._read_kds(f)) >= vod._need(seen)]
    try:
        pos = vod._positions(up, list(P))
    except Exception:
        pos = {s: [] for s in P}
    add(_scoreboard, r, nm); add(_final_score, r); add(_pairs, r, nm); add(_dead, r, frames, nm)
    add(_where, r, up, pos, nm); add(_facing, r, pos); add(_weapons, r, nm)
    if r.get("mode") == "HP":
        add(_hills, r, frames, pos, nm)
    elif r.get("mode") == "SND":
        add(_snd, r, nm)
    elif r.get("mode") == "HJ":
        add(_hj, r, nm)
    add(_video, r, frames)
    return out


def summary(checks: list[dict] | None) -> tuple[int, int, list[dict]]:
    """(passed, how many had something to compare, the ones to look at)."""
    ran = [c for c in checks or [] if c.get("ok") is not None]
    return sum(1 for c in ran if c["ok"]), len(ran), [c for c in ran if not c["ok"]]
