"""The Tournaments page's pictures: the event's title strip, the bracket as one drawing, a match's board, and the duos."""
from __future__ import annotations

import re
from html import escape

from cbl import tourney as T
from cbl.ui import map_entry as me, styles as ui

CH, GY, LANE = 98, 24, 40          # a match card's height, the space between two, and the room a bracket's title takes
SHORT, MODEN = me.SHORT, me.MODEN


def css() -> str:
    return f"""<style>
.tv-ev {{ display:grid; grid-template-columns:minmax(0,1fr) auto; gap:18px 40px; align-items:end; margin-top:14px; }}
.tv-name {{ font-weight:300; font-size:clamp(34px, 4.2vw, 52px); line-height:1.04; letter-spacing:-.8px; }}
.st-key-tn_lock {{ max-width:460px; margin-top:22px; }}
[class*="st-key-tn_row_"] {{ border-bottom:1px solid {ui.RULE}; padding:4px 0 10px; }} [class*="st-key-tn_row_"] [data-testid="stMarkdownContainer"] {{ margin-bottom:0 !important; }}
.tv-prog {{ display:flex; gap:4px; height:6px; }} .tv-prog span {{ flex:1 1 0; background:{ui.TRACK}; }}
.tv-prog .on {{ background:{ui.INK}; }} .tv-prog .now {{ background:{ui.BLUE}; animation:tvBeat 1.8s ease-in-out infinite; }}
@keyframes tvBeat {{ 50% {{ opacity:.35; }} }}
.tv-dot {{ display:inline-block; width:7px; height:7px; border-radius:50%; background:{ui.BLUE}; margin-right:7px; vertical-align:1px; animation:tvBeat 1.8s ease-in-out infinite; }}
.tv-wrap {{ overflow-x:auto; margin-top:28px; padding:2px; scrollbar-width:thin; }}
.tv-br {{ position:relative; width:100%; height:calc(var(--h) * var(--k, 1) * 1px); }}
.tv-br svg {{ position:absolute; inset:0; width:100%; height:100%; overflow:visible; }}
.tv-br svg path {{ fill:none; vector-effect:non-scaling-stroke; animation:tvDraw .7s ease calc(var(--st) * .55s + .1s) backwards; transition:opacity .35s; }}
@keyframes tvDraw {{ from {{ stroke-dasharray:1 3; stroke-dashoffset:1; }} to {{ stroke-dasharray:1 3; stroke-dashoffset:0; }} }}
.tv-lane {{ position:absolute; left:0; right:0; font-size:12px; font-weight:600; letter-spacing:1.6px; line-height:1.3; text-transform:uppercase; color:{ui.INK}; border-bottom:1px solid {ui.RULE2}; padding-bottom:7px; white-space:nowrap; }}
.tv-lane.gf {{ border-bottom-color:{ui.INK}; }}
.tv-rd {{ position:absolute; font-size:12px; line-height:1.3; color:{ui.MUTED}; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
a.tv-c {{ position:absolute; display:flex; flex-direction:column; box-sizing:border-box; border:1px solid {ui.RULE2}; background:{ui.PANEL}; color:{ui.INK} !important; text-decoration:none !important; container:tvcard / inline-size;
  transition:border-color .2s, transform .2s, opacity .35s; animation:tvIn .5s ease calc(var(--st) * .55s) backwards; }}
a.tv-c.flat {{ position:relative; height:{CH}px; }} .tv-gd {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(min(210px, 100%), 1fr)); gap:14px; }}
@keyframes tvIn {{ from {{ opacity:0; transform:translateY(8px); }} }}
a.tv-c:hover {{ border-color:{ui.INK}; transform:translateY(-2px); }} a.tv-c:focus-visible {{ outline:2px solid {ui.INK}; outline-offset:2px; }}
a.tv-c.live {{ border-color:{ui.BLUE}; }} a.tv-c.if {{ border-style:dashed; background:transparent; }}
.tv-r {{ flex:1 1 34px; min-height:0; display:grid; grid-template-columns:4px 16px minmax(0,1fr) auto; align-items:center; gap:8px; padding-right:12px; }}
.tv-r + .tv-r {{ border-top:1px solid {ui.RULE}; }}
.tv-r i {{ align-self:stretch; }} .tv-r small {{ font-size:11px; color:{ui.MUTED}; }}
.tv-r b {{ font-weight:400; font-size:14.5px; line-height:1.2; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }} .tv-r em {{ font-style:normal; font-size:16px; line-height:1; }}
.tv-r .ni, .tv-ch .ni, .tv-r .xs {{ display:none; }}
.tv-r.w b, .tv-r.w em {{ font-weight:600; }} .tv-r.l b, .tv-r.l em {{ color:{ui.MUTED}; }}
.tv-f {{ flex:0 1 28px; min-height:0; display:flex; justify-content:space-between; align-items:center; gap:8px; padding:0 12px; font-size:11.5px; line-height:1; color:{ui.MUTED}; border-top:1px solid {ui.RULE}; box-sizing:border-box; white-space:nowrap; }}
a.live .tv-f .st {{ color:{ui.BLUE}; font-weight:600; }} .tv-f .pp {{ display:inline-flex; gap:10px; align-items:center; min-width:0; }}
.tv-pp {{ display:inline-flex; gap:4px; flex:0 1 auto; min-width:0; }} .tv-pp span {{ flex:0 1 14px; width:14px; min-width:3px; height:6px; box-sizing:border-box; }}
.tv-ch {{ position:absolute; box-sizing:border-box; display:flex; flex-direction:column; justify-content:center; padding:0 18px; border-left:3px solid {ui.INK}; overflow:hidden; container:tvcard / inline-size; animation:tvIn .7s ease calc(var(--st) * .55s) backwards; transition:opacity .35s; }}
.tv-rd .ls {{ display:none; }} .tv-ch .k {{ white-space:nowrap; font-size:12px; font-weight:600; letter-spacing:1.5px; text-transform:uppercase; color:{ui.MUTED}; }} .tv-ch .v {{ font-size:26px; font-weight:300; line-height:1.15; margin-top:5px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
/* a card says less as it gets narrower: first the seed and the match length go, then the word under the score, last the full names */
@container tvcard (max-width:185px) {{ .tv-r {{ grid-template-columns:4px minmax(0,1fr) auto; gap:7px; padding-right:9px; }} .tv-r small, .tv-f .bo, .tv-r .xf {{ display:none; }} .tv-r .xs {{ display:inline; }} .tv-r b {{ font-size:13.5px; }} .tv-r em {{ font-size:15px; }} .tv-f {{ padding:0 9px 0 11px; }} .tv-ch .v {{ font-size:19px; }} }}
@container tvcard (max-width:135px) {{ .tv-r {{ gap:6px; padding-right:7px; }} .tv-r b {{ font-size:12.5px; letter-spacing:-.1px; }} .tv-r em {{ font-size:14px; }} .tv-f {{ font-size:10.5px; padding:0 7px 0 10px; gap:5px; }} .tv-pp {{ gap:3px; }} .tv-pp span {{ flex-basis:10px; width:10px; height:5px; }} .tv-dot {{ margin-right:4px; }}
  .tv-ch .k {{ font-size:10.5px; letter-spacing:1px; }} .tv-ch .v {{ font-size:16px; font-weight:400; }} }}
@container tvcard (max-width:92px) {{ .tv-r {{ grid-template-columns:3px minmax(0,1fr) auto; gap:4px; padding-right:4px; }} .tv-r b {{ font-size:11.5px; letter-spacing:-.25px; }} .tv-r em {{ font-size:12.5px; }} .tv-f {{ justify-content:center; padding:0 4px; }} .tv-f .st {{ display:none; }} a.live .tv-f .st {{ display:inline; }} .tv-pp span {{ flex-basis:8px; width:8px; }}
  .tv-r .nf, .tv-ch .nf {{ display:none; }} .tv-r .ni, .tv-ch .ni {{ display:inline; }} .tv-ch .k {{ font-size:9px; letter-spacing:0; margin-left:-12px; }} .tv-ch .v {{ font-size:13px; font-weight:600; margin-left:-12px; margin-right:-14px; }} }}
.tv-fl {{ display:flex; flex-wrap:wrap; max-width:100%; }} .tv-fl label {{ position:relative; cursor:pointer; margin:0 -1px -1px 0; }} .tv-fl input {{ position:absolute; opacity:0; inset:0; width:100%; height:100%; margin:0; cursor:pointer; }}
.tv-fl span {{ display:flex; align-items:center; gap:8px; padding:9px 15px; font-size:14px; line-height:1.4; border:1px solid {ui.RULE2}; background:{ui.BG}; color:{ui.INK}; transition:background .15s; }} .tv-fl i {{ flex:none; width:8px; height:8px; }}
.tv-fl label:hover span {{ border-color:{ui.INK}; position:relative; }} .tv-fl input:focus-visible + span {{ outline:2px solid {ui.INK}; outline-offset:2px; position:relative; }}
.tv-fl input:checked + span, .tv-fl:not(:has(input:checked)) .all span {{ background:{ui.INK}; color:{ui.BG}; border-color:{ui.INK}; font-weight:600; }}
.tv-hd {{ display:flex; justify-content:space-between; gap:12px; padding-bottom:9px; border-bottom:1px solid {ui.RULE2}; font-size:12px; font-weight:600; letter-spacing:1.5px; text-transform:uppercase; }}
.tv-hd .st {{ color:{ui.MUTED}; white-space:nowrap; }}
.tv-vs {{ display:grid; grid-template-columns:minmax(0,1fr) auto minmax(0,1fr); gap:8px 26px; align-items:center; margin:16px 0 18px; }}
.tv-vs .n {{ font-size:clamp(18px, 2vw, 24px); font-weight:300; line-height:1.15; }} .tv-vs .s {{ font-size:42px; font-weight:300; line-height:1; letter-spacing:-1px; white-space:nowrap; }}
.tv-vs .u {{ font-size:12px; color:{ui.MUTED}; margin-top:3px; }}
.tv-ms {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(150px,1fr)); gap:8px; }}
.tv-m {{ position:relative; display:block; min-width:0; height:84px; overflow:hidden; container-type:inline-size; color:#F4F6F2 !important; text-decoration:none !important; }}
a.tv-m:hover .g {{ opacity:.82; }} .tv-m.sel {{ outline:2px solid {ui.INK}; outline-offset:2px; }} a.tv-m:focus-visible {{ outline:2px solid {ui.BLUE}; outline-offset:2px; }}
.tv-m .p {{ position:absolute; inset:0; }} .tv-m .p img {{ width:100% !important; height:100%; object-fit:cover; aspect-ratio:auto !important; transition:transform .8s cubic-bezier(.16,.8,.2,1); }}
a.tv-m:hover .p img {{ transform:scale(1.05); }}
.tv-m .g {{ position:absolute; inset:0; background:linear-gradient(180deg, rgba(8,13,26,.46) 0%, rgba(8,13,26,.62) 40%, rgba(8,13,26,.90) 100%); transition:opacity .2s; }}
.tv-m .t {{ position:absolute; left:12px; right:12px; bottom:10px; }} .tv-m .k {{ display:flex; justify-content:space-between; gap:10px; font-size:11.5px; white-space:nowrap; opacity:.88; }}
.tv-m .z {{ display:flex; justify-content:space-between; align-items:baseline; gap:8px; margin-top:3px; }} .tv-m .q {{ font-size:17px; line-height:1.2; min-width:0; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
@container (max-width:215px) {{ .tv-m .k .w {{ display:none; }} }} @container (max-width:176px) {{ .tv-m .t {{ left:10px; right:10px; }} .tv-m .z {{ gap:6px; }} .tv-m .q {{ font-size:14.5px; }} .tv-m .z .cbn {{ font-size:14px !important; }} }} @container (max-width:158px) {{ .tv-m .t {{ left:9px; right:8px; bottom:8px; }} .tv-m .k {{ font-size:11px; }} .tv-m .z {{ display:block; margin-top:1px; }} .tv-m .q {{ font-size:15px; }} }}
.tv-m .e {{ position:absolute; left:0; right:0; top:0; height:4px; }} .tv-m.off .p img {{ filter:grayscale(.85); }} .tv-m.off .t {{ opacity:.72; }}
.tv-m .v {{ position:absolute; top:11px; right:10px; display:flex; align-items:center; gap:5px; padding:2px 7px 2px 6px; font-size:11px; font-weight:600; line-height:1.35; background:rgba(8,13,26,.62); border:1px solid rgba(244,246,242,.55); }}
.tv-m .v::before {{ content:""; border-left:7px solid currentColor; border-top:4.5px solid transparent; border-bottom:4.5px solid transparent; }} a.tv-m:hover .v {{ background:#F4F6F2; color:#0B1428; }}
.tv-m.all .p, .tv-m.all .e {{ display:flex; gap:2px; }} .tv-m.all .p > div {{ flex:1 1 0; min-width:0; overflow:hidden; }} .tv-m.all .e i {{ flex:1 1 0; }}
.tn-kp {{ display:grid; grid-template-columns:repeat(4, minmax(0,1fr)); gap:22px 32px; margin:6px 0 0; }}
.tv-ms.pick .tv-m:not(.sel) .g {{ opacity:.96; }}
.tv-li {{ position:relative; padding:16px 0 18px; border-bottom:1px solid {ui.RULE}; color:{ui.INK}; }} .tv-li .in {{ display:grid; grid-template-columns:150px minmax(0,1fr) 128px 16px; gap:8px 22px; align-items:center; margin-bottom:14px; }}
.tv-li a.whole {{ position:absolute; inset:0; z-index:1; }} .tv-li .tv-ms {{ position:relative; z-index:2; pointer-events:none; }} .tv-li a.tv-m {{ pointer-events:auto; }}
.tv-li:has(a.whole:hover) {{ background:color-mix(in srgb, {ui.INK} 5%, transparent); }} .tv-li:has(a.whole:hover) .go {{ color:{ui.INK} !important; }}
.tv-li .in .v {{ display:grid; grid-template-columns:minmax(0,1fr) auto minmax(0,1fr); gap:14px; align-items:center; font-size:16px; }} .tv-li .in .v .c {{ font-size:26px; font-weight:300; line-height:1; white-space:nowrap; }}
.tv-du {{ display:grid; grid-template-columns:minmax(0,1.25fr) repeat(4, minmax(0,1fr)); gap:0 22px; align-items:center; padding:16px 0; border-bottom:1px solid {ui.RULE}; }}
.tv-du .x {{ font-size:24px; font-weight:300; line-height:1; }} .tv-du .y {{ height:6px; background:{ui.TRACK}; margin-top:9px; }} .tv-du .y div {{ height:100%; }}
.tv-du .h {{ font-size:12px; color:{ui.MUTED}; }} .tv-du .ph {{ display:none; margin-bottom:6px; }}
.tv-ro {{ display:grid; grid-template-columns:minmax(0,1fr) repeat(var(--n), minmax(0,1.05fr)); gap:0 10px; align-items:stretch; padding:10px 0; border-bottom:1px solid {ui.RULE}; }}
.tv-ro.many {{ grid-template-columns:repeat(var(--n), minmax(0,1fr)); gap:9px 8px; padding:14px 0; }} .tv-ro.many > div:first-child {{ grid-column:1 / -1; }} .tv-ro.many .o {{ padding:7px 8px; }} .tv-ro.many .o div {{ white-space:normal; overflow:visible; line-height:1.3; }}
.tv-ro .o {{ padding:9px 12px; border-left:3px solid var(--c); font-size:13px; min-width:0; }} .tv-ro .o b {{ font-weight:600; }} .tv-ro .o div {{ color:{ui.MUTED}; font-size:12px; margin-top:2px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.tv-td {{ display:grid; grid-template-columns:200px minmax(0,1fr) auto; gap:3px 20px; align-items:baseline; padding:12px 0; border-bottom:1px solid {ui.RULE}; font-size:14px; }} .tv-td .s {{ font-size:12px; }}
@media (max-width:1000px) {{.tv-li .in {{ grid-template-columns:minmax(0,1fr) minmax(0,1fr); }} .tv-li .in .v {{ grid-column:1 / -1; grid-row:2; }} .tv-li .in .bk {{ text-align:right; }} .tv-li .go {{ display:none; }} }}
@media (max-width:640px) {{
  .tn-tight table {{ font-size:12.5px !important; }} .tn-tight th {{ padding:9px 3px !important; font-size:11px !important; }} .tn-tight td {{ padding:9px 3px !important; }}
  .tv-ev {{ grid-template-columns:minmax(0,1fr); margin-top:-12px; }}
  .tv-wrap {{ margin:22px -2px 0; }} .tv-br {{ --k:.86; }} .tv-lane {{ font-size:11px; letter-spacing:1.1px; }} .tv-lane.gf {{ letter-spacing:.5px; }} .tv-rd {{ font-size:11px; }}
  .tight .tv-lane.gf {{ font-size:9.5px; letter-spacing:0; }} .tight .tv-rd .lx {{ display:none; }} .tight .tv-rd .ls {{ display:inline; }}
  .tv-fl span {{ padding:8px 11px; font-size:13px; gap:7px; }} .tv-gd {{ grid-template-columns:repeat(2, minmax(0,1fr)); gap:10px; }} a.tv-c.flat {{ height:88px; }}
  .tv-hd {{ font-size:11px; letter-spacing:1.1px; }} .tv-vs {{ gap:6px 14px; margin:14px 0 16px; }} .tv-vs .s {{ font-size:36px; }} .tv-vs .n {{ font-size:17px; }}
  .tv-ms {{ grid-template-columns:repeat(3, minmax(0,1fr)); gap:6px; }} .tv-ms.pick {{ grid-template-columns:repeat(2, minmax(0,1fr)); }} .tv-m {{ height:104px; }} .tv-ms.pick .tv-m {{ height:78px; }} .tv-m .v {{ top:9px; right:7px; padding:2px 5px; }} .tv-m .t {{ left:9px; right:8px; bottom:9px; }} .tv-m .k {{ font-size:11px; }} .tv-m .z {{ display:block; }} .tv-m .q {{ font-size:15px; }}
  .tn-kp {{ grid-template-columns:repeat(2, minmax(0,1fr)); gap:18px 16px; }} .tn-kp .cbn {{ font-size:32px !important; }}
  .tv-du {{ grid-template-columns:repeat(2, minmax(0,1fr)); gap:14px 18px; }} .tv-du > div:first-child {{ grid-column:1 / -1; }} .tv-du.top {{ display:none; }} .tv-du .ph {{ display:block; }}
  .tv-ro, .tv-ro.many {{ grid-template-columns:repeat(2, minmax(0,1fr)); gap:8px; padding:14px 0; }} .tv-ro > div:first-child {{ grid-column:1 / -1; }} .tv-td {{ grid-template-columns:minmax(0,1fr); }}
  .tv-ho {{ grid-template-columns:96px minmax(0,1fr) !important; }}
}}
@media (prefers-reduced-motion:reduce) {{ .tv-prog .now, .tv-dot, .tv-br svg path, a.tv-c, .tv-ch {{ animation:none !important; }} }}
</style>"""


