"""Read a CODCaster VOD on this computer and write the results next to it. Nothing is saved to the database.

    python scripts/vod_read.py "C:\\Videos\\map3.mp4"
    python scripts/vod_read.py "C:\\Videos\\map3.mp4" --out results
    python scripts/vod_read.py "C:\\Videos\\vod_results\\map3_raw.json"     (rebuild the report from a saved reading)
    python scripts/vod_read.py "C:\\Videos\\vod_results"                     (rebuild every map read so far, and put their upload files together)
    python scripts/vod_read.py "C:\\Videos\\vod_results" --videos "D:\\Old"   (the same, when the videos were moved somewhere else)
    python scripts/vod_read.py "C:\\Videos\\map3.mp4" --picture            (remake only the minimap picture, then rebuild:
                                                                       for a video read before, much quicker than reading it again)

Writes four files (named after the video) into the output folder (default: a "vod_results" folder beside the video;
a video named like Series03Map1MunitionHP.mp4 goes into its series' own folder there, vod_results / Series 03, and one
named like 2v2FallKickoffClassicR1Map1HPMunition.mp4 into its tournament's, vod_results / 2v2 Fall Kickoff Classic):
    <name>_report.html   open it in a browser: the checks, the kill timeline, head to head, score and events
    <name>_upload.json   the results for the app: attach it to the saved map in the Scorekeeper (League Admin, VOD Results)
    <name>_events.json   the same results in full (send this one when something looks wrong)
    <name>_raw.json      every frame's readings (only needed for tracking down a misread, or rebuilding without the video)

Needs: Tesseract (the same install the Scorekeeper's scoreboard reader uses) and the packages in requirements.txt.
Best on a 1920x1080 recording. Include the end-of-map scoreboard at the end of the clip: it's what the results are
checked against.
"""
from __future__ import annotations

import argparse
import re
import html
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cbl import vod, vod_check, vod_store  # noqa: E402


def upload_file(r: dict) -> dict:
    """The results for the app (cbl/vod_store.slim), with the minimap picture as a JPEG: a tenth of the size."""
    r = dict(r, reader=vod.READER_VERSION)
    mm = dict(r.get("minimap") or {})
    if mm.get("png"):
        import base64
        import cv2
        import numpy as np
        img = cv2.imdecode(np.frombuffer(base64.b64decode(mm["png"]), np.uint8), cv2.IMREAD_COLOR)
        ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 82]) if img is not None else (False, None)
        if ok:
            mm["jpg"] = base64.b64encode(jpg.tobytes()).decode()
            mm.pop("png")
        r["minimap"] = mm
    return vod_store.slim(r)


def away_lines(r: dict) -> list[str]:
    """The away time the app will suggest (vod_store.away_guess): 'meliodas AFK 0:42–5:56 (rounds 2–4)'."""
    up = vod_store.slim(r)
    spans = vod_store.round_spans(up) if up.get("mode") == "SND" else []
    out = []
    for w in vod_store.away_guess(up):
        rs = vod_store.rounds_in(spans, w["t0"], w["t1"])
        tail = (f" (round {rs[0]})" if len(rs) == 1 else f" (rounds {rs[0]}–{rs[-1]})") if rs else ""
        out.append(f"{r['players'].get(w['slot'], w['slot'])} {vod_store.HOW[w['how']]} {vod_store.mmss(w['t0'])}–{vod_store.mmss(w['t1'])}{tail}")
    return out


def mmss(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:04.1f}"


WEAPONS = ("HAN 86", "VEL 46", "SANG 9MM", "Knife", "Grenade")


def weapons_html(r: dict, nm, side) -> str:
    """Each player's kills by what killed (from the kill feed's icons), headshots, wallbangs and team kills, and the
    time the video spent on their view holding each gun. Empty for readings made before the reader looked."""
    ks = [e for e in r["kills"] if e.get("killer") and not e.get("team_kill")]
    seen = r.get("guns_seen") or {}
    if not any(e.get("weapon") for e in ks) and not any(seen.values()):
        return ""
    # the usual five, then any rarer gun that got a kill (e.g. the Krait P68, named by a final killcam)
    cols = WEAPONS + tuple(sorted({e["weapon"] for e in ks if e.get("weapon") and e["weapon"] not in WEAPONS}))
    rows = ""
    for s in r["players"]:
        mine = [e for e in ks if e["killer"] == s]
        by = {w: sum(1 for e in mine if e.get("weapon") == w) for w in cols}
        held = {g: sum(b - a for a, b, g_ in seen.get(s) or [] if g_ == g) for g in vod.GUNS}
        tk = sum(1 for e in r["kills"] if e.get("team_kill") and e.get("killer") == s)
        rows += (f"<tr><td class='{side(s)}'>{nm(s)}</td>" + "".join(f"<td>{by[w] or ''}</td>" for w in cols)
                 + f"<td class='t'>{len(mine) - sum(by.values()) or ''}</td><td>{sum(1 for e in mine if e.get('headshot')) or ''}</td>"
                 f"<td>{sum(1 for e in mine if e.get('wallbang')) or ''}</td><td>{tk or ''}</td>"
                 + "".join(f"<td>{mmss(held[g]) if held[g] else ''}</td>" for g in vod.GUNS) + "</tr>")
    named = sum(1 for e in ks if e.get("weapon"))
    miss = [e for e in ks if not e.get("weapon")]
    miss_html = ("<p class='sub'>No weapon read (video time · killer → player killed · how it was paired): "
                 + " · ".join(f"{mmss(e['t'])} {nm(e['killer'])} → {nm(e['victim'])} ({ {'feed': 'kill feed', 'killcam': 'final killcam', 'timing': 'timing'}.get(e.get('by'), '?') })"
                              for e in miss) + "</p>") if miss else ""
    return (f"<h2>Weapons</h2><p class='sub'>What killed, from the kill feed's icon: {named} of {len(ks)} kills · unknown: the feed was hidden "
            "(the kill was paired by timing) or its icon couldn't be read. In their view: how long the video was on that player holding each gun.</p>"
            "<div class='scroll'><table><tr><th>Player</th>" + "".join(f"<th>{w}</th>" for w in cols)
            + "<th>Unknown</th><th>Headshots</th><th>Wallbangs</th><th>Team kills</th>"
            + "".join(f"<th>In view: {g}</th>" for g in vod.GUNS) + f"</tr>{rows}</table></div>" + miss_html)


