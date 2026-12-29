"""Playstyle radar, signature chips, archetypes, clutch, ratings, Finishing, fight profile."""
from __future__ import annotations

import numpy as np
import pandas as pd

SPOKES = ["Slaying", "Objective", "Playmaking", "Defense", "Clutch", "Steadiness"]
SPOKE_HELP = ["Kills, K/D and damage combined.", "Hill time (counts double), overloads, and Hijack plants.",
              "First bloods, SnD plants, kills while carrying the overload.", "Carrier kills, Hijack interceptions, untraded kills, staying alive.",
              "How much better on pressure maps than other maps.", "Mostly avoiding bad nights (70%), plus good maps (30%)."]


def pr(s: pd.Series, low: bool = False) -> pd.Series:
    """Rank as 0-100 among players who have the stat."""
    s = s.dropna()
    if len(s) < 2:
        return s * 0 + 50
    r = s.rank(ascending=not low)
    return (r - 1) / (len(s) - 1) * 100


def _fill(d, col):
    return d[col].fillna(d.groupby(["player", "mode"])[col].transform("mean")).fillna(0)


def _blend(*parts) -> pd.Series:
    """The average of several rankings [(ranking, weight)], each player's over the ones they have. A mode nobody has played this season
    (Overload since Modern Warfare 4, Hijack before it) is simply not part of it: it used to turn the whole average into nothing, which
    showed as 50 for everybody."""
    t = pd.DataFrame({i: s for i, (s, _) in enumerate(parts)}, dtype=float); w = pd.Series({i: float(w) for i, (_, w) in enumerate(parts)})
    if t.empty:
        return pd.Series(dtype=float)
    return pr((t * w).sum(axis=1, min_count=1) / (t.notna() * w).sum(axis=1).replace(0, np.nan))


