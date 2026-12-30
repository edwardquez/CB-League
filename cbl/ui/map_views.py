"""Film Room → Maps/Modes and VOD/Breakdown: the map views that say where things happen by callout (spawns, power spots,
setting up, hill breaks, Spike routes and pick-ups, first bloods, after the plant), each with the full picture a click away.

    from cbl.ui import map_views as V
    V.spawn_section(every_game, games_shown, map, mode, …)

Numbers: cbl/stats/film.py. Maps: cbl/ui/callout_map.py. Every colour is the app's own: blue and orange for the two teams, or
for good and bad; the app's blue ramp for how much of something.
"""
from __future__ import annotations

import math
import re
import statistics
from collections import Counter, defaultdict

import streamlit as st

from cbl.stats import film as F
from cbl.ui import film_kit as K, styles as ui
from cbl.ui.film_kit import FIG_TOP, M, foot, from_maps, h2, head, intro, plot, rule, sub

pc = ui.pct


def many(n: int, word: str) -> str:
    return f"{n} {word if n == 1 else word[:-1] + 'ies' if word.endswith('y') and word[-2] not in 'aeiou' else word + 's'}"


def the_rest(rows: list, most: int, word: str = "spot", unit: str = "") -> list:
    """A callout list cut to its first `most` rows, with one more for everything after them, so it always adds up. rows: as for
    K.callout_list, their first value a plain number (or one with `unit` after it)."""
    if len(rows) <= most + 1:
        return rows
    left = rows[most:]
    n = sum(float(str(r[1][0]).removesuffix(unit)) for r in left)
    return rows[:most] + [(f"{len(left)} other {word}s", [f"{n:.0f}{unit}"] + [""] * (len(left[0][1]) - 1), ui.tip(f"{len(left)} other {word}s", ", ".join(f"{r[0]} {r[1][0]}" for r in left[:12]) + ("…" if len(left) > 12 else ""), align="l"), None if left[0][3] is None else 0, None)]


def ring_key(c: str | None = None) -> str:
    return f"<span style='display:inline-block; width:10px; height:10px; border-radius:50%; border:2px solid {c or ui.INK}; box-sizing:border-box'></span>"


def dash_key(c: str | None = None) -> str:
    return f"<span style='display:inline-block; width:16px; border-top:2px dashed {c or ui.INK}'></span>"


def by_callout(a: dict, pts) -> Counter:
    """How many of these spots are at each callout: {which callout: n}."""
    return Counter({i: v[0] for i, v in K.callout_fights(a, pts, []).items()})


def at_hills(a: dict, hills) -> dict:
    """The map with its hills where the VODs have them."""
    at = {c["name"]: tuple(c["spot"][:2]) for c in hills or []}
    return {**a, "spots": [(p, t, *(at.get(p, (x, y)))) for p, t, x, y in a["spots"]]}


def short(a: dict, i: int) -> str:
    """A callout's name as it's written on the map: no pin when it has a word of its own."""
    p, n, *_ = a["spots"][i]
    return n or (f"{p} Site" if p in ("A", "B") else p)


def amount(v: float, top: float) -> tuple[str, str]:
    """A bubble's colours by how much of something there is: the app's blue ramp, the least still off the map's own floor."""
    return ui.shade(.4 + .6 * v / max(top, 1e-9))


def marks_of(a: dict, vals: dict, text, tip) -> list:
    """Bubbles for K.CM.html(marks=…): vals {which callout: how much}; text(i) what's in it; tip(i) its hover box."""
    top = max(vals.values(), default=1) or 1
    return [(*a["spots"][i][2:], short(a, i), text(i), (v / top) ** .5, *amount(v, top), tip(i)) for i, v in vals.items() if v > 0]


# ---------------------------------------------------------------- spawns
def spawn_strips(times: list[dict], areas: list[dict], one: bool) -> str:
    """Each time a hill was up: a minute-long bar for each team, cut wherever its spawns moved to another area."""
    out = ""
    for t in times:
        n = sum(x["id"] == t["id"] for x in times)
        k = [x for x in times if x["id"] == t["id"]].index(t)
        nth = ("First", "Second", "Third", "Fourth")[k] if k < 4 else f"{k + 1}th"
        out += (f"<div class='cb-ss-h'>{f'{nth} Time Up' if n > 1 or k else 'Its Time Up'}<span>{'' if one or not t['label'] else t['label'] + ' · '}{ui.mmss(t['t0'])} · points {t['a']}–{t['b']}</span></div>")
        span = max(t["t1"] - t["t0"], F.HILL_SEC)
        for tm in ("A", "B"):
            seg = []
            for s in t[tm]:
                if s["area"] is None:
                    continue
                if seg and seg[-1]["area"] == s["area"]:
                    seg[-1]["who"].append(s)
                else:
                    seg.append({"area": s["area"], "who": [s]})
            bars = ""
            for j, g in enumerate(seg):
                x0 = g["who"][0]["t"] - t["t0"]
                x1 = seg[j + 1]["who"][0]["t"] - t["t0"] if j + 1 < len(seg) else t["t1"] - t["t0"]
                nm, q = areas[g["area"]]["name"], len(g["who"])
                tip = ui.tip(f"{nm} · {many(q, 'spawn')}", *(f"{s['player']} at {ui.mmss(s['t'])}" for s in g["who"][:6]), "A flip: across the map from their last" if g["who"][0].get("flip") else "",
                             align="l" if x0 < span * .35 else "r" if x0 > span * .6 else "")
                c = K.map_team()[tm]
                bars += (f"<div class='cb-ss-g cb-tap' tabindex='0' style='left:{100 * x0 / span:.2f}%; width:calc({100 * max(x1 - x0, .6) / span:.2f}% - 2px); --c:{c}; background:{ui.rgba(c, .16)}; border-left-color:{c}'>"
                         f"<span class='cb-ss-c'><span class='cb-ss-n' data-sc>{nm}{f' ×{q}' if q > 1 else ''}</span></span>{tip}</div>")
            out += f"<div class='cb-ss'><span class='cb-ss-w'>{t['names'][tm] or f'Team {tm}'}</span><div class='cb-ss-b' style='--end:{100 * (t['t1'] - t['t0']) / span:.1f}%'>{bars}</div></div>"
    css = (f"<style>.cb-ss-h {{ font-size:14px; font-weight:600; margin:18px 0 8px; }} .cb-ss-h span {{ font-weight:400; color:{ui.MUTED}; margin-left:10px; font-size:13px; }}"
           " .cb-ss { display:grid; grid-template-columns:172px minmax(0,1fr); gap:14px; align-items:center; margin-bottom:5px; } .cb-ss-w { font-size:13.5px; line-height:1.25; }"
           f" .cb-ss-b {{ position:relative; height:32px; background:linear-gradient({ui.TRACK} 0 0) 0 0 / var(--end) 100% no-repeat; }}"
           " .cb-ss-g { position:absolute; top:0; bottom:0; box-sizing:border-box; border-left:3px solid; } .cb-ss-g:hover, .cb-ss-g:focus { z-index:6; outline:1px solid var(--c); }"
           # a name shows only where all of it fits (its own box wraps it out of sight otherwise)
           " .cb-ss-c { position:absolute; inset:0 3px 0 6px; height:32px; overflow:hidden; display:flex; flex-wrap:wrap; } .cb-ss-n { flex:0 0 auto; line-height:32px; font-size:12.5px; font-weight:600; white-space:nowrap; }"
           " .cb-ss-c::before { content:''; width:0; height:32px; }"
           " @media (max-width: 760px) { .cb-ss { grid-template-columns:minmax(0,1fr); gap:3px; margin-bottom:10px; } .cb-ss-n { font-size:11px; } .cb-ss-c { left:4px; } }</style>")
    return css + out


@st.cache_data(show_spinner=False)
def _rules(key: tuple, _every: list) -> dict:
    return F.spawn_rules(_every) | {"line": F.past_line(_every)}


def what_moves(every: list[dict], hill: bool = True) -> None:
    """How near an enemy, or a teammate, has to be to a spawn area before it stops, or starts, getting used; and what pushing past
    the hill does to the other team's spawn (hill: not on a Hijack map, which has none)."""
    r = _rules(tuple(sorted((m["id"], len(m["kills"]), sum(len(v) for v in m["pos"].values())) for m in every if m["mode"] != "SND")), every)
    if r["n"] < 60:
        return
    top = max(v for k in ("enemy", "mate") for *_, v, _ in r[k] if v)
    say = lambda lo, hi: f"{lo}s or more" if hi is None else f"Under {hi}s" if not lo else f"{lo}–{hi}s"  # noqa: E731

    def rows(k, who):
        return [(say(lo, hi), [f"{v:.1f}×" if v is not None else "—"],
                 ui.tip(f"Nearest {who} {say(lo, hi).lower()} away", f"Used {v:.1f} times as often as an average area" if v is not None else "Not seen yet", f"Seen {o:,} times", align="l"), (v or 0) / top, None)
                for lo, hi, v, o in r[k]]
    e, t = r["enemy"], r["mate"]
    lead = f"A spawn with an enemy under {e[0][1]} seconds away gets used <b>{e[0][2]:.1f}×</b> as often as an average one; with a teammate that close, <b>{t[0][2]:.1f}×</b>." if e[0][2] and t[0][2] else ""
    ln = r["line"]; lines = []
    if hill and min(n for _, n in ln.values()) >= 20:
        share = {k: a / n for k, (a, n) in ln.items()}; most = max(share.values()) or 1
        lead = f"When more of a team is past the hill than behind it, the other team's next spawn is somewhere else <b>{pc(share['past'])}</b> of the time. With more of them behind it, <b>{pc(share['back'])}</b>." + (f"<br>{lead}" if lead else "")
        lines = [K.callout_list("The Other Team Is", ["Moves"], [(n_, [pc(share[k])], ui.tip(n_, f"The spawn moved {ln[k][0]} of {ln[k][1]} times", align="l"), share[k] / most, None)
                                                                 for k, n_ in (("past", "Past the Hill"), ("even", "Even"), ("back", "Behind It"))], first="Where")]
    ui.html(h2("What Moves a Spawn", right=f"<span style='font-size:13px; color:{ui.MUTED}'>{r['n']:,} spawns, every map</span>") + K.read([lead] if lead else [])
            + intro("How often a spawn gets used, by how many seconds' sprint away the nearest enemy or teammate is. 1.0× is as often as an average one."
                    + (" Past the hill: on the side the other team is spawning on." if lines else ""))
            + K.callout_lists([*lines, K.callout_list("Nearest Enemy", ["Used"], rows("enemy", "enemy")), K.callout_list("Nearest Teammate", ["Used"], rows("mate", "teammate"))], 20, 190 if lines else 0))