def need(m):
    return m["bo"] // 2 + 1


def pips(tour, m) -> str:
    """One bar a map, in the winner's color; the maps still to come are outlined."""
    r = tour.R[m["id"]]
    out = "".join(f"<span style='background:{tour.color.get(r['a'] if x['winner'] == 'A' else r['b'])}'></span>" for x in r["maps"])
    left = 0 if r["status"] == "done" else m["bo"] - len(r["maps"])
    return f"<span class='tv-pp'>{out}" + f"<span style='border:1px solid {ui.STEEL}'></span>" * left + "</span>"


def event(tour, fmt_date) -> str:
    """The tournament's title: its name, how far along it is, and who's playing now or who won it."""
    t = tour.t; R = tour.R
    ch = T.champion(t, R, tour.maps, tour.kd)
    main = [m for m in t["matches"] if (not m.get("if_needed") or R[m["id"]]["status"] in ("ready", "live", "done")) and R[m["id"]]["status"] not in ("bye", "skipped")]
    done = sum(R[m["id"]]["status"] == "done" for m in main); live = [m for m in main if R[m["id"]]["status"] == "live"]
    seg = "".join(f"<span class='{'on' if i < done else 'now' if i < done + len(live) else ''}'></span>" for i in range(len(main)))
    lab = f"font-size:12px; font-weight:600; letter-spacing:1.5px; text-transform:uppercase; color:{ui.MUTED}"
    if ch:
        c = tour.color[ch]
        right = f"<div class='cb-rise' style='border-left:3px solid {c}; padding:2px 0 4px 20px'><div style='{lab}'>Champion{'s' if t['size'] > 1 else ''}</div><div style='font-size:34px; font-weight:300; line-height:1.1; margin-top:6px; color:{c}'>{escape(tour.name(ch))}</div></div>"
    else:
        up = live[0]["id"] if live else (T.next_up(t, R) or [None])[0]; m = tour.ms.get(up)
        mid_ = f"<b style='font-weight:600'>{R[up]['wa']}–{R[up]['wb']}</b>" if live else "<span data-sc>vs</span>"
        right = ("" if not m else f"<div><div style='{lab}'>{'<span class=tv-dot></span>Live Now' if live else 'Up Next'}</div>"
                 f"<div style='font-size:18px; margin-top:6px'>{escape(m['label'])} · {escape(tour.side_name(m, 'a'))} {mid_} {escape(tour.side_name(m, 'b'))}</div></div>")
    return (f"<div class='tv-ev'><div style='align-self:end; font-size:15px; line-height:1.6'>{fmt_date(t.get('date'))} · {t['size']}v{t['size']} · {T.FORMATS[t['format']][0]}<div style='font-size:13px; color:{ui.MUTED}'>"
            f"{len(t['teams'])} teams · {done} of {len(main)} series played</div></div>{right}</div><div style='margin-top:20px'><div class='tv-prog'>{seg}</div></div>")


