"""CB League: Home (all-time league overview). The app opens here; Home.py only sets up the sidebar."""
import json
from html import escape

import pandas as pd
import streamlit as st

from cbl import data, home
from cbl.ui import callout_map as CM, page, styles as ui

page.start("Home")
e = data.engine(None)
ts = data.titles()

FILM = not e.empty and home.has_film()
# the live figures' colours (cbl/ui/home.js reads them off anything with the class cbh)
PAL = escape(json.dumps({**{k: ui.pal()[k] for k in ("ink", "blue", "steel", "slate", "muted", "rust", "rule2", "track")}, "dark": ui.is_dark(),
                         "map": {k: getattr(CM.M, k) for k in ("floor", "inner", "line", "solid", "wall", "edge", "a", "b")}}, separators=(",", ":")), quote=True)
ui.html(f"""<style>
.cbh-f {{ position:relative; }} .cbh-f canvas {{ position:absolute; inset:0; width:100%; height:100%; display:block; }}
.cbh-top {{ display:grid; grid-template-columns:minmax(0,1fr) minmax(0,478px); align-items:center; column-gap:20px; padding:40px 0 44px; }}
.cbh-top .cb-h1 {{ font-size:78px !important; letter-spacing:-2px !important; margin:6px 0 0 -4px !important; white-space:nowrap; }}
.cbh-top .cbh-f {{ height:284px; }} .cbh-cap {{ position:absolute; right:0; bottom:-22px; font-size:12.5px; color:{ui.MUTED}; white-space:nowrap; }} .cbh-cap:empty {{ display:none; }}
.cbh-lead {{ grid-template-columns:repeat(4, minmax(0,1fr)); }}
.cbh-go {{ display:grid; grid-template-columns:repeat(4, minmax(0,1fr)); gap:14px; margin-top:18px; }}
.cbh-go a {{ display:block; border:1px solid {ui.RULE2}; background:{ui.GLASS}; color:{ui.INK} !important; text-decoration:none !important; transition:border-color .2s; }}
.cbh-go a:hover {{ border-color:{ui.INK}; }} .cbh-go a:focus-visible {{ outline:2px solid {ui.INK}; outline-offset:2px; }}
.cbh-go .pc {{ display:block; padding:13px 13px 12px; border-bottom:1px solid {ui.RULE}; }} .cbh-go .cbh-f {{ display:block; height:142px; }}
.cbh-go .nm {{ display:flex; align-items:center; justify-content:space-between; gap:8px; padding:11px 13px 12px; font-size:14.5px; line-height:1.3; font-weight:600; }}
.cbh-go .nm svg {{ flex:none; width:12px; height:12px; opacity:.7; transition:transform .25s; }} .cbh-go a:hover .nm svg {{ transform:translateX(3px); opacity:1; }}
.cbh-r3 {{ display:grid; grid-template-columns:repeat(3, minmax(0,1fr)); gap:0 24px; border-top:2px solid {ui.INK}; margin-top:12px; }}
.cbh-r3 > div {{ padding:20px 0 6px; }} .cbh-r3 .v {{ font-weight:300; font-size:34px; line-height:1.05; }} .cbh-r3 .l {{ margin-top:6px; font-size:13px; color:{ui.MUTED}; }} .cbh-r3 b {{ display:block; margin-top:8px; font-size:15px; font-weight:600; }} .cbh-r3 i {{ display:block; margin-top:2px; font-style:normal; font-size:13px; color:{ui.MUTED}; }}
.cbh-now {{ display:flex; justify-content:space-between; align-items:baseline; gap:4px 20px; margin-top:16px; font-size:14px; min-height:20px; }} .cbh-now b {{ font-weight:600; }} .cbh-ser {{ color:{ui.MUTED}; font-variant-numeric:tabular-nums; }}
.cbh-ser.hot {{ color:{ui.RUST}; }} .cbh-ser.hot::before {{ content:""; display:inline-block; width:9px; height:9px; margin-right:8px; background:{ui.RUST}; }}
.cbh-seas .cbh-f {{ height:216px; margin-top:16px; }} .cbh-cards {{ display:grid; gap:0 48px; margin-top:10px; }}
.cbh-cards > div {{ display:flex; justify-content:space-between; gap:4px 16px; border-top:1px solid {ui.RULE}; padding:12px 0 0; font-size:15px; }} .cbh-cards b {{ font-weight:600; }} .cbh-cards i {{ font-style:normal; font-size:13px; color:{ui.MUTED}; }} .cbh-cards u {{ text-decoration:none; }} .cbh-cards .nb {{ white-space:nowrap; }}
.cbh-cards.many > div {{ flex-direction:column; justify-content:flex-start; }} .cbh-cards.many u {{ display:none; }} .cbh-cards.many .nb {{ display:block; }}
.st-key-cbh_data {{ position:absolute; width:1px; height:1px; overflow:hidden; }}
@media (max-width:1150px) {{ .cbh-top {{ grid-template-columns:minmax(0,1fr) minmax(0,1.3fr); }} .cbh-top .cb-h1 {{ font-size:58px !important; }} .cbh-top .cbh-f {{ height:240px; }} .cbh-cards > div {{ flex-direction:column; }} }}
@media (max-width:1040px) {{ .cbh-go {{ grid-template-columns:repeat(2, minmax(0,1fr)); }} }}
@media (max-width:900px) {{ .cbh-lead {{ grid-template-columns:repeat(2, minmax(0,1fr)); }} .cbh-top .cb-h1 {{ font-size:48px !important; letter-spacing:-1.2px !important; }} }}
@media (max-width:640px) {{ .cbh-top {{ display:block; padding:4px 0 42px; }} .cbh-top .cb-h1 {{ font-size:54px !important; letter-spacing:-1.2px !important; margin-left:-2px !important; }} .cbh-top .cbh-f {{ height:216px; margin-top:26px; }}
  .cbh-go {{ grid-template-columns:repeat(2, minmax(0,1fr)); gap:12px; }} .cbh-go .pc {{ padding:12px 11px 10px; }} .cbh-go .cbh-f {{ height:128px; }} .cbh-go .nm {{ padding:10px 11px 11px; font-size:13.5px; }}
  .cbh-r3 {{ grid-template-columns:minmax(0,1fr); }} .cbh-r3 > div {{ position:relative; padding:14px 0; border-bottom:1px solid {ui.RULE}; }} .cbh-r3 .v {{ position:absolute; right:0; top:50%; transform:translateY(-50%); font-size:30px; }} .cbh-r3 .l {{ margin:0; }} .cbh-r3 b {{ margin-top:4px; }}
  .cbh-seas .cbh-f {{ height:206px; }} .cbh-cards {{ gap:0 16px; }} .cbh-cards > div {{ display:block; font-size:14px; }} .cbh-cards > div > span {{ display:block; }} .cbh-cards u {{ display:none; }} .cbh-cards .nb {{ display:block; }} }}
</style>"""
        + (f"<div class='cbh cbh-top' data-c='{PAL}'><div>{ui.eyebrow('All time · every title')}{ui.h1('CB League')}</div>"
           "<div class='cbh-f' data-cbh='routes' role='img' aria-label='Every route the players ran on a map, drawn as light'><span class='cbh-cap'>&nbsp;</span></div></div>" if FILM else
           f"<div class='cbh' data-c='{PAL}'>{ui.eyebrow('All time · every title')}{ui.h1('CB League')}</div>"))

