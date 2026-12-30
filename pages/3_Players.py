"""Players: one player's season. Their headline numbers against everyone else's, every map they played, each mode, who they win with and
lose to, and what the film shows. How they play is in Visualizations, and the links here open the view that goes on from each part.
Which map is open and which mode is showing are picked in the browser (cbl/ui/players.js)."""
import json
import math
import re
from html import escape
from urllib.parse import quote

import streamlit as st

from cbl import data
from cbl.ui import film_kit as FK, page, scout, styles as ui

S = st.session_state
if to_film := S.pop("_pl_film", None):               # Watch the VOD, on the map that was open
    st.switch_page("pages/9_Film_Room.py", query_params={"map": to_film, "at": "0"})
page.start("Players")

MN = {"HP": "Hardpoint", "SND": "SnD", "OVL": "Overload", "HJ": "Hijack"}
MINUS, EN = "−", "–"

# ---------------------------------------------------------------- the styles: colours are the theme's own (styles.py)
OPEN_MENU = ".stApp:has([data-testid=stSidebar][data-collapsed=false]) "


def within(css: str, w_shut: float, w_open: float) -> str:
    """The rules for when there's less room than this: the page is narrower with the menu open beside it."""
    beside = re.sub(r"(^|\}|,)\s*(?=[^{}]*\{)(?=[.#\[])", lambda m: m.group(0) + OPEN_MENU, css)
    return f"@media (max-width:{w_shut - .02}px) {{ {css} }} @media (min-width:769px) and (max-width:{w_open - .02}px) {{ {beside} }}\n"


