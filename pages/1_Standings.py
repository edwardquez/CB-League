"""Standings: rankings by stat, overall and per mode, and the season they came from, series by series."""
import streamlit as st

from cbl import data
from cbl.ui import live, page, styles as ui

page.start("Standings")
season = page.header("Standings")
e = data.engine(page.title_id(season))
if e.empty:
    ui.splash(f"No {data.titles().get(season, {}).get('name', '')} games yet", "Standings fill in after the first series is entered.", "Everyone's tied for first")
    page.stop()

MODES = [m for m in ["HP", "SND", "OVL", "HJ"] if m in set(e.pm["mode"])]
NAMES = {"ALL": "Overall", "HP": "Hardpoint", "SND": "SnD", "OVL": "Overload", "HJ": "Hijack"}
LONG = {"ALL": "All modes", "HP": "Hardpoint", "SND": "Search and Destroy", "OVL": "Overload", "HJ": "Hijack"}
scope = st.segmented_control("Mode", ["ALL"] + MODES, default="ALL", format_func=NAMES.get, required=True, key="st_scope",
                             label_visibility="collapsed") or "ALL"
t = e.standings(None if scope == "ALL" else scope)

si = lambda v: ("+" if v > 0 else "−" if v < 0 else "") + f"{abs(int(v))}"  # noqa: E731
BASE = [("mar", "MAR", "Maps Above Replacement", "Map wins a player added over a fill-in, summed across every map in this view.", ui.sg),
        ("mpm", "MAR / Map", "MAR per Map", "Average map wins added per map played. Fairer for players with fewer maps.", lambda v: ui.sg(v, 2)),
        ("kd", "K/D", "Kill/Death Ratio", "Total kills divided by total deaths.", lambda v: f"{v:.2f}"),
        ("pm", "+/-", "Plus/Minus", "Total kills minus total deaths.", si),
        ("kpm", "Kills / Map", "Kills per Map", "Average kills per map.", lambda v: f"{v:.1f}"),
        ("dmg", "Damage / Map", "Damage per Map", "Average damage dealt per map.", ui.n0),
        ("wp", "Win %", "Map Win Percentage", "Share of maps won.", ui.pct),
        ("stk", "Best Streak", "Longest Streak", "Highest kill streak in a single map.", lambda v: f"{int(v)}")]
EXTRA = {"HP": [("hill", "Hill Time", "Hill Time per Map", "Average seconds spent in the hardpoint per map.", ui.mmss),
                ("cont", "Contested", "Contested Hill Time per Map", "Average time on the hill while an enemy was on it too, so nobody scored. Not part of Hill Time.", ui.mmss),
                ("obj", "Obj Kills", "Objective Kills per Map", "Average kills on or around the hill per map.", lambda v: f"{v:.1f}")],
         "SND": [("fb", "First Bloods", "First Bloods", "Times this player got the first kill of a round.", lambda v: f"{int(v)}"),
                 ("fd", "First Deaths", "First Deaths", "Times this player died first in a round. Lower is better.", lambda v: f"{int(v)}", True),
                 ("pl", "Plants", "Bomb Plants", "Bombs planted.", lambda v: f"{int(v)}"),
                 ("df", "Defuses", "Bomb Defuses", "Bombs defused.", lambda v: f"{int(v)}"),
                 ("kpr", "Kills / Round", "Kills per Round", "Kills over every round played. Fairer than kills per map: a map can be 6 rounds or 11.", lambda v: f"{v:.2f}"),
                 ("dpr", "Damage / Round", "Damage per Round", "Damage over every round played.", ui.n0)],
         "OVL": [("ovl", "Overloads", "Overloads", "Overloads scored.", lambda v: f"{int(v)}"),
                 ("ck", "Carrier Kills", "Carrier Kills", "Kills on the enemy carrier.", lambda v: f"{int(v)}")],
         "HJ": [("data", "Data / Map", "Data Uploaded per Map", "Average points a player's plants uploaded for their team per map: 30 for a dunk, "
                 "15 for a remote plant, then up to 30 more while the Spike stays planted.", lambda v: f"{v:.0f}"),
                ("hjp", "Plants", "Data Spike Plants", "Data Spikes planted at the enemy Comm Station: dunks plus remote plants.", lambda v: f"{int(v)}"),
                ("dk", "Dunks", "Dunks", "Spikes carried into the enemy Comm Station on foot. Worth 30 points straight away.", lambda v: f"{int(v)}"),
                ("rp", "Remote Plants", "Remote Plants", "Spikes thrown onto the enemy Comm Station from range. Worth 15 points straight away.",
                 lambda v: f"{int(v)}"),
                ("itc", "Interceptions", "Interceptions", "Enemy throws caught or shot out of the air, taking the Spike away mid-pass.",
                 lambda v: f"{int(v)}"),
                ("pas", "Passes", "Passes", "Passes the game counted: caught by a teammate, not picked up off the floor.", lambda v: f"{int(v)}")]}
