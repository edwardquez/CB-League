"""Series Log: every series, newest first: its maps in order and who won each, with a full recap a tap away."""
import math

import streamlit as st

from cbl import data
from cbl.ui import page, styles as ui
from cbl.ui.callout_map import M as TC          # the two teams' colours, as the Film Room has them: rust and blue

page.start("Series Log")
# ?series=BO7-S001 opens that recap (a shared link, or a record's own series), in the season it was played
qp = st.query_params.get("series")
if qp and "sl_from" not in st.session_state:
    st.session_state["sl_from"] = qp
    st.session_state[f"sl_open_{qp}"] = 0
    its = next((s["title"] for s in data.load_docs()["series"] if s["_id"] == qp), None)
    if its and st.session_state.get("season") not in ("ALL", its):
        st.session_state["season"] = st.session_state["_pick_season"] = its
season = page.header("Series Log")
e = data.engine(page.title_id(season))
ts = data.titles()
if e.series.empty:
    ui.splash(f"No {ts.get(season, {}).get('name', '')} series yet", "Series show up here as soon as they are entered in the Scorekeeper.", "Waiting on a lobby")
    page.stop()

S, MP, PM = e.series, e.maps, e.pm
mvps = e.series_mvps()
vods = {v["_id"] for v in data.vod_index()}
MODE = {"HP": "Hardpoint", "SND": "SnD", "OVL": "Overload", "HJ": "Hijack"}
LONG = {"HP": "Hardpoint", "SND": "Search and Destroy", "OVL": "Overload", "HJ": "Hijack"}
many = lambda n, w: f"{n} {w}{'' if n == 1 else 's'}"  # noqa: E731


def snum(r) -> str:
    t = ts.get(r["title"], {}).get("short", r["title"])
    return f"Series {int(r['series_no'])}" if season != "ALL" else f"{t} Series {int(r['series_no'])}"


rows = S.iloc[::-1].to_dict("records")                                      # newest first
maps_of = {k: g.sort_values("map_no").to_dict("records") for k, g in MP.groupby("series_id")}


def kinds(r) -> set:
    """What a series was: a sweep, one that went the distance, one won from two maps down, a 4v4, or cut short."""
    ms = maps_of.get(r["_id"], [])
    a, b, w = int(r["wins_a"]), int(r["wins_b"]), r["winner"]
    out = set()
    if w in ("A", "B") and min(a, b) == 0:
        out.add("sweep")
    if len(ms) == int(r["best_of"]):
        out.add("final")
    if w in ("A", "B"):
        down = most = 0
        for m in ms:
            down += -1 if m["winner"] == w else 1 if m["winner"] in ("A", "B") else 0
            most = max(most, down)
        if most >= 2:
            out.add("back")
    if r["format"] == "4v4":
        out.add("four")
    if r["ended_early"]:
        out.add("early")
    return out


KD = {r["_id"]: kinds(r) for r in rows}

# ============================================================================ the season at a glance, and whose series to show
KN = [("all", "Series Played", len(rows))] + [(k, lab, sum(k in v for v in KD.values())) for k, lab in (
    ("sweep", "Sweep" if sum("sweep" in v for v in KD.values()) == 1 else "Sweeps"), ("final", "Went to the Final Map"), ("back", "Won From Two Maps Down"), ("four", "4v4"), ("early", "Ended Early"))]
KN = [q for q in KN if q[2]]
people = sorted({p for r in rows for p in list(r["team_a"]) + list(r["team_b"])})
kind = st.session_state.get("sl_kind", "all")
kind = kind if kind in [q[0] for q in KN] else "all"
who = st.session_state.get("sl_who")
who = who if who in people else None


def pick(k, v, off):
    st.session_state[k] = off if st.session_state.get(k) == v else v


def side_of(r, p) -> str | None:
    return "A" if p in r["team_a"] else "B" if p in r["team_b"] else None