SNUG = """.pl-kp{grid-template-columns:repeat(2,minmax(0,1fr))} .pl-rows,.pl-wg{grid-template-columns:minmax(0,1fr)} .pl-row{grid-template-columns:minmax(0,1fr) minmax(92px,36%) 58px 56px}
.pl-wa.h.x2{display:none} .pl-ch{height:160px} .pl-cd .cbm{--fs:var(--fp)} .pl-cd .cbm .fd{display:none} .pl-cd .cbm .fp{display:flex}
.pl-every .pc{display:none} .pl-every .ph{display:inline} .pl-gr{height:calc(var(--hs) + var(--ys))} .pl-gr.h1 div>span,.pl-gr.h0 div>span,.pl-gr.hx .odd b{display:none} .pl-gr.px:not(.hx) .odd b{display:block} .pl-gr.h0 div{overflow:visible} .pl-gr.h0 .mvp b{color:var(--cb-blue)} .pl-gr:not(.p0):is(.h1,.h2,.h3) .mvp b{color:inherit} .pl-gr.p3 ~ .pl-key .mvk{display:inline-flex} .pl-gr .mv{display:none} .pl-gr.h1 b,.pl-gr.h0 b{font-size:11px}"""
SMALL = """.pl-kp .n{font-size:36px} .pl-ch{height:150px} .pl-row{grid-template-columns:minmax(0,1fr) 92px 54px 50px;gap:10px}
.pl-pick{grid-template-columns:104px minmax(0,1fr);gap:12px} .pl-pick .im{width:104px} .pl-pick .tx{display:contents} .pl-pick .st,.pl-pick .go{grid-column:1/-1;margin:0} .pl-pick .go{flex-direction:row;flex-wrap:wrap} .pl-pick .go>*{flex:1}
.pl-wa{gap:0 14px} .pl-wa .c{grid-template-columns:40px minmax(0,1fr) 38px;gap:6px} .pl-pts{grid-template-columns:repeat(2,minmax(0,1fr))}
.pl-best{display:flex;overflow-x:auto;scroll-snap-type:x mandatory;margin-right:-16px;padding-right:16px;scrollbar-width:none} .pl-best::-webkit-scrollbar{display:none} .pl-best>*{flex:0 0 268px;scroll-snap-align:start} .pl-best>:only-child{flex:1 1 auto}
.pl-fm,.pl-fm.solo{grid-template-columns:minmax(0,1fr)} .pl-cd svg.rad{max-height:190px} .pl-lead .pl-btn{width:100%}"""
st.html(f"""<style>
.st-key-cbgo_pl, .st-key-cbpr_pl {{ visibility:hidden; }}      /* (pressed by the links that show, never by the Tab key) */
.st-key-pl_pick {{ margin-top: 12px; }} .st-key-pl_tag {{ margin-bottom: 22px; }}
.pl {{ font-size:14px; line-height:1.4; }} .pl .mut {{ color:var(--cb-muted); }}
.pl button, .pl-pick button {{ font:inherit; color:inherit; background:none; border:0; padding:0; margin:0; cursor:pointer; border-radius:2px; }}
.pl :is(button, a):focus-visible {{ outline:2px solid var(--cb-ink); outline-offset:2px; }}
.pl-who {{ display:flex; flex-wrap:wrap; align-items:center; gap:8px 14px; min-height:29px; }}
.pl-tag {{ display:inline-block; padding:4px 10px; background:var(--cb-ink); color:var(--cb-bg); font-size:13px; font-weight:600; line-height:1.6; }} .pl-who em {{ color:var(--cb-muted); font-size:14px; }}
/* the four headline numbers, and where they put this player among everyone */
.pl-kp.alone {{ margin-top:10px; }} .pl-kp {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:0 24px; border-top:2px solid var(--cb-ink); }}
.pl-kp>div {{ padding:18px 0 14px; border-bottom:1px solid var(--cb-rule); }}
.pl-kp .n {{ font-weight:300; font-size:42px; line-height:1; }} .pl-kp>:first-child .n {{ color:var(--cb-blue); }} .pl-kp .l {{ margin-top:8px; font-size:13px; color:var(--cb-muted); }}
.pl-kp .r {{ display:flex; flex-wrap:wrap; justify-content:space-between; gap:0 8px; font-size:12.5px; color:var(--cb-muted); }} .pl-kp .r b {{ color:var(--cb-ink); font-weight:600; }}
.pl-dots {{ position:relative; display:block; height:16px; }} .pl-kp .pl-dots {{ margin:13px 5px 5px; }}
.pl-dots::before {{ content:""; position:absolute; left:0; right:0; top:7.5px; height:1px; background:var(--cb-steel); opacity:.55; }}
.pl-dots i {{ position:absolute; top:5px; width:6px; height:6px; margin-left:-3px; border-radius:50%; background:var(--cb-steel); }}
.pl-dots i.me {{ top:3px; width:10px; height:10px; margin-left:-5px; background:var(--cb-blue); z-index:1; }}
.pl-best {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:10px; margin-top:20px; }}
.pl .pl-best button {{ display:grid; grid-template-columns:104px minmax(0,1fr); align-items:stretch; min-height:92px; text-align:left; border:1px solid var(--cb-rule2); background:{ui.GLASS}; transition:border-color .2s; }}
.pl .pl-best button:hover {{ border-color:var(--cb-ink); }} .pl-best .im {{ display:block; position:relative; background:var(--cb-navon); }} .pl-best .im img {{ position:absolute; inset:0; width:100%; height:100%; object-fit:cover; }}
.pl-best .tx {{ display:flex; flex-direction:column; justify-content:center; gap:2px; min-width:0; padding:10px 12px; font-size:12px; }} .pl-best .tx b {{ font-weight:400; font-size:17px; line-height:1.25; }}
/* a section's title line */
.pl .top {{ display:flex; justify-content:space-between; align-items:baseline; gap:4px 16px; flex-wrap:wrap; padding-bottom:8px; border-bottom:2px solid var(--cb-ink); }}
.pl .top .cb-h2 {{ font-weight:300; font-size:32px; line-height:1.2; letter-spacing:-.4px; }} .pl .top>span {{ font-size:13px; color:var(--cb-muted); }}
.pl-every {{ margin-top:30px; }} .pl-md, .pl-wag, .pl-on {{ margin-top:34px; }}
/* every map: a bar each */
.pl-ch {{ position:relative; height:178px; margin-top:18px; touch-action:pan-y; }} .pl-ch .z {{ position:absolute; left:0; right:0; height:1px; background:var(--cb-steel); }}
.pl .pl-ch button {{ position:absolute; top:0; bottom:0; border-radius:0; touch-action:pan-y; -webkit-tap-highlight-color:transparent; }}
.pl-ch button::before {{ content:""; position:absolute; inset:0; background:var(--cb-ink); opacity:0; }} .pl-ch button:hover::before {{ opacity:.06; }} .pl-ch button[data-on]::before {{ opacity:.1; }}
.pl-ch button span {{ position:absolute; left:12%; right:12%; max-width:34px; margin-inline:auto; background:var(--cb-steel); transition:opacity .15s; }} .pl-ch button.w span {{ background:var(--cb-blue); }}
.pl-ch button[data-on] span {{ outline:2px solid var(--cb-ink); outline-offset:1px; }} .pl-ch.many button span {{ left:9%; right:9%; }} .pl-ch.many button[data-on] span {{ outline-width:1.5px; outline-offset:0; }}
{' '.join(f'.pl-ch[data-mode={m}] button:not([data-m={m}]) span {{ opacity:.2; }}' for m in MN)}
.pl-ch svg {{ position:absolute; inset:0; width:100%; height:100%; pointer-events:none; overflow:visible; }} .pl-ch polyline {{ fill:none; stroke:var(--cb-ink); stroke-width:2; vector-effect:non-scaling-stroke; stroke-linejoin:round; }}
.pl-gr {{ position:relative; height:calc(var(--ps) + var(--ys)); margin-top:6px; }} .pl-gr div {{ position:absolute; top:0; padding-top:6px; border-top:1px solid var(--cb-rule2); text-align:center; line-height:1.3; white-space:nowrap; overflow:hidden; }}
.pl-gr b {{ display:block; font-size:13px; font-weight:600; }} .pl-gr div>span {{ display:block; font-size:12px; color:var(--cb-muted); }} .pl-gr div.mvp>span {{ color:var(--cb-blue); font-weight:600; }} .pl-every .ph {{ display:none; }}
.pl-gr.p2 .mv, .pl-gr.p1 .mv {{ display:none; }} .pl-gr.p1 b, .pl-gr.p0 b, .pl-gr.p1 div>span {{ font-size:11px; }} .pl-gr.p0 div>span, .pl-gr.px .odd b {{ display:none; }} .pl-gr.p0 div {{ overflow:visible; }} .pl-gr.p0 .mvp b {{ color:var(--cb-blue); }} .pl-gr.p3 ~ .pl-key .mvk {{ display:none; }}
.pl-gr div.yr {{ top:auto; bottom:0; font-size:12px; color:var(--cb-muted); text-overflow:ellipsis; }} .pl-gr div.yr>span {{ display:inline !important; }} .pl-gr div.yr>.ph {{ display:none !important; }}
.pl-key {{ display:flex; flex-wrap:wrap; gap:4px 18px; margin-top:10px; font-size:12px; color:var(--cb-muted); }} .pl-key>span {{ display:inline-flex; align-items:center; gap:6px; }} .pl-key i {{ display:inline-block; width:11px; height:11px; }}
.pl-pick {{ display:grid; grid-template-columns:148px minmax(0,1fr) auto; gap:14px 18px; align-items:center; min-height:84px; margin-top:16px; padding:12px; border:1px solid var(--cb-rule2); background:{ui.GLASS}; }}
.pl-pick .im {{ display:block; width:148px; aspect-ratio:16/9; background:var(--cb-navon); }} .pl-pick .im img {{ display:block; width:100%; height:100%; object-fit:cover; }}
.pl-pick .tp {{ font-size:13px; color:var(--cb-muted); }} .pl-pick .n {{ font-size:20px; line-height:1.25; }} .pl-pick .st {{ display:flex; flex-wrap:wrap; gap:4px 22px; margin-top:9px; }} .pl-pick .st span {{ font-size:12.5px; color:var(--cb-muted); }}
.pl-pick .st b {{ margin-right:5px; font-size:15px; font-weight:600; color:var(--cb-ink); }} .pl-pick .go {{ display:flex; flex-direction:column; gap:8px; }} .pl-pick .ar {{ display:flex; gap:8px; }}
.pl .pl-btn {{ display:inline-flex; align-items:center; justify-content:center; gap:8px; min-height:38px; padding:0 14px; border:1px solid var(--cb-rule2); border-radius:2px; box-sizing:border-box; color:var(--cb-ink); font-size:14px; font-weight:400; line-height:1.25; text-decoration:none; transition:border-color .15s; }}
.pl .pl-btn:hover {{ border-color:var(--cb-ink); }} .pl .pl-btn.p {{ background:var(--cb-ink); border-color:var(--cb-ink); color:var(--cb-bg); font-weight:600; }} .pl .pl-btn.p:hover {{ background:var(--cb-slate); }} .pl-pick .ar .pl-btn {{ flex:1; min-width:52px; padding:0; }}
.pl .pl-btn svg, .pl-cd .f svg {{ flex:none; width:12px; height:12px; fill:none; stroke:currentColor; stroke-width:1.4; stroke-linecap:round; stroke-linejoin:round; }}
/* by mode */
.pl-tabs {{ display:flex; flex-wrap:wrap; margin-top:16px; }} .pl .pl-tabs button {{ min-height:38px; padding:0 15px; margin:0 -1px 5px 0; border:1px solid var(--cb-rule2); border-radius:0; }}
.pl .pl-tabs button:first-child {{ border-radius:2px 0 0 2px; }} .pl .pl-tabs button:last-child {{ border-radius:0 2px 2px 0; }} .pl .pl-tabs button:hover {{ border-color:var(--cb-ink); position:relative; }}
.pl-m {{ display:none; }} .pl-md:not([data-mode]) .pl-m[data-m=ALL] {{ display:block; }} .pl-md:not([data-mode]) .top .pl-m[data-m=ALL] {{ display:inline; }}
{' '.join(f'.pl-md[data-mode={m}] .pl-m[data-m={m}] {{ display:block; }} .pl-md[data-mode={m}] .pl-tabs button[data-m={m}] {{ background:var(--cb-ink); border-color:var(--cb-ink); color:var(--cb-bg); font-weight:600; position:relative; }}' for m in ('ALL', *MN))}
.pl-rows {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:0 44px; margin-top:6px; }}
.pl-row {{ display:grid; grid-template-columns:minmax(0,1fr) 112px 58px 56px; gap:12px; align-items:center; min-height:43px; border-bottom:1px solid var(--cb-rule); }}
.pl-row .v {{ text-align:right; font-size:16px; font-weight:600; }} .pl-row .k {{ text-align:right; font-size:12.5px; color:var(--cb-muted); }} .pl-row .k.t1 {{ color:var(--cb-blue); font-weight:600; }}
.pl-pts {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:12px 24px; margin-top:22px; }} .pl-pts .t {{ grid-column:1/-1; display:flex; justify-content:space-between; gap:12px; font-size:15px; font-weight:500; }}
.pl-pts>.cb-tap {{ display:flex; flex-direction:column; justify-content:flex-end; }} .pl-pts .q {{ display:flex; justify-content:space-between; gap:8px; font-size:13px; color:var(--cb-muted); }} .pl-pts .q b {{ font-size:15px; font-weight:600; color:var(--cb-ink); }}
.pl-pts .b {{ position:relative; height:8px; margin-top:7px; background:var(--cb-track); }} .pl-pts .b i {{ position:absolute; top:0; bottom:0; }} .pl-pts .b u {{ position:absolute; top:-3px; bottom:-3px; width:1px; background:var(--cb-steel); }}
.pl-lead {{ display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:10px 18px; margin-top:16px; font-size:12px; color:var(--cb-muted); }}
/* with and against */
.pl-wg {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:0 44px; }} .pl-wa {{ display:grid; grid-template-columns:58px minmax(0,1fr) minmax(0,1fr); gap:0 18px; align-items:center; min-height:43px; border-bottom:1px solid var(--cb-rule); }}
.pl-wa.h {{ min-height:34px; font-size:12.5px; color:var(--cb-muted); }} .pl-wa>strong {{ font-weight:600; white-space:nowrap; }} .pl-wa .c {{ display:grid; grid-template-columns:44px minmax(0,1fr) 38px; gap:7px; align-items:center; }}
.pl-wa .c b {{ font-weight:600; white-space:nowrap; }} .pl-wa .c>span {{ text-align:right; font-size:13px; color:var(--cb-muted); }} .pl-wa .bar {{ display:block; height:6px; background:var(--cb-track); }} .pl-wa .bar i {{ display:block; height:100%; background:var(--cb-steel); }}
.pl-wa .few {{ opacity:.5; }} .pl-wa .no {{ color:var(--cb-muted); }} .pl-wa .hi .bar i {{ background:var(--cb-blue); }} .pl-wa .hi b, .pl-wa .hi>span {{ color:var(--cb-blue); }} .pl-wa .lo .bar i {{ background:var(--cb-rust); }} .pl-wa .lo b, .pl-wa .lo>span {{ color:var(--cb-rust); }}
.pl-lead .pl-key {{ margin:0; }}
/* on film: each card's last line is its link, and pressing anywhere on the card is pressing it (but for the dots on the map, which have their own words) */
.pl-fm {{ display:grid; grid-template-columns:minmax(0,1fr) 272px; gap:12px; margin-top:16px; }} .pl-fm .two {{ display:grid; gap:12px; grid-template-rows:auto 1fr; min-width:0; }} .pl-fm.solo {{ grid-template-columns:minmax(0,1fr); }} .pl-fm.solo .two {{ grid-template-rows:none; grid-template-columns:repeat(auto-fit,minmax(240px,1fr)); }}
.pl-cd {{ position:relative; display:flex; flex-direction:column; min-width:0; border:1px solid var(--cb-rule2); background:{ui.GLASS}; transition:border-color .2s; }} .pl-cd:hover {{ border-color:var(--cb-ink); }} .pl-cd .in {{ flex:1; display:flex; flex-direction:column; padding:16px; min-width:0; }}
.pl .pl-cd .f {{ display:flex; justify-content:space-between; align-items:center; gap:10px; padding:12px 16px; border-top:1px solid var(--cb-rule); color:var(--cb-ink); font-weight:600; text-decoration:none; }} .pl-cd .f::after {{ content:""; position:absolute; inset:0; z-index:1; }}
.pl .pl-cd .f:focus-visible {{ outline:none; }} .pl-cd:has(.f:focus-visible) {{ outline:2px solid var(--cb-ink); outline-offset:2px; }} .pl-cd .cb-tap {{ z-index:2; }} .pl-cd .cb-tap:hover, .pl-cd .cb-tap:focus {{ z-index:30; }}
.pl-cd .hd {{ display:flex; justify-content:space-between; gap:12px; font-size:13px; color:var(--cb-muted); }} .pl-cd .say {{ margin-top:6px; font-size:17px; line-height:1.4; text-wrap:pretty; }} .pl-cd .say b {{ font-weight:600; white-space:nowrap; }} .pl-cd .sub {{ margin-top:4px; font-size:13px; color:var(--cb-muted); text-wrap:pretty; }}
.pl-cd .fig {{ margin:auto 0; padding-top:14px; }} .pl-gun {{ display:flex; align-items:center; justify-content:space-between; gap:12px; min-height:58px; font-size:13px; color:var(--cb-muted); }} .pl-gun b {{ display:block; font-weight:400; font-size:20px; line-height:1.4; color:var(--cb-ink); }}
.pl-fm.solo svg.rad {{ max-height:200px; }} .pl-fm.solo .pl-gun {{ margin:auto 0; }} .pl-cd svg.rad {{ display:block; width:100%; height:auto; margin:auto 0; font-family:inherit; }}
/* the end of the page */
.st-key-pl_end {{ position:relative; margin-top:34px; }} .st-key-pl_csv {{ width:auto !important; }} .st-key-pl_csv button {{ min-height:0 !important; padding:4px 0 !important; border:0 !important; background:none !important; }}
.st-key-pl_csv button p {{ font-size:13px; color:var(--cb-muted); text-decoration:underline; text-underline-offset:3px; white-space:nowrap; }} .st-key-pl_csv button:hover p {{ color:var(--cb-ink); }}
.st-key-pl_end:has(.cb-h2) .st-key-pl_csv {{ position:absolute !important; right:0; top:8px; z-index:2; }} .st-key-pl_end:not(:has(.cb-h2)) .st-key-pl_csv {{ margin-left:auto; }}
{within(SNUG, 960, 1216)}{within(SMALL, 652, 1036)}
@media (max-width:640px) {{ .pl .pl-tabs button {{ padding:0 11px; }} .st-key-pl_pick button[data-variant="segmented_control"] {{ padding-left:9px !important; padding-right:9px !important; }} .st-key-pl_pick button[data-variant="segmented_control"] p {{ font-size:13.5px !important; }}
  .pl-who.tall {{ min-height:77px; }} .st-key-pl_end:has(.cb-h2) .st-key-pl_csv {{ top:4px; }} }}
@media (max-width:380px) {{ .pl .pl-row {{ grid-template-columns:minmax(0,1fr) 80px 52px 48px; gap:8px; }} .pl .pl-pts .q {{ font-size:12.5px; gap:4px; }} }}
@media (prefers-reduced-motion:reduce) {{ .pl *, .pl-pick * {{ transition:none !important; }} }}
</style>""")