def extras_html(r: dict, nm) -> str:
    """Hardpoint's hill states, Hijack's loose Spike, and how much of everyone's facing was read."""
    out = ""
    hs = r.get("hill_states") or []
    if hs:
        tot = {k: sum(b - a for a, b, st in hs if st == k) for k in "ABCN"}
        out += ("<h2>Hill state</h2><p class='sub'>From the hill icon between the scores: "
                f"<span class='a'>Alpha held it</span> {mmss(tot['A'])} · <span class='b'>Bravo held it</span> {mmss(tot['B'])} · "
                f"contested {mmss(tot['C'])} · nobody on it {mmss(tot['N'])}.</p>")
    lz = ((r.get("hijack") or {}).get("loose")) or []
    if lz:
        out += ("<h2>Spike reset countdown</h2><p class='sub'>The countdown under the track ran "
                f"{len(lz)} time{'s' if len(lz) != 1 else ''} (<span class='a'>Alpha</span> {sum(1 for x in lz if x.get('team') == 'A')}, "
                f"<span class='b'>Bravo</span> {sum(1 for x in lz if x.get('team') == 'B')}): {sum(1 for x in lz if x['reset'])} ran out (the Spike reset), "
                f"{sum(1 for x in lz if x['reset'] is False)} ended before then"
                + (f", {sum(1 for x in lz if x['reset'] is None)} couldn't be told" if any(x['reset'] is None for x in lz) else "") + ".</p>")
    fc = r.get("facing") or {}
    if any(fc.values()):
        out += ("<h2>Facing</h2><p class='sub'>Which way each player's minimap arrow pointed, read twice a second when the arrow stood "
                "alone and its shape read cleanly: " + " · ".join(f"{nm(s)} {len(v)}" for s, v in fc.items() if s in r['players']) + " readings.</p>")
    return out


def report(r: dict) -> str:
    P = r["players"]
    nm = lambda s: html.escape(P.get(s, "?") if s else "?")  # noqa: E731
    side = lambda s: "a" if s and s[0] == "A" else "b"  # noqa: E731
    col4 = vod.COL4[r["mode"]][1]
    ok = sum(c["ok"] for c in r["checks"]); n = len(r["checks"])
    paired = sum(1 for e in r["kills"] if e["killer"] and e["victim"])
    by_feed = sum(1 for e in r["kills"] if e.get("by") in ("feed", "killcam"))
    by_board = sum(1 for e in r["kills"] if e.get("by") == "scoreboard")

    if not r["board_read"]:
        verdict = ("<p class='warn'>The end-of-map scoreboard wasn't found in the last seconds of the clip, so nothing could be "
                   "checked. Keep the scoreboard on screen for a few seconds at the end.</p>")
    elif ok == n:
        verdict = f"<p class='good'>All {n} checks match the end-of-map scoreboard.</p>"
    else:
        verdict = f"<p class='warn'>{n - ok} of {n} checks don't match the end-of-map scoreboard (listed below).</p>"

    def fmt(stat, v):
        if v is None:
            return "—"
        return f"{v // 60}:{v % 60:02d}" if stat == "hill_time" else str(v)

    chk = "".join(f"<tr class='{'' if c['ok'] else 'bad'}'><td>{html.escape(c['player'])}</td><td>{c['stat'].replace('_', ' ')}</td>"
                  f"<td>{fmt(c['stat'], c['video'])}</td><td>{fmt(c['stat'], c['scoreboard'])}</td><td>{'✓' if c['ok'] else '✗'}</td></tr>"
                  for c in r["checks"])
    live = "".join(f"<tr><td class='{side(s)}'>{nm(s)}</td><td>{v['kills']}/{v['deaths']}</td>"
                   f"<td>{fmt(vod.COL4[r['mode']][0], v.get(vod.COL4[r['mode']][0]))}</td></tr>" for s, v in r["final_live"].items())
    def killer_cell(e):
        if e.get("team_kill"):
            return f"<td class='{side(e['victim'])}'>{nm(e['killer']) if e['killer'] else 'a teammate'} <span class='t'>(team kill)</span></td>"
        if e["killer"]:
            return f"<td class='{side(e['killer'])}'>{nm(e['killer'])}</td>"
        return "<td class='t'>no kill credited</td>"     # a fall, their own explosive: nobody's kills went up

    def how_cell(e):
        bits = ([(e.get("grenade") or e.get("weapon") or "") + (f" ({e['weapon_from']})" if e.get("weapon_from") else "")]
                + (["headshot"] if e.get("headshot") else []) + (["wallbang"] if e.get("wallbang") else []))
        return " · ".join(b for b in bits if b)
    kills = "".join(f"<tr><td>{mmss(e['t'])}</td>{killer_cell(e)}<td>→</td>"
                    f"<td class='{side(e['victim'])}'>{nm(e['victim'])}</td><td>{how_cell(e)}</td><td>{'traded' if e.get('traded') else ''}</td>"
                    f"<td class='t'>{ {'feed': 'kill feed', 'killcam': 'final killcam', 'timing': 'timing'}.get(e.get('by'), '') }</td></tr>"
                    for e in r["kills"])
    weapons = weapons_html(r, nm, side) + extras_html(r, nm)
    A = [s for s in P if s[0] == "A"]; B = [s for s in P if s[0] == "B"]
    h2h = ("<tr><th>Killer ↓ / Victim →</th>" + "".join(f"<th class='b'>{nm(b)}</th>" for b in B) + "</tr>"
           + "".join(f"<tr><td class='a'>{nm(a)}</td>" + "".join(f"<td>{r['head_to_head'][a].get(b, 0) or ''}</td>" for b in B) + "</tr>" for a in A)
           + "<tr><th></th>" + "".join(f"<th class='a'>{nm(a)}</th>" for a in A) + "</tr>"
           + "".join(f"<tr><td class='b'>{nm(b)}</td>" + "".join(f"<td>{r['head_to_head'][b].get(a, 0) or ''}</td>" for a in A) + "</tr>" for b in B))
    multi = ", ".join(f"{nm(m['player'])} ×{m['kills']} at {mmss(m['t'])}" for m in r["multi_kills"]) or "none"
    sc = lambda k: " · ".join(f"{v} <span class='t'>{mmss(t)}</span>" for t, v in r["score"][k]) or "—"  # noqa: E731
    ban = "".join(f"<tr><td>{mmss(b['t'])}</td><td class='{side(b['player'] or b['team'])}'>"
                  f"{nm(b['player']) if b['player'] else {'A': 'Alpha', 'B': 'Bravo'}.get(b['team'], '')}</td>"
                  f"<td>{html.escape(b['event'])}</td></tr>" for b in r["banners"])
    traded = sum(1 for e in r["kills"] if e.get("traded"))

    return f"""<!doctype html><html><head><meta charset='utf-8'><title>VOD read · {html.escape(r['video'])}</title>
<style>
body{{font:14px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;margin:0;background:#f4f6f7;color:#1d2a33}}
main{{max-width:980px;margin:0 auto;padding:24px 16px 60px}} h1{{font-weight:400;margin:0 0 4px}} h2{{font-weight:500;margin:32px 0 8px}}
.sub{{color:#5b6b75}} table{{border-collapse:collapse;width:100%;background:#fff}} td,th{{padding:5px 10px;border-bottom:1px solid #e1e6e9;text-align:left}}
th{{font-weight:600;font-size:12px;color:#5b6b75}} .a{{color:#0f7c91;font-weight:600}} .b{{color:#c2410c;font-weight:600}}
.good{{background:#e6f4ea;padding:10px 14px;border-left:4px solid #2e7d32}} .warn{{background:#fdf0e6;padding:10px 14px;border-left:4px solid #c2410c}}
tr.bad td{{background:#fdecea}} .t{{color:#8a99a3;font-size:12px}} .grid{{display:grid;grid-template-columns:1fr 1fr;gap:24px}}
@media(max-width:700px){{.grid{{grid-template-columns:1fr}}}} .scroll{{overflow-x:auto}}
</style></head><body><main>
<h1>{html.escape(vod.MODES.get(r['mode'], r['mode']))}{(' · ' + html.escape(r['map'])) if r.get('map') else ''}</h1>
<div class='sub'>{html.escape(r['video'])} · {mmss(r['seconds'])} read · overlay on screen in {r['overlay_frames']} of {r['frames']} samples
{(' · final score ' + ' – '.join(str(x) for x in r['board_score'])) if r.get('board_score') else ''}</div>
{data_check_html(r)}
<h2>Scoreboard</h2>{verdict}{away_html(r)}
<div class='grid'><div><table><tr><th>Player</th><th>Stat</th><th>Video</th><th>Scoreboard</th><th></th></tr>{chk}</table></div>
<div><table><tr><th>Player</th><th>Final live K/D</th><th>{col4}</th></tr>{live}</table></div></div>
<h2>Kills</h2><p class='sub'>{len(r['kills'])} deaths and kills seen · {paired} paired to a killer and a victim ({by_feed} confirmed by the kill feed or the final killcam, {by_board} proved by the scoreboard, as nobody else had a kill or a death then, {paired - by_feed - by_board} by timing alone) · {sum(1 for e in r['kills'] if e['victim'] and not e['killer'])} deaths with no kill credited · {traded} traded within {vod.TRADE_SEC} s.
Multi-kills (within {vod.MULTI_SEC} s): {multi}</p>
<div class='scroll'><table><tr><th>Time</th><th>Killer</th><th></th><th>Victim</th><th>With</th><th></th><th>Paired by</th></tr>{kills}</table></div>
{weapons}
<h2>Head to head</h2><div class='scroll'><table>{h2h}</table></div>
<h2>Score</h2><p><span class='a'>Alpha</span>: {sc('sa')}</p><p><span class='b'>Bravo</span>: {sc('sb')}</p>
<h2>Events</h2><table><tr><th>Time</th><th>Who</th><th>Event</th></tr>{ban}</table>
{hijack_section(r)}
{carrier_section(r)}
{map_section(r)}
</main></body></html>"""