def _name(tour, tid) -> str:
    """A team's name, and a short form for a card too narrow for it: the players' initials, as on the app's charts (a team that
    picked its own name keeps it)."""
    tm = tour.teams[tid]; nm = tm["name"]; ps = tm["players"]
    if len(ps) > 1 and nm == " / ".join(ps):
        return f"<span class='nf'>{escape(nm)}</span><span class='ni' data-sc>{escape('/'.join(q[:2].upper() for q in ps))}</span>"
    return escape(nm)


def _tbd(tour, m, sd) -> str:
    """Who a side is waiting on, or just TBD on a card with no room to say it."""
    full = tour.side_name(m, sd)
    return escape(full) if full in ("Bye", "TBD") else f"<span class='xf'>{escape(full)}</span><span class='xs'>TBD</span>"


def _card(tour, m, key, style="", cls="") -> str:
    """One match: its two teams and score, a bar for each map in the winner's color. It drops what it has no room for (css)."""
    r = tour.R[m["id"]]; st_ = r["status"]; rows = ""
    for sd in ("a", "b"):
        tid = r[sd]; known = tid in tour.teams; won = st_ in ("done", "bye") and known and r["winner"] == tid; lost = st_ == "done" and not won
        sc = ("W" if won else "L") if r["manual"] else str(r["wa"] if sd == "a" else r["wb"]) if st_ in ("done", "live") else ""
        rows += (f"<div class='tv-r{' w' if won and st_ == 'done' else ' l' if lost or not known else ''}'><i style='background:{tour.color.get(tid, 'transparent')}'></i><small>{tour.seed_of(tid) if known else ''}</small>"
                 f"<b>{_name(tour, tid) if known else _tbd(tour, m, sd)}</b><em class='cbn'>{sc}</em></div>")
    foot = {"live": "<span class='tv-dot'></span>Live", "done": "Winner Only" if r["manual"] else "Final", "ready": "Ready", "waiting": "Waiting", "bye": "Bye", "skipped": "Not Needed"}[st_]
    if m.get("if_needed") and st_ in ("waiting", "ready"):
        foot = "Only if Needed"
    dash = m.get("if_needed") and st_ not in ("live", "done") or st_ == "bye"
    who = f"{m['label']}: {tour.side_name(m, 'a')} against {tour.side_name(m, 'b')}"
    return (f"<a href='#' aria-label='{escape(who, quote=True)}' class='tv-c tv-in{' live' if st_ == 'live' else ''}{' if' if dash else ''}{' ' + cls if cls else ''}{''.join(' tm-' + str(r[z]) for z in ('a', 'b') if r[z] in tour.teams)} cbgo {key}' style='{style}'>"
            f"{rows}<div class='tv-f'><span class='st'>{foot}</span><span class='pp'>{pips(tour, m) if st_ in ('live', 'done') and r['maps'] else ''}<span class='bo'>Bo{m['bo']}</span></span></div></a>")


