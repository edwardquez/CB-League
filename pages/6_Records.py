"""Records & Awards: the season's awards, the record book and the league's oddest numbers."""
import re
from html import escape as E

import pandas as pd
import streamlit as st

from cbl import data
from cbl.ui import live, page, styles as ui

page.start("Records")
season = page.header("Records & Awards")
tid = page.title_id(season)
e = data.engine(tid)
ts = data.titles()
MS = {"HP": "HP", "SND": "SnD", "OVL": "OVL", "HJ": "Hijack"}
MODEN = {"HP": "Hardpoint", "SND": "Search and Destroy", "OVL": "Overload", "HJ": "Hijack"}
MIN = 10

tab = st.segmented_control("View", ["awards", "records", "fun"], default="awards", required=True, key="ra_tab", label_visibility="collapsed",
                           format_func={"awards": "Awards", "records": "Records", "fun": "Fun Facts"}.get) or "awards"
if e.empty:
    ui.splash(f"No {ts.get(season, {}).get('name', '')} records yet", "Records and awards fill in as series are entered.", "Every record is up for grabs")
    page.stop()


def short(t):
    return ts.get(t, {}).get("short", t)


def join(names):
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " & " + names[-1]


def top2(sr: pd.Series, fmt, low=False):
    """{who: the leaders, lead: the first of them, v, best, ru: whoever is next (or ""), rv, share: how close they are, 0 to 1}."""
    sr = sr.dropna().sort_values(ascending=low)
    if sr.empty:
        return None
    best = sr.iloc[0]; lead = sr[(sr - best).abs() < 1e-9]
    rest = sr[~sr.index.isin(lead.index)]
    out = {"who": join(lead.index), "lead": lead.index[0], "v": fmt(best), "best": best, "ru": "", "rv": "", "share": 0}
    if len(rest):
        nx = rest.iloc[0]
        if fmt(nx) == out["v"] and fmt is ui.sg:                        # too close to tell apart at one decimal
            out["v"] = ui.sg(best, 2); fmt = lambda v: ui.sg(v, 2)  # noqa: E731
        out |= {"ru": join(rest[(rest - nx).abs() < 1e-9].index), "rv": fmt(nx), "share": max(0, min(1, nx / best)) if best > 0 else 0}
    return out


def best_game(pm, p, by, mode=None, ok=None):
    """The game that shows it best: this player's top one by `by`, in that mode, among those that count."""
    x = pm[pm.player == p]
    x = x[x["mode"] == mode] if mode else x
    x = x[ok(x)] if ok is not None and ok(x).any() else x
    x = x.dropna(subset=[by])
    return x.sort_values([by, "mar"], ascending=False).iloc[0] if len(x) else None


def awards_for(t):
    """(the season's MVP, the trophy case). Each award: {name, who, v, unit, ru, rv, share, map, cap (the game that shows it), foot}."""
    x = data.engine(t)
    pm = x.pm.copy(); pm["kd"] = pm.kills / pm.deaths.clip(lower=1)
    st_ = x.standings(); q = st_[st_.n >= MIN] if (st_.n >= MIN).any() else st_
    several = pm["title"].nunique() > 1
    where_ = lambda g: f"{short(g['title']) + ' ' if several else ''}Series {int(g['series_no'])}"  # noqa: E731
    line = lambda g: f"{int(g['kills'])}–{int(g['deaths'])} on {g['map']}, {where_(g)}"  # noqa: E731
    out = []

    def add(name, a, g, cap=line, unit="", foot=""):
        if a:
            out.append({"name": name, **a, "unit": unit, "map": g["map"] if g is not None else "", "cap": cap(g) if g is not None else "", "foot": foot})
    mvp = top2(q.mar, ui.sg)
    if mvp:
        g = best_game(pm, mvp["lead"], "mar")
        mvp |= {"map": g["map"], "cap": f"{int(g['kills'])}–{int(g['deaths'])} on {g['map']} {MODEN.get(g['mode'], g['mode'])}, {where_(g)}, worth {ui.sg(g['mar'], 2)} MAR"}
    for mo in [m for m in ["HP", "SND", "OVL", "HJ"] if m in set(pm["mode"])]:
        s = x.standings(mo); s = s[s.n >= 5] if (s.n >= 5).any() else s
        a = top2(s.mar, ui.sg)
        add(f"Best in {MODEN[mo]}", a, best_game(pm, a["lead"], "mar", mo) if a else None, unit="MAR")
    mv = x.series_mvps()
    a = top2(pd.Series([v[0] for v in mv.values()]).value_counts().astype(float), lambda v: str(int(v)))
    if a:
        mine = {k for k, v in mv.items() if v[0] == a["lead"]}
        add("Most Series MVPs", a, best_game(pm[pm.series_id.isin(mine)], a["lead"], "mar"))
    a = top2(q.kd, lambda v: f"{v:.2f}")
    add("Best K/D", a, best_game(pm, a["lead"], "kd", ok=lambda d: d.kills >= 10) if a else None, cap=lambda g: f"{g['kd']:.2f}: {line(g)}")
    a = top2(q.wp, ui.pct)
    if a:                                                                    # their best map to win on: the map and mode they've the best record at
        r = q.loc[a["lead"]]; w = pm[pm.player == a["lead"]].assign(won=lambda d: (d.result == "W").astype(int)).groupby(["map", "mode"]).agg(n=("won", "size"), w=("won", "sum"), mar=("mar", "sum")).reset_index()
        w = w.assign(r=lambda d: (d.w + 1) / (d.n + 2)).sort_values(["r", "n", "mar"], ascending=False).iloc[0]          # (8–2 beats 1–0, and 1–0 beats 1–1)
        add("Best Map Win %", a, w, cap=lambda g: f"{int(g['w'])}–{int(g['n'] - g['w'])} on {g['map']} {MS.get(g['mode'], g['mode'])}, their best", foot=f"{int(r.w)}–{int(r.n - r.w)} in maps")
    hp = x.standings("HP")
    if not hp.empty and "hill" in hp:
        hp = hp[hp.n >= 5] if (hp.n >= 5).any() else hp
        a = top2(hp.hill, ui.mmss)
        add("Objective Player", a, best_game(pm, a["lead"], "hill_time", "HP") if a else None, cap=lambda g: f"{ui.mmss(g['hill_time'])} on {g['map']}, {where_(g)}", foot="Hill time per map")
    return mvp, out