def spawn_section(every, here, mp, mo, one, names, only=None, key="frm", top=56) -> None:
    """Spawns: where teams come back in, by callout, and what moves them. One picture at a time:
      By Callout: how many of the spawns came in at each area, how long the run to the hill is from there and, for one
        hill, how each team's spawns moved every time it was up.
      Every Spawn: every one of them, a dot each.
      Spawn Changes: each time a team's spawn moved (a flip to the other side, a deeper or a closer one), one at a time: what moved it and where it went.
      Spawn Replay: one of them played back, from 8 seconds before it.
      Holding Spawns: a team kept coming back at one place, played back; and who does that work.
    every: all the season's games (a map's areas come from all of them); here: the games on this map in this mode; only: one
    game (its breakdown); names: the two teams when it's one game."""
    groups = F.spawns([m for m in every if m["map"] == mp], mp, mo, only=only)
    if not K.has_map(mp, mo):
        return
    if not groups:
        ui.html(h2("Spawns", top=top) + ui.empty_box("Not Enough Spawns Yet", "Spawn areas show once this map has a few more respawns on video.", 12))
        return
    hp, art = mo == "HP", K.CM.art(mp)
    areas = groups[0]["areas"]
    nm = lambda i: areas[i]["name"]  # noqa: E731
    keys = (["ALL"] if len(groups) > 1 else []) + [g["key"] for g in groups]
    c1, c2 = head("Spawns", 2, top=top, widths=[1.5, 1, 1.6] if one else None)      # (one game: its lineups are long names)
    with c1:
        gk = st.selectbox("Hill" if hp else "Side", keys, key=f"{key}_sp_grp_{mp}", label_visibility="collapsed",
                          format_func=lambda o: ("All Hills" if hp else "Both Sides") if o == "ALL" else f"While {o} Is Up" if hp else o)
    with c2:
        if one:
            tpick = st.selectbox("Team", ["ALL", "A", "B"], key=f"{key}_sp_team_{here[0]['id']}", label_visibility="collapsed", format_func=lambda o: "Both Teams" if o == "ALL" else names[o])
        else:
            tpick = "ALL"
            ui.html(f"<div style='font-size:13px; color:{ui.MUTED}; text-align:right'>{many(len(here), 'Game')}</div>")
    g = F.all_spawns(groups) if gk == "ALL" else next(x for x in groups if x["key"] == gk)
    S = [s for s in g["spawns"] if tpick in ("ALL", s["team"])]
    FL = [f for f in g["flips"] if tpick in ("ALL", f["team"])]
    ui.html(rule() + "<div style='height:16px'></div>")
    views = (["call"] if art else []) + ["dots"] + (["flips", "snap", "hold"] if art else [])
    view = st.segmented_control("View", views, default=views[0], required=True, key=f"{key}_sp_view2_{mp}", label_visibility="collapsed",
                                format_func={"call": "By Callout", "dots": "Every Spawn", "flips": "Spawn Changes", "snap": "Spawn Replay", "hold": "Holding Spawns"}.get) or views[0]
    game = {m["id"]: m for m in here}
    whose = lambda f: game[f["id"]].get("team_a" if f["team"] == "A" else "team_b") or f"Team {f['team']}"  # noqa: E731
    when = f"while {gk} is up" if hp and gk != "ALL" else f"for the team on the {gk}" if gk != "ALL" else ""
    hm = F.hill_map([m for m in every if m["map"] == mp and m["mode"] == "HP"], mp) if hp else []
    hill = next((c for c in hm if c["name"] == gk), None)
    n_at = Counter(s["area"] for s in S if s["area"] is not None)
    tot = sum(n_at.values())

    if view == "call":
        rank = n_at.most_common()
        if not rank:
            ui.html(ui.empty_box("No Spawns Here Yet", "None of this team's spawns were seen for this pick.", 12))
        else:
            two = [f"<b>{nm(i)}</b>" for i, _ in rank[:2]]
            lead = (f"{'While <b>' + gk + '</b> is up' if hp and gk != 'ALL' else 'From the <b>' + gk + '</b>' if gk != 'ALL' else 'On <b>' + mp + '</b>'}, <b>{sum(v for _, v in rank[:2])} of {tot}</b> spawns come in at "
                    + (" or ".join(two)) + ".")
            runs = g["runs"] if tpick == "ALL" else {}
            split = lambda i: " · ".join(f"{names[t]} {sum(1 for s in S if s['area'] == i and s['team'] == t)}" for t in ("A", "B")) if one and tpick == "ALL" else ""  # noqa: E731
            run_ = lambda i: f"{statistics.median(runs[i]):.0f}s" if runs.get(i) else "—"  # noqa: E731
            tip_ = lambda i, **kw: ui.tip(nm(i), f"{n_at[i]} of {many(tot, 'spawn')} ({pc(n_at[i] / tot)})", split(i),  # noqa: E731
                                          f"{run_(i)} to the hill, typically ({many(len(runs[i]), 'run')})" if runs.get(i) else "", **kw)
            ui.html(K.read([lead]) + intro("Number: how many spawned there.",
                                           *((f"Run: the typical seconds from spawning there to stepping onto {gk}.",) if runs else ()),
                                           *(("The spawns are this game's; the areas come from every game on this map.",) if only else ()),
                                           *((f"{len(S) - tot} more {'was' if len(S) - tot == 1 else 'were'} first seen too far into the run to place.",) if len(S) > tot else ())))
            top_ = rank[0][1]
            marks = [(*areas[i]["at"], nm(i), str(v), (v / top_) ** .5, *amount(v, top_), tip_(i)) for i, v in rank]
            pic = K.CM.html(at_hills(art, hm), mode="HP" if hp else None, w=(620, 345), fs=(12, 9.5), hills=hm, marks=marks, nudge=True, rings=[(*hill["spot"], hill.get("r") or F.HILL_R, "ink")] if hill else (),
                            chips=() if hp else [(x, y, n, "ink", False, "") for n, (x, y) in K.stations(mp).items()], label=f"Where teams spawn on {mp}")
            rows = [(nm(i), [pc(v / tot), run_(i) if runs else str(v)], tip_(i, align="l"), v / top_, None) for i, v in rank]
            ui.html(K.callout_card(pic, mp, [K.callout_list("Spawn Area", ["Share", "Run" if runs else "Spawns"], rows)], many(tot, "spawn") + (f" {when}" if when else ""), many(len(rank), "area")))
            if g["times"]:
                T = g["times"][::-1] if not one else g["times"]
                show = T if one else [t for t in T if t["id"] in list(dict.fromkeys(x["id"] for x in T))[:2]]
                show = sorted(show, key=lambda t: (-list(dict.fromkeys(x["id"] for x in T)).index(t["id"]), t["t0"])) if not one else show
                ui.html(h2("Each Time It Was Up" if len(T) > 1 else "While It Was Up") + spawn_strips(show, areas, one))
                if len(show) < len(T):
                    with st.expander(f"See the Other {many(len(T) - len(show), 'Time')}"):
                        ui.html(spawn_strips([t for t in T if t not in show], areas, one))
        if not only and (gk == "ALL" or len(groups) == 1):          # (the same whichever hill it is)
            what_moves(every, hp)
        return

    if view == "dots":
        every_spawn(S, areas, mp, mo, hm, gk, hp, names if one else None, tpick, when)
        return
    where = dict(a=at_hills(art, hm), mode="HP" if hp else None, hills=hm, mp=mp, hill=hill, hp=hp, one=one, game=game, areas=areas, whose=whose, label=lambda f: "" if one or only else (game[f["id"]]["label"] or ""))
    if view == "hold":
        holding_view([m for m in every if m["map"] == mp], where, mo, only, gk, tpick, names, key)
        return
    if not FL:
        ui.html(ui.empty_box("No Spawn Changes Here", "No team's spawn moved here.", 12))
        return
    FL, picked = flip_filters(FL, f"{key}_flf_{mp}", hp)
    if not FL:
        ui.html(ui.empty_box("None Like That Here", "Set one of the filters above back to Any.", 12))
    elif view == "flips":
        def watch(i):                                          # a change's own link to its replay
            st.session_state[f"{key}_sp_view2_{mp}"] = "snap"; st.session_state[f"{key}_sp_flip4_{mp}"] = i
        flips_view(FL, where, when, picked, K.presser("w", [change_id(f) for f in FL], watch))
    else:
        spawn_replay(FL, where, f"{key}_sp_flip4_{mp}")


def every_spawn(S, areas, mp, mo, hm, gk, hp, names, tpick, when) -> None:
    """Every Spawn: a dot for each."""
    ui.html("<div style='height:10px'></div>")
    fig, W, Hh = K.minimap(mp, mo)
    ui.html("<div style='height:8px'></div>")
    if hp:
        K.hill_marks(fig, [c for c in hm if gk in ("ALL", c["name"])], alpha=0.6 if gk == "ALL" else 0.9)
        K.hill_marks(fig, [c for c in hm if gk not in ("ALL", c["name"])], alpha=0.25)
    for t in (("A", "B") if names else ("ALL",)):
        s = [q for q in S if t in ("ALL", q["team"])]
        c = K.map_team()[t] if names else M.b
        if s:
            fig.add_scatter(x=[q["x"] for q in s], y=[q["y"] for q in s], mode="markers", showlegend=False, hoverinfo="text",
                            hovertext=[f"{q['player']} · {ui.mmss(q['t'])}" + (f" · {areas[q['area']]['name']}" if q["area"] is not None else "") + ("<br>Seen a moment late" if q["late"] else "") for q in s],
                            marker=dict(size=9, color=c, opacity=.9, symbol=["circle-open" if q["late"] else "circle" for q in s], line=dict(width=1.6, color=[c if q["late"] else M.halo for q in s])))
    late = sum(s["late"] for s in S)
    plot(fig)
    ui.html(K.map_foot(([(K.dot_key(K.map_team()[t]), f"{names[t]}: {sum(s['team'] == t for s in S)}") for t in ("A", "B") if tpick in ("ALL", t)] if names else [(K.dot_key(M.b), many(len(S), "spawn"))])
                       + ([(ring_key(M.grey), f"Seen a moment late, already running: {late}")] if late else [])))


# ---------------------------------------------------------------- spawn changes: what moved a spawn, and who
def change_id(f: dict) -> str:
    return f"{f['id']}|{f['team']}|{f['t']:.2f}"


def _listed(names, most: int = 3) -> str:
    """Who, most often first: "Jason (3), Carl and Vera"."""
    c = Counter(names).most_common()
    L = [p + (f" ({n})" if n > 1 else "") for p, n in c[:most]] + ([f"{len(c) - most} more"] if len(c) > most else [])
    return L[0] if len(L) == 1 else ", ".join(L[:-1]) + " and " + L[-1] if L else ""


def _went(f: dict) -> str:
    """How a flip went for whoever caused it, in two words."""
    return "" if f.get("good") is None else "Good Push" if f["good"] and f["why"] == "push" else "Helped" if f["good"] else "Backfired"


CAUSES = {"push": "Enemy Pushed Up", "swap": "Other Team Took It", "open": "New Spawn Opened", "left": "Nobody Held It", "join": "Teammate Was Up", None: "No Clear Cause"}


CAUSE_TIPS = {"push": "An enemy moved up on the old spawn", "swap": "The other team had started coming back in there", "open": "Whoever was keeping the new spawn shut was killed, or moved off it",
              "left": "The teammates back at the old spawn moved up, or were killed", "join": "A teammate had gone up to the new spawn, and the game put them there", None: "Nobody's move explains it"}


