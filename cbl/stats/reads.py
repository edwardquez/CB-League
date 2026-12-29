"""Reads: the takeaway of a chart in a sentence, and only when the numbers behind it hold up.

Each function returns a list of sentences (HTML: only <b>), empty when nothing in the sample stands out. "Stands out" is a
test, not a feeling: a player's rate is put against everyone else's, and it has to be further apart than chance gives when
the most extreme of seven players is picked out (STANDS, a two-proportion z of 2.7; about one false alarm in twenty charts).
What a player does from one half of their maps to the other also decides what's worth a sentence: K/D, headshots, opening
duels, main gun and pace carry over, so they get reads; deaths traded, teammates traded and fighting with backup don't (yet), so
they don't, however far apart they look. What sets one player apart is said on their own page (player_reads); a figure with
everyone in it gets a sentence about the figure.
"""
from __future__ import annotations

import math
import re
import statistics
from collections import Counter, defaultdict

from cbl.stats import callouts
from cbl.stats import film as F

STANDS = 2.7             # how far out the most extreme player has to be (a z score)
PAIR = 2.5               # the same for one player's own page (about ten things are tried on each)
OPEN_AT = 8.0            # SnD: where a player is this many seconds after the round goes live is where they open
OPEN_R = 45.0            # and positions this close together (minimap pixels) are the same spot
GUN = {"VEL 46": "VEL 46", "HAN 86": "HAN 86", "Sang 9MM": "Sang 9MM"}


def _pc(v) -> str:
    return f"{round(100 * v)}%"


def _b(t) -> str:
    return f"<b>{t}</b>"


def _z(a, n, b, m) -> float:
    """How far apart two rates are: a of n against b of m."""
    if n < 1 or m < 1:
        return 0.0
    p = (a + b) / (n + m)
    se = math.sqrt(p * (1 - p) * (1 / n + 1 / m))
    return (a / n - b / m) / se if se else 0.0


def _tail(k: int, n: int) -> float:
    """The chance of k or more of n on a coin."""
    return sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n


def _ranks(a: list, b: list) -> float:
    """How far apart two lists of times are (Mann-Whitney's z: no bell curve assumed; positive when a runs longer)."""
    n, m = len(a), len(b)
    if n < 5 or m < 5:
        return 0.0
    u = sum((x > y) + .5 * (x == y) for x in a for y in b)
    return (u - n * m / 2) / math.sqrt(n * m * (n + m + 1) / 12)


def outliers(C: dict, least: int = 20) -> tuple:
    """C: {player: (times it happened, out of)}. The players furthest above and below everyone else, each as (player, share,
    everyone else's share, their out-of) or None when nobody is."""
    A, N = sum(a for a, _ in C.values()), sum(n for _, n in C.values())
    zs = sorted((_z(a, n, A - a, N - n), p) for p, (a, n) in C.items() if n >= least and N - n >= least)
    row = lambda p: (p, C[p][0] / C[p][1], (A - C[p][0]) / (N - C[p][1]), C[p][1])  # noqa: E731
    return (row(zs[-1][1]) if zs and zs[-1][0] >= STANDS else None), (row(zs[0][1]) if zs and zs[0][0] <= -STANDS else None)


# ---------------------------------------------------------------- Tendencies
def first_fights(ms: list[dict]) -> list[str]:
    """SnD: what an opening duel is worth, over every round here."""
    n = w = 0
    for m in ms:
        for r in F.snd([m])["maps"].get(m["id"], []) if m["mode"] == "SND" else []:
            e = next((e for e in r["kills"] if e["k"] and e["v"] and e["kt"] != e["vt"]), None)
            if e and r["winner"]:
                n += 1; w += e["kt"] == r["winner"]
    return [f"First blood matters: the team that drew it won {_b(f'{w} of {n}')} rounds."] if n >= 10 and _tail(w, n) <= .05 else []


def main_gun(wp: dict) -> list[str]:
    """The gun most kills come from."""
    read = sum(v["read"] for v in wp.values()); by = Counter()
    for v in wp.values():
        by.update({g: v["by"].get(g, 0) for g in GUN})
    g, k = by.most_common(1)[0] if by else ("", 0)
    return [f"The {_b(g)} makes the most kills: {_b(_pc(k / read))} of them."] if read >= 40 and k else []


def rotation(worth: dict) -> list[str]:
    """What being on a new hill in numbers is worth. worth: F.numbers_on_hill()."""
    w, n = worth["more"]
    return [f"Numbers win hills: the team with more players there by {F.ROT_AFTER:.0f} seconds took {_b(f'{w} of {n}')}."] if n >= 20 and _tail(w, n) < .05 else []


def _paces(ms: list[dict]) -> dict:
    by = defaultdict(list)
    for m in ms:
        for p, v in F.pace([m]).items():
            by[p].append(v["pace"])
    return by


# ---------------------------------------------------------------- Maps/Modes
def hill_rotation(rl: list[dict]) -> list[str]:
    by = defaultdict(list)
    for r in rl:
        by[r["hill"]].append(r["secs"])
    zs = sorted((_ranks(v, [x for q, w in by.items() if q != h for x in w]), h) for h, v in by.items() if len(v) >= 6)
    if len(zs) < 2:
        return []
    md = statistics.median
    rest = lambda h: md([x for q, w in by.items() if q != h for x in w])  # noqa: E731
    out = []
    if zs[-1][0] >= STANDS:
        h = zs[-1][1]
        out.append(f"{_b(h)} is the long rotation: {_b(f'{md(by[h]):.1f}s')} typically, against {rest(h):.1f}s for the rest. Leave early for it.")
    if zs[0][0] <= -STANDS:
        h = zs[0][1]
        out.append(f"{_b(h)} is the short one: {_b(f'{md(by[h]):.1f}s')}.")
    return out


