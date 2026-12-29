"""Player Dashboard: one player's value, slaying and per-mode numbers."""
import plotly.graph_objects as go
import streamlit as st

from cbl import data
from cbl.stats import film as F, reads as R
from cbl.ui import film_kit as FK
from cbl.ui import page, styles as ui

page.start("Players")
opts = data.season_options(True)
values = [v for v, _ in opts]
# the season just picked, if it was picked here (the player list is drawn before the season box, and has to be that season's)
cur = st.session_state.get("_pick_players") or st.session_state.get("season") or data.default_season()
cur = cur if cur in values else values[0]
ePick = data.engine(page.title_id(cur))
everyone = data.engine(None).players
qp = st.query_params.get("player")
if qp in everyone and "pl_pick" not in st.session_state:
    st.session_state["pl_pick"] = qp

ui.html("<style>@media (max-width: 640px) { .st-key-pl_head [data-testid='stHorizontalBlock'] { flex-flow: row wrap !important; }"
        " .st-key-pl_head [data-testid='stColumn'] { flex: 1 1 0 !important; min-width: 0 !important; width: auto !important; }"
        " .st-key-pl_head [data-testid='stColumn']:last-child { flex: 0 0 236px !important; }"       # (the season's full name fits)
        " .st-key-pl_head [data-testid='stColumn']:first-child { flex: 1 0 100% !important; order: -1; } }"
        " @media (max-width: 372px) { .st-key-pl_head [data-testid='stColumn'], .st-key-pl_head [data-testid='stColumn']:last-child { flex: 1 0 100% !important; } }"
        # between a phone and a full-size screen: the name takes its own line, so the pickers under it have room for their words
        " @media (min-width: 641px) and (max-width: 1240px) { .st-key-pl_head [data-testid='stHorizontalBlock'] { flex-wrap: wrap !important; row-gap: 22px !important; }"
        " .st-key-pl_head [data-testid='stColumn'] { flex: 1 1 210px !important; min-width: 210px !important; }"
        " .st-key-pl_head [data-testid='stColumn']:first-child { flex: 1 1 100% !important; } }"
        " @media (max-width: 640px) { .st-key-pl_head [data-testid='stColumn']:first-child { padding-bottom: 14px; } }</style>")
c0, c1, c2 = st.container(key="pl_head").columns([2, 1, 1], vertical_alignment="bottom")
with c1:
    plist = ePick.players or everyone
    who = st.session_state.get("pl_pick", plist[0] if plist else None)
    if who not in plist and who not in everyone:
        who = plist[0]
    who = st.selectbox("Player", everyone if who not in plist else plist, index=(plist if who in plist else everyone).index(who), key="pl_pick")
with c2:
    season = st.selectbox("Season", values, index=values.index(cur), format_func=dict(opts).get, key="_pick_players")
    st.session_state["season"] = season
with c0:
    ui.html(ui.eyebrow(f"Player · {data.season_label(season)}") + ui.h1(who))
st.write("")
e = data.engine(page.title_id(season))
pm = e.pm[e.pm.player == who] if not e.empty else e.pm
if pm.empty:
    ui.splash(f"No {data.titles().get(season, {}).get('name', 'games')} maps for {who} yet", "Switch to All time for career numbers.", "Oreo subbed in")
    page.stop()

n = len(pm)
VOD = [m for m in FK.season_maps(page.title_id(season)) if who in m["team"]]    # this player's maps with a VOD (the Film Room)
if n < 10:
    ui.html(f"<p style='margin:8px 0 0; font-size:13px; color:{ui.MUTED}'>{ui.small_sample()} Only {n} map{'' if n == 1 else 's'} played, so rates can swing a lot.</p>")
mvps = e.series_mvps()
RD = R.board(who, e.pm, mvps)               # what stands out in their scoreboard numbers (any season, film or not)
SEC = ["Value"] + (["What Stands Out"] if RD else []) + ["Slaying"] + [{"HP": "Hardpoint", "SND": "Search and Destroy", "OVL": "Overload", "HJ": "Hijack"}.get(m, m)
                               for m in ["HP", "SND", "OVL", "HJ"] if m in set(pm["mode"])] + (["Film Tape"] if VOD else [])
