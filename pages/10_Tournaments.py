"""Tournaments: set one up, run the bracket, enter maps, and see 2v2 stats.

Tournament games live in their own collections (cbl/db.py), so they never reach the Series Log or any
regular stat. Viewing is open to everyone; creating a tournament and entering results needs the
Scorekeeper password (or practice mode, which works on a private copy just like the Scorekeeper's).
"""
from __future__ import annotations

import datetime as dt
import hmac
import math
import random
from html import escape

import pandas as pd
import streamlit as st

from cbl import data, tourney as T
from cbl.db import is_preview
from cbl.config import STAT_LABELS
from cbl.stats import film as F
from cbl.ui import embed, film_kit as K, find, map_entry as me, page, styles as ui, tourney_view as V

STAT_KEYS = list(STAT_LABELS)

page.start("Tournaments")
ss = st.session_state
TEAMC = [ui.BLUE, "#8C5A3C", "#4F6B3A", "#6B4E71", "#2E6F6A", "#9A7B3C", "#7A4450", "#3F5A7A",
         "#5A6B2E", "#7B5A8C", "#2F5D50", "#8A6A2F", "#5C4A3F", "#3E6B7A", "#6E3F55", "#4A4F7A"]
if ui.is_dark():   # on the dark page the team colours are lifted so they read, and take dark text
    TEAMC = [TEAMC[0]] + [ui.mix(c, "#FFFFFF", .42) for c in TEAMC[1:]]
MINMAPS = 3                          # fewer maps than this: shown in grey, not shaded or ranked
MODEN, SHORT = me.MODEN, me.SHORT

ui.html(f"""<style>
.st-key-tn_head {{ background: {ui.PANEL}; padding: 16px 18px 20px !important; }}
.st-key-tn_head [data-testid="stMarkdownContainer"] {{ margin-bottom: 0 !important; }}
[class*="st-key-tnfmt_"] [data-testid="stMarkdownContainer"] {{ margin-bottom: 0 !important; }}
[class*="st-key-tnfmt_"] {{ position: relative; gap: 0 !important; }}
[class*="st-key-tnfmt_"] [data-testid="stElementContainer"]:has(button) {{ position: absolute; inset: 0; z-index: 3; margin: 0; }}
[class*="st-key-tnfmt_"] [data-testid="stElementContainer"]:has(button) > div, [class*="st-key-tnfmt_"] .stButton {{ height: 100%; }}
[class*="st-key-tnfmt_"] [data-testid="stElementContainer"]:has(button) {{ width: 100% !important; }}
[class*="st-key-tnfmt_"] button {{ width: 100%; height: 100% !important; opacity: 0; }}
.st-key-tn_roster {{ gap: 6px !important; }}
.st-key-tn_roster button {{ min-height: 44px; padding: 0 14px; }}
[class*="st-key-tn_seedrow_"] button {{ min-height: 36px; padding: 0 10px; }}
</style>""" + me.css())


# ===================================================================== access
def secret_pw():
    try:
        return st.secrets["scorekeeper"]["password"]
    except Exception:
        return None


def cb_practice(on):
    if on:
        data.start_practice()
    else:
        data.stop_practice()
    for k in [k for k in ss if k.startswith("tn_") and k not in ("tn_cur",)]:
        del ss[k]


PRACTICE = bool(ss.get("practice")) and "practice_db" in ss
PW = secret_pw()
if not ss.get("sk_auth") and PW is None and is_preview():
    ss.sk_auth = True
CAN_EDIT = bool(ss.get("sk_auth")) or PRACTICE


def unlock_box(why: str = "enter results"):
    """Password form (shared with the Scorekeeper) plus the practice-mode way in."""
    with st.container():
        ui.html(f"<div style='font-size:24px; font-weight:300'>Unlock to {why}</div>"
                + ui.note("Uses the Scorekeeper password. Just testing? Practice mode works on a private copy, so nothing is saved.", 4, 13)
                + "<div style='height:12px'></div>")
        if PW is not None:
            with st.form(f"tn_login_{why.replace(' ', '_')}", border=False):
                got = st.text_input("Password", type="password")
                if st.form_submit_button("Unlock", type="primary"):
                    if hmac.compare_digest(got.encode(), str(PW).encode()):
                        ss.sk_auth = True
                        st.rerun()
                    st.error("That password didn't match.")
        st.button("Try Practice Mode", on_click=cb_practice, args=(True,), key=f"tn_try_{why.replace(' ', '_')}")


# ===================================================================== data
ts = data.titles()
cur_title = data.current_title()
TD = data.load_tdocs()
TOURS = sorted(TD["tournaments"], key=lambda x: (x.get("date") or "", x.get("created") or ""), reverse=True)


def tmaps(tid):
    return [m for m in TD["t_matches"] if m["tournament_id"] == tid]


def tpms(tid=None):
    return [r for r in TD["t_player_matches"] if tid is None or r["tournament_id"] == tid]


def team_kd(tid):
    k, d = {}, {}
    for r in tpms(tid):
        k[r["team_id"]] = k.get(r["team_id"], 0) + (r.get("kills") or 0)
        d[r["team_id"]] = d.get(r["team_id"], 0) + (r.get("deaths") or 0)
    return {x: k[x] / max(d.get(x, 0), 1) for x in k}


@st.cache_data(ttl=600, show_spinner=False)
def _ratings(title, version):  # noqa: D401
    """This game's ratings; anyone without one here falls back to their all-time rating."""
    out = {}
    for tid in (None, title):
        e = data.engine(tid)
        if not e.empty:
            out.update(e.ratings()[0])
    return out


def ratings(title=None):
    return _ratings(title or cur_title, data.version())


def fmt_date(s):
    try:
        d = pd.Timestamp(s)
        return f"{d.strftime('%b')} {d.day}"
    except Exception:
        return s or ""


# ===================================================================== header
view = ss.get("tn_view", "main")
ui.screen("tn_view", view)
ids = [x["_id"] for x in TOURS]


def _finished(d):
    mp = tmaps(d["_id"]); kd = team_kd(d["_id"])
    return T.champion(d, T.resolve(d, mp, kd), mp, kd) is not None


FIN = {x["_id"]: _finished(x) for x in TOURS}  # worked out from the bracket, never a stored flag
# picker labels must be unique, or the picker can't tell two "Winter Cup · Jan 16" apart
_lab = {x["_id"]: f"{x['name']} · {fmt_date(x.get('date'))}" for x in TOURS}
_seen = {}
for _x in reversed(TOURS):
    _l = _lab[_x["_id"]]; _seen[_l] = _seen.get(_l, 0) + 1
    if _seen[_l] > 1:
        _lab[_x["_id"]] = f"{_l} ({_seen[_l]})"
if st.query_params.get("t") in ids:          # a link straight to one tournament
    ss["tn_goto"] = st.query_params["t"]; del st.query_params["t"]
cur_id = ss.pop("tn_goto", None) or ss.get("tn_cur")
if cur_id not in ids:
    cur_id = ids[0] if ids else None
ss.tn_cur = cur_id
SEL = next((x for x in TOURS if x["_id"] == cur_id), None)
form_open = CAN_EDIT and ss.get("tn_form")
# the eyebrow names the game of what's on screen: the tournament being viewed, or the one being set up
if view == "entry":
    game = next((x["title"] for x in TOURS if x["_id"] == (ss.get("tn_entry") or {}).get("tid")), cur_title)
elif form_open:
    game = ss.get("tn_s_title") or (ss.get("tn_setup") or {}).get("title") or cur_title
else:
    game = SEL["title"] if SEL else cur_title
left, right = st.columns([2.4, 1.2], vertical_alignment="bottom")
with left:
    named = SEL and not form_open
    ui.html(ui.eyebrow(("Tournament · " if named else "") + f"{ts.get(game, {}).get('name', '')} · {ts.get(game, {}).get('year', '')}") + ui.h1(SEL["name"] if named else "Tournaments") + "<style>@media (max-width: 640px) { .tn-gap { height: 12px; } }</style><div class='tn-gap'></div>")
with right:
    if view == "main" and TOURS and not form_open:
        if ss.get("tn_pick") != cur_id:
            ss.pop("tn_pick", None)
        st.selectbox("Tournament", ids, index=ids.index(cur_id), key="tn_pick", on_change=lambda: ss.__setitem__("tn_cur", ss.tn_pick),
                     format_func=_lab.get)
if PRACTICE:
    c1, c2 = st.columns([4, 1], vertical_alignment="center")
    with c1:
        ui.html(f"<div style='margin-top:14px; padding:10px 12px; background:{ui.mix(ui.BG, ui.BLUE, 0.15)}; border:1px solid {ui.BLUE}; font-size:14px; line-height:1.5'>"
                "<b style='font-weight:600'>Practice mode</b> · a private copy of the data. Tournaments made here aren't saved, "
                "and they're cleared when you leave. The Simulate buttons fill in results so you can test quickly.</div>")
    with c2:
        ui.html("<div style='height:14px'></div>")
        st.button("Leave Practice", on_click=cb_practice, args=(False,), key="tn_practice_off", width="stretch")
ui.html("<div style='height:18px'></div>")


# ===================================================================== helpers for one tournament
class Tour:
    def __init__(self, doc):
        for m in doc["matches"]:  # older tournaments were saved with lower-case labels
            m["label"] = T.title_label(m["label"])
        self.t = doc
        self.maps = tmaps(doc["_id"])
        self.kd = team_kd(doc["_id"])
        self.R = T.resolve(doc, self.maps, self.kd)
        self.teams = {x["id"]: x for x in doc["teams"]}
        self.ms = {m["id"]: m for m in doc["matches"]}
        self.color = {x["id"]: TEAMC[i % len(TEAMC)] for i, x in enumerate(doc["teams"])}

    def name(self, tid):
        if tid == T.BYE:
            return "Bye"
        return self.teams[tid]["name"] if tid in self.teams else "TBD"

    def src_text(self, src):
        if "seed" in src:
            return f"Seed {src['seed']}"
        if "win" in src:
            return f"Winner of {self.ms[src['win']]['label']}"
        if "lose" in src:
            return f"Loser of {self.ms[src['lose']]['label']}"
        if "rank" in src:
            stage = "the regular season" if self.t["format"] == "rrp" else "the Swiss rounds"
            return f"#{src['rank']} after {stage}"
        return "TBD"

    def side_name(self, m, side):
        tid = self.R[m["id"]][side]
        return self.name(tid) if tid else self.src_text(m[side])

    def seed_of(self, tid):
        return self.teams[tid]["seed"] if tid in self.teams else ""


def is_pool(m):
    return m["stage"] in ("RR", "SW")


def standings_table(tour):
    rows = T.standings(tour.t, tour.R, tour.maps, tour.kd)
    done = T.pool_complete(tour.t, tour.R)
    fmt = tour.t["format"]
    k = int(tour.t["opts"].get("k", 0)) if fmt == "rrp" else (2 if tour.t["opts"].get("after") == "top2" else 4 if tour.t["opts"].get("after") == "top4" else 0)
    body = []
    for x in rows:
        tag = ""
        if k:
            tag = ui.tagbox("Playoffs", ui.BLUE, ui.BLUE) if x["rank"] <= k else (ui.tagbox("Out") if done else "")
        body.append([{"v": str(x["rank"]), "fg": ui.MUTED}, {"v": f"{ui.swatch(tour.color[x['team']], 10, 10)} {escape(tour.name(x['team']))}{tag}", "w": 600},
                     f"{x['w']}-{x['l']}", f"{x['mw']}-{x['ml']}"])
    ui.html(ui.h2("Standings", margin_top=32, right=f"<span style='font-size:12px; color:{ui.MUTED}'>{'Final' if done else 'So far'}</span>")
            + ui.table([("#", "left"), ("Team", "left"), ("Series W-L", "right"), ("Maps W-L", "right")], body, min_width=320)
            + ui.note("Same record? " + ("Head to head decides it, then map difference." if tour.t["opts"].get("tiebreak", "h2h") == "h2h" else "K/D decides it, then map difference."), 8, 12))