def sites(site: dict, lean: dict | None = None) -> list[str]:
    out = []
    a, b, n = site.get("A", 0), site.get("B", 0), site.get("n", 0)
    top, k = ("A", a) if a >= b else ("B", b)
    if a + b >= 8 and _tail(k, a + b) <= .05:
        out.append(f"The bomb goes to {_b(top)}: {_b(f'{k} of {a + b}')} plants.")
    if n >= 8:
        w = site.get("won", 0)
        if _tail(w, n) <= .05:
            out.append(f"Getting it down wins the round: {_b(f'{w} of {n}')} held.")
        elif _tail(n - w, n) <= .05:
            out.append(f"Plants don't hold here: only {_b(f'{w} of {n}')} won.")
    return out


def first_blood(fb: list[dict]) -> list[str]:
    n, w = len(fb), sum(bool(e["won"]) for e in fb)
    out = []
    if n >= 10 and _tail(w, n) <= .05:
        out.append(f"First blood decides it here: the team that drew it won {_b(f'{w} of {n}')} rounds.")
    sided = [e for e in fb if e.get("side")]
    k = sum(e["side"] == "attack" for e in sided); top = max(k, len(sided) - k)
    if len(sided) >= 10 and _tail(top, len(sided)) <= .05:
        out.append(f"{'Attackers' if k * 2 > len(sided) else 'Defenders'} draw it in {_b(f'{top} of {len(sided)}')}.")
    return out


def site_hits(hit: list[dict]) -> list[str]:
    e, l_ = [r for r in hit if r["hit"] <= 30], [r for r in hit if r["hit"] > 30]
    if len(e) < 8 or len(l_) < 8:
        return []
    a, b = sum(bool(r["won"]) for r in e), sum(bool(r["won"]) for r in l_)
    if abs(_z(a, len(e), b, len(l_))) < PAIR:
        return []
    fast = a / len(e) > b / len(l_)
    x, y = (f"{a} of {len(e)}", f"{b} of {len(l_)}") if fast else (f"{b} of {len(l_)}", f"{a} of {len(e)}")
    return [f"{'Fast hits pay' if fast else 'Patience pays'}: attackers won {_b(x)} when they got on a site {'inside' if fast else 'after'} 30 seconds, {y} {'after' if fast else 'inside'}."]


def carries(cs: dict) -> list[str]:
    if cs["n"] < 20:
        return []
    half = next((t for t, a in cs["all"] if a <= .5), None)
    return [f"Half of all carriers are dead within {_b(f'{half:.0f} seconds')} of picking it up."] if half else []


# ---------------------------------------------------------------- SnD: where each player opens a round
def _at(r: dict, t: float, w: float = 1.5):
    b = [(abs(s - t), p) for s, p in zip(r.get("ts") or [], r["pts"]) if abs(s - t) <= w]
    return min(b, key=lambda q: q[0])[1] if b else None


def openings(ms: list[dict], map_name: str, side: str, spots: list | None = None) -> list[dict]:
    """Where each player is OPEN_AT seconds into their rounds on this map, attacking or defending. [{player, team, n (rounds
    seen), k (rounds at their usual spot), at (its middle), name (its callout), won (rounds won of those k), rounds: [{x, y,
    path, round, id, usual, won, name}], other: [(callout, times)] (where they were in the rest)}], most settled first. Two
    rounds are at one spot within OPEN_R of each other, or at the same callout; the usual one is wherever most of them are."""
    if spots is None:
        spots = spots_of(ms, map_name)
    won = {(m["id"], r["n"]): r["winner"] for m in ms if m["mode"] == "SND" and m["map"] == map_name for r in F.rounds(m)}
    by = defaultdict(list)
    for m in ms:
        if m["mode"] != "SND" or m["map"] != map_name:
            continue
        for r in F.routes([m], map_name, None, side):
            q = bad = _at(r, OPEN_AT)
            if q and spots and callouts.nearest(spots, *q) is None:          # far from everything: a misread, so where they were just before it
                q = next((p for s, p in zip(reversed(r["ts"]), reversed(r["pts"])) if OPEN_AT - 2.5 <= s <= OPEN_AT + 1.5 and callouts.nearest(spots, *p)), q)
            if q and r["kind"]:
                path = [p for s, p in zip(r.get("ts") or [], r["pts"]) if s < OPEN_AT - .4 and (q == bad or p != bad)] + [q]      # how they got there, from their spawn
                by[r["player"]].append({"x": q[0], "y": q[1], "path": path, "round": r["round"], "id": m["id"], "label": m.get("label"), "team": r["team"],
                                        "won": won.get((m["id"], r["round"])) == r["team"], "name": callouts.nearest(spots, *q)})
    return _usual(by, spots)


def after_plant(ms: list[dict], map_name: str, side: str, site: str | None = None, spots: list | None = None) -> list[dict]:
    """Where each player plays once the bomb is down, a round at a time, in the shape openings() gives. side "hold": the
    planting team, at the spot they stayed at longest (or, when they never settled, where most of their time went); "retake":
    the other team, where they were when it went down, with their way in. site: only plants at this one."""
    if spots is None:
        spots = spots_of(ms, map_name)
    by = defaultdict(list)
    for r in F.retakes(ms, map_name):
        if r["side"] != side or site and r["site"] != site or not r["raw"]:
            continue
        if side == "retake":
            x, y = r["pts"][0][:2]
        elif r["holds"]:
            x, y, _ = max(r["holds"], key=lambda h: h[2])
        else:
            x, y = max(r["raw"], key=lambda a: sum(math.hypot(a[0] - b[0], a[1] - b[1]) <= F.HOLD_PX for b in r["raw"]))
        by[r["player"]].append({"x": x, "y": y, "path": [q[:2] for q in r["pts"]] if side == "retake" else [(x, y)], "round": r["round"], "id": r["id"], "label": r["label"], "team": r["team"],
                                "won": r["won"], "name": callouts.nearest(spots, x, y), "site": r["site"], "secs": sum(h[2] for h in r["holds"]), "died": bool(r["died_at"])})
    return _usual(by, spots)