if e.empty:
    ui.splash("No games yet", "Stats appear after the first series is entered in the Scorekeeper.", "Lobby's open")
    page.stop()

pm, s, m = e.pm, e.series, e.maps
MIN = 10
sweeps = int(((s.wins_a == 0) | (s.wins_b == 0)).sum())
st_ = e.standings()
q = st_[st_.n >= MIN]
mvps = pd.Series([v[0] for v in e.series_mvps().values()]).value_counts()
top_mvp = mvps[mvps == mvps.max()].index.tolist()

# latest results, scrolling past under the title
rec_ = s.sort_values(["date", "series_no"], ascending=False).head(6)


def _tick(r):
    a, b = ", ".join(r.team_a), ", ".join(r.team_b)
    wa, wb = int(r.wins_a), int(r.wins_b)
    return (f"<span style='display:inline-flex; align-items:baseline; gap:10px; padding:0 22px; white-space:nowrap; font-size:13px; border-right:1px solid {ui.RULE}'>"
            f"<span style='color:{ui.MUTED}'>S{int(r.series_no)} · {r.date.strftime('%b')} {r.date.day}</span>"
            f"<span style='color:{ui.INK if wa > wb else ui.MUTED}; font-weight:{600 if wa > wb else 400}'>{a}</span>"
            f"<span style='display:inline-block; padding:1px 7px; background:{ui.mix(ui.BG, ui.BLUE, .18)}; color:{ui.BLUE}; font-weight:600'>{wa}–{wb}</span>"
            f"<span style='color:{ui.INK if wb > wa else ui.MUTED}; font-weight:{600 if wb > wa else 400}'>{b}</span></span>")