FIN = [("fin", "Finishing", "Finishing · Kills Above Expected", "Kills per map beyond what the player’s damage usually turns "
        "into. Positive means they finish their fights; negative means teammates often get the kill. A tendency more than a fixed trait.",
        lambda v: ui.sg(v, 2))]
EXTRA[scope] = [x for x in EXTRA.get(scope, []) if t[x[0]].fillna(0).ne(0).any()]          # (not a stat nobody has yet)
defs = BASE + EXTRA[scope] + (FIN if "fin" in t else [])
keys = [d[0] for d in defs]
stat = st.pills("Stat", keys, default="mar", format_func=lambda k: next(d[1] for d in defs if d[0] == k), required=True, key="st_stat",
                label_visibility="collapsed") or "mar"
if stat not in keys:
    stat = "mar"
d = next(x for x in defs if x[0] == stat)
low = len(d) > 5 and d[5]
min_maps = 10 if scope == "ALL" else 5

rows = t.dropna(subset=[stat]).sort_values(stat, ascending=low)
vals = rows[stat]; hi = max(vals.abs().max(), 1e-4)
html = ""
prev, prank = None, 0
for i, (p, r) in enumerate(rows.iterrows()):
    v = r[stat]; rank = prank if v == prev else i + 1; prev, prank = v, rank
    tied = (vals == v).sum() > 1
    frac = (vals.min() / max(v, 1e-4)) if low else max(v, 0) / hi
    color = ui.BLUE if i == 0 else (ui.RULE if (v < 0 and not low) else ui.STEEL)
    small = ui.small_sample() if r.n < min_maps else ""
    tp = ui.tip(f"{p}: {d[4](v)}", f"{'T' if tied else '#'}{rank} of {len(rows)} · {int(r.n)} maps",
                "Small sample" if r.n < min_maps else "", align="l")
    top = i == 0; last = i == len(rows) - 1
    html += (f"<div class='cb-tap cb-row cb-lb' tabindex='0' style='display:grid; grid-template-columns:44px minmax(0,220px) minmax(0,1fr) 84px; "
             f"align-items:center; gap:12px; min-height:{64 if top else 52}px; border-bottom:{'0' if last else '1px solid ' + ui.RULE}'>"
             f"<span style='font-size:13px; color:{ui.MUTED}'>{'T' if tied else '#'}{rank}</span>"
             f"<span class='cb-lbn' style='font-size:{18 if top else 16}px; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis'>{p}{small}</span>"
             f"<div style='height:{6 if top else 4}px'><div class='cb-grow' style='height:100%; width:{max(frac * 100, 1):.1f}%; background:{color}; "
             f"animation-delay:{min(i, 12) * .05:.2f}s'></div></div>"
             f"<span class='cbn {'cb-lbtop' if top else ''}' data-cud='{.05 * i:.2f}' style='text-align:right; font-size:{28 if top else 17}px; font-weight:{300 if top else 500}; color:{ui.BLUE if top else ui.INK}; "
             f"font-variant-numeric:tabular-nums'>{d[4](v)}</span>{tp}</div>")
html = (f"<div class='cb-fig' style='margin-top:18px'>{html}</div>"
        + "<style>@media (max-width: 640px) { .cb-lb { grid-template-columns: 30px minmax(0,104px) minmax(0,1fr) 72px !important; }"
          " .cb-lbtop { font-size: 22px !important; } .cb-lbn { white-space: normal !important; } }</style>")


# ---- the same ranking as it stood after every series: the page's script plays it, and that list is what shows without it
F = {"mar": "sg1", "mpm": "sg2", "kd": "f2", "pm": "si", "kpm": "f1", "dmg": "n0", "wp": "pc", "stk": "i", "hill": "ms", "obj": "f1", "cont": "ms", "kpr": "f2", "dpr": "n0", "data": "n0", "fin": "sg2"}
CMP = ["mar", "mpm", "kd", "kpm", "dmg", "wp", "stk"] + [x[0] for x in EXTRA.get(scope, []) if x[0] != "hjp"]
if stat not in CMP:
    CMP.append(stat)
by = e.standings_by_series(None if scope == "ALL" else scope)
several = e.series["title"].nunique() > 1
short = {t_["_id"]: t_.get("short") or t_["_id"] for t_ in data.titles().values()} if several else {}
steps, snaps = [], []
for s_, tb in by:
    n_ = int(s_["series_no"]); d_ = s_["date"]
    steps.append({"n": str(n_), "full": (f"{short.get(s_['title'], s_['title'])} " if several else "") + f"Series {n_}", "d": f"{d_.strftime('%b')} {d_.day}" + (f", {d_.year}" if several else ""),
                  "A": list(s_["team_a"]), "B": list(s_["team_b"]), "a": int(s_["wins_a"]), "b": int(s_["wins_b"]), "win": s_["winner"] if s_["winner"] in ("A", "B") else ""})
    snaps.append({p: {k: round(float(r[k]), 4) for k in dict.fromkeys(["n", "w"] + CMP) if k in r and r[k] == r[k] and r[k] is not None} for p, r in (tb.iterrows() if len(tb) else ())})