def _hijack(d: pd.DataFrame) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Per player, a Hijack map: (what their plants are worth: a dunk is two thrown in, plants, interceptions)."""
    h = d[d["mode"] == "HJ"]
    if h.empty or "dunks" not in h:
        e = pd.Series(dtype=float); return e, e, e
    n = lambda c: h[c].astype(float)  # noqa: E731
    worth = (2 * n("dunks").fillna(0) + n("remote_plants").fillna(0)).where(n("dunks").notna() | n("remote_plants").notna())
    plants = n("hj_plants").fillna(n("dunks").fillna(0) + n("remote_plants").fillna(0)).where(h[["hj_plants", "dunks", "remote_plants"]].notna().any(axis=1))
    by = lambda s: s.groupby(h["player"]).mean()  # noqa: E731
    return by(worth), by(plants), by(n("interceptions"))


def spokes(d: pd.DataFrame, players: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    d = d.copy()
    d["ck"] = _fill(d, "carrier_kills"); d["kac"] = _fill(d, "kills_as_carrier"); d["pl"] = d.bombs_planted.fillna(0)
    gg = d.groupby("player"); kd = gg.kills.sum() / gg.deaths.sum().clip(lower=1)
    sl = pr((pr(gg.kills.mean()) + pr(kd) + pr(gg.damage.mean())) / 3)
    hp = d[d["mode"] == "HP"].groupby("player").hill_time.mean()
    ovl = d[d["mode"] == "OVL"].groupby("player").overloads.mean()
    ckk = d[d["mode"] == "OVL"].groupby("player").ck.mean()
    worth, plants, stops = _hijack(d)
    ob = _blend((pr(hp), 2), (pr(ovl), 1), (pr(worth), 1))
    sn = d[d["mode"] == "SND"].groupby("player"); kacs = d[d["mode"] == "OVL"].groupby("player").kac.mean()
    pmk = _blend((pr(sn.first_bloods.mean()), 1), (pr(sn.pl.mean()), 1), (pr(kacs), 1))
    nts = gg.non_traded_kills.sum() / gg.kills.sum().clip(lower=1)
    de = _blend((pr(ckk), 1), (pr(stops), 1), (pr(nts), 1), (pr(gg.deaths.mean(), True), 1))
    stepup = d.groupby(["player", "press"]).mar.mean().unstack()
    for c in (True, False):
        if c not in stepup:
            stepup[c] = np.nan
    cl = pr(stepup[True] - stepup[False])
    med = d.groupby("mode").mar.transform("median")
    dd = d.assign(good=(d.mar > med).astype(int), norm=d.groupby("player").mar.transform("mean"))
    dd["dud"] = (((dd.norm - dd.mar) > 0.7 * d.mar.std()) & (dd.mar < med)).astype(int)
    st = dd.groupby("player").agg(n=("dud", "size"), dud=("dud", "mean"), good=("good", "mean"))
    raw = 0.7 * (100 - st.dud * 100) + 0.3 * (st.good * 100)
    avg = (raw * st.n).sum() / st.n.sum()
    stdy = (raw * st.n + avg * 4) / (st.n + 4)
    sp = pd.DataFrame({"Slaying": sl, "Objective": ob, "Playmaking": pmk, "Defense": de, "Clutch": cl,
                       "Steadiness": stdy}).reindex(players).fillna(50).round().astype(int)
    det = pd.DataFrame({"kpm": gg.kills.mean(), "kd": kd, "dmg": gg.damage.mean(), "hill": hp, "ovl": ovl, "ck": ckk,
                        "fb": sn.first_bloods.mean(), "pl": sn.pl.mean(), "kac": kacs, "nts": nts, "dpm": gg.deaths.mean(), "hjp": plants, "itc": stops,
                        "cp": stepup[True], "co": stepup[False], "npress": d[d.press].groupby("player").size(),
                        "dud": st.dud * 100, "good": st.good * 100, "n": st.n}).reindex(players)
    return sp, det


def signed(v: float, d: int = 2) -> str:
    """+0.25, −0.10, and 0.00 for what rounds to nothing (never −0.00)."""
    s = f"{abs(v):.{d}f}"
    return s if float(s) == 0 else ("+" if v > 0 else "\u2212") + s


def raw_lines(det: pd.DataFrame) -> dict:
    fm = lambda v, f: "—" if pd.isna(v) else f(v)  # noqa: E731
    mmss = lambda v: f"{int(round(v)) // 60}:{int(round(v)) % 60:02d}"  # noqa: E731
    n2 = lambda v: f"{v:.2f}"  # noqa: E731
    some = lambda r, *cols: " · ".join(f"{fm(r[c], f)}{w}" for c, f, w in cols if det[c].notna().any())  # noqa: E731   (only what somebody has: no Overload in Modern Warfare 4)
    out = {}
    for p, r in det.iterrows():
        out[p] = [f"{r.kpm:.1f} kills/map · {r.kd:.2f} K/D · {r.dmg:,.0f} damage/map",
                  some(r, ("hill", mmss, " on the hill/map"), ("ovl", n2, " overloads/map"), ("hjp", n2, " Hijack plants/map")),
                  some(r, ("fb", n2, " first bloods"), ("pl", n2, " SnD plants"), ("kac", n2, " kills as carrier")),
                  some(r, ("ck", lambda v: f"{v:.1f}", " carrier kills"), ("itc", n2, " interceptions"), ("nts", lambda v: f"{v * 100:.0f}%", " kills untraded"), ("dpm", lambda v: f"{v:.1f}", " deaths/map")),
                  f"Pressure maps {fm(r.cp, signed)} vs other maps {fm(r.co, signed)} MAR/map ({0 if pd.isna(r.npress) else int(r.npress)} pressure maps)",
                  f"Bad nights {r.dud:.0f}% · Good maps {r.good:.0f}% ({int(r.n)} maps)"]
    return out


def chip_stats(d: pd.DataFrame, det: pd.DataFrame, players: list[str]) -> dict:
    d = d.copy(); d["ck"] = _fill(d, "carrier_kills"); d["kac"] = _fill(d, "kills_as_carrier"); d["pl"] = d.bombs_planted.fillna(0)
    gg = d.groupby("player"); kd = gg.kills.sum() / gg.deaths.sum().clip(lower=1)
    sn = d[d["mode"] == "SND"].groupby("player"); ovg = d[d["mode"] == "OVL"].groupby("player"); hpg = d[d["mode"] == "HP"].groupby("player")
    med = d.groupby("mode").mar.transform("median"); good = d.assign(g=(d.mar > med)).groupby("player").g.mean()

    def modekd(mo):
        x = d[d["mode"] == mo]
        return x.groupby("player").kills.sum() / x.groupby("player").deaths.sum().clip(lower=1)

    def modewin(mo):
        x = d[d["mode"] == mo]
        return x.groupby("player").result.apply(lambda s: (s == "W").mean())
    _, hjp, itc = _hijack(d); some = lambda s: s if len(s) and s.max() > 0 else pd.Series(dtype=float)  # noqa: E731   (nobody is #1 at something nobody has done)
    return {"Kills/map": gg.kills.mean(), "K/D": kd, "Damage/map": gg.damage.mean(), "MAR/map": gg.mar.mean(),
            "Win %": gg.result.apply(lambda s: (s == "W").mean()), "HP K/D": modekd("HP"), "SnD K/D": modekd("SND"),
            "Overload K/D": modekd("OVL"), "Hijack K/D": modekd("HJ"), "SnD win %": modewin("SND"), "Overload win %": modewin("OVL"), "Hijack win %": modewin("HJ"),
            "Hardpoint win %": modewin("HP"), "Hill time": hpg.hill_time.mean(), "Overloads": ovg.overloads.mean(),
            "Carrier kills": ovg.ck.mean(), "Kills as carrier": ovg.kac.mean(), "SnD plants": some(sn.pl.mean()), "Hijack plants": some(hjp), "Interceptions": some(itc),
            "First bloods": sn.first_bloods.mean(), "Fewest first deaths": -sn.first_deaths.mean(),
            "Assists/map": gg.assists.mean(), "Good-map rate": good,
            "Clutch step-up": pd.Series({p: det.loc[p, "cp"] - det.loc[p, "co"] for p in players})}


def chips(d: pd.DataFrame, det: pd.DataFrame, players: list[str], regulars: list[str]) -> dict:
    """#1 / #2 among the regulars (plus the player themself)."""
    stats = chip_stats(d, det, players)
    out = {}
    for p in players:
        pool = list(dict.fromkeys(regulars + [p])); got = []
        for k, s in stats.items():
            s = s.reindex(pool)
            if pd.isna(s.get(p)):
                continue
            rk = int(s.rank(ascending=False, method="min")[p])
            if rk <= 2:
                got.append((rk, k))
        got.sort(key=lambda t: t[0])
        out[p] = [f"#{r} {k}" for r, k in got]
    return out