def away_html(r: dict) -> str:
    """The away time the app will suggest, if any."""
    ws = away_lines(r)
    if not ws:
        return ""
    return ("<p class='warn'>Possible away time (standing still a minute or more, or gone from the minimap): "
            + "; ".join(html.escape(w) for w in ws) + ". The Scorekeeper suggests it when you attach this VOD; keep, change or remove it there.</p>")


def carrier_section(r: dict) -> str:
    """SnD: who carried the bomb, and for how long (from the carrier badge on the live scoreboard)."""
    if r.get("mode") != "SND" or not r.get("carriers"):
        return ""
    P = r["players"]
    tot: dict = {}
    for c in r["carriers"]:
        t = tot.setdefault(c["player"], [0.0, 0])
        t[0] += c["t1"] - c["t0"] + .25; t[1] += 1
    rows = "".join(f"<tr><td class='{'a' if s[0] == 'A' else 'b'}'>{html.escape(P.get(s, s))}</td><td>{v[0]:.0f} s</td><td>{v[1]}</td></tr>"
                   for s, v in sorted(tot.items(), key=lambda kv: -kv[1][0]))
    return (f"<h2>Bomb</h2><p class='sub'>Who carried the bomb, from the badge beside their name on the live scoreboard.</p>"
            f"<table><tr><th>Player</th><th>Time with the bomb</th><th>Times picked up</th></tr>{rows}</table>")