# ---------------------------------------------------------------- the same for Hardpoint and Hijack, and for the way they go
def hill_plays(ms: list[dict], map_name: str, hill: str, spots: list | None = None) -> list[dict]:
    """Hardpoint: where each player plays while one hill is up, a life at a time, in the shape openings() gives: the spot they
    spent most of that life at (LIFE_LEAST seconds or more of it while the hill was up). On the hill itself is one spot."""
    here = [m for m in ms if m["map"] == map_name and m["mode"] == "HP"]
    if spots is None:
        spots = spots_of(ms, map_name)
    c = next((c for c in F.hill_map(here, map_name) if c["name"] == hill), None)
    by = defaultdict(list)
    for m, h in c["ups"] if c else []:
        on = lambda q: math.dist(q, c["spot"]) <= (c.get("r") or F.HILL_R)  # noqa: E731
        for p, L in F.lives(m).items():
            for a, b, _ in L:
                t0, t1 = max(a, h["t0"]), min(b, h["t1"])
                if t1 - t0 < LIFE_LEAST:
                    continue
                P = [q for q in m["pos"].get(p) or [] if t0 <= q[0] <= t1]
                P3 = [q for q in P if q[0] >= t0 + 3]
                if len(P3) < 5:
                    continue
                at = max(P3, key=lambda u: sum(math.dist(u[1:3], v[1:3]) <= 30 for v in P3))
                xy = (at[1], at[2])
                path = [q[1:3] for q in P if q[0] <= next(q_[0] for q_ in P3 if math.dist(q_[1:3], xy) <= 30)] + [xy]
                by[p].append({"x": xy[0], "y": xy[1], "path": path, "round": 0, "what": f"{hill}, {_mm(t0)}", "id": m["id"], "label": m.get("label"), "team": m["team"][p],
                              "won": h["winner"] == m["team"][p], "name": ON_HILL if on(xy) else callouts.nearest(spots, *xy)})
    return _usual(by, spots)


LIFE_LEAST = 8.0      # seconds: a stretch of a life shorter than this while a hill is up says nothing about where they play it
ON_HILL = "The Hill"


def spike_openings(ms: list[dict], map_name: str, goal: str, spots: list | None = None) -> list[dict]:
    """Hijack: where each player is OPEN_AT seconds after a fresh Spike comes up (the start of a half, after a score, a reset),
    while their team is heading for this station, in the shape openings() gives. won: their team scored that Spike."""
    if spots is None:
        spots = spots_of(ms, map_name)
    here = [m for m in ms if m["map"] == map_name and m["mode"] == "HJ" and m.get("hj")]
    by = defaultdict(list)
    for m in here:
        cs = [c for c in F.carries([m]) if c["scored"]]
        for s in F.spike_spawns([m]):
            if s["t"] + OPEN_AT >= s["next"]:
                continue
            made = next((c["team"] for c in cs if s["t"] <= c["t1"] <= s["next"] + 3), None)
            for p, t in m["team"].items():
                if F.goal_of(m, t, s["t"] + 1) != goal:
                    continue
                P = [q for q in m["pos"].get(p) or [] if s["t"] <= q[0] <= s["t"] + OPEN_AT + 1]
                q = min(P, key=lambda q: abs(q[0] - s["t"] - OPEN_AT), default=None)
                if q is None or abs(q[0] - s["t"] - OPEN_AT) > 1.5:
                    continue
                by[p].append({"x": q[1], "y": q[2], "path": [u[1:3] for u in P if u[0] <= q[0]], "round": 0, "what": f"Spike at {_mm(s['t'])}", "id": m["id"], "label": m.get("label"), "team": t,
                              "won": made == t, "name": callouts.nearest(spots, q[1], q[2])})
    return _usual(by, spots)


ROUTE_FOR = 25.0      # seconds into an SnD round: how much of the way a player goes is looked at
NEAR_IT = 2.0         # seconds of sprinting: a route passing this close to a callout goes past it