values = [v for v, _ in data.season_options(True)]
everyone = data.engine(None).players
qp = st.query_params                                 # a link to one player, or to one of their seasons
if qp.get("season") in values:
    S["season"] = S["_pick_players"] = qp["season"]
if qp.get("player") in everyone:
    S["pl_pick"] = qp["player"]
for k in ("player", "season"):
    if k in qp:
        del st.query_params[k]
cur = S.get("_pick_players") or S.get("season") or data.default_season()
cur = cur if cur in values else data.default_season() if data.default_season() in values else values[0]

# ---------------------------------------------------------------- who, and which season
with st.container(key="cb_head"):
    left, right = st.columns([3, 1], vertical_alignment="bottom")
    with right:
        season = st.selectbox("Season", values, index=values.index(cur), format_func=dict(data.season_options(True)).get, key="_pick_players")
        S["season"] = season
e = data.engine(page.title_id(season))
if not everyone:
    with left:
        ui.html(ui.eyebrow(data.season_label(season)) + ui.h1("Players"))
    ui.splash("No games yet", "Players appear after the first series is entered in the Scorekeeper.", "Lobby's open")
    page.stop()
here = sorted(e.players) or sorted(everyone)
who = S.get("pl_pick") or S.get("_pick_of_pl_pick")
if who not in everyone:
    who = S["pl_pick"] = (e.players or everyone)[0]  # (whoever has played the most)