def improved(order):
    """Most Improved: change in MAR per map from the previous title (10+ maps in both)."""
    if len(order) < 2:
        return None
    a, b = order[-2], order[-1]
    sa, sb = data.engine(a).standings(), data.engine(b).standings()
    both = sa[sa.n >= MIN].index.intersection(sb[sb.n >= MIN].index)
    if not len(both):
        return None
    r = top2((sb.mpm - sa.mpm).loc[both], lambda v: ui.sg(v, 2))
    pm = data.engine(b).pm
    g = best_game(pm, r["lead"], "mar")
    return {"name": "Most Improved", **r, "unit": "MAR / Map", "map": g["map"], "cap": f"{int(g['kills'])}–{int(g['deaths'])} on {g['map']}, Series {int(g['series_no'])}", "foot": f"vs {ts.get(a, {}).get('name', a)}"}


SHADE = "linear-gradient(90deg, rgba(8,14,26,.93), rgba(8,14,26,.68) 46%, rgba(8,14,26,.18))"
SHADE_NARROW = "linear-gradient(to top, rgba(8,14,26,.9), rgba(8,14,26,.72) 55%, rgba(8,14,26,.42))"          # (a phone's words run the width of the picture)


def photo(mp: str, big: bool = False) -> str:
    src = (ui.map_img(mp, "card") if big else "") or ui.map_img(mp, "thumb")
    return f"<img src='{src}' alt=''>" if src else ""


HEAD = lambda t, right="", top=44: (f"<div style='display:flex; justify-content:space-between; align-items:baseline; gap:6px 16px; flex-wrap:wrap; border-bottom:2px solid {ui.INK}; padding-bottom:8px; margin-top:{top}px'>"  # noqa: E731
                                    f"<div role='heading' class='cb-h2' style='margin:0; font-weight:300; font-size:32px; letter-spacing:-.5px; line-height:1.15'>{t}</div><span style='font-size:13px; color:{ui.MUTED}'>{right}</span></div>")