def flip_filters(FL: list[dict], key: str, hp: bool) -> tuple[list[dict], dict]:
    """The pickers over Spawn Changes and Spawn Replay (what's picked holds in both): what sort of change, who moved it, what moved it and, in Hardpoint, how
    it went. Returns (the changes left, {kind, who, why, how: what's picked, None for Any})."""
    kind = Counter(f["kind"] for f in FL)
    who = Counter(f["by"] for f in FL if f["by"])
    why = Counter(F.CAUSE_OF[f["why"]] for f in FL)
    how = Counter(f.get("good") for f in FL if f.get("good") is not None)
    lists = [("kind", ["Any"] + [k for k in F.KINDS if kind[k]], lambda o: "Every Change" if o == "Any" else f"{F.KINDS[o]} ({kind[o]})"),
             ("who", ["Any"] + sorted(who, key=lambda p: (-who[p], p)), lambda o: "Any Player" if o == "Any" else f"{o} ({who[o]})"),
             ("why", ["Any"] + [str(c) for c in CAUSES if why[c]], lambda o: "Any Cause" if o == "Any" else f"{CAUSES[None if o == 'None' else o]} ({why[None if o == 'None' else o]})")]
    if hp and how:
        lists.append(("how", ["Any"] + [o for o, g in (("Good", True), ("Backfired", False)) if how[g]], lambda o: "Any Result" if o == "Any" else f"{o} ({how[o == 'Good']})"))
    ui.html(f"<style>@media (max-width: 1290px) {{ .st-key-{K._slug(key)} [data-testid='stHorizontalBlock'] {{ flex-wrap:wrap !important; gap:8px !important; }}"
            f" .st-key-{K._slug(key)} [data-testid='stHorizontalBlock'] > [data-testid='stColumn'] {{ min-width:0 !important; width:auto !important; flex:1 1 calc(50% - 8px) !important; }}"
            f" .st-key-{K._slug(key)} [data-testid='stColumn']:nth-child(3):not(:last-child) {{ flex-basis:calc(58% - 8px) !important; }} .st-key-{K._slug(key)} [data-testid='stColumn']:nth-child(4) {{ flex-basis:calc(42% - 8px) !important; }} }}</style>")
    got = {}
    with st.container(key=K._slug(key)):
        for c, (k, opts, fmt) in zip(st.columns([1.45 if k == "why" else 1 for k, _, _ in lists], gap="small"), lists):          # (the causes are the long ones)
            if st.session_state.get(f"{key}_{k}") not in opts:             # (a hill or a team without that player's changes)
                st.session_state[f"{key}_{k}"] = "Any"
            o = c.selectbox({"kind": "What sort", "who": "Moved by", "why": "What moved it", "how": "How it went"}[k], opts, key=f"{key}_{k}", format_func=fmt, label_visibility="collapsed")
            got[k] = None if o == "Any" else o
    out = [f for f in FL if (not got["kind"] or f["kind"] == got["kind"]) and (not got["who"] or f["by"] == got["who"]) and (not got["why"] or str(F.CAUSE_OF[f["why"]]) == got["why"])
           and (not got.get("how") or f.get("good") is (got["how"] == "Good"))]
    return out, got


def flip_picture(ff: list[dict], w_: dict, base: str) -> str:
    """Every flip between the same two spawns, on the callout map: the spawn it left (hollow), the arrow to the one it moved to, and
    whoever moved it, with their way there. base: see callout_map.html."""
    f = ff[0]
    side = lambda t: K.map_side(t) if w_["one"] else ("b" if t == f["team"] else "a")  # noqa: E731
    me = side(f["team"])
    old, new = w_["areas"][f["from"]], w_["areas"][f["to"]]
    who = [q for q in ff if q["by"]]
    tip_ = lambda q: ui.tip(q["by"], F.flip_words(q, w_["areas"])["cause"], f"{ui.mmss(q['t'])}{' · ' + w_['label'](q) if w_['label'](q) else ''}")  # noqa: E731
    dots = [(*q["push"], side(q["by_team"]), q.get("good") is not False, tip_(q)) for q in who if q["push"]]
    chips = [(old["at"][0], old["at"][1] - 21, short_area(old), me, False, ""), (new["at"][0], new["at"][1] - 21, short_area(new), me, True, "")]
    if len(who) <= 3:                                         # (few enough to name on the map)
        chips += [(q["push"][0], q["push"][1] + 17, q["by"], side(q["by_team"]), True, "") for q in who if q["push"]]
    hill = next((c for c in w_["hills"] if c["name"] == f.get("hill")), None)
    return K.CM.html(w_["a"], mode=w_["mode"], w=(640, 335), fs=(12, 9.5), hills=w_["hills"], rings=([(*hill["spot"], hill.get("r") or F.HILL_R, "ink")] if hill else []) + [(*old["at"], 13, me), (*new["at"], 13, me)],
                     routes=[(q["trail"], side(q["by_team"]), True) for q in who if len(q["trail"]) > 1], arrows=[(old["at"], new["at"], me, min(1, (len(ff) - 1) / 3))], dots=dots, chips=chips,
                     label=f"The spawn moving from {old['name']} to {new['name']}", base=base)


def short_area(a: dict) -> str:
    return a["name"].split(" (")[0]


def flip_key(w_: dict, backfired: bool = False, trail: bool = True) -> str:
    """What the marks on flip_picture are."""
    c, d = (M.ink, M.ink) if w_["one"] else (M.b, M.a)
    ring_ = f"<span style='display:inline-block; flex:none; width:11px; height:11px; border-radius:50%; border:2px solid {d}; background:{M.floor}; box-sizing:border-box'></span>"
    return K.map_foot(([(K.line_key(d), "Their way up")] if trail else []) + [(f"<span style='color:{c}; font-weight:700'>➜</span>", "Where the spawn moved")] + ([(ring_, "Backfired")] if backfired else []) + team_keys(w_))


def team_keys(w_: dict, f: dict | None = None) -> list:
    """Which color is which team: by name in one game, or for one flip (f)."""
    if not w_["one"] and not f:
        return []
    i = f["id"] if f else next(iter(w_["game"]))
    side = K.map_team() if w_["one"] else {f["team"]: M.b, "B" if f["team"] == "A" else "A": M.a}
    return [(K.dot_key(side[t]), w_["whose"]({"id": i, "team": t})) for t in ("A", "B")]


def in_order(L: list, w_: dict, t) -> list:
    """Changes or holds as they happened: game by game (the newest game first), and in time order in each."""
    at = {i: n for n, i in enumerate(w_["game"])}
    return sorted(L, key=lambda x: (at.get(x["id"], 0), t(x)))


def flips_view(FL, w_, when, picked, go) -> None:
    """Spawn Changes: which spawns moved to where, what moved them and whether that helped: one at a time at full width, the list of them
    folded away over it; then who moves spawns, and every change. go: a change's id -> its hidden button (its replay)."""
    areas, hp = w_["areas"], w_["hp"]
    by = defaultdict(list)
    for f in in_order(FL, w_, lambda f: f["t"]):
        by[(f["from"], f["to"])].append(f)
    top_ = list(by.items()) if w_["one"] or len(w_["game"]) == 1 else sorted(by.items(), key=lambda q: -len(q[1]))          # one game: as they happened; more: the usual ones first
    T = F.flip_tally(FL)
    n_k = Counter(f["kind"] for f in FL)
    if picked["who"]:
        v = T[picked["who"]]
        lead = [f"<b>{picked['who']}</b> moved <b>{many(v['n'], 'spawn')}</b>{' ' + when if when else ''}" + (f": {v['good']} good, {v['bad']} backfired." if hp and v["good"] + v["bad"] else ".")]
    elif any(picked.values()):
        lead = [f"<b>{many(len(FL), 'change')}</b> like that{' ' + when if when else ''}."]
    else:
        lead = [f"Spawns changed <b>{many(len(FL), 'time')}</b>{' ' + when if when else ''}: <b>{many(n_k['flip'], 'flip')}</b>"
                + "".join(f", {many(n_k[k], w)}" for k, w in (("deeper", "deeper spawn"), ("closer", "closer spawn"), ("shift", "shift")) if n_k[k]) + "."]
    base = f"fl-{K._slug(w_['mp'])}"
    items = []
    for (i, j), ff in top_:
        f = ff[0]; words = [F.flip_words(q, areas) for q in ff]
        got = [q for q in ff if q["by"]]
        good, bad = sum(q.get("good") is True for q in ff), sum(q.get("good") is False for q in ff)
        cause = words[0]["cause"] if len(ff) == 1 or not got else f"Moved by {_listed([q['by'] for q in got])}"
        kinds = Counter(x["kind"] for x in words).most_common(1)[0][0]
        went = " · ".join(x for x in (f"{good} good" if good else "", f"{bad} backfired" if bad else "") if x) if len(ff) > 1 else _went(f)
        at_ = lambda q: ui.mmss(q["t"]) + (f" {w_['label'](q)}" if w_["label"](q) else "")  # noqa: E731
        links = "".join(f"<a href='#' class='cbgo rp' {go(change_id(q))}><svg viewBox='0 0 10 10' aria-hidden='true'><path d='M1.5 .8v8.4L9 5z' fill='currentColor'/></svg>{'Replay ' if n == 0 else ''}{at_(q)}</a>" for n, q in enumerate(ff[:4]))
        items.append((f"{areas[i]['name']} → {areas[j]['name']}" + (f" ×{len(ff)}" if len(ff) > 1 else ""), " · ".join(x for x in (at_(f) if len(ff) == 1 else "", kinds) if x),
                      f"<span>{cause}.{' ' + words[0]['so'] if len(ff) == 1 else ''}</span>" + (f"<span style='color:{ui.MUTED}; font-size:13px'>{went}</span>" if went else ""),
                      K.tall(flip_picture(ff, w_, base), w_["mp"], 420) + f"<div class='rps'>{links}</div>" + flip_key(w_, bool(bad), any(len(q["trail"]) > 1 for q in got))))
    css = (f"<style>.rps {{ display:flex; flex-wrap:wrap; gap:8px; margin:14px 0 2px; }} .rps a.rp {{ display:inline-flex; align-items:center; gap:8px; min-height:36px; padding:0 14px; border:1px solid {ui.RULE2}; border-radius:2px; font-size:14px; font-weight:600;"
           f" color:{ui.INK} !important; text-decoration:none !important; font-variant-numeric:tabular-nums; }} .rps a.rp:hover, .rps a.rp:focus-visible {{ border-color:{ui.INK}; }} .rps svg {{ width:10px; height:10px; }}</style>")
    ui.html(css + K.read(lead) + intro("Flip: the other side of the hill, or the two teams swapping sides" if hp else "Flip: the other side of the map, or the two teams swapping sides",
                                       "Deeper: the same side, but further back", "Closer: the same side, but nearer" + (" the hill" if hp else ""), *(("Shift: the same side, about as far",) if n_k["shift"] else ()), *(("Backfired: it helped the other team",) if hp else ()))
            + K.CM.backdrop(w_["a"], base) + K.deck(items, f"flp-{base}", f"{len(items)} {when} {picked}"))
    rows = sorted(((p, v) for p, v in T.items() if v["n"]), key=lambda q: (-q[1]["n"], q[0]))
    if rows and not picked["who"]:
        t_ = rows[0][1]["n"]
        rr = [(p, [str(v["n"]), str(v["flips"]) if v["flips"] else "–"] + ([str(v["good"]) if v["good"] else "–", str(v["bad"]) if v["bad"] else "–"] if hp else []),
               ui.tip(p, f"{many(v['n'], 'spawn')} moved, {many(v['flips'], 'flip')}", f"{v['good']} helped their team, {v['bad']} backfired" if hp else "", f"First to come up at a new spawn {v['first']}×" if v["first"] else "", align="l"), v["n"] / t_, None) for p, v in rows]
        com = Counter(f["from"] for f in FL).most_common(6)
        why = Counter(F.CAUSE_OF[f["why"]] for f in FL); w_top = max(why.values())
        ui.html(K.callout_lists(["<div>" + K.callout_list("Why They Moved", ["Times"], [(CAUSES[c], [str(why[c])], ui.tip(CAUSES[c], CAUSE_TIPS[c], align="l"), why[c] / w_top, None) for c in CAUSES if why[c]], first="Cause")
                                 + "<div style='height:26px'></div>" + K.callout_list("Who Moves Spawns", ["Moved", "Flips"] + (["Good", "Backfired"] if hp else []), rr, first="Player") + "</div>",
                                 K.callout_list("Spawns That Get Moved", ["Times"], [(areas[i]["name"], [str(n)], None, n / com[0][1], None) for i, n in com])]))
    spk = not hp and any(f.get("spike") is not None for f in FL)
    body = []
    for f in in_order(FL, w_, lambda f: f["t"]):
        x = F.flip_words(f, areas); run = round(f["gain"]) if hp else 0
        body.append([ui.mmss(f["t"]), w_["whose"](f) + (f" · {w_['label'](f)}" if w_["label"](f) else ""), x["what"], x["kind"], x["cause"]] + ([f"{abs(run)}s {'closer' if run > 0 else 'further'}" if run else "Same", _went(f) or "–"] if hp else [])
                    + ([f"{round(100 * f['spike'])}%" if f.get("spike") is not None else "–"] if spk else []))
    ui.html("<div style='height:6px'></div>")
    with st.expander(f"See {'It' if len(FL) == 1 else f'All {len(FL)}'} in a Table"):
        ui.html(ui.table([("Time", "right"), ("Whose Spawn", "left"), ("Moved", "left"), ("Kind", "left"), ("Why", "left")] + ([("Run", "left"), ("For Who Did It", "left")] if hp else []) + ([("Spike", "right")] if spk else []), body, min_width=780))