def hijack_section(r: dict) -> str:
    """Hijack: the Spike's position over the map, carries, plants and each player's Spike numbers."""
    H = r.get("hijack")
    if not H:
        return ""
    P = r["players"]
    nm = lambda s: html.escape(P.get(s, "?") if s else "—")  # noqa: E731
    side = lambda s: "a" if s and s[0] == "A" else "b"  # noqa: E731
    pct = lambda v: "—" if v is None else f"{100 * v:.0f}%"  # noqa: E731
    dash = lambda v: "—" if v is None else str(v)  # noqa: E731

    # checks
    ck = H.get("checks") or []
    ok = sum(c["ok"] for c in ck)
    if not ck and H.get("from_start") is False:
        verdict = ("<p class='sub'>The clip starts partway into the map, so plants made before it can't be counted and "
                   "aren't checked against the scoreboard. Record from the first spawn to check them.</p>")
    elif not ck:
        verdict = "<p class='sub'>No scoreboard to check the plants against.</p>"
    elif ok == len(ck):
        verdict = f"<p class='good'>Plants match the scoreboard: dunks and remote plants for every player ({ok} of {len(ck)}).</p>"
    else:
        bad = ", ".join(f"{html.escape(c['player'])} {c['stat'].replace('_', ' ')} {c['video']} vs {c['scoreboard']}" for c in ck if not c["ok"])
        verdict = f"<p class='warn'>{len(ck) - ok} of {len(ck)} plant counts don't match the scoreboard: {bad}.</p>"

    # the tug of war: Spike position over time
    T = H["track"]
    W, Hh = 900, 210
    end = max([q[0] for q in T] + [r["seconds"]]) or 1
    X = lambda t: 40 + (W - 50) * t / end  # noqa: E731
    Y = lambda p: 15 + (Hh - 40) * (1 - p)  # noqa: E731
    bands = "".join(f"<rect x='{X(p['t']):.1f}' y='8' width='{max(2, X(p['t1']) - X(p['t'])):.1f}' height='{Hh - 26}' "
                    f"fill='{'#22d3ee' if p['team'] == 'A' else '#fb923c'}' fill-opacity='.15'><title>{nm(p.get('player'))} planted</title></rect>"
                    for p in H["plants"])
    segs = []                                     # runs of one colour; a new run starts at the last point of the one before
    for t, p, st in T:
        c = {"A": "#0f7c91", "B": "#c2410c"}.get(st, "#8a99a3")
        if segs and t - segs[-1][1][-1][0] <= 2:
            if segs[-1][0] == c:
                segs[-1][1].append((t, p))
            else:
                segs.append([c, [segs[-1][1][-1], (t, p)]])
        else:
            segs.append([c, [(t, p)]])
    lines = "".join(f"<polyline fill='none' stroke='{c}' stroke-width='2' points='{' '.join(f'{X(t):.1f},{Y(p):.1f}' for t, p in pts)}'/>" for c, pts in segs)
    resets = "".join(f"<line x1='{X(t):.1f}' x2='{X(t):.1f}' y1='8' y2='{Hh - 18}' stroke='#8a99a3' stroke-dasharray='3 3'/>" for t in H["resets"])
    ticks = "".join(f"<text x='{X(t):.1f}' y='{Hh - 4}' font-size='10' text-anchor='middle' fill='#8a99a3'>{int(t // 60)}:{int(t % 60):02d}</text>"
                    for t in range(0, int(end) + 1, 60))
    chart = (f"<svg viewBox='0 0 {W} {Hh}' style='width:100%;background:#fff'>{bands}"
             f"<line x1='40' x2='{W - 10}' y1='{Y(.5):.1f}' y2='{Y(.5):.1f}' stroke='#e1e6e9'/>{resets}{lines}{ticks}"
             f"<text x='4' y='{Y(1) + 4:.1f}' font-size='10' fill='#c2410c'>Bravo's</text><text x='4' y='{Y(1) + 15:.1f}' font-size='10' fill='#c2410c'>station</text>"
             f"<text x='4' y='{Y(0) - 8:.1f}' font-size='10' fill='#0f7c91'>Alpha's</text><text x='4' y='{Y(0) + 3:.1f}' font-size='10' fill='#0f7c91'>station</text></svg>")

    TM = H["teams"]
    teams = "".join(f"<tr><td class='{side(t)}'>{'Alpha' if t == 'A' else 'Bravo'}</td><td>{v['possession_s']:.0f} s</td><td>{v['plants']}</td>"
                    f"<td>{v['time_in_their_half_s']:.0f} s</td></tr>" for t, v in TM.items())
    pl = "".join(f"<tr><td class='{side(s)}'>{nm(s)}</td><td>{v['carry_s']:.0f} s</td><td>{v['carries']}</td><td>{pct(v['avg_deepest'])}</td>"
                 f"<td>{pct(v['deepest'])}</td><td>{v['killed_carrying']}{(' (at ' + pct(v['avg_killed_at']) + ')') if v['avg_killed_at'] is not None else ''}</td>"
                 f"<td>{v['dunks']}</td><td>{v['thrown_in']}</td><td>{v['throws']}</td><td>{dash(v.get('passes'))}</td><td>{dash(v.get('interceptions'))}</td>"
                 f"<td>{v['carrier_kills']}</td><td>{v['clears']}</td><td>{v.get('helped_clear', 0)}</td></tr>" for s, v in H["players"].items())
    ended = {"carrier killed": "carrier killed", "planted": "dunked", "thrown in": "thrown in",
             "to a teammate": "teammate took it", "to an enemy": "enemy took it", "thrown": "thrown", "dropped": "dropped"}
    carries = "".join(f"<tr><td>{mmss(c['t0'])}</td><td class='{side(c['player'])}'>{nm(c['player'])}</td><td>{c['seconds']:.1f} s</td>"
                      f"<td>{pct(c['start'])} → {pct(c['end'])}</td><td>{pct(c['deepest'])}</td><td>{ended.get(c['ended'], c['ended'])}"
                      f"{(' by ' + nm(c['killer'])) if c.get('killer') and c['ended'] == 'carrier killed' else ''}{(': ' + nm(c['next'])) if c['ended'] in ('to a teammate', 'to an enemy') and c.get('next') else ''}</td></tr>"
                      for c in H["carries"])
    def plant_end(p):
        e = p.get("ended") or ("full upload" if p.get("full") else "cleared" if p.get("cleared_by") else "unclear")
        return f"cleared by {nm(p['cleared_by'])}" if e == "cleared" and p.get("cleared_by") else e

    plants = "".join(f"<tr><td>{mmss(p['t'])}</td><td class='{side(p['team'])}'>{'Alpha' if p['team'] == 'A' else 'Bravo'}</td>"
                     f"<td>{nm(p.get('player'))}</td><td>{p.get('how') or '—'}</td><td>{dash(p.get('points'))}</td>"
                     f"<td>{p.get('uploaded_s', 0):.0f} s</td><td>{plant_end(p)}</td>"
                     f"<td>{', '.join(nm(x) for x in p.get('also_clearing') or []) or '—'}</td></tr>"
                     for p in H["plants"])
    return f"""<h2>Hijack</h2>{verdict}
<h3 class='sub'>Where the Spike was</h3>
<p class='sub'>The Spike's spot on the track under the score, from Alpha's station (bottom, where Bravo scores) to Bravo's (top, where Alpha
scores). Coloured by the team holding it; grey when nobody is (thrown, dropped or reset). Shaded: a planted Spike uploading.
Dashed: Spike reset.</p>{chart}
<div class='grid'><div><h3 class='sub'>Teams</h3><table><tr><th>Team</th><th>Holding the Spike</th><th>Plants</th><th>Spike in their half</th></tr>{teams}</table></div><div></div></div>
<h3 class='sub'>Players</h3><p class='sub'>Distances are how far along the track toward the enemy station: 0% is the team's own station, 100% is scoring.</p>
<div class='scroll'><table><tr><th>Player</th><th>Carrying</th><th>Carries</th><th>Avg furthest</th><th>Furthest</th><th>Killed carrying</th>
<th>Dunks</th><th>Thrown in</th><th>Throws</th><th>Passes*</th><th>Interceptions*</th><th>Carrier kills</th><th>Clears</th><th>Helped clear</th></tr>{pl}</table></div>
<p class='t'>* the game's own counts, from the end-of-map scoreboard. The video can't tell a catch from a pick-up off the floor.</p>
<h3 class='sub'>Carries</h3><div class='scroll'><table><tr><th>Time</th><th>Carrier</th><th>Held</th><th>From → to</th><th>Furthest</th><th>Ended</th></tr>{carries}</table></div>
<h3 class='sub'>Plants</h3><table><tr><th>Time</th><th>Team</th><th>Player</th><th>How</th><th>Points while uploading</th><th>Uploading</th><th>Ended</th><th>Also clearing</th></tr>{plants}</table>
<p class='t'>On top of 30 for a dunk or 15 for a throw-in, a planted Spike keeps adding points until it's cleared (up to 30 more).
"Cleared by" is the defender holding it when it stopped, the one the overlay shows. "Also clearing" is every other defender
on the station in its last 4 seconds, from the minimap.</p>"""