CSS = f"""<style>
.ra-ph {{ position:relative; display:block; overflow:hidden; background:{ui.TRACK}; }} .ra-ph img {{ display:block; width:100%; height:100%; object-fit:cover; }}
.ra-ph::after {{ content:''; position:absolute; inset:0; background:linear-gradient(to top, rgba(8,14,26,.88), rgba(8,14,26,.12) 62%); }}
/* the season's MVP, and how the race went */
.ra-mvp {{ display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:24px 32px; margin-top:18px; align-items:start; }}
.ra-hero {{ height:172px; }} .ra-hero::after {{ background:{SHADE}; }} .ra-hero > div {{ position:absolute; z-index:1; inset:0; padding:16px 20px; color:#F4F6F4; display:flex; flex-direction:column; justify-content:flex-end; }}
.ra-k {{ font-size:12px; font-weight:600; letter-spacing:1.4px; text-transform:uppercase; }} .ra-hero .w {{ font-size:50px; font-weight:250; line-height:1.05; letter-spacing:-1.5px; }}
.ra-hero .v {{ display:flex; flex-wrap:wrap; align-items:baseline; gap:2px 12px; font-size:18px; font-weight:500; margin-top:3px; }} .ra-hero .v span {{ font-size:14px; font-weight:400; }} .ra-hero .c {{ font-size:12.5px; line-height:1.35; margin-top:7px; }}
.ra-vs {{ display:grid; grid-template-columns:62px minmax(0,1fr) 62px; align-items:center; min-height:38px; border-bottom:1px solid {ui.RULE}; font-size:15.5px; font-variant-numeric:tabular-nums; }} .ra-vs span:nth-child(2) {{ text-align:center; font-size:13px; color:{ui.MUTED}; }} .ra-vs span:last-child {{ text-align:right; }} .ra-vs .win {{ font-weight:700; color:{ui.BLUE}; }}
.ra-gap {{ position:relative; height:150px; display:flex; gap:4px; margin-top:14px; }} .ra-gap .z {{ position:absolute; left:0; right:0; height:1px; background:{ui.STEEL}; }}
.ra-gap > div {{ position:relative; flex:1 1 0; min-width:0; height:100%; }} .ra-gap .b {{ position:absolute; left:0; right:0; }}
.ra-gn {{ display:flex; gap:4px; margin-top:6px; }} .ra-gn span {{ flex:1 1 0; min-width:0; text-align:center; font-size:11.5px; color:{ui.MUTED}; }}
/* the trophy case */
.ra-case {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(min(100%, 200px), 1fr)); gap:18px 14px; margin-top:18px; }}
.ra-t {{ background:{ui.GLASS}; border:1px solid {ui.RULE2}; min-width:0; display:flex; flex-direction:column; transition:border-color .2s; }} .ra-t:hover {{ border-color:{ui.INK}; }}
.ra-t .ra-ph {{ height:116px; flex:none; }} .ra-t .ra-ph img {{ transition:transform .4s; }} .ra-t:hover .ra-ph img {{ transform:scale(1.05); }} .ra-t .cap {{ position:absolute; z-index:1; left:12px; right:10px; bottom:8px; color:#F4F6F4; font-size:12px; line-height:1.3; }}
.ra-t .bd {{ padding:12px 13px 14px; min-width:0; }} .ra-t .nm {{ font-size:12.5px; font-weight:600; color:{ui.MUTED}; }} .ra-t .wv {{ display:flex; justify-content:space-between; align-items:baseline; gap:4px 8px; flex-wrap:wrap; margin-top:4px; }}
.ra-t .wv span:first-child {{ font-size:25px; font-weight:300; line-height:1.15; overflow-wrap:anywhere; }} .ra-t .wv span:last-child {{ font-size:17px; font-weight:600; color:{ui.BLUE}; white-space:nowrap; }}
.ra-t .br {{ height:6px; background:{ui.TRACK}; margin-top:5px; }} .ra-t .br i {{ display:block; height:100%; }} .ra-t .nx {{ font-size:12.5px; line-height:1.4; color:{ui.MUTED}; margin-top:8px; }}
.ra-soon {{ border:1px solid {ui.RULE}; display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center; font-size:15px; font-weight:600; color:{ui.MUTED}; padding:20px; line-height:1.5; }} .ra-soon span {{ font-weight:400; font-size:12.5px; }}
@media (max-width: 1000px) {{ .ra-mvp {{ grid-template-columns:minmax(0,1fr); }} }}
@media (max-width: 760px) {{
  .ra-hero {{ height:178px; }} .ra-hero::after {{ background:{SHADE_NARROW}; }} .ra-hero > div {{ padding:14px 16px; }} .ra-hero .w {{ font-size:46px; }}
  .ra-case {{ grid-template-columns:minmax(0,1fr); gap:10px; }} .ra-t {{ flex-direction:row; }} .ra-t .ra-ph {{ width:122px; height:auto; min-height:142px; }} .ra-t .bd {{ flex:1; }} .ra-t .cap {{ font-size:11.5px; left:9px; right:7px; }}
}}
</style>"""