row_ = "".join(_tick(r) for r in rec_.itertuples())
ui.html(f"<div role='marquee' aria-label='Latest results' style='margin-top:{0 if FILM else 32}px; border-top:2px solid {ui.INK}; border-bottom:1px solid {ui.RULE}; "
        f"height:40px; overflow:hidden; display:flex; align-items:center'><span class='cb-lab' style='flex:none; padding-right:14px; font-size:12px; font-weight:600; "
        f"letter-spacing:1.6px; text-transform:uppercase; color:{ui.MUTED}'>Latest</span>"
        f"<div style='overflow:hidden; flex:1; -webkit-mask-image:linear-gradient(90deg, transparent, #000 24px, #000 calc(100% - 24px), transparent)'>"
        f"<div class='cb-strip'>{row_}{row_}</div></div></div>")
ui.html(ui.label("League at a glance", margin_top=40) + ui.kpis([
    (str(s.title.nunique()), "Titles tracked"), (str(len(s)), "Series played"), (str(len(m)), "Maps played"),
    (str(pm.player.nunique()), "Players"), (f"{int(pm.kills.sum()):,}", "Kills"),
    (f"{pm.damage.sum() / 1000:,.0f}K", "Damage dealt"), (f"{pm.hill_time.sum() / 3600:.1f} hrs", "Time on the hill"),
    (str(sweeps), "Sweep" if sweeps == 1 else "Sweeps")]))


def spread(vals, fmt) -> tuple[str, list[str]]:
    """Everyone on one line, lowest to highest, the leader last; pressing or pointing at it names them."""
    v = vals.dropna().sort_values(); lo, hi = float(v.min()), float(v.max()); lo = 0. if lo >= 0 and lo < hi * .25 else lo - (hi - lo) * .12
    at = lambda x: 6 + (x - lo) / ((hi - lo) or 1) * 186  # noqa: E731
    pts = "".join(f"<circle cx='{at(float(x)):.1f}' cy='8' r='{6 if x == hi else 3.6}' fill='{ui.BLUE if x == hi else ui.STEEL}'/>" for x in v)
    return (f"<svg viewBox='0 0 200 16' style='display:block; width:100%; max-width:200px; height:auto; margin-top:13px' aria-hidden='true'><path d='M4 8H196' stroke='{ui.RULE2}'/>{pts}</svg>",
            [f"{p}: {fmt(x)}" for p, x in v[::-1].items()])


def lead(vals, fmt, label, color=ui.INK, who=None):
    vals = vals.dropna() if vals is not None else pd.Series(dtype=float)
    if vals.empty:
        return ""
    p = who or vals.idxmax(); line, tip = spread(vals, fmt)
    return (f"<div class='cb-rise cb-tap' tabindex='0' style='padding:18px 0; border-bottom:1px solid {ui.RULE}'><div style='font-weight:300; font-size:34px; "
            f"line-height:1; color:{color}'>{fmt(vals.max())}</div><div style='font-size:13px; color:{ui.MUTED}; margin-top:6px'>"
            f"{label}</div><div style='font-size:15px; font-weight:600; margin-top:8px'>{p}</div>{line}{ui.tip(label, *tip)}</div>")