def route_habits(ms: list[dict], map_name: str, side: str, spots: list | None = None) -> list[dict]:
    """SnD: the way a player goes in most of their rounds on one side of a map, when the others mostly don't: past one callout, or
    past one and then another. [{player, via: (callouts), k, n, others: (k, n), z, won, rounds: as in openings(), usual: went
    that way}], one a player, the clearest. The callouts everyone starts at don't count."""
    here = [m for m in ms if m["mode"] == "SND" and m["map"] == map_name]
    if not here:
        return []
    if spots is None:
        spots = spots_of(ms, map_name)
    run = sorted(F.run_speed(m) for m in here)[len(here) // 2]
    won = {(m["id"], r["n"]): r["winner"] for m in here for r in F.rounds(m)}
    at = {s[0]: s[-2:] for s in spots}
    S = defaultdict(list)
    for r in F.routes(here, map_name, None, side):
        if not r.get("ts") or not r["kind"]:
            continue
        seq = []
        for s, q in zip(r["ts"], r["pts"]):
            if s <= ROUTE_FOR:
                d, n = min((math.dist(xy, q), n) for n, xy in at.items())
                if d <= NEAR_IT * run and (not seq or seq[-1] != n):
                    seq.append(n)
        S[r["player"]].append((r, seq))
    tot = sum(len(v) for v in S.values())
    first = Counter(q[0] for v in S.values() for _, q in v if q)
    mid = {n for n in at if first[n] < .25 * tot and not re.fullmatch(r"P\d", n)}          # (a hill with no name of its own is no landmark here)
    def went(seq, via):
        return via[0] in seq if len(via) == 1 else any(x == via[0] and via[1] in seq[i + 1:] for i, x in enumerate(seq))
    out = []
    for p, v in S.items():
        n, best = len(v), None
        rest = [q for w, L in S.items() if w != p for _, q in L]
        if n < 4 or len(rest) < 8:
            continue
        ways = {(a,) for _, q in v for a in q if a in mid}
        ways |= {(a, b) for _, q in v for i, a in enumerate(q) for b in q[i + 1:] if a != b and a in mid and b in mid and math.dist(at[a], at[b]) > 2.5 * run}
        for via in sorted(ways):          # (sorted: of two equal ways, the same one every time)
            k, o = sum(went(q, via) for _, q in v), sum(went(q, via) for q in rest)
            if k >= 4 and k >= .6 * n:
                z = _z(k, n, o, len(rest))
                sure = z + .5 * k + .3 * (len(via) - 1)          # (more of their rounds first, then how unlike the others it is)
                if z >= 1.9 and (best is None or sure > best[4]):
                    best = (z, via, k, o, sure)
        if best:
            z, via, k, o, _ = best
            rounds = [{"x": r["pts"][-1][0], "y": r["pts"][-1][1], "path": [q[:2] for s, q in zip(r["ts"], r["pts"]) if s <= ROUTE_FOR], "round": r["round"], "id": r["id"], "label": r["label"],
                       "team": r["team"], "won": won.get((r["id"], r["round"])) == r["team"], "name": callouts.nearest(spots, *r["pts"][-1][:2]), "usual": went(q, via)} for r, q in v]
            out.append({"player": p, "via": tuple(callouts.said(x) for x in via), "k": k, "n": n, "others": (o, len(rest)), "z": z, "won": sum(q["won"] for q in rounds if q["usual"]), "rounds": rounds, "at": [at[x] for x in via]})
    return sorted(out, key=lambda q: -q["z"])


def habits(who: str, ms: list[dict], allms: list[dict] | None = None) -> list[dict]:
    """What a player keeps doing on the map, the surest first: where they open SnD rounds and which way they go, where they play
    each Hardpoint hill from, and where they are when a fresh Spike comes up in Hijack. Only habits: settled(), or for a way,
    route_habits(). Each {text, sub, kind ("spot" or "way"), title, map, mode, side (attack / defense, the hill, or the station),
    at: the entry behind it}."""
    out = []
    every = allms or ms
    for mp, mo in sorted({(m["map"], m["mode"]) for m in ms if who in m["team"]}):
        sp = spots_of(every, mp)
        here = [m for m in ms if m["map"] == mp and m["mode"] == mo]
        if mo == "SND":
            groups = [(sd, openings(here, mp, sd, sp)) for sd in ("attack", "defense")]
        elif mo == "HP":
            groups = [(c["name"], hill_plays(here, mp, c["name"], sp)) for c in F.hill_map(here, mp)]
        else:
            groups = [(g, spike_openings(here, mp, g, sp)) for g in ("Alpha", "Bravo")]
        for sd, op in groups:
            o = next((o for o in op if o["player"] == who), None)
            if o and settled(o) and o["name"]:
                rest, went = o["n"] - o["k"], ", ".join(f"{a} {n_}" if n_ > 1 else a for a, n_ in o["other"][:3])
                nm = "the hill" if o["name"] == ON_HILL else "the hill's edge" if o["name"] == sd else o["name"]
                if mo == "SND":
                    text = f"{'Attacking' if sd == 'attack' else 'Defending'} on {mp} SnD, opens around {_b(nm)} in {_b(_of(o))} rounds."
                    sub, ti = f"Won {o['won']} of those {o['k']}.", f"{mp} SnD, {'attacking' if sd == 'attack' else 'defending'}"
                elif mo == "HP":
                    text = f"While {sd} is up on {mp} Hardpoint, plays {'on' if nm == 'the hill' else 'around'} {_b(nm)}: {_b(_of(o))} lives."
                    sub, ti = f"Their team won the hill on {o['won']} of those {o['k']}.", f"{mp} Hardpoint, {sd}"
                else:
                    text = f"Going for the {sd} station on {mp} Hijack, opens around {_b(nm)} on {_b(_of(o))} fresh Spikes."
                    sub, ti = f"{OPEN_AT:.0f} seconds after it comes up. Their team scored {o['won']} of those {o['k']}.", f"{mp} Hijack, going for {sd}"
                out.append((o["k"] / o["n"] + .06 * min(o["k"], 8) + (.12 if mo == "SND" else 0) - (.25 if nm == "the hill" else 0),
                            {"text": text, "sub": sub + (f" {'The other' if rest == 1 else f'The other {rest}'}: {went}." if rest and went else ""), "kind": "spot", "title": ti, "map": mp, "mode": mo, "side": sd, "at": o}))
        if mo == "SND":
            for sd in ("attack", "defense"):
                w = next((w for w in route_habits(here, mp, sd, sp) if w["player"] == who), None)
                if w:
                    way = f"goes past {_b(w['via'][0])}" + (f" to {_b(w['via'][1])}" if len(w["via"]) > 1 else "")
                    out.append((w["k"] / w["n"] + .06 * min(w["k"], 8) + .1 + .05 * w["z"],
                                {"text": f"{'Attacking' if sd == 'attack' else 'Defending'} on {mp} SnD, {way} in {_b(_of(w))} rounds.",
                                 "sub": f"Everyone else on that side: {w['others'][0]} of {w['others'][1]}. Won {w['won']} of those {w['k']}.", "kind": "way", "title": f"{mp} SnD, {'attacking' if sd == 'attack' else 'defending'}",
                                 "map": mp, "mode": mo, "side": sd, "at": w}))
    return [q for _, q in sorted(out, key=lambda q: -q[0])]


def regroup(op: list[dict], spots: list) -> list[dict]:
    """openings() or after_plant() entries worked out again from the rounds left in them."""
    return _usual({o["player"]: o["rounds"] for o in op if o["rounds"]}, spots)


def _usual(by: dict, spots: list) -> list[dict]:
    """Each player's usual spot out of the one they were at each round (see openings)."""
    out = []
    for p, L in by.items():
        near = [[j for j, b in enumerate(L) if math.hypot(a["x"] - b["x"], a["y"] - b["y"]) <= OPEN_R or (a["name"] and a["name"] == b["name"])] for a in L]
        i = max(range(len(L)), key=lambda i: (len(near[i]), -sum(math.hypot(L[i]["x"] - L[j]["x"], L[i]["y"] - L[j]["y"]) for j in near[i])))
        us = set(near[i])
        at = (sum(L[j]["x"] for j in us) / len(us), sum(L[j]["y"] for j in us) / len(us))
        top = next(iter(Counter(L[j]["name"] for j in us if L[j]["name"]).most_common(1)), None)      # called what most of its rounds are, else what its middle is
        for j, q in enumerate(L):
            q["usual"] = j in us
        out.append({"player": p, "team": L[-1]["team"], "n": len(L), "k": len(us), "at": at, "name": top[0] if top and top[1] * 2 >= len(us) else callouts.nearest(spots, *at), "rounds": L,
                    "r": max(OPEN_R, max(math.hypot(L[j]["x"] - at[0], L[j]["y"] - at[1]) for j in us) + 9),
                    "won": sum(L[j]["won"] for j in us), "other": Counter(q["name"] or "elsewhere" for q in L if not q["usual"]).most_common()})
    return sorted(out, key=lambda o: (-(o["k"] / o["n"]) if o["n"] >= 4 else 1, -o["n"], o["player"]))


def spots_of(ms: list[dict], map_name: str) -> list:
    """The map's callouts, placed by whatever hills and sites these maps have when the map needs it."""
    return callouts.on(map_name, F.hill_map([m for m in ms if m["map"] == map_name and m["mode"] == "HP"], map_name),
                       F.site_spots([m for m in ms if m["map"] == map_name and m["mode"] == "SND"], map_name))


def settled(o: dict, least: int = 4) -> bool:
    """Is it a habit: four rounds or more at the same spot, and at least six in ten."""
    return o["k"] >= least and o["k"] >= .6 * o["n"]


def _of(o: dict) -> str:
    return f"all {o['n']}" if o["k"] == o["n"] else f"{o['k']} of {o['n']}"


def openings_said(op: list[dict], side: str) -> list[str]:
    """"Defending, Vera opens around Broken in all 6 rounds, and Sal around Plat in 4 of 5." for the entries given."""
    if not op:
        return []
    a = [f"{_b(o['player'])} {'opens ' if i == 0 else ''}around {_b(o['name'])} in {_b(_of(o))}{' rounds' if i == 0 else ''}" for i, o in enumerate(op)]
    return [f"{'Attacking' if side == 'attack' else 'Defending'}, " + (a[0] if len(a) == 1 else ", ".join(a[:-1]) + (", and " if len(a) > 2 else " and ") + a[-1]) + "."]


# ---------------------------------------------------------------- one game
def _led(L: dict, t: float) -> int:
    at = lambda ln: next((v for s, v in reversed(ln or []) if s <= t), 0)  # noqa: E731
    return at(L.get("A")) - at(L.get("B"))


def score(m: dict, names: dict) -> list[str]:
    """The shape of one map's score: a comeback, a lead that never went, or one that kept changing hands."""
    if not m.get("winner") or m["mode"] == "SND":
        return []
    L, ld = F.score_lines(m), F.leads(m)
    w = m["winner"]; l_ = "B" if w == "A" else "A"
    ts = sorted({t for ln in L.values() for t, _ in ln})
    sg = 1 if w == "A" else -1
    big = 40 if m["mode"] == "HP" else 60
    W, X = _b(names[w]), names[l_]
    if ld["comeback"] >= big:
        t = min(ts, key=lambda t: sg * _led(L, t))
        last = max((t_ for t_ in ts if sg * _led(L, t_) <= 0), default=t)
        down = f"{ld['comeback']} down"
        return [f"{W} were {_b(down)} at {_mm(t)} and went in front for good at {_mm(next((q for q in ts if q > last), last))}."]
    if ld["changes"] >= 4:
        return [f"The lead changed hands {_b(ld['changes'])} times before {W} kept it."]
    top = max(ts, key=lambda t: sg * _led(L, t))
    if ld["changes"] == 0 and sg * _led(L, top) >= big:
        return [f"{W} led all the way, by as many as {_b(sg * _led(L, top))} at {_mm(top)}."]
    return []


def _mm(t: float) -> str:
    return f"{int(t) // 60}:{int(t) % 60:02d}"


def swing(m: dict, names: dict) -> list[str]:
    """The minute and a half of a map where the kills went most one way."""
    ks = [e for e in m["kills"] if e.get("kt") in ("A", "B")]
    best = None
    for i, a in enumerate(ks):
        d = {"A": 0, "B": 0}
        for e in ks[i:]:
            if e["t"] - a["t"] > 90:
                break
            d[e["kt"]] += 1
            g = d["A"] - d["B"]
            if best is None or abs(g) > abs(best[0]):
                best = (g, a["t"], e["t"], dict(d))
    if not best or abs(best[0]) < 9:
        return []
    g, t0, t1, d = best; w = "A" if g > 0 else "B"
    return [f"The swing: {_b(names[w])} out-killed {names['B' if w == 'A' else 'A']} {_b(f'{max(d.values())}–{min(d.values())}')} between {_mm(t0)} and {_mm(t1)}."]


# ---------------------------------------------------------------- one player
def player_reads(who: str, ms: list[dict], allms: list[dict] | None = None, most: int = 5) -> list[dict]:
    """What sets one player apart, the surest first: their fights, opening duels, headshots, range, gun and pace against
    everyone else's, their best and worst mode, and the opponent who has their number.

    Each is {text (the sentence), sub (the count behind it), kind, title, and what shows it}:
      kind "bars":  rows [(player, value, text, tip)], everyone's, best first; fmt says how a value is written
      kind "pace":  the same rows, where 1.00 is the map's average
      kind "modes": rows [(mode, kills, deaths)], this player's own
      kind "duel":  other, rows [(map, mode, their kills, the other's)]"""
    fg = F.fights(ms); P = fg["players"]
    if who not in P:
        return []
    v, out = P[who], []
    n0 = lambda x: f"{x:,.0f}"  # noqa: E731

    def add(z, text, sub, kind, title, **k):
        out.append((z, {"text": text, "sub": sub, "kind": kind, "title": title, **k}))

    def vs(a, n, rows, least, good, bad, title, sub, val=lambda x, y: x / y, fmt=_pc, tip="{0} of {1}"):
        A, N = sum(x for x, _ in rows.values()) - a, sum(y for _, y in rows.values()) - n
        if n < least or N < least:
            return
        z = _z(a, n, A, N)
        if abs(z) >= PAIR and (good if z > 0 else bad):
            R_ = sorted(((p, val(x, y), fmt(val(x, y)), tip.format(n0(x), n0(y), n0(y - x))) for p, (x, y) in rows.items() if y >= max(5, least / 4) or p == who), key=lambda q: -q[1])
            add(abs(z), (good if z > 0 else bad)(a / n, A / N), sub, "bars", title, rows=R_)
    r = lambda s: f"{s / max(1 - s, 1e-6):.2f}"  # noqa: E731
    maps_ = f"{int(v.get('maps', 0))} map{'' if v.get('maps') == 1 else 's'}"
    vs(v.get("k_off", 0), v.get("k_off", 0) + v.get("d_off", 0), {p: (q.get("k_off", 0), q.get("k_off", 0) + q.get("d_off", 0)) for p, q in P.items()}, 60,
       lambda s, o: f"Wins their fights: a {_b(r(s))} K/D, against {r(o)} for everyone else.",
       lambda s, o: f"Loses more fights than they win: a {_b(r(s))} K/D, against {r(o)} for everyone else.",
       "K/D, everyone", f"{n0(v.get('k_off', 0))} kills, {n0(v.get('d_off', 0))} deaths in {maps_}.",
       val=lambda x, y: x / max(y - x, 1), fmt=lambda q: f"{q:.2f}", tip="{0} kills, {2} deaths")
    n_ = v.get("open_k", 0) + v.get("open_d", 0)
    vs(v.get("open_k", 0), n_, {p: (q.get("open_k", 0), q.get("open_k", 0) + q.get("open_d", 0)) for p, q in P.items()}, 20,
       lambda s, o: f"Strong in the first fight: {_b(_pc(s))} of {n_:.0f} opening duels won, against {_pc(o)} for everyone else.",
       lambda s, o: f"The first fight is where to get them: {_b(_pc(s))} of {n_:.0f} opening duels won, against {_pc(o)} for everyone else.",
       "Opening duels won, everyone", f"Won {n0(v.get('open_k', 0))}, lost {n0(v.get('open_d', 0))}.", tip="Won {0} of {1}")
    rng = {p: sum(q.get(k, 0) for k in ("close", "mid", "long")) for p, q in P.items()}
    vs(v.get("long", 0), rng[who], {p: (q.get("long", 0), rng[p]) for p, q in P.items()}, 30,
       lambda s, o: f"Picks fights from range: {_b(_pc(s))} of their kills are long, against {_pc(o)} for everyone else.", None,
       "Kills from long range, everyone", f"{n0(v.get('long', 0))} of {n0(rng[who])} kills.", tip="{0} of {1} kills")
    vs(v.get("close", 0), rng[who], {p: (q.get("close", 0), rng[p]) for p, q in P.items()}, 30,
       lambda s, o: f"Gets in close: {_b(_pc(s))} of their kills, against {_pc(o)} for everyone else.", None,
       "Kills up close, everyone", f"{n0(v.get('close', 0))} of {n0(rng[who])} kills.", tip="{0} of {1} kills")
    wp = {p: q for p, q in F.weapons(ms).items() if q["read"]}
    if who in wp:
        me = wp[who]
        vs(me["hs"], me["read"], {p: (q["hs"], q["read"]) for p, q in wp.items()}, 30,
           lambda s, o: f"Hits heads: {_b(_pc(s))} of their kills, against {_pc(o)} for everyone else.", lambda s, o: f"Few headshots: {_b(_pc(s))} of their kills, against {_pc(o)} for everyone else.",
           "Kills by headshot, everyone", f"{n0(me['hs'])} of {n0(me['read'])} kills.", tip="{0} of {1} kills")
        g, k = max(((g, me["by"].get(g, 0)) for g in GUN), key=lambda q: q[1])
        if k / me["read"] >= .6:
            vs(k, me["read"], {p: (q["by"].get(g, 0), q["read"]) for p, q in wp.items()}, 30,
               lambda s, o: f"A {GUN[g]} player: {_b(_pc(s))} of their kills, against {_pc(o)} for everyone else.", None,
               f"Kills with the {GUN[g]}, everyone", f"{n0(k)} of {n0(me['read'])} kills.", tip="{0} of {1} kills")
    hp = [m for m in ms if m["mode"] == "HP"]
    ro = defaultdict(lambda: [0, 0]); du = defaultdict(lambda: [0, 0])
    for q in F.rotation_states(hp):
        ro[q["player"]][1] += 1; ro[q["player"]][0] += q["state"] in ("there", "ontime")
    for q in F.reset_duels(hp):
        for p, won in ((q["kill"]["k"], 1), (q["kill"]["v"], 0)):
            du[p][1] += 1; du[p][0] += won
    vs(*ro[who], {p: tuple(x) for p, x in ro.items()}, 12,
       lambda s, o: f"On time to new hills: there within {F.ROT_AFTER:.0f} seconds for {_b(_pc(s))} of them, against {_pc(o)} for everyone else.",
       lambda s, o: f"Rarely at a new hill early: there within {F.ROT_AFTER:.0f} seconds for {_b(_pc(s))} of them, against {_pc(o)} for everyone else.",
       "New hills made on time, everyone", f"{ro[who][0]} of {ro[who][1]} new hills.", tip="{0} of {1} new hills")
    vs(*du[who], {p: tuple(x) for p, x in du.items()}, 15,
       lambda s, o: f"Wins the fight for a new hill: {_b(_pc(s))} of {du[who][1]} duels, against {_pc(o)} for everyone else.",
       lambda s, o: f"Loses the fight for a new hill: {_b(_pc(s))} of {du[who][1]} duels won, against {_pc(o)} for everyone else.",
       "New hill duels won, everyone", f"Won {du[who][0]}, lost {du[who][1] - du[who][0]}.", tip="Won {0} of {1}")
    pc_ = _paces(ms); a, b = pc_.get(who) or [], [x for q, w in pc_.items() if q != who for x in w]
    z = _ranks(a, b) if len(a) >= 5 else 0
    if abs(z) >= PAIR:
        d = sum(a) / len(a) - 1
        far = sum((x > 1) if d > 0 else (x < 1) for x in a)
        add(abs(z), f"{'Never stops' if d > 0 else 'Plays it slow'}: covers {_b(f'{100 * abs(d):.0f}%')} {'more' if d > 0 else 'less'} ground than the map's average, map after map.",
            f"{'Over' if d > 0 else 'Under'} the average on {far} of {len(a)} maps.", "pace", "Pace, everyone",
            rows=sorted(((p, sum(w) / len(w), f"{sum(w) / len(w):.2f}", f"{len(w)} map{'' if len(w) == 1 else 's'}; 1.00 is the map's average") for p, w in pc_.items() if w), key=lambda q: -q[1]))
    # by mode
    md, seen = {}, []
    for mo in ("HP", "SND", "HJ"):
        q = F.fights([m for m in ms if m["mode"] == mo])["players"].get(who)
        if q and q.get("k_off", 0) + q.get("d_off", 0):
            seen.append((mo, q.get("k_off", 0), q.get("d_off", 0)))
            if q.get("k_off", 0) + q.get("d_off", 0) >= 40:
                md[mo] = (q.get("k_off", 0), q.get("d_off", 0))
    if len(md) >= 2:
        hi, lo = max(md, key=lambda k: md[k][0] / max(md[k][1], 1)), min(md, key=lambda k: md[k][0] / max(md[k][1], 1))
        z = _z(md[hi][0], sum(md[hi]), md[lo][0], sum(md[lo]))
        nm = {"HP": "Hardpoint", "SND": "SnD", "HJ": "Hijack"}
        if z >= PAIR:
            add(z, f"Better in {nm[hi]} than {nm[lo]}: a {_b(f'{md[hi][0] / max(md[hi][1], 1):.2f}')} K/D against {md[lo][0] / max(md[lo][1], 1):.2f}.",
                f"{n0(md[hi][0])}–{n0(md[hi][1])} in {nm[hi]}, {n0(md[lo][0])}–{n0(md[lo][1])} in {nm[lo]}.", "modes", "K/D by mode", rows=seen)
    # who beats them more than the rest do, and who they beat
    H = fg["h2h"]; mine = {p: (H.get(who, {}).get(p, 0), H.get(p, {}).get(who, 0)) for p in P if p != who}
    W_, L_ = sum(a for a, _ in mine.values()), sum(b for _, b in mine.values())
    zs = sorted((_z(a, a + b, W_ - a, W_ + L_ - a - b), p) for p, (a, b) in mine.items() if a + b >= 20)
    even = lambda p: _tail(max(mine[p]), sum(mine[p])) > .01                  # the record between the two has to be one-sided itself  # noqa: E731

    def duel(z, p, text):
        rows = []
        for mo, mp in sorted({(m["mode"], m["map"]) for m in ms if who in m["team"] and p in m["team"]}):
            h = F.fights([m for m in ms if m["mode"] == mo and m["map"] == mp])["h2h"]
            a, b = h.get(who, {}).get(p, 0), h.get(p, {}).get(who, 0)
            if a + b:
                rows.append((mp, mo, a, b))
        up = sum(a > b if mine[p][0] > mine[p][1] else a < b for *_, a, b in rows)
        add(z, text, f"{'Ahead of' if mine[p][0] > mine[p][1] else 'Behind'} {p} on {up} of {len(rows)} map{'' if len(rows) == 1 else 's'}.", "duel", f"{who} against {p}, map by map",
            other=p, rows=sorted(rows, key=lambda q: -(q[2] + q[3])))
    if zs and zs[0][0] <= -PAIR and mine[zs[0][1]][0] < mine[zs[0][1]][1] and not even(zs[0][1]):
        p = zs[0][1]; duel(-zs[0][0], p, f"{_b(p)} has their number: {_b(f'{mine[p][0]}–{mine[p][1]}')} between the two.")
    elif zs and zs[-1][0] >= PAIR and mine[zs[-1][1]][0] > mine[zs[-1][1]][1] and not even(zs[-1][1]):
        p = zs[-1][1]; duel(zs[-1][0], p, f"Owns {_b(p)}: {_b(f'{mine[p][0]}–{mine[p][1]}')} between the two.")
    out.sort(key=lambda q: -q[0])
    return [t for _, t in out[:most]]          # (what they keep doing on the maps: habits())


def player(who: str, ms: list[dict], allms: list[dict] | None = None, most: int = 5) -> list[str]:
    """player_reads(), just the sentences."""
    return [q["text"] for q in player_reads(who, ms, allms, most)]


# ---------------------------------------------------------------- from the saved scoreboard (every season, with a VOD or not)
MODE = {"HP": "Hardpoint", "SND": "SnD", "OVL": "Overload", "HJ": "Hijack"}


def board(who: str, pm, mvps: dict | None = None, most: int = 6) -> list[dict]:
    """What stands out in a player's scoreboard numbers, for a season with or without film: their best mode and map, their
    fights, opening duels and hill time against everyone else's, and what they're worth. pm: the engine's rows, one a player a
    map; mvps: {series: (player, MAR)}. The same entries as player_reads(), with one more kind:
      kind "maps": rows [(map, mode, kills, deaths, won, played)], best K/D first; at: the one the sentence is about."""
    me = pm[pm["player"] == who]
    if me.empty:
        return []
    n0 = lambda x: f"{x:,.0f}"  # noqa: E731
    kd = lambda k, d: k / max(d, 1)  # noqa: E731
    out = []

    def add(text, sub, kind, title, **k):
        out.append({"text": text, "sub": sub, "kind": kind, "title": title, **k})
    # by mode
    g = me.groupby("mode")[["kills", "deaths"]].sum()
    md = {m: (float(r.kills), float(r.deaths)) for m, r in g.iterrows() if r.kills + r.deaths}
    big = {m: v for m, v in md.items() if sum(v) >= 40}
    if len(big) >= 2:
        hi, lo = max(big, key=lambda m: kd(*big[m])), min(big, key=lambda m: kd(*big[m]))
        if _z(big[hi][0], sum(big[hi]), big[lo][0], sum(big[lo])) >= PAIR:
            add(f"Better in {MODE[hi]} than {MODE[lo]}: a {_b(f'{kd(*big[hi]):.2f}')} K/D against {kd(*big[lo]):.2f}.",
                f"{n0(big[hi][0])} kills, {n0(big[hi][1])} deaths in {MODE[hi]}; {n0(big[lo][0])} and {n0(big[lo][1])} in {MODE[lo]}.", "modes", "K/D by mode", rows=[(m, *v) for m, v in md.items()])
    # by map: the one they never lose, or else their best K/D; and the one they haven't won
    rows = sorted(((mp, mo, float(q.kills.sum()), float(q.deaths.sum()), int((q.result == "W").sum()), len(q)) for (mp, mo), q in me.groupby(["map", "mode"]) if len(q) >= 2),
                  key=lambda r: (-kd(r[2], r[3]), -r[5]))
    often = [r for r in rows if r[5] >= 3]
    never = sorted((r for r in often if r[4] == r[5]), key=lambda r: (-r[5], -kd(r[2], r[3])))
    if never or often:
        r = never[0] if never else often[0]
        top = kd(r[2], r[3]) >= kd(rows[0][2], rows[0][3])
        add(f"Never lost {_b(r[0])} {MODE[r[1]]}: {_b(f'{r[4]} of {r[5]}')}, with a {_b(f'{kd(r[2], r[3]):.2f}')} K/D." if never else
            f"Best on {_b(r[0])} {MODE[r[1]]}: a {_b(f'{kd(r[2], r[3]):.2f}')} K/D there, and {_b(f'{r[4]} of {r[5]}')} won.",
            ("Their best K/D on any map played more than once." if top else f"{n0(r[2])} kills, {n0(r[3])} deaths there."), "maps", "K/D by map", rows=rows, at=(r[0], r[1]))
    lost = sorted((r for r in often if r[4] == 0), key=lambda r: (-r[5], kd(r[2], r[3])))
    if lost:
        r = lost[0]
        lost = {"text": f"Still looking for a win on {_b(r[0])} {MODE[r[1]]}: {_b(f'0 of {r[5]}')}, with a {kd(r[2], r[3]):.2f} K/D.", "sub": f"{n0(r[2])} kills, {n0(r[3])} deaths there.",
                "kind": "maps", "title": "K/D by map", "rows": rows, "at": (r[0], r[1])}

    # against everyone else
    def vs(num, den, least, good, bad, title, sub, val=lambda x, y: x / y, fmt=_pc, tip="{0} of {1}"):
        T = {p: (float(q[num].sum()), float(q[num].sum() + q[den].sum())) for p, q in pm.groupby("player")}
        a, n = T[who]; A, N = sum(x for x, _ in T.values()) - a, sum(y for _, y in T.values()) - n
        if n < least or N < least:
            return
        z = _z(a, n, A, N)
        if abs(z) >= PAIR:
            R_ = sorted(((p, val(x, y), fmt(val(x, y)), tip.format(n0(x), n0(y), n0(y - x))) for p, (x, y) in T.items() if y >= max(5, least / 4) or p == who), key=lambda q: -q[1])
            add((good if z > 0 else bad)(a / n, A / N), sub(a, n - a), "bars", title, rows=R_)
    r2 = lambda s: f"{s / max(1 - s, 1e-6):.2f}"  # noqa: E731
    vs("kills", "deaths", 60, lambda s, o: f"Wins their fights: a {_b(r2(s))} K/D, against {r2(o)} for everyone else.",
       lambda s, o: f"Loses more fights than they win: a {_b(r2(s))} K/D, against {r2(o)} for everyone else.",
       "K/D, everyone", lambda a, b: f"{n0(a)} kills, {n0(b)} deaths in {len(me)} map{'' if len(me) == 1 else 's'}.",
       val=lambda x, y: x / max(y - x, 1), fmt=lambda q: f"{q:.2f}", tip="{0} kills, {2} deaths")
    vs("first_bloods", "first_deaths", 20, lambda s, o: f"Strong in the first fight of an SnD round: {_b(_pc(s))} of their opening duels won, against {_pc(o)} for everyone else.",
       lambda s, o: f"The first fight of an SnD round is where to get them: {_b(_pc(s))} of their opening duels won, against {_pc(o)} for everyone else.",
       "Opening duels won in SnD, everyone", lambda a, b: f"{n0(a)} first bloods, {n0(b)} first deaths.", tip="{0} first bloods, {2} first deaths")
    hp = pm[(pm["mode"] == "HP") & pm["hill_time"].notna()]
    H = {p: [float(x) for x in q.hill_time] for p, q in hp.groupby("player")}
    a, b = H.get(who) or [], [x for p, v in H.items() if p != who for x in v]
    z = _ranks(a, b) if len(a) >= 5 else 0
    if abs(z) >= PAIR:
        clock = lambda s: f"{int(round(s)) // 60}:{int(round(s)) % 60:02d}"  # noqa: E731
        mean = lambda v: sum(v) / len(v)  # noqa: E731
        add(f"{'Lives on the hill' if z > 0 else 'Leaves the hill to the others'}: {_b(clock(mean(a)))} of hill time a map, against {clock(mean(b))} for everyone else.",
            f"From {len(a)} Hardpoint maps.", "bars", "Hill time a map, everyone",
            rows=sorted(((p, mean(v), clock(mean(v)), f"{len(v)} Hardpoint map{'' if len(v) == 1 else 's'}") for p, v in H.items() if len(v) >= 3 or p == who), key=lambda q: -q[1]))
    # what they're worth
    mar = pm.groupby("player").mar.sum().sort_values(ascending=False)
    if len(mar) >= 3 and mar[who] > 0:
        i = list(mar.index).index(who)
        won = sum(1 for v in (mvps or {}).values() if v[0] == who); ns = me.series_id.nunique()
        sg = lambda v: f"{v:+.2f}".replace("-", "\u2212")  # noqa: E731
        if i < 3:
            t = (f"Best MAR in the league: {_b(sg(mar[who]))}, with {mar.index[1]} next at {sg(mar.iloc[1])}." if i == 0 else
                 f"{('', 'Second', 'Third')[i]} in the league in MAR: {_b(sg(mar[who]))}, behind {mar.index[0]}'s {sg(mar.iloc[0])}.")
            add(t, f"{won} series MVP{'' if won == 1 else 's'} in {ns} series.", "worth", "MAR, everyone", rows=[(p, float(v), sg(v), f"{sg(v)} map wins over a fill-in") for p, v in mar.items()])
    if lost:
        out.append(lost)
    return out[:most]