def picker(ids: list, key: str, name: str, fmt) -> str:
    """A list to pick from with a button for the next one. Returns the one picked."""
    if st.session_state.get(key) not in ids:
        st.session_state[key] = ids[0]
    ui.html("<style>@media (max-width: 640px) { [class*='st-key-cbpk_'] [data-testid='stHorizontalBlock'] { flex-wrap:wrap !important; gap:8px !important; }"
            " [class*='st-key-cbpk_'] [data-testid='stHorizontalBlock'] > [data-testid='stColumn'] { min-width:0 !important; width:auto !important; flex:1 1 calc(50% - 8px) !important; }"
            " [class*='st-key-cbpk_'] [data-testid='stHorizontalBlock'] > [data-testid='stColumn']:first-child { flex-basis:100% !important; } }</style>")

    def step(d):
        st.session_state[key] = ids[(ids.index(st.session_state[key]) + d) % len(ids)] if st.session_state.get(key) in ids else ids[0]
    with st.container(key=f"cbpk_{K._slug(key)}"):                 # (on a phone: the list, and the two buttons side by side under it)
        c1, c2, c3 = st.columns([5, 1, 1], vertical_alignment="bottom", gap="small")
        with c1:
            i = st.selectbox(name, ids, key=key, label_visibility="collapsed", format_func=fmt)
        c2.button("Previous", key=f"{key}_pv", on_click=step, args=(-1,), disabled=len(ids) < 2, width="stretch")
        c3.button("Next", key=f"{key}_nx", on_click=step, args=(1,), disabled=len(ids) < 2, width="stretch")
    return i if i in ids else ids[0]


def video_link(w_: dict, i: str, t: float) -> str:
    vid = K.yt_id(K.data.vod_links().get(i))
    return (f"<div style='margin-top:14px; font-size:14px'><a href='https://www.youtube.com/watch?v={vid}&t={int(max(0, t))}s' target='_blank' rel='noopener' style='color:{ui.INK}; text-underline-offset:3px'>Watch It in the Video at {ui.mmss(t)}</a></div>"
            if vid else "")


def spawn_replay(FL, w_, key) -> None:
    """Spawn Replay: one spawn change played back on the map, in the steps that led to it."""
    areas = w_["areas"]
    FL = in_order(FL, w_, lambda f: f["t"])
    ids = [change_id(f) for f in FL]; at = dict(zip(ids, FL)); many_ = len({f["id"] for f in FL}) > 1

    def name(o):
        f = at[o]; x = F.flip_words(f, areas)
        return " · ".join(q for q in (re.sub(r"^Series (\d+) · Map ", r"S\1 M", w_["label"](f)) if many_ else "", f"{ui.mmss(f['t'])}  {x['what']}", x["kind"], f"by {f['by']}" if f["by"] else "") if q)          # (short, for a phone)
    ui.html("<div style='height:8px'></div>")
    f = at[picker(ids, key, "Spawn change", name)]
    m = w_["game"][f["id"]]; sc = F.flip_scene(m, f)
    hill = next((c for c in w_["hills"] if c["name"] == f.get("hill")), None)
    steps = [(max(0.0, round((t if t is not None else sc["t0"]) - sc["t0"], 2)), a, b) for t, a, b in F.change_steps(f, areas, w_["whose"](f))]
    side = lambda t: K.map_side(t) if w_["one"] else ("b" if t == f["team"] else "a")  # noqa: E731
    zone = F.SHUT_SEC if sc["old_shut"] or sc["new_shut"] else 0
    ui.html("<div style='height:12px'></div>")
    K.spawn_replay(w_["a"], sc, side, w_["hills"], hill, areas[f["from"]], areas[f["to"]], steps, f["team"], f["by"], f["player"], zone)
    ui.html(K.map_foot(team_keys(w_, f) + ([(dash_key(M.a if side(f["team"]) == "b" else M.b), f"{zone:.0f} seconds' sprint from a spawn: an enemy in here usually shuts it")] if zone else []) + [(K.cross_key(ui.INK), "Died")]
                       + ([(ring_key(M.grey), "Not on the minimap just then: where they probably were")] if ghosts(sc) else []))
            + video_link(w_, f["id"], sc["t0"]))


def ghosts(sc: dict) -> bool:
    return any(q[3] for p in sc["players"] for g in p["parts"] for q in g["pts"])


# ---------------------------------------------------------------- holding a spawn
@st.cache_data(show_spinner=False)
def _held(key: tuple, _ms: list, mp: str, mo: str, only, hill) -> dict:
    return F.holding(_ms, mp, mo, only=only, hill=hill)


def ms_key(ms: list[dict]) -> tuple:
    return tuple(sorted((m["id"], len(m["kills"]), sum(len(v) for v in m["pos"].values())) for m in ms))


def holding_view(ms, w_, mo, only, gk, tpick, names, key) -> None:
    """Holding Spawns: each time a team kept coming back on the side it held, played back with what made it hold; then who does that work, and what each
    spawn is worth to the team that has it."""
    hill = gk if w_["hp"] and gk != "ALL" else None
    H = _held(ms_key(ms), ms, w_["mp"], mo, only, hill)
    areas, hp = H["areas"], w_["hp"]
    held = in_order([h for h in H["holds"] if h["id"] in w_["game"] and tpick in ("ALL", h["team"]) and (h["edge"] is None or h["edge"] > -1)], w_, lambda h: h["t0"])
    ui.html(intro("Hold: a team coming back at the same place three or more times in a row" + (", closer to the hill than the other team." if hp else ".")))
    if not held:
        ui.html(ui.empty_box("No Holds Here Yet", "No team came back at one place three times in a row for this pick.", 12))
    else:
        ids = [f"{h['id']}|{h['team']}|{h['t0']:.1f}" for h in held]; at = dict(zip(ids, held)); many_ = len({h["id"] for h in held}) > 1

        def name(o):
            h = at[o]
            return " · ".join(q for q in (w_["label"](h) if many_ else "", f"{ui.mmss(h['t0'])}  {areas[h['area']]['name']}", f"{h['n']} spawns", h["hill"] or "", f"{h['pts']}–{h['against']}" if hp and h["pts"] is not None else "") if q)
        ui.html("<div style='height:8px'></div>")
        h = at[picker(ids, f"{key}_sp_hold_{w_['mp']}", "Hold", name)]
        m = w_["game"][h["id"]]; sc = F.hold_scene(m, h, areas)
        steps = [(min(max(0.0, round(t - sc["t0"], 2)), sc["secs"]), a, b) for t, a, b in F.hold_steps(h, areas)]
        side = lambda t: K.map_side(t) if w_["one"] else ("b" if t == h["team"] else "a")  # noqa: E731
        o = h["out"] if h["out"] and math.dist(areas[h["out"]["area"]]["at"], areas[h["area"]]["at"]) > 20 else None
        who = (h["block"] or h["anchor"] or {}).get("player")
        ui.html("<div style='height:12px'></div>")
        K.spawn_replay(w_["a"], sc, side, w_["hills"], next((c for c in w_["hills"] if c["name"] == h["hill"]), None), areas[h["area"]], areas[o["area"]] if o else None, steps, h["team"], by=who,
                       hold={"n": h["n"], "before": sum(t < sc["t0"] for t, _ in h["who"]), "out": f"{o['run']:.0f}s Out" if o and hp else ""})
        ui.html(K.map_foot(team_keys(w_, h) + [(K.cross_key(ui.INK), "Died"), (ring_key(M.b if side(h["team"]) == "b" else M.a), "Someone coming back in")] + ([("", "The last minute of it")] if sc["t0"] > h["t0"] else []) + ([(ring_key(M.grey), "Not on the minimap just then: where they probably were")] if ghosts(sc) else []))
                + video_link(w_, h["id"], sc["t0"]))
    P = {p: v for p, v in H["players"].items() if tpick == "ALL" or any(m["team"].get(p) == tpick for m in w_["game"].values())}
    if not any(v["back"] or v["stops"] or v["block"] for v in P.values()):
        return
    n_ = lambda v: max(v["maps"], 1)  # noqa: E731
    one_game = len(w_["game"]) == 1
    cols = (["block"] if hp else []) + ["back", "stops"]
    show = {"block": lambda v: ui.mmss(v["block"] / n_(v)), "back": lambda v: ui.mmss(v["back"] / n_(v)), "stops": lambda v: f"{v['stops'] / n_(v):.0f}" if one_game else f"{v['stops'] / n_(v):.1f}"}
    each = {p: P[p][cols[0]] / n_(P[p]) for p in P}; most = max(each.values()) or 1
    rows = [(p, [show[c](P[p]) for c in cols], ui.tip(p, *((f"{ui.mmss(P[p]['block'])} on a spawn the other team could have had",) if hp else ()), f"{ui.mmss(P[p]['back'])} as the one who stayed back", f"{P[p]['stops']} push{'es' if P[p]['stops'] != 1 else ''} stopped",
                                                      "" if one_game else f"In {many(P[p]['maps'], 'map')}", align="l"), each[p] / most, None) for p in sorted(P, key=lambda p: (-each[p], -P[p]["stops"], p))]
    ui.html(h2("Who Holds Spawns", right=from_maps(len(w_["game"]), "Game")) + intro(*(("Blocked: time on a closer spawn the other team could have had.",) if hp else ()), "Stayed Back: time as the last one near the spawn.",
                                                                                      "Stopped: enemies killed on their way into it." + ("" if one_game else " All per map."))
            + K.callout_lists([K.callout_list("Player", (["Blocked"] if hp else []) + ["Stayed Back", "Stopped"], rows, first="Player")], 20))
    spawn_worth(H, areas, hill, hp)