hp = e.standings("HP"); hp = hp[hp.n >= 5]
snd = e.standings("SND"); ovl = e.standings("OVL")
of = lambda t, col: t[col] if col in t and not t.empty else None  # noqa: E731
whole = lambda v: f"{int(v)}"  # noqa: E731
mv = mvps.reindex(sorted(pm.player.unique()), fill_value=0)
cells = [lead(of(q, "mar"), lambda v: ui.sg(v, 2), "MAR", color=ui.BLUE), lead(of(q, "kd"), lambda v: f"{v:.2f}", "K/D"), lead(of(q, "wp"), ui.pct, "Win %"),
         lead(of(q, "dmg"), ui.n0, "Damage per Map"), lead(of(hp, "hill"), ui.mmss, "Hill Time per Map"),
         lead(of(snd, "fb"), whole, "First Bloods"), lead(of(ovl, "ovl"), whole, "Overloads"), lead(mv, whole, "Series MVPs", who=" &amp; ".join(top_mvp))]
ui.html("<div style='margin-top:40px; display:flex; justify-content:space-between; align-items:baseline; gap:4px 12px; flex-wrap:wrap'>"
        + ui.label("League leaders") + f"<span style='font-size:12px; color:{ui.MUTED}'>Career · min. {MIN} maps</span></div>"
        + "<div class='cbh-lead' style='display:grid; column-gap:24px; "
        f"border-top:2px solid {ui.INK}; margin-top:12px'>{''.join(cells)}</div>")

# ---------------------------------------------------------------- Explore: four pages, each with one of its own figures, live
ARROW = "<svg viewBox='0 0 12 12' aria-hidden='true'><path d='M2 6h8M6.6 2.6L10 6l-3.4 3.4' fill='none' stroke='currentColor' stroke-width='1.4' stroke-linecap='round' stroke-linejoin='round'/></svg>"
GO = ([("Film Room", "film", "pages/9_Film_Room.py", {}, "Film_Room"), ("Visualizations", "lines", "pages/8_Visualizations.py", {"view": "advanced"}, "Visualizations?view=advanced")] if FILM else []) + [
    ("Projections", "proj", "pages/5_Projections.py", {}, "Projections"), ("Matchup Preview", "match", "pages/4_Rivalries_&_Matchup_Previews.py", {"open": "preview"}, "Rivalries_&_Matchup_Previews?open=preview")]
nums = home.numbers()
GO = [g for g in GO if g[1] in ("film", "lines") or g[1] in nums]
if GO:
    with st.container(key="cbgo_home"):                    # the links themselves, out of sight: a tile presses its own, so the app doesn't load all over again
        for i, (name, _, to, qp, _) in enumerate(GO):
            with st.container(key=f"gotvk_home_{i}"):
                st.page_link(to, label=name, query_params=qp)
    few = f" style='grid-template-columns:repeat({len(GO)}, minmax(0,1fr))'" if len(GO) < 3 else ""
    ui.html(f"<div style='margin-top:40px; padding-bottom:12px; border-bottom:2px solid {ui.INK}'>{ui.label('Explore')}</div><div class='cbh cbh-go' data-c='{PAL}'{few}>"
            + "".join(f"<a class='cbgo gotvk_home_{i}' href='{escape(url, quote=True)}' target='_self'><span class='pc'><span class='cbh-f' data-cbh='{fig}'></span></span><span class='nm'>{name}{ARROW}</span></a>"
                      for i, (name, fig, _, _, url) in enumerate(GO)) + "</div>")

MS = {"HP": "HP", "SND": "SnD", "OVL": "OVL", "HJ": "Hijack"}


def rec(col, label, fmt=lambda v: f"{int(v):,}"):
    d = pm.dropna(subset=[col])
    if d.empty:
        return ""
    r = d.loc[d[col].idxmax()]
    t = ts.get(r.title, {}).get("short", r.title)
    return f"<div><div class='v'>{fmt(r[col])}</div><div class='l'>{label}</div><b>{r.player}</b><i>{MS.get(r['mode'], r['mode'])} {r['map']} · {t} Series {int(r.series_no)}</i></div>"


ui.html(f"<div style='margin-top:40px'>{ui.label('Single-map records')}</div><div class='cbh-r3'>" + rec("kills", "Most kills") + rec("highest_streak", "Longest streak") + rec("damage", "Most damage") + "</div>")