def bracket(tour, prefix="", key=lambda mid: "", follow=True) -> str:
    """The whole bracket as one drawing: winners on top, losers under it, both running into the final. The line out of a finished
    match takes the winner's color, so a team's road can be read off the page. Everything is placed in shares of the drawing, so
    the same bracket fits a computer or a phone; the cards simplify themselves as they get narrower."""
    t = tour.t; R = tour.R
    by = lambda s: [m for m in t["matches"] if m["stage"] == prefix + s and not (R[m["id"]]["a"] == T.BYE and R[m["id"]]["b"] == T.BYE)]  # noqa: E731
    W, L, GF, GR, P3 = by("W"), by("L"), by("GF"), by("GR"), by("3P")
    wr, lr = sorted({m["round"] for m in W}), sorted({m["round"] for m in L})
    n = max(len(wr), len(lr)); ncol = max(n + (1 if GF else 0), 2)
    wc = {r: (round(i * (n - 1) / max(len(wr) - 1, 1)) if GF else i) for i, r in enumerate(wr)}
    lc = {r: i + n - len(lr) for i, r in enumerate(lr)}
    pos = {}; top0 = LANE + 26

    def lane(ms, rounds, col, top):
        ids = {m["id"] for m in ms}; low = top
        for ri, r in enumerate(rounds):
            for i, m in enumerate([m for m in ms if m["round"] == r]):
                f = [x["win"] for x in (m["a"], m["b"]) if x.get("win") in ids and x["win"] in pos]
                y = sum(pos[x][1] for x in f) / len(f) if ri and f else top + (CH + GY) * i
                pos[m["id"]] = (col[r], y); low = max(low, y + CH)
        return low
    end = lane(W, wr, wc, top0); l0 = end + LANE + 98
    end2 = lane(L, lr, lc, l0) if L else end
    last = W[-1]                                             # the match that decides it, and what goes under it
    if GF:
        a = pos[W[-1]["id"]][1]; b = pos[L[-1]["id"]][1] if L else a
        pos[GF[0]["id"]] = (ncol - 1, (a + b) / 2); last = GF[0]
    ch = T.champion(t, R, tour.maps, tour.kd) if last["id"] in R and R[last["id"]]["status"] == "done" else None
    c_, y_ = pos[last["id"]]; y_ += CH; under = []
    if GR and R[GR[0]["id"]]["status"] != "skipped":
        pos[GR[0]["id"]] = (c_, y_ + 40); under.append(("Bracket Reset", y_ + 16)); y_ += 40 + CH
    box = None
    if ch:
        box = y_ + 22; y_ = box + 88
    if P3:
        pos[P3[0]["id"]] = (c_, y_ + 46); under.append(("Third Place", y_ + 22)); y_ += 46 + CH
    H = max(end, end2, y_) + 6
    gap = {2: 6, 3: 4.6, 4: 3.6, 5: 3}.get(ncol, 2.4); cw = (100 - gap * (ncol - 1)) / ncol
    X = lambda c: c * (cw + gap)  # noqa: E731
    Y = lambda y: 100 * y / H  # noqa: E731
    stage = lambda m: n + (1 if m["stage"].endswith("GR") else 0) if m["stage"][len(prefix):] in ("GF", "GR", "3P") else pos[m["id"]][0] + (.5 if m["stage"].endswith("L") else 0)  # noqa: E731
    lines = cards = ""
    for m in t["matches"]:
        if m["id"] not in pos:
            continue
        if not m["stage"].endswith("GR"):
            for sd in ("a", "b"):
                src = m[sd].get("win")
                if src not in pos:
                    continue
                r = R[src]; on = r["winner"] in tour.teams; row = CH * .347
                x1, x2 = X(pos[src][0]) + cw, X(pos[m["id"]][0]); xm = x2 - gap / 2
                y1, y2 = pos[src][1] + row, pos[m["id"]][1] + row * (.5 if sd == "a" else 1.5)
                lines += (f"<path class='tv-in {'tm-' + r['winner'] if on else 'tm-no'}' pathLength='1' d='M{x1 * 10:.1f} {y1:.1f} H{xm * 10:.1f} V{y2:.1f} H{x2 * 10:.1f}' "
                          f"style='--st:{stage(m)}; stroke:{tour.color[r['winner']] if on else ui.STEEL}; stroke-width:{2.2 if on else 1.4}'/>")
        c, y = pos[m["id"]]
        cards += _card(tour, m, key(m["id"]), f"--st:{stage(m)}; left:{X(c):.3f}%; width:{cw:.3f}%; top:{Y(y):.3f}%; height:{Y(CH):.3f}%")
    if box is not None:
        cards += (f"<div class='tv-ch tv-in tm-{ch}' style='--st:{n + 1.4}; left:{X(c_):.3f}%; width:{cw:.3f}%; top:{Y(box):.3f}%; height:{Y(88):.3f}%; border-left-color:{tour.color[ch]}; background:{ui.mix(ui.PANEL, tour.color[ch], .12)}'>"
                  f"<div class='k'>Champion{'s' if t['size'] > 1 else ''}</div><div class='v' style='color:{tour.color[ch]}'>{_name(tour, ch)}</div></div>")
    side = 100 - X(n - 1) - cw if GF else 0
    head = f"<div class='tv-lane' style='top:0; right:{side:.3f}%'>{'Winners Bracket' if L else 'Bracket'}</div>"
    if L:
        head += f"<div class='tv-lane' style='top:{Y(l0 - LANE - 26):.3f}%; right:{side:.3f}%'>Losers Bracket</div>"
    lab = lambda txt, c, y: f"<div class='tv-rd' style='left:{X(c):.3f}%; width:{cw:.3f}%; top:{Y(y):.3f}%'>{escape(txt)}</div>"  # noqa: E731
    cut = lambda m: m["label"].replace("Winners ", "").replace("Losers ", "")  # noqa: E731
    head += "".join(lab(cut(next(m for m in W if m["round"] == r)), wc[r], top0 - 27) for r in wr) + "".join(lab(cut(next(m for m in L if m["round"] == r)), lc[r], l0 - 27) for r in lr)
    head += "".join(lab(txt, c_, y).replace("Bracket Reset", "<span class='lx'>Bracket Reset</span><span class='ls'>Reset</span>") for txt, y in under)
    if GF:
        head += f"<div class='tv-lane gf' style='left:{X(ncol - 1):.3f}%; top:{Y(pos[GF[0]['id']][1] - 42):.3f}%'>Grand Final</div>"
    draw = (f"<div class='tv-wrap'><div class='tv-br{' tight' if ncol > 4 else ''}' style='--h:{H:.0f}; min-width:{ncol * 62}px'>"
            f"<svg viewBox='0 0 1000 {H:.0f}' preserveAspectRatio='none' aria-hidden='true'>{lines}</svg>{head}{cards}</div></div>")
    return f"<div class='tv-bx'>{_follow(tour) if follow else ''}{draw}</div>"


