"""Rivalries (lineups that keep meeting) and Matchup Previews (pick teams, see how it stacks up)."""
from itertools import combinations

import numpy as np
import streamlit as st

from cbl import data
from cbl.stats import film as F
from cbl.stats import profile as pf, projections as pj
from cbl.ui import film_kit as FK
from cbl.ui import page, styles as ui

page.start("Rivalries & Matchup Previews")
season = page.header("Rivalries & Matchup Previews")
tid = page.title_id(season)
e = data.engine(tid)
ts = data.titles()
MODE = {"HP": "Hardpoint", "SND": "Search and Destroy", "OVL": "Overload", "HJ": "Hijack"}
MSHORT = {"HP": "Hardpoint", "SND": "SnD", "OVL": "Overload", "HJ": "Hijack"}
A_COL, B_COL = ui.BLUE, ui.INK
GRID2 = "display:grid; grid-template-columns:repeat(auto-fit, minmax(max(300px, 45%), 1fr)); gap:32px 48px"
PHONE_CSS = ("<style>@media (max-width:640px){"
             ".cb-rivhead{grid-template-columns:minmax(0,1fr) !important; text-align:center; gap:6px !important}"
             ".cb-rivhead .cb-rivx{text-align:center !important}"
             ".cb-outl{grid-template-columns:48px minmax(0,1fr) 46% !important}}"
             # a tablet: the Open button keeps room for its word, and the lineups take what's left
             "@media (min-width:641px) and (max-width:1100px){[data-testid='stHorizontalBlock']:has(.cb-rivhead) > [data-testid='stColumn']:last-child{flex:0 0 88px !important; min-width:88px !important}"
             "[data-testid='stHorizontalBlock']:has(.cb-rivhead) > [data-testid='stColumn']:first-child{flex:1 1 0 !important; min-width:0 !important}}</style>")

ui.html(PHONE_CSS)
if st.query_params.get("open") == "preview":          # (Home's link to the Matchup Preview)
    st.session_state["rv_tab"] = "pre"; del st.query_params["open"]
tab = ui.tabs("rv_tab", ["riv", "pre"], {"riv": "Rivalries", "pre": "Matchup Preview"})
tname = ts.get(season, {}).get("name", "")


def names(lineup):
    return ", ".join(lineup)


def dot(lineup):
    return " · ".join(lineup)


def label(text, top=0):
    """Small caps section label with the thin steel rule under it (as in the mockup)."""
    return (f"<div style='margin-top:{top}px; padding-bottom:8px; border-bottom:1px solid {ui.STEEL}; font-size:12px; font-weight:600; "
            f"letter-spacing:1.6px; text-transform:uppercase; color:{ui.MUTED}'>{text}</div>")


def h2_row(title, right_key=None):
    """Big section title on the left, room for a control on the right, heavy rule under both."""
    head = f"<div role='heading' class='cb-h2' style='font-weight:300; font-size:34px; margin-top:40px'>{title}</div>"
    if right_key:
        # a row that wraps instead of squeezing: the control keeps its full width (so no button is ever clipped)
        # and drops under the title when the window is too narrow for both
        row = st.container(horizontal=True, wrap=True, vertical_alignment="bottom", key=right_key)
        with row:
            ui.html(head)
        return row
    c1, c2 = st.columns([3, 1.2], vertical_alignment="bottom")
    with c1:
        ui.html(head)
    return c2


# ===================================================================== Rivalries
def rivalries():
    S = e.series[e.series.maps_played > 0]
    if S.empty:
        return []
    S = S.sort_values(["title", "series_no"])
    groups = {}
    for r in S.itertuples():
        ka, kb = e.lineup_key(r.team_a), e.lineup_key(r.team_b)
        groups.setdefault(frozenset((ka, kb)), []).append(r)
    out = []
    for key, rows in groups.items():
        if len(rows) < 2 or len(key) < 2:
            continue
        first = rows[0]
        x, y = sorted(first.team_a), sorted(first.team_b)
        if e.lineup_key(y) < e.lineup_key(x):
            x, y = y, x
        kx = e.lineup_key(x)
        meet, sx, sy, mx, my = [], 0, 0, 0, 0
        for r in rows:
            xa = e.lineup_key(r.team_a) == kx
            wx, wy = (r.wins_a, r.wins_b) if xa else (r.wins_b, r.wins_a)
            win = None if r.winner not in ("A", "B") else ("x" if (r.winner == "A") == xa else "y")
            sx += win == "x"; sy += win == "y"; mx += wx; my += wy
            meet.append({"sid": S.loc[r.Index, "_id"], "no": int(r.series_no), "title": r.title, "date": r.date,
                         "win": win, "score": f"{max(wx, wy)}-{min(wx, wy)}", "sx": sx, "sy": sy, "early": bool(r.ended_early)})
        out.append({"x": x, "y": y, "kx": kx, "ky": e.lineup_key(y), "meet": meet, "sx": sx, "sy": sy, "mx": mx, "my": my,
                    "fmt": f"{len(x)}v{len(y)}", "ids": [m["sid"] for m in meet], "id": "|".join(sorted(key))})
    return sorted(out, key=lambda r: (-len(r["meet"]), -(r["mx"] + r["my"])))


def next_series(R):
    """An open series between these two lineups with no maps yet (the decider), if any."""
    nxt = e.series[(e.series.status == "open") & (e.series.maps_played == 0)]
    for r in nxt.itertuples():
        if {e.lineup_key(r.team_a), e.lineup_key(r.team_b)} == {R["kx"], R["ky"]}:
            return r
    return None


def status(R):
    sx, sy, n = R["sx"], R["sy"], len(R["meet"])
    lead = (f"Tied {sx}–{sy} in series." if sx == sy else
            f"{names(R['x']) if sx > sy else names(R['y'])} lead {max(sx, sy)}–{min(sx, sy)} in series.")
    nx = next_series(R)
    if nx is not None:
        return lead + f" Series {int(nx.series_no)}, a best of {nx.best_of}, " + ("decides it." if sx == sy else "is up next.")
    if n < 3:
        lead += " One more meeting and the small-sample tag comes off."
    return lead


