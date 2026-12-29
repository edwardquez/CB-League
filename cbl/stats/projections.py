"""Stat projections (Edward's props model, without the betting framing).

One model for everyone at once, per stat, so every map ever played helps every projection:

1. A map's number is judged against what's normal: 1.20 means 20% above the average player in that mode, that season. That puts a
   Hardpoint and a Search, or Black Ops 7 and Modern Warfare 4, on one scale. Early in a season the "normal" of a mode leans on last
   season's (KBASE maps' worth).
2. How far above or below normal a player runs is a sum of pieces, each pulled toward zero until the maps back it up (a ridge, or
   empirical Bayes, fit): the player overall, the player in respawn or Search, the player this season, the player on this map, and
   3v3 or 4v4. PULL holds how big each piece usually gets; newer maps count more (HALF).
3. Simulate the map: how unsure the fit still is about the player, plus the league's usual swing from map to map in that mode. Kills and
   the small counts are whole numbers (Poisson, spread out by what's left over); damage and hill time follow a gamma.
4. Expected = the middle of it all; likely range = the middle 80% (for small whole-number stats, the narrowest whole-number range
   covering 80%).

Every constant here was picked by replaying both seasons map by map, each map seeing only the ones before it. What was tried and left
out because it didn't help there: who's on the other team, how strong the teammates are, judging maps by their length, and the VOD
numbers (opening fights, trades, life length, gunfight range).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

COUNT = {"kills", "first_bloods", "overloads", "hj_plants"}
SMALL = {"first_bloods", "overloads", "hj_plants"}
STATS = {"HP": ["kills", "damage", "hill_time"], "SND": ["kills", "damage", "first_bloods"],
         "OVL": ["kills", "damage", "overloads"], "HJ": ["kills", "damage", "hj_plants"]}
OWN = SMALL | {"hill_time"}      # what only one mode has
PULL = {"player": 0.22, "group": 0.05, "season": 0.06, "map": 0.05, "size": 0.05}
HALF = 60                        # maps ago at which a map counts half
KBASE = 20                       # last season's average counts as this many maps in a new season
# how much one map swings around a player's usual (relative, squared), and how far apart players are, by stat
NOISE = {"kills": {"HP": 0.05, "OVL": 0.06, "HJ": 0.05, "SND": 0.16}, "damage": {"HP": 0.04, "OVL": 0.06, "HJ": 0.05, "SND": 0.10},
         "hill_time": 0.08, "first_bloods": 0.65, "overloads": 0.80, "hj_plants": 0.80}
APART = {"kills": 1.2, "damage": 1.0, "hill_time": 1.0, "first_bloods": 2.0, "overloads": 0.75, "hj_plants": 1.5}
SPREAD = {"kills": 0.02, "damage": 0.05, "hill_time": 0.07, "first_bloods": 0.035, "overloads": 0.10, "hj_plants": 0.20}
DRAWS = 20000


def stats_for(mode: str) -> list[str]:
    return STATS.get(mode, ["kills", "damage"])


def hdi_int(d: np.ndarray, p: float = 0.8) -> tuple[float, float]:
    vals, cnt = np.unique(d, return_counts=True); pr = cnt / cnt.sum(); best = None
    for i in range(len(vals)):
        c = 0
        for j in range(i, len(vals)):
            c += pr[j]
            if c >= p:
                if best is None or vals[j] - vals[i] < best[1] - best[0] or (vals[j] - vals[i] == best[1] - best[0] and c > best[2]):
                    best = (vals[i], vals[j], c)
                break
    return float(best[0]), float(best[1])


# ---------------------------------------------------------------- the fit
def _normal(own: pd.Series | None, old: pd.Series | None) -> float | None:
    """The average player's number in a mode: this season's, leaning on last season's while there are few maps."""
    n, m = (len(own), float(own.mean())) if own is not None and len(own) else (0, 0.0)
    if old is not None and len(old):
        k = KBASE * 6                                   # maps' worth, six players each
        return (n * m + k * float(old.mean())) / (n + k)
    return m if n else None