# ---------------------------------------------------------------- practice-only: simulate results
SIM_STATS = {"HP": ["hill_time", "objective_kills"], "SND": ["first_bloods", "first_deaths", "bombs_planted"],
             "OVL": ["overloads", "carrier_kills", "kills_as_carrier"], "HJ": ["dunks", "remote_plants", "interceptions"]}


def sim_map(doc, mid, rng):
    """One made-up map for a bracket match (practice mode only): plausible scores and stat lines."""
    fresh = data.load_tdocs()
    maps = [x for x in fresh["t_matches"] if x["tournament_id"] == doc["_id"]]
    R = T.resolve(doc, maps)
    r = R[mid]
    if r["status"] not in ("ready", "live"):
        return False
    teams = {x["id"]: x for x in doc["teams"]}
    A, B = teams[r["a"]], teams[r["b"]]
    tcfg = ts[doc["title"]]
    modes = [k for k, mm in tcfg["modes"].items() if mm.get("active", True)] or ["HP"]
    n = r["wa"] + r["wb"]
    mode = modes[n % len(modes)]
    pool = [x["name"] for x in tcfg["modes"].get(mode, {}).get("maps", []) if x.get("status") != "retired"] or ["Practice Map"]
    played = {x["map"] for x in r["maps"]}
    mp = rng.choice([x for x in pool if x not in played] or pool)
    ra = A.get("rating") or 1500; rb = B.get("rating") or 1500
    win_a = rng.random() < 1 / (1 + 10 ** ((rb - ra) / 400))
    ws = tcfg["modes"].get(mode, {}).get("win_score") or {"HP": 250, "SND": 6, "OVL": 8}.get(mode, 100)
    lose = rng.randint(int(ws * 0.4), ws - 1)
    sa, sb = (ws, lose) if win_a else (lose, ws)
    lo, hi = {"HP": (14, 32), "SND": (3, 11)}.get(mode, (10, 26))
    rows = []
    kills = {"A": [], "B": []}
    for side, team in (("A", A), ("B", B)):
        won = (side == "A") == win_a
        for p in team["players"]:
            kills[side].append(rng.randint(lo, hi) + (3 if won else 0))
    for side, team, other in (("A", A, "B"), ("B", B, "A")):
        total_d = sum(kills[other]) + rng.randint(0, 2)
        k_ = len(team["players"])
        cuts = sorted(rng.sample(range(1, total_d), k_ - 1)) if k_ > 1 and total_d > k_ else []
        deaths = [b - a for a, b in zip([0] + cuts, cuts + [total_d])] if cuts else [total_d] + [0] * (k_ - 1)
        for i, p in enumerate(team["players"]):
            k = kills[side][i]
            row = {f: None for f in STAT_KEYS}
            row.update(kills=k, deaths=max(deaths[i], 1), assists=rng.randint(1, 8), damage=k * rng.randint(100, 130) + rng.randint(0, 400),
                       non_traded_kills=int(k * rng.uniform(0.55, 0.8)), highest_streak=rng.randint(2, 9))
            for f in SIM_STATS.get(mode, []):
                row[f] = {"hill_time": rng.randint(30, 160), "objective_kills": rng.randint(2, 12), "first_bloods": rng.randint(0, 3),
                          "first_deaths": rng.randint(0, 3), "bombs_planted": rng.randint(0, 2), "overloads": rng.randint(0, 2),
                          "carrier_kills": rng.randint(0, 4), "kills_as_carrier": rng.randint(0, 3), "dunks": rng.randint(0, 3), "remote_plants": rng.randint(0, 2),
                          "interceptions": rng.randint(0, 3)}[f]
            if mode == "HJ":
                row["hj_plants"] = row["dunks"] + row["remote_plants"]
            rows.append({"player": p, "team": side, **row})
    data.save_tmap(doc, mid, r["a"], r["b"], mode, mp, sa, sb, rng.randint(300, 720), "full", rows)
    return True


def sim_series(doc, mid, rng):
    for _ in range(12):
        fresh = data.load_tdocs()
        R = T.resolve(doc, [x for x in fresh["t_matches"] if x["tournament_id"] == doc["_id"]])
        if R[mid]["status"] not in ("ready", "live"):
            break
        sim_map(doc, mid, rng)
    after_save(doc)


def after_save(doc):
    fresh = data.load_tdocs()
    if T.advance(doc, [x for x in fresh["t_matches"] if x["tournament_id"] == doc["_id"]]):
        data.save_tournament(doc)


def sim_rest(doc, rng):
    for _ in range(300):
        fresh = data.load_tdocs()
        R = T.resolve(doc, [x for x in fresh["t_matches"] if x["tournament_id"] == doc["_id"]])
        up = T.next_up(doc, R)
        if not up:
            break
        sim_series(doc, up[0], rng)


# ---------------------------------------------------------------- selected match panel
def reset_note(tour, m) -> str:
    """What a grand final decides: it's over if the team from the winners bracket takes it; if the other one does, there's one more."""
    a, b = tour.side_name(m, "a"), tour.side_name(m, "b")
    more = any(x.get("if_needed") == m["id"] for x in tour.t["matches"])
    return f"{escape(a)} win it all with this one. If {escape(b)} take it, a Bracket Reset decides the tournament." if more else "The winner takes the tournament."


def scoreboard(tour, x):
    rows = [p for p in tpms(tour.t["_id"]) if p["map_id"] == x["_id"]]
    mode = x["mode"]
    obj = {"HP": ("hill_time", "Hill"), "SND": ("bombs_planted", "Plants"), "OVL": ("overloads", "Overloads"), "HJ": ("hj_plants", "Plants")}.get(mode, (None, ""))
    kds = [(p.get("kills") or 0) / max(p.get("deaths") or 0, 1) for p in rows]
    objs = [p.get(obj[0]) for p in rows if obj[0] and p.get(obj[0]) is not None]
    body = []
    for side in ("A", "B"):
        if side == "B":
            body.append("SPACER")
        for p in [p for p in rows if p["team"] == side]:
            kd = (p.get("kills") or 0) / max(p.get("deaths") or 0, 1)
            bg, fg = ui.tint(kd, kds)
            ov = p.get(obj[0]) if obj[0] else None
            obg, ofg = ui.tint(ov, objs) if ov is not None else ("transparent", ui.INK)
            won = p["result"] == "W"
            body.append([{"v": escape(p["player"]), "w": 600 if won else 400, "fg": ui.INK if won else ui.MUTED}, str(p.get("kills")), str(p.get("deaths")),
                         {"v": f"{kd:.2f}", "bg": bg, "fg": fg, "w": 500}, "—" if p.get("assists") is None else str(p["assists"]), ui.n0(p.get("damage")),
                         {"v": "—" if ov is None else (ui.mmss(ov) if mode == "HP" else str(ov)), "bg": obg, "fg": ofg, "w": 500}])
    cols = [("Player", "left"), ("K", "right"), ("D", "right"), ("K/D", "right"), ("A", "right"), ("Dmg", "right"), (obj[1] or "Obj", "right")]
    ui.html(ui.table(cols, body, min_width=330, cell_pad="9px 4px", cls="tn-tight")
            + "<div style='display:flex; flex-wrap:wrap; gap:6px 18px; margin-top:10px; font-size:12px; color:" + ui.MUTED + "'>"
            "<span>Shaded: lowest → highest in this lobby</span><span>Bold: won the map</span></div>")


def series_board(tour, m, r):
    """Every map of the series added up, per player."""
    ids = {x["_id"] for x in r["maps"]}
    rows = [p for p in tpms(tour.t["_id"]) if p["map_id"] in ids]
    modes = {x["mode"] for x in r["maps"]}
    extra = [(f, lab) for f, lab, mo in (("hill_time", "Hill", "HP"), ("bombs_planted", "Plants" if "HJ" not in modes else "SnD Plants", "SND"), ("overloads", "Overloads", "OVL"),
                                                      ("hj_plants", "Plants" if "SND" not in modes else "HJ Plants", "HJ")) if mo in modes]
    agg = {}
    for p in rows:
        a = agg.setdefault(p["player"], {"team": p["team"], "maps": 0, "kills": 0, "deaths": 0, "assists": None, "damage": None, **{f: None for f, _ in extra}})
        a["maps"] += 1; a["kills"] += p.get("kills") or 0; a["deaths"] += p.get("deaths") or 0
        for f in ["assists", "damage"] + [f for f, _ in extra]:
            if p.get(f) is not None:
                a[f] = (a[f] or 0) + p[f]
    kds = [a["kills"] / max(a["deaths"], 1) for a in agg.values()]
    ws = sum(1 for x in r["maps"] if x["winner"] == "A"), sum(1 for x in r["maps"] if x["winner"] == "B")
    body = []
    for side in ("A", "B"):
        if side == "B":
            body.append("SPACER")
        tid = r["a"] if side == "A" else r["b"]
        for name, a in sorted(((n, a) for n, a in agg.items() if a["team"] == side), key=lambda z: -z[1]["kills"]):
            kd = a["kills"] / max(a["deaths"], 1)
            bg, fg = ui.tint(kd, kds)
            won = tid == r["winner"]
            body.append([{"v": escape(name), "w": 600 if won else 400, "fg": tour.color.get(tid, ui.INK)}, str(a["maps"]), str(a["kills"]), str(a["deaths"]),
                         {"v": f"{kd:.2f}", "bg": bg, "fg": fg, "w": 500}, "—" if a["assists"] is None else str(a["assists"]), ui.n0(a["damage"])]
                        + ["—" if a[f] is None else (ui.mmss(a[f]) if f == "hill_time" else str(a[f])) for f, _ in extra])
    cols = [("Player", "left"), ("Maps", "right"), ("K", "right"), ("D", "right"), ("K/D", "right"), ("A", "right"), ("Dmg", "right")] + [(lab, "right") for _, lab in extra]
    ui.html(f"<div style='font-size:14px; margin-top:6px'>Series totals · {len(r['maps'])} map{'s' if len(r['maps']) != 1 else ''} · "
            f"{escape(tour.name(r['a']))} {ws[0]}–{ws[1]} {escape(tour.name(r['b']))}</div>"
            + ui.table(cols, body, min_width=350, cell_pad="9px 4px", cls="tn-tight")
            + f"<div style='display:flex; flex-wrap:wrap; gap:6px 18px; margin-top:10px; font-size:12px; color:{ui.MUTED}'>"
            "<span>Every map added up</span><span>Shaded: lowest → highest K/D</span><span>Bold: won the series</span></div>")