def spawn_worth(H: dict, areas: list[dict], hill: str | None, hp: bool) -> None:
    """What Each Spawn Is Worth: how well a team keeps each spawn, and in Hardpoint how the scoring went while it had it."""
    sa = sorted(((i, v["near"][0] + v["clear"][0], v["near"][1] + v["clear"][1], v) for i, v in H["stays_at"].items() if v["near"][1] + v["clear"][1] >= 4), key=lambda q: -q[1] / q[2])[:9]
    if not sa:
        return
    W = {i: (60 * a / s, 60 * b / s, s) for i, (s, a, b) in H["worth"].items() if s >= 30} if hp else {}
    near, clear = H["stays"]["near"], H["stays"]["clear"]
    lead = [f"With an enemy within {F.SHUT_SEC:.0f} seconds of it, a spawn was kept <b>{pc(near[0] / near[1])}</b> of the time. With nobody that close, <b>{pc(clear[0] / clear[1])}</b>."] if near[1] >= 8 and clear[1] >= 8 else []
    W = {i: v for i, v in W.items() if any(i == j for j, *_ in sa)}
    if len(W) >= 2:
        best, worst = max(W, key=lambda i: W[i][0] - W[i][1]), min(W, key=lambda i: W[i][0] - W[i][1])
        d = lambda i: W[i][0] - W[i][1]  # noqa: E731
        if d(best) >= 3 and d(worst) <= -3:
            lead.insert(0, f"Coming back at <b>{areas[best]['name']}</b>, a team outscored the other by <b>{d(best):.0f} points a minute</b>. Coming back at <b>{areas[worst]['name']}</b>, it was outscored by <b>{-d(worst):.0f}</b>.")
    sg = lambda v: f"{'+' if v > 0 else '−' if v < 0 else ''}{abs(v):.0f}"  # noqa: E731
    if hp:
        sa = sorted(sa, key=lambda q: -(W[q[0]][0] - W[q[0]][1]) if q[0] in W else 1e9)
    rows = [(areas[i]["name"], ([sg(round(W[i][0] - W[i][1])) if i in W else "–"] if hp else []) + [pc(k / n)] + ([f"{H['secs'][(i, hill)]:.0f}s"] if hill else []),
             ui.tip(areas[i]["name"], f"The next spawn came in there again {k} of {n} times", f"{v['near'][0]} of {v['near'][1]} with an enemy close" if v["near"][1] else "",
                    f"{W[i][0]:.0f} points a minute to the other team's {W[i][1]:.0f}, over {ui.mmss(W[i][2])}" if i in W else "", align="l"), (W[i][0] / ((W[i][0] + W[i][1]) or 1) if i in W else 0) if hp else k / n, None) for i, k, n, v in sa]
    ui.html(h2("What Each Spawn Is Worth") + K.read(lead) + intro(*(("Points: scored minus allowed, per minute, while a team was coming back there. The bar is its share of all the points.",) if hp else ()), "Kept: how often the next one back came up there again",
                                                                  *(("Run: seconds from there to the hill",) if hill else ()))
            + K.callout_lists([K.callout_list("Spawn", (["Points"] if hp else []) + ["Kept"] + (["Run"] if hill else []), rows, first="Spawn")], 20))


def spawn_sheet(every, mp) -> None:
    """Hardpoint: every hill and every spawn area of one map on one table."""
    groups = F.spawns([m for m in every if m["map"] == mp], mp, "HP")
    if not groups:
        ui.html(h2("Spawn Sheet") + ui.empty_box("Not Enough Spawns Yet", "It fills in once this map has a few more respawns on video.", 12))
        return
    areas = groups[0]["areas"]
    by = {g["key"]: Counter(s["area"] for s in g["spawns"] if s["area"] is not None) for g in groups}
    tot = Counter()
    for c in by.values():
        tot.update(c)
    art = K.CM.art(mp)
    hm = F.hill_map([m for m in every if m["map"] == mp and m["mode"] == "HP"], mp)
    nm_ = f"sh-{K._slug(mp)}"
    # each hill's name at the top of its column is a button: the map shows the one picked (P1 until one is)
    th = "".join(f"<th><label class='cb-shp'><input type='radio' name='{nm_}'><span>{g['key']}</span></label></th>" if art else f"<th>{g['key']}</th>" for g in groups)
    body = ""
    for r, (i, _) in enumerate(tot.most_common()):
        td = ""
        for q, g in enumerate(groups):
            c = by[g["key"]]; n = c[i]; all_ = sum(c.values()); top = max(c.values(), default=1)
            if not n:
                td += f"<td style='background:{ui.TRACK}; color:{ui.MUTED}'>·</td>"
                continue
            bg, fg = ui.shade(.12 + .88 * n / top)
            run = g["runs"].get(i)
            tp = ui.tip(f"{areas[i]['name']} · while {g['key']} is up", f"{n} of {many(all_, 'spawn')}", f"{statistics.median(run):.0f}s to the hill, typically" if run else "",
                        align="r" if q >= len(groups) / 2 else "l", below=r < 2)
            td += f"<td class='cb-tap cb-cellin' tabindex='0' style='background:{bg}; color:{fg}; animation-delay:{.05 + (r + q) * .03:.2f}s'>{pc(n / all_)}{tp}</td>"
        body += f"<tr><th class='l'>{areas[i]['name']}</th>{td}</tr>"
    foot_ = "".join(f"<td class='t'>{sum(by[g['key']].values())}</td>" for g in groups)
    maps = on = ""
    for q, g in enumerate(groups if art else []):
        c = by[g["key"]]; all_ = sum(c.values()); top = max(c.values(), default=1)
        hill = next((h for h in hm if h["name"] == g["key"]), None)
        marks = [(*areas[i]["at"], areas[i]["name"], pc(n / all_), (n / top) ** .5, *amount(n, top),
                  ui.tip(areas[i]["name"], f"{n} of {many(all_, 'spawn')} while {g['key']} is up", f"{statistics.median(g['runs'][i]):.0f}s to the hill, typically" if g["runs"].get(i) else "")) for i, n in c.most_common()]
        pic = K.CM.html(at_hills(art, hm), mode="HP", w=(620, 345), fs=(12, 9.5), hills=hm, marks=marks, nudge=True, rings=[(*hill["spot"], hill.get("r") or F.HILL_R, "ink")] if hill else (), label=f"Where teams spawn while {g['key']} is up on {mp}")
        maps += f"<div class='shm'>{K.pick_head('While ' + g['key'] + ' Is Up', many(all_, 'spawn'))}{K.tall(pic, mp)}</div>"
        pick = f".cb-shx:has(thead th:nth-child({q + 2}) input:checked)"
        first = ", .cb-shx:not(:has(thead input:checked))" if not q else ""
        dot = lambda t: f"{pick} {t}" + (f"{first} {t}" if first else "")  # noqa: E731, B023
        on += (f" {dot(f'.shm:nth-child({q + 1})')} {{ display:block; }}"
               f" {dot(f'thead th:nth-child({q + 2}) span')} {{ background:{ui.INK}; color:{ui.BG}; border-color:{ui.INK}; }}"
               f" {dot(f'tbody td:nth-child({q + 2}):not(.t)')} {{ box-shadow:-2px 0 0 {ui.INK}, 2px 0 0 {ui.INK}; }}")
    css = (f"<style>.cb-sh {{ width:100%; border-collapse:separate; border-spacing:4px 3px; table-layout:fixed; margin-top:18px; font-variant-numeric:tabular-nums; }} .cb-sh th {{ font-size:14px; font-weight:600; padding:0 0 6px; text-align:center; }}"
           " .cb-sh th.l { text-align:left; padding:0 8px 0 0; font-size:14.5px; line-height:1.2; overflow-wrap:anywhere; } .cb-sh td { text-align:center; padding:11px 0; font-size:14px; }"
           f" .cb-sh td.t {{ font-size:12px; color:{ui.MUTED}; padding:6px 0 0; }} .cb-sh th.t {{ text-align:left; font-size:12px; font-weight:400; color:{ui.MUTED}; padding:6px 0 0; }}"
           f" .cb-shp {{ position:relative; display:block; cursor:pointer; }} .cb-shp input {{ position:absolute; left:0; top:0; width:1px; height:1px; margin:0; opacity:0; pointer-events:none; }}"
           f" .cb-shp span {{ display:block; padding:7px 0; border:1px solid {ui.RULE2}; }} .cb-shp:hover span {{ border-color:{ui.INK}; }} .cb-shp:has(input:focus-visible) {{ outline:2px solid {ui.INK}; outline-offset:1px; }}"
           f" .cb-shx .cb-cm {{ margin-top:14px; }} .cb-shx .shm {{ display:none; }}{on}"
           " .cb-sh col.n { width:150px; } @media (max-width: 640px) { .cb-sh col.n { width:84px; } .cb-sh { border-spacing:3px 2px; } .cb-sh td { font-size:12.5px; padding:10px 0; } .cb-sh th.l { font-size:12.5px; } .cb-shp span { font-size:13px; padding:6px 0; } }</style>")
    ui.html(h2("Spawn Sheet", right=from_maps(groups[0]["n_games"], "Game"))
            + K.lists_css() + css + "<div class='cb-shx'>" + (f"<div class='cb-cm'>{maps}</div>" if art else "")
            + f"<table class='cb-sh'><colgroup><col class='n'></colgroup><thead><tr><th></th>{th}</tr></thead><tbody>{body}<tr><th class='t'>Spawns seen</th>{foot_}</tr></tbody></table></div>"
            + foot("Each column adds up to 100%, both teams together."))


