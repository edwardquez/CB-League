"""Figures you can play with, right on the page (cbl/ui/live.js does the work in the browser):
    race(): Standings' season, series by series.
    deck(): Records' fun facts, one at a time, each with its number drawn (shape()).
    guess(): the same facts with the name taken out: who is it?
Each is written as a plain figure that already reads, with its numbers beside it; the script takes it over."""
from __future__ import annotations

import html as _html
import json
import re

from cbl.ui import styles as ui


def theme() -> str:
    """The theme's colours as CSS variables, for a figure's own style attribute."""
    p = ui.pal()
    return "; ".join(f"--{k}:{p[k]}" for k in ("bg", "ink", "blue", "steel", "muted", "rule", "rule2", "track"))


def mount(kind: str, data, inside: str = "", key: str = "", cls: str = "") -> str:
    """The figure: `inside` is what shows without the script (which leaves it where it is, out of sight); data: what its kind
    reads. The script starts a figure over whenever its data or key changes."""
    d = "" if data is None else f" data-cbd='{_html.escape(json.dumps(data, separators=(',', ':'), ensure_ascii=False), quote=True)}'"
    return f"<div class='lv lvk-{kind} {cls}' data-sc data-nocu data-cbw='{kind}' data-cbk='{key or kind}'{d} style='{theme()}'>{inside}</div>"