def meetings(R):
    """One card per meeting, every card the same shape whether the lineups have met twice or ten times: the photo of the map it
    ended on at its own 16:9, then the score on the winner's color. A long rivalry fills the row and then scrolls sideways."""
    nx = next_series(R)
    cols = len(R["meet"]) + (1 if nx is not None else 0)
    tiles = tally = ""
    last = e.maps.sort_values("map_no").groupby("series_id")["map"].last()
    for m in R["meet"]:
        fill = A_COL if m["win"] == "x" else B_COL if m["win"] == "y" else ui.STEEL
        src = ui.map_img(last.get(m["sid"], ""), "thumb")
        tiles += (f"<div style='background:{fill}; color:{ui.on(fill)}; min-width:0'>"
                  f"<div style='position:relative; aspect-ratio:16/9; overflow:hidden; color:#F4F6F4; background:{ui.STEEL}'>" + (f"<img src='{src}' alt='' style='display:block; width:100%; height:100%; object-fit:cover'>" if src else "")
                  + "<i style='position:absolute; inset:0; background:linear-gradient(to bottom, rgba(8,14,26,.82), rgba(8,14,26,.1) 74%)'></i>"
                  f"<div style='position:absolute; left:9px; right:9px; top:7px; display:flex; justify-content:space-between; gap:4px; font-size:11px; white-space:nowrap'><span>Series {m['no']}</span>"
                  f"<span>{m['date'].strftime('%b')} {m['date'].day}</span></div></div>"
                  f"<div style='font-weight:300; font-size:24px; line-height:1; padding:10px 10px 11px; letter-spacing:1px'>{m['score']}</div></div>")
        tally += f"<span style='font-size:12px; color:{ui.MUTED}'>{m['sx']}–{m['sy']}{' · Tied' if m['sx'] == m['sy'] else ''}</span>"
    if nx is not None:
        tiles += (f"<div style='border:1px solid {ui.RULE2}; box-sizing:border-box; padding:10px 10px 12px; color:{ui.MUTED}; min-width:0'>"
                  f"<div style='font-size:12px'>Series {int(nx.series_no)} · Bo{nx.best_of}</div>"
                  f"<div style='font-size:16px; margin-top:16px'>{'Decider' if R['sx'] == R['sy'] else 'Up next'}</div></div>")
        tally += "<span></span>"
    grid = f"display:grid; grid-template-columns:repeat({cols}, minmax(100px, 216px)); gap:4px; min-width:{cols * 104}px"
    return (label("Every meeting", 20)
            + f"<div style='overflow-x:auto; margin-top:10px'><div style='{grid}'>{tiles}</div>"
              f"<div style='{grid}; margin-top:6px'>{tally}</div></div>"
            + ui.note(f"Each photo is the map it ended on. Running tally: {names(R['x'])} first.", 6, 12))


def momentum(R):
    """The rivalry's lead after each meeting: a bar up or down from the line, or a marked block on it when the two are level."""
    meet = R["meet"]; n = len(meet); leads = [m["sx"] - m["sy"] for m in meet]
    lead_max = max(1, *[abs(v) for v in leads]); any_tie = 0 in leads
    # a side nobody ever led on takes only the room a Tied block needs
    top, bot = (74 if max(leads) > 0 else 16), (74 if min(leads) < 0 else 16)
    cols = ""
    for i, (m, lead) in enumerate(zip(meet, leads)):
        fill = A_COL if m["win"] == "x" else B_COL if m["win"] == "y" else ui.STEEL
        who = names(R["x"]) if m["win"] == "x" else names(R["y"]) if m["win"] == "y" else "Nobody"
        state = (f"Tied {m['sx']}–{m['sy']} after this series" if lead == 0 else
                 f"{names(R['x']) if lead > 0 else names(R['y'])} lead {max(m['sx'], m['sy'])}–{min(m['sx'], m['sy'])}")
        tp = ui.tip(f"Series {m['no']} · {m['date'].strftime('%b')} {m['date'].day} · meeting {i + 1} of {n}",
                    f"{who} won {m['score']}" + (" (ended early)" if m["early"] else ""), state,
                    align="l" if i == 0 else "r" if i == n - 1 else "")
        late = f"animation-delay:{.06 * i:.2f}s"
        if lead == 0:
            word = f"Tied {m['sx']}–{m['sy']}" if n <= 5 else "Tied" if n <= 10 else "="
            body = (f"<div class='cb-pop' style='position:absolute; left:0; right:0; top:{top - 13}px; height:26px; box-sizing:border-box; border:1.5px solid {fill if m['win'] else ui.MUTED}; background:{ui.BG}; "
                    f"display:flex; align-items:center; justify-content:center; font-size:12px; font-weight:600; color:{ui.INK}; {late}'>{word}</div>")
        else:
            h = abs(lead) / lead_max * 74
            body = (f"<div class='{'cb-gy' if lead > 0 else 'cb-gyd'}' style='position:absolute; left:0; right:0; {'bottom:' + str(bot) + 'px' if lead > 0 else 'top:' + str(top) + 'px'}; "
                    f"height:{h:.0f}px; background:{fill}; {late}'></div>")
        cols += (f"<div {ui.TAP} style='flex:1 1 0; min-width:0; max-width:120px'><div style='position:relative; height:{top + bot}px'>{body}</div>"
                 f"<span style='display:block; font-size:11px; color:{ui.MUTED}; margin-top:6px; text-align:center'>{'Series ' if n <= 5 else ''}{m['no']}</span>{tp}</div>")
    side = lambda t, mark, m_: f"<div style='margin-top:{m_}px; font-size:12px; color:{ui.MUTED}'>{mark} {t} Ahead</div>"  # noqa: E731
    return (label("Momentum · series lead after each meeting")
            + side(names(R["x"]), "↑", 12)
            + f"<div style='position:relative; margin-top:6px'><div style='position:absolute; left:0; right:0; top:{top}px; height:1px; background:{ui.STEEL}'></div>"
              f"<div style='position:relative; display:flex; gap:6px'>{cols}</div></div>"
            + side(names(R["y"]), "↓", 6)
            + ui.note("Height: the lead. Color: who won that series." + (" Tied: level after it." if any_tie else ""), 8, 12))


def mode_split(R):
    rows, xs, ys, ev = "", [], [], []
    rm = e.maps[e.maps.series_id.isin(R["ids"])]
    S = e.series.set_index("_id")
    xa = {sid: e.lineup_key(S.loc[sid, "team_a"]) == R["kx"] for sid in R["ids"]}
    for mo in [k for k in ["HP", "SND", "OVL", "HJ"] if k in set(rm["mode"])]:
        mm = rm[rm["mode"] == mo]
        wx = int(sum((w == "A") == xa[s] for s, w in zip(mm.series_id, mm.winner) if w in ("A", "B")))
        wy = int(len(mm) - wx)
        (xs if wx > wy else ys if wy > wx else ev).append(MSHORT[mo])
        rows += (f"<div style='margin-top:14px'><div style='display:grid; grid-template-columns:40px minmax(0,1fr) 40px; align-items:baseline'>"
                 f"<span style='font-size:15px; font-weight:600; color:{A_COL}'>{wx}</span>"
                 f"<span style='text-align:center; font-size:15px'>{MODE[mo]}</span>"
                 f"<span style='text-align:right; font-size:15px; font-weight:600'>{wy}</span></div>"
                 f"<div style='display:flex; gap:3px; height:10px; margin-top:6px'><div class='cb-gx fromr' style='flex:{wx} 1 0; background:{A_COL}'></div>"
                 f"<div class='cb-gx' style='flex:{wy} 1 0; background:{B_COL}'></div></div></div>")
    parts = []
    if xs:
        parts.append(f"{names(R['x'])} own {' and '.join(xs)}")
    if ys:
        parts.append(f"{names(R['y'])} own {' and '.join(ys)}")
    txt = "; ".join(parts) + "." if parts else ""
    if ev:
        txt += f" {' and '.join(ev)} {'is' if len(ev) == 1 else 'are'} dead even."
    return label("Maps won by mode") + rows + ui.note(txt.strip(), 10, 12)