# jump links: the same boxed buttons as the Glossary's
ui.html(f"<style>.cb-jump a{{display:inline-flex; align-items:center; min-height:40px; padding:0 14px; border:1px solid {ui.RULE}; border-radius:2px; "
        f"box-sizing:border-box; font-size:14px; color:{ui.INK} !important; text-decoration:none !important; background:transparent}}"
        f".cb-jump a:hover{{border-color:{ui.INK}}}html{{scroll-behavior:smooth}}</style>"
        "<nav aria-label='Sections' class='cb-jump' style='display:flex; flex-wrap:wrap; gap:8px; margin-top:12px'>"
        + "".join(f"<a href='#{s.lower().replace(' ', '-')}' target='_self'>{s}</a>" for s in SEC) + "</nav>")


def section(title, note, kpis, stats):
    k = "".join(f"<div class='cb-kpi cb-rise' style='padding:18px 0 14px'><div class='cb-kpi-n' style='font-weight:300; font-size:42px; line-height:1; color:{c}'>{v}</div>"
                f"<div style='font-size:13px; color:{ui.MUTED}; margin-top:8px'>{l}</div></div>" for v, l, c in kpis)
    s = "".join(f"<div><div data-nocu style='font-size:20px; font-weight:500'>{v}</div><div style='font-size:12px; color:{ui.MUTED}'>{l}</div></div>" for v, l in stats)
    ui.html(f"<section id='{title.lower().replace(' ', '-')}' style='margin-top:44px'><div style='display:flex; justify-content:space-between; align-items:baseline; "
            f"gap:12px; flex-wrap:wrap; padding-bottom:8px; border-bottom:2px solid {ui.INK}'><div role='heading' class='cb-h2' style='font-weight:300; font-size:34px'>{title}</div>"
            f"<span style='font-size:13px; color:{ui.MUTED}'>{note}</span></div>"
            f"<div style='display:grid; grid-template-columns:repeat(auto-fit, minmax(max(140px, 22%), 1fr)); column-gap:24px'>{k}</div>"
            f"<div style='display:grid; grid-template-columns:repeat(auto-fill, minmax(120px, 1fr)); gap:16px 24px; padding-top:16px; border-top:1px solid {ui.RULE}'>{s}</div></section>")


# ---------------- Value
smar = e.series_mar(); smar = smar[smar.player == who]
ser = e.series.set_index("_id")
nmvp = sum(1 for v in mvps.values() if v[0] == who)
sw = 0
for sid in smar.series_id:
    r = ser.loc[sid]; side = "A" if who in r.team_a else "B"; sw += int(r.winner == side)
w = int((pm.result == "W").sum())
section("Value", "Map wins added over a fill-in",
        [(ui.sg(pm.mar.sum(), 2), "MAR", ui.BLUE), (ui.sg(pm.mar.mean(), 2), "MAR per map", ui.INK), (str(nmvp), "Series MVPs", ui.INK),
         (f"{sw}-{len(smar) - sw}", "Series record", ui.INK)],
        [(n, "Maps"), (f"{w}-{n - w}", "Map record"), (ui.pct(w / n), "Map win %"), (len(smar), "Series played"), (ui.sg(pm.mar.max(), 2), "Best single-map MAR")])

# MAR by series
x, y, col, hov, tips = [], [], [], [], []
for t in smar.merge(e.series[["_id", "series_no", "date", "title", "team_a", "wins_a", "wins_b", "winner"]], left_on="series_id", right_on="_id").sort_values(["title", "series_no"]).itertuples():
    side = "A" if who in t.team_a else "B"; won = t.winner == side
    is_mvp = mvps.get(t.series_id, ("",))[0] == who
    x.append(f"{'' if season != 'ALL' else data.titles().get(t.title, {}).get('short', '') + ' '}S{int(t.series_no)}"); y.append(t.mar)
    col.append(ui.BLUE if is_mvp else (ui.STEEL if t.mar >= 0 else ui.ramp(.12)))
    sc = f"{t.wins_a}-{t.wins_b}" if side == "A" else f"{t.wins_b}-{t.wins_a}"
    tips.append((f"Series {int(t.series_no)} · {t.date.strftime('%b')} {t.date.day}" + (" · Series MVP" if is_mvp else ""),
                 f"{'Won' if won else 'Lost'} {sc}", f"MAR {ui.sg(t.mar, 2)}"))