def tour_engine():
    """Tournament games as an Engine (pseudo series), for Provisional MAR once there are enough maps."""
    from cbl.engine import Engine
    series, matches, pms = [], [], []
    no = 0
    for tdoc in sorted(TD["tournaments"], key=lambda x: x.get("date") or ""):
        teams = {x["id"]: x for x in tdoc["teams"]}
        for mm in tdoc["matches"]:
            ms = [x for x in TD["t_matches"] if x["tournament_id"] == tdoc["_id"] and x["bmatch"] == mm["id"]]
            if not ms:
                continue
            no += 1; sid = f"{tdoc['_id']}:{mm['id']}"
            series.append({"_id": sid, "title": tdoc["title"], "series_no": no, "date": tdoc.get("date"), "format": f"{tdoc['size']}v{tdoc['size']}",
                           "best_of": mm["bo"], "team_a": teams.get(ms[0]["team_a"], {}).get("players", []),
                           "team_b": teams.get(ms[0]["team_b"], {}).get("players", []), "status": "closed", "result_override": None})
            for x in ms:
                matches.append({**{k: v for k, v in x.items() if k not in ("tournament_id", "bmatch", "team_a", "team_b", "date")}, "series_id": sid})
            for p in TD["t_player_matches"]:
                if p["tournament_id"] == tdoc["_id"] and p["bmatch"] == mm["id"]:
                    pms.append({**{k: v for k, v in p.items() if k not in ("tournament_id", "bmatch", "team_id", "map_id")},
                                "series_id": sid, "match_id": p["map_id"]})
    return Engine({"titles": list(ts.values()), "series": series, "matches": matches, "player_matches": pms}, None)


def stats_tab(tour, scope=None, part=None, between=None):
    """part: "players" (the headline numbers, then between(), then every player) or "teams"; None draws it all."""
    t = tour.t
    scope = scope or st.segmented_control("Scope", ["this", "all"], default="this", required=True, key="tn_scope", label_visibility="collapsed",
                                 format_func={"this": "This Tournament", "all": "All Tournaments"}.get) or "this"
    docs = [t] if scope == "this" else TD["tournaments"]
    tids = {d["_id"] for d in docs}
    pm = pd.DataFrame([p for p in TD["t_player_matches"] if p["tournament_id"] in tids])
    tnames = {(d["_id"], x["id"]): x["name"] for d in docs for x in d["teams"]}
    nmaps_all = len(TD["t_matches"])
    if pm.empty and part == "teams":                 # only winners entered: the records still show
        pm = pd.DataFrame(columns=["tournament_id", "team_id", "map_id", "kills", "deaths"])
    elif pm.empty:
        ui.splash("No stats yet", "Stats show up here once maps are entered with player stats. Winner-only results count in the bracket but have no stats.", "The scoreboard is napping")
        return
    for c in ("kills", "deaths", "assists", "damage", "hill_time", "first_bloods", "bombs_planted", "overloads"):
        if c not in pm:
            pm[c] = None
    if part != "teams":
        pm["teamname"] = [tnames.get((a, b), "") for a, b in zip(pm.tournament_id, pm.team_id)]
        g = pm.groupby("player")
        P = pd.DataFrame({"maps": g.size(), "w": g.result.apply(lambda s: int((s == "W").sum())), "k": g.kills.sum(), "d": g.deaths.sum(),
                          "kpm": g.kills.mean(), "dmg": g.damage.mean(), "fb": g.first_bloods.sum(min_count=1),
                          "teams": g.teamname.apply(lambda s: ", ".join(dict.fromkeys(s)))})
        hp = pm[pm["mode"] == "HP"].groupby("player").hill_time.mean()
        P["hill"] = hp
        hj = pm[pm["mode"] == "HJ"]
        P["hj"] = hj.groupby("player").hj_plants.sum(min_count=1) if "hj_plants" in hj and len(hj) else None
        P["kd"] = P.k / P.d.clip(lower=1)
        P = P.sort_values("kd", ascending=False)
        q = P[P.maps >= MINMAPS] if (P.maps >= MINMAPS).any() else P
        mar = None
        if nmaps_all >= 30:
            try:
                e = tour_engine()
                sub = e.pm[e.pm.series_id.str.split(":").str[0].isin(tids)]
                mar = sub.groupby("player").mar.mean()
            except Exception:
                mar = None
        # KPIs
        maps_here = len([x for x in TD["t_matches"] if x["tournament_id"] in tids])
        best_kd = q.kd.idxmax(); best_k = q.kpm.idxmax()
        if scope == "this":
            hillp = q.hill.dropna(); dmgp = q.dmg.dropna()
            k4 = ((ui.mmss(hillp.max()), "Hill time per map", hillp.idxmax()) if len(hillp) else
                  (f"{dmgp.max():,.0f}", "Damage per map", dmgp.idxmax()) if len(dmgp) else (str(int(q.maps.max())), "Most maps", q.maps.idxmax()))
            kp = [(str(maps_here), "Maps played", f"{len([m for m in t['matches'] if tour.R[m['id']]['status'] == 'done'])} series finished"),
                  (f"{q.kd.max():.2f}", "Best K/D", best_kd), (f"{q.kpm.max():.1f}", "Kills per map", best_k), k4]
            if part and len(dmgp) and len(hillp):               # (the maps and series are counted beside the title there)
                kp[0] = (f"{dmgp.max():,.0f}", "Damage per map", dmgp.idxmax()); kp = [kp[1], kp[2], kp[0], kp[3]]
        else:
            champs = {}
            for d in TD["tournaments"]:
                tt = Tour(d); ch = T.champion(d, tt.R, tt.maps, tt.kd)
                for p in (tt.teams[ch]["players"] if ch and ch in tt.teams else []):
                    champs[p] = champs.get(p, 0) + 1
            fin = sum(1 for d in TD["tournaments"] if FIN.get(d["_id"]))
            top = max(champs.values()) if champs else 0
            kp = [(str(len(TD["tournaments"])), "Tournaments", f"{fin} finished · {len(TD['tournaments']) - fin} live"), (str(maps_here), "Maps played", "All Tournaments"),
                  (f"{q.kd.max():.2f}", "Best K/D", best_kd), (str(top), "Most titles", ", ".join(p for p, n in champs.items() if n == top) if top else "—")]
        if part:
            # as the numbers from the VODs under them: the number, who, what
            if scope != "this":
                kp[:2] = [(v, w, l) for v, l, w in kp[:2]]
            ui.html("<div class='tn-kp'>" + "".join(f"<div class='cb-rise' style='animation-delay:{.05 + i * .06:.2f}s'><div class='cbn' style='font-size:38px; font-weight:300; line-height:1; color:{ui.BLUE}'>{escape(v)}</div>"
                                                     f"<div style='font-size:16px; font-weight:600; margin-top:10px'>{escape(str(w))}</div><div style='font-size:13px; color:{ui.MUTED}; margin-top:2px'>{escape(l)}</div></div>"
                                                     for i, (v, l, w) in enumerate(kp)) + "</div>")
            if between:
                between()
        cells = "" if part else "".join(f"<div style='padding:18px 0 14px'><div style='font-weight:300; font-size:38px; line-height:1'>{escape(v)}</div>"
                        f"<div style='font-size:13px; color:{ui.MUTED}; margin-top:6px'>{escape(l)}</div><div style='font-size:14px; font-weight:600; margin-top:6px'>{escape(str(w))}</div></div>"
                        for v, l, w in kp)
        if cells:
            ui.html(f"<div style='display:grid; grid-template-columns:repeat(auto-fit, minmax(max(140px, 22%), 1fr)); column-gap:24px; border-top:2px solid {ui.INK}; margin-top:14px'>{cells}</div>")
        # players
        qual = P[P.maps >= MINMAPS]
        body = []
        for name, x in P.iterrows():
            ok = x.maps >= MINMAPS

            def sh(v, col, low=False):
                if not ok:
                    return {"v": v, "bg": ui.NAVON, "fg": ui.MUTED}
                bg, fg = ui.tint(x[col], list(qual[col]), low)
                return {"v": v, "bg": bg, "fg": fg, "w": 500}
            tms = x.teams.split(", ")
            who_ = [{"v": escape(name) + f"<div style='font-size:12px; font-weight:400; color:{ui.MUTED}; margin-top:1px'>{escape(tms[0]) if len(tms) == 1 else f'{len(tms)} teams'}</div>", "w": 600}] if part else [{"v": escape(name), "w": 600}, {"v": escape(x.teams), "fg": ui.MUTED}]
            row = [*who_, str(int(x.maps)), f"{int(x.w)}-{int(x.maps - x.w)}",
                   sh(f"{x.kd:.2f}", "kd"), sh(f"{x.kpm:.1f}", "kpm"), sh(ui.n0(x.dmg), "dmg"), ui.mmss(x.hill), "—" if pd.isna(x.fb) else str(int(x.fb))]
            if len(hj):
                row.append("—" if pd.isna(x.hj) else str(int(x.hj)))
            if mar is not None:
                row.append(ui.sg(mar.get(name), 2))
            body.append(row)
        cols = [("Player", "left")] + ([] if part else [("Team", "left")]) + [("Maps", "right"), ("Maps W-L", "right"), ("K/D", "right"), ("Kills / Map", "right"),
                ("Damage / Map", "right"), ("Hill / Map", "right"), ("First Bloods", "right")] + ([("Hijack Plants", "right")] if len(hj) else []) + ([("MAR / Map", "right")] if mar is not None else [])
        ui.html(ui.h2("Players", margin_top=36, right="" if part else f"<span style='font-size:12px; color:{ui.MUTED}'>{escape(t['name'] if scope == 'this' else 'All Tournaments')}</span>")
                + (K.fit_table([cols[0], *cols[3:], *cols[1:3]], [[r[0], *r[3:], *r[1:3]] for r in body], "tn_players", min_width=600, cell_pad="8px 6px") if part else ui.table(cols, body, min_width=760))
                + f"<div style='display:flex; flex-wrap:wrap; gap:6px 18px; margin-top:10px; font-size:12px; color:{ui.MUTED}'>"
                + f"<span>Shaded: lowest → highest</span><span>Gray: under {MINMAPS} maps, not shaded</span></div>")
        if mar is not None:
            ui.html(ui.note(f"MAR is Provisional here: it's calibrated on 3v3 and 4v4 games, and these are {t['size']}v{t['size']}.", 10, 12))
    if part == "players":
        return
    # teams
    trows = []
    for d in docs:
        tt = Tour(d)
        plc = T.placements(d, tt.R, tt.maps, tt.kd)
        for x in d["teams"]:
            sw = sl = 0
            for m in d["matches"]:
                r = tt.R[m["id"]]
                if r["status"] == "done" and x["id"] in (r["a"], r["b"]):
                    sw += r["winner"] == x["id"]; sl += r["loser"] == x["id"]
            mw = sum(1 for mm in tt.maps if (mm["team_a"] == x["id"] and mm["winner"] == "A") or (mm["team_b"] == x["id"] and mm["winner"] == "B"))
            ml = sum(1 for mm in tt.maps if x["id"] in (mm["team_a"], mm["team_b"])) - mw
            mine = pm[(pm.tournament_id == d["_id"]) & (pm.team_id == x["id"])]
            nm = mine.map_id.nunique()
            kd = mine.kills.sum() / max(mine.deaths.sum(), 1) if nm else None
            kpm = mine.kills.sum() / nm if nm else None
            fin = plc.get(x["id"]) or ("Still in" if not FIN.get(d["_id"]) else "")
            trows.append((sw, mw - ml, [{"v": f"{ui.swatch(tt.color[x['id']], 10, 10)} {escape(x['name'])}", "w": 600},
                                        f"{sw}-{sl}", f"{mw}-{ml}", "—" if kd is None else f"{kd:.2f}", "—" if kpm is None else f"{kpm:.1f}",
                                        {"v": escape(fin + ('' if scope == 'this' else ' · ' + d['name'])), "fg": ui.MUTED}]))
    trows.sort(key=lambda z: (-z[0], -z[1]))
    cols = [("Team", "left"), ("Series W-L", "right"), ("Maps W-L", "right"), ("K/D", "right"), ("Kills / Map", "right"), ("Finish", "right")]; body = [z[2] for z in trows]
    ui.html(K.h2("Teams") + K.fit_table(cols, body, "tn_teams", min_width=560) if part else ui.h2("Teams", margin_top=36) + ui.table(cols, body, min_width=560))