# ---------------------------------------------------------------- Hardpoint: setting up, power spots, hill breaks
def hill_spots(kind: str, here, mp, hm, every_second) -> None:
    """Setting Up for the Next Hill ("su": the 12 seconds before it comes up) and Power Spots ("ps": while it's up), by
    callout first. every_second(hill, player): draws the full picture (a bubble for every spot a player spent a second at)."""
    su, art = kind == "su", K.CM.art(mp)
    rot = F.setups(here, mp) if su else F.power(here, mp)
    if not rot:
        return
    who_ = sorted({p for m in here for p in m["team"]})
    names = [c["name"] for c in hm]
    busy = Counter({n: 0 for n in names})
    for r in rot:
        busy[r["hill"]] += len(r["pts"]) if su else len(r["kills"])
    c1, c2 = head("Setting Up for the Next Hill" if su else "Power Spots", 2)
    with c1:
        hp_ = st.selectbox("Hill", names + ["ALL"], index=names.index(max(names, key=lambda n: busy[n])), key=f"frm_{kind}_hill_{mp}", label_visibility="collapsed", format_func=lambda o: "Every Hill" if o == "ALL" else f"Before {o}" if su else f"While {o} Is Up")
    with c2:
        wp = st.selectbox("Player", ["ALL"] + who_, key=f"frm_{kind}_who_{mp}", label_visibility="collapsed", format_func=lambda o: "Everyone" if o == "ALL" else o)
    ui.html(rule() + "<div style='height:16px'></div>")
    view = "all"
    if art:
        view = st.segmented_control("View", ["call"] + ([] if su else ["kills"]) + ["all"], default="call", required=True, key=f"frm_{kind}_view2_{mp}", label_visibility="collapsed",
                                    format_func={"call": "By Callout", "kills": "Every Kill", "all": "Every Second"}.get) or "call"
    if view == "all":
        every_second(hp_, wp)
        return
    a = at_hills(art, hm)
    here_ = [r for r in rot if hp_ in ("ALL", r["hill"])]
    if view == "kills":
        kk = [e for r in here_ for e in r["kills"] if wp in ("ALL", e["k"], e["v"])]
        ui.html(intro("Dot: where the killer stood.", f"×: where {'the other player' if wp == 'ALL' else 'they'} died."))
        fig, W, Hh = K.minimap(mp, "HP")
        ui.html("<div style='height:8px'></div>")
        K.hill_marks(fig, [c for c in hm if hp_ in ("ALL", c["name"])], alpha=.8)
        K.hill_marks(fig, [c for c in hm if hp_ not in ("ALL", c["name"])], alpha=.25)
        if wp == "ALL":
            K.fights_on_map(fig, kk, teams=len(here) == 1)
        else:
            K.player_fights(fig, kk, wp)
        plot(fig)
        n1 = {"A": here[0]["team_a"], "B": here[0]["team_b"]} if len(here) == 1 else None
        ui.html(K.map_foot((K.fight_keys(n1) if wp == "ALL" else [(K.dot_key(M.b), f"{wp}'s kills"), (K.cross_key(M.a), f"{wp}'s deaths")]) + [("", many(len(kk), "kill") if wp == "ALL" else f"{sum(e['k'] == wp for e in kk)} kills, {sum(e['v'] == wp for e in kk)} deaths")]))
        return
    where = "every hill" if hp_ == "ALL" else hp_
    held, turns = Counter(), defaultdict(set)          # Setting Up: every second there; Power Spots: the seconds stood still
    still, by_ = Counter(), defaultdict(Counter)
    for r in here_:
        mine = [p for p in r["pts"] if (su or p[4]) and wp in ("ALL", p[3])]
        for i, n in by_callout(a, [p[:2] for p in mine]).items():
            held[i] += n
        if su:
            still.update(by_callout(a, [p[:2] for p in mine if p[4]]))
            for q in {p[3] for p in mine}:
                for i, n in by_callout(a, [p[:2] for p in mine if p[3] == q]).items():
                    by_[i][q] += n
        for t in ("A", "B"):
            for i, n in by_callout(a, [p[:2] for p in mine if p[2] == t]).items():
                if n >= 2 and r["winner"]:
                    turns[i].add((r["id"], r["t0"], t, r["winner"] == t))
    nm = lambda i: K.spot_name(a, i)  # noqa: E731
    if su:
        won = lambda i: (sum(q[3] for q in turns[i]), len(turns[i]))  # noqa: E731
        best = held.most_common(1)
        lead = [f"Before <b>{hp_}</b> comes up, {'teams spend' if wp == 'ALL' else f'<b>{wp}</b> spends'} the most time at <b>{nm(best[0][0])}</b>."] if best and hp_ != "ALL" else []
        ui.html(K.read(lead) + intro(f"Where players are in the 12 seconds before {'a hill' if hp_ == 'ALL' else hp_} comes up, on it or within about 2 seconds' run of it.",
                                     "Time There: every second, moving or not.", "Held: the part of it spent standing still.",
                                     "Won It: how often their team went on to win the hill."))
        if not held:
            ui.html(ui.empty_box("Nobody Was Near It", f"{'No one was' if wp == 'ALL' else f'{wp} was not'} seen near this hill in the 12 seconds before it came up.", 12))
            return
        tip_ = lambda i, **kw: ui.tip(nm(i), f"{many(held[i], 'second')} there, {still[i]} of them standing still", " · ".join(f"{p} {n}s" for p, n in by_[i].most_common(6)) if wp == "ALL" else "",  # noqa: E731
                                      f"Won the hill {won(i)[0]} of {many(won(i)[1], 'time')} with someone there" if won(i)[1] else "", **kw)
        rows = [(nm(i), [f"{n}s", f"{still[i]}s" if still[i] else "–", f"{won(i)[0]} of {won(i)[1]}" if won(i)[1] else "–"], tip_(i, align="l"), n / best[0][1], None) for i, n in held.most_common()]
        lists = [K.callout_list("Setting Up At", ["Time There", "Held", "Won It"], the_rest(rows, 10, unit="s"))]
        marks = marks_of(a, held, lambda i: f"{held[i]}s", tip_)
        left = f"{many(sum(held.values()), 'second')} near {where}"
    else:
        k = Counter(); d = Counter()
        for r in here_:
            k.update(by_callout(a, [e["kat"][:2] for e in r["kills"] if e.get("kat") and wp in ("ALL", e["k"])]))
            d.update(by_callout(a, [e["vat"][:2] for e in r["kills"] if e.get("vat") and wp in ("ALL", e["v"])]))
        best = sorted(set(k) | {i for i, n in d.items()} | {i for i, n in held.items() if n >= 5}, key=lambda i: (-k[i], -held[i], d[i]))
        if not k:
            ui.html(ui.empty_box("No Kills Here Yet", "None were seen while this hill was up.", 12))
            return
        # on the hill or the ground right around it, or further off
        by_hill = lambda i: any(math.dist(a["spots"][i][2:], c["spot"]) <= (c.get("r") or F.HILL_R) + F.DUEL_PAD for c in hm if hp_ in ("ALL", c["name"]))  # noqa: E731
        close, far = [i for i in best if by_hill(i)], [i for i in best if not by_hill(i)]
        n_far, tot = sum(k[i] for i in far), sum(k.values())
        lead = [f"While <b>{hp_}</b> is up, the most kills come from <b>{nm(best[0])}</b>: {k[best[0]]} of {tot}."] if hp_ != "ALL" else []
        if hp_ != "ALL" and tot >= 8:
            lead.append(f"<b>{pc(n_far / tot)}</b> come from away from the hill.")
        ui.html(K.read(lead) + intro("Number: kills made from that spot.",
                                     "Held: seconds players stood still there, added up."))
        tip_ = lambda i, **kw: ui.tip(nm(i), f"{many(k[i], 'kill')} made from there, {many(d[i], 'death')} there", f"Held {held[i]} seconds", **kw)  # noqa: E731
        row = lambda L: the_rest([(nm(i), [str(k[i]), str(d[i]), f"{held[i]}s"], tip_(i, align="l"), k[i] / max(k.values()), None) for i in L], 9)  # noqa: E731
        lists = ([K.callout_list(f"{'At a Hill' if hp_ == 'ALL' else 'At ' + hp_} · {tot - n_far} kills", ["Kills", "Deaths", "Held"], row(close), none="None made from here.")] if close else []) + (
            [K.callout_list(f"{'Between Hills' if hp_ == 'ALL' else 'Elsewhere'} · {n_far} kills", ["Kills", "Deaths", "Held"], row(far))] if far else [])
        marks = marks_of(a, dict(k), lambda i: str(k[i]), tip_)
        left = f"{tot} kills while {where if hp_ != 'ALL' else 'a hill'} was up"
    hill = next((c for c in hm if c["name"] == hp_), None)
    pic = K.CM.html(a, mode="HP", w=(620, 345), fs=(12, 9.5), hills=hm, marks=marks, nudge=True, rings=[(*hill["spot"], hill.get("r") or F.HILL_R, "ink")] if hill else (), label=f"{'Setting up' if su else 'Power spots'} on {mp}")
    ui.html(K.callout_card(pic, mp, lists, left, from_maps(len(here), "Game")))


def hill_breaks(here, mp, hm, one, names) -> None:
    """Hills won back: which hills change hands, and where the kills that did it came from."""
    art = K.CM.art(mp)
    brk = F.breaks(here, mp)
    hn = {(m["id"], h["t0"]): (c["name"], h["winner"]) for c in hm for m, h in c["ups"]}
    c1, c2 = head("Hill Breaks", 2, widths=[1.5, 1, 1.6] if one else None)
    with c1:
        bp = st.selectbox("Hill", ["ALL"] + [c["name"] for c in hm], key=f"frm_brk_hill_{mp}", label_visibility="collapsed", format_func=lambda o: "Every Hill" if o == "ALL" else o)
    with c2:
        if one:
            tp = st.selectbox("Team", ["ALL", "A", "B"], key=f"frm_brk_team_{here[0]['id']}", label_visibility="collapsed", format_func=lambda o: "Both Teams" if o == "ALL" else names[o])
        else:
            tp = st.selectbox("Player", ["ALL"] + sorted({e["k"] for b in brk for e in b["kills"] if e["k"]}), key=f"frm_brk_who_{mp}", label_visibility="collapsed", format_func=lambda o: "Everyone" if o == "ALL" else o)
    every_ = [b for b in brk if (not one or tp in ("ALL", b["team"]))]
    B = [b for b in every_ if bp in ("ALL", hn.get((b["id"], b["t0"]), ("",))[0])]
    kk = [e for b in B for e in b["kills"] if one or tp in ("ALL", e["k"])]
    per = Counter(hn[(b["id"], b["t0"])][0] for b in every_ if (b["id"], b["t0"]) in hn)
    kept = Counter(hn[(b["id"], b["t0"])][0] for b in every_ if hn.get((b["id"], b["t0"]), ("", None))[1] == b["team"])
    ups = Counter(c["name"] for c in hm for _ in c["ups"])
    lead = []
    if bp == "ALL" and per and max(per.values()) > 1:
        most = max(per.values()); m_ = sorted(h for h, n in per.items() if n == most)
        lead = [f"<b>{' and '.join(m_)}</b> change{'s' if len(m_) == 1 else ''} hands the most: <b>{most} times</b>{' each' if len(m_) > 1 else ''}."] if len(m_) <= 2 else []
    ui.html(rule() + K.read(lead) + intro("Hills taken back from a team already scoring on them, and the kills in the 6 seconds before.",
                                          "Kept It: how often the team that broke it went on to win that hill."))
    view = "all"
    if art and kk:
        ui.html("<div style='height:6px'></div>")
        view = st.segmented_control("View", ["call", "all"], default="call", required=True, key=f"frm_brk_view_{mp}", label_visibility="collapsed", format_func={"call": "By Callout", "all": "Every Kill"}.get) or "call"
    hills_ = K.callout_list("Hill", ["Breaks", "Kept It"], [(h, [str(per[h]), f"{kept[h]} of {per[h]}" if per[h] else "—"],
                                                             ui.tip(h, f"Broken {many(per[h], 'time')} in {many(ups[h], 'rotation')}", f"The team that broke it won it {many(kept[h], 'time')}", align="l"), per[h] / max(max(per.values(), default=1), 1), None)
                                                            for h in (c["name"] for c in hm)])
    if view == "call":
        a = at_hills(art, hm)
        k = by_callout(a, [e["kat"][:2] for e in kk if e.get("kat")])
        nm = lambda i: K.spot_name(a, i)  # noqa: E731
        tip_ = lambda i, **kw: ui.tip(nm(i), f"{many(k[i], 'kill')} made from there to break a hill", **kw)  # noqa: E731
        top = max(k.values(), default=1)
        pic = K.CM.html(a, mode="HP", w=(620, 345), fs=(12, 9.5), hills=hm, marks=marks_of(a, dict(k), lambda i: str(k[i]), tip_), nudge=True, label=f"Where hill breaks come from on {mp}")
        ui.html(K.callout_card(pic, mp, [hills_, K.callout_list("Kills Came From", [], the_rest([(nm(i), [str(n)], tip_(i, align="l"), n / top, None) for i, n in k.most_common()], 7))],
                               f"{many(len(B), 'break')}, {many(len(kk), 'kill')}", from_maps(len(here), "Game")))
        return
    fig, W, Hh = K.minimap(mp, "HP")
    if fig is None:
        ui.html(K.no_map())
        return
    ui.html("<div style='height:8px'></div>")
    K.hill_marks(fig, [c for c in hm if bp in ("ALL", c["name"])], alpha=0.7)
    if bp != "ALL":
        K.hill_marks(fig, [c for c in hm if c["name"] != bp], alpha=0.3)
    K.fights_on_map(fig, kk, teams=one)
    plot(fig)
    ui.html(K.map_foot(K.fight_keys(names if one else None) + [("", f"{many(len(B), 'break')}, {many(len(kk), 'kill')}")]) + K.callout_lists([hills_]))


def spawn_traps(here, mp, mode, hm, one, names) -> None:
    """Players killed as they came back in: where, by whom, and how soon."""
    sk = sorted(F.spawn_kills(here, mp), key=lambda e: (e["id"], e["t"]))
    ui.html(h2("Spawn Traps", right=from_maps(len(here), "Game")) + intro("Players killed within 4 seconds of spawning: where they died (×) and where the killer was (●).",
                                                                        f"{many(len(sk), 'time')} in {'this game' if len(here) == 1 else 'these games'}." if sk else "None in these games."))
    fig, W, Hh = K.minimap(mp, mode)
    if fig is None or not sk:
        return
    K.fig_gap()
    if hm:
        K.hill_marks(fig, hm, alpha=0.7)
    K.fights_on_map(fig, sk, teams=one); plot(fig)
    ui.html(K.map_foot(K.fight_keys(names if one else None, "Where they died")))
    a = K.CM.art(mp)
    if not a:
        return
    a = at_hills(a, hm)
    where = lambda p: (lambda c: K.spot_name(a, next(iter(c))) if c else "—")(by_callout(a, [p[:2]]) if p else {})  # noqa: E731
    lab = {m["id"]: m["label"] for m in here}
    body = [[ui.mmss(e["t"]) + ("" if len(here) == 1 else f" · {lab.get(e['id']) or ''}"), {"v": e["v"], "w": 600}, where(e.get("vat")),
             f"{e['k'] or '—'}<span style='display:block; font-size:12px; color:{ui.MUTED}'>from {where(e.get('kat'))}</span>", f"{e['after']:.1f}s"] for e in sk]
    ui.html(sub("Every One", 30))
    ui.html(ui.table([("Time", "left"), ("Player", "left"), ("Caught At", "left"), ("Killed By", "left"), ("After", "right")], body, min_width=400, cls="cb-fit")
            + foot("After: how long they'd been back when they were killed."))