# bars sized like the mockup: height = MAR size relative to the player's biggest series, 40px wide at most
fmax = max(max((abs(v) for v in y), default=0), 0.01); nb = len(y); gap = "6px" if nb <= 20 else "2px"
bars = labs = ""
for i, (lab, v, (h1_, b1, b2)) in enumerate(zip(x, y, tips)):
    mvp_ = col[i] == ui.BLUE
    fill = ui.BLUE if mvp_ else (ui.STEEL if v >= 0 else ui.ramp(0))
    edge = f"border:1px solid {ui.RULE}; border-bottom:0;" if v < 0 else ""
    tp = ui.tip(h1_, b1, b2, align="l" if i < 3 else "r" if i > nb - 4 else "")
    bars += (f"<div {ui.TAP} style='position:relative; flex:1 1 0; min-width:0; height:100%; display:flex; align-items:flex-end; justify-content:center'>"
             f"<span class='cb-gy' style='display:block; width:100%; max-width:40px; height:{max(abs(v) / fmax * 130, 3):.0f}px; background:{fill}; box-sizing:border-box; {edge}'></span>{tp}</div>")
    labs += f"<span style='flex:1 1 0; min-width:0; text-align:center; font-size:10px; color:{ui.MUTED}; overflow:hidden'>{lab}</span>"
ui.html(ui.label("MAR by series", margin_top=28)
        + f"<div style='display:flex; align-items:flex-end; gap:{gap}; height:150px; margin-top:12px; border-bottom:1px solid {ui.STEEL}'>{bars}</div>"
        + f"<div style='display:flex; gap:{gap}; margin-top:6px'>{labs}</div>"
        + ui.legend([(ui.swatch(ui.BLUE), "Series MVP"), (ui.swatch(ui.STEEL), "Other series"),
                     (ui.swatch(ui.ramp(0), border=f"1px solid {ui.RULE2}"), "Below replacement")]))

c1, c2 = st.columns(2, gap="large")
with c1:
    parts = [("Net kills", pm.c_net.sum(), "Kills minus deaths, turned into map wins. The biggest piece for most players."),
             ("Objective", pm.c_obj.sum(), "Hill time, overloads, carrier kills and SnD plants, compared with the average for that mode and lobby size."),
             ("Playmaking", pm.c_play.sum(), "Assists, SnD opening duels and kills while carrying the overload, compared with the average for that mode and lobby size."),
             ("Replacement Credit", pm.c_repl.sum(), f"Earned on every map for being better than a replacement-level fill-in, so it grows with maps played ({n} maps).")]
    bmax = max(9, max(abs(v) for _, v, _ in parts))
    rows = ""
    for lab, v, tx in parts:
        wd = min(1, abs(v) / bmax) * 50
        c = ui.RULE2 if lab == "Replacement Credit" else (ui.BLUE if v >= 0 else ui.STEEL)
        rows += (f"<div {ui.TAP} style='display:grid; grid-template-columns:140px minmax(0,1fr) 52px; align-items:center; gap:10px; min-height:38px'>"
                 f"<span style='font-size:13px; color:{ui.MUTED if lab == 'Replacement Credit' else ui.INK}'>{lab}</span>"
                 f"<div style='position:relative; height:26px'><div style='position:absolute; left:50%; top:0; bottom:0; width:1px; background:{ui.STEEL}'></div>"
                 f"<div class='cb-gx{'' if v >= 0 else ' fromr'}' style='position:absolute; top:5px; height:16px; left:{(50 if v >= 0 else 50 - wd):.1f}%; width:{max(wd, 0.6):.1f}%; background:{c}'></div></div>"
                 f"<span style='text-align:right; font-size:13px'>{ui.sg(v)}</span>{ui.tip(f'{lab}: {ui.sg(v, 2)} MAR', tx, align='l')}</div>")
    ui.html(ui.label("Where the MAR comes from", margin_top=26) + f"<div style='margin-top:10px'>{rows}</div>"
            f"<div style='display:grid; grid-template-columns:140px minmax(0,1fr) 52px; gap:10px; padding-top:8px; border-top:1px solid {ui.RULE}; margin-top:4px'>"
            f"<span style='font-size:13px; font-weight:600'>Total MAR</span><span></span><span style='text-align:right; font-size:14px; font-weight:600'>{ui.sg(pm.mar.sum())}</span></div>"
            + ui.note("Gray: Replacement Credit, earned on every map, so it grows with maps played.", 10, 12))