def duel(R, rp):
    tot = rp.groupby(["player"]).mar.sum()
    px = tot[tot.index.isin(R["x"])].idxmax(); py = tot[tot.index.isin(R["y"])].idxmax()
    a = rp[rp.player == px].set_index("match_id"); b = rp[rp.player == py].set_index("match_id")
    both = a.index.intersection(b.index); a, b = a.loc[both], b.loc[both]
    n = len(both)
    rows = [("Kills / Map", a.kills.mean(), b.kills.mean(), 1), ("K/D", a.kills.sum() / max(a.deaths.sum(), 1), b.kills.sum() / max(b.deaths.sum(), 1), 2),
            ("MAR", a.mar.sum(), b.mar.sum(), 2 if max(abs(a.mar.sum()), abs(b.mar.sum())) < 2 else 1),
            ("Out-fragged the other", int((a.kills > b.kills).sum()), int((b.kills > a.kills).sum()), 0),
            ("Maps won", int((a.result == "W").sum()), int((b.result == "W").sum()), 0)]
    cell = f"padding:10px 0; border-bottom:1px solid {ui.RULE}"
    body = ""
    for lab, va, vb, dp in rows:
        fa = ui.sg(va, dp) if lab == "MAR" else (f"{va:.{dp}f}" if dp else str(va))
        fb = ui.sg(vb, dp) if lab == "MAR" else (f"{vb:.{dp}f}" if dp else str(vb))
        body += (f"<span style='{cell}; font-size:17px; font-weight:{600 if va > vb else 400}'>{fa}</span>"
                 f"<span style='{cell}; font-size:13px; color:{ui.MUTED}; text-align:center'>{lab}</span>"
                 f"<span style='{cell}; font-size:17px; font-weight:{600 if vb > va else 400}; text-align:right'>{fb}</span>")
    head = (f"<span style='{cell}; font-size:18px; font-weight:600; color:{A_COL}'>{px}</span><span style='{cell}'></span>"
            f"<span style='{cell}; font-size:18px; font-weight:600; text-align:right'>{py}</span>")
    return (label("Key duel · each side's best player")
            + f"<div style='display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr) minmax(0,1fr); column-gap:12px; margin-top:4px'>{head}{body}</div>"
            + ui.note(f"Across the {n} rivalry map{'s' if n != 1 else ''} they played against each other.", 10, 12))


def top_list(R, rp):
    g = rp.groupby("player").agg(mar=("mar", "sum"), k=("kills", "sum"), d=("deaths", "sum"), n=("mar", "size")).sort_values("mar", ascending=False)
    rows = ""
    for p, r in g.iterrows():
        side = A_COL if p in R["x"] else B_COL
        mv = ui.sg(r.mar, 2 if abs(r.mar) < 2 else 1)
        rows += (f"<div style='display:grid; grid-template-columns:12px minmax(0,1fr) auto 64px; align-items:center; gap:12px; min-height:40px; "
                 f"border-bottom:1px solid {ui.RULE}'>{ui.swatch(side, 10, 10)}<span style='font-size:15px'>{p}</span>"
                 f"<span style='font-size:13px; color:{ui.MUTED}'>{r.k / max(r.d, 1):.2f} K/D</span>"
                 f"<span style='text-align:right; font-size:15px; font-weight:600'>{mv}</span></div>")
    n = len(R["meet"]); nm = R["mx"] + R["my"]
    return (label("Top performers in this rivalry") + f"<div style='margin-top:4px'>{rows}</div>"
            + ui.note(f"MAR across all {n} meetings ({nm} maps each).", 10, 12))


def from_the_film(R):
    """What the recordings show about this rivalry: the two lineups against each other in their VOD'd maps.
    Returns (html, the closest player matchup) or ("", None) when none of their maps has a VOD."""
    ids = set(R["ids"])
    vm = [m for m in FK.season_maps(tid) if m.get("series_id") in ids]
    if not vm:
        return "", None
    fg = F.fights(vm); H, O, P = fg["h2h"], fg["open_h2h"], fg["players"]
    X, Y = set(R["x"]), set(R["y"])
    side = lambda M, a_, b_: sum(n for k, row in M.items() if k in a_ for v, n in row.items() if v in b_)  # noqa: E731
    sp = F.spacing(vm)

    def rate(team, num, den):
        d_ = sum(src.get(p, {}).get(den, 0) for p in team for src in [P if num == "traded" else sp])
        n_ = sum(src.get(p, {}).get(num, 0) for p in team for src in [P if num == "traded" else sp])
        return n_ / d_ if d_ else None
    rows = [("Kills on each other", side(H, X, Y), side(H, Y, X), False), ("Opening duels", side(O, X, Y), side(O, Y, X), False),
            ("Deaths traded", rate(X, "traded", "deaths"), rate(Y, "traded", "deaths"), True), ("Deaths alone", rate(X, "alone", "deaths"), rate(Y, "alone", "deaths"), True)]
    pairs_ = [(H.get(a, {}).get(b, 0) + H.get(b, {}).get(a, 0), a, b) for a in R["x"] for b in R["y"]]
    if pairs_ and max(pairs_)[0]:                      # the busiest matchup, as one more comparison line
        _, a_, b_ = max(pairs_)
        rows.append((f"Busiest duel · {a_} vs {b_}", H.get(a_, {}).get(b_, 0), H.get(b_, {}).get(a_, 0), False))
    cell = f"padding:10px 0; border-bottom:1px solid {ui.RULE}"
    body = ""
    for lab, va, vb, is_pct in rows:
        fa = "—" if va is None else (ui.pct(va) if is_pct else str(int(va)))
        fb = "—" if vb is None else (ui.pct(vb) if is_pct else str(int(vb)))
        better_a = va is not None and vb is not None and ((va < vb) if lab == "Deaths alone" else (va > vb))
        better_b = va is not None and vb is not None and ((vb < va) if lab == "Deaths alone" else (vb > va))
        body += (f"<span style='{cell}; font-size:17px; font-weight:{600 if better_a else 400}'>{fa}</span>"
                 f"<span style='{cell}; font-size:13px; color:{ui.MUTED}; text-align:center'>{lab}</span>"
                 f"<span style='{cell}; font-size:17px; font-weight:{600 if better_b else 400}; text-align:right'>{fb}</span>")
    pairs = [(H.get(a, {}).get(b, 0) + H.get(b, {}).get(a, 0), a, b) for a in R["x"] for b in R["y"]]
    tot, pa, pb = max(pairs) if pairs else (0, None, None)
    n = len(vm)
    html = (label(f"From the film · {n} map{'s' if n != 1 else ''}")
            + f"<div style='display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1.3fr) minmax(0,1fr); column-gap:12px; margin-top:4px'>{body}</div>")
    return html, ((pa, pb) if tot else None)