row = here + ([who] if who not in here else [])      # (someone from another season stays in the row while they're the one picked)
with left:
    ui.html(ui.eyebrow(f"Player · {data.season_label(season)}") + ui.h1(who))
page.keep_to("pl_pick", row)
who = st.segmented_control("Player", row, key="pl_pick", required=True, label_visibility="collapsed") or who
ui.screen("pl_who", f"{season}|{who}")

pm = e.pm[e.pm.player == who] if not e.empty else e.pm
if pm.empty:
    ui.splash(f"No {data.titles().get(season, {}).get('name', 'games')} maps for {who} yet", "Their career numbers are under All time.", "Oreo subbed in", "Show All Time", lambda: S.update(season="ALL", _pick_players="ALL"))
    page.stop()

ARROW = "<svg viewBox='0 0 12 12' aria-hidden='true'><path d='M2 6h8M6.6 2.6L10 6l-3.4 3.4'/></svg>"
q = lambda t: escape(str(t), quote=True)  # noqa: E731


def num(v, how: str) -> str:
    """A number as it's written here. how: s2 (signed, two places), s0, f1, f2, n (whole), ms (a clock), pc (a share)."""
    if v is None or v != v:
        return "—"
    if how[0] == "s":
        t = f"{abs(v):,.{how[1]}f}"
        return t if float(t.replace(",", "")) == 0 else ("+" if v > 0 else MINUS) + t
    return ui.mmss(v) if how == "ms" else ui.pct(v) if how == "pc" else f"{round(v):,}" if how == "n" else f"{v:.{how[1]}f}"


def among(vals: dict, how: str, low: bool = False) -> dict:
    """Where this player stands among everyone with a number: {n (1: first), of, at ("#2 of 7", or "T2 of 7" with someone on the same number as it's
    written), next (who's ahead of everyone, or who's behind them), dots (everyone on one line, best to the right), tip}. vals: {player: number}."""
    v = {p: float(x) for p, x in vals.items() if x is not None and x == x}
    order = sorted(v, key=lambda p: ((v[p] if low else -v[p]), p)); w = {p: num(v[p], how) for p in order}
    lo, hi = (min(v.values()), max(v.values())) if v else (0, 0)
    def at(x):
        f = (x - lo) / (hi - lo) if hi > lo else .5
        return 3 + 94 * (1 - f if low else f)
    dots = "<span class='pl-dots' aria-hidden='true'>" + "".join(f"<i{' class=me' if p == who else ''} style='left:{at(v[p]):.1f}%'></i>" for p in order) + "</span>"
    out = {"dots": dots, "tip": [f"{p}: {w[p]}" for p in order], "n": 0, "of": len(v), "at": "—", "next": ""}
    if who not in v:
        return out
    n = 1 + sum(1 for p in order if (v[p] < v[who] if low else v[p] > v[who]) and w[p] != w[who])
    rest = [p for p in order if p != who]
    out.update(n=n, at=f"{'T' if any(w[p] == w[who] for p in rest) else '#'}{n} of {len(v)}")
    if rest:
        out["next"] = f"First: {rest[0]} {w[rest[0]]}" if n > 1 else f"Tied With {rest[0]}" if w[rest[0]] == w[who] else f"Next: {rest[0]} {w[rest[0]]}"
    return out