def archetype(sp: pd.Series, n: int) -> tuple[str, str]:
    """Generated label for titles without hand-written archetypes."""
    top = sp.sort_values(ascending=False)
    a, b = top.index[0], top.index[1]
    if n < 10 and top.iloc[0] < 60:
        return "Developing", "Still building a profile. Small sample."
    names = {("Slaying", "Defense"): "Two-Way Star", ("Slaying", "Playmaking"): "Franchise Player",
             ("Slaying", "Clutch"): "Ace", ("Objective", "Steadiness"): "Objective Grinder",
             ("Objective", "Playmaking"): "Anchor", ("Playmaking", "Slaying"): "Spearhead",
             ("Defense", "Clutch"): "Enforcer"}
    label = names.get((a, b)) or names.get((b, a)) or {"Slaying": "Slayer", "Objective": "Anchor", "Playmaking": "Spearhead",
                                                       "Defense": "Enforcer", "Clutch": "Closer", "Steadiness": "Steady Hand"}[a]
    return label, f"Strongest at {a.lower()} and {b.lower()} this season."


SCALE = 400          # rating points per 10x odds, as in chess: 100 points apart wins about 64% of maps
LAST = 0.5           # a map from last season counts half of one from this season...
LAST_MAX = 20        # ...and no more than this many of them


def _form(d: pd.DataFrame) -> pd.DataFrame:
    """Each map's score across every stat, against everyone else in that mode that season (0 is average, 1 a standard deviation up)."""
    d = d.copy()

    def z(col):
        g = d.groupby(["title", "mode"])[col]
        return ((d[col] - g.transform("mean")) / g.transform("std")).fillna(0)
    d["a"] = d.assists.fillna(d.groupby(["title", "player", "mode"]).assists.transform("mean"))
    has = lambda c: d[c].astype(float).fillna(0) if c in d else 0.0  # noqa: E731
    # what the objective is worth: seconds on the hill, overloads, first bloods and plants, or Hijack's plants (a dunk is worth two thrown in)
    d["obj"] = np.select([d["mode"] == "HP", d["mode"] == "OVL", d["mode"] == "HJ"],
                         [d.hill_time.astype(float), d.overloads.astype(float), 2 * has("dunks") + has("remote_plants")],
                         d.fbnet.astype(float).fillna(0) + d.bombs_planted.astype(float).fillna(0) * 0.6)
    d["comp"] = 0.45 * z("mar") + 0.2 * z("net") + 0.15 * z("damage") + 0.15 * z("obj") + 0.05 * z("a")
    return d