def rotation_panel(here, mp, strip, top=56) -> None:
    """Hardpoint: getting to each hill once it comes up: how often someone was there already, how long the run took the rest,
    and how often a player made it in time at all (killed for it counts as not). strip(values, lo, hi, colour, median): the row of dots."""
    st_ = F.rotation_states(here)
    rl = [dict(r, secs=r["run"] or 0.0) for r in st_ if r["state"] == "there" or r["run"] is not None]        # made it in one life
    if len(rl) < 10:
        return
    from cbl.stats import reads as R
    names = sorted({r["hill"] for r in rl}, key=lambda x: int(x[1:]) if x[1:].isdigit() else 99)
    hi, rows = 30, ""
    made = defaultdict(lambda: [0, 0])
    for r in st_:
        made[r["hill"]][1] += 1; made[r["hill"]][0] += r["state"] in ("there", "ontime")
    cols = "44px 104px minmax(0,1fr) 62px 72px"
    for nm in names:
        v = [r["secs"] for r in rl if r["hill"] == nm]
        run = [x for x in v if x > 0]
        md = statistics.median(run) if run else None
        tp = ui.tip(f"{nm} · {many(len(v), 'player')} got there", f"Already on it as it came up: {len(v) - len(run)}",
                    ("" if not run else f"The run, for the other: {md:.1f}s" if len(run) == 1 else f"The run, for the rest: {md:.1f}s typically, {min(run):.1f}s to {max(run):.1f}s"),
                    f"On it by {F.ROT_AFTER:.0f} seconds in: {made[nm][0]} of {made[nm][1]}, everyone counted", align="l")
        rows += (f"<div class='cb-tap fr-rt' tabindex='0' style='display:grid; grid-template-columns:{cols}; align-items:center; gap:14px; padding:10px 0; border-bottom:1px solid {ui.RULE}'>"
                 f"<span style='font-size:15px; font-weight:600'>{nm}</span><span class='al' style='font-size:14px; font-variant-numeric:tabular-nums'><b style='font-weight:600'>{len(v) - len(run)}</b> of {len(v)}</span>"
                 f"{strip(run, 0, hi, ui.BLUE, md) if run else '<span></span>'}<span class='cbn' style='font-size:18px; text-align:right'>{f'{md:.1f}s' if md is not None else '—'}</span>"
                 f"<span class='cbn' style='font-size:18px; text-align:right'>{ui.pct(made[nm][0] / made[nm][1]) if made[nm][1] else '—'}</span>{tp}</div>")
    lab = f"font-size:12px; color:{ui.MUTED}"
    hdr = (f"<div class='fr-rt' style='display:grid; grid-template-columns:{cols}; gap:14px; align-items:end; {lab}; padding-bottom:6px; border-bottom:1px solid {ui.STEEL}'><span>Hill</span><span>Already There</span>"
           "<span>The Run, for the Rest</span><span style='text-align:right'>Typical</span><span style='text-align:right'>On Time</span></div>")
    axis = ("<style>@media (max-width: 640px) { .fr-rt { grid-template-columns: 24px 48px minmax(0,1fr) 46px 40px !important; gap: 8px !important; } .fr-rt .cbn { font-size: 16px !important; white-space: nowrap; } }</style>"
            f"<div class='fr-rt' style='display:grid; grid-template-columns:{cols}; gap:14px; {lab}; margin-top:6px'><span></span><span></span><span style='display:flex; justify-content:space-between'>"
            + "".join(f"<span>{t}s</span>" for t in (0, 10, 20, 30)) + "</span><span></span><span></span></div>")
    per = defaultdict(list)
    for r in rl:
        if r["secs"] > 0:
            per[r["player"]].append(r["secs"])
    quick = sorted(((p, statistics.median(v)) for p, v in per.items()), key=lambda x: x[1])
    ui.html(h2("Rotations by Hill", right=from_maps(len(here), "Game"), top=top) + K.read(R.hill_rotation(rl))
            + K.defs(("Already There", "standing on the hill as it came up"), ("The Run", "everyone else's way there, a dot each; the tick is the typical one"),
                     ("On Time", f"on it within {F.ROT_AFTER:.0f} seconds, out of every player"))
            + f"<div style='margin-top:{FIG_TOP - 8}px'>{hdr}{rows}</div>{axis}" + (foot("Quickest runs: " + " · ".join(f"{p} {v:.1f}s ({len(per[p])})" for p, v in quick[:4]) + ".") if quick else ""))


# ---------------------------------------------------------------- Hijack: the Spike
def spike_lanes(every, here, mp, goal: str) -> None:
    """Spike carries by lane: which callout they crossed the middle of the map at, and how many of those scored."""
    a = K.CM.art(mp)
    L = F.spike_lanes(every, here, mp, a["spots"])
    goals = ["Alpha", "Bravo"] if goal == "ALL" else [goal]
    ui.html(intro("By the callout they crossed the middle of the map at.", "Blue: scored", "Orange: didn't score"))
    for n, gl in enumerate(goals):
        g = L.get(gl)
        if not g or not g["routes"]:
            continue
        nm = lambda i: K.spot_name(a, i)  # noqa: E731
        lanes = sorted(g["lanes"].items(), key=lambda q: (-q[1][0], -q[1][1]))
        never = max(((v[0], i) for i, v in lanes if not v[1]), default=None); sure = max(((v[1], v[0], i) for i, v in lanes if v[0] >= 2 and v[1] == v[0]), default=None)
        lead = ([f"Heading for the {gl} station, <b>{nm(never[1])}</b> has gone <b>0 for {never[0]}</b>."] if never and never[0] >= 3 else [])
        if sure and sure[1] >= 3:
            lead.append(f"<b>{nm(sure[2])}</b> has scored <b>all {sure[1]}</b>.")
        tip_ = lambda i, v, **kw: ui.tip(f"{nm(i)}, heading for {gl}", f"Scored {v[1]} of {many(v[0], 'carry')}", f"Carrier killed on {v[2]}" if v[2] else "", **kw)  # noqa: E731
        side = lambda v: "b" if v[1] * 2 >= v[0] else "a"  # noqa: E731
        cls = {i: f"ln{n}-{q}" for q, (i, _) in enumerate(lanes)}
        chips = [(*g["at"][i], f"{short(a, i)} · {v[1]} of {v[0]}", side(v), True, tip_(i, v), cls[i]) for i, v in lanes if v[0] >= 2 or len(lanes) <= 3]
        chips += [(x, y, s, "ink", s == gl, "") for s, (x, y) in K.stations(mp).items()]
        pic = K.CM.html(a, mode=None, w=(620, 345), fs=(12, 9.5), routes=[(p, "b" if ok else "a", False, cls.get(i, f"ln{n}-x")) for p, ok, i in g["routes"]], chips=chips, label=f"Spike lanes to the {gl} station on {mp}")
        rows = [(cls[i], nm(i), f"{v[1]} of {v[0]}", v[1] / v[0], M.b if side(v) == "b" else M.a) for i, v in lanes]
        if g["short"]:
            rows.append((f"ln{n}-x", "Never Got Halfway", f"{g['short_won']} of {g['short']}", g["short_won"] / g["short"], M.b if g["short_won"] * 2 >= g["short"] else M.a))
        said = f"{many(sum(v[0] for _, v in lanes), 'carry')} across the middle, {sum(v[1] for _, v in lanes)} scored"
        ui.html((f"<div style='height:{34 if n else 20}px'></div>" + sub(f"To the {gl} Station", 0) if len(goals) > 1 else "") + K.read(lead, top=10 if len(goals) > 1 else 14)
                + K.switches(f"<div class='cb-cm'>{K.pick_head(said)}{K.tall(pic, mp)}</div>", "Lanes", "Scored", rows)
                + (foot("Never got halfway: the carrier was stopped before the middle of the map, or picked the Spike up past it.") if g["short"] else ""))


def spike_drops(here, mp, cs, view: str) -> bool:
    """Where carriers die, or where the Spike gets picked up, by callout. False when there's nothing to show."""
    a = K.CM.art(mp)
    dead = view == "deaths"
    pts = [(c["drop"], c) for c in cs if c["drop"] and c["ended"] == "carrier killed"] if dead else [(c["pick"], c) for c in cs if c["pick"]]
    if not a or not pts:
        return False
    n = by_callout(a, [p[:2] for p, _ in pts])
    who = defaultdict(Counter)
    for p, c in pts:
        for i in by_callout(a, [p[:2]]):
            who[i][c["player"]] += 1
    nm = lambda i: K.spot_name(a, i)  # noqa: E731
    top = max(n.values())
    word = "carrier killed" if dead else "pick-up"
    tip_ = lambda i, **kw: ui.tip(nm(i), f"{n[i]} {'carriers killed' if dead else 'pick-ups'} there" if n[i] > 1 else f"1 {word} there", " · ".join(f"{p} {k}" for p, k in who[i].most_common(4)), **kw)  # noqa: E731
    tot = sum(n.values()); f1 = n.most_common(1)[0]
    lead = [f"<b>{f1[1]} of {tot}</b> {'carriers died' if dead else 'pick-ups were'} at <b>{nm(f1[0])}</b>."] if f1[1] > 1 and sum(v == f1[1] for v in n.values()) == 1 else []
    marks = [(*a["spots"][i][2:], short(a, i), str(v), (v / top) ** .5, *((M.a, M.on) if dead else amount(v, top)), tip_(i)) for i, v in n.items()]
    pic = K.CM.html(a, mode=None, w=(620, 345), fs=(12, 9.5), marks=marks, nudge=True, chips=[(x, y, s, "ink", False, "") for s, (x, y) in K.stations(mp).items()], label=f"{'Carrier deaths' if dead else 'Spike pick-ups'} on {mp}")
    ui.html(K.read(lead))
    ui.html(K.callout_card(pic, mp, [K.callout_list("Carriers Die At" if dead else "Picked Up At", [], the_rest([(nm(i), [str(v)], tip_(i, align="l"), v / top, M.a if dead else None) for i, v in n.most_common()], 9))],
                           f"{tot} {'carriers killed' if dead else 'pick-ups'}", from_maps(len(here), "Game")))
    return True


# ---------------------------------------------------------------- SnD
def first_blood_lists(mp, fb) -> None:
    """Under the First Bloods map: the callouts they're made from, and where the first player dies."""
    a = K.CM.art(mp)
    if not a or not fb:
        return
    nm = lambda i: K.spot_name(a, i)  # noqa: E731
    won = by_callout(a, [e["kat"][:2] for e in fb if e.get("kat") and e["won"]])
    k = by_callout(a, [e["kat"][:2] for e in fb if e.get("kat")]); d = by_callout(a, [e["vat"][:2] for e in fb if e.get("vat")])
    order = lambda c: sorted(c, key=lambda i: (-c[i], nm(i)))  # noqa: E731
    ui.html(K.callout_lists([
            K.callout_list("First Blood From", ["Kills", "Round Won"], [(nm(i), [str(k[i]), f"{won[i]} of {k[i]}"], ui.tip(nm(i), f"{many(k[i], 'first blood')} from there", f"Won {won[i]} of those rounds", align="l"), k[i] / max(k.values()), None) for i in order(k)][:8]),
            K.callout_list("First to Die At", ["Deaths"], [(nm(i), [str(d[i])], ui.tip(nm(i), f"The first player killed there {many(d[i], 'time')}", align="l"), d[i] / max(d.values()), M.a) for i in order(d)][:8])]))