with c2:
    d = pm.sort_values(["title", "seq"]).reset_index(drop=True)
    roll = d.mar.rolling(5, min_periods=3).mean()
    lab = [f"<b>Series {int(r.series_no)} · Map {int(r.map_no)} · {ui_mode} {r.map}</b><br>MAR {ui.sg(r.mar, 2)} · {int(r.kills)}-{int(r.deaths)} K-D<br>"
           + ("Average starts after 3 maps" if roll[i] != roll[i] else f"5-map average {ui.sg(roll[i], 2)}")
           for i, (r, ui_mode) in enumerate(zip(d.itertuples(), d["mode"].map({"HP": "Hardpoint", "SND": "SnD", "OVL": "Overload", "HJ": "Hijack"})))]
    fig = go.Figure()
    fig.add_hline(y=0, line_color=ui.STEEL, line_width=1)
    fig.add_hline(y=d.mar.mean(), line_color=ui.BLUE, line_dash="dash", line_width=1)
    fig.add_trace(go.Scatter(y=d.mar, mode="markers", marker=dict(color=ui.mix(ui.STEEL, ui.BG, .25), size=5), hovertext=lab, hoverinfo="text"))
    fig.add_trace(go.Scatter(y=roll, mode="lines", line=dict(color=ui.INK, width=2.5), hoverinfo="skip"))
    ui.plotly_layout(fig, 240); fig.update_xaxes(showticklabels=False, showgrid=False); fig.update_yaxes(tickformat="+.1f")
    ui.html(ui.label("Form · 5-map rolling MAR", margin_top=26))
    st.plotly_chart(fig, config=ui.PLOT_CONFIG, width="stretch")
    ui.html(ui.legend([(ui.swatch(ui.INK, 18, 3), "5-map average"), (ui.swatch(ui.mix(ui.STEEL, ui.BG, .25), 8, 8, True), "Single map"),
                       (f"<span style='width:18px; border-top:1px dashed {ui.BLUE}; display:inline-block'></span>", "Season average")]))

# ---------------- What Stands Out: each finding, and what shows it
if RD:
    items = []
    for q in RD:
        if q["kind"] == "maps":
            h = FK.pick_head(q["title"], "Played 2 or more times") + FK.pick_maps([(m_, R.MODE[mo_], *r_) for m_, mo_, *r_ in q["rows"]], at=(q["at"][0], R.MODE[q["at"][1]]))
        elif q["kind"] == "modes":
            h = FK.pick_head(q["title"], f"{n} map{'' if n == 1 else 's'}") + FK.pick_bars(
                sorted(((R.MODE[m_], k_ / max(d_, 1), f"{k_ / max(d_, 1):.2f}", f"{k_:.0f} kills, {d_:.0f} deaths") for m_, k_, d_ in q["rows"]), key=lambda t: -t[1]), None, name_w=80)
        elif q["kind"] == "worth":
            low = min(v_ for _, v_, *_ in q["rows"]) < 0
            h = FK.pick_head(q["title"], "Map wins added over a fill-in") + FK.pick_bars(q["rows"], who, val_w=58, centre=0 if low else None)
        else:
            h = FK.pick_head(q["title"], data.season_label(season)) + FK.pick_bars(q["rows"], who)
        items.append((q["text"], q["sub"], h))
    ui.html(f"<section id='what-stands-out' style='margin-top:44px'><div style='display:flex; justify-content:space-between; align-items:baseline; gap:12px; flex-wrap:wrap; padding-bottom:8px; "
            f"border-bottom:2px solid {ui.INK}'><div role='heading' class='cb-h2' style='font-weight:300; font-size:34px'>What Stands Out</div>" "</div>"
            + FK.picks(items, f"plws_{FK._slug(who)}_{FK._slug(season)}") + "</section>")

# ---------------- Slaying
k, dd = int(pm.kills.sum()), int(pm.deaths.sum())
section("Slaying", "All modes combined",
        [(f"{k / max(dd, 1):.2f}", "K/D", ui.INK), (f"{pm.kills.mean():.1f}", "Kills per map", ui.INK), (ui.n0(pm.damage.mean()), "Damage per map", ui.INK),
         (ui.sg(k - dd, 0), "Plus/minus", ui.INK)],
        [(f"{k:,}", "Kills"), (f"{dd:,}", "Deaths"), (f"{pm.deaths.mean():.1f}", "Deaths per map"), (f"{pm.assists.mean():.1f}", "Assists per map"),
         (f"{pm.non_traded_kills.mean():.1f}", "Non-traded kills per map"), (ui.n0(pm.highest_streak.max()), "Best Streak")])

# ---------------- modes
WINBG = ui.mix(ui.BG, ui.BLUE, 0.25)