def link(view: str) -> str:
    """The attributes of a link to a view of Visualizations: it presses the page's own link (below), so the app doesn't load all over again."""
    return f"class='{{}} cbgo gotvk_pl_{view}' href='{q('Visualizations?' + '&'.join(f'{k}={quote(str(v))}' for k, v in GO[view].items()))}' target='_self'"


def head(t: str, right: str = "") -> str:
    return f"<div class='top'><div role='heading' class='cb-h2'>{t}</div>{right}</div>"


# ---------------------------------------------------------------- the numbers
ts = data.titles(); st_ = e.standings(); mvps = e.series_mvps()
order = {t: i for i, t in enumerate(sorted(ts, key=lambda t: ts[t].get("order", 0)))}
me = pm.assign(_o=pm.title.map(order)).sort_values(["_o", "seq"], kind="stable").reset_index(drop=True)
n = len(me); won = int((me.result == "W").sum())
modes = [m for m in MN if m in set(me["mode"])]
SER, GAME = e.series.set_index("_id"), e.maps.set_index("_id")
# this player's maps with a VOD (their results are only read further down, where they're shown: the page doesn't wait for them)
on_film = {m["id"] for m in data.vod_targets() if m["kind"] == "league"} & {v["_id"] for v in data.vod_index()}
films = [i for i in me.match_id if i in on_film]
links = data.vod_links() if films else {}
film_modes = set(me[me.match_id.isin(films)]["mode"])

# where each link goes: the season always comes along, for a link opened in a tab of its own
GO = {"ALL": {"season": season, "view": "value"}, **{m: {"season": season, "view": "objective"} for m in modes}, "opp": {"season": season, "view": "teammates"}}
if films:
    see = lambda look="": {"season": season, "scout": who, **({"look": look} if look else {})}  # noqa: E731
    GO |= {"opp": see("Opponents"), "stand": see("What Stands Out"), "guns": see("Weapon Identity"), "scout": see("report")}
    GO |= {m: see(v) for m, v in (("HP", "Hill Spots"), ("SND", "Opening Spots"), ("HJ", "Spike Openings")) if m in film_modes}
with st.container(key="cbgo_pl"):
    for k, to in GO.items():
        with st.container(key=f"gotvk_pl_{k}"):
            st.page_link("pages/8_Visualizations.py", label=f"Visualizations: {k}", query_params=to)
    press = FK.presser("pl", films, lambda i: S.__setitem__("_pl_film", i))

slot = st.container(key="pl_tag") if films else None          # (what they're called, from the film: filled in below)
if slot:
    with slot:
        tag = st.empty()
        tag.markdown("<div class='cb pl'><div class='pl-who tall'></div></div>", unsafe_allow_html=True)

# ---------------------------------------------------------------- the headline, and the best of the season
n_mvp = {p: sum(1 for v in mvps.values() if v[0] == p) for p in st_.index}
heads = ""
for v, l, vals, how in ((num(st_.mar[who], "s2"), "MAR · Map wins added", st_.mar, "s2"), (num(st_.kd[who], "f2"), f"K/D · {int(st_.k[who]):,} kills", st_.kd, "f2"),
                        (f"{won}{EN}{n - won}", f"Map record · {ui.pct(won / n)}", st_.wp, "pc"), (str(n_mvp[who]), "Series MVPs", n_mvp, "n")):
    a = among(dict(vals), how)
    heads += (f"<div class='cb-tap' tabindex='0'><div class='n cbn'>{v}</div><div class='l'>{l}</div>{a['dots']}<div class='r'><b>{a['at']}</b><span data-sc>{a['next']}</span></div>"
              + ui.tip(l.split(" · ")[0].replace("record", "Win %") if how == "pc" else l.split(" · ")[0], *a["tip"], align="l") + "</div>")
least = 3 if n > 30 else 2
by = {k: sorted(((x, g.mar.mean(), len(g), int((g.result == "W").sum()), g.index[-1]) for x, g in me.groupby(k)), key=lambda r: -r[1]) for k in ("map", "mode")}
top = {k: next((r for r in v if r[2] >= least), v[0]) for k, v in by.items()}
g = me.loc[me.mar.idxmax()]
own = me[me["mode"] == top["mode"][0]].sort_values("mar", ascending=False)["map"].tolist()          # (the mode's picture: one of its maps the other two cards don't show)
best = [("Best game", f"{g['map']} {MN[g['mode']]}", f"{int(g.kills)}{EN}{int(g.deaths)} · {num(g.mar, 's2')} MAR", g["map"], f"data-i='{g.name}'")]
if n > 2:
    x = top["map"]; best.append(("Best map", x[0], f"{num(x[1], 's2')} MAR a map · {x[3]}{EN}{x[2] - x[3]}", x[0], f"data-i='{x[4]}'"))
if n > 2 and len(modes) > 1:
    x = top["mode"]; best.append(("Best mode", {"SND": "Search and Destroy"}.get(x[0], MN[x[0]]), f"{num(x[1], 's2')} MAR a map · {x[3]}{EN}{x[2] - x[3]}", next((m for m in own if m not in (g["map"], top["map"][0])), own[0]), f"data-m='{x[0]}'"))
pic = lambda m, kind="card": ui.map_img(m, kind)  # noqa: E731
cards = "".join(f"<button type='button' {to}><span class='im'>{f'<img src={q(pic(m))} alt=>' if pic(m) else ''}</span><span class='tx'><span class='mut'>{l}</span><b data-sc>{t}</b><span class='mut'>{s}</span></span></button>" for l, t, s, m, to in best)
cards = cards.replace(" alt=>", " alt=''>")
ui.html(f"<div class='pl'><div class='pl-kp{'' if films else ' alone'}'>{heads}</div><div class='pl-best'>{cards}</div></div>")

# ---------------------------------------------------------------- Every Map
ids = list(dict.fromkeys(me.series_id)); many = n > 30; gap = .7 if many else .9
unit = 100 / (n + gap * (len(ids) - 1)); X, x, was = [], 0., ids[0]
for s in me.series_id:
    x += gap * unit if s != was else 0; was = s; X.append(x); x += unit