def _follow(tour) -> str:
    """The row of teams over the bracket: pick one and everything but its road fades. It works in the page itself, without a rerun."""
    fl = "".join(f"<label class='{x}'><input type='radio' name='tvf' value='{x}'><span>{'Every Team' if x == 'all' else f'<i style=background:{tour.color[x]}></i>' + escape(tour.name(x))}</span></label>" for x in ["all", *tour.teams])
    fs = "".join(f".tv-bx:has(input[value='{x}']:checked) :is(a.tv-c, .tv-ch, path):not(.tm-{x}) {{ opacity:.15 !important; }}" for x in tour.teams)
    return f"<style>{fs}</style><div style='font-size:13px; color:{ui.MUTED}; margin-bottom:8px'>Follow a team</div><div class='tv-fl'>{fl}</div>"


def cards(tour, ms, key) -> str:
    """Matches outside a bracket (a round robin, a Swiss round), side by side."""
    return "<div class='tv-gd'>" + "".join(_card(tour, m, key(m["id"]), f"--st:{i * .25}", "flat") for i, m in enumerate(ms)) + "</div>"


def tiles(tour, m, sel=None, key=lambda i: "", vods=(), whole="") -> str:
    """A match's maps as a row of buttons, the ones with a video marked. whole: the key of the button for the series as a whole,
    which then comes first (a match's own page, where the row picks what shows under it)."""
    r = tour.R[m["id"]]; n_ = len(r["maps"])
    out = ""
    if whole:                       # the same kind of tile as its neighbours: a slice of every map, and who won each along the top
        cut = "".join(f"<div>{ui.img_tag(x['map'], 'card')}</div>" for x in r["maps"])
        won = "".join(f"<i style='background:{tour.color[r['a'] if x['winner'] == 'A' else r['b']]}'></i>" for x in r["maps"])
        out = (f"<a href='#' class='tv-m all{' sel' if sel == 'SERIES' else ''} cbgo {whole}'><div class='p'>{cut}</div><div class='g'></div><div class='e'>{won}</div>"
               f"<div class='t'><div class='k'><span>{n_} map{'s' if n_ != 1 else ''}</span></div><div class='z'><div class='q'>Whole series</div></div></div></a>")
    for i, x in enumerate(r["maps"]):
        w = r["a"] if x["winner"] == "A" else r["b"]; k_ = key(i)          # (None: nothing to open, the map just takes its place in the row)
        who = "" if isinstance(tour, League) else f"<span class='w'>{escape(tour.name(w))}</span>"
        out += (f"<{'div' if k_ is None else 'a href=#'} class='tv-m{' sel' if sel == x['_id'] else ''}{' off' if k_ is None else f' cbgo {k_}'}'><div class='p'>{ui.img_tag(x['map'], 'card')}</div><div class='g'></div><div class='e cb-gx' style='background:{tour.color[w]}; animation-delay:{.2 + i * .12:.2f}s'></div>"
                + ("<div class='v' data-sc>VOD</div>" if x["_id"] in vods else "") +
                f"<div class='t'><div class='k'><span>Map {x['map_no']} · {SHORT.get(x['mode'], x['mode'])}</span>{who}</div>"
                f"<div class='z'><div class='q'>{escape(x['map'])}</div><span class='cbn' style='font-size:15px; white-space:nowrap'>{x['score_a']}–{x['score_b']}</span></div></div></{'div' if k_ is None else 'a'}>")
    return f"<div class='tv-ms{' pick' if whole else ''}'>{out}</div>"