# ===================================================================== map entry view
def entry_view():
    E = ss.get("tn_entry")
    doc = next((x for x in TOURS if x["_id"] == (E or {}).get("tid")), None)
    if not E or not doc or not CAN_EDIT:
        ss.tn_view = "main"; st.rerun()
    tour = Tour(doc)
    if E["mid"] not in tour.ms or tour.R[E["mid"]]["a"] in (None, T.BYE) or tour.R[E["mid"]]["b"] in (None, T.BYE):
        # the match changed under us (e.g. undone on another phone): back to the bracket
        ss.pop("tn_entry", None); ss.tn_view = "main"; st.rerun()
    m = tour.ms[E["mid"]]; r = tour.R[m["id"]]
    A, B = tour.teams[r["a"]], tour.teams[r["b"]]
    D = E["draft"]
    nsaved = len(r["maps"])
    map_no = next((x["map_no"] for x in r["maps"] if x["_id"] == D["match_id"]), nsaved + 1)

    def back():
        ss.pop("tn_entry", None); ss.tn_view = "main"

    def on_save(mode, map_name, sa, sb, ln, board, rows, match_id):
        data.save_tmap(doc, m["id"], r["a"], r["b"], mode, map_name, sa, sb, ln, board, rows, map_id=match_id)
        fresh = data.load_tdocs()
        if match_id and T.redraw_after(doc, T.resolve(doc, [x for x in fresh["t_matches"] if x["tournament_id"] == doc["_id"]]), m["id"]):
            data.save_tournament(doc)  # an edited Swiss result: later rounds not yet played get drawn again
        if T.advance(doc, [x for x in fresh["t_matches"] if x["tournament_id"] == doc["_id"]]):
            data.save_tournament(doc)
        ss.tn_flash = {"tid": doc["_id"], "mid": m["id"]}
        back()

    ui.html("<style>[data-testid='stMainBlockContainer'] { max-width: 760px; }</style>")
    if st.button("Back to Setup", key="cbback_setup"):
        back(); st.rerun()
    so_far = " · ".join(f"Map {x['map_no']}: {SHORT.get(x['mode'], x['mode'])} on {escape(x['map'])}, won by {escape(A['name'] if x['winner'] == 'A' else B['name'])}" for x in r["maps"])
    with st.container(key="tn_head"):
        ui.html(f"<div style='font-size:12px; font-weight:600; letter-spacing:1.6px; text-transform:uppercase; color:{ui.MUTED}'>{escape(doc['name'])} · {escape(m['label'])} · Bo{m['bo']}</div>"
                "<div style='display:grid; grid-template-columns:minmax(0,1fr) auto minmax(0,1fr); align-items:center; gap:8px 18px; margin-top:10px'>"
                f"<span style='text-align:right; font-size:17px; font-weight:500; color:{tour.color.get(r['a'], ui.INK)}'>{escape(A['name'])}</span>"
                f"<span style='font-weight:300; font-size:34px; line-height:1'>{r['wa']} – {r['wb']}</span>"
                f"<span style='font-size:17px; font-weight:500; color:{tour.color.get(r['b'], ui.INK)}'>{escape(B['name'])}</span></div>"
                + (f"<div style='font-size:12px; color:{ui.MUTED}; margin-top:10px; text-align:center'>{so_far}</div>" if so_far else ""))
    me.entry(me.Ctx(tcfg=ts[doc["title"]], team_a=A["players"], team_b=B["players"], map_no=map_no, prefix="tn", on_save=on_save,
                    label_a=A["name"], label_b=B["name"], played=tuple(x["map"] for x in r["maps"] if x["_id"] != D["match_id"]),
                    on_cancel=back, show_cancel=True, color_a=tour.color.get(r["a"]), color_b=tour.color.get(r["b"])), D)
    ui.html(ui.note("The teams, series and map number come from the bracket, so there's no setup step. Nothing here reaches the Series Log.", 14, 12))


# ===================================================================== setup view
def snake(order, n_teams, size):
    """Snake draft: 1-2-3-4, then 4-3-2-1, so every team ends up close in rating."""
    groups = [[] for _ in range(n_teams)]
    for k, p in enumerate(order[:n_teams * size]):
        r, i = divmod(k, n_teams)
        groups[i if r % 2 == 0 else n_teams - 1 - i].append(p)
    return groups