RACE_CSS = """<style>
.lv[data-cbup] > .lv-plain { display: none; }
.lv { container-type: inline-size; color: var(--ink); font-variant-numeric: tabular-nums; }
.lv button { font: inherit; color: inherit; letter-spacing: inherit; background: transparent; border-radius: 0; cursor: pointer; }
.lv button:focus-visible, .lv input:focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
.lv-btn, .lv-pill { border: 1px solid var(--rule2); min-height: 42px; padding: 0 16px; font-size: 14px; display: inline-flex; align-items: center; justify-content: center; gap: 9px; white-space: nowrap; }
.lv-btn:hover, .lv-pill:hover { border-color: var(--ink); }
.lv-pill { min-height: 34px; padding: 0 12px; font-size: 13px; } .lv-pill.on { background: var(--ink); color: var(--bg); border-color: var(--ink); font-weight: 600; }
.lv-bar { display: flex; align-items: center; flex-wrap: wrap; gap: 12px 20px; margin-top: 20px; } .lv-bar .lv-btn { min-width: 180px; }
.lv-when { flex: 1 1 300px; min-width: 0; } .lv-when b { display: block; font-size: 16px; font-weight: 600; } .lv-when span { font-size: 13px; line-height: 1.5; color: var(--muted); }
.lv-race { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); grid-template-areas: "chart rows" "scrub key"; column-gap: 14px; margin-top: 18px; --rh: 56px; }
.lv-race.one { grid-template-columns: minmax(0, 1fr); grid-template-areas: "rows"; } .lv-race.one .lv-chart { display: none; }
.lv-chart { grid-area: chart; position: relative; height: calc(var(--rh) * var(--n)); padding: 0 0 0 11px; box-sizing: border-box; }
.lv-plot { position: relative; height: 100%; } .lv-plot svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
.lv-plot .tick { position: absolute; top: 0; bottom: 0; width: 1px; background: var(--steel); transform: translateX(-.5px); transition: opacity .3s; }
.lv-plot .dot { position: absolute; border-radius: 50%; transform: translate(-50%, -50%); border: 2px solid var(--bg); box-sizing: border-box; transition: top .45s, opacity .3s; }
.lv-ends { display: none; }
.lv-scrub { grid-area: scrub; padding: 8px 0 0; min-width: 0; }
.lv-scrub input { -webkit-appearance: none; appearance: none; display: block; width: calc(100% + 11px); height: 44px; margin: 0; background: none; cursor: pointer; }
.lv-scrub input::-webkit-slider-runnable-track { height: 4px; background: var(--rule2); } .lv-scrub input::-moz-range-track { height: 4px; background: var(--rule2); }
.lv-scrub input::-webkit-slider-thumb { -webkit-appearance: none; width: 22px; height: 22px; margin-top: -9px; border-radius: 50%; background: var(--ink); border: 3px solid var(--bg); box-shadow: 0 0 0 1px var(--ink); }
.lv-scrub input::-moz-range-thumb { width: 16px; height: 16px; border-radius: 50%; background: var(--ink); border: 3px solid var(--bg); box-shadow: 0 0 0 1px var(--ink); }
.lv-scrub .nums { position: relative; height: 30px; margin: -4px 0 0 11px; }
.lv-scrub .nums button { position: absolute; top: 0; transform: translateX(-50%); min-width: 26px; height: 30px; padding: 0; border: 0; font-size: 12px; color: var(--muted); } .lv-scrub .nums button.on { color: var(--ink); font-weight: 700; }
.lv-scrub .nums.many button { min-width: 0; font-size: 11px; } .lv-scrub .nums.many button:not(.on):not(:nth-child(5n+1)) { visibility: hidden; }
.lv-rows { grid-area: rows; position: relative; height: calc(var(--rh) * var(--n)); overflow: hidden; }
.lv-row { position: absolute; left: 0; right: 0; top: 0; width: 100%; height: var(--rh); box-sizing: border-box; border: 0; border-bottom: 1px solid var(--rule) !important; padding: 0 10px 0 14px; text-align: left;
  display: grid; grid-template-columns: 26px 118px 34px minmax(0, 1fr) 74px; gap: 10px; align-items: center; transition: transform .5s cubic-bezier(.4, 0, .2, 1), background .2s; }
.lv-row:hover { background: color-mix(in srgb, var(--ink) 5%, transparent) !important; } .lv-row.on { background: color-mix(in srgb, var(--ink) 8%, transparent) !important; box-shadow: inset 3px 0 0 var(--e); }
.lv-row .rk { font-size: 24px; font-weight: 300; color: var(--muted); } .lv-row .rk.tie { font-size: 16px; font-weight: 400; white-space: nowrap; } .lv-row.first .rk, .lv-row.first .vl { color: var(--blue); }
.lv-row .nm { display: flex; flex-direction: column; font-size: 16px; line-height: 1.2; white-space: nowrap; min-width: 0; } .lv-row .nm b { font-weight: 600; overflow: hidden; text-overflow: ellipsis; } .lv-row .nm small { font-size: 12px; color: var(--muted); }
.lv-row .mv { font-size: 12px; font-weight: 600; text-align: center; white-space: nowrap; color: var(--muted); } .lv-row .mv.up { color: var(--blue); }
.lv-row .br { position: relative; height: 12px; background: var(--track); } .lv-row .br .z { position: absolute; top: -4px; bottom: -4px; width: 1px; background: var(--steel); } .lv-row .br .f { position: absolute; top: 0; bottom: 0; transition: left .5s, width .5s; }
.lv-row .vl { text-align: right; font-size: 20px; font-weight: 500; }
.lv-lab { font-size: 11px; font-weight: 600; letter-spacing: 1.4px; text-transform: uppercase; color: var(--muted); }
.lv-leads { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 10px; margin-top: 18px; }
.lv-note { font-size: 13px; line-height: 1.5; color: var(--muted); margin: 14px 0 0; }
.lv-sec { display: flex; justify-content: space-between; align-items: baseline; gap: 6px 16px; flex-wrap: wrap; border-bottom: 2px solid var(--ink); padding-bottom: 8px; margin-top: 44px; } .lv-sec .cb-h2 { margin: 0; font-weight: 300; font-size: 30px; letter-spacing: -.5px; line-height: 1.15; } .lv-sec > span { font-size: 13px; color: var(--muted); }
.lv-cmp { display: grid; grid-template-columns: 84px minmax(0, 1fr) 150px minmax(0, 1fr) 84px; gap: 14px; align-items: center; min-height: 46px; border-bottom: 1px solid var(--rule); }
.lv-cmp .cv { font-size: 20px; } .lv-cmp .cv.r { text-align: right; } .lv-cmp .cv.win { font-weight: 700; color: var(--blue); } .lv-cmp .cl { text-align: center; font-size: 14px; color: var(--muted); }
.lv-cmp .b1, .lv-cmp .b2 { display: flex; height: 12px; background: var(--track); } .lv-cmp .b1 { justify-content: flex-end; } .lv-cmp i { display: block; height: 100%; transition: width .5s; }
.lv.calm * { transition: none !important; }
@container (max-width: 820px) { .lv-row { grid-template-columns: 24px 100px 30px minmax(0, 1fr) 66px; gap: 8px; padding: 0 6px 0 10px; } .lv-row .vl { font-size: 18px; } }
@container (max-width: 700px) {
  .lv-race { grid-template-columns: minmax(0, 1fr); grid-template-areas: "scrub" "rows" "chart"; --rh: 54px; }
  .lv-scrub { padding: 0 0 6px; border-bottom: 1px solid var(--rule); } .lv-scrub input { width: 100%; } .lv-scrub .nums { margin: -4px 11px 0; }
  .lv-chart { --rh: 30px; margin-top: 26px; padding: 0 74px 0 8px; } .lv-ends { display: block; position: absolute; right: 0; top: 0; width: 64px; height: 100%; } .lv-ends span { position: absolute; left: 0; transform: translateY(-50%); font-size: 13px; transition: top .45s; }
  .lv-row { padding: 0 4px 0 8px; grid-template-columns: 20px 86px 28px minmax(0, 1fr) 64px; gap: 8px; } .lv-row .nm { font-size: 15px; }
  .lv-bar .lv-btn { width: 100%; }
  .lv-cmp { grid-template-columns: 56px minmax(0, 1fr) 92px minmax(0, 1fr) 56px; gap: 8px; } .lv-cmp .cv { font-size: 16px; } .lv-cmp .cl { font-size: 12.5px; }
}
</style>"""