hi, lo = max(.2, me.mar.max()), min(0., me.mar.min()); sp = hi - lo; TOP = 5
zero = TOP + hi / sp * (95 - TOP)
said, bars = [], ""
for i, r in enumerate(me.itertuples()):
    s, gm = SER.loc[r.series_id], GAME.loc[r.match_id]; mode = getattr(r, "mode"); win = r.result == "W"
    a, b = (gm.score_a, gm.score_b) if r.team == "A" else (gm.score_b, gm.score_a)
    h = max(abs(r.mar) / sp * (95 - TOP), 1.2); over = f"Series {int(r.series_no)} · Map {int(r.map_no)}"
    said.append([pic(r.map), (f"{ts.get(r.title, {}).get('short', r.title)} · " if season == "ALL" else "") + f"{over} · {s.date.strftime('%b')} {s.date.day}", f"{r.map} {MN[mode]}", f"{'Won' if win else 'Lost'} {int(a)}{EN}{int(b)}",
                 f"{int(r.kills)}{EN}{int(r.deaths)}", num(r.damage, "n"), num(r.mar, "s2"), films.index(r.match_id) if r.match_id in on_film else -1, "Watch the VOD" if links.get(r.match_id) else "Map Breakdown", r.match_id])
    bars += (f"<button type='button' data-i='{i}' data-m='{mode}'{' class=w' if win else ''} style='left:{X[i]:.3f}%; width:{unit:.3f}%' aria-label='{q(f'{over}: {r.map} {MN[mode]}, {num(r.mar, chr(115) + chr(50))} MAR')}'>"
             f"<span class='cb-gy{' fromt' if r.mar < 0 else ''}' style='top:{zero - h if r.mar >= 0 else zero:.2f}%; height:{h:.2f}%; animation-delay:{min(i, 40) * .018:.2f}s'></span></button>")
roll = me.mar.rolling(5, min_periods=3).mean()
line = " ".join(f"{X[i] + unit / 2:.2f},{zero - v / sp * (95 - TOP):.2f}" for i, v in enumerate(roll) if v == v)
# under the bars: each series, in as many words as fit the narrowest one (on a computer, and on a phone)
span = {s: [i for i, t in enumerate(me.series_id) if t == s] for s in ids}
thin = min(X[v[-1]] + unit - X[v[0]] for v in span.values()) / 100
fit = lambda w: 3 if thin * w >= 104 else 2 if thin * w >= 58 else 1 if thin * w >= 25 else 0  # noqa: E731
P_, H_ = fit(800), fit(326); every2 = "".join(f" {c}x" for c, w in (("p", 800), ("h", 326)) if thin * w < 14)          # (too many for every number: every other one)
sers = ""
for k, (s, v) in enumerate(span.items()):
    r = SER.loc[s]; mine, his = (r.wins_a, r.wins_b) if who in r.team_a else (r.wins_b, r.wins_a); mvp = mvps.get(s, ("",))[0] == who
    name = lambda f: ("Series " if f > 1 else "S" if f else "") + str(int(r.series_no))  # noqa: E731
    how = lambda f: ("Won " if mine > his else "Lost " if mine < his else "") * (f > 1) + f"{int(mine)}{EN}{int(his)}" + ("<span class='mv'> · MVP</span>" if mvp else "")  # noqa: E731
    sers += (f"<div class='{'mvp' if mvp else ''}{' odd' if k % 2 else ''}' style='left:{X[v[0]]:.3f}%; width:{X[v[-1]] + unit - X[v[0]]:.3f}%'><b><span class='pc'>{name(P_)}</span><span class='ph'>{name(H_)}</span></b>"
             f"<span><span class='pc'>{how(P_)}</span><span class='ph'>{how(H_)}</span></span></div>")
if season == "ALL" and me.title.nunique() > 1:                         # every season together: whose series those are
    for t, v in me.groupby("title", sort=False):
        a, b = v.index[0], v.index[-1]; w = X[b] + unit - X[a]
        sers += f"<div class='yr' style='left:{X[a]:.3f}%; width:{w:.3f}%'>{ts.get(t, {}).get('name', t) if w * 3.4 > 118 else ts.get(t, {}).get('short', t)}</div>"
    years = 27
else:
    years = 0
key = lambda c, t, more="": f"<span><i style='background:var(--cb-{c});{more}'></i>{t}</span>"  # noqa: E731
in_blue = "" if not any(mvps.get(s, ("",))[0] == who for s in ids) else ("<span class='mvk' style='gap:4px'><b style='color:var(--cb-blue); font-weight:600'>"
           + "".join(f"<span class='{c}'>Blue {'score' if f else 'number'}:</span>" for c, f in (("pc", P_), ("ph", H_))) + "</b>Series MVP</span>")
rows_of = {3: 42, 2: 42, 1: 38, 0: 24}
ui.html(f"<div class='pl pl-every'>{head('Every Map', '<span>MAR on each map · Tap one</span>' if n > 1 else '<span>MAR</span>')}"
        f"<div class='pl-ch{' many' if many else ''}' role='group' aria-label='MAR on each map' data-sig='{q(f'{season}|{who}|{n}')}' data-maps='{q(json.dumps(said, separators=(',', ':'), ensure_ascii=False))}'><i class='z' style='top:{zero:.2f}%'></i>{bars}"
        + (f"<svg viewBox='0 0 100 100' preserveAspectRatio='none' aria-hidden='true'><polyline points='{line}'/></svg>" if n >= 4 else "")
        + f"</div><div class='pl-gr p{P_} h{H_}{every2}' style='--ps:{rows_of[P_]}px; --hs:{rows_of[H_] if H_ > 1 else 24}px; --ys:{years}px'>{sers}</div>"
        f"<div class='pl-key'>{key('blue', 'Won')}{key('steel', 'Lost')}{key('ink', '5-map average', ' height:2px; width:18px') if n >= 4 else ''}{in_blue}</div>"
        "<div class='pl-pick' aria-live='polite'></div></div>")