if tab == "awards":
    order = [t for t in sorted(ts, key=lambda t: ts[t].get("order", 0)) if not data.engine(t).empty]
    shown = order[::-1] if tid is None else [tid]
    out = CSS
    for k, t in enumerate(shown):
        x = data.engine(t); cfg = ts.get(t, {})
        days = (x.series.date.max() - x.series.date.min()).days if len(x.series) else 0
        early = days < 20 or len(x.maps) < 15
        mvp, aw = awards_for(t)
        m = improved(order[: order.index(t) + 1]) if t == order[-1] and t in order else None
        if m:
            aw.append(m)
        if len(shown) > 1:
            out += HEAD(f"{cfg.get('name', t)} · {cfg.get('year', '')}", f"{len(x.series)} series · {len(x.maps)} maps", 34 if not k else 64)
        if early:
            out += (f"<div style='margin-top:20px; padding:13px 16px; border:1px solid {ui.RULE2}'><b style='font-size:14px; font-weight:600'>Early Season</b>"
                    + ui.note(f"Only {len(x.maps)} maps in, so awards and records can still change a lot.", 3, 13) + "</div>")
        if mvp:
            a, c = mvp["lead"], mvp["ru"].split(", ")[0].split(" & ")[0]
            ahead = f"{mvp['best'] - x.standings().mar[c]:.2f} ahead of {c}" if c else ""
            hero = (f"<div class='ra-ph ra-hero cb-rise'>{photo(mvp['map'], True)}<div><span class='ra-k'>Season MVP{' So Far' if early else ''}</span><span class='w' data-sc>{mvp['who']}</span>"
                    f"<span class='v'>{mvp['v']} MAR<span>{ahead}</span></span><span class='c'>Best Game: {mvp['cap']}</span></div></div>")
            race = ""
            if c:
                by = x.standings_by_series()
                gap = [(int(s_["series_no"]), s_["date"], (tb.mar.get(a, 0) if len(tb) else 0) - (tb.mar.get(c, 0) if len(tb) else 0)) for s_, tb in by]
                hi, lo = max([g for *_, g in gap] + [0]), min([g for *_, g in gap] + [0]); span = (hi - lo) or 1; z = hi / span * 100
                bars = "".join(f"<div class='cb-tap' tabindex='0'><i class='b {'cb-gy' if g >= 0 else 'cb-gyd'}' style='top:{z - max(g, 0) / span * 100:.1f}%; height:{max(abs(g) / span * 100, 1.2):.1f}%; background:{ui.BLUE if g >= 0 else ui.STEEL}'></i>"
                               + ui.tip(f"After Series {n_}", "Level" if abs(g) < .005 else f"{a if g > 0 else c} ahead by {abs(g):.2f}", align="l" if i < len(gap) / 3 else "r" if i > len(gap) * 2 / 3 else "", below=True) + "</div>" for i, (n_, d_, g) in enumerate(gap))
                last = next((n_ for i, (n_, _, g) in enumerate(gap) if all(h > 0 for *_, h in gap[i:])), None)
                said = f"In front since <b style='font-weight:600'>Series {last}</b>" if last and last != gap[0][0] else "In front from the start" if last else ""
                S1 = x.standings(); mvn = pd.Series([v[0] for v in x.series_mvps().values()]).value_counts()
                vs = "".join(f"<div class='ra-vs'><span class='{'win' if u > w else ''}'>{f(u)}</span><span>{lab}</span><span class='{'win' if w > u else ''}'>{f(w)}</span></div>" for lab, u, w, f in (
                    ("Series MVPs", int(mvn.get(a, 0)), int(mvn.get(c, 0)), str), ("K/D", S1.kd[a], S1.kd[c], lambda v: f"{v:.2f}"), ("Maps Won", int(S1.w[a]), int(S1.w[c]), str), ("Kills per Map", S1.kpm[a], S1.kpm[c], lambda v: f"{v:.1f}")))
                hero += f"<div style='margin-top:14px'><div class='ra-vs' data-sc style='font-weight:600; min-height:30px'><span>{a}</span><span></span><span>{c}</span></div>{vs}</div>"
                race = (f"<div><div style='display:flex; justify-content:space-between; align-items:baseline; gap:4px 12px; flex-wrap:wrap'><b style='font-size:16px; font-weight:600'>How the Race Went</b><span style='font-size:13px; color:{ui.MUTED}'>{said}</span></div>"
                        + ui.note("The MAR lead after every series.", 4, 13)
                        + f"<div class='ra-gap'><i class='z' style='top:{z:.1f}%'></i>{bars}</div><div class='ra-gn'>" + "".join(f"<span>{n_}</span>" for n_, *_ in gap) + "</div>"
                        + ui.legend([(ui.swatch(ui.BLUE, 12, 12), f"{a} Ahead")] + ([(ui.swatch(ui.STEEL, 12, 12), f"{c} Ahead")] if lo < 0 else [])) + "</div>")
            out += f"<div class='ra-mvp'><div>{hero}</div>{race}</div>"
        cards = ""
        for i, w in enumerate(aw):
            nx = " · ".join(q for q in (w["unit"] if w["unit"] not in ("", "MAR") else "", w["foot"], f"Next: {w['ru']} {w['rv']}" if w["ru"] else "") if q)
            cards += (f"<div class='ra-t cb-rise' style='animation-delay:{.04 * i:.2f}s'><span class='ra-ph'>{photo(w['map'])}<span class='cap'>{w['cap']}</span></span><div class='bd'><div class='nm'>{w['name']}</div>"
                      f"<div class='wv'><span data-sc>{w['who']}</span><span>{w['v']}{' MAR' if w['unit'] == 'MAR' else ''}</span></div>"
                      f"<div class='br'><i class='cb-gx' style='width:100%; background:{ui.BLUE}'></i></div><div class='br'><i class='cb-gx' style='width:{max(2, 100 * w['share']):.1f}%; background:{ui.STEEL}'></i></div><div class='nx'>{nx}</div></div></div>")
        if len(order) < 2 or t == order[0]:
            cards += "<div class='ra-soon'>Most Improved<span>Starts with a second season</span></div>" if t == order[-1] else ""
        out += (HEAD(f"The Trophy Case{', So Far' if early else ''}", f"{len(x.series)} series · {len(x.maps)} maps") + f"<div class='ra-case'>{cards}</div>"
                + ui.note(f"Minimum {MIN} maps, 5 for a mode's award.", 14, 12))
    ui.html(out)
    page.stop()

# ------------------------------------------------------------------ fun facts
@st.cache_data(show_spinner=False, max_entries=8)
def fun_facts(t, v):
    from cbl.stats import funfacts
    d = data.load_docs()
    ser = [x for x in d["series"] if t is None or x["title"] == t]
    name = (lambda sid: f"Series {next(x['series_no'] for x in ser if x['_id'] == sid)}") if t else \
        (lambda sid: next(f"{short(x['title'])} Series {x['series_no']}" for x in ser if x["_id"] == sid))
    return funfacts.facts(d["player_matches"], d["matches"], ser, name)