def after_plant(here, every, mp, spx, spot_card) -> None:
    """After the Plant: where the planting team plays once the bomb is down, and where the other team comes to retake it from:
    each player's usual spot, the whole map by callout, or every round. spot_card(player's entry, hold): one player's own map."""
    from cbl.stats import reads as R
    art, pls = K.CM.art(mp), spx["plants"]
    when = statistics.median([p["t"] for p in pls]) if pls else 0
    ui.html(h2("After the Plant", right=from_maps(len(here), "Game")) + "<div style='height:14px'></div>")
    c0, c1 = st.columns([1, 1.12], vertical_alignment="center")
    c2, c3, c4 = st.columns(3, vertical_alignment="center")
    with c0:
        view = st.segmented_control("After the plant", ["hold", "retake"], default="hold", required=True, key=f"frm_post_{mp}", label_visibility="collapsed", format_func={"hold": "Holding the Plant", "retake": "Retaking"}.get) or "hold"
    hold = view == "hold"
    with c2:
        site = st.selectbox("Site", ["ALL"] + sorted({p["site"] for p in pls if p.get("site")}), key=f"frm_post_site_{mp}", label_visibility="collapsed", format_func=lambda o: "Both Sites" if o == "ALL" else f"Site {o}")
    every_ = F.retakes(here, mp)
    with c3:
        who = st.selectbox("Player", ["ALL"] + sorted({r["player"] for r in every_ if r["side"] == view}), key=f"frm_post_who_{mp}_{view}", label_visibility="collapsed", format_func=lambda o: "Everyone" if o == "ALL" else o)
    with c4:
        which = st.selectbox("Which", ["all", "won", "died"] if hold else ["all", "won"], key=f"frm_post_{'hold' if hold else 'retake'}_{mp}", label_visibility="collapsed",
                             format_func=({"all": "Every Hold", "won": "Successful Holds", "died": "Died Holding"} if hold else {"all": "Every Retake", "won": "Successful Retakes"}).get)
    show = "all"
    if art:
        with c1, st.container(horizontal=True, horizontal_alignment="right", key=f"cb_right_post_{mp}"):
            show = st.segmented_control("View", ["who", "call", "all"], default="who", required=True, key=f"frm_post_view_{mp}", label_visibility="collapsed", format_func={"who": "Usual Spots", "call": "By Callout", "all": "Every Round"}.get) or "who"
    rt = [r for r in every_ if r["side"] == view and site in ("ALL", r.get("site")) and who in ("ALL", r["player"]) and (which == "all" or which == "won" and r["won"] or which == "died" and r["died_at"])]
    if not rt:
        ui.html(ui.empty_box("Nothing Here Yet", "No round like that has been read on this map.", 12))
        return
    at_ = "" if site == "ALL" else f" at {site}"
    sites = spx["sites"]
    c = "a" if hold else "b"
    ringed = [(*xy, 30, "ink") for s_, xy in sites.items() if xy and site == s_]
    if show == "who":
        keep = {(r["player"], r["id"], r["round"]) for r in rt}
        op = R.after_plant(here, mp, view, None if site == "ALL" else site, R.spots_of(every, mp))
        if which != "all":
            for o in op:
                o["rounds"] = [q for q in o["rounds"] if (o["player"], q["id"], q["round"]) in keep]
            op = R.regroup(op, R.spots_of(every, mp))
        op = [o for o in op if who in ("ALL", o["player"])]
        ok = lambda o: R.settled(o, 3) and o["name"]  # noqa: E731
        set_ = sorted((o for o in op if ok(o)), key=lambda o: (-o["k"] / o["n"], -o["k"]))[:3]
        verb = "holds from " if hold else "comes from "
        says = [f"<b>{o['player']}</b> {'' if i else verb}{'from ' if i else ''}<b>{o['name']}</b> in <b>{'all ' + str(o['n']) if o['k'] == o['n'] else str(o['k']) + ' of ' + str(o['n'])}</b>{'' if i else ' rounds'}" for i, o in enumerate(set_)]
        lead = [f"Once it's down{at_}, " + (says[0] if len(says) == 1 else ", ".join(says[:-1]) + " and " + says[-1]) + "."] if says and who != "ALL" else []          # (with everyone on the map, the picture and the list say it)
        ui.html(K.read(lead) + intro((f"Where each player holds from after a plant{at_}: the spot they stayed at longest, each round." if hold else f"Where each player was when the bomb went down{at_}, before going in to retake it.") if who == "ALL"
                                     else (f"The spot {who} stayed at longest after each plant{at_}, a dot a round." if hold else f"Where {who} was when the bomb went down{at_}, and the way in, a line a round."),
                                     "Set Spot: three rounds or more there, and at least six in ten."))
        if who == "ALL":
            chips = [(*o["at"], f"{o['player']}, {'all ' + str(o['n']) if o['k'] == o['n'] and o['n'] > 1 else str(o['k']) + ' of ' + str(o['n'])}", c, bool(ok(o)),
                      ui.tip(f"{o['player']} · {o['name'] or 'Usual spot'}", f"{o['k']} of {many(o['n'], 'round')}, won {o['won']}", f"Also {', '.join(f'{x} ({n})' for x, n in o['other'][:3])}" if o["other"] else ""), f"pw{i}") for i, o in enumerate(op)]
            col = M.a if hold else M.b
            pic = K.CM.html(art, mode="SND", w=(669, 361), fs=(12, 9.5), sites=sites, rings=ringed, chips=chips, label=f"{'Holding the plant' if hold else 'Retaking'} on {mp}")
            box = lambda on: f"<span style='display:inline-block; flex:none; width:16px; height:11px; border:1.5px solid {col}; background:{col if on else M.halo}; box-sizing:border-box'></span>"  # noqa: E731
            ui.html(K.switches(f"<div class='cb-cm'>{K.tall(pic, mp)}</div>" + K.map_foot([(box(True), "Set spot"), (box(False), "Usual spot, not settled yet"), ("", "Rounds there, of the rounds seen")]), "Player and Spot", "Rounds",
                               [(f"pw{i}", f"{o['player']} <span style='color:{ui.MUTED}; font-size:.9em'>{o['name'] or 'No callout'}</span>", f"{o['k']} of {o['n']}", o["k"] / o["n"], col) for i, o in enumerate(op)]))
        elif op:
            spot_card(op[0], hold)
        return
    if show == "call":
        nm = lambda i: K.spot_name(art, i)  # noqa: E731
        sec, seen, names_ = Counter(), defaultdict(list), defaultdict(Counter)
        for r in rt:
            c_ = Counter()
            if hold:
                for x, y, s_ in r["holds"]:
                    for i in by_callout(art, [(x, y)]):
                        c_[i] += s_
            else:
                c_ = by_callout(art, [r["pts"][0][:2]])
            for i, s_ in c_.items():
                sec[i] += s_; seen[i].append(r["won"]); names_[i][r["player"]] += 1
        if not sec:
            ui.html(ui.empty_box("Nobody Settled", f"Nobody stayed anywhere for {F.HOLD_SEC:.0f} seconds in these rounds.", 12))
            return
        top = max(sec.values()); b1 = sec.most_common(1)[0][0]
        lead = [f"The plant{at_} is held longest from <b>{nm(b1)}</b>: <b>{sec[b1]:.0f} seconds</b>, {sum(seen[b1])} of {many(len(seen[b1]), 'round')} won."] if hold else [f"Most retakes{at_} start from <b>{nm(b1)}</b>: <b>{int(sec[b1])} of {int(sum(sec.values()))}</b>."] if sec[b1] > 1 else []
        tip_ = lambda i, **kw: ui.tip(nm(i), f"Held for {sec[i]:.0f} seconds in all" if hold else f"{many(int(sec[i]), 'player')} came from there", f"Their team won {sum(seen[i])} of {len(seen[i])}", " · ".join(f"{p} {n}" for p, n in names_[i].most_common(4)), **kw)  # noqa: E731
        ui.html(K.read(lead) + intro(f"Where the bomb gets held from{at_}. The number is the seconds players stayed there, {F.HOLD_SEC:.0f} or more at a time, added up." if hold else f"Where retaking players were when the bomb went down{at_}. The number is how many."))
        pic = K.CM.html(art, mode="SND", w=(620, 345), fs=(12, 9.5), sites=sites, rings=ringed, marks=marks_of(art, dict(sec), lambda i: f"{sec[i]:.0f}s" if hold else str(int(sec[i])), tip_), nudge=True, label=f"After the plant on {mp}")
        rows = [(nm(i), [f"{s_:.0f}s" if hold else str(int(s_)), f"{sum(seen[i])} of {len(seen[i])}"], tip_(i, align="l"), s_ / top, None) for i, s_ in sec.most_common()]
        ui.html(K.callout_card(pic, mp, [K.callout_list("Held From" if hold else "Retaken From", ["Held" if hold else "Players", "Round Won"], the_rest(rows, 10, unit="s" if hold else ""))], many(len({(r['id'], r['round']) for r in rt}), "plant"), ""))
        return
    fig, W, Hh = K.minimap(mp, "SND")
    if fig is None:
        ui.html(K.no_map())
        return
    if hold:
        hs = [(x, y, s_, r) for r in rt for x, y, s_ in r["holds"]]
        big = max((q[2] for q in hs), default=1)
        for won in (False, True):
            q_ = [q for q in hs if bool(q[3]["won"]) == won]
            if q_:
                fig.add_scatter(x=[q[0] for q in q_], y=[q[1] for q in q_], mode="markers", showlegend=False, hoverinfo="text",
                                hovertext=[f"{q[3]['player']} held here {q[2]:.0f}s<br>Round {q[3]['round']} {'won' if won else 'lost'}" for q in q_],
                                marker=dict(size=[9 + 15 * (q[2] / big) ** .5 for q in q_], color=M.a if won else ui.rgba(M.a, .18), line=dict(width=2, color=M.halo if won else M.a), opacity=.92))
        dd = [r for r in rt if r["died_at"]]
        K.dots(fig, [r["died_at"] for r in dd], M.grey, [f"{r['player']} died holding, round {r['round']}" for r in dd], size=9, symbol="x-thin")
        ui.html(intro(f"Circle: a spot a player stayed for {F.HOLD_SEC:.0f} seconds or more. Bigger is longer."))
        ring = lambda on: f"<span style='display:inline-block; flex:none; width:12px; height:12px; border-radius:50%; border:2px solid {M.a}; background:{M.a if on else ui.rgba(M.a, .18)}; box-sizing:border-box'></span>"  # noqa: E731
        keys_ = [(ring(True), "Round won"), (ring(False), "Round lost"), (K.cross_key(M.grey), "Died holding"), ("", many(len(hs), "hold"))]
    else:
        rr = [r for r in rt if len(r["pts"]) >= 2]
        for r in rr:
            r["tip"] = f"{r['player']} · round {r['round']}"; r["end_tip"] = ("died" if r["died_at"] else "end of the round") + (", won it" if r["won"] else ", lost it")
        K.draw_routes(fig, rr, lambda r, i: M.b if r["won"] else M.grey, end_of=lambda r: "x" if r["died_at"] else "dot", width=2)
        ui.html(intro("Open Circle: where they were when the bomb went down."))
        keys_ = [(K.line_key(M.b), "Round won"), (K.line_key(M.grey), "Round lost"), (K.cross_key(ui.INK), "Died retaking"), (K.dot_key(ui.INK), "Round over"), ("", many(len(rr), "route"))]
    K.site_marks(fig, sites)
    K.fig_gap(); plot(fig)
    ui.html(K.map_foot(keys_))