# ---------------------------------------------------------------- By Mode
STATS = {
    "ALL": [("MAR per map", "mpm", "s2"), ("K/D", "kd", "f2"), ("Kills per map", "kpm", "f1"), ("Damage per map", "dmg", "n"), ("Plus/minus", "pm", "s0"), ("Deaths per map", "dpm", "f1", True), ("Assists per map", "apm", "f1"),
            ("Non-traded kills", "ntk", "f1"), ("Best streak", "stk", "n"), ("Best single-map MAR", "top", "s2")],
    "HP": [("MAR", "mar", "s2"), ("K/D", "kd", "f2"), ("Hill time per map", "hill", "ms"), ("Objective kills per map", "obj", "f1"), ("Kills per map", "kpm", "f1"), ("Damage per map", "dmg", "n"), ("Contested per map", "cont", "ms"),
           ("Hill time per hill", "avgh", "ms"), ("Kills per hill", "kph", "f2"), ("Damage per hill", "dph", "n"), ("Best streak", "stk", "n")],
    "SND": [("MAR", "mar", "s2"), ("K/D", "kd", "f2"), ("First bloods", "fb", "n"), ("First deaths", "fd", "n", True), ("Kills per round", "kpr", "f2"), ("Damage per round", "dpr", "n"), ("Bomb plants", "pl", "n"), ("Defuses", "df", "n"),
            ("Kills per map", "kpm", "f1"), ("Damage per map", "dmg", "n")],
    "OVL": [("MAR", "mar", "s2"), ("K/D", "kd", "f2"), ("Overloads", "ovl", "n"), ("Carrier kills", "ck", "n"), ("Kills as carrier", "kac", "n"), ("Kills per map", "kpm", "f1"), ("Damage per map", "dmg", "n"), ("Best streak", "stk", "n")],
    "HJ": [("MAR", "mar", "s2"), ("K/D", "kd", "f2"), ("Plants", "hjp", "n"), ("Data uploaded per map", "data", "n"), ("Dunks", "dk", "n"), ("Remote plants", "rp", "n"), ("Interceptions", "itc", "n"), ("Kills per map", "kpm", "f1"),
           ("Damage per map", "dmg", "n"), ("Best streak", "stk", "n")]}
PARTS = [("Net kills", "c_net", "Kills minus deaths, turned into map wins. The biggest piece for most players."),
         ("Objective", "c_obj", "Hill time, overloads, carrier kills, plants, dunks and interceptions, compared with the average for that mode and lobby size."),
         ("Playmaking", "c_play", "Assists, SnD opening duels and kills while carrying the overload, compared with the average for that mode and lobby size."),
         ("Replacement credit", "c_repl", "Earned on every map for being better than a replacement-level fill-in, so it grows with maps played.")]
DEEP = {"HP": f"Where {who} Plays Each Hill", "SND": f"Where {who} Opens Each Round", "HJ": f"Where {who} Opens a Fresh Spike"}
notes = panes = ""
for m in ("ALL", *modes):
    t = st_.assign(top=e.pm.groupby("player").mar.max()) if m == "ALL" else e.standings(m); d = me if m == "ALL" else me[me["mode"] == m]
    w = int((d.result == "W").sum())
    notes += f"<span class='pl-m' data-m='{m}'>{len(d)} map{'' if len(d) == 1 else 's'} · {w}{EN}{len(d) - w}{' · Small sample' if len(d) < 5 else ''}</span>"
    rows = ""
    for l, c, how, *low in STATS[m]:
        if c not in t or t[c].notna().sum() == 0:                      # (not on the scoreboard in that game)
            continue
        v = t[c].astype(float); a = among(dict(v), how, bool(low))
        rows += (f"<div class='pl-row cb-tap' tabindex='0'><span>{l}</span>{a['dots']}<span class='v'>{num(v[who], how)}</span><span class='k{' t1' if a['n'] == 1 else ''}'>{a['at']}</span>{ui.tip(ui.title(l), *a['tip'], align='l')}</div>")
    pv = [float(d[c].sum()) for _, c, _ in PARTS]; lo_, hi_ = min(0, *pv), max(0, *pv); wd = (hi_ - lo_) or 1; at0 = -lo_ / wd * 100
    parts = "".join(f"<div class='cb-tap' tabindex='0'><div class='q'><span>{l}</span><b>{num(v, 's1')}</b></div><div class='b'><u style='left:{at0:.1f}%'></u><i style='left:{(min(0, v) - lo_) / wd * 100:.1f}%; width:{max(abs(v) / wd * 100, .8):.1f}%; "
                    f"background:var(--cb-{'blue' if v >= 0 and c != 'c_repl' else 'steel'})'></i></div>{ui.tip(f'{ui.title(l)}: {num(v, chr(115) + chr(50))} MAR', x, align='l')}</div>" for (l, c, x), v in zip(PARTS, pv))
    deep = DEEP[m] if m in film_modes and m in DEEP else "Compare Everyone in Visualizations"
    panes += (f"<div class='pl-m' data-m='{m}'><div class='pl-rows'>{rows}</div><div class='pl-pts'><div class='t'><span>Where the MAR Comes From</span><span>{num(sum(pv), 's2')} MAR</span></div>{parts}</div>"
              f"<div class='pl-lead'><span>Best to the right. Each dot is a player.</span><a {link(m).format('pl-btn')}>{deep}{ARROW}</a></div></div>")
tabs = "".join(f"<button type='button' data-m='{m}'>{t}</button>" for m, t in (("ALL", "All Modes"), *((m, MN[m]) for m in modes))) if len(modes) > 1 else ""
ui.html(f"<div class='pl pl-md'>{head('By Mode' if tabs else {'SND': 'Search and Destroy'}.get(modes[0], MN[modes[0]]), notes)}" + (f"<div class='pl-tabs' role='group' aria-label='Mode'>{tabs}</div>" if tabs else "") + f"{panes}</div>")

# ---------------------------------------------------------------- With & Against
W: dict = {}
side = {r.match_id: (r.team, r.result == "W") for r in me.itertuples()}
for r in e.pm[e.pm.match_id.isin(side) & (e.pm.player != who)].itertuples():
    t, w = side[r.match_id]
    W.setdefault(r.player, [0, 0, 0, 0])[(0 if r.team == t else 2) + (not w)] += 1
if W:
    LEAST, EVEN = 3, 6             # maps together (or apart) before a share is counted, and how many wins and losses each starts out with, so 3–8 says more than 2–6 (Wrapped's picks come out the same)
    lean = lambda a, b: (a + EVEN) / (a + b + 2 * EVEN)  # noqa: E731

    def only(k, f):
        """Who they do best with (or worst against), if one person has it to themselves."""
        s = {p: round(lean(v[k], v[k + 1]), 6) for p, v in W.items() if v[k] + v[k + 1] >= LEAST}
        top = [p for p, x in s.items() if x == f(s.values())]
        return top[0] if len(s) > 1 and len(top) == 1 else None
    good, bad = only(0, max), only(2, min)

    def cell(p, a, b, mine):
        if not a + b:
            return "<div class='c no'><b>—</b></div>"
        s = a / (a + b); c = " few" if a + b < LEAST else " hi" if mine and p == good else " lo" if not mine and p == bad else ""
        return f"<div class='c{c}'><b>{a}{EN}{b}</b><span class='bar'><i style='width:{100 * s:.0f}%'></i></span><span>{ui.pct(s)}</span></div>"
    who_with = sorted(W.items(), key=lambda x: (-sum(x[1]), x[0]))
    hd = "<div class='pl-wa h{}'><span></span><span>Same team</span><span>Other team</span></div>"
    keys = "".join(key(c, t).replace("<span>", "<span class='cb-tap' tabindex='0'>").replace("</span>", ui.tip(ui.title(t), "By share of maps won, from 3 maps on. More maps count for more: 3–8 says more than 2–6.", align="l") + "</span>")
                   for c, t, on in (("blue", "Best with", good), ("rust", "Worst against", bad)) if on) + (f"<span>Faded: Under {LEAST} maps</span>" if any(0 < v[k] + v[k + 1] < LEAST for v in W.values() for k in (0, 2)) else "")
    ui.html(f"<div class='pl pl-wag'>{head('With & Against'.replace('&', '&amp;'), '<span>Map record</span>')}<div class='pl-wg'>{hd.format('')}{hd.format(' x2') if len(W) > 1 else ''}"
            + "".join(f"<div class='pl-wa'><strong data-sc>{p}</strong>{cell(p, *v[:2], True)}{cell(p, *v[2:], False)}</div>" for p, v in who_with)
            + f"</div><div class='pl-lead'><div class='pl-key'>{keys}</div><a {link('opp').format('pl-btn')}>{'Kills Against Each Opponent' if films else 'Teammates &amp; Opponents in Visualizations'}{ARROW}</a></div></div>")