class Fit:
    """One stat, fitted over a season's player rows (pm) and the one before it (prior)."""

    def __init__(self, stat: str, pm: pd.DataFrame, prior: pd.DataFrame | None, mode: str | None = None, title: str | None = None):
        self.stat, self.ok = stat, False
        P = [d for d in (prior, pm) if d is not None and len(d) and stat in d]
        d = pd.concat([x[["title", "mode", "map", "player", "team_size", "seq", stat]] for x in P]) if P else pd.DataFrame()
        if len(d):
            d = d[d[stat].notna()]
            if stat in OWN:
                d = d[d["mode"] == mode]
        if not len(d):
            return
        self.title = title or (pm.title.iloc[-1] if len(pm) else d.title.iloc[-1])
        old = d[d.title != self.title]; now = d[d.title == self.title]
        self.base = {}
        for mo in d["mode"].unique():
            self.base[(self.title, mo)] = _normal(now[now["mode"] == mo][stat], old[old["mode"] == mo][stat])
            if (old["mode"] == mo).any():
                self.base[("", mo)] = float(old[old["mode"] == mo][stat].mean())
        b = np.array([self.base[(t if t == self.title else "", mo)] or 1e-9 for t, mo in zip(d.title, d["mode"])], float)
        y = d[stat].to_numpy(float) / np.maximum(b, 1e-9) - 1
        # one row of X per map: which pieces it's made of
        self.at: dict = {}
        pulls: list = []

        def col(kind, name):
            k = (kind, name)
            if k not in self.at:
                self.at[k] = len(pulls); pulls.append(PULL[kind] * APART[stat])
            return self.at[k]
        cells = [[col("player", p), col("group", (p, mo == "SND")), col("season", (p, t)), col("map", (p, mo, mp))]
                 for p, t, mo, mp in zip(d.player, d.title, d["mode"], d["map"])]
        sz = col("size", "")
        X = np.zeros((len(d), len(pulls)))
        for i, c in enumerate(cells):
            X[i, c] = 1.0
        X[:, sz] = d.team_size.to_numpy(float) - 3
        when = list(zip(np.where(d.title == self.title, 1, 0), d.seq))
        order = {w: i for i, w in enumerate(sorted(set(when)))}; last = len(order)
        w = 0.5 ** ((last - np.array([order[x] for x in when])) / HALF)
        nz = NOISE[stat]
        s2 = np.array([nz if isinstance(nz, float) else nz.get(m, 0.06) for m in d["mode"]]) / w
        XtS = (X / s2[:, None]).T
        self.C = np.linalg.inv(XtS @ X + np.diag(1 / np.array(pulls) ** 2)); self.beta = self.C @ (XtS @ y)
        self.pulls = pulls
        # the swing from map to map that's left once the player is accounted for, by mode, with a little help from the usual one
        mu = np.maximum(b * (1 + X @ self.beta), b * 0.05); act = d[stat].to_numpy(float); mode_ = d["mode"].to_numpy()
        self.spread = {}
        for mo in set(mode_):
            q = mode_ == mo; n = int(q.sum()); free = max(0.6, 1 - 7 / max(n, 1))       # a fit always looks a bit too good on its own maps
            sq = ((act[q] - mu[q]) ** 2).sum() / free - (mu[q].sum() if stat in COUNT else 0)
            own = max(sq, 0) / (mu[q] ** 2).sum()
            self.spread[mo] = (n * own + 30 * SPREAD[stat]) / (n + 30)
        self.ok = True

    def at_map(self, player: str, mode: str, map_name: str | None, size: int = 3) -> tuple[float, float, float, float] | None:
        """(expected, how unsure that is, the usual swing, how unsure as a share of the average player) for a player on a map; None when the mode has never been played."""
        b = self.base.get((self.title, mode)) or self.base.get(("", mode)) if self.ok else None
        if not b:
            return None
        ks = [("player", player), ("group", (player, mode == "SND")), ("season", (player, self.title)), ("map", (player, mode, map_name))]
        have = [self.at[k] for k in ks if k in self.at]
        x = np.zeros(len(self.pulls)); x[have] = 1.0; x[self.at[("size", "")]] = size - 3
        m = float(x @ self.beta); v = float(x @ self.C @ x) + sum((PULL[k[0]] * APART[self.stat]) ** 2 for k in ks if k not in self.at)
        return max(b * (1 + m), b * 0.05), b * v ** 0.5, self.spread.get(mode, SPREAD[self.stat]), v ** 0.5


def fit(pm: pd.DataFrame, prior: pd.DataFrame | None = None, stats=None) -> dict:
    """Every stat's fit, once for the whole season: {(stat, mode or None): Fit}. Give it to project()."""
    out = {}
    modes = set(pm["mode"]) if len(pm) else set()
    for mo in modes:
        for st in stats_for(mo):
            k = (st, mo if st in OWN else None)
            if k not in out and (stats is None or st in stats):
                out[k] = Fit(st, pm, prior, mo)
    return out