def race(data: dict, inside: str, key: str = "race") -> str:
    """Standings, series by series. data: {season, players, steps: [{n, full, d, A, B, a, b, win}], stats: {stat: {l, f, low}},
    stat, snaps: [{player: {stat: value}}], cmp: [stats], sel: [two players], least: maps for a real sample}."""
    return RACE_CSS + mount("race", data, f"<div class='lv-plain'>{inside}</div>", key)


# ---------------------------------------------------------------- fun facts
SHAPE_CSS = """<style>
.fs { display: flex; flex-wrap: wrap; gap: 5px; align-items: center; margin-top: 18px; max-width: 560px; } .fs i { display: block; }
.fs.pip i { width: 15px; height: 15px; border-radius: 50%; box-sizing: border-box; border: 2px solid var(--a); } .fs.pip i.f { background: var(--a); } .fs.pip i.l { border-color: var(--b); } .fs.pip.many { gap: 4px; } .fs.pip.many i { width: 10px; height: 10px; }
.fs.pct { display: block; height: 16px; background: var(--c); } .fs.pct i { height: 100%; background: var(--a); }
.fs.two { gap: 3px; flex-wrap: nowrap; } .fs.two i { height: 16px; background: var(--a); } .fs.two i + i { background: var(--b); }
.fs.up { align-items: flex-end; gap: 8px; height: 84px; flex-wrap: nowrap; } .fs.up span { display: flex; flex-direction: column; justify-content: flex-end; align-items: center; gap: 4px; height: 100%; font-size: 12px; } .fs.up i { width: 44px; background: var(--b); } .fs.up span:last-child i { background: var(--a); }
.fs.small { margin-top: 12px; max-width: 220px; } .fs.small.pip { gap: 3px; } .fs.small.pip i { width: 8px; height: 8px; border-width: 1.5px; } .fs.small.pct, .fs.small.two i { height: 8px; } .fs.small.up { height: 48px; } .fs.small.up i { width: 26px; } .fs.small.up span { font-size: 10.5px; }
.on .fs i, .fs.small i { animation: fs-in .4s cubic-bezier(.2, .8, .3, 1.2) backwards; animation-delay: calc(var(--i, 0) * 28ms + .12s); } .fs.pct i, .fs.two i { transform-origin: left; } .on .fs.pct i, .on .fs.two i, .fs.small.pct i, .fs.small.two i { animation-name: fs-x; animation-duration: .9s; } .on .fs.up i, .fs.small.up i { transform-origin: bottom; animation-name: fs-y; animation-delay: calc(var(--i) * 140ms + .1s); }
@keyframes fs-in { from { opacity: 0; transform: scale(.2); } } @keyframes fs-x { from { transform: scaleX(0); } } @keyframes fs-y { from { transform: scaleY(0); } }
@media (prefers-reduced-motion: reduce) { .fs i { animation: none !important; } }
</style>"""