# ---------------------------------------------------------------- On Film: what the VODs show about them, in brief
if films:
    VOD = FK.season_maps(page.title_id(season)); FK.learn_maps(VOD); at, ver = tuple(m["id"] for m in VOD), scout.version()
    b = scout.brief(at, f"{ver}|{data.version()}", VOD).get(who)
    if b:
        tag.markdown(f"<div class='cb pl'><div class='pl-who'><span class='pl-tag'>{b['tag']}</span><em data-sc>{b['quip']}</em></div></div>", unsafe_allow_html=True)
        small = ""
        if b["gun"]:
            gn, sh = b["gun"]
            small += (f"<div class='pl-cd'><div class='in'><div class='pl-gun'><span>Main gun<b data-sc>{FK.GUN_LABEL[gn]}</b>{ui.pct(sh)} of kills</span>{FK.gun_photo(gn, 50)}</div></div><a {link('guns').format('f')}>Weapon Identity{ARROW}</a></div>")
        turn = lambda i: (math.sin(i * math.pi / 3), -math.cos(i * math.pi / 3))  # noqa: E731
        pt = lambda i, f: f"{60 * f * turn(i)[0]:.1f},{60 * f * turn(i)[1]:.1f}"  # noqa: E731
        ring = lambda f: " ".join(pt(i, f) for i in range(6))  # noqa: E731
        names = ""
        for i, a in enumerate(b["axes"]):                      # (at the sides, two words are two lines)
            x, y = turn(i); w = a.split(" ") if i % 3 else [a]; end = "middle" if i % 3 == 0 else "start" if i < 3 else "end"
            names += "".join(f"<text x='{67 * x:.1f}' y='{(71 if i % 3 == 0 else 64) * y + 4 + 13 * (k - (len(w) - 1) / 2):.1f}' text-anchor='{end}' font-size='11.5' fill='var(--cb-muted)'>{t}</text>" for k, t in enumerate(w))
        shape = " ".join(pt(i, .12 + .88 * v) for i, v in enumerate(b["v"]))
        small += (f"<div class='pl-cd cb-tap'><div class='in'><div class='hd'><span>How they play</span></div><svg class='rad' viewBox='-114 -84 228 168' role='img' aria-label='How they play'><polygon points='{ring(1)}' fill='none' stroke='var(--cb-rule2)'/>"
                  f"<polygon points='{ring(.56)}' fill='none' stroke='var(--cb-steel)' stroke-dasharray='3 3'/><polygon points='{shape}' fill='var(--cb-blue)' fill-opacity='.25' stroke='var(--cb-blue)' stroke-width='1.6' stroke-linejoin='round'/>{names}</svg>"
                  + ui.tip("How They Play", *(f"{a}: {t}" for a, t in zip(b["axes"], scout.raw_text(b["raw"]))), "Dashed: the league's middle", align="l").join(("</div>", "")) + f"<a {link('scout').format('f')}>Scouting Report{ARROW}</a></div>")
        found = (scout.player_habits(who, at, ver, VOD, VOD) or scout.player_reads(who, at, ver, VOD, VOD))[:1]
        big = ""
        for f in found:
            how_many, fig, under = scout.finding(VOD, f, who, len(films), 290)
            big = (f"<div class='pl-cd'><div class='in'><div class='hd'><span>{f['title']}</span><span>{how_many}</span></div><div class='say' data-sc>{ui.title(f['text'], end=True)}</div><div class='sub'>{f['sub']}</div>"
                   f"<div class='fig'>{fig}</div>{under}</div><a {link('stand').format('f')}>What Stands Out on Film{ARROW}</a></div>")
        ui.html(FK.CM.CSS + f"<div class='pl pl-on'>{head('On Film', f'<span>From {len(films)} VOD' + ('' if len(films) == 1 else 's') + '</span>')}<div class='pl-fm{'' if big else ' solo'}'>{big}<div class='two'>{small}</div></div></div>")

    else:
        tag.empty()                                  # (the film has nobody by this name)

# ---------------------------------------------------------------- clips, and their maps as a file
def _clips(name):
    import yaml
    from cbl.config import ROOT
    try:
        cfg = yaml.safe_load((ROOT / "config" / "clips.yaml").read_text()) or {}
    except Exception:
        return []
    return [ROOT / "assets" / "clips" / f"{c}.mp4" for c in cfg.get(name, []) if (ROOT / "assets" / "clips" / f"{c}.mp4").exists()]


_cl = _clips(who)
with st.container(key="pl_end"):
    if _cl:
        ui.html(f"<div class='pl' style='margin-bottom:16px'>{head('Clips')}</div>")
    _csv = pm.drop(columns=["_id"], errors="ignore")
    _num = _csv.select_dtypes("number").columns      # round the numbers only (pandas warns when asked to round dates)
    _csv[_num] = _csv[_num].round(3)
    st.download_button(f"Download {who}'s Maps (CSV)", _csv.to_csv(index=False).encode(), f"{who.lower()}_maps.csv", "text/csv", key="pl_csv", on_click="ignore")
    for r0 in range(0, len(_cl), 3):
        cols = st.columns(3, gap="medium")
        for j, (col, f) in enumerate(zip(cols, _cl[r0:r0 + 3])):
            with col:
                with st.container(key=f"cbclip_{r0 + j}"):
                    st.video(str(f), autoplay=True, muted=True, loop=True)