def board(tour, m, sel=None, key=lambda i: "", note="", vods=(), whole="") -> str:
    """One match: the two teams, the score between them, and its maps in order (see tiles)."""
    r = tour.R[m["id"]]; st_ = r["status"]

    def side(sd, align):
        tid = r[sd]; win = st_ == "done" and r["winner"] == tid
        sub = f"#{tour.seed_of(tid)} Seed" if tid in tour.teams else ""
        return (f"<div style='text-align:{align}'><div class='n' style='color:{tour.color.get(tid, ui.MUTED)}; font-weight:{500 if win else 300}'>{escape(tour.side_name(m, sd))}</div><div class='u'>{sub}</div></div>")
    score = (("W – L" if r["winner"] == r["a"] else "L – W") if r["manual"] else f"{r['wa']} – {r['wb']}") if st_ in ("live", "done") else "<span data-sc style='font-size:.42em; letter-spacing:0; position:relative; top:-13px'>vs</span>"
    state = {"live": f"<span style='color:{ui.BLUE}'><span class='tv-dot'></span>Live</span>", "done": "Final", "ready": "Ready to Play", "bye": "Bye", "skipped": "Not Needed"}.get(st_, "Waiting")
    ms = "" if not r["maps"] else tiles(tour, m, sel, key, vods, whole) if st_ in ("live", "done", "ready") else ""
    return (f"<div class='tv-bd'><div class='tv-hd'><span>{escape(m['label'])} · First to {need(m)}</span><span class='st'>{state}</span></div>"
            f"<div class='tv-vs'>{side('a', 'right')}<div class='s cbn'>{score}</div>{side('b', 'left')}</div>" + (f"<div style='font-size:13px; color:{ui.MUTED}; margin:-6px 0 {16 if ms else 0}px; text-align:center'>{note}</div>" if note else "") + f"{ms}</div>")