def show_rivalries():
    rivs = rivalries()
    if not rivs:
        ui.splash("No rivalries yet this season", "A matchup appears here once the same two lineups have met twice.", "Everybody's still friends")
        return
    ui.html(ui.note("Lineups that have met at least twice.", 16, 14) + f"<div style='border-top:2px solid {ui.INK}; margin-top:24px'></div>")
    opened = st.session_state.setdefault("rv_open", {})
    for R in rivs:
        n = len(R["meet"])
        small = ui.small_sample() if n < 3 else ""
        wx, wy = (600 if R["sx"] > R["sy"] else 500), (600 if R["sy"] > R["sx"] else 500)
        c1, c2 = st.columns([7, 1], vertical_alignment="center")
        with c1:
            ui.html("<div class='cb-rivhead' style='display:grid; grid-template-columns:minmax(0,1fr) auto minmax(0,1fr); align-items:center; gap:8px 24px; padding:18px 0 14px'>"
                    f"<span class='cb-rivx' style='text-align:right; font-size:17px; font-weight:{wx}'><span style='display:inline-block; width:12px; height:12px; "
                    f"background:{A_COL}; margin-right:10px'></span>{dot(R['x'])}</span>"
                    f"<div class='cb-rivscore' style='text-align:center'><div style='display:flex; justify-content:center; align-items:center; gap:14px; font-weight:300; font-size:34px; line-height:1'>"
                    f"<span class='cbn' style='color:{A_COL}'>{R['sx']}</span><span style='display:inline-block; width:14px; height:1px; background:{ui.MUTED}'></span>"
                    f"<span class='cbn'>{R['sy']}</span></div></div>"
                    f"<span style='font-size:17px; font-weight:{wy}'><span style='display:inline-block; width:12px; height:12px; background:{B_COL}; "
                    f"margin-right:10px'></span>{dot(R['y'])}</span>"
                    # own row under the names and score, so a long meta line doesn't squeeze 4v4 lineups onto two lines
                    f"<div style='grid-column:1 / -1; text-align:center; font-size:13px; color:{ui.MUTED}'>"
                    f"{n} Meetings · Map Count {R['mx']}–{R['my']} · {R['fmt']}{small}</div></div>")
        with c2:
            on = opened.get(R["id"], False)
            if st.button("Hide" if on else "Open", key=f"rv_{R['id']}", type="primary" if on else "secondary", width="stretch"):
                opened[R["id"]] = not on
                st.rerun()
        if opened.get(R["id"]):
            rp = e.pm[e.pm.series_id.isin(R["ids"])]
            film, pair = from_the_film(R)
            ui.html(f"<p style='margin:4px 0 0; font-size:15px'>{status(R)}</p>" + meetings(R)
                    + f"<div style='{GRID2}; margin-top:36px'><section>{momentum(R)}</section><section>{mode_split(R)}</section>"
                      f"<section>{duel(R, rp)}</section><section>{top_list(R, rp)}</section>"
                      + (f"<section>{film}</section>" if film else "") + "</div>" + ("" if film else "<div style='height:28px'></div>"))
            if film:
                FK.adv_button("Open This Rivalry in Visualizations →", key=f"rvf_{abs(hash(R['id'])) % 10 ** 8}", top=16,
                               **({"h2h": f"{pair[0]}~{pair[1]}"} if pair else {}))
                ui.html("<div style='height:24px'></div>")
        ui.html(f"<div style='border-bottom:1px solid {ui.RULE}'></div>")


# ===================================================================== Preview
# The whole matchup on one board: who's playing, with the win chance between them. Under it one view at a time, so the board stays
# in sight: Snapshot (the two sides stat by stat, beside player against player) or Maps & Stat Lines (every map, and the picked
# one's projected lines). What's only wanted now and then is folded.
TEAM_CSS = f"""<style>
.st-key-pv_pick_A, .st-key-pv_pick_B {{ display:grid !important; grid-template-columns:repeat(auto-fill, minmax(72px, 1fr)); gap:6px !important; }}
.st-key-pv_pick_A > *, .st-key-pv_pick_B > * {{ width:100% !important; min-width:0 !important; }}
[class*="st-key-pvc_"] {{ position:relative; width:100% !important; min-width:0; }}
[class*="st-key-pvc_"] [data-testid="stMarkdownContainer"] {{ margin-bottom:0 !important; }}
[class*="st-key-pvc_"] [data-testid="stElementContainer"]:has(button) {{ position:absolute; inset:0; z-index:3; margin:0; width:100% !important; }}
[class*="st-key-pvc_"] [data-testid="stElementContainer"]:has(button) > div, [class*="st-key-pvc_"] .stButton {{ height:100%; width:100%; }}
[class*="st-key-pvc_"] :is(button, button:disabled, button *) {{ opacity:0 !important; color:transparent !important; }}
[class*="st-key-pvc_"] button {{ width:100%; height:100% !important; min-height:0; cursor:pointer; }}
[class*="st-key-pvc_"] button:disabled {{ cursor:default; }}
.pv-card {{ position:relative; width:100%; height:48px; padding:6px 8px; box-sizing:border-box; border:1px solid {ui.RULE2};
  border-radius:2px; font-size:14px; line-height:1.2; color:{ui.INK}; white-space:nowrap; }}
.pv-card > div:not(.cb-tip) {{ overflow:hidden; text-overflow:ellipsis; }}
.pv-card .pv-s {{ font-size:12px; }}
.st-key-pv_pick_A .pv-card.on {{ background:{A_COL}; border-color:{A_COL}; color:{ui.on(A_COL)}; }}
.st-key-pv_pick_B .pv-card.on {{ background:{B_COL}; border-color:{B_COL}; color:{ui.on(B_COL)}; }}
.pv-card.off {{ opacity:0.6; }}
[class*="st-key-pvc_"]:hover .pv-card:not(.on):not(.off) {{ border-color:{ui.INK}; }}
[class*="st-key-pvc_"]:hover .cb-tip {{ display:block; }}
[class*="st-key-pvc_"]:has(button:focus-visible) {{ outline:2px solid {ui.BLUE}; outline-offset:2px; }}
.st-key-pv_mid, .st-key-pv_mid .cb, .st-key-pv_mid .cb div {{ text-align:center; }}
.st-key-pv_mid [data-testid="stElementContainer"] {{ width:100% !important; }}
.st-key-pv_mid .stButton {{ display:flex; justify-content:center; margin-top:6px; }}
.st-key-pv_fold {{ margin-top:10px; }}
.pv-tape {{ display:grid; grid-template-columns:minmax(0,1fr) auto minmax(0,1fr); column-gap:12px; margin-top:2px; }}
.pv-tape > span {{ padding:8px 0; min-height:21px; border-bottom:1px solid {ui.RULE}; font-size:15px; display:flex; align-items:center; }}
.pv-tape > span:nth-child(3n+2) {{ font-size:13px; color:{ui.MUTED}; justify-content:center; text-align:center; }}
.pv-tape > span:nth-child(3n) {{ justify-content:flex-end; text-align:right; }}
.st-key-pv_views {{ margin-top:22px; }}
.st-key-pv_outlook_row {{ justify-content:space-between; row-gap:8px; }}
.st-key-pv_outlook_row .cb-h2 {{ margin-top:20px !important; }}
.st-key-pv_outlook_row > [data-testid="stElementContainer"]:first-child {{ flex:1 1 220px !important; width:auto !important; min-width:0; }}
.st-key-pv_outlook_row > [data-testid="stElementContainer"]:last-child {{ flex:0 0 auto !important; width:auto !important; }}
@media (max-width:640px) {{
  .st-key-pv_board > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] {{ row-gap:20px !important; }}
  .st-key-pv_two > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] {{ row-gap:28px !important; }}
  .st-key-pv_fold > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] {{ row-gap:10px !important; }}
  .st-key-pv_mid .pv-says {{ display:inline-block; margin:8px 4px 0 !important; }}
}}
/* a tablet: the two teams side by side with the win chance in a row under them, and each view's halves one under the other */
@media (min-width:641px) and (max-width:1100px) {{
  :is(.st-key-pv_board, .st-key-pv_two) > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] {{ flex-wrap:wrap !important; row-gap:22px !important; }}
  .st-key-pv_board [data-testid="stColumn"] {{ flex:1 1 calc(50% - 1rem) !important; min-width:0 !important; }}
  .st-key-pv_board [data-testid="stColumn"]:has(.st-key-pv_mid), .st-key-pv_two [data-testid="stColumn"] {{ flex:1 1 100% !important; min-width:0 !important; }}
  .st-key-pv_board [data-testid="stColumn"]:has(.st-key-pv_mid) {{ order:3; }}
  .st-key-pv_mid {{ flex-direction:row !important; justify-content:center; align-items:center; gap:24px !important; }}
  .st-key-pv_mid > [data-testid="stElementContainer"] {{ width:auto !important; flex:none; }}
  .st-key-pv_mid .cb div.pv-mid {{ display:flex; align-items:center; gap:20px; }} .st-key-pv_mid .cb .pv-mid > div {{ margin-top:0 !important; }} .st-key-pv_mid .cb .pv-mid > div:first-child {{ display:none; }}
  .st-key-pv_mid .pv-says {{ margin-top:2px !important; }} .st-key-pv_mid .stButton {{ margin-top:0; }}
}}
</style>"""