A_, B_ = TC.a, TC.b
on_bg = f"color-mix(in srgb, {ui.INK} 8%, transparent)"
ui.html(f"""<style>
/* a figure with a button laid over all of it */
[class*="st-key-slk_"], [class*="st-key-slp_"] {{ position:relative; gap:0 !important; height:100%; }}
[class*="st-key-slk_"] [data-testid="stElementContainer"]:has([data-testid="stButton"]), [class*="st-key-slp_"] [data-testid="stElementContainer"]:has([data-testid="stButton"]) {{ position:absolute; inset:0; z-index:3; margin:0 !important; height:100%; }}
[class*="st-key-slk_"] [data-testid="stButton"], [class*="st-key-slk_"] button, [class*="st-key-slp_"] [data-testid="stButton"], [class*="st-key-slp_"] button {{ width:100%; height:100%; opacity:1; }}
[class*="st-key-slk_"] button, [class*="st-key-slp_"] button {{ opacity:0; cursor:pointer; }}
.st-key-sl_glance [data-testid="stHorizontalBlock"], .st-key-sl_people [data-testid="stHorizontalBlock"] {{ gap:0 !important; }}
.st-key-sl_glance {{ margin-top:20px; border-top:2px solid {ui.INK}; }}
.sl-k {{ padding:16px 14px 12px; min-height:92px; border-bottom:3px solid {ui.RULE}; transition:border-color .2s, background .2s; }}
.sl-k.on {{ border-bottom-color:{ui.INK}; background:{on_bg}; }} [class*="st-key-slk_"]:hover .sl-k:not(.on), [class*="st-key-slp_"]:hover .sl-p:not(.on) {{ border-bottom-color:{ui.STEEL}; }}
.sl-k b {{ display:block; font-size:38px; font-weight:300; line-height:1; }} .sl-k > span {{ display:block; font-size:13px; line-height:1.3; color:{ui.MUTED}; margin-top:9px; }}
.st-key-sl_people {{ margin-top:4px; }}
/* every player is a button: a faint line between one and the next, and the whole cell lights up under the pointer */
.sl-p {{ position:relative; padding:14px 14px 12px; border-bottom:3px solid {ui.RULE}; transition:border-color .2s, background .2s; }} .sl-p.on {{ border-bottom-color:{ui.INK}; background:{on_bg}; }}
.sl-p::before {{ content:''; position:absolute; left:0; top:11px; bottom:11px; width:1px; background:{ui.RULE2}; }} .st-key-sl_people [data-testid="stColumn"]:first-child .sl-p::before {{ display:none; }}
[class*="st-key-slk_"]:hover .sl-k:not(.on), [class*="st-key-slp_"]:hover .sl-p:not(.on) {{ background:color-mix(in srgb, {ui.INK} 5%, transparent); }}
.sl-p .n {{ display:flex; flex-wrap:wrap; justify-content:space-between; align-items:baseline; gap:0 6px; font-size:15px; font-weight:600; }} .sl-p .n span {{ white-space:nowrap; font-weight:400; font-size:13px; color:{ui.MUTED}; font-variant-numeric:tabular-nums; }}
.sl-f {{ display:flex; gap:3px; margin-top:9px; height:14px; align-items:center; }} .sl-f i {{ flex:0 1 9px; min-width:3px; height:4px; background:{ui.STEEL}; }} .sl-f i.w {{ height:14px; background:{ui.INK}; }} .sl-f i.l {{ height:14px; background:transparent; box-shadow:inset 0 0 0 1px {ui.STEEL}; }}
[class*="st-key-slk_"]:has(button:focus-visible) .sl-k, [class*="st-key-slp_"]:has(button:focus-visible) .sl-p {{ outline:2px solid {ui.INK}; outline-offset:-2px; }}
@media (max-width: 1100px) {{
  .st-key-sl_glance [data-testid="stHorizontalBlock"], .st-key-sl_people [data-testid="stHorizontalBlock"] {{ flex-flow:row wrap !important; }}
  .st-key-sl_glance [data-testid="stColumn"] {{ flex:0 0 {100 / (3 if len(KN) % 3 == 0 or len(KN) == 5 else 2):.3f}% !important; width:auto !important; min-width:0 !important; }}
  .st-key-sl_people [data-testid="stColumn"] {{ flex:0 0 {100 / (3 if len(people) in (3, 5, 6, 9) else 4):.3f}% !important; width:auto !important; min-width:0 !important; }}
  .st-key-sl_people [data-testid="stColumn"]:nth-child({3 if len(people) in (3, 5, 6, 9) else 4}n + 1) .sl-p::before {{ display:none; }}
  :is(.st-key-sl_glance, .st-key-sl_people) [data-testid="stMarkdownContainer"] {{ margin-bottom:0 !important; }}   /* so a second row starts under the first, not on its line */
  .sl-k {{ padding:12px 8px 10px; min-height:84px; }} .sl-k b {{ font-size:32px; }} .sl-k > span {{ font-size:12px; }}
  .sl-p {{ padding:11px 10px 10px; }} .sl-p .n {{ display:block; font-size:14.5px; }} .sl-p .n span {{ display:block; font-size:12px; margin-top:1px; }} .sl-f {{ gap:2px; margin-top:7px; height:12px; }} .sl-f i.w, .sl-f i.l {{ height:12px; }}
}}
@media (max-width: 640px) {{ .sl-k {{ min-height:{98 if any(len(q[1]) > 16 for q in KN) else 84}px; }} }}     /* one that takes two lines doesn't leave the others' line above its own */
/* a series */
.sl-m {{ font-size:13px; line-height:1.4; color:{ui.MUTED}; }} .sl-m b {{ font-weight:600; font-size:14px; color:{ui.INK}; }}
.sl-t {{ display:grid; grid-template-columns:5px minmax(0,1fr) 24px; gap:12px; align-items:center; font-size:17px; min-height:36px; margin-top:4px; color:{ui.MUTED}; }} .sl-t:first-of-type {{ margin-top:10px; }}
.sl-t i {{ height:24px; background:var(--c); }} .sl-t b {{ font-weight:400; font-size:26px; line-height:1; text-align:right; }} .sl-t.w {{ color:{ui.INK}; font-weight:600; }} .sl-t.w b {{ font-weight:500; }}
.sl-v {{ display:flex; flex-wrap:wrap; align-items:center; gap:6px 8px; margin:9px 0 10px; font-size:13px; color:{ui.MUTED}; }} .sl-v b {{ font-weight:600; color:{ui.BLUE}; }}
.sl-g {{ font-size:10.5px; font-weight:600; letter-spacing:.8px; text-transform:uppercase; padding:3px 7px; border:1px solid {ui.RULE2}; color:{ui.MUTED}; white-space:nowrap; line-height:1.1; }}
/* its maps: every photo the same size, whatever the series needed; the bar under one is the team that won it */
[class*="st-key-slf_"] {{ position:relative; display:grid !important; grid-template-columns:repeat(5, minmax(0, 1fr)); gap:10px 6px !important; }}
[class*="st-key-slf_"] > [data-testid="stElementContainer"]:first-child {{ grid-column:1 / -1; grid-row:1 / span var(--r5); width:100% !important; }}
[class*="st-key-slf_"] > [data-testid="stElementContainer"]:not(:first-child) {{ z-index:3; width:100% !important; margin:0 !important; height:86px; }}
[class*="st-key-slf_"] [data-testid="stButton"], [class*="st-key-slf_"] button {{ width:100%; height:100%; min-height:0; }} [class*="st-key-slf_"] button {{ opacity:0; cursor:pointer; }}
{" ".join(f'[class*="st-key-slf_"] > [data-testid="stElementContainer"]:nth-child({k + 2}) {{ grid-area:{k // 5 + 1} / {k % 5 + 1}; }}' for k in range(9))}
.sl-film {{ display:grid; grid-template-columns:repeat(5, minmax(0, 1fr)); gap:10px 6px; }}
.sl-s {{ position:relative; display:block; height:86px; box-sizing:border-box; border-bottom:6px solid var(--c); overflow:hidden; background:{ui.TRACK}; }}
.sl-s img {{ display:block; width:100%; height:100%; object-fit:cover; transition:transform .35s; }}
.sl-s::after {{ content:''; position:absolute; inset:0; background:linear-gradient(to top, rgba(8,14,26,.88), rgba(8,14,26,.16) 56%, rgba(8,14,26,.66)); }}
.sl-s span {{ position:absolute; z-index:1; left:9px; right:5px; color:#F4F6F4; font-size:13px; line-height:1.25; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.sl-s .o {{ top:6px; font-size:11px; }} .sl-s .m {{ bottom:21px; font-weight:600; }} .sl-s .r {{ bottom:4px; font-variant-numeric:tabular-nums; }}
.sl-s.on {{ box-shadow:0 0 0 2px {ui.BG}, 0 0 0 4px {ui.INK}; overflow:visible; }}
[class*="st-key-slc_"] {{ border-bottom:1px solid {ui.RULE}; padding:18px 0 20px; }}
[class*="st-key-slc_"] [data-testid="stHorizontalBlock"]:has(.sl-film) {{ gap:28px !important; }}
[class*="st-key-slr_"] {{ background:{ui.GLASS}; border:1px solid {ui.RULE2}; padding:18px 20px 20px; margin-top:16px; }}
@media (min-width: 641px) and (max-width: 1150px) {{          /* a tablet, or a small window beside the menu: the teams, then the maps under them */
  [class*="st-key-slc_"] [data-testid="stHorizontalBlock"]:has(.sl-film) {{ flex-wrap:wrap !important; gap:14px !important; }}
  [class*="st-key-slc_"] [data-testid="stHorizontalBlock"]:has(.sl-film) > [data-testid="stColumn"] {{ flex:1 1 100% !important; width:100% !important; min-width:100% !important; }}
}}
@media (max-width: 640px) {{
  .sl-film, [class*="st-key-slf_"] {{ grid-template-columns:repeat(3, minmax(0, 1fr)); gap:8px 5px !important; }} [class*="st-key-slf_"] > [data-testid="stElementContainer"]:first-child {{ grid-row:1 / span var(--r3); }}
  {" ".join(f'[class*="st-key-slf_"] > [data-testid="stElementContainer"]:nth-child({k + 2}) {{ grid-area:{k // 3 + 1} / {k % 3 + 1}; }}' for k in range(9))}
  [class*="st-key-slc_"] [data-testid="stHorizontalBlock"]:has(.sl-film) {{ gap:16px !important; }} [class*="st-key-slr_"] {{ padding:14px 12px 16px; }}
}}
</style>""")
with st.container(key="sl_glance"):
    for c, (k, lab, n) in zip(st.columns(len(KN), gap=None), KN):
        with c, st.container(key=f"slk_{k}"):
            ui.html(f"<div class='sl-k{' on' if kind == k else ''}'><b class='cbn'>{n}</b><span>{lab}</span></div>")
            st.button(f"{lab}: {n}", key=f"sl_k_{k}", on_click=pick, args=("sl_kind", k, "all"), width="stretch")