def match_row(tour, m, best, key="", map_key=lambda i: "", vods=(), when="Final") -> str:
    """One match in the list: the row opens the match, each map under it opens that map. when: said under its name once it's over."""
    r = tour.R[m["id"]]; aw = r["winner"] == r["a"]
    sc = ("W – L" if aw else "L – W") if r["manual"] else f"{r['wa']} – {r['wb']}"
    b = f"<div style='font-size:12px; color:{ui.MUTED}'>Best K/D</div><div style='font-size:14px; margin-top:2px'><b style='font-weight:600'>{escape(best[0])}</b> <span style='color:{ui.BLUE}; font-weight:600'>{best[1]:.2f}</span></div>" if best else ""
    live = r["status"] == "live"
    return (f"<div class='tv-li cb-rise'><a href='#' class='whole cbgo {key}' aria-label='Open {escape(tour.name(r['a']))} vs {escape(tour.name(r['b']))}'></a><div class='in'><div><div style='font-size:14px; font-weight:600'>{escape(m['label'])}</div><div style='font-size:12px; color:{ui.BLUE if live else ui.MUTED}; margin-top:2px'>"
            f"{'<span class=tv-dot></span>Live' if live else when} · Bo{m['bo']}</div></div>"
            f"<div class='v'><span style='text-align:right; font-weight:{600 if aw and not live else 400}; color:{tour.color[r['a']]}'>{escape(tour.name(r['a']))}</span><span class='c cbn'>{sc}</span>"
            f"<span style='font-weight:{400 if aw or live else 600}; color:{tour.color[r['b']]}'>{escape(tour.name(r['b']))}</span></div><div class='bk'>{b}</div><span class='go' style='color:{ui.MUTED}'>→</span></div>{tiles(tour, m, None, map_key, vods) if r['maps'] else ''}</div>")


class League:
    """A season's series in the shape a tournament's matches have here (its .R, .name, .color, …), so the Film Room draws them exactly the
    same way (less the winner's name on a map's tile: with three players a side it only fits on some). series: the saved series (or a tournament's
    matches in their shape, each with a label of its own); maps: {series id: [its maps, as data.vod_targets() gives them]}; color: {"A": …, "B": …}."""
    def __init__(self, series: list, maps: dict, color: dict):
        self.teams, self.kd, self.R, self.ms, self.color, self._nm = {}, {}, {}, {}, {}, {}
        for s in series:
            i = s["_id"]; a, b = f"{i}|A", f"{i}|B"
            rows = [dict(m, _id=m["id"], map_no=int(re.search(r"(\d+)$", m.get("short") or m["label"])[1]), winner="A" if (m["score_a"] or 0) > (m["score_b"] or 0) else "B") for m in maps.get(i, [])]
            rows.sort(key=lambda m: m["map_no"]); wa = sum(m["winner"] == "A" for m in rows); wb = len(rows) - wa
            w = s.get("result_override") or ("A" if wa > wb else "B" if wb > wa else None)
            self.ms[i] = {"id": i, "label": s.get("label") or f"Series {s.get('series_no', '?')}", "bo": int(s.get("best_of") or max(2 * max(wa, wb) - 1, 1)), "stage": ""}
            self.R[i] = {"maps": rows, "a": a, "b": b, "wa": wa, "wb": wb, "winner": {"A": a, "B": b}.get(w), "status": "live" if s.get("status") == "open" else "done", "manual": False}
            for t, k in ((a, "A"), (b, "B")):
                self.color[t] = color[k]; self._nm[t] = " / ".join(s.get(f"team_{k.lower()}") or []) or f"Team {k}"

    def name(self, t):
        return self._nm.get(t, "")

    def side_name(self, m, sd):
        return self.name(self.R[m["id"]][sd])

    def best(self, i):
        """The best K/D of a series: (player, K/D)."""
        a: dict = {}
        for m in self.R[i]["maps"]:
            for p in m["rows"]:
                k, d = a.get(p["player"], (0, 0)); a[p["player"]] = (k + (p.get("kills") or 0), d + (p.get("deaths") or 0))
        return max(((n, k / max(d, 1)) for n, (k, d) in a.items()), key=lambda z: z[1]) if a else None