def setup_view():
    S = ss.setdefault("tn_setup", {"name": "", "date": dt.date.today(), "size": 2, "fmt": "de", "opts": {}, "len": dict(T.DEFAULT_LEN),
                                   "picked": [], "build": "hand", "hand": {}, "shuffle": 0, "seed": "rating", "order": None, "seed_shuffle": 0,
                                   "names": {}, "ver": 0})
    tids = sorted(ts, key=lambda x: (x != cur_title, -ts[x].get("order", 0)))
    S.setdefault("title", cur_title)
    if S["title"] not in ts:
        S["title"] = cur_title
    R8 = ratings(S["title"])
    names_all = [p["_id"] for p in data.load_docs()["players"] if p.get("active", True)]
    names_all = sorted(names_all, key=lambda p: (-R8.get(p, 0), p))
    rating = lambda p: R8.get(p, 1500)  # noqa: E731  (no games yet: the 1500 average)

    ui.html("<style>[data-testid='stMainBlockContainer'] { max-width: 820px; }"
            ".tn-sec { font-weight: 300; font-size: 24px; margin-top: 32px; padding-bottom: 14px; }"
            ".st-key-skfull_tnsize [data-testid='stWidgetLabel'] { margin-bottom: 8px; }"
            # the drag boxes live in their own frame: matching colour schemes keeps that frame see-through in dark mode
            "iframe[title*='sortable'] { color-scheme: normal; }"
            ".tn-tgrid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; margin-top: 12px; }"
            "@media (max-width: 520px) { .tn-tgrid { grid-template-columns: minmax(0, 1fr); } }</style>")
    a, b = st.columns([4, 1], vertical_alignment="bottom")
    with a:
        ui.html(ui.h2("New Tournament", margin_top=12, rule=False))
    with b:
        if st.button("Cancel", type="tertiary", key="tn_cancel"):
            ss.tn_form = False; st.rerun()
    ui.html(f"<div style='border-top:2px solid {ui.INK}; margin-top:10px'></div>"
            + ui.note("Practice mode works here too, so a test bracket never gets saved." if not PRACTICE else "Practice mode: this tournament stays on the private copy.", 12, 14))

    # 1. basics
    ui.html("<div class='tn-sec'>1. Basics</div>")
    c1, c2 = st.columns([2, 1])
    with c1:
        S["name"] = me.field(st.text_input, "Name", "tn_s_name", S, "name", "", placeholder="e.g. Winter 2v2 Cup").strip()
    with c2:
        S["date"] = me.field(st.date_input, "Date", "tn_s_date", S, "date", dt.date.today(), format="YYYY-MM-DD")
    S["title"] = me.field(st.selectbox, "Game", "tn_s_title", S, "title", cur_title, options=tids,
                          format_func=lambda x: f"{ts[x]['name']} ({ts[x].get('year', '')})" + (" · current" if x == cur_title else ""))
    with st.container(key="skfull_tnsize"):
        size = me.field(st.segmented_control, "Team Size", "tn_s_size", S, "size", 2, options=[1, 2, 3, 4], format_func=lambda z: f"{z}v{z}") or 2
    if size != S.get("_size_prev"):
        if S.get("_size_prev") is not None:
            S["hand"] = {}; S["ver"] += 1; S["order"] = None
        S["_size_prev"] = size
    S["size"] = size

    # 2. format
    ui.html("<div class='tn-sec'>2. Format</div>")
    fl = list(T.FORMATS)
    for i in range(0, len(fl), 2):
        cols = st.columns(2)
        for c, f in zip(cols, fl[i:i + 2]):
            on = S["fmt"] == f
            with c:
                with st.container(key=f"tnfmt_{f}", gap=None):
                    ui.html(f"<div style='padding:14px 14px 16px; min-height:96px; box-sizing:border-box; background:{ui.INK if on else ui.WASH}; "
                            f"color:{ui.PANEL if on else ui.INK}; border:1px solid {ui.INK if on else ui.RULE}'>"
                            f"<div style='font-size:15px; font-weight:600'>{escape(T.FORMATS[f][0])}</div>"
                            f"<div style='font-size:12px; line-height:1.45; margin-top:6px; color:{ui.RULE if on else ui.MUTED}'>{escape(T.FORMATS[f][1])}</div></div>")
                    if st.button(T.FORMATS[f][0], key=f"tn_fmtb_{f}", width="stretch"):
                        S["fmt"] = f; st.rerun()
    fmt = S["fmt"]
    O = S["opts"].setdefault(fmt, T.default_opts(fmt))
    box = st.container(border=True)
    with box:
        ui.html(ui.label(f"Rules · {T.FORMATS[fmt][0]}"))
        for k, lab, help_, choices in T.OPTIONS[fmt]:
            vals = [v for v, _ in choices]; labs = dict(choices)
            ui.html(f"<div style='padding:10px 0 6px'><div style='font-size:14px'>{escape(lab)}</div><div style='font-size:12px; color:{ui.MUTED}'>{escape(help_)}</div></div>")
            cur = O.get(k, vals[0])
            v = st.segmented_control(lab, vals, default=cur if cur in vals else vals[0], format_func=labs.get, required=True, key=f"tn_o_{fmt}_{k}",
                                     label_visibility="collapsed")
            O[k] = vals[0] if v is None else v

    # 3. teams
    ui.html("<div class='tn-sec'>3. Teams</div>")
    picked = [p for p in names_all if p in S["picked"]]
    n_teams = len(picked) // size
    # teams (as lists of players) for the current build
    build = S["build"]
    if build == "hand":
        groups = [[p for p in picked if S["hand"].get(p) == i][:size] for i in range(n_teams)]
    elif build == "random":
        order = picked[:]; random.Random(1000 + S["shuffle"]).shuffle(order)
        groups = [order[i * size:(i + 1) * size] for i in range(n_teams)]
    else:
        order = sorted(picked, key=lambda p: -rating(p))
        groups = snake(order, n_teams, size) if n_teams else []
    placed = {p for g in groups for p in g}
    pool = [p for p in picked if p not in placed]
    tcol = {p: TEAMC[i % len(TEAMC)] for i, g in enumerate(groups) for p in g}

    ui.html(f"<div style='font-size:13px; margin-top:12px; padding-bottom:8px'>Who's Playing · {len(picked)} players</div>")
    css = ""
    with st.container(horizontal=True, gap="small", key="tn_roster"):
        for i, p in enumerate(names_all):
            on = p in S["picked"]

            def tog(p=p, on=on):
                S["picked"] = [x for x in S["picked"] if x != p] if on else S["picked"] + [p]
                S["hand"].pop(p, None); S["ver"] += 1
            st.button(p + (f" · {groups.index(next(g for g in groups if p in g)) + 1}" if p in tcol else ""), key=f"tn_rp_{i}",
                      type="primary" if on else "secondary", on_click=tog)
            if on:
                bg = tcol.get(p)
                css += (f".st-key-tn_rp_{i} button {{ background:{bg or ui.PANEL} !important; border-color:{bg or ui.INK} !important; color:{ui.LIGHT if bg else ui.INK} !important; }}")
            else:
                css += f".st-key-tn_rp_{i} button {{ color:{ui.MUTED}; }}"
    ui.html(f"<style>{css}</style>" + ui.note("Tap to add or take someone out. Once they're on a team, they take that team's color and number.", 6, 12))

    ui.html("<div style='font-size:13px; margin-top:18px; padding-bottom:8px'>Make the Teams</div>")
    with st.container(key="skfull_tnbuild"):
        nb = st.segmented_control("Make the Teams", ["hand", "random", "balanced"], default=build, required=True, key="tn_s_build", label_visibility="collapsed",
                                  format_func={"hand": "By Hand", "random": "Random", "balanced": "Balanced"}.get) or build
    if nb != build:
        S["build"] = nb; S["order"] = None; st.rerun()
    ui.html(ui.note({"hand": "Drag players onto a team. On a phone, press and hold for a moment, then drag. Or use Tap instead below.",
                     "random": "Teams are drawn at random. Draw Again until you like them.",
                     "balanced": "A snake draft by rating, so every team ends up close in average rating."}[build], 6, 12))

    unrated = [p for p in picked if p not in R8]
    if unrated and build != "random":
        ui.html(ui.note(f"No games yet for {', '.join(unrated)}, so they count as 1500 (the league average) "
                        "for balancing and seeding. Adjust by hand if you know better.", 6, 12))
    if build == "hand" and n_teams:
        from streamlit_sortables import sort_items
        heads = ["Not on a team yet"] + [f"Team {i + 1}" for i in range(n_teams)]
        items = [{"header": heads[0], "items": pool}] + [{"header": heads[i + 1], "items": g} for i, g in enumerate(groups)]
        # fixed heights: a box that grows or shrinks mid-drag makes the drop target flip back and forth,
        # which is what trips React's "maximum update depth" error (#185)
        pool_h = 44 + 46 * math.ceil(max(len(picked), 1) / 4)
        team_h = 44 + 46 * math.ceil((size + 1) / 2)
        sty = (f"@import url('https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@400;600&display=swap');"
               f":root, html, body {{ color-scheme:normal; background:transparent !important; }}"
               f".sortable-component {{ border:0; background:transparent; padding:0; font-family:'Hanken Grotesk', sans-serif; display:grid; "
               f"grid-template-columns:repeat(2, minmax(0, 1fr)); gap:10px; }}"
               f"@media (max-width:520px) {{ .sortable-component {{ grid-template-columns:minmax(0, 1fr); }} }}"
               f".sortable-container {{ background:{ui.WASH}; border:1px solid {ui.RULE}; border-radius:0; margin:0; height:{team_h}px; box-sizing:border-box; "
               f"padding:10px 12px; overflow:hidden; }}"
               f".sortable-container:nth-child(2) {{ grid-column:1 / -1; border:1px dashed {ui.STEEL}; height:{pool_h}px; }}"
               f".sortable-container-header {{ background:transparent; color:{ui.MUTED}; font-size:12px; font-weight:600; letter-spacing:1.4px; text-transform:uppercase; padding:0 0 8px; }}"
               f".sortable-container-body {{ background:transparent; display:flex; flex-wrap:wrap; gap:6px; min-height:40px; padding:0; }}"
               f".sortable-item, .sortable-item:hover {{ margin:0; border-radius:0; font-size:14px; padding:9px 14px; touch-action:manipulation; user-select:none; "
               f"background:{ui.BG}; color:{ui.INK}; border:1px solid {ui.INK}; }}"
               f".sortable-item.dragging {{ opacity:.9; }}"
               # the add-on puts a <style> first, so the "Not on a team yet" box is child 2 and team i is child i + 3
               + "".join(f".sortable-container:nth-child({i + 3}) .sortable-container-header {{ color:{TEAMC[i % len(TEAMC)]}; }}"
                         f".sortable-container:nth-child({i + 3}) {{ border-left:6px solid {TEAMC[i % len(TEAMC)]}; }}"
                         f".sortable-container:nth-child({i + 3}) .sortable-item {{ background:{TEAMC[i % len(TEAMC)]}; color:{ui.LIGHT}; border-color:{TEAMC[i % len(TEAMC)]}; }}"
                         for i in range(n_teams)))
        out = sort_items(items, multi_containers=True, direction="horizontal", custom_style=sty, key=f"tn_drag_{S['ver']}_{len(picked)}_{size}")
        new_hand = {}
        for i, cont in enumerate(out[1:]):
            for p in cont["items"]:
                new_hand[p] = i
        if new_hand != {p: i for i, g in enumerate(groups) for p in g}:
            S["hand"] = new_hand; st.rerun()
        over = [i + 1 for i, cont in enumerate(out[1:]) if len(cont["items"]) > size]
        if over:
            st.warning(f"Team {', '.join(map(str, over))} has more than {size} player{'s' if size > 1 else ''}. Drag someone back to the box.")
        if st.button("Reset Drag Boxes", type="tertiary", key="tn_drag_reset",
                     help="If the drag boxes ever show an error, this reloads them. Your teams are kept."):
            S["ver"] += 1; st.rerun()
        with st.expander("Tap Instead"):
            act = st.segmented_control("Add to", list(range(n_teams)), default=0, format_func=lambda i: f"Team {i + 1}", required=True, key="tn_tap_team") or 0
            ui.html(ui.note(f"Tap a player to put them on Team {act + 1}; tap again to take them off.", 0, 12))
            tcss = "".join(f".st-key-tn_tap_{i} button {{ background:{TEAMC[S['hand'][p] % len(TEAMC)]} !important; border-color:{TEAMC[S['hand'][p] % len(TEAMC)]} !important; color:{ui.LIGHT} !important; }}"
                           for i, p in enumerate(picked) if S["hand"].get(p) is not None)
            ui.html(f"<style>{tcss}</style>")
            with st.container(horizontal=True, gap="small"):
                for pi, p in enumerate(picked):
                    on_t = S["hand"].get(p)

                    def tap(p=p, on_t=on_t, act=act):
                        if on_t is not None:
                            S["hand"].pop(p, None)
                        elif len([x for x in S["hand"].values() if x == act]) < size:
                            S["hand"][p] = act
                        S["ver"] += 1
                    st.button(p + (f" · Team {on_t + 1}" if on_t is not None else ""), key=f"tn_tap_{pi}", on_click=tap,
                              type="primary" if on_t is not None else "secondary")
    elif n_teams:
        cards = "".join(f"<div style='position:relative; padding:12px 14px 12px 20px; background:{ui.WASH}; border:1px solid {ui.RULE}'>"
                        f"<span style='position:absolute; left:0; top:0; bottom:0; width:6px; background:{TEAMC[i % len(TEAMC)]}'></span>"
                        f"<div style='font-size:12px; font-weight:600; letter-spacing:1.2px; text-transform:uppercase; color:{TEAMC[i % len(TEAMC)]}'>Team {i + 1}</div>"
                        f"<div style='display:flex; flex-wrap:wrap; gap:6px; margin-top:8px'>"
                        + "".join(f"<span style='padding:7px 12px; background:{TEAMC[i % len(TEAMC)]}; color:{ui.LIGHT}; font-size:14px'>{escape(p)}</span>" for p in g)
                        + f"</div><div style='font-size:12px; color:{ui.MUTED}; margin-top:8px'>Avg rating {round(sum(rating(p) for p in g) / len(g))}</div></div>"
                        for i, g in enumerate(groups))
        ui.html(f"<div class='tn-tgrid'>{cards}</div>")
        if build == "random":
            ui.html("<div style='height:14px'></div>")
            if st.button("Draw Again", key="tn_redraw"):
                S["shuffle"] += 1; S["order"] = None; st.rerun()
            ui.html("<div style='height:10px'></div>")
    if not n_teams:
        ui.html(ui.note(f"Pick at least {2 * size} players to make two teams of {size}.", 12, 13))

    full = [g for g in groups if len(g) == size]
    tname = lambda i: (S["names"].get(i) or " / ".join(groups[i])) if groups[i] else f"Team {i + 1}"  # noqa: E731
    if full and len(full) == n_teams:
        with st.expander("Team Names (Optional)"):
            ui.html(ui.note("Each team can pick its own name. Leave it blank to go by the players' names.", 0, 12))
            for i in range(n_teams):
                S["names"][i] = st.text_input(f"Team {i + 1}", value=S["names"].get(i, ""), placeholder=" / ".join(groups[i]), key=f"tn_rn_{i}_{'-'.join(groups[i])}").strip()

    # 4. seeding
    ui.html("<div class='tn-sec'>4. Seeding</div>")
    with st.container(key="skfull_tnseed"):
        sm = st.segmented_control("Seeding", ["rating", "random", "manual"], default=S["seed"], required=True, key="tn_s_seed", label_visibility="collapsed",
                                  format_func={"rating": "By Rating", "random": "Random", "manual": "Set by Hand"}.get) or S["seed"]
    if sm != S["seed"]:
        S["seed"] = sm
        if sm == "random":
            S["seed_shuffle"] += 1
        st.rerun()
    avg = [round(sum(rating(p) for p in g) / len(g)) if g else 0 for g in groups]
    by_r = sorted(range(n_teams), key=lambda i: -avg[i])
    if sm == "random":
        order = by_r[:]; random.Random(77 + S["seed_shuffle"]).shuffle(order)
    elif sm == "manual":
        order = S["order"] if S["order"] and sorted(S["order"]) == list(range(n_teams)) else by_r
        S["order"] = order
    else:
        order = by_r
    ui.html(ui.note({"rating": "Highest average rating is the #1 seed. Seeds decide who plays who first and who gets byes.",
                     "random": "Seeds are drawn at random. Pick Random again to redraw.", "manual": "Use the arrows to put the teams in order."}[sm], 6, 12))
    if sm == "random" and st.button("Redraw Seeds", type="tertiary", key="tn_reseed"):
        S["seed_shuffle"] += 1; st.rerun()
    for j, i in enumerate(order):
        with st.container(key=f"tn_seedrow_{j}"):
            c1, c2 = st.columns([5, 1], vertical_alignment="center")
            with c1:
                ui.html(f"<div style='display:grid; grid-template-columns:30px 12px minmax(0,1fr) auto; gap:12px; align-items:center; padding:6px 0; border-bottom:1px solid {ui.RULE}'>"
                        f"<span style='font-size:13px; color:{ui.MUTED}'>#{j + 1}</span>{ui.swatch(TEAMC[i % len(TEAMC)], 12, 12)}"
                        f"<span style='font-size:15px; font-weight:600'>{escape(tname(i))}</span><span style='font-size:13px; color:{ui.MUTED}'>{avg[i] or '—'}</span></div>")
            if sm == "manual":
                with c2:
                    def mv(j=j, dd=-1):
                        o = S["order"][:]; k = j + dd
                        if 0 <= k < len(o):
                            o[j], o[k] = o[k], o[j]; S["order"] = o
                    with st.container(horizontal=True, gap="small"):
                        st.button("↑", key=f"tn_up_{j}", on_click=mv, kwargs={"j": j, "dd": -1}, disabled=j == 0)
                        st.button("↓", key=f"tn_dn_{j}", on_click=mv, kwargs={"j": j, "dd": 1}, disabled=j == len(order) - 1)

    # 5. match length
    ui.html("<div class='tn-sec'>5. Match Length</div>")
    L = S["len"]
    for k, lab in T.STAGES[fmt]:
        c1, c2 = st.columns([1, 1.6], vertical_alignment="center")
        with c1:
            ui.html(f"<div style='font-size:14px; padding:6px 0'>{escape(lab)}</div>")
        with c2:
            v = st.segmented_control(lab, [1, 3, 5, 7, 9], default=L.get(k, T.DEFAULT_LEN[k]), format_func=lambda z: f"Bo{z}", required=True, key=f"tn_len_{fmt}_{k}",
                                     label_visibility="collapsed")
            L[k] = v or L.get(k, T.DEFAULT_LEN[k])

    # summary + create
    teams = [{"id": f"t{i + 1}", "name": tname(i), "players": groups[i], "rating": avg[i], "seed": order.index(i) + 1} for i in range(n_teams)]
    o = dict(O)
    if fmt == "rrp":
        o["k"] = min(int(o["k"]), n_teams)
    if fmt == "sw" and o.get("after") == "top4" and n_teams < 4:
        o["after"] = "top2"
    lo, hi = T.series_count(fmt, n_teams, o)
    preview = []
    round_lab = "First Round"
    if n_teams >= 2:
        tmp = {"_id": "preview", "format": fmt, "opts": o, "lengths": {**T.DEFAULT_LEN, **L}, "teams": teams, "manual": {}}
        tmp["matches"] = T.build(tmp)
        R0 = T.resolve(tmp, [])
        tm = {x["id"]: (x["seed"], x["name"], TEAMC[(int(x["id"][1:]) - 1) % len(TEAMC)]) for x in teams}
        first = [m for m in tmp["matches"] if m["round"] == 1 and m["stage"] in ("W", "RR", "SW")]
        if fmt in ("rr", "rrp", "sw"):
            round_lab = "Round 1"
        for m in first:
            r = R0[m["id"]]
            if r["status"] == "bye" and r["winner"] not in (None, T.BYE):
                preview.append((tm[r["winner"]], None))
            elif r["a"] in tm and r["b"] in tm:
                preview.append((tm[r["a"]], tm[r["b"]]))
    names_ok = len({x["name"].lower() for x in teams}) == len(teams)
    if S["name"] and any(x["name"].strip().lower() == S["name"].lower() for x in TOURS):
        st.warning(f"There's already a tournament called {S['name']}. You can still use it, but a different name is easier to find later.")
    ok = n_teams >= 2 and not pool and all(len(g) == size for g in groups) and S["name"] and names_ok
    why = ("Give the tournament a name" if not S["name"] else "Need at least 2 teams" if n_teams < 2
           else f"Put every player on a team first ({', '.join(pool)})" if pool else "Every team needs " + str(size) + " players" if not all(len(g) == size for g in groups)
           else "Two teams have the same name" if not names_ok else "")
    extra = len(picked) % size if size > 1 else 0

    def row(t, line=False):
        seed, name, col = t
        return (f"<div style='display:grid; grid-template-columns:4px 22px minmax(0,1fr); align-items:center; gap:8px; height:34px; padding-right:10px; "
                f"border-top:{'1px solid ' + ui.RULE if line else '0'}'><span style='align-self:stretch; background:{col}'></span>"
                f"<span style='font-size:11px; color:{ui.MUTED}'>{seed}</span><span style='font-size:14px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis'>{escape(name)}</span></div>")
    cards = ""
    for a_, b_ in preview:
        if b_ is None:
            cards += (f"<div style='border:1px dashed {ui.STEEL}'>{row(a_)}<div style='height:34px; display:flex; align-items:center; padding:0 10px 0 34px; "
                      f"border-top:1px dashed {ui.RULE}; font-size:13px; color:{ui.MUTED}'>Bye to Round 2</div></div>")
        else:
            cards += f"<div style='background:{ui.LIGHT}; border:1px solid {ui.RULE}'>{row(a_)}{row(b_, True)}</div>"
    tiles = [("Game", ts[S["title"]]["name"]), ("Teams", str(n_teams)), ("Team Size", f"{size}v{size}"),
             ("Format", T.FORMATS[fmt][0]), ("Series", f"{lo}–{hi}" if hi != lo else str(lo))]
    tile_html = "".join(f"<div style='padding:12px; background:{ui.LIGHT}; border:1px solid {ui.RULE}'>"
                        f"<div style='font-size:11px; font-weight:600; letter-spacing:1.2px; text-transform:uppercase; color:{ui.MUTED}'>{lab}</div>"
                        f"<div style='font-size:16px; font-weight:400; margin-top:6px; line-height:1.25'>{escape(v)}</div></div>" for lab, v in tiles)
    status = (f"<div style='margin-top:16px; padding:10px 12px; border-left:3px solid {ui.RUST}; background:{ui.LIGHT}; font-size:13px'>"
              + escape(why) + (f". {extra} player{'s' if extra > 1 else ''} left over: add or remove someone to even out the teams." if extra else ".") + "</div>"
              if why else ui.note("Ready to go. Results stay on this page, never the Series Log or regular stats.", 16, 13))
    ui.html(f"<div style='margin-top:28px; padding:18px; background:{ui.WASH}; border:1px solid {ui.RULE}'>"
            + ui.label("Summary")
            + f"<div style='display:grid; grid-template-columns:repeat(auto-fit, minmax(110px, 1fr)); gap:8px; margin-top:10px'>{tile_html}</div>"
            + (ui.label(round_lab, margin_top=20) + f"<div style='display:grid; grid-template-columns:repeat(auto-fill, minmax(220px, 1fr)); gap:8px; margin-top:10px'>{cards}</div>"
               if cards else "")
            + status + "</div>")
    if st.button("Create Tournament · Draw the Bracket", type="primary", width="stretch", disabled=not ok, key="tn_create"):
        doc = {"_id": data.next_tournament_id(), "name": S["name"], "date": pd.Timestamp(S["date"]).date().isoformat(), "title": S["title"],
               "size": size, "format": fmt, "opts": o, "lengths": {**T.DEFAULT_LEN, **L}, "teams": teams, "manual": {},
               "created": dt.datetime.now().isoformat(timespec="seconds"), "finished": False}
        doc["matches"] = T.build(doc)
        data.save_tournament(doc)
        ss.pop("tn_setup", None)
        for k in [k for k in ss if k.startswith("tn_s_") or k.startswith("tn_o_") or k.startswith("tn_len_")]:
            del ss[k]
        ss.tn_goto = doc["_id"]; ss.tn_view = "main"; ss.tn_form = False; ss["_kept_tn_tabs"] = "bracket"; ss.pop("tn_tabs", None); st.rerun()