# each player's season as a strip: a series a bar, filled for a win, an outline for a loss
with st.container(key="sl_people"):
    for c, p in zip(st.columns(len(people), gap=None), people):
        mine = [(r["winner"], side_of(r, p)) for r in reversed(rows) if side_of(r, p)]
        w, l_ = sum(x == s for x, s in mine), sum(x in ("A", "B") and x != s for x, s in mine)
        strip = "".join(f"<i class='{'w' if x == s else 'l' if x in ('A', 'B') else ''}'></i>" for x, s in mine[-14:])
        with c, st.container(key=f"slp_{people.index(p)}"):
            ui.html(f"<div class='sl-p{' on' if who == p else ''}' data-sc><div class='n'>{p}<span>{w}–{l_}</span></div><div class='sl-f'>{strip}</div></div>")
            st.button(f"Only {p}'s series", key=f"sl_p_{p}", on_click=pick, args=("sl_who", p, None), width="stretch")


shown = [r for r in rows if (kind == "all" or kind in KD[r["_id"]]) and (not who or side_of(r, who))]
won = sum(bool(who) and r["winner"] == side_of(r, who) for r in shown); lost = sum(bool(who) and r["winner"] in ("A", "B") and r["winner"] != side_of(r, who) for r in shown)
ui.html("<style>.st-key-sl_top { margin-top:26px; } @media (max-width: 640px) { .st-key-sl_top [data-testid='stHorizontalBlock'] { flex-flow: row wrap !important; }"
        " .st-key-sl_top [data-testid='stColumn'] { flex: 1 1 0 !important; min-width: 0 !important; width: auto !important; }"
        " .st-key-sl_top [data-testid='stColumn']:first-child { flex: 1 0 100% !important; } .st-key-sl_top .sl-h { padding-bottom: 10px; } }</style>")