def map_section(r: dict) -> str:
    """The minimap: where each kill and death happened, and where each player spent their time. Pick a player to see
    only theirs. Drawn in the browser from the results, on the map picture taken from the video."""
    mm = r.get("minimap") or {}
    if not mm.get("png") or not any(r.get("positions", {}).values()):
        return "<h2>Map</h2><p class='sub'>The minimap wasn't read for this video.</p>"
    data = {"w": mm["w"], "h": mm["h"], "players": r["players"], "pos": r["positions"],
            "kills": [{"t": e["t"], "k": e["killer"], "v": e["victim"], "ka": e.get("killer_at"), "va": e.get("victim_at")}
                      for e in r["kills"] if e["victim"]]}
    opts = "".join(f"<option value='{s}'>{html.escape(n)}</option>" for s, n in r["players"].items())
    spots = sum(1 for e in r["kills"] if e.get("victim_at"))
    placed = f"{r['tracked']:.0%}" if r.get("tracked") is not None else "—"
    deaths = sum(1 for e in r["kills"] if e["victim"])
    return f"""<h2>Map</h2>
<p class='sub'>From the minimap: each player's number marks where they are. When a number is covered (players stacked, or
under an objective icon), their team-coloured arrow, the teammate they're stacked on, or the path between two sightings
fills in. Player spots found {placed} of the time they were alive and play was on screen · kill spots found for {spots} of
{deaths} deaths.</p>
<p><label>Player <select id='mmp'><option value=''>Everyone</option>{opts}</select></label></p>
<div class='grid'>
<div><h3 class='sub'>Kills and deaths</h3><div class='mm'><img src='data:image/png;base64,{mm['png']}'><svg id='mmk' viewBox='0 0 {mm['w']} {mm['h']}'></svg></div>
<p class='t'>● where a kill was made from &nbsp; ✕ where the player died &nbsp; lines join killer and victim</p></div>
<div><h3 class='sub'>Where they played</h3><div class='mm'><img src='data:image/png;base64,{mm['png']}'><svg id='mmh' viewBox='0 0 {mm['w']} {mm['h']}'></svg></div>
<p class='t'>Every half-second a player was seen; brighter means more time there.</p></div></div>
<style>.mm{{position:relative;background:#111}} .mm img{{display:block;width:100%}} .mm svg{{position:absolute;inset:0;width:100%;height:100%}} h3{{font-weight:500;margin:8px 0}}</style>
<script>
const D={json.dumps(data)};
const col=s=>s&&s[0]==='A'?'#22d3ee':'#fb923c';
function draw(){{
  const p=document.getElementById('mmp').value, NS='http://www.w3.org/2000/svg';
  const K=document.getElementById('mmk'), H=document.getElementById('mmh'); K.innerHTML=''; H.innerHTML='';
  const add=(svg,tag,a)=>{{const e=document.createElementNS(NS,tag); for(const k in a)e.setAttribute(k,a[k]); svg.appendChild(e); return e;}};
  for(const e of D.kills){{
    if(p && e.k!==p && e.v!==p) continue;
    if(e.ka && e.va) add(K,'line',{{x1:e.ka[0],y1:e.ka[1],x2:e.va[0],y2:e.va[1],stroke:col(e.k),'stroke-opacity':.35,'stroke-width':1.5}});
    if(e.ka && (!p || e.k===p)) add(K,'circle',{{cx:e.ka[0],cy:e.ka[1],r:4.5,fill:col(e.k),stroke:'#000','stroke-width':1}});
    if(e.va && (!p || e.v===p)){{const x=e.va[0],y=e.va[1],c=col(e.v);
      add(K,'path',{{d:`M${{x-5}} ${{y-5}}L${{x+5}} ${{y+5}}M${{x+5}} ${{y-5}}L${{x-5}} ${{y+5}}`,stroke:'#000','stroke-width':4}});
      add(K,'path',{{d:`M${{x-5}} ${{y-5}}L${{x+5}} ${{y+5}}M${{x+5}} ${{y-5}}L${{x-5}} ${{y+5}}`,stroke:c,'stroke-width':2.2}});
      const t=add(K,'title',{{}}); }}
  }}
  for(const s in D.pos){{
    if(p && s!==p) continue;
    for(const q of D.pos[s]) add(H,'circle',{{cx:q[1],cy:q[2],r:7,fill:col(s),'fill-opacity':p?.12:.07}});
  }}
}}
document.getElementById('mmp').addEventListener('change',draw); draw();
</script>"""


# where a tournament's name stops in a video's name: its round (R1, WR2, Losers Round 1) wherever it is, or another way
# to say which match right before the map (WF, Grand Final, SF2, W1, Match 3)
SIDE = r"(?:WB|LB|UB|W|L|(?i:winners?|losers?|upper|lower)(?:[\s_-]*(?i:bracket))?)"
ROUND = re.compile(rf"[\s_-]*{SIDE}?[\s_-]*(?:R|Rd|RD|(?i:round))[\s_-]*\d+(?=[\s_-]|[A-Z]|$).*")
MATCH = re.compile(rf"[\s_-]*(?:(?:{SIDE}|(?i:grand|semi|quarter))?[\s_-]*(?i:finals?)[\s_-]*\d*|(?i:semis|quarters)[\s_-]*\d*|(?:WF|LF|GF|SF|QF)\d*"
                   rf"|{SIDE}[\s_-]*\d+|(?i:third|3rd)[\s_-]*(?i:place)|(?:M|(?i:match))[\s_-]*\d+)(?:[\s_-]*(?i:reset))?$")


def tournament(stem: str) -> str | None:
    """The tournament in a video's name: what comes before its round and map, spaced out
    (2v2FallKickoffClassicR1Map1HPMunition... -> 2v2 Fall Kickoff Classic). None when the name has no map number, or
    gives neither a round nor a team size at the start, so an ordinary name isn't taken for a tournament's."""
    m = re.match(r"(.+?)[\s_-]*[Mm]ap[\s_-]*\d", stem)
    if not m:
        return None
    name, n = ROUND.subn("", m.group(1), count=1)
    if not n:
        name, n = MATCH.subn("", name, count=1)
    if not n and not re.match(r"\d+[vV]\d+", name):
        return None
    name = re.sub(r"[\s_-]+", " ", name)
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|(?<=[a-z])(?=\d{2,})", " ", name)
    return re.sub(r" +", " ", name).strip(" .") or None


def default_out(src: Path, picture: bool = False) -> Path:
    """Where a video's results go by default: vod_results beside the video, in a "Series NN" folder when the video's
    name starts with SeriesNN (Series03Map1MunitionHP.mp4 -> vod_results/Series 03), in its tournament's folder when the
    name gives one (see tournament), or the folder there that a video named some other way already has its results in
    (moved there by hand). For --picture, a video read before these folders existed still finds its files at the top
    of vod_results."""
    base = src.parent / "vod_results"
    m = re.match(r"(?i)series\s*0*(\d+)", src.stem)
    there = [d for d in sorted(base.iterdir()) if d.is_dir()] if base.is_dir() else []
    if m:
        out = base / f"Series {int(m.group(1)):02d}"
    else:
        # read before and moved into a folder by hand: keep it there
        old = [d for d in there if (d / f"{src.stem}_raw.json").exists()]
        name = tournament(src.stem)
        if old or not name:
            return old[0] if old else base
        # one folder per tournament, however its name was typed this time (spaces, capitals)
        key = lambda s: re.sub(r"[\W_]+", "", s).lower()  # noqa: E731
        out = next((d for d in there if key(d.name) == key(name)), base / name)
    if picture and not (out / f"{src.stem}_raw.json").exists() and (base / f"{src.stem}_raw.json").exists():
        return base
    return out


CHOICES = ["HAN 86", "VEL 46", "SANG 9MM", "Knife", "Grenade", "KRAIT P68"]


def manual_path(out: Path, stem: str) -> Path:
    return out / f"{stem}_manual.json"