if tab == "fun":
    hero, rest = fun_facts(tid, data.version())
    if hero is None:
        ui.splash("No Fun Facts yet", "They turn up once a few series are in.", "Fun fact: this is Oreo")
        page.stop()
    hl, roasts = [], 0
    for f in rest:
        if len(hl) == 9:
            break
        if f["tone"] == "roast":
            if roasts:
                continue
            roasts += 1
        hl.append(f)
    groups = {"Highlights": hl, **{g: [f for f in rest if f["group"] == g] for g in ["Players", "Head to Head", "Maps & Modes", "Streaks & Form", "Oddities"]}}
    groups = {k: v for k, v in groups.items() if v}
    pnames = sorted(set(e.pm.player), key=len, reverse=True)

    def who(t):   # player names stand out in the context line
        return re.sub(r"\b(" + "|".join(map(re.escape, pnames)) + r")\b", f"<b style='color:{ui.INK}; font-weight:600'>\\1</b>", E(t)) if pnames else E(t)
    tag = lambda f: (f"<span style='font-size:10px; font-weight:700; letter-spacing:.8px; text-transform:uppercase; color:{ui.on(ui.BLUE)}; "  # noqa: E731
                     f"background:{ui.BLUE}; padding:2px 6px; flex:none'>New</span>" if f["new"] else "")
    big = lambda t, size: f"<div style='font-size:{size}px; font-weight:300; line-height:1.2; letter-spacing:-.2px; text-wrap:balance'>{E(t)}</div>"  # noqa: E731
    line = lambda f, fs: f"<p style='margin:8px 0 0; font-size:{fs}px; color:{ui.MUTED}; line-height:1.5; text-wrap:pretty'>{who(f['line'])}</p>"  # noqa: E731
    drawn = lambda f, small=False: live.shape(f["big"], small) or (live.shape(f["line"], small) if "→" in f["line"] else "")  # noqa: E731
    mnames = sorted(set(e.pm["map"]), key=len, reverse=True)
    # the deck: the season's best ones, big, one at a time; then the guessing game; then all of them
    slides = [{"title": ("Fact of the Season · " if f is hero else "") + f["title"], "big": f["big"], "line": who(f["line"]), "new": f["new"], "vis": drawn(f),
               "map": next((m for m in mnames if m in f"{f['title']} {f['big']} {f['line']}"), "")} for f in [hero] + hl]
    ui.html("<div style='height:16px'></div>" + live.deck([{**q, "img": (ui.map_img(q["map"], "card") or ui.map_img(q["map"], "thumb")) if q["map"] else ""} for q in slides]))
    quiz = [{"t": f["title"], "b": f["big"], "l": f["line"], "a": f["who"]} for f in [hero] + rest if f["who"] in pnames and re.search(r"\b" + re.escape(f["who"]) + r"\b", f"{f['title']} {f['big']} {f['line']}")
            and sum(bool(re.search(r"\b" + re.escape(p) + r"\b", f"{f['title']} {f['big']} {f['line']}")) for p in pnames) == 1]
    seen = {q["big"] for q in slides}                          # (not the ones the deck has just given away, when there are others)
    quiz = [q for q in quiz if q["b"] not in seen] if sum(q["b"] not in seen for q in quiz) >= 5 else quiz
    if len(quiz) >= 4 and len(pnames) >= 3:
        ui.html(HEAD("Who Is It?", f"{len(quiz)} facts with the name taken out") + live.guess(quiz, sorted(pnames), key=f"guess-{tid or 'all'}"))
    ui.html(HEAD("Every Fact", f"Through Series {max(e.series.series_no)}" if tid and len(e.series) else "Through the latest series"))
    g = ui.tabs("ff_tab", [k for k in groups if k != "Highlights"] or list(groups), {})
    cards = "".join(f"<div class='cb-fig cb-rise' style='border-top:2px solid {ui.INK}; padding:16px 0 20px; min-width:0; animation-delay:{.04 * min(i, 10):.2f}s'>"
                    f"<div style='display:flex; justify-content:space-between; align-items:center; gap:8px; min-height:18px'>"
                    f"<span class='cb-lab' style='font-size:11px; font-weight:600; letter-spacing:1.6px; text-transform:uppercase; color:{ui.MUTED}'>{E(f['title'])}</span>{tag(f)}</div>"
                    f"<div style='margin-top:10px'>{big(f['big'], 22)}</div>{drawn(f, True)}{line(f, 13)}</div>" for i, f in enumerate(groups[g]))
    ui.html(live.SHAPE_CSS + f"<div class='cb-ff' style='display:grid; grid-template-columns:repeat(auto-fill, minmax(min(100%, 250px), 1fr)); gap:4px 28px; margin-top:6px'>{cards}</div>"
            + ui.note("<b style='font-weight:600'>New</b>: changed in the last series.", 14, 12)
            + "<style>@media (max-width:640px){.cb-ff{grid-template-columns:minmax(0,1fr) !important; row-gap:0 !important}}</style>")
    page.stop()

# ------------------------------------------------------------------ records
pm, S, M = e.pm, e.series, e.maps


def where(r):
    return f"{MS.get(r['mode'], r['mode'])} {r['map']} · {short(r['title']) + ' ' if tid is None else ''}Series {int(r['series_no'])}"


pm = pm.copy(); pm["kd"] = pm.kills / pm.deaths.clip(lower=1)
WHOLE = lambda v: f"{int(round(v)):,}"  # noqa: E731