top = st.container(key="sl_top").columns([3, 1, 1], vertical_alignment="center")
with top[0]:
    lab = next(q[1] for q in KN if q[0] == kind)
    head = (f"{who}, {won}–{lost}" if who else "Every Series") if kind == "all" else (f"{who}, {lab}" if who else lab)
    ui.html(f"<div class='sl-h' style='display:flex; align-items:baseline; gap:4px 14px; flex-wrap:wrap'><div role='heading' class='cb-h2' data-sc style='margin:0; font-weight:300; font-size:34px; line-height:1.15; letter-spacing:-.5px'>{head}</div>"
            f"<span style='font-size:13px; color:{ui.MUTED}'>{len(shown)} series{', newest first' if len(shown) > 1 else ''}</span></div>")
with top[1]:
    st.download_button("Series CSV", S.drop(columns=["private_note", "veto"], errors="ignore").to_csv(index=False).encode(), "series.csv", "text/csv", width="stretch")
with top[2]:
    cols = ["series_id", "map_no", "mode", "map", "player", "team", "result", "kills", "deaths", "assists", "damage", "hill_time",
            "avg_hill_time", "contested_hill_time", "kills_per_hill", "dmg_per_hill", "first_bloods", "first_deaths", "bombs_planted", "bombs_defused",
            "kills_per_round", "dmg_per_round", "overloads", "carrier_kills", "kills_as_carrier",
            "data_uploaded", "hj_plants", "dunks", "remote_plants", "interceptions", "mar"]
    st.download_button("Maps CSV", PM[cols].round(3).to_csv(index=False).encode(), "maps.csv", "text/csv", width="stretch")