def shape(big: str, small: bool = False) -> str:
    """A fact's number, drawn: "14 for 14" as fourteen dots, "10–2" as wins and losses, "51%" as a bar, "0.56 → 0.69 → 0.80" as
    steps going up. "" when it's just a number."""
    p = ui.pal()
    at = f"style='--a:{p['blue']}; --b:{p['steel']}; --c:{p['track']}'"
    cls = "fs small" if small else "fs"

    def pips(k: int, n: int) -> str:
        return f"<div class='{cls} pip{' many' if n > 24 else ''}' {at}>" + "".join(f"<i class='{'f' if i < k else 'l'}' style='--i:{min(i, 40)}'></i>" for i in range(n)) + "</div>"
    steps = [float(x) for x in re.findall(r"\d+\.\d+", big)] if "→" in big else []
    if len(steps) >= 2:
        top = max(steps)
        return f"<div class='{cls} up' {at}>" + "".join(f"<span><b style='font-weight:600'>{v:.2f}</b><i style='height:{(28 if small else 58) * v / top:.0f}px; --i:{i}'></i></span>" for i, v in enumerate(steps)) + "</div>"
    m = re.search(r"\b(\d+) (?:for|of) (\d+)\b", big)
    if m and 0 < int(m[2]) <= 60 and int(m[1]) <= int(m[2]):
        return pips(int(m[1]), int(m[2]))
    m = re.search(r"(?<![\d.])(\d+)%", big)
    if m and int(m[1]) <= 100:
        return f"<div class='{cls} pct' {at}><i style='width:{m[1]}%'></i></div>"
    m = re.search(r"(?<![\d.])(\d+)[–-](\d+)(?![\d.])", big)
    if m:
        a, b = int(m[1]), int(m[2])
        if 0 < a + b <= 50:
            return pips(a, a + b)
        if a + b:
            return f"<div class='{cls} two' {at}><i style='flex:{a} 1 0'></i><i style='flex:{b} 1 0'></i></div>"
    m = re.match(r"(\d+)-Map (?:Winning|Losing) Streak", big)
    if m and int(m[1]) <= 40:
        return pips(int(m[1]) if "Winning" in big else 0, int(m[1]))
    return ""


DECK_CSS = SHAPE_CSS + """<style>
.fd { position: relative; margin-top: 18px; border: 1px solid var(--rule2); overflow: hidden; }
.fd-card { display: none; position: relative; box-sizing: border-box; min-height: 330px; padding: 30px 34px 26px; } .fd-card:first-child, .live .fd-card.on { display: flex; flex-direction: column; justify-content: center; } .live .fd-card:not(.on) { display: none; }
.live .fd-card.on > * { animation: fd-in .5s cubic-bezier(.2, .7, .3, 1) backwards; } .live .fd-card.on > :nth-child(3) { animation-delay: .06s; } .live .fd-card.on > :nth-child(4) { animation-delay: .12s; } .live .fd-card.on > :nth-child(5) { animation-delay: .18s; }
@keyframes fd-in { from { opacity: 0; transform: translateX(26px); } }
.fd-ph { position: absolute; top: 0; right: 0; bottom: 0; width: 44%; } .fd-ph img { width: 100%; height: 100%; object-fit: cover; display: block; -webkit-mask-image: linear-gradient(90deg, transparent, #000 75%); mask-image: linear-gradient(90deg, transparent, #000 75%); }
.fd-k { font-size: 12px; font-weight: 600; letter-spacing: 1.6px; text-transform: uppercase; color: var(--muted); display: flex; gap: 10px; align-items: center; position: relative; } .fd-k b { font-size: 10px; letter-spacing: .8px; color: var(--bg); background: var(--blue); padding: 2px 6px; }
.fd-b { font-size: 60px; font-weight: 250; line-height: 1.06; letter-spacing: -1.6px; margin-top: 12px; text-wrap: balance; position: relative; max-width: 78%; } .fd-l { font-size: 17px; line-height: 1.5; color: var(--muted); margin-top: 16px; position: relative; max-width: 62%; text-wrap: pretty; }
.fd-bar { display: flex; align-items: center; gap: 8px; border-top: 1px solid var(--rule2); padding: 10px 12px; } .live + .none, .fd:not(.live) .fd-bar { display: none; }
.fd-bar button { min-height: 38px; padding: 0 14px; font-size: 14px; border: 1px solid var(--rule2); } .fd-bar button:hover { border-color: var(--ink); } .fd-bar .fd-any { margin-left: auto; }
.fd-tabs { display: flex; gap: 4px; flex: 1 1 auto; min-width: 0; margin: 0 8px; } .fd-tabs button.fd-t { position: relative; flex: 1 1 0; min-width: 0; min-height: 30px; padding: 0; border: 0; } .fd-t::before { content: ''; position: absolute; left: 0; right: 0; top: 50%; height: 4px; margin-top: -2px; background: var(--rule2); transition: background .2s; } .fd-t.on::before { background: var(--ink); } .fd-t:hover::before { background: var(--steel); }
.fd-run { position: absolute; left: 0; right: 0; bottom: 0; height: 2px; } .fd-run i { display: block; height: 100%; width: 0; background: var(--blue); }
@container (max-width: 640px) {
  .fd-card { min-height: 380px; padding: 24px 18px 22px; justify-content: flex-end !important; } .fd-ph { left: 0; width: 100%; bottom: auto; height: 170px; } .fd-ph img { -webkit-mask-image: linear-gradient(180deg, #000 30%, transparent); mask-image: linear-gradient(180deg, #000 30%, transparent); }
  .fd-b { font-size: 42px; max-width: none; letter-spacing: -1px; } .fd-l { max-width: none; font-size: 15.5px; } .fd-bar { flex-wrap: wrap; gap: 8px; } .fd-tabs { flex: 1 0 100%; order: -1; margin: 0; } .fd-bar button:not(.fd-t) { flex: 1 1 0; padding: 0 6px; white-space: nowrap; } .fd-bar .fd-prev, .fd-bar .fd-next { flex: 0 0 48px !important; }
}
</style>"""