def show_preview():
    if e.empty:
        ui.splash(f"Previews need a few {tname} series first", "Until then, switch the season to Black Ops 7 to preview with last year's ratings.", "Too early to call")
        return
    R, det = e.ratings()
    pool = [p for p in e.players if p in R]
    ss = st.session_state
    if "pv_a" not in ss:
        ss.pv_a = pool[:6:2][:3] if len(pool) >= 6 else pool[: len(pool) // 2]
        ss.pv_b = pool[1:6:2][:3] if len(pool) >= 6 else pool[len(pool) // 2:]
    ss.pv_a = [p for p in ss.pv_a if p in pool]; ss.pv_b = [p for p in ss.pv_b if p in pool]
    TA, TB = ss.pv_a, ss.pv_b
    avg = lambda t: sum(R[p] for p in t) / len(t)  # noqa: E731
    prob = lambda a, b: pf.chance(avg(a), avg(b))  # noqa: E731

    ui.html(f"<div style='border-top:2px solid {ui.INK}; margin-top:20px'></div>" + TEAM_CSS)

    def toggle(side, p):
        cur = ss.pv_a if side == "A" else ss.pv_b
        nxt = [x for x in cur if x != p] if p in cur else cur + [p]
        if side == "A":
            ss.pv_a = nxt
        else:
            ss.pv_b = nxt

    def even_out():
        allp = ss.pv_a + ss.pv_b; h = len(allp) // 2; best = None
        for a in combinations(allp, h):
            b = [p for p in allp if p not in a]
            dd = abs(prob(list(a), b) - 0.5)
            if best is None or dd < best[0]:
                best = (dd, list(a), b)
        ss.pv_a, ss.pv_b = best[1], best[2]

    # ---------------- the board: the two sides and the win chance between them
    pm = e.pm
    ka, kb = e.lineup_key(TA), e.lineup_key(TB)
    S = e.series.set_index("_id")
    lk = {sid: (e.lineup_key(r.team_a), e.lineup_key(r.team_b)) for sid, r in S.iterrows()}
    M = e.maps.copy()
    M["la"] = M.series_id.map(lambda s: lk[s][0]); M["lb"] = M.series_id.map(lambda s: lk[s][1])
    vs = M[((M.la == ka) & (M.lb == kb)) | ((M.la == kb) & (M.lb == ka))]
    vs_w = int((((vs.la == ka) & (vs.winner == "A")) | ((vs.lb == ka) & (vs.winner == "B"))).sum()); vs_l = len(vs) - vs_w
    ready = bool(TA and TB)
    if ready:
        p = prob(TA, TB); pa = round(p * 100); pb = 100 - pa

    with st.container(key="pv_board"):
        c1, c2, c3 = st.columns([1, .56, 1], gap="medium")
    for col, side, color in ((c1, "A", A_COL), (c3, "B", B_COL)):
        mine, other = (TA, TB) if side == "A" else (TB, TA)
        with col:
            who = f"<span style='display:flex; align-items:center; gap:8px; font-size:16px; font-weight:600'>{ui.swatch(color, 12, 12)}Team {side}</span>"
            sub = f"<span style='font-size:13px; color:{ui.MUTED}'>{f'Avg Rating {round(avg(mine))}' if mine else 'Nobody yet'}</span>"
            ui.html(f"<div style='display:flex; justify-content:space-between; align-items:center; padding:14px 0 10px'>{who}{sub}</div>")
            with st.container(horizontal=True, gap="small", key=f"pv_pick_{side}"):
                for q in pool:
                    taken = q in other; d = det[q]
                    line = f"Team {'B' if side == 'A' else 'A'}" if taken else str(R[q])
                    # the same hover tips as the rest of the site (plain CSS, so they close the moment the mouse leaves),
                    # with an invisible button over the card for the tap. Streamlit's own button tips stuck after a click.
                    tp = "" if taken else ui.tip(f"{q} · rating {R[q]}", f"Typical map {ui.sg(d[1], 2)}, best stretches {ui.sg(d[2], 2)} (league average 0)",
                                                 f"{d[0]} maps this season" + (f", leaning on {d[4]} from the last one" if d[4] else "") + f" · {d[3]}% confidence",
                                                 align="l" if side == "A" else "r", below=True)
                    with st.container(gap=None, width="content", key=f"pvc_{side}_{q}"):
                        ui.html(f"<div class='pv-card{' on' if q in mine else ''}{' off' if taken else ''}'><div>{q}</div>"
                                f"<div class='pv-s'>{line}</div>{tp}</div>")
                        st.button(q, key=f"pv_{side}_{q}", disabled=taken, on_click=toggle, args=(side, q))
    with c2, st.container(key="pv_mid", gap="small"):
        if ready:
            uneven = len(TA) != len(TB)             # 4 against 2: ratings compare the average player, so this isn't who'd win
            verdict = f"{len(TA)} vs {len(TB)}, uneven teams" if uneven else "Even matchup" if abs(pa - 50) <= 5 else f"Leans Team {'A' if pa > 50 else 'B'}"
            met = ("First meeting" if not len(vs) else f"Level at {vs_w}–{vs_l} in maps" if vs_w == vs_l else
                   f"Team {'A' if vs_w > vs_l else 'B'} leads {max(vs_w, vs_l)}–{min(vs_w, vs_l)} in maps")
            ui.html(f"<div class='pv-mid'><div style='margin-top:14px; font-size:12px; font-weight:600; letter-spacing:1.6px; text-transform:uppercase; color:{ui.MUTED}'>{'Player for Player' if uneven else 'Win Chance'}</div>"
                    f"<div style='display:flex; justify-content:center; align-items:center; gap:12px; margin-top:8px; font-weight:300; font-size:42px; line-height:1'><span style='color:{A_COL}'>{pa}</span>"
                    f"<span style='flex:none; width:14px; height:1px; background:{ui.MUTED}'></span><span>{pb}</span></div>"
                    f"<div><div class='pv-says' style='margin-top:10px; font-size:15px; font-weight:600'>{verdict}</div><div class='pv-says' style='margin-top:3px; font-size:13px; color:{ui.MUTED}'>{met}</div></div></div>")
        else:
            ui.html(f"<div style='margin-top:14px; padding:16px 12px; border:1px dashed {ui.STEEL}; font-size:14px'>Pick at least one player for each team.</div>")
        st.button("Make Fair Teams", disabled=len(TA) + len(TB) < 2, on_click=even_out)
    if not ready:
        return
    rt = lambda x: f"{x} {R[x]}"  # noqa: E731
    bo5 = round(pf.series_chance(p) * 100)
    odds = lambda s, a, b: (f"Team {s} · {a}%, player for player", "The average player on each side, not the numbers") if len(TA) != len(TB) else (f"Team {s} · {a}% to win a map", f"{b}% to win a best of 5")  # noqa: E731
    ta = ui.tip(*odds("A", pa, bo5), " · ".join(rt(x) for x in TA), f"Average rating {round(avg(TA))}", align="l", below=True)
    tb = ui.tip(*odds("B", pb, 100 - bo5), " · ".join(rt(x) for x in TB), f"Average rating {round(avg(TB))}", align="r", below=True)
    ui.html(f"<div style='display:flex; height:22px; margin-top:10px'>"
            f"<div class='cb-tap cb-bal' tabindex='0' style='--from:50%; flex:0 0 {pa}%; background:{A_COL}; color:{ui.on(A_COL)}; font-size:12px; font-weight:600; display:flex; align-items:center; padding:0 8px'>{pa}%{ta}</div>"
            f"<div {ui.TAP} style='flex:{pb} 1 0; background:{B_COL}; color:{ui.on(B_COL)}; font-size:12px; font-weight:600; display:flex; align-items:center; justify-content:flex-end; padding:0 8px'>{pb}%{tb}</div></div>"
            + (ui.note("This compares the average player on each side. With more players, the bigger team would win more than it says.", 8, 12) if len(TA) != len(TB) else ""))

    # ---------------- every map's edge, from how these players have done on it (the same sum as the Map Outlook)
    modes = [k for k in ["HP", "SND", "OVL", "HJ"] if k in set(pm["mode"])]
    cfg = ts.get(tid or pm.title.iloc[-1], {})
    past = {k: (int((g == "W").sum()), int((g != "W").sum())) for k, g in pm.groupby(["player", "mode", "map"]).result}
    rec = lambda pl, m_, mp_: past.get((pl, m_, mp_), (0, 0))  # noqa: E731
    even = lambda tm, m_, mp_: float(np.mean([(w + 1) / (w + l + 2) for w, l in (rec(q, m_, mp_) for q in tm)]))  # noqa: E731

    def pool_of(m_):
        listed = ((cfg.get("modes") or {}).get(m_, {})).get("maps", [])
        on = [m["name"] for m in listed if m.get("status") != "retired"] or sorted(pm[pm["mode"] == m_]["map"].unique())
        return on, [m["name"] for m in listed if m.get("status") == "retired" and m["name"] not in on]
    edge_of = lambda m_, mp_: even(TA, m_, mp_) - even(TB, m_, mp_)  # noqa: E731

    with st.container(horizontal=True, wrap=True, vertical_alignment="center", key="pv_views"):
        view = st.segmented_control("View", ["snap", "maps"], default="snap", format_func={"snap": "Snapshot", "maps": "Maps & Stat Lines"}.get, required=True, key="pv_view",
                                    label_visibility="collapsed", width="content") or "snap"
    if view == "maps":
        return maps_view(TA, TB, modes, cfg)

    # ---------------- Snapshot: the two teams stat by stat, and player against player
    def lineup_rec(k):
        x = M[(M.la == k) | (M.lb == k)]
        if x.empty:
            return "Never played"
        w = int((((x.la == k) & (x.winner == "A")) | ((x.lb == k) & (x.winner == "B"))).sum())
        return f"{w}–{len(x) - w}"
    team = pm.pivot_table(index="match_id", columns="player", values="team", aggfunc="first")
    win = pm.pivot_table(index="match_id", columns="player", values="result", aggfunc="first")

    def pairs(tm):
        out = []
        for a, b in combinations(tm, 2):
            n = w = 0
            if a in team and b in team:
                same = team[a].notna() & (team[a] == team[b]); n = int(same.sum()); w = int((win.loc[same, a] == "W").sum())
            out.append((a, b, w, n))
        return out
    PA, PB = pairs(TA), pairs(TB)

    def best_pair(ps):                                # the pair with the best record, once they've shared at least 3 maps
        ok = [q for q in ps if q[3] >= 3] or [q for q in ps if q[3]]
        if not ok:
            return "Solo" if not ps else "Never teamed"
        a, b, w, n = max(ok, key=lambda q: (q[2] / q[3], q[3]))
        if not w and len(ps) > 1:
            return "None stands out"
        return f"{a} + {b} <span style='white-space:nowrap; color:{ui.MUTED}'>{round(w / n * 100)}%</span>"

    def side_of(tm):
        x = pm[pm.player.isin(tm)]
        by = {k: float(np.mean([((y.result == "W").sum() + 1) / (len(y) + 2) for y in (x[(x.player == q) & (x["mode"] == k)] for q in tm)])) for k in modes}
        top = max(by, key=by.get)
        return dict(kd=x.kills.sum() / max(x.deaths.sum(), 1), mar=float(np.mean([x[x.player == q].mar.mean() for q in tm])), dmg=x.damage.mean(),
                    win=float(np.mean([(x[x.player == q].result == "W").mean() for q in tm])) * 100, mode=MSHORT[top])
    sa_, sb_ = side_of(TA), side_of(TB)
    lean = sorted((edge_of(k, m), f"{m} <span style='white-space:nowrap; color:{ui.MUTED}'>{MSHORT[k]}</span>") for k in modes for m in pool_of(k)[0])
    best_a = lean[-1][1] if lean and lean[-1][0] >= .04 else "None stands out"; best_b = lean[0][1] if lean and lean[0][0] <= -.04 else "None stands out"
    tape = [("Avg Rating", avg(TA), avg(TB), lambda v: str(round(v))), ("K/D", sa_["kd"], sb_["kd"], lambda v: f"{v:.2f}"), ("MAR / Map", sa_["mar"], sb_["mar"], lambda v: ui.sg(v, 2)),
            ("Damage / Map", sa_["dmg"], sb_["dmg"], ui.n0), ("Map Win %", sa_["win"], sb_["win"], lambda v: f"{v:.0f}%")]
    cells = ""
    for lab, va, vb, f in tape:
        A_, B_ = ("—" if v != v else f(v) for v in (va, vb))
        cells += (f"<span style='font-weight:{600 if va > vb and A_ != B_ else 400}'>{A_}</span><span>{lab}</span><span style='font-weight:{600 if vb > va and A_ != B_ else 400}'>{B_}</span>")
    for lab, A_, B_ in (("Best Mode", sa_["mode"], sb_["mode"]), ("Best Map", best_a, best_b), ("Best Pair", best_pair(PA), best_pair(PB)), ("As a Lineup", lineup_rec(ka), lineup_rec(kb))):
        cells += f"<span><span>{A_}</span></span><span>{lab}</span><span><span>{B_}</span></span>"
    th = "".join(f"<th style='padding:8px 2px; font-size:13px; color:{ui.MUTED}; font-weight:500; text-align:center; overflow:hidden; "
                 f"text-overflow:ellipsis; white-space:nowrap'>{b}</th>" for b in TB)
    trs = ""
    for ri, a in enumerate(TA):
        tds = ""
        for ci, b in enumerate(TB):
            if a in team and b in team:
                opp = team[a].notna() & team[b].notna() & (team[a] != team[b]); n = int(opp.sum()); w = int((win.loc[opp, a] == "W").sum())
            else:
                n = w = 0
            if n:
                fr = w / n; bg, fg = ui.shade(fr, n < 5)
                # bottom row opens above so the tip never hangs off the grid; edge columns anchor inward so it stays on a phone screen
                tp = ui.tip(f"{a} vs {b}", f"{a} won {w} of {n} maps against {b}", "Small sample: under 5 maps" if n < 5 else "",
                            align="r" if ci == len(TB) - 1 and len(TB) > 1 else ("l" if ci == 0 and len(TB) > 1 else ""), below=ri < len(TA) - 1)
                tds += (f"<td {ui.TAP} style='text-align:center; padding:8px 4px; background:{bg}; color:{fg}'><span style='display:block; font-size:14px; "
                        f"font-weight:600'>{round(fr * 100)}%</span><span style='display:block; font-size:11px'>{n} maps</span>{tp}</td>")
            else:
                tds += f"<td style='text-align:center; padding:8px 4px; background:{ui.TRACK}; color:{ui.MUTED}; font-size:12px'>{'<span class=cb-ondk>Never opposed</span><span class=cb-onph>—</span>' if len(TB) > 3 else 'Never opposed'}</td>"
        trs += f"<tr><td style='padding:8px 6px 8px 0; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis'>{a}</td>{tds}</tr>"
    with st.container(key="pv_two"):
        c1, c2 = st.columns(2, gap="large")
    with c1:
        ui.html(label("Tale of the tape", 6) + f"<div class='pv-tape'>{cells}</div>")
    with c2:
        # no scroll box: fixed, even columns always fit, so hover tips are never clipped and no scrollbars appear
        ui.html(f"{label('Head to head · Team A player’s map win %', 6)}<div style='margin-top:4px'>"
            f"<table style='width:100%; table-layout:fixed; border-collapse:separate; border-spacing:3px; font-size:14px'>"
            f"<colgroup><col style='width:64px'>{'<col>' * len(TB)}</colgroup>"
            f"<thead><tr><th></th>{th}</tr></thead><tbody>{trs}</tbody></table></div>"
            + ui.note(f"{'Lighter' if ui.is_dark() else 'Darker'}: the Team A player wins more. Faded: under 5 maps." + (" <span class='cb-onph' style='display:inline'>A dash: never opposed.</span>" if len(TB) > 3 else ""), 6, 12))

    with st.container(key="pv_fold"):
        x1, x2 = st.columns(2, gap="large")
    with x1, st.expander("Every Teammate Pair"):
        row = f"display:flex; justify-content:space-between; gap:12px; padding:9px 0; border-bottom:1px solid {ui.RULE}; font-size:14px"
        prs = "".join(f"<div style='{row}'><span style='display:inline-flex; align-items:center; gap:10px'>{ui.swatch(col, 10, 10)}{a} + {b}</span>"
                      f"<span style='font-weight:{600 if n and w / n >= 0.55 else 400}'>{f'{round(w / n * 100)}% · {n} maps' if n else 'Never teamed'}</span></div>"
                      for ps, col in ((PA, A_COL), (PB, B_COL)) for a, b, w, n in ps)
        ui.html(prs or f"<p style='font-size:14px; color:{ui.MUTED}'>Solo players, so no pairs.</p>")
    with x2, st.expander("How This Works"):
        ui.html(ui.note("Win chances come from player ratings, built from every stat (MAR, K/D, damage, objective play, assists). A player's best "
                        "stretches count extra and recent maps count a bit more. A new season starts from last season's form at half weight, and "
                        "this season's maps take over as they're played. The number on a player's button is that rating.", 0, 13)
                + ui.note("100 rating points between two teams is worth about 64% on a map, and 50 points about 57%. League sides have been picked "
                          "evenly enough that few games start far from even.", 10, 13)
                + ui.note("Make Fair Teams reshuffles everyone selected into the most even split. A player on one team is grayed out on the other.", 10, 13)
                + ui.note("Tale of the Tape covers every map these players have played this season. Best Map is the one that leans that team's way the most, "
                          "and Best Pair needs 3 maps together when anyone has that many.", 10, 13))


def maps_view(TA, TB, modes, cfg):
    """Which maps suit each side, then what each player is expected to put up on the map picked."""
    pm = e.pm
    right = h2_row("Map Outlook", "pv_outlook_row")
    with right:
        mo = st.segmented_control("Outlook Mode", modes, default=modes[0], format_func=MSHORT.get, required=True, key="pv_mode",
                                  label_visibility="collapsed", width="content") or modes[0]
    mcfg = (cfg.get("modes") or {}).get(mo, {})
    active = [m["name"] for m in mcfg.get("maps", []) if m.get("status") != "retired"] or sorted(pm[pm["mode"] == mo]["map"].unique())
    retired = [m["name"] for m in mcfg.get("maps", []) if m.get("status") == "retired"]
    d = pm[pm["mode"] == mo]
    outl = []
    for mp in active:
        x = d[d["map"] == mp]

        def side(t):
            vals, recs = [], []
            for pl in t:
                y = x[x.player == pl]; n = len(y); w = int((y.result == "W").sum())
                vals.append((w + 1) / (n + 2)); recs.append(f"{pl} {w}–{n - w}" if n else f"{pl} never played it")
            return float(np.mean(vals)), recs
        sa, ra = side(TA); sb, rb = side(TB)
        outl.append((mp, sa, sb, ra, rb))
    outl.sort(key=lambda r: r[2] - r[1])
    rows = ""
    for mp, sa, sb, ra, rb in outl:
        lab = "Even" if abs(sa - sb) < 0.04 else ("Suits Team A" if sa > sb else "Suits Team B")
        cut = 100 * sa / (sa + sb)                                     # both sides fill the bar, each by its share
        num = lambda v, on: f"<span style='font-weight:{600 if on else 400}; color:{ui.INK if on else ui.MUTED}'>{round(100 * v)}%</span>"  # noqa: E731
        bar = (f"<div><div style='display:flex; justify-content:space-between; font-size:13px; line-height:1; margin-bottom:6px; font-variant-numeric:tabular-nums'>{num(sa, sa >= sb)}{num(sb, sb >= sa)}</div>"
               f"<div style='position:relative; height:12px; display:flex; gap:2px'><div style='width:{cut:.1f}%; background:{A_COL}'></div><div style='flex:1; background:{B_COL}'></div>"
               f"<i style='position:absolute; left:50%; top:-3px; bottom:-3px; width:2px; margin-left:-1px; background:{ui.INK}; box-shadow:0 0 0 1px {ui.BG}'></i></div></div>")
        tp = ui.tip(f"{mp} · {lab}", "Team A: " + " · ".join(ra), "Team B: " + " · ".join(rb), align="l")
        rows += (f"<div {ui.TAP} class='cb-outl' style='display:grid; grid-template-columns:64px minmax(90px, 140px) minmax(0,1fr); align-items:center; gap:12px 18px; padding:10px 0; "
                 f"border-bottom:1px solid {ui.RULE}'><div>{ui.img_tag(mp, width='64px')}</div>"
                 f"<div><div style='font-size:15px; font-weight:600'>{mp}</div><div style='font-size:12px; color:{ui.MUTED}; margin-top:2px'>{lab}</div></div>{bar}{tp}</div>")
    key_ = lambda c, t: f"<span style='display:inline-flex; align-items:center; gap:7px'>{ui.swatch(c, 10, 10)}{t}</span>"  # noqa: E731
    ui.html(f"<div style='border-top:2px solid {ui.INK}; margin-top:8px'></div>"
            + ui.note("Each side's average win rate on the map, counted toward 50% for anyone who has barely played it.", 10, 13)
            + f"<div style='margin-top:4px'>{rows}</div>"
            + f"<div style='display:flex; justify-content:space-between; font-size:12.5px; color:{ui.MUTED}; margin-top:10px'>{key_(A_COL, 'Team A')}{key_(B_COL, 'Team B')}</div>")

    # ---------------- projected stat lines
    right = h2_row("Projected Stat Lines")
    opts = [r[0] for r in outl] + [m for m in retired if m not in active]
    with right:
        mp = st.selectbox(f"{MSHORT[mo]} Map", opts, key=f"pv_map_{mo}", format_func=lambda m: m + (" (retired)" if m in retired else ""))
    stats = pj.stats_for(mo)
    lab = {"kills": "Kills", "damage": "Damage", "hill_time": "Hill Time", "first_bloods": "First Bloods", "overloads": "Overloads", "hj_plants": "Plants"}
    fe = {"kills": lambda v: f"{v:.1f}", "damage": ui.n0, "hill_time": ui.mmss, "first_bloods": lambda v: f"{v:.1f}", "overloads": lambda v: f"{v:.1f}", "hj_plants": lambda v: f"{v:.1f}"}
    fr = {"hill_time": ui.mmss, "damage": ui.n0}
    size = min(4, max(len(TA), len(TB), 3))
    blocks = ""
    for tm, col, nm in ((TA, A_COL, "Team A"), (TB, B_COL, "Team B")):
        th = "".join(f"<th style='text-align:right; font-weight:600; font-size:12px; color:{ui.MUTED}; padding:8px 6px; border-bottom:1px solid {ui.RULE}; "
                     f"white-space:nowrap'>{lab[s]}</th>" for s in stats)
        trs = ""; tot = {s: 0.0 for s in stats}
        for pl in tm:
            r = _proj(tid, pl, mo, mp, size, data.version())
            nmo = max((v["nmo"] for v in r.values()), default=0); nmap = max((v["nm"] for v in r.values()), default=0)
            conf = pj.confidence(r["kills"]) if "kills" in r else "Low"
            cells = ""
            for s in stats:
                if s in r:
                    tot[s] += r[s]["e"]; f_ = fr.get(s, lambda v: str(int(round(v))))
                    cells += (f"<td style='padding:8px 6px; border-bottom:1px solid {ui.RULE}; text-align:right; white-space:nowrap'>"
                              f"<span style='display:block; font-size:15px; font-weight:500'>{fe[s](r[s]['e'])}</span>"
                              f"<span style='display:block; font-size:11px; color:{ui.MUTED}'>{f_(r[s]['lo'])}–{f_(r[s]['hi'])}</span></td>")
                else:
                    cells += f"<td style='padding:8px 6px; border-bottom:1px solid {ui.RULE}; text-align:right'>—</td>"
            sub = f"{conf} confidence · {nmap} here" if r else "No games in this mode"
            trs += (f"<tr><td style='padding:8px 6px; border-bottom:1px solid {ui.RULE}; font-weight:600'>{pl}"
                    f"<span style='display:block; font-size:11px; font-weight:400; color:{ui.MUTED}'>{sub}</span></td>{cells}</tr>")
        trs += (f"<tr><td style='padding:8px 6px; font-size:13px; color:{ui.MUTED}'>Team total</td>"
                + "".join(f"<td style='padding:8px 6px; text-align:right; font-size:14px; font-weight:600'>{fe[s](tot[s])}</td>" for s in stats) + "</tr>")
        blocks += (f"<div style='min-width:0'><div style='display:flex; align-items:center; gap:8px; font-size:12px; font-weight:600; letter-spacing:1.6px; "
                   f"text-transform:uppercase; color:{ui.MUTED}; padding-bottom:8px; border-bottom:1px solid {ui.STEEL}'>{ui.swatch(col, 10, 10)}{nm}</div>"
                   f"<div style='overflow-x:auto'><table style='width:100%; min-width:300px; border-collapse:collapse; font-size:14px'>"
                   f"<thead><tr><th style='text-align:left; font-weight:600; font-size:12px; color:{ui.MUTED}; padding:8px 6px; border-bottom:1px solid {ui.RULE}'>Player</th>{th}</tr></thead>"
                   f"<tbody>{trs}</tbody></table></div></div>")
    ui.html(f"<div style='border-top:2px solid {ui.INK}; margin-top:8px'></div>"
            + ui.note("Small numbers: the likely range.", 10, 13)
            + f"<div style='{GRID2}; margin-top:14px'>{blocks}</div>")
    st.page_link("pages/5_Projections.py", label="Open the Full Projections Page →")


@st.cache_resource(show_spinner=False, max_entries=4)
def _fits(t, v):
    return pj.fit(data.engine(t).pm, data.engine(t).prior)


@st.cache_data(show_spinner=False, max_entries=512)
def _proj(t, player, mode, mp, size, v):
    return pj.project(data.engine(t).pm, player, mode, mp, n=8000, fits=_fits(t, v), prior=data.engine(t).prior, size=size)


if tab == "riv":
    show_rivalries()
else:
    show_preview()