ui.html(f"<div style='border-top:2px solid {ui.INK}; margin-top:10px'></div>")
if not shown:
    ui.html(ui.empty_box("No Series Like That", "Pick the same one again to clear it.", 16))

TAGS = {"sweep": "Sweep", "final": "Final Map", "back": "Won From 2 Down", "early": "Ended Early"}
STAT = {"HP": ("Hill", "hill_time", ui.mmss), "SND": ("FB ±", "fbnet", lambda v: ui.sg(v, 0) if v == v else "—"),
        "OVL": ("OVL", "overloads", lambda v: "—" if v != v else str(int(v))), "HJ": ("Plants", "hj_plants", lambda v: "—" if v != v else str(int(v)))}
OBJ = ("Obj", "objective_kills", lambda v: "—" if v != v else str(int(v)))


def go(sid, n):
    """Open a series at one of its maps (0: the totals), or close it when it's the one already open."""
    k = f"sl_open_{sid}"
    st.session_state[k] = None if st.session_state.get(k) == n else n
    st.session_state[f"sl_tab_{sid}"] = n


def shade_of(flip) -> dict:
    """The two teams' colours: whoever is on top is rust, the other blue (so a player's own team is always rust when they're picked)."""
    return {"A": B_, "B": A_} if flip else {"A": A_, "B": B_}


def sides_table(rows_, r, flip, stat=None, mv=None, scores=None) -> str:
    """Both teams' players, shaded by rank among everyone in it. rows_: [{team, player, k, d, a, dmg, x, mar}]."""
    out = ""
    kd = lambda q: round(q["k"] / max(q["d"], 1), 2)  # noqa: E731
    L = {"kd": [kd(q) for q in rows_], "dmg": [q["dmg"] for q in rows_], "mar": [q["mar"] for q in rows_], "x": [q["x"] if q["x"] == q["x"] else 0 for q in rows_]}
    for s, team in (("B", r["team_b"]), ("A", r["team_a"])) if flip else (("A", r["team_a"]), ("B", r["team_b"])):
        body = []
        for q in sorted((q for q in rows_ if q["team"] == s), key=lambda q: -q["mar"]):
            a, b, c = ui.tint(kd(q), L["kd"]), ui.tint(q["mar"], L["mar"]), ui.tint(q["dmg"], L["dmg"])
            row = [{"v": q["player"] + (" · MVP" if mv and q["player"] == mv else ""), "w": 600}, str(int(q["k"])), str(int(q["d"])), {"v": f"{kd(q):.2f}", "bg": a[0], "fg": a[1]},
                   "—" if q["a"] != q["a"] else str(int(q["a"])), {"v": ui.n0(q["dmg"]), "bg": c[0], "fg": c[1]}]
            if stat:
                t = ui.tint(q["x"] if q["x"] == q["x"] else 0, L["x"])
                row.append({"v": stat[2](q["x"]), "bg": t[0], "fg": t[1]})
            body.append(row + [{"v": ui.sg(q["mar"], 2), "bg": b[0], "fg": b[1], "w": 600}])
        out += (f"<div style='min-width:0'><div style='display:flex; justify-content:space-between; gap:10px; font-size:14.5px; font-weight:600; padding-bottom:8px; border-bottom:3px solid {shade_of(flip)[s]}'>"
                f"<span data-sc>{', '.join(team)}</span><span>{scores[s] if scores else ''}</span></div>"
                + ui.table([("Player", "left"), ("K", "right"), ("D", "right"), ("K/D", "right"), ("A", "right"), ("Dmg", "right")] + ([(stat[0], "right")] if stat else []) + [("MAR", "right")],
                           body, min_width=330, cell_pad="9px 5px") + "</div>")
    return f"<div style='display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 330px), 1fr)); gap:22px 28px; margin-top:14px'>{out}</div>"