# ===================================================================== the page
goers = K.goers


def go_tab(k):
    ss["tn_tabs"] = k


def open_match(tid, mid, pick="SERIES"):
    ss[f"tn_match_{tid}"] = mid; ss["tn_mp"] = pick; ss["_tn_land"] = True; go_tab("matches")


def vod_ids():
    return {v["_id"] for v in data.vod_index()}


def films():
    """The maps with a video to watch: their VOD results are in, and so is the link."""
    links = data.vod_links()
    return {x for x in vod_ids() if links.get(x)}


def scouted(tour):
    """This tournament's maps that have a VOD, as the Film Room reads them."""
    meta = {m["id"]: m for m in data.vod_targets()}; have = vod_ids()
    return F.maps([d for d in (data.vod(x["_id"]) for x in tour.maps if x["_id"] in have) if d], meta)


def best_kd(tour, m):
    ids_ = {x["_id"] for x in tour.R[m["id"]]["maps"]}; a = {}
    for p in tpms(tour.t["_id"]):
        if p["map_id"] in ids_:
            k, d = a.get(p["player"], (0, 0)); a[p["player"]] = (k + (p.get("kills") or 0), d + (p.get("deaths") or 0))
    return max(((n, k / max(d, 1)) for n, (k, d) in a.items()), key=lambda z: z[1]) if a else None


def picked(tour):
    """The match shown under the bracket: the one tapped, else the one being played, the next one, or the last."""
    t = tour.t; key = f"tn_sel_{t['_id']}"; R = tour.R
    if ss.get(key) not in R or R[ss.get(key)]["status"] in ("bye", "skipped"):
        up = T.next_up(t, R); live = [x for x in up if R[x]["status"] == "live"]; done = [m["id"] for m in t["matches"] if R[m["id"]]["status"] == "done"]
        ss[key] = (live or up or done[-1:] or [t["matches"][0]["id"]])[0]
    return ss[key]


def board_note(tour, m):
    """The line under a match: what it decides, or what it's waiting for."""
    t = tour.t; r = tour.R[m["id"]]; st_ = r["status"]; gf = m["stage"].endswith("GF")
    nxt = [d for d in T.dependents(t, m["id"]) if tour.R[d]["status"] != "skipped" and any(s.get("win") == m["id"] for s in (tour.ms[d]["a"], tour.ms[d]["b"]))]
    if st_ == "waiting":
        return "Waiting on " + " and ".join(escape(tour.src_text(s)[:1].lower() + tour.src_text(s)[1:]) for s, sd in ((m["a"], "a"), (m["b"], "b")) if r[sd] is None) + "."
    if st_ in ("live", "ready"):
        return reset_note(tour, m) if gf else f"The winner goes to the {escape(tour.ms[nxt[0]]['label'])}." if nxt else ""
    if st_ == "done":
        w = escape(tour.name(r["winner"]))
        if T.champion(t, tour.R, tour.maps, tour.kd) == r["winner"] and not nxt and not is_pool(m) and m["stage"][-2:] != "3P":
            return f"{w} won the tournament."
        return (f"{w} won, so the Bracket Reset decides it." if gf else f"{w} went on to the {escape(tour.ms[nxt[0]]['label'])}.") if nxt else ("Winner recorded without stats." if r["manual"] else "")
    return ""