def apply_manual(r: dict, out: Path, stem: str, quiet: bool = False) -> int:
    """Put the weapons entered by hand (--fix) onto the kills. They're kept by the two players' names and the time,
    so they survive any later rebuild or reread; an entry always wins over what the reader saw, and if the reader now
    reads that kill differently, that's printed. Returns how many were applied."""
    f = manual_path(out, stem)
    if not f.exists():
        return 0
    entries = json.loads(f.read_text(encoding="utf-8")).get("weapons") or []
    nm = r.get("players") or {}
    n = 0
    for m in entries:
        hit = [e for e in r["kills"] if e.get("killer") and nm.get(e["killer"]) == m["killer"]
               and nm.get(e.get("victim")) == m["victim"] and abs(e["t"] - m["t"]) <= 2]
        if not hit:
            if not quiet:
                print(f"  hand-entered weapon for {mmss(m['t'])} {m['killer']} → {m['victim']} no longer matches a kill (left out)")
            continue
        e = min(hit, key=lambda e: abs(e["t"] - m["t"]))
        if e.get("weapon") and e.get("weapon_from") != "entered by hand" and e["weapon"] != m["weapon"] and not quiet:
            print(f"  note: {mmss(e['t'])} {m['killer']} → {m['victim']}: the reader saw {e['weapon']}, keeping your {m['weapon']}")
        e["weapon"] = m["weapon"]; e["weapon_from"] = "entered by hand"
        if m["weapon"] != "Grenade":
            e.pop("grenade", None)
        n += 1
    return n


def find_video(raw: Path, name: str | None, extra: str | None) -> Path | None:
    """The video a saved reading came from: near its results (their folder, up to three folders above it, and the folders
    beside those), or anywhere in the folder given with --videos."""
    if not name:
        return None
    seen = set()
    for up in list(raw.resolve().parents)[:4]:
        for d in [up] + (sorted(x for x in up.iterdir() if x.is_dir()) if up.is_dir() and up != Path(up.anchor) else []):
            if d not in seen:
                seen.add(d)
                try:
                    if (d / name).is_file():
                        return d / name
                except OSError:                                     # a folder Windows won't let us look in
                    pass
    if extra and Path(extra).is_dir():
        return next((f for f in Path(extra).rglob(name) if f.is_file()), None)
    return None


def look_at_marks(raw_file: Path, old: dict, raw: list, r: dict, extra: str | None) -> tuple[dict, str | None]:
    """Readers up to 2026.12.27 took a wallbang's icon for a headshot's. For a map read by one of those, its marked kills
    are looked at again in the video, once. Returns the results, and the video's name if it couldn't be found."""
    marked = [e for e in r["kills"] if e.get("killer") and (e.get("headshot") or e.get("wallbang"))]
    if old.get("marks_checked") or not marked:
        r["marks_checked"] = True
        return r, None
    v = find_video(raw_file, old.get("video"), extra)
    if v is None:
        return r, old.get("video") or raw_file.name
    was = sum(1 for e in marked if e.get("headshot"))
    n = vod.mark_look(str(v), raw, r, lambda i, k: print(f"\r  looking at headshots again... {i} of {k}", end="", flush=True))
    if not n:
        print("\r  headshots not looked at again: that video doesn't show this map's kills")
        return r, old.get("video")
    keep = {k: r.get(k) for k in ("video", "video_fps", "board", "minimap", "read_with")}
    r = vod.build(raw, old.get("board")); r.update(keep); r["marks_checked"] = bool(n)
    hs = sum(1 for e in r["kills"] if e.get("headshot")); wb = sum(1 for e in r["kills"] if e.get("wallbang"))
    print(f"\r  headshots looked at again in the video: {was} before, now {hs} headshot{'s' if hs != 1 else ''} and {wb} wallbang{'s' if wb != 1 else ''}")
    return r, None


def check_lines(r: dict) -> list[str]:
    """The Data Check for the console: one line when all's well, or what to look at and where."""
    ok, n, bad = vod_check.summary(r.get("data_check"))
    if not n:
        return []
    return [f"data check: {ok} of {n} passed"] + [f"  LOOK AT {c['name']}: {c['got']}" + (f" ({', '.join(c['at'])})" if c["at"] else "") for c in bad]


def data_check_html(r: dict) -> str:
    """The Data Check in the report."""
    C = r.get("data_check") or []
    if not C:
        return ""
    ok, n, bad = vod_check.summary(C)
    head = (f"<p class='good'>All {n} checks passed.</p>" if not bad else
            f"<p class='warn'>{len(bad)} of {n} need a look: {html.escape(', '.join(c['name'] for c in bad))}.</p>")
    rows = "".join(f"<tr class='{'bad' if c['ok'] is False else ''}'><td>{html.escape(c['name'])}</td><td>{html.escape(c['got'])}"
                   + (f"<div class='t'>{html.escape(', '.join(c['at']))}</div>" if c["at"] and c["ok"] is False else "")
                   + f"</td><td>{'✓' if c['ok'] else '—' if c['ok'] is None else '✗'}</td></tr>" for c in C)
    return ("<h2>Data Check</h2><p class='sub'>Most things are on screen in two places, so the two are compared here, along with a search for things that can't happen. "
            f"This covers what the final scoreboard can't prove: where players were, who killed whom, and when.</p>{head}<table>{rows}</table>")


def fix_weapons(r: dict, out: Path, stem: str, at: str | None) -> None:
    """Ask for the weapon of each kill the reader couldn't name (or of the kill at --at m:ss) and save the answers."""
    nm = r["players"]
    if at:
        mm, _, ss = at.partition(":")
        want = int(mm) * 60 + float(ss or 0)
        ks = [e for e in r["kills"] if e.get("killer") and abs(e["t"] - want) <= 2]
        if not ks:
            sys.exit(f"No kill within 2 seconds of {at}.")
    else:
        ks = [e for e in r["kills"] if e.get("killer") and not e.get("team_kill") and not e.get("weapon")]
        if not ks:
            print("Every kill already has a weapon. To change one, add --at m:ss (its time in the report).")
            return
    f = manual_path(out, stem)
    saved = json.loads(f.read_text(encoding="utf-8")).get("weapons", []) if f.exists() else []
    menu = "   ".join(f"{i + 1} {w}" for i, w in enumerate(CHOICES)) + "   Enter = can't tell"
    print(f"{len(ks)} kill{'s' if len(ks) != 1 else ''} to check. Type the number of the weapon you saw.")
    def same_life(e):
        """The killer's other kills in this life (no death in between), with their guns: a hint for the answer."""
        ds = [d["t"] for d in r["kills"] if d.get("victim") == e["killer"]]
        d0 = max((d for d in ds if d < e["t"]), default=-1.0)
        d1 = min((d for d in ds if d > e["t"]), default=float("inf"))
        near = [o for o in r["kills"] if o is not e and o.get("killer") == e["killer"] and d0 < o["t"] < d1 and o.get("weapon")]
        return ", ".join(f"{o['weapon']} at {mmss(o['t'])}" for o in sorted(near, key=lambda o: o["t"]))

    for e in ks:
        hint = same_life(e)
        now = f"reader saw {e['weapon']}" + (f", {e['weapon_from']}" if e.get("weapon_from") else "") if e.get("weapon") else "no weapon read"
        print(f"\n{mmss(e['t'])}  {nm[e['killer']]} → {nm[e['victim']]}   ({now})")
        if hint:
            print(f"  same life, their other kills: {hint}")
        print("  " + menu)
        while True:
            try:
                ans = input("  > ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n  stopped; the answers so far are saved")
                return
            if not ans:
                break
            if ans.isdigit() and 1 <= int(ans) <= len(CHOICES):
                m = {"t": e["t"], "killer": nm[e["killer"]], "victim": nm[e["victim"]], "weapon": CHOICES[int(ans) - 1]}
                saved = [x for x in saved if not (x["killer"] == m["killer"] and x["victim"] == m["victim"] and abs(x["t"] - m["t"]) <= 2)]
                saved.append(m)
                f.write_text(json.dumps({"weapons": sorted(saved, key=lambda x: x["t"])}, indent=1), encoding="utf-8")
                print(f"  saved: {m['weapon']}")
                break
            print(f"  type 1–{len(CHOICES)}, or just Enter to skip")