for mo in ["HP", "SND", "OVL", "HJ"]:
    m = pm[pm["mode"] == mo]
    if m.empty:
        continue
    nm = len(m); wm = int((m.result == "W").sum()); kd = m.kills.sum() / max(m.deaths.sum(), 1)
    base = [(nm, "Maps"), (f"{wm}-{nm - wm}", "Map record"), (ui.pct(wm / nm), "Win %")]
    if mo == "HP":
        kp = [(ui.sg(m.mar.sum(), 2), "MAR", ui.BLUE), (f"{kd:.2f}", "K/D", ui.INK), (ui.mmss(m.hill_time.mean()), "Hill time per map", ui.INK),
              (f"{m.objective_kills.mean():.1f}", "Objective kills per map", ui.INK)]
        stt = base + [(f"{m.kills.mean():.1f}", "Kills per map"), (ui.n0(m.damage.mean()), "Damage per map"), (ui.n0(m.highest_streak.max()), "Best Streak")]
        # what the scoreboard shows beyond that, from Modern Warfare 4 on
        stt += [(f(m[c].mean()), l) for c, l, f in (("contested_hill_time", "Contested per map", ui.mmss), ("avg_hill_time", "Hill time per hill", ui.mmss),
                                                    ("kills_per_hill", "Kills per hill", lambda v: f"{v:.2f}"), ("dmg_per_hill", "Damage per hill", ui.n0)) if m[c].notna().any()]
        col = ("Hill", "hill_time", ui.mmss)
    elif mo == "SND":
        kp = [(ui.sg(m.mar.sum(), 2), "MAR", ui.BLUE), (f"{kd:.2f}", "K/D", ui.INK), (ui.n0(m.first_bloods.sum()), "First Bloods", ui.INK),
              (ui.sg(m.fbnet.mean(), 2), "First-blood margin per map", ui.INK)]
        rate = lambda c: e.per_round(m, c).get(who)  # noqa: E731
        stt = base + [(ui.n0(m.first_deaths.sum()), "First deaths"), (ui.n0(m.bombs_planted.sum()), "Bomb plants")] + \
            ([(ui.n0(m.bombs_defused.sum()), "Defuses")] if m.bombs_defused.notna().any() else []) + \
            [(f"{m.kills.mean():.1f}", "Kills per map"), (f"{rate('kills'):.2f}", "Kills per round"), (ui.n0(m.damage.mean()), "Damage per map"),
             (ui.n0(rate("damage")), "Damage per round")]
        col = ("FB ±", "fbnet", lambda v: ui.sg(v, 0))
    elif mo == "OVL":
        kp = [(ui.sg(m.mar.sum(), 2), "MAR", ui.BLUE), (f"{kd:.2f}", "K/D", ui.INK), (ui.n0(m.overloads.sum()), "Overloads", ui.INK),
              (ui.n0(m.carrier_kills.sum()), "Carrier kills", ui.INK)]
        stt = base + [(ui.n0(m.kills_as_carrier.sum()), "Kills as carrier"), (f"{m.kills.mean():.1f}", "Kills per map"),
                      (ui.n0(m.damage.mean()), "Damage per map"), (ui.n0(m.highest_streak.max()), "Best Streak")]
        col = ("OVL", "overloads", lambda v: "—" if v != v else str(int(v)))
    else:
        kp = [(ui.sg(m.mar.sum(), 2), "MAR", ui.BLUE), (f"{kd:.2f}", "K/D", ui.INK), (ui.n0(m.hj_plants.sum(min_count=1)), "Plants", ui.INK),
              (ui.n0(m.data_uploaded.mean()), "Data uploaded per map", ui.INK)]
        stt = base + [(ui.n0(m.dunks.sum(min_count=1)), "Dunks"), (ui.n0(m.remote_plants.sum(min_count=1)), "Remote plants"), (ui.n0(m.interceptions.sum(min_count=1)), "Interceptions"),
                      (f"{m.kills.mean():.1f}", "Kills per map"), (ui.n0(m.damage.mean()), "Damage per map")]
        col = ("Plants", "hj_plants", lambda v: "—" if v != v else str(int(v)))
    name = {"HP": "Hardpoint", "SND": "Search and Destroy", "OVL": "Overload", "HJ": "Hijack"}[mo]
    section(name, f"{nm} map{'' if nm == 1 else 's'}" + (" · small sample" if nm < 5 else ""), kp, stt)
    ui.html("<div style='height:14px'></div>")       # breathing room between the stat line and the map list
    with st.expander("Show the Map" if nm == 1 else f"Show All {nm} Maps"):
        kds = list((m.kills / m.deaths.clip(lower=1)).round(2)); mars = list(m.mar)
        rows = []
        for r in m.sort_values(["title", "seq"], ascending=False).itertuples():
            kd_ = round(r.kills / max(r.deaths, 1), 2); a = ui.tint(kd_, kds); b = ui.tint(r.mar, mars); won = r.result == "W"
            rows.append([f"Series {int(r.series_no)}", {"v": r.map, "w": 500}, {"v": "Won" if won else "Lost", "bg": WINBG if won else "transparent",
                         "fg": ui.INK if won else ui.MUTED, "w": 600 if won else 400}, f"{int(r.kills)}-{int(r.deaths)}",
                         {"v": f"{kd_:.2f}", "bg": a[0], "fg": a[1], "w": 500}, ui.n0(r.damage), col[2](getattr(r, col[1])),
                         {"v": ui.sg(r.mar, 2), "bg": b[0], "fg": b[1], "w": 600}])
        ui.html(ui.table_pc([("Series", "left"), ("Map", "left"), ("Result", "left"), ("K-D", "right"), ("K/D", "right"), ("Dmg", "right"),
                             (col[0], "right"), ("MAR", "right")], rows, [1, 2, 4, 7], f"plmaps_{mo}", min_width=560, cell_pad="9px 6px")
                + ui.note("K/D and MAR are shaded against their own maps in this mode: " + ui.better() + ".", 6, 12))