def deck(slides: list[dict], key: str = "facts") -> str:
    """Facts one at a time, big: slides [{title, big, line (HTML), new, vis (shape()), img}]."""
    esc = lambda t: ui.title(_html.escape(str(t), quote=True))  # noqa: E731
    cards = "".join(f"<div class='fd-card'>" + (f"<span class='fd-ph'><img src='{q['img']}' alt=''></span>" if q.get("img") else "<span class='fd-ph'></span>")
                    + f"<div class='fd-k'>{esc(q['title'])}{'<b>New</b>' if q.get('new') else ''}</div><div class='fd-b' data-n='{esc(q['big'])}'>{esc(q['big'])}</div>{q['vis'] or '<span></span>'}<div class='fd-l'>{ui.title(q['line'], end=True)}</div></div>" for q in slides)
    bar = ("<div class='fd-bar'><button type='button' class='fd-prev' aria-label='The one before'>←</button><button type='button' class='fd-next' aria-label='The next one'>→</button><div class='fd-tabs'>"
           + "".join(f"<button type='button' class='fd-t' aria-label='{esc(q['title'])}'></button>" for q in slides) + "</div><button type='button' class='fd-go'>Pause</button><button type='button' class='fd-any'>Surprise Me</button></div>")
    return RACE_CSS + DECK_CSS + mount("deck", [q["title"] + q["big"] for q in slides], f"<div class='fd'><div class='fd-set'>{cards}</div>{bar}<div class='fd-run'><i></i></div></div>", key)


GUESS_CSS = """<style>
.gs { margin-top: 16px; } .gs-q { min-height: 128px; } .gs-t { font-size: 11px; font-weight: 600; letter-spacing: 1.6px; text-transform: uppercase; color: var(--muted); }
.gs-b { font-size: 34px; font-weight: 300; line-height: 1.15; letter-spacing: -.5px; margin-top: 8px; text-wrap: balance; } .gs-l { font-size: 16px; line-height: 1.5; color: var(--muted); margin-top: 8px; text-wrap: pretty; }
.gs mark { background: var(--ink); color: transparent; padding: 0 .1em; user-select: none; } .gs mark.shown { background: transparent; color: var(--blue); font-weight: 600; transition: color .3s, background .3s; }
.gs-a { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 18px; } .gs-a button { min-height: 44px; padding: 0 18px; font-size: 15px; border: 1px solid var(--rule2); } .gs-a button:hover:not(:disabled) { border-color: var(--ink); } .gs-a button:disabled { cursor: default; opacity: .5; }
.gs-a button.yes { background: var(--blue); color: var(--bg); border-color: var(--blue); opacity: 1; font-weight: 600; animation: gs-pop .35s; } .gs-a button.no { text-decoration: line-through; opacity: .75; animation: gs-shake .35s; }
@keyframes gs-pop { 40% { transform: scale(1.09); } } @keyframes gs-shake { 25% { transform: translateX(-5px); } 75% { transform: translateX(5px); } }
.gs-f { display: flex; align-items: center; flex-wrap: wrap; gap: 10px 18px; margin-top: 16px; min-height: 42px; font-size: 14px; color: var(--muted); } .gs-f b { color: var(--ink); font-weight: 600; } .gs-f button { margin-left: auto; }
@container (max-width: 640px) { .gs-b { font-size: 28px; } .gs-a button { flex: 1 1 28%; padding: 0 8px; } }
@media (prefers-reduced-motion: reduce) { .gs * { animation: none !important; } }
</style>"""


def guess(facts: list[dict], players: list[str], key: str = "guess") -> str:
    """Who is it? facts: [{t, b, l, a}]: a fact's title, number and line, and the one player it's about."""
    return RACE_CSS + GUESS_CSS + mount("guess", {"facts": [{k: ui.title(v) if k in "tbl" else v for k, v in q.items()} for q in facts], "players": players}, "", key)