def fullest(raws: list[Path]) -> tuple[list[Path], list[tuple[Path, Path]]]:
    """One saved reading per map: a video read again later leaves its first, thinner reading behind (loose in vod_results,
    say, when the new one went into its series' folder). Of copies of the same recording, the one with the most in it
    counts. Returns (the ones to use, [(a copy left out, the one used instead)])."""
    by: dict[str, list] = {}
    for f in raws:
        try:
            ev = json.loads(f.with_name(f.name.replace("_raw.json", "_events.json")).read_text(encoding="utf-8"))
        except Exception:
            ev = {}
        by.setdefault(f.name.lower(), []).append((vod_store.detail(ev), f.stat().st_mtime, f, ev))
    use, out = [], []
    for copies in by.values():
        copies.sort(key=lambda c: c[:2], reverse=True)
        kept: list = []
        for c in copies:
            as_doc = lambda ev: {"data": ev, "video": ev.get("video"), "mode": ev.get("mode")}  # noqa: E731
            # (or the same video by name with the same final totals: a first reading's times can be off)
            ends = lambda ev: (ev.get("video"), ev.get("mode"), json.dumps(ev.get("final_live"), sort_keys=True))  # noqa: E731
            same = next((k for k in kept if vod_store.same_reading(c[3], as_doc(k[3])) or (c[3].get("final_live") and ends(c[3]) == ends(k[3]))), None)
            if same:
                out.append((c[2], same[2]))
            else:
                kept.append(c)
        use += [k[2] for k in kept]
    return sorted(use), out


def rebuild_all(folder: Path, videos: str | None = None) -> None:
    """Every saved reading in a folder (and the folders in it) worked out again with this version of the reader, no video needed.
    Their upload files are also copied into one folder, "refresh", ready to drop in the Scorekeeper together."""
    import shutil
    raws = sorted(f for f in folder.rglob("*_raw.json") if f.with_name(f.name.replace("_raw.json", "_events.json")).exists())
    if not raws:
        sys.exit(f"No saved readings (_raw.json with its _events.json) in {folder}.")
    raws, spare = fullest(raws)
    to = folder / "refresh"; to.mkdir(exist_ok=True)
    if spare:
        print(f"{len(spare)} older cop{'ies' if len(spare) != 1 else 'y'} left out: the same recording was read again since, with more in it")
        for f, k in spare:
            print(f"  {f.relative_to(folder)}   (using {k.relative_to(folder)})")
        print()
    names = [f.name.lower() for f in raws]
    print(f"Rebuilding {len(raws)} map{'s' if len(raws) != 1 else ''}, a few seconds each\n")
    done = 0; rows = []; lost = []
    for f in raws:
        sys.argv = [sys.argv[0], str(f)] + (["--videos", videos] if videos else [])
        try:
            r, gone = main()
            rows.append((f.name.replace("_raw.json", ""), *vod_check.summary(r.get("data_check"))))
            if gone:
                lost.append(gone)
            up = f.with_name(f.name.replace("_raw.json", "_upload.json")); shutil.copy2(up, to / (up.name if names.count(f.name.lower()) == 1 else f"{f.parent.name} {up.name}")); done += 1
        except Exception as ex:                 # one damaged reading mustn't stop the rest
            print(f"  skipped {f.name}: {type(ex).__name__}: {ex}")
        print()
    if rows:
        wide = max(len(x[0]) for x in rows)
        print("DATA CHECK")
        for name, ok, n, bad in rows:
            print(f"  {name:<{wide}}  {ok} of {n} passed" + (f"   look at: {', '.join(c['name'] for c in bad)}" if bad else ""))
        print()
    if lost:
        print(f"Headshots weren't looked at again for {len(lost)} map{'s' if len(lost) != 1 else ''}: the video wasn't found near the results.")
        for v in lost:
            print(f"  {v}")
        print('  If the videos are somewhere else, run this again with --videos and that folder. Everything else is up to date.\n')
    print(f"{done} of {len(raws)} rebuilt. Upload files for the app, all together: {to}")
    print("In the app: Scorekeeper, League Admin, VOD Results, Refresh Attached VODs, then drop every file from that folder in at once.")