def rec(col, label, fmt=WHOLE, d=None, how=where, note=lambda r: ""):
    """One record: who holds it, the five best, and every player's own best. how(row): where it was; note(row): what goes before that."""
    d = (pm if d is None else d).dropna(subset=[col])
    if d.empty:
        return None
    d = d.sort_values([col] + (["seq"] if "seq" in d else []), ascending=[False] + ([True] if "seq" in d else []), kind="stable")
    r = d.iloc[0]; ties = d[(d[col] - r[col]).abs() < 1e-9]
    own = d.groupby("player")[col].max().sort_values(ascending=False)
    return {"label": label, "v": fmt(r[col]), "who": join(sorted(ties.player.unique())), "names": set(ties.player), "ties": len(ties), "fmt": fmt, "raw": float(r[col]), "map": r["map"] if "map" in d else "", "sid": r["series_id"],
            "where": (f"done {len(ties)} times, first by {r['player']}: " if len(ties) > 1 else "") + note(r) + how(r), "ser": f"{short(r['title']) + ' ' if tid is None else ''}Series\u00a0{int(r['series_no'])}",
            "own": [(p, float(v)) for p, v in own.items()], "five": [(q["player"], float(q[col]), note(q) + how(q)) for _, q in d.head(5).iterrows()]}


g1 = [rec("kills", "Most Kills"), rec("highest_streak", "Longest Streak"), rec("damage", "Most Damage"),
      rec("kd", "Best K/D (10+ Kills)", lambda v: f"{v:.2f}", pm[pm.kills >= 10], note=lambda r: f"{int(r['kills'])}–{int(r['deaths'])} · "),
      rec("mar", "Highest MAR", lambda v: ui.sg(v, 2)), rec("hill_time", "Most Hill Time", ui.mmss),
      rec("first_bloods", "Most First Bloods"), rec("overloads", "Most Overloads"), rec("carrier_kills", "Most Carrier Kills")]
sg_ = pm.groupby(["series_id", "player"]).agg(k=("kills", "sum"), d=("deaths", "sum"), dmg=("damage", "sum"), mar=("mar", "sum"),
                                              n=("mar", "size"), title=("title", "first"), series_no=("series_no", "first")).reset_index()
sg_["kd"] = sg_.k / sg_.d.clip(lower=1)
in_ser = lambda r: f"{short(r['title']) + ' ' if tid is None else ''}Series {int(r['series_no'])} · {int(r['n'])} maps"  # noqa: E731
g2 = [rec("k", "Most Kills", d=sg_, how=in_ser), rec("dmg", "Most Damage", d=sg_, how=in_ser), rec("mar", "Highest MAR", lambda v: ui.sg(v, 2), sg_, in_ser),
      rec("kd", "Best K/D (3+ Maps)", lambda v: f"{v:.2f}", sg_[sg_.n >= 3], in_ser, lambda r: f"{int(r['k'])}–{int(r['d'])} · ")]
g1, g2 = [r for r in g1 if r], [r for r in g2 if r]

sw = S[((S.wins_a == 0) | (S.wins_b == 0)) & (S.maps_played > 0)]
g3 = []
if len(sw):
    g3.append(("Sweep" if len(sw) == 1 else "Sweeps", str(len(sw)), "Series " + ", ".join(str(int(n)) for n in sw.series_no) if tid else f"{len(sw)} Series",
               short(tid) if tid else "every title"))
lg = S.loc[S.maps_played.idxmax()]
g3.append(("Longest series", f"{int(lg.maps_played)} maps", f"Series {int(lg.series_no)}", f"{max(lg.wins_a, lg.wins_b)}-{min(lg.wins_a, lg.wins_b)} · {short(lg.title)}"))
for mo, nm in (("HP", "Hardpoint"), ("OVL", "Overload"), ("HJ", "Hijack")):
    mm = M[M["mode"] == mo].copy()
    if mm.empty:
        continue
    mm["gap"] = (mm.score_a - mm.score_b).abs()
    c = mm.loc[mm.gap.idxmin()]; b = mm.loc[mm.gap.idxmax()]
    sc = lambda r: f"{max(r.score_a, r.score_b)}-{min(r.score_a, r.score_b)}"  # noqa: E731
    sno = S.set_index("_id").series_no
    g3.append((f"Closest {nm}", sc(c), f"Series {int(sno[c.series_id])}", f"{c['map']} · {short(c.title)}"))
    g3.append((f"Biggest {nm} blowout", sc(b), f"Series {int(sno[b.series_id])}", f"{b['map']} · {short(b.title)}"))


def car(col, label, fmt, d=None, note=lambda p, x: f"{len(x[x.player == p])} maps"):
    d = pm if d is None else d
    d = d.dropna(subset=[col])
    if d.empty:
        return None
    t = d.groupby("player")[col].sum(); best = t.max(); lead = t[(t - best).abs() < 1e-9].index
    return (label, fmt(best), join(sorted(lead)), "tied" if len(lead) > 1 else note(lead[0], d))