def recap(r, sid, ms, flip) -> None:
    mv = mvps.get(sid)
    tabs = {0: "Series Totals"} | {int(m["map_no"]): f"Map {int(m['map_no'])}" for m in ms}
    key = f"sl_tab_{sid}"
    if st.session_state.get(key) not in tabs:
        st.session_state[key] = st.session_state.get(f"sl_open_{sid}") if st.session_state.get(f"sl_open_{sid}") in tabs else 0
    with st.container(key=f"slr_{sid}"):
        if isinstance(r["public_note"], str) and r["public_note"]:
            ui.html(f"<p style='margin:0 0 12px; font-size:14px; color:{ui.MUTED}'>Notes: <span data-sc>{r['public_note']}</span></p>")
        film_ = any(m["_id"] in vods for m in ms)
        c1, c2, *c3 = st.columns([3.2, .9, 1.15] if film_ else [4.35, .9], vertical_alignment="center")
        with c1:
            at = st.segmented_control("Map", list(tabs), format_func=tabs.get, required=True, key=key, label_visibility="collapsed")
        at = at if at in tabs else 0
        st.session_state[f"sl_open_{sid}"] = at
        with c2:
            if st.button("Copy Link", key=f"lnk_{sid}", width="stretch"):
                st.query_params["series"] = sid
                st.session_state[f"show_link_{sid}"] = True
        if film_:                 # the Film Room's own page for this series: fights, routes and heatmaps from its VODs
            with c3[0], st.container(key=f"cblink_adv_{sid}"):
                st.page_link("pages/9_Film_Room.py", label="Advanced Recap", query_params={"series": sid}, width="stretch")
        if st.session_state.get(f"show_link_{sid}"):
            at_ = (st.context.url or "").split("?")[0].replace("/~/+", "")          # (Streamlit Cloud runs the app one level down from the address people see)
            st.code(f"{at_}?series={sid}", language=None)
            ui.html(ui.note("Opens this recap." if at_ else "Add this to the end of the app's address to open this recap.", 0, 12))
        if at == 0:
            sp = PM[PM.series_id == sid]
            g = sp.groupby(["team", "player"]).agg(k=("kills", "sum"), d=("deaths", "sum"), a=("assists", "sum"), dmg=("damage", "sum"), mar=("mar", "sum")).reset_index().assign(x=0.0)
            ui.html(sides_table(g.to_dict("records"), r, flip, mv=mv[0] if mv else None, scores={"A": many(int(r["wins_a"]), "Map"), "B": many(int(r["wins_b"]), "Map")}))
        else:
            m = next(m for m in ms if int(m["map_no"]) == at)
            stat = STAT.get(m["mode"], OBJ)
            q_ = PM[PM.match_id == m["_id"]]
            data_ = [dict(team=x["team"], player=x["player"], k=x["kills"], d=x["deaths"], a=x["assists"], dmg=x["damage"], x=x[stat[1]], mar=x["mar"]) for x in q_.to_dict("records")]
            ln = f" · {ui.mmss(m['length_sec'])}" if m["length_sec"] == m["length_sec"] and m["length_sec"] else ""
            hi, lo = max(m["score_a"], m["score_b"]), min(m["score_a"], m["score_b"])
            ui.html(f"<div style='font-size:14px; margin-top:6px'><b style='font-weight:600'>{LONG.get(m['mode'], m['mode'])} on {m['map']}</b> · {hi}–{lo}{ln} · Won by <span data-sc>{', '.join(r['team_a'] if m['winner'] == 'A' else r['team_b'])}</span>"
                    + (" · Partial scoreboard" if m.get("board") == "partial" else "") + "</div>" + sides_table(data_, r, flip, stat, scores={"A": int(m["score_a"]), "B": int(m["score_b"])}))
        # a total says which maps it's short of: a scoreboard without damage (or assists) adds nothing to it
        gone = sorted({int(n_) for n_, g_ in PM[PM.series_id == sid].groupby("map_no") if g_["damage"].isna().any() or g_["assists"].isna().any()})
        why = [("", "— Means It Wasn't Recorded")] if at and int(at) in gone else [("", f"Damage and Assists Without Map{'s' if len(gone) > 1 else ''} {ui.join([str(n_) for n_ in gone])}: Not Recorded There")] if gone and not at else []
        ui.html(ui.legend([("".join(ui.swatch(c, 14, 12) for c in ui.pal()["ramp"]), "Lowest → Highest " + ("in This Series" if at == 0 else "in This Lobby"))] + why) + "<div style='height:14px'></div>")
        if at and m["_id"] in vods:
            with st.container(key=f"cblink_map_{sid}"):
                st.page_link("pages/9_Film_Room.py", label="Open This Map's Breakdown in the Film Room", query_params={"map": m["_id"]})