def new_bracket(tour):
    t = tour.t; tid = t["_id"]; fmt = t["format"]; sel = picked(tour)
    k = goers("m", [m["id"] for m in t["matches"]], lambda mid: ss.__setitem__(f"tn_sel_{tid}", mid))
    st.html(f"<style>a.tv-c.{k(sel)} {{ border-color:{ui.INK}; box-shadow:inset 0 -2px 0 {ui.INK}; }}</style>")      # beside the drawing, so a tap doesn't play it again
    blurb = {"se": "Lose once and you're out.", "de": "Lose twice and you're out.", "rr": "Every team plays every other team. Best record wins.",
             "rrp": f"Everyone plays everyone, then the top {min(int(t['opts'].get('k', 3)), len(t['teams']))} go to the playoffs.", "sw": "Each round pairs teams with the same record."}[fmt]
    if fmt in ("se", "de"):
        ui.html("<div style='height:18px'></div>" + V.bracket(tour, "", k))
    else:
        standings_table(tour)
        pool = [m for m in t["matches"] if is_pool(m)]
        for r_ in sorted({m["round"] for m in pool}):
            byes = [m for m in pool if m["round"] == r_ and m["b"].get("bye")]
            ui.html(ui.label(f"Round {r_}" + (f" · {tour.name(byes[0]['a']['team'])} has a bye" if byes else ""), margin_top=34 if r_ == 1 else 24) + "<div style='height:10px'></div>"
                    + V.cards(tour, [m for m in pool if m["round"] == r_ and not m["b"].get("bye")], k))
        if fmt == "sw" and max(m["round"] for m in pool) < int(t["opts"].get("rounds", 3)):
            ui.html(ui.note("The next round is drawn as soon as this one is finished: teams on the same record play each other, no rematches.", 12, 12))
        if any(m["stage"] == "PW" for m in t["matches"]):
            ui.html(ui.h2("Playoffs", margin_top=44) + "<div style='height:18px'></div>" + V.bracket(tour, "P", k))
        elif "SF" in tour.ms:
            ui.html(ui.h2("Final", margin_top=44) + "<div style='height:16px'></div>" + V.cards(tour, [tour.ms["SF"]], k))
    ui.html(ui.note(blurb, 14, 12) + "<div style='height:64px'></div>")
    m = tour.ms[sel]; r = tour.R[sel]
    k2 = goers("t", range(len(r["maps"])), lambda i: open_match(tid, sel, r["maps"][i]["_id"]))
    ui.html(V.board(tour, m, None, k2, board_note(tour, m), films()))
    if r["maps"]:
        ui.html("<div style='height:18px'></div>")
        series_board(tour, m, r)
    ui.html("<div style='height:16px'></div>")
    with st.container(horizontal=True, gap="small"):
        if r["maps"]:
            st.button("Full Match: VODs, Fights and Maps →" if vod_ids() & {x["_id"] for x in r["maps"]} else "Full Match →", key="tn_full", on_click=open_match, args=(tid, sel))
        if CAN_EDIT and r["status"] in ("ready", "live"):
            st.button(f"Enter Map {len(r['maps']) + 1}", key="tn_enter_here", type="primary", on_click=start_entry, args=(tour, sel))


def new_match(tour, m):
    t = tour.t; tid = t["_id"]; r = tour.R[m["id"]]
    maps_ = {x["_id"]: x for x in r["maps"]}
    pick = ss["tn_mp"] = ss["tn_mp"] if ss.get("tn_mp") in maps_ else "SERIES"
    land = bool(ss.pop("_tn_land", False)); film_ = pick in films()
    K.land_here("tn_top_of_match", land and not film_, hold=True)
    st.button("All Matches", key="cbback_matches", on_click=lambda: ss.__setitem__(f"tn_match_{tid}", None))
    K.land_here("tn_top_of_film", land and film_, hold=True)            # straight to a video: all of it on the screen
    ui.screen("tn_mp", pick)
    k = goers("t", ["SERIES", *maps_], lambda v: ss.__setitem__("tn_mp", v)) if maps_ else lambda v: ""
    ui.html(V.board(tour, m, pick, lambda i: k(r["maps"][i]["_id"]), board_note(tour, m), films(), k("SERIES")))
    if not maps_:
        return
    ids_ = [x for x in maps_ if x in vod_ids()]
    K.lend_colors(tour.color[r["a"]], tour.color[r["b"]])
    film = lambda **how: embed.show("film.py", season=t["title"], key="tn_film", tabs=lambda: "map", maps_at="Maps & Modes in Visualizations", **how)  # noqa: E731
    if pick == "SERIES":
        ui.html("<div style='height:26px'></div>")
        series_board(tour, m, r)
        if len(ids_) > 1:
            film(only=ids_, pick="SERIES")
        return
    x = maps_[pick]
    title = (f"<div style='margin-top:24px'><div role='heading' aria-level='2' style='font-size:28px; font-weight:300; line-height:1.15'>{escape(x['map'])}</div><div style='font-size:13.5px; color:{ui.MUTED}; margin-top:4px'>"
             f"Map {x['map_no']} · {MODEN.get(x['mode'], x['mode'])} · {x['score_a']}–{x['score_b']}{' · ' + ui.mmss(x['length_sec']) if x.get('length_sec') else ''} · won by {escape(tour.name(r['a'] if x['winner'] == 'A' else r['b']))}</div></div>")

    def board():
        ui.html("<div style='height:10px'></div>")
        scoreboard(tour, x)
        ui.html("<div style='height:26px'></div>")
    if pick in ids_:
        film(only=[pick], pick=pick, head=title, board=board)          # the video first; its Breakdown opens with the scoreboard
    else:
        ui.html(title)
        board()
        ui.html(ui.note("This map has no VOD yet. Once its results are added, the video, fights, hills and heatmaps show here.", 0, 13))


def new_matches(tour):
    t = tour.t; tid = t["_id"]; R = tour.R
    ui.screen("tn_match", ss.get(f"tn_match_{tid}") if ss.get(f"tn_match_{tid}") in tour.ms else "list")
    if ss.get(f"tn_match_{tid}") in tour.ms:
        return new_match(tour, tour.ms[ss[f"tn_match_{tid}"]])
    at = {m["id"]: i for i, m in enumerate(t["matches"])}
    ms = sorted((m for m in t["matches"] if R[m["id"]]["status"] in ("live", "done")), key=lambda m: (R[m["id"]]["status"] != "live", -at[m["id"]]))
    left_ = [m for m in t["matches"] if R[m["id"]]["status"] in ("ready", "waiting")]
    if ms:
        k = goers("m", [m["id"] for m in ms], lambda mid: open_match(tid, mid))
        own = [(m["id"], x["_id"]) for m in ms for x in R[m["id"]]["maps"]]; kv = goers("v", own, lambda p: open_match(tid, *p)); seen = films(); n_v = sum(x in seen for _, x in own)
        ui.html(ui.h2("Matches", margin_top=30, right=f"<span style='font-size:13px; color:{ui.MUTED}'>{len(ms)} series · {len(tour.maps)} maps{f' · {n_v} VOD' + 's' * (n_v != 1) if n_v else ''}</span>")
                + "".join(V.match_row(tour, m, best_kd(tour, m), k(m["id"]), lambda i, m=m: kv((m["id"], R[m["id"]]["maps"][i]["_id"])), seen) for m in ms))
    if left_:
        ui.html(ui.h2("Still to Play", margin_top=44 if ms else 30) + V.todo(tour, left_))
    ui.html(ui.note("Tournament games stay on this page: they aren't in the Series Log and don't count toward regular stats.", 16, 12))


def team_play(tour, ms):
    """How each team plays together, from its VODs: rows for V.duos."""
    P = F.fights(ms)["players"]; G = F.spacing(ms); sn = F.snd(ms)["players"]; rows = []
    for x, tm in tour.teams.items():
        q = [p for p in tm["players"] if p in P]
        if not q:
            continue
        gaps = [G[p]["gap"] for p in q if p in G and G[p]["gap"] is not None]
        n = lambda f, src=P: sum(src.get(p, {}).get(f, 0) for p in q)  # noqa: E731
        d, tr, ow, ol, cw, ct = n("deaths"), n("traded"), n("open_k"), n("open_d"), n("clutch_wins", sn), n("clutch_n", sn)
        gap = sum(gaps) / len(gaps) if gaps else None
        rows.append((x, tm["name"], {"gap": ((gap or 0) / 6, "—" if gap is None else f"{gap:.1f}s", "of sprinting"), "traded": (tr / max(d, 1), ui.pct(tr / max(d, 1)), f"{int(tr)} of {int(d)} deaths"),
                                     "open": (ow / max(ow + ol, 1), ui.pct(ow / max(ow + ol, 1)), f"{int(ow)} of {int(ow + ol)}"), "clutch": (cw / max(ct, 1), str(int(cw)), f"of {int(ct)} chances")}))
    return rows


def new_stats(tour):
    """One menu for everything, one thing at a time: the overview, the teams, then every figure from the VODs."""
    t = tour.t
    ui.html("<div style='height:18px'></div>")
    scope = "this"
    if len(TOURS) > 1:
        scope = st.segmented_control("Scope", ["this", "all"], default="this", required=True, key="tn_scope", label_visibility="collapsed",
                                     format_func={"this": "This Tournament", "all": "All Tournaments"}.get) or "this"
        ui.html("<div style='height:8px'></div>")
    tours_ = [tour] if scope == "this" else [Tour(d) for d in TOURS]
    tids = {tt.t["_id"] for tt in tours_}
    stats = any(p["tournament_id"] in tids for p in TD["t_player_matches"])
    won = V.honors(tours_, fmt_date) if scope == "all" and any(FIN.get(x) for x in tids) else ""
    run = V.road(tour) if scope == "this" else ""
    ids_ = [x["_id"] for tt in tours_ for x in tt.maps if x["_id"] in vod_ids()]
    seen = {x["mode"] for tt in tours_ for x in tt.maps if x["_id"] in ids_}
    items = ([("", "Overview")] if stats else []) + ([("", "Past Winners")] if won else []) + ([("", "Teams")] if stats or run else []) + [(g, v) for g, v, m_ in K.FILM_VIEWS if seen & set(m_)]
    if not items:
        ui.splash("No stats yet", "Stats show up here once maps are entered with player stats. Winner-only results count in the bracket but have no stats.", "The scoreboard is napping")
        return
    key = "tn_stat"
    def lend(x):
        for tt in tours_:
            m = next((m for m in tt.t["matches"] if any(y["_id"] == x for y in tt.R[m["id"]]["maps"])), None)
            if m:
                K.lend_colors(tt.color[tt.R[m["id"]]["a"]], tt.color[tt.R[m["id"]]["b"]])
    film = lambda view: embed.show("film.py", season=t["title"], key="tn_film", tabs=lambda: "players", only=ids_, pick=None, view=view,  # noqa: E731
                                   maps_at="Maps & Modes in Visualizations", go=lambda v: ss.__setitem__(key, v), lend=lend)
    small = lambda x: f"<span style='font-size:13px; color:{ui.MUTED}'>{x}</span>"  # noqa: E731
    n_maps = sum(len(tt.maps) for tt in tours_); done = sum(1 for tt in tours_ for m in tt.t["matches"] if tt.R[m["id"]]["status"] == "done")
    count = f"{n_maps} map{'s' if n_maps != 1 else ''} · {done} series finished"

    find.bar("tn", [find.entry(v, g or "Stats", f"x:{key}|{g}|{v}", f"{g}|{v}") for g, v in items], lambda x: ss.__setitem__(key, x.to), "Stat")
    ui.html("<div style='height:4px'></div>")

    @K.part
    def views():
        view, body = K.explorer(key, items, accordion=True, sections=True)
        with body:
            if view == "Overview":
                ui.html(K.h2("Overview", right=small(count)) + "<div style='height:12px'></div>")
                stats_tab(tour, scope, "players", between=(lambda: film("HEADLINES")) if ids_ else None)
            elif view == "Past Winners":
                ui.html(K.h2("Past Winners") + won)
            elif view == "Teams":
                stats_tab(tour, scope, "teams")
                duo = "Duos" if t["size"] == 2 else "Team Play"
                ms = scouted(tour) if scope == "this" and ids_ and t["size"] > 1 else []
                if ms:
                    ui.html(ui.h2(duo, margin_top=44, right=small(f"From {len(ms)} VOD{'s' if len(ms) != 1 else ''}"))
                            + ui.note(f"Distance apart: how long a sprint to the {'partner' if t['size'] == 2 else 'nearest teammate'} takes.", 10, 13)
                            + V.duos(team_play(tour, ms), tour.color))
                if run:
                    ui.html(ui.h2("Road to the Final" if t["format"] in ("se", "de") else "Round by Round", margin_top=44) + run)
            else:
                film(view)
        K.explored()