# ---------------- Film Tape: what the recordings show about this player (only maps with a VOD)
if VOD:
    v = F.fights(VOD)["players"].get(who, {})
    ok_, od_ = v.get("open_k", 0), v.get("open_d", 0)
    dd_, kk_ = v.get("deaths", 0), v.get("kills", 0)
    rng_ = [v.get(k_, 0) for k_ in ("close", "mid", "long")]
    pa = F.pace(VOD).get(who)
    nv = len(VOD)
    mk = (v.get("doubles", 0) + v.get("triples", 0) + v.get("quads", 0)) / nv
    section("Film Tape", f"From {nv} map{'' if nv == 1 else 's'} with a VOD" + (" · small sample" if nv < F.SMALL else ""),
            [(ui.pct(ok_ / (ok_ + od_)) if ok_ + od_ else "—", "Opening duels won", ui.BLUE),
             (ui.pct(v.get("traded", 0) / dd_) if dd_ else "—", "Deaths traded", ui.INK),
             (ui.pct(v.get("avenged", 0) / v["avenge_n"]) if v.get("avenge_n") else "—", "Teammates traded", ui.INK),
             (ui.mmss(v["life"]) if v.get("life") else "—", "Average life", ui.INK)],
            [(f"{mk:.1f}", "Multi-kills per map"), (f"{pa['pace']:.2f}" if pa else "—", "Pace (1.00 = average)")]
            + ([(ui.pct(rng_[i] / sum(rng_)), f"{lab} range kills") for i, lab in enumerate(("Close", "Mid", "Long"))] if sum(rng_) else []))
    ui.html(ui.note("From the VODs. Everything above comes from the scoreboards.", 12, 12))
    FK.adv_button("Full Scouting Report in Visualizations →", key="pl_scout", top=20, scout=who)

# ---------------------------------------------------------------- clips
def _clips(name):
    import yaml
    from cbl.config import ROOT
    try:
        cfg = yaml.safe_load((ROOT / "config" / "clips.yaml").read_text()) or {}
    except Exception:
        return []
    return [ROOT / "assets" / "clips" / f"{c}.mp4" for c in cfg.get(name, []) if (ROOT / "assets" / "clips" / f"{c}.mp4").exists()]


_cl = _clips(who)
if _cl:
    ui.html(ui.h2("Clips", margin_top=56, right=f"<span style='font-size:13px; color:{ui.MUTED}'>{len(_cl)} clip{'s' if len(_cl) != 1 else ''}</span>")
            + "<div style='height:18px'></div>")
    for r0 in range(0, len(_cl), 3):
        cols = st.columns(3, gap="medium")
        for j, (col, f) in enumerate(zip(cols, _cl[r0:r0 + 3])):
            with col:
                with st.container(key=f"cbclip_{r0 + j}"):
                    st.video(str(f), autoplay=True, muted=True, loop=True)

st.write("")
_csv = pm.drop(columns=["_id"], errors="ignore")
_num = _csv.select_dtypes("number").columns          # round the numbers only (pandas warns when asked to round dates)
_csv[_num] = _csv[_num].round(3)
st.download_button(f"Download {who}'s Maps (CSV)", _csv.to_csv(index=False).encode(),
                   f"{who.lower()}_maps.csv", "text/csv")