played = [t for t in sorted(ts, key=lambda t: ts[t].get("order", 0)) if not s[s.title == t].empty]
cards = "".join(f"<div><span><b>{ts[t]['name']}</b> <i>{ts[t]['year']}</i></span><span>{(n_ := int((s.title == t).sum()))} Series <i>· {int(pm[pm.title == t].kills.sum()):,} Kills<u> · </u>"
                f"<span class='nb'>MVP {pm[pm.title == t].groupby('player').mar.sum().idxmax()}</span></i></span></div>" for t in played)
soon = "".join(f"<div style='margin-top:12px; font-size:13px; color:{ui.MUTED}'>{t['name']} {t['year']} · Starting Soon</div>" for k, t in ts.items() if t.get("current") and k not in played)
mc = m.groupby("mode").size()
mc = mc.reindex([k for k in ["HP", "SND", "OVL", "HJ"] if k in mc.index] + [k for k in mc.index if k not in ("HP", "SND", "OVL", "HJ")])
cols = {"HP": ui.INK, "SND": ui.BLUE, "OVL": ui.STEEL, "HJ": ui.SLATE}
bar = "".join(f"<div class='cb-grow' style='flex:{mc[k]} 1 0; background:{cols.get(k, ui.STEEL)}; animation-delay:{.12 * i:.2f}s'></div>"
              for i, k in enumerate(mc.index))
lab = "".join(f"<span>{ {'HP': 'Hardpoint', 'SND': 'SnD', 'OVL': 'Overload', 'HJ': 'Hijack'}.get(k, k)} {mc[k]}</span>" for k in mc.index)
total = int(pm.kills.sum()); per = max(1, -(-total // 24000))
ui.html(f"<div class='cbh cbh-seas' data-c='{PAL}'><div style='margin-top:48px; padding-bottom:12px; border-bottom:2px solid {ui.INK}; display:flex; justify-content:space-between; align-items:baseline; gap:4px 12px; flex-wrap:wrap'>{ui.label('Seasons')}"
        f"<span style='font-size:12px; color:{ui.MUTED}; font-variant-numeric:tabular-nums'><b class='cbh-n' style='font-weight:600; color:{ui.INK}'>{total:,}</b> Kills, {'One Dot Each' if per == 1 else f'One Dot for Every {per}'}</span></div>"
        f"<div class='cbh-now'><b class='cbh-sort'>By Season</b><span class='cbh-ser'>{len(s)} Series</span></div>"
        f"<div class='cbh-f' data-cbh='dots' role='img' aria-label='{total:,} kills, one dot each, sorted by season, by mode and by player in turn'></div>"
        f"<div class='cbh-cards{' many' if len(played) > 2 else ''}' style='grid-template-columns:repeat({max(len(played), 1)}, minmax(0,1fr))'>{cards}</div>{soon}</div>"
        f"<div style='margin-top:30px; font-size:13px; color:{ui.MUTED}'>Maps by mode</div>"
        f"<div role='img' aria-label='Maps by mode' style='display:flex; gap:3px; height:14px; margin-top:10px'>{bar}</div>"
        f"<div style='display:flex; justify-content:space-between; gap:8px; flex-wrap:wrap; margin-top:8px; font-size:13px'>{lab}</div>")

last = s.date.max()
ui.html(f"<footer style='margin-top:56px; padding-top:18px; border-top:1px solid {ui.RULE}; display:flex; gap:14px; align-items:flex-start; max-width:640px'>"
        f"<span style='flex:none; display:inline-flex; align-items:center; justify-content:center; width:30px; height:30px; background:{ui.INK}; "
        f"color:{ui.BG}; font-size:11px; font-weight:600; letter-spacing:1px'>CB</span><p style='margin:0; font-size:13px; color:{ui.MUTED}; line-height:1.55'>"
        "CB League tracks every series our group plays, one Call of Duty at a time. Each season keeps its own modes, maps and stats, "
        f"and the all-time view ties them together. Last updated {last.strftime('%b')} {last.day}, {last.year}.</p></footer>")

# ---------------------------------------------------------------- what the live figures are drawn from, last, so the page never waits for it
carry = lambda of_, x: st.markdown(f"<i class='cbh-d' data-of='{of_}' data-v='{escape(json.dumps(x, separators=(',', ':'), ensure_ascii=False), quote=True)}'></i>", unsafe_allow_html=True)  # noqa: E731
with st.container(key="cbh_data"):
    carry("numbers", nums)
    if FILM:
        carry("film", home.film())