# ---------------------------------------------------------------- Setup: everything that needs the password
def start_entry(tour, mid, x=None):
    """Opens the map entry form for a match: a new map, or one already saved."""
    rows = [p for p in tpms(tour.t["_id"]) if p["map_id"] == x["_id"]] if x else None
    ss.tn_entry = {"tid": tour.t["_id"], "mid": mid, "draft": me.new_draft(ts[tour.t["title"]], x, rows) if x else me.new_draft(ts[tour.t["title"]])}
    ss.tn_view = "entry"; ss["_kept_tn_tabs"] = "setup"; ss.pop("tn_tabs", None)


def saved_line(tour):
    """After a map is saved: what it did to the bracket."""
    flash = ss.pop("tn_flash", None)
    if not flash or flash.get("tid") != tour.t["_id"] or flash["mid"] not in tour.ms:
        return
    m = tour.ms[flash["mid"]]; r = tour.R[m["id"]]; ss["_tn_ed"] = m["id"]
    msg = f"Map saved. {m['label']}: {tour.side_name(m, 'a')} {r['wa']}–{r['wb']} {tour.side_name(m, 'b')}."
    if r["status"] == "done":
        msg = f"Map saved. {tour.name(r['winner'])} win the {m['label']}."
        ss.pop(f"tn_sel_{tour.t['_id']}", None)
    ui.html(f"<div style='margin-top:18px; padding:12px 16px; background:{ui.BLUE}; color:{ui.LIGHT}; font-size:14px'>{escape(msg)}</div>")


def confirm(flag, text, yes, do):
    st.warning(text)
    a, b = st.columns(2)
    if a.button(yes, type="primary", key=f"{flag}_yes"):
        do(); ss.pop(flag, None); st.rerun()
    if b.button("Keep It", key=f"{flag}_no"):
        ss.pop(flag, None); st.rerun()


def results_admin(tour):
    t = tour.t; tid = t["_id"]; R = tour.R; have = vod_ids()
    saved_line(tour)
    up = T.next_up(t, R)
    ui.html(ui.h2("Enter Results", margin_top=30, right=f"<span style='font-size:13px; color:{ui.MUTED}'>{escape(t['name'])}</span>")
            + ui.note("The series that can be played now, in whatever order suits who's around." if up else "Every series has been played.", 10, 13))
    for mid in up:
        m = tour.ms[mid]; r = R[mid]
        with st.container(key=f"tn_row_{mid}"):
            c1, c2 = st.columns([1.7, 1.5], vertical_alignment="center")
            with c1:
                ui.html(f"<div style='padding:10px 0'><div style='font-size:12px; color:{ui.MUTED}'>{escape(m['label'])} · Bo{m['bo']}{' · Live' if r['status'] == 'live' else ''}</div><div style='font-size:19px; margin-top:4px'>{escape(tour.name(r['a']))} "
                        + (f"<b style='font-weight:600'>{r['wa']}–{r['wb']}</b>" if r["status"] == "live" else f"<span data-sc style='color:{ui.MUTED}'>vs</span>") + f" {escape(tour.name(r['b']))}</div></div>")
            with c2, st.container(horizontal=True, gap="small", horizontal_alignment="right"):
                st.button(f"Enter Map {len(r['maps']) + 1}", type="primary", key=f"tn_e_{mid}", on_click=start_entry, args=(tour, mid))
                with st.popover("Winner Only"):
                    ui.html(ui.note("For a series you don't want to enter stats for. Any maps already entered for it are kept.", 0, 13))
                    for side in ("a", "b"):
                        if st.button(f"{tour.name(r[side])} Won", key=f"tn_man_{mid}_{side}", width="stretch"):
                            t.setdefault("manual", {})[mid] = side
                            data.save_tournament(t); ss.pop(f"tn_sel_{tid}", None); ss["_tn_ed"] = mid; st.rerun()
    if PRACTICE and up:
        rng = random.Random()
        with st.container(horizontal=True, gap="small", key="tn_sims"):
            if st.button("Simulate a Map", key="tn_sim_map"):
                sim_map(t, up[0], rng); after_save(t); st.rerun()
            if st.button("Simulate the Series", key="tn_sim_series"):
                sim_series(t, up[0], rng); st.rerun()
            if st.button("Simulate the Rest", key="tn_sim_rest"):
                with st.spinner("Simulating..."):
                    sim_rest(t, rng)
                st.rerun()
    # what's been entered, one series at a time
    ms = [m for m in t["matches"] if R[m["id"]]["maps"] or R[m["id"]]["manual"]][::-1]
    if not ms:
        return
    n_v = sum(x["_id"] in have for x in tour.maps)
    ui.html(ui.h2("Results Entered", margin_top=48, right=f"<span style='font-size:13px; color:{ui.MUTED}'>{n_v} of {len(tour.maps)} maps with a VOD</span>") + "<div style='height:14px'></div>")
    lab = {}
    for m in ms:
        r = R[m["id"]]; sc = "winner only" if r["manual"] else f"{r['wa']}–{r['wb']}"
        lab[m["id"]] = f"{m['label']} · {tour.name(r['a'])} vs {tour.name(r['b'])} · {sc}"
    if "_tn_ed" in ss:                                       # the one just recorded
        ss["tn_ed_pick"] = ss.pop("_tn_ed")
    if ss.get("tn_ed_pick") not in lab:
        ss.pop("tn_ed_pick", None)
    mid = st.selectbox("Series", list(lab), format_func=lab.get, key="tn_ed_pick", label_visibility="collapsed")
    m = tour.ms[mid]; r = R[mid]; lock = T.locked(t, R, mid); need = m["bo"] // 2 + 1
    if not r["manual"] and (max(r["wa"], r["wb"]) > need or min(r["wa"], r["wb"]) >= need):
        ui.html(f"<div style='margin-top:10px; padding:10px 12px; border-left:3px solid {ui.RUST}; font-size:13px'><b style='font-weight:600'>Check the results:</b> {r['wa']}–{r['wb']} is more maps than a Bo{m['bo']} needs "
                f"(first to {need}). This can happen after editing a map. Edit or delete the extra map so the score is right.</div>")
    for i, x in enumerate(r["maps"]):
        with st.container(key=f"tn_row_{x['_id']}"):
            c1, c2 = st.columns([1.7, 1.5], vertical_alignment="center")
            with c1:
                ui.html(f"<div style='display:grid; grid-template-columns:64px minmax(0,1fr) auto; gap:14px; align-items:center; padding:7px 0'><div>{ui.img_tag(x['map'])}</div><div><div style='font-size:14px; font-weight:600'>Map {x['map_no']} · {escape(x['map'])}</div>"
                        f"<div style='font-size:12.5px; color:{ui.MUTED}'>{SHORT.get(x['mode'], x['mode'])} · won by {escape(tour.name(r['a'] if x['winner'] == 'A' else r['b']))}</div></div><span style='font-size:15px'>{x['score_a']}–{x['score_b']}</span></div>")
            with c2, st.container(horizontal=True, gap="small", horizontal_alignment="right"):
                if st.button("VOD Added ✓" if x["_id"] in have else "Add VOD", key=f"tn_vod_{x['_id']}", help="Opens League Admin → VOD Results in the Scorekeeper, where the reader's results file is added."):
                    ss["sk_admin"] = "vod"; ss["_sk_land"] = True
                    st.switch_page("pages/12_Scorekeeper.py")
                st.button("Edit", key=f"tn_edm_{x['_id']}", on_click=start_entry, args=(tour, mid, x))
                if i == len(r["maps"]) - 1 and not lock and st.button("Delete", key=f"tn_delm_{x['_id']}"):
                    ss.tn_confirm_delm = x["_id"]
        if ss.get("tn_confirm_delm") == x["_id"]:
            def drop(x=x):
                data.delete_tmap(x["_id"])
                if T.redraw_after(t, R, mid):
                    data.save_tournament(t)
            confirm("tn_confirm_delm", f"Delete map {x['map_no']} ({x['map']})? Its player stats go too.", "Yes, Delete", drop)
    if r["manual"]:
        ui.html(ui.note(f"Winner recorded without stats: {escape(tour.name(r['winner']))}.", 10, 13))
    ui.html("<div style='height:8px'></div>")
    if lock:
        ui.html(ui.note("Locked: a match that depends on this result has already started. Undo that one first.", 4, 12))
    elif st.button("Undo This Result" if r["status"] == "done" else "Clear This Series", key="tn_undo"):
        ss.tn_confirm_undo = mid
    if ss.get("tn_confirm_undo") == mid:
        def undo():
            later = [d for d in T.dependents(t, mid) if tour.ms[d]["stage"] == "SW"]      # a Swiss round drawn from this result goes too
            if later:
                t["matches"] = [x for x in t["matches"] if x["id"] not in later]
            t.get("manual", {}).pop(mid, None)
            data.save_tournament(t); data.clear_tmatch(tid, mid); ss.pop(f"tn_sel_{tid}", None)
        confirm("tn_confirm_undo", f"Clear {m['label']}? Its maps and player stats are deleted and the bracket goes back to before it was played.", "Yes, Clear It", undo)


def new_setup(tour):
    ui.screen("tn_setup", "form" if CAN_EDIT and ss.get("tn_form") else "main" if CAN_EDIT else "locked")
    if not CAN_EDIT:
        with st.container(key="tn_lock"):
            unlock_box("run a tournament")
        return
    if ss.get("tn_form"):
        setup_view()
        return
    if tour:
        results_admin(tour)
    ui.html(ui.h2("Tournaments", margin_top=52 if tour else 30) + ui.note("A new one: pick the game, the format, the players and the match lengths, and the bracket is drawn for you.", 10, 13) + "<div style='height:14px'></div>")
    with st.container(horizontal=True, gap="small", vertical_alignment="center"):
        if st.button("New Tournament", type="primary", key="tn_new"):
            ss.tn_form = True; st.rerun()
        if tour and st.button(f"Delete {tour.t['name']}", key="tn_delete"):
            ss.tn_confirm_del = tour.t["_id"]
        if not PRACTICE:
            st.button("Switch to Practice Mode", type="tertiary", on_click=cb_practice, args=(True,), key="tn_practice_on")
            if PW is not None and st.button("Log Out", type="tertiary", key="tn_logout"):
                ss.sk_auth = False; st.rerun()
    if tour and ss.get("tn_confirm_del") == tour.t["_id"]:
        def gone():
            data.delete_tournament(tour.t["_id"]); ss.pop("tn_cur", None)
        confirm("tn_confirm_del", f"Delete {tour.t['name']}, its bracket and every map and stat entered for it? This can't be undone.", "Yes, Delete It", gone)


def new_page():
    st.html(V.css())
    tour = None
    if TOURS:
        doc = SEL or TOURS[0]
        if T.advance(doc, tmaps(doc["_id"]), team_kd(doc["_id"])):
            data.save_tournament(doc); st.rerun()
        tour = Tour(doc)
        if not form_open:
            ui.html(V.event(tour, fmt_date) + "<div style='height:14px'></div>")
    tab = embed.kept_tabs("tn_tabs", {"bracket": "Bracket", "matches": "Matches", "stats": "Advanced Stats", "setup": "Setup"} if tour else {"bracket": "Tournaments", "setup": "Setup"})
    if tab == "setup":
        new_setup(tour)
    elif not tour:
        ui.splash("No tournaments yet", "Head to Setup to start one: pick the players, the format and the match lengths, and the bracket is drawn for you.", "The bracket has one seed so far")
    else:
        {"bracket": new_bracket, "matches": new_matches, "stats": new_stats}[tab](tour)


# ===================================================================== route
if view == "entry":
    entry_view()
    page.stop()
new_page()