def todo(tour, ms) -> str:
    """The series still to come, one a line."""
    out = ""
    for m in ms:
        r = tour.R[m["id"]]; nm = lambda z: escape(tour.name(r[z])) if r[z] else f"<span style='color:{ui.MUTED}'>{escape(tour.src_text(m[z]))}</span>"  # noqa: E731
        note = "Only if Needed" if m.get("if_needed") and r["status"] != "ready" else "Ready to Play" if r["status"] == "ready" else "Waiting"
        out += (f"<div class='tv-td'><span style='font-weight:600'>{escape(m['label'])} · Bo{m['bo']}</span><span>{nm('a')} <span data-sc style='color:{ui.MUTED}'>vs</span> {nm('b')}</span>"
                f"<span class='s' style='color:{ui.INK if r['status'] == 'ready' else ui.MUTED}'>{note}</span></div>")
    return out


def road(tour) -> str:
    """Each team's series in the order it played them."""
    order = [m for m in tour.t["matches"] if tour.R[m["id"]]["status"] in ("done", "live") and tour.R[m["id"]]["a"] in tour.teams and tour.R[m["id"]]["b"] in tour.teams]
    def when(m):
        sg = m["stage"]
        if sg in ("RR", "SW"):
            return (0, m["round"], 0)
        z = sg[1:] if sg.startswith("P") else sg
        return (1, m["round"], z == "L") if z in ("W", "L") else (2, {"3P": 0, "GF": 1, "F": 1}.get(z, 2), 0)
    order.sort(key=when)
    runs = {t: [m for m in order if t in (tour.R[m["id"]]["a"], tour.R[m["id"]]["b"])] for t in tour.teams}
    n = max((len(v) for v in runs.values()), default=0); out = ""
    if not n:
        return ""
    rank = sorted(runs, key=lambda t: (-sum(tour.R[m["id"]]["winner"] == t for m in runs[t]), tour.seed_of(t)))
    for t in rank:
        cs = ""
        for m in runs[t]:
            r = tour.R[m["id"]]; opp = r["b"] if r["a"] == t else r["a"]; mine, his = (r["wa"], r["wb"]) if r["a"] == t else (r["wb"], r["wa"])
            live = r["status"] == "live"; won = r["winner"] == t
            cs += (f"<div class='o cb-rise' style='--c:{ui.BLUE if live else tour.color[t] if won else ui.RULE2}; background:{ui.PANEL if won or live else 'transparent'}'><b style='color:{ui.INK if won or live else ui.MUTED}'>{'Live' if live else 'Won' if won else 'Lost'} {mine}–{his}</b>"
                   f"<div style='color:{ui.INK if won or live else ui.MUTED}; font-size:13px'>{escape(tour.name(opp))}</div><div>{escape(m['label'])}</div></div>")
        out += f"<div class='tv-ro{' many' if n > 4 else ''}' style='--n:{n}'><div style='align-self:center; font-size:16px; font-weight:600; color:{tour.color[t]}'>{escape(tour.name(t))}</div>{cs}</div>"
    return f"<div style='margin-top:6px'>{out}</div>"


def duos(rows, color) -> str:
    """rows: [(team id, name, {gap, traded, open, clutch: (share 0-1, text, line under it)})]"""
    H = [("gap", "Distance Apart", "Average distance between the two"), ("traded", "Trade Each Other", "Deaths a partner answered within 5 seconds"), ("open", "Opening Duels Won", "The first fight of a round or hill"), ("clutch", "Clutches", "SnD rounds won from last alive")]
    out = f"<div class='tv-du top' style='padding:10px 0; border-bottom-color:{ui.RULE2}'><div></div>" + "".join(f"<div class='h' title='{d}'>{l}</div>" for _, l, d in H) + "</div>"
    for i, (t, n, v) in enumerate(rows):
        cells = "".join(f"<div><div class='h ph'>{H[j][1]}</div><div class='x cbn'>{v[k][1]}</div><div class='y'><div class='cb-gx' style='width:{100 * max(v[k][0], .02):.0f}%; background:{color[t]}; animation-delay:{.15 + i * .08 + j * .05:.2f}s'></div></div><div class='h' style='margin-top:7px'>{v[k][2]}</div></div>" for j, (k, _, _) in enumerate(H))
        out += f"<div class='tv-du cb-rise'><div style='font-size:19px; font-weight:300; color:{color[t]}'>{escape(n)}</div>{cells}</div>"
    return out


def honors(tours, fmt_date) -> str:
    """Every finished tournament's winners, newest first."""
    out = ""
    for i, tour in enumerate(tours):
        t = tour.t; ch = T.champion(t, tour.R, tour.maps, tour.kd)
        if not ch:
            continue
        gf = next((m for m in reversed(t["matches"]) if tour.R[m["id"]]["status"] == "done"), None); r = tour.R[gf["id"]]
        lo = r["b"] if r["a"] == ch else r["a"]; hi, l2 = max(r["wa"], r["wb"]), min(r["wa"], r["wb"])
        last = r["maps"][-1]["map"] if r["maps"] else ""
        how = f"Beat {escape(tour.name(lo))}{'' if r['manual'] else f' {hi}–{l2}'} in the {escape(gf['label'])}" if ch in (r["a"], r["b"]) and gf["stage"] not in ("RR", "SW") else "Best record"
        out += (f"<div class='cb-rise tv-ho' style='display:grid; grid-template-columns:150px minmax(0,1fr); border:1px solid {ui.RULE}; background:{ui.PANEL}'><div style='overflow:hidden; min-height:128px; position:relative'><div style='position:absolute; inset:0' class='tv-hp'>{ui.img_tag(last, 'card') if last else ''}</div></div>"
                f"<div style='padding:16px 20px 18px; border-left:3px solid {tour.color[ch]}'><div style='font-size:12px; color:{ui.MUTED}'>{escape(t['name'])} · {fmt_date(t.get('date'))}</div><div style='font-size:26px; font-weight:300; color:{tour.color[ch]}; margin-top:6px'>{escape(tour.name(ch))}</div>"
                f"<div style='font-size:13px; margin-top:8px'>{how}</div></div></div>")
    return "<style>.tv-hp img { width:100% !important; height:100%; object-fit:cover; aspect-ratio:auto !important; }</style>" + f"<div style='display:grid; gap:12px; margin-top:16px'>{out}</div>"