n = pm.groupby("player").size()
mp_lead = n[n == n.max()].index
g4 = [car("kills", "Kills", lambda v: f"{int(v):,}"), car("damage", "Damage", ui.n0),
      ("Maps played", str(int(n.max())), join(sorted(mp_lead)), "tied" if len(mp_lead) > 1 else ""),
      car("hill_time", "Time on the hill", lambda v: f"{int(v // 60)}:{int(v % 60):02d}", pm[pm["mode"] == "HP"], lambda p, x: f"{len(x[x.player == p])} Hardpoint maps"),
      car("first_bloods", "First Bloods", lambda v: str(int(v)), pm[pm["mode"] == "SND"], lambda p, x: f"{len(x[x.player == p])} SnD maps"),
      car("overloads", "Overloads", lambda v: str(int(v)), pm[pm["mode"] == "OVL"], lambda p, x: f"{len(x[x.player == p])} Overload maps"),
      car("hj_plants", "Hijack plants", lambda v: str(int(v)), pm[pm["mode"] == "HJ"], lambda p, x: f"{len(x[x.player == p])} Hijack maps")]

ui.html(CSS + f"""<style>
.ra-call {{ display:grid; grid-template-columns:repeat(2, minmax(0,1fr)); gap:16px; margin-top:22px; }} .ra-c {{ height:160px; }} .ra-c::after {{ background:{SHADE}; }} @media (max-width: 760px) {{ .ra-c::after {{ background:{SHADE_NARROW}; }} }}
.ra-c > div {{ position:absolute; z-index:1; inset:0; padding:16px 20px; color:#F4F6F4; display:flex; flex-direction:column; justify-content:flex-end; gap:4px; }} .ra-c .t {{ font-size:24px; font-weight:300; line-height:1.2; text-wrap:balance; }} .ra-c .s {{ font-size:14px; line-height:1.4; }}
.ra-r {{ border-bottom:1px solid {ui.RULE}; }} .ra-r summary {{ list-style:none; cursor:pointer; display:grid; grid-template-columns:minmax(0,230px) 118px minmax(0,1fr) 14px; gap:20px; align-items:center; padding:14px 2px 12px 0; }} .ra-r summary::-webkit-details-marker {{ display:none; }}
.ra-r summary:focus-visible {{ outline:2px solid {ui.INK}; outline-offset:-2px; }} .ra-r .a {{ display:flex; flex-direction:column; gap:2px; min-width:0; font-size:13px; line-height:1.35; color:{ui.MUTED}; }} .ra-r .a b {{ font-size:17px; font-weight:600; color:{ui.INK}; }}
.ra-r .v {{ font-size:36px; font-weight:300; line-height:1; color:{ui.BLUE}; font-variant-numeric:tabular-nums; }} .ra-r .ch {{ width:9px; height:9px; border-right:2px solid {ui.MUTED}; border-bottom:2px solid {ui.MUTED}; transform:rotate(45deg); transition:transform .2s; }} .ra-r[open] .ch {{ transform:rotate(-135deg); }}
/* every player's own best, a bar each */
.ra-o {{ display:flex; gap:6px; align-items:flex-end; height:86px; }} .ra-o > span {{ flex:1 1 0; min-width:0; max-width:64px; height:100%; display:flex; flex-direction:column; justify-content:flex-end; text-align:center; font-size:11px; line-height:1.3; color:{ui.MUTED}; }}
.ra-o i {{ display:block; background:{ui.STEEL}; }} .ra-o .n {{ font-size:11px; padding-top:4px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }} .ra-o .x {{ font-variant-numeric:tabular-nums; padding-bottom:2px; white-space:nowrap; }} .ra-o .top i {{ background:{ui.BLUE}; }} .ra-o .top {{ color:{ui.INK}; font-weight:600; }}
.ra-m {{ display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1.6fr); gap:26px; padding:4px 0 22px; align-items:start; }} .ra-m.no {{ grid-template-columns:minmax(0,1fr); }} .ra-m .ra-ph {{ height:216px; }} .ra-m .ra-ph > span {{ position:absolute; z-index:1; left:14px; right:12px; bottom:11px; color:#F4F6F4; display:flex; justify-content:space-between; align-items:baseline; gap:8px; font-size:14px; }} .ra-m .ra-ph b {{ font-size:18px; font-weight:600; }}
.ra-f {{ display:grid; grid-template-columns:64px minmax(0,1fr) 62px minmax(0,190px); gap:14px; align-items:center; min-height:34px; font-size:15px; }} .ra-f .w {{ font-size:13px; line-height:1.3; color:{ui.MUTED}; }} .ra-f .bar {{ height:9px; background:{ui.TRACK}; }} .ra-f .bar i {{ display:block; height:100%; background:{ui.STEEL}; }} .ra-f:first-of-type .bar i {{ background:{ui.BLUE}; }} .ra-f .n {{ text-align:right; font-variant-numeric:tabular-nums; }} .ra-f:first-of-type {{ font-weight:600; }}
.ra-go {{ display:inline-block; margin-top:14px; padding:9px 14px; font-size:14px; color:{ui.INK} !important; text-decoration:none !important; border:1px solid {ui.RULE2}; }} .ra-go:hover {{ border-color:{ui.INK}; }}
.ra-two {{ display:grid; grid-template-columns:repeat(2, minmax(0,1fr)); gap:0 44px; }} .ra-l {{ display:grid; grid-template-columns:minmax(0,1fr) auto; gap:0 14px; align-items:baseline; padding:11px 0; border-bottom:1px solid {ui.RULE}; font-size:14px; }} .ra-l > span:first-child {{ color:{ui.MUTED}; }} .ra-l .v {{ font-size:24px; font-weight:300; color:{ui.BLUE}; font-variant-numeric:tabular-nums; }} .ra-l .w {{ grid-column:1 / -1; line-height:1.4; }} .ra-l .w span {{ color:{ui.MUTED}; font-size:13px; }}
@media (max-width: 1150px) {{ .ra-r summary {{ grid-template-columns:minmax(0,1fr) auto 12px; gap:10px 12px; }} .ra-r .o {{ grid-column:1 / -1; order:4; }} .ra-c .t {{ font-size:21px; }} }}
@media (max-width: 760px) {{
  .ra-call, .ra-two, .ra-m {{ grid-template-columns:minmax(0,1fr); gap:10px; }} .ra-two {{ gap:0; }} .ra-c {{ height:150px; }} .ra-c > div {{ padding:14px 16px; }} .ra-c .t {{ font-size:22px; }}
  .ra-r .v {{ font-size:32px; }} .ra-o {{ gap:4px; }} .ra-m .ra-ph {{ height:160px; }}
  .ra-f {{ grid-template-columns:54px minmax(0,1fr) 58px; gap:3px 10px; padding:6px 0; }} .ra-f .w {{ grid-column:1 / -1; }}
}}
</style>""")
# the two single-map records worth a second look: the one somebody else nearly took, and the one furthest ahead of everyone else
def chase(r):
    """The best anyone else has done at a record: (value, who), or None."""
    o = [(p, v) for p, v in r["own"] if p not in r["names"]]; best = max((v for _, v in o), default=None)
    return (best, join(sorted(p for p, v in o if abs(v - best) < 1e-9))) if best is not None and best > 0 else None