@st.fragment
def card(sid: str, who: str | None) -> None:
    """One series: the teams and the score, its maps in order, and its recap when it's open."""
    r = next(x for x in rows if x["_id"] == sid); ms = maps_of.get(sid, [])
    flip = who is not None and side_of(r, who) == "B"                        # the player picked has their team on top
    d, mv, w = r["date"], mvps.get(sid), r["winner"]
    n_open = st.session_state.get(f"sl_open_{sid}")
    if n_open is not None and st.session_state.get(f"sl_tab_{sid}") in {0} | {int(m["map_no"]) for m in ms}:
        n_open = st.session_state[f"sl_open_{sid}"] = st.session_state[f"sl_tab_{sid}"]          # the tab just picked, so the map outlined up here is the one shown under it
    is_open = n_open is not None
    with st.container(key=f"slc_{sid}"):
        c1, c2 = st.columns([1, 1.86], vertical_alignment="center")
        with c1:
            t = "".join(f"<div class='sl-t{' w' if w == s or w not in ('A', 'B') else ''}' data-sc style='--c:{shade_of(flip)[s]}'><i></i><span>{', '.join(team)}</span><b class='cbn'>{int(n)}</b></div>"
                        for s, team, n in ((("B", r["team_b"], r["wins_b"]), ("A", r["team_a"], r["wins_a"])) if flip else (("A", r["team_a"], r["wins_a"]), ("B", r["team_b"], r["wins_b"]))))
            tags = "".join(f"<span class='sl-g'>{TAGS[k]}</span>" for k in ("sweep", "back", "final", "early") if k in KD[sid]) + ("<span class='sl-g'>In Progress</span>" if r["status"] == "open" else "")
            ui.html(f"<div class='sl-m'><b>{snum(r)}</b> · {d.strftime('%b')} {d.day} · {r['format']} · Best of {int(r['best_of'])}</div>{t}"
                    f"<div class='sl-v'>{f'<span>MVP <b data-sc>{mv[0]} {ui.sg(mv[1], 2)}</b></span>' if mv else ''}{tags}</div>")
        with c2:
            with st.container(key=f"slf_{sid}"):
                film = "".join(f"<div class='sl-s{' on' if n_open == int(m['map_no']) else ''}' data-sc style='--c:{shade_of(flip).get(m['winner'], ui.STEEL)}'>"
                               f"<img src='{ui.map_img(m['map'], 'thumb') or ''}' alt=''><span class='o'>{MODE.get(m['mode'], m['mode'])}</span><span class='m'>{m['map']}</span>"
                               f"<span class='r'>{int(m['score_b']) if flip else int(m['score_a'])}–{int(m['score_a']) if flip else int(m['score_b'])}</span></div>" for m in ms)
                high = lambda n: math.ceil(len(ms) / n)  # noqa: E731              (rows it takes, n to a row)
                ui.html(f"<style>.st-key-slf_{sid} {{ --r5:{high(5)}; --r3:{high(3)}; }}</style><div class='sl-film'>{film}</div>")
                for m in ms:
                    st.button(f"{snum(r)}, map {int(m['map_no'])}: {LONG.get(m['mode'], m['mode'])} on {m['map']}", key=f"slm_{m['_id']}", on_click=go, args=(sid, int(m["map_no"])), width="stretch")
        if ms:
            st.button("Hide Recap" if is_open else "Recap", key=f"btn_{sid}", on_click=go, args=(sid, n_open if is_open else 0))
        if is_open and ms:
            recap(r, sid, ms, flip)
        elif is_open:                                                        # a series that's open with no maps entered yet
            ui.html(ui.note("No maps have been entered for this series yet, so there's nothing to recap.", 4, 13))


for r in shown:
    card(r["_id"], who)