def main():
    """Read or rebuild what the command line names. Returns (the results, a video it needed but couldn't find) for a map."""
    try:                                   # gamertags can have characters an older Windows console can't show
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Read a CODCaster VOD and write a local report (nothing is saved to the database).")
    ap.add_argument("video")
    ap.add_argument("--out", help="output folder (default: vod_results beside the video, in a Series NN folder when the video's name starts SeriesNN, or its tournament's)")
    ap.add_argument("--fps", type=int, default=vod.FPS, help="samples per second (default 4)")
    ap.add_argument("--picture", action="store_true", help="remake only the minimap picture of a video read before, then rebuild its results")
    ap.add_argument("--fix", action="store_true", help="enter by hand the weapon of kills the reader couldn't name (give the map's _events.json)")
    ap.add_argument("--at", help="with --fix: the one kill to set or correct, by its time (m:ss, as in the report)")
    ap.add_argument("--videos", help="when rebuilding: a folder to look for the videos in, if they aren't near their results")
    a = ap.parse_args()
    src = Path(a.video)
    if not src.exists():
        sys.exit(f"Can't find {src}")
    if src.is_dir():
        rebuild_all(src, a.videos)
        return None
    saved_file = src.name.endswith(("_raw.json", "_events.json"))
    out = Path(a.out) if a.out else src.parent if saved_file else default_out(src, a.picture)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time(); gone = None

    def progress(i, total):
        if total:
            print(f"\r  reading... {100 * i / total:4.0f}%", end="", flush=True)

    if a.fix:
        if not saved_file:
            sys.exit("--fix needs the map's saved results: its _events.json (or _raw.json) in vod_results.")
        stem = src.name.rsplit("_", 1)[0]
        r = json.loads((out / f"{stem}_events.json").read_text(encoding="utf-8"))
        raw = json.loads((out / f"{stem}_raw.json").read_text(encoding="utf-8"))
        fix_weapons(r, out, stem, a.at)
    elif src.name.endswith("_events.json"):
        sys.exit("Give the _raw.json to rebuild a map, or add --fix to enter weapons by hand.")
    elif a.picture:
        # a new minimap picture from the video, then the results rebuilt from the saved reading
        if src.name.endswith("_raw.json"):
            sys.exit("--picture needs the video itself (the picture is made from its frames).")
        stem = src.stem
        raw_f, ev_f = out / f"{stem}_raw.json", out / f"{stem}_events.json"
        if not raw_f.exists() or not ev_f.exists():
            sys.exit(f"Read this video first (no {raw_f.name} in {out}).")
        print(f"Remaking the minimap picture for {src.name}")
        png = vod.minimap_picture(str(src), a.fps, progress)
        old = json.loads(ev_f.read_text(encoding="utf-8"))
        raw = json.loads(raw_f.read_text(encoding="utf-8"))
        r = vod.build(raw, old.get("board"))
        r.update({k: old.get(k) for k in ("video", "video_fps", "board", "read_with", "marks_checked")})
        r["minimap"] = {"png": png, "w": vod.MINI[2] - vod.MINI[0], "h": vod.MINI[3] - vod.MINI[1], "v": vod.PICTURE}
        print(f"\r  picture made in {time.time() - t0:.0f}s, results rebuilt")
    elif src.name.endswith("_raw.json"):
        # rebuild the results from a saved reading (no video needed): <name>_raw.json and its <name>_events.json
        stem = src.name[:-len("_raw.json")]
        old = json.loads((src.parent / f"{stem}_events.json").read_text(encoding="utf-8"))
        raw = json.loads(src.read_text(encoding="utf-8"))
        r = vod.build(raw, old.get("board"))
        r.update({k: old.get(k) for k in ("video", "video_fps", "board", "minimap", "read_with")})
        print(f"Rebuilt {stem} from its saved reading")
        r, gone = look_at_marks(src, old, raw, r, a.videos)
        if gone:
            print(f"  headshots not looked at again: {gone} isn't near its results")
    else:
        print(f"Reading {src.name}")
        stem = src.stem
        raw, tail, vfps, mini_bg = vod.read_frames(str(src), a.fps, progress)
        print(f"\r  read in {time.time() - t0:.0f}s ({raw[-1]['t'] if raw else 0:.0f}s of video); checking the scoreboard...")
        try:
            board = vod.read_board(tail)
        except Exception as ex:                 # no end-of-game scoreboard to read: a short clip, not a whole map
            print(f"  skipped: couldn't read an end-of-game scoreboard ({type(ex).__name__}). Is this a clip rather than a"
                  f" whole map? Only whole maps (through the final scoreboard) can be read.")
            return
        keep = {"video": src.name, "video_fps": vfps, "board": vod.slim_board(board), "read_with": vod.READER_VERSION, "marks_checked": True,
                "minimap": {"png": mini_bg, "w": vod.MINI[2] - vod.MINI[0], "h": vod.MINI[3] - vod.MINI[1], "v": vod.PICTURE}}
        # save the reading straight away, so the results can always be rebuilt from it without the video
        (out / f"{stem}_raw.json").write_text(json.dumps(raw), encoding="utf-8")
        (out / f"{stem}_events.json").write_text(json.dumps(keep), encoding="utf-8")
        print("  working out the results...")
        r = vod.build(raw, board)
        # a closer look at the kill feed around kills that still have no weapon (a line up only for a moment)
        before = sum(1 for e in r["kills"] if e.get("weapon"))
        n = vod.second_look(str(src), raw, r, a.fps)
        if n:
            r = vod.build(raw, board)
            got = sum(1 for e in r["kills"] if e.get("weapon")) - before
            print(f"  second look at {n} kill{'s' if n != 1 else ''} without a weapon: {got} more read")
        # the kills the feed's letters never settled, by what each player's name looks like in this video
        sure = lambda q: sum(1 for e in q["kills"] if e.get("by") in ("feed", "killcam", "scoreboard") and e.get("weapon"))  # noqa: E731
        was = sure(r); n = vod.third_look(str(src), raw, r)
        if n:
            r = vod.build(raw, board)
            print(f"  third look at {n} kill{'s' if n != 1 else ''} the feed hid: {max(0, sure(r) - was)} more settled")
        r.update(keep)
        print(f"  done in {time.time() - t0:.0f}s")
    r["data_check"] = vod_check.check(r, raw)      # (before weapons entered by hand: it's the reading that's checked)
    hand = apply_manual(r, out, stem)
    (out / f"{stem}_events.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
    (out / f"{stem}_raw.json").write_text(json.dumps(raw), encoding="utf-8")
    (out / f"{stem}_report.html").write_text(report(r), encoding="utf-8")
    (out / f"{stem}_upload.json").write_text(json.dumps(upload_file(r), separators=(",", ":")), encoding="utf-8")
    ok = sum(c["ok"] for c in r["checks"])
    print(f"  {vod.MODES.get(r['mode'], r['mode'])}{' on ' + r['map'] if r.get('map') else ''}, {len(r['players'])} players")
    print(f"  checks: {ok}/{len(r['checks'])} match the scoreboard" if r["board_read"] else "  checks: end-of-map scoreboard not found")
    ks = [e for e in r["kills"] if e.get("killer") and not e.get("team_kill")]
    named = sum(1 for e in ks if e.get("weapon")); seen = sum(len(v) for v in (r.get("guns_seen") or {}).values())
    tks = sum(1 for e in r["kills"] if e.get("team_kill"))
    print(f"  weapons: {named} of {len(ks)} kills' weapon read from the kill feed{f' ({hand} entered by hand)' if hand else ''}, {seen} stretches of a player's gun seen in their view"
          + (f", {tks} team kill{'s' if tks != 1 else ''}" if tks else ""))
    fc = sum(len(v) for v in (r.get("facing") or {}).values()); alive = sum(len(v) for v in (r.get("positions") or {}).values())
    extra = [f"facing read on {round(100 * fc / alive) if alive else 0}% of player spots"]
    if r.get("hill_states"):
        extra.append(f"hill state read for {mmss(int(sum(b - a for a, b, _ in r['hill_states'])))}")
    lz = ((r.get("hijack") or {}).get("loose")) or []
    if lz:
        extra.append(f"Spike reset countdown ran {len(lz)} times ({sum(1 for x in lz if x['reset'])} ran out)")
    print("  " + ", ".join(extra))
    for c in r["checks"]:
        if not c["ok"]:
            print(f"    MISMATCH {c['player']}: {c['stat']} video {c['video']} vs scoreboard {c['scoreboard']}")
    for ln in check_lines(r):
        print("  " + ln)
    for w in away_lines(r):
        print(f"  possible away time: {w} (check it when you attach the VOD)")
    print(f"  report: {out / (stem + '_report.html')}")
    print(f"  for the app: {out / (stem + '_upload.json')}")
    return r, gone


if __name__ == "__main__":
    main()