fresh = [r | {"c": chase(r)} for r in g1 if r["ties"] == 1 and r["raw"] > 0 and chase(r)]
if len(fresh) >= 2:
    gap = lambda r: (r["raw"] - r["c"][0]) / r["raw"]  # noqa: E731
    near, far = min(fresh, key=gap), max(fresh, key=gap)
    lc = lambda r: r["label"].replace(" (10+ Kills)", "")  # noqa: E731
    def callout(k, r, said):
        return (f"<div class='ra-ph ra-c cb-rise'>{photo(r['map'], True)}<div><span class='ra-k'>{k}</span><span class='t'>{lc(r)} in One Map: <span data-sc>{r['who']}</span>, {r['v']}</span><span class='s'>{said}</span></div></div>")
    ui.html("<div class='ra-call'>" + callout("Nearly Beaten", near, f"{near['c'][1]} got the closest: {near['fmt'](near['c'][0])}.")
            + callout("Biggest Lead", far, f"{(far['raw'] / far['c'][0] - 1) * 100:.0f}% ahead of the next best: {far['fmt'](far['c'][0])}, by {far['c'][1]}.") + "</div>")


def row(r, first=False) -> str:
    top = max(v for _, v in r["own"]) or 1
    own = "".join(f"<span class='{'top' if p in r['names'] else ''}' data-sc><span class='x'>{r['fmt'](v)}</span><i class='cb-gy' style='height:{max(3, 48 * max(v, 0) / top):.0f}px'></i><span class='n'>{p}</span></span>" for p, v in r["own"])
    five = "".join(f"<div class='ra-f'><span data-sc>{p}</span><span class='bar'><i style='width:{max(2, 100 * max(v, 0) / (r['raw'] or 1)):.0f}%'></i></span><span class='n'>{r['fmt'](v)}</span><span class='w'>{w}</span></div>" for p, v, w in r["five"])
    pic = f"<div class='ra-ph'>{photo(r['map'], True)}<span><b>{r['map']}</b>{r['ser']}</span></div>" if r["map"] else ""
    return (f"<details class='ra-r'{' open' if first else ''}><summary><span class='a'>{r['label']}<b data-sc>{r['who']}</b><span>{r['where']}</span></span><span class='v'>{r['v']}</span><span class='o'><span class='ra-o'>{own}</span></span><span class='ch'></span></summary>"
            f"<div class='ra-m{'' if pic else ' no'}'>{pic}<div style='min-width:0'>{ui.label('The Five Best')}<div style='height:6px'></div>{five}<a class='ra-go' href='Series_Log?series={r['sid']}' target='_self'>Open {r['ser']} in the Series Log →</a></div></div></details>")


suffix = "" if tid is None else f" · {ts.get(tid, {}).get('name', tid)}"
for title, sub, rows in (("Single-Map Records", "Best performance in one map" + suffix, g1), ("Series Records", "One player, one series" + suffix, g2)):
    ui.html(HEAD(title, sub) + (ui.note("Bars: each player's own best.", 10, 13) if rows is g1 else "") + "".join(row(r, rows is g1 and not i) for i, r in enumerate(rows)))
lists = ""
for title, rows in (("Team Records", g3), ("Career Leaders" if tid is None else "Season Leaders", g4)):
    lists += f"<div>{HEAD(title)}" + "".join(f"<div class='ra-l'><span>{r[0]}</span><span class='v'>{r[1]}</span><span class='w'><b data-sc style='font-weight:600'>{r[2]}</b> <span>{r[3]}</span></span></div>" for r in rows if r) + "</div>"
ui.html(f"<div class='ra-two'>{lists}</div>")