# ---------------------------------------------------------------- the simulated maps
def simulate(e: float, sd: float, spread: float, stat: str, rng, n: int = DRAWS) -> np.ndarray:
    rate = np.clip(rng.normal(e, sd, n), e * 0.15, None)
    if stat in COUNT:
        return rng.poisson(rng.gamma(1 / max(spread, 1e-3), np.maximum(spread, 1e-3) * rate))
    return rng.gamma(1 / max(spread, 1e-3), np.maximum(spread, 1e-3) * rate)


def summarize(d: np.ndarray, stat: str, nmap: int, nmode: int, e: float, unsure: float, older: int = 0) -> dict:
    """older: their maps in this mode last season, counted in too."""
    lo, hi = hdi_int(d) if stat in SMALL else tuple(np.percentile(d, [10, 90]))
    if stat in COUNT:
        top = int(np.percentile(d, 99.5)) + 1
        cdf = [float((d >= k).mean()) for k in range(0, top + 1)]
    else:
        cdf = [float(x) for x in np.percentile(d, np.arange(0, 101, 5))]
    return {"e": float(e), "lo": float(lo), "hi": float(hi), "nm": nmap, "nmo": nmode, "old": older, "unsure": unsure, "cdf": cdf}


def confidence(r: dict) -> str:
    """How settled a projection's middle is: how far the player's true average could still be from it."""
    return "High" if r["unsure"] < 0.10 else "Medium" if r["unsure"] < 0.14 else "Low"


def project(pm: pd.DataFrame, player: str, mode: str, map_name: str | None, stats=None, seed=42, n=DRAWS, fits=None, prior=None, size: int = 3) -> dict:
    rng = np.random.default_rng(seed)
    fits = fit(pm, prior) if fits is None else fits
    mine = pm[(pm.player == player) & (pm["mode"] == mode)]
    group = {"SND"} if mode == "SND" else {"HP", "OVL", "HJ"}
    older = 0 if prior is None or not len(prior) else int(((prior.player == player) & prior["mode"].isin(group)).sum())
    out = {}
    for st in stats or stats_for(mode):
        f = fits.get((st, mode if st in OWN else None)); got = f.at_map(player, mode, map_name, size) if f is not None else None
        if got is None:
            continue
        e, sd, spread, unsure = got
        here = mine[mine[st].notna()]
        d = simulate(e, sd, spread, st, rng, n)
        out[st] = summarize(d, st, int((here["map"] == map_name).sum()) if map_name else 0, len(here), e, unsure, older)
    return out


def reach(r: dict, stat: str, x: float) -> float:
    c = r["cdf"]
    if stat in COUNT:
        k = max(0, int(round(x)))
        return c[k] if k < len(c) else 0.0
    if x <= c[0]:
        return 1.0
    if x >= c[-1]:
        return 0.0
    for i in range(20):
        if x <= c[i + 1]:
            f = 0 if c[i + 1] == c[i] else (x - c[i]) / (c[i + 1] - c[i])
            return 1 - (i + f) * 0.05
    return 0.0


def backtest(pm: pd.DataFrame, prior: pd.DataFrame | None = None, seed=7, n=4000, start: float = 0.5) -> pd.DataFrame:
    """Re-project a season's maps, each using only the maps before it: every one when there's a season before it to go on, else those
    from `start` of the season on."""
    rng = np.random.default_rng(seed)
    if pm.empty:
        return pd.DataFrame()
    seqs = sorted(pm.seq.unique()); rows = []; title = pm.title.iloc[-1]
    for s in seqs if prior is not None and len(prior) else seqs[max(1, int(len(seqs) * start)):]:
        now = pm[pm.seq == s]; hist = pm[pm.seq < s]; mode = now["mode"].iloc[0]
        # a season with no maps in the mode yet still has last season's to go on
        F = {}
        for st in stats_for(mode):
            F[(st, mode if st in OWN else None)] = Fit(st, hist, prior, mode, title)
        for _, r in now.iterrows():
            for st in stats_for(mode):
                if st not in r or pd.isna(r[st]):
                    continue
                f = F[(st, mode if st in OWN else None)]
                got = f.at_map(r.player, mode, r["map"], int(r.team_size)) if f.ok else None
                if got is None:
                    continue
                d = simulate(*got[:3], st, rng, n)
                lo, hi = hdi_int(d) if st in SMALL else np.percentile(d, [10, 90])
                rows.append({"player": r.player, "series": int(r.series_no), "map": r["map"], "mode": mode, "stat": st,
                             "e": got[0], "lo": float(lo), "hi": float(hi), "act": float(r[st]), "unsure": got[3]})
    return pd.DataFrame(rows)