order = list(rows.index) + [p for p in t.index if p not in rows.index]
ui.html("<div style='margin-top:30px; display:flex; align-items:baseline; justify-content:space-between; gap:4px 16px; flex-wrap:wrap; border-bottom:2px solid " + ui.INK + "; padding-bottom:8px'>"
        f"<div role='heading' class='cb-h2' style='margin:0; font-weight:300; font-size:34px; letter-spacing:-0.5px'>{d[2]}</div>"
        f"<span style='font-size:13px; color:{ui.MUTED}'>{LONG[scope]}</span></div>" + ui.note(d[3], 10, 14)
        + live.race({"season": str(season), "players": order, "steps": steps, "snaps": snaps, "stat": stat, "sel": order[:2], "least": min_maps, "cmp": ["n"] + CMP,
                     "stats": {x[0]: {"l": x[1], "f": F.get(x[0], "i"), "low": bool(len(x) > 5 and x[5])} for x in defs if x[0] in CMP}}, html, key="standings"))

# full table (Hijack's plants are left out here: they're just dunks plus remote plants, which both have columns;
# remote plants and interceptions get their short scoreboard names so the table fits)
TBL = [x for x in EXTRA.get(scope, []) if x[0] != "hjp"]
cols = [("Player", "left"), ("Maps", "right"), ("W-L", "right"), ("MAR", "right"), ("MAR/map", "right"), ("K/D", "right"),
        ("+/-", "right"), ("K/map", "right"), ("Dmg/map", "right")] + [({"rp": "Remote", "itc": "Int", "kpr": "K/round", "dpr": "Dmg/round"}.get(x[0], x[1]), "right") for x in TBL]
src = [("p", None), ("n", None), ("wl", "wp"), ("mar", "mar"), ("mpm", "mpm"), ("kd", "kd"), ("pm", "pm"), ("kpm", "kpm"), ("dmg", "dmg")] + \
      [(x[0], x[0]) for x in TBL]
fmt = {"mar": ui.sg, "mpm": lambda v: ui.sg(v, 2), "kd": lambda v: f"{v:.2f}", "pm": si, "kpm": lambda v: f"{v:.1f}", "dmg": ui.n0}
fmt.update({x[0]: x[4] for x in EXTRA.get(scope, [])})
lows = {x[0] for x in EXTRA.get(scope, []) if len(x) > 5 and x[5]}
body = []
for p, r in t.sort_values("mar", ascending=False).iterrows():
    faded = r.n < min_maps; row = []
    for (k, heat), (lab, al) in zip(src, cols):
        if k == "p":
            row.append({"v": p, "w": 600}); continue
        if k == "n":
            row.append(str(int(r.n))); continue
        v = f"{int(r.w)}-{int(r.n - r.w)}" if k == "wl" else fmt[k](r[k]) if not (r[k] != r[k]) else "—"
        cell = {"v": v, "w": 600 if k == "mar" else 400}
        if heat and r[heat] == r[heat]:
            col = t[heat].dropna(); fr = (col.rank(method="average")[p] - 1) / max(len(col) - 1, 1)
            if heat in lows:
                fr = 1 - fr
            cell["bg"], cell["fg"] = ui.shade(fr, faded)
        row.append(cell)
    body.append(row)
ui.html("<div style='height:28px'></div>")
c1, c2 = st.columns([3, 1], vertical_alignment="center")
with c1:
    ui.html("<style>@media (max-width: 640px) { .st-ft { padding-bottom: 10px; } }</style><div class='cb-by st-ft'>" + ui.label(f"Full table · {LONG[scope]} · the whole season" if season not in (None, "ALL") else f"Full table · {LONG[scope]}") + "</div>")
with c2:
    st.download_button("Download CSV", t.round(3).to_csv().encode(), file_name=f"standings_{season}_{scope}.csv", mime="text/csv",
                       width="stretch")
ui.html("<div style='margin-top:4px'>" + ui.table_pc(cols, body, [0, 2, 3, 5], f"stfull_{scope}", min_width=860 if scope in ("HJ", "SND") else 760, cell_pad="9px 8px") + "</div>"
        + ui.legend([("".join(ui.swatch(c, 14, 12) for c in ui.pal()["ramp"]), "Lowest → highest"),
                     (ui.swatch(ui.mix(ui.ramp(.5), ui.BG, .65)), f"Faded: fewer than {min_maps} maps")])
        + ui.note("Shaded by rank: " + ui.better() + "." + (" Lower is better for First Deaths." if lows else ""), 6, 12))