def ratings(d: pd.DataFrame, players: list[str], prior: pd.DataFrame | None = None) -> tuple[dict, dict]:
    """Matchup rating: every stat, best stretches count extra, recent maps a bit more. prior: last season's maps, which count half each,
    20 of them at most, so a new season starts from what's known and this season's maps take over as they come in.
    Returns ({player: rating}, {player: [maps this season, typical map, best stretches, confidence %, maps leaned on from last season]})."""
    d = _form(d); old = _form(prior) if prior is not None and len(prior) else None
    R, det = {}, {}
    for p in players:
        x = d[d.player == p].sort_values(["title", "seq"]).comp.to_numpy(); n = len(x)
        if not n:
            continue
        y = old[old.player == p].sort_values("seq").comp.to_numpy() if old is not None else x[:0]; m = len(y)
        w = np.linspace(0.6, 1.0, n)
        if m:
            x = np.concatenate([y, x]); w = np.concatenate([np.linspace(0.6, 1.0, m) * LAST * min(1, LAST_MAX / m), w])
        avg = np.average(x, weights=w)
        if m:
            o = np.argsort(x); at = np.cumsum(w[o]) - w[o] / 2
            peak = float(np.interp(0.75, at / w.sum(), x[o]))
        else:
            peak = np.percentile(x, 75)
        k = n + LAST * min(m, LAST_MAX)
        sc = (0.65 * avg + 0.35 * peak) * k / (k + 4)
        R[p] = int(round(1500 + 300 * sc)); det[p] = [n, round(avg, 2), round(peak, 2), round(k / (k + 4) * 100), min(m, LAST_MAX)]
    return R, det


def chance(a: float, b: float) -> float:
    """How likely the side rated a is to win a map against the side rated b (average ratings).

    What a rating gap is worth was worked out two ways that agree: how far apart two teams' play has to be before the better one wins, set
    against how much a team's play moves from map to map; and every map of both seasons replayed with the ratings as they stood before it."""
    return 1 / (1 + 10 ** ((b - a) / SCALE))


def series_chance(p: float, best_of: int = 5) -> float:
    """The chance of taking the series, from the chance of taking each map."""
    from math import comb
    k = best_of // 2 + 1
    return sum(comb(k - 1 + i, i) * p ** k * (1 - p) ** i for i in range(k))


def clutch(d: pd.DataFrame, players: list[str]) -> dict:
    out = {}
    for p in players:
        x = d[d.player == p]; a = x[x.press]; b = x[~x.press]
        kd = lambda y: round(y.kills.sum() / max(y.deaths.sum(), 1), 2)  # noqa: E731
        out[p] = [round(a.mar.mean(), 3) if len(a) else None, int(len(a)), round((a.result == "W").mean() * 100) if len(a) else None, kd(a),
                  round(b.mar.mean(), 3) if len(b) else None, int(len(b)), round((b.result == "W").mean() * 100) if len(b) else None, kd(b)]
    return out


def finishing(d: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Kills above expected: the league's damage-to-kills line per mode."""
    d = d[d.damage.notna()].copy()
    fits = {}
    for mo in d["mode"].unique():
        x = d[d["mode"] == mo]
        if len(x) < 5 or x.damage.std() == 0:
            continue
        b = np.polyfit(x.damage, x.kills, 1); fits[mo] = (float(b[0]), float(b[1]))
        d.loc[x.index, "xk"] = np.polyval(b, x.damage)
        d.loc[x.index, "dix"] = x.damage / x.damage.mean() - 1
    d = d[d.xk.notna()] if "xk" in d else d.iloc[0:0]
    if len(d):
        d["fin"] = d.kills - d.xk
    return d, fits


def fight(d: pd.DataFrame, players: list[str]) -> dict:
    """Fight win % overall and on pressure vs other maps (needs no match length).
    Fights per minute is only filled when match length was recorded."""
    out = {}
    fw = lambda y: y.kills.sum() / max((y.kills + y.deaths).sum(), 1) * 100  # noqa: E731
    for p in players:
        x = d[d.player == p]; a = x[x.press]; b = x[~x.press]
        L = x.length_sec.astype(float) / 60 if "length_sec" in x else pd.Series(dtype=float)
        epm = ((x.kills + x.deaths) / L).dropna() if len(L.dropna()) else pd.Series(dtype=float)
        out[p] = {"n": len(x), "fw": round(fw(x), 1), "pfw": round(fw(a), 1) if len(a) else None, "ofw": round(fw(b), 1) if len(b) else None,
                  "pn": len(a), "on": len(b), "epm": round(epm.mean(), 2) if len(epm) else None, "nlen": int(len(epm))}
    return out
