"""Glossary: what every stat means and how MAR is calculated."""
from html import escape

import streamlit as st

from cbl import data
from cbl.stats import mar as marmod
from cbl.ui import film_kit as FK, find, page, styles as ui

page.start("Glossary")
season = page.header("Glossary", allow_all=False)
ts = data.titles()
cfg = ts.get(season, {})
MODEN = {"HP": "Hardpoint", "SND": "Search and Destroy", "OVL": "Overload", "HJ": "Hijack"}

# what else people call them, for the search box: only words that aren't in the name already
ALSO = {"K/D": "kd ratio", "Non-traded kills": "ntk clean kills", "Best Streak": "killstreak in a row", "Fight win %": "gunfight engagement win rate", "Finishing": "steals stolen kills damage per kill",
        "Hill time": "hp time objective", "Contested hill time": "contest", "First Bloods": "opening kill entry", "Plants": "bomb", "Defuses": "ninja", "Dunks": "carry score", "Remote plants": "throw in",
        "Interceptions": "pick off", "Slaying": "radar kills", "Archetype": "playstyle type", "Expected": "projected over under", "Win chance": "odds favorite probability", "Rating": "elo skill",
        "OCR": "tesseract text reading", "Best With and Worst Against": "wrapped teammate enemy nemesis duo", "Fill-in / replacement": "sub", "Pressure map": "clutch close deciding", "VOD": "video youtube recording",
        "Trade": "refrag avenge", "Deaths Traded": "refrag avenged", "Teammates Traded": "refrag avenge", "Trading": "refrag", "Fighting With Backup": "alone solo support", "Fight Range": "distance",
        "Multi-Kill": "double triple 2 piece 3 piece", "Weapon Identity": "gun class loadout", "Rotation": "rotate p1 p2 p3", "Rotations": "rotate late early", "New Hill Duels": "break new point", "Hill Break": "retake",
        "Spawn Change": "flip", "Spawn Trap": "trapped stuck", "Holding Spawns": "block anchor", "Leads and Comebacks": "choke throw come back", "Round Impact": "kast valorant", "Clutch": "1v1 1v2 1v3 last alive",
        "Last Alive": "1v1 1v2 1v3 clutch", "After the Plant": "retake post plant", "Site Hit": "push execute", "Tug of War": "hijack chart", "Fresh Spike": "respawn neutral", "Pace": "speed fast slow aggression",
        "Into a Fight": "time to first fight", "Movement Mix": "camping still", "What Stands Out": "strengths weaknesses", "Heatmaps": "heat map", "Scouting Report": "radar", "Role": "archetype nickname",
        "Kills Grid": "h2h matrix", "Who Kills Who": "h2h", "Kill Momentum": "run swing", "Match length": "time duration", "Unanswered run": "streak momentum", "Small sample": "few maps"}
ui.html(ui.note("What every stat on the site means and how it's calculated. The season picker changes the modes and MAR values shown, since each game has its own.", 0, 15))
jumps = [("mar", "MAR"), ("core", "Core Stats"), ("hp", "Hardpoint"), ("snd", "Search and Destroy"), ("ovl", "Overload"),
         ("hj", "Hijack"), ("film", "Film Room / Advanced Stats"), ("radar", "Playstyle Radar"), ("proj", "Projections"), ("ocr", "Screenshot Entry"), ("other", "Other Terms")]
# jump links styled as the site's boxed buttons
ui.html(f"<style>.cb-gjump a{{color:{ui.INK} !important; text-decoration:none !important; min-height:40px; display:inline-flex; align-items:center; "
        f"padding:0 14px; border:1px solid {ui.RULE}; border-radius:2px; background:transparent; box-sizing:border-box}}"
        f".cb-gjump a:hover{{border-color:{ui.INK}}}html{{scroll-behavior:smooth}}</style>"
        f"<nav class='cb-gjump' style='display:flex; flex-wrap:wrap; gap:8px; margin-top:18px; font-size:14px'>"
        + "".join(f"<a href='#{i}' target='_self'>{l}</a>" for i, l in jumps) + "</nav>")
# the search box: glossary.js does the looking. (Its styles are in the same piece, so the two come and go together; they're Find a Visual's.)
st.markdown(f"""<div><style>{find.css().strip().replace(".cbf ", ".cbgf ").replace(".cbf:", ".cbgf:").replace(".cbf.", ".cbgf.").replace(".cbf)", ".cbgf)")}
[data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] .cbgf) {{ position:sticky; top:-2px; z-index:30; }}
@media (max-width:768px) {{ [data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] .cbgf) {{ top:54px; }} :root {{ --gj:142px; }} }}
.cbgf {{ background:{ui.BG}; margin-top:14px; }} .cbgf.stuck::before {{ content:""; position:absolute; left:-1px; right:-1px; bottom:calc(100% + 1px); height:14px; background:{ui.BG}; }} .cbgf.typed em {{ display:block; }} .cbgf input {{ cursor:text; }}
.cb-term[data-off], .cbg-set[data-off], #mar[data-off], #film[data-off], .cbgf-m[hidden], .cbgf-n[hidden] {{ display:none !important; }}
html.cbgf-on .cb-gjump, html.cbgf-on .cbg-intro, html.cbgf-on [class*="st-key-gl_how"] {{ display:none !important; }}
html.cbgf-on .cbg-set > div:first-child, html.cbgf-on #mar > div:first-child, html.cbgf-on #film > div:first-child {{ margin-top:22px !important; }}
.cbgf-m {{ all:unset; box-sizing:border-box; display:inline-flex; align-items:center; min-height:36px; padding:0 14px; margin-top:16px; border:1px solid {ui.RULE2}; font-size:14px; color:{ui.INK}; cursor:pointer; }}
.cbgf-m:hover, .cbgf-m:focus-visible {{ border-color:{ui.INK}; }} .cbgf-n {{ padding:28px 0 60px; font-size:15px; color:{ui.MUTED}; }}
::highlight(cbgf) {{ background-color:color-mix(in srgb, {ui.BLUE} 34%, transparent); }}
</style><div class='cbgf' role='search'><svg viewBox='0 0 20 20' aria-hidden='true'><path d='M8.8 3.2a5.6 5.6 0 1 0 0 11.2a5.6 5.6 0 1 0 0-11.2M13 13l4 4' fill='none' stroke='currentColor' stroke-width='1.5' stroke-linecap='round'/></svg>
<input type='text' id='cbgf' aria-label='Find a Stat' placeholder='Find a Stat' autocomplete='off' autocapitalize='off' autocorrect='off' spellcheck='false' enterkeyhint='search'/><em></em>
<button type='button' class='cbf-x' aria-label='Clear'><svg viewBox='0 0 12 12' aria-hidden='true'><path d='M2 2l8 8M10 2l-8 8' fill='none' stroke='currentColor' stroke-width='1.6' stroke-linecap='round'/></svg></button></div></div>""".replace("\n", " "), unsafe_allow_html=True)
st.markdown("<div class='cbgf-top'><button type='button' class='cbgf-m' hidden></button><div class='cbgf-n' hidden>Nothing by That Name. Try a Stat, a Mode or a Page.</div></div>", unsafe_allow_html=True)


def note_ink(text, top=8, size=15):
    return f"<p data-sc style='margin:{top}px 0 0; font-size:{size}px; line-height:1.55; max-width:720px'>{text}</p>"   # reference text: sentence case


def section(id_, title, rule=False):
    more = " data-w='mar maps above replacement war value mvp kill equivalents ke kpw conversions replacement worked example'" if id_ == "mar" else "" if id_ == "film" else " class='cbg-set'"
    return f"<section id='{id_}'{more} style='scroll-margin-top:var(--gj, 84px)'>" + ui.h2(title, margin_top=56, rule=rule)


# ------------------------------------------------------------------ MAR
src_id = season if cfg.get("calibrated", True) else cfg.get("borrow_from")
src = ts.get(src_id, {})
ver = (src.get("mar_versions") or [{}])[-1] or src.get("mar", {})
e = data.engine(src_id) if src_id else None
attrs = {}
if e is not None and not e.empty:
    base = e.pm.drop(columns=["ke", "kpw", "mar", "c_net", "c_obj", "c_play", "c_repl"], errors="ignore")
    attrs = marmod.compute(base, src).attrs
avg = attrs.get("avg3", {})
modes = dict(ver.get("modes", {}))
if not (modes.get("HJ") or {}).get("dunk"):   # a borrowed title has no Hijack; show this season's own Hijack values
    own = ((cfg.get("mar_versions") or [{}])[-1] or cfg.get("mar", {})).get("modes", {}).get("HJ") or {}
    if own.get("dunk"):
        modes["HJ"] = own
        now = data.engine(season)                 # what a map of Hijack is worth this season so far, and what players average on one
        hj = now.pm[now.pm["mode"] == "HJ"] if not now.empty else None
        if hj is not None and len(hj):
            mine = marmod.compute(now.pm.drop(columns=["ke", "kpw", "mar", "c_net", "c_obj", "c_play", "c_repl"], errors="ignore"), cfg, src, e.pm if e is not None else None).attrs
            attrs.setdefault("replacement", {})["HJ"] = mine.get("replacement", {}).get("HJ")
            three = hj[hj.team_size == 3]
            modes["HJ"] = dict(own, kpw=float(three.kpw.iloc[-1]) if len(three) else None)
            for k, v in mine.get("avg3", {}).items():
                avg.setdefault(k, {})["HJ"] = v.get("HJ", 0)
steps = [("Net kills", "Kills minus deaths for the map."),
         ("Add objective and playmaking", "Objective stats (hill time, overloads, carrier kills, plants, and Hijack's dunks, remote plants and interceptions) and playmaking (assists, opening duels, kills as carrier) "
                                          "become kill-equivalents (KE), compared with the average for that mode and lobby size."),
         ("Compare to a fill-in", "Subtract what a replacement-level player produces in that mode. This is the Replacement Credit on the Players page."),
         ("Convert to map wins", "Divide by how many KE it takes to swing one map in that mode.")]
stp = "".join(f"<div style='padding:14px 0; border-bottom:1px solid {ui.RULE}'><div style='{ui.CAP}; color:{ui.BLUE}'>"
              f"Step {i + 1}</div><div style='font-size:16px; font-weight:600; margin-top:4px'>{t}</div>"
              f"<div style='font-size:14px; color:{ui.MUTED}; margin-top:4px; line-height:1.5'>{b}</div></div>" for i, (t, b) in enumerate(steps))
html = (section("mar", "MAR · Maps Above Replacement")
        + note_ink("Map wins a player added over a fill-in. A MAR of +1.0 means about one extra map won. It's the CB League version of baseball's WAR, "
                  "and the top MAR in a series is that series' MVP.", 8, 15)
        + note_ink(f"MAR combines slaying, objective play and playmaking into one number, calibrated on real {src.get('short', '')} results.", 8, 15)
        + "<div style='display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 180px), 1fr)); column-gap:24px; "
          f"border-top:2px solid {ui.INK}; margin-top:16px'>{stp}</div>")

if not cfg.get("calibrated", True):
    html += ui.empty_box(f"{cfg.get('name', season)} isn't calibrated yet",
                         f"MAR starts from {src.get('name', 'last season')}'s values and blends in {cfg.get('name', 'this season')}'s own as maps are played, "
                         f"reaching an even mix at {cfg.get('provisional_maps', 8)} maps per mode. A brand-new mode borrows the closest mode's values "
                         "(Overload for Hijack) and shows a Provisional tag until then. Conversions for any new mode are set in the season's settings once "
                         "its scoreboard is known. The values below are the ones being borrowed, plus this season's own Hijack values.")

if modes:
    f2 = lambda v: f"{v:.2f}"  # noqa: E731
    a = avg.get("a", {})
    conv = [("Net kill (kills − deaths)", "Base unit", "Slaying · every mode", "—")]
    if "HP" in modes:
        conv.append(("Hill time", f"{modes['HP'].get('hill_sec_per_kill', 2.5):g} sec = 1 kill", "Objective · Hardpoint", ui.mmss(avg.get("hill", {}).get("HP", 0))))
    if "OVL" in modes:
        m = modes["OVL"]
        conv += [("Overload", f"{m.get('overload', 3):g} kills", "Objective · Overload", f2(avg.get("ovl", {}).get("OVL", 0))),
                 ("Carrier kill", f"+{m.get('carrier_kill', 1.5):g} kills", "Objective · Overload", f2(avg.get("ck", {}).get("OVL", 0)))]
    if "SND" in modes:
        conv.append(("Plant", f"{modes['SND'].get('plant', 1):g} kill", "Objective · Search and Destroy", f2(avg.get("pl", {}).get("SND", 0))))
    if (modes.get("HJ") or {}).get("dunk"):
        m = modes["HJ"]
        conv += [("Dunk", f"{m.get('dunk', 3):g} kills", "Objective · Hijack", f2(avg.get("dk", {}).get("HJ", 0))),
                 ("Remote plant", f"{m.get('remote_plant', 2.5):g} kills", "Objective · Hijack", f2(avg.get("rp", {}).get("HJ", 0))),
                 ("Interception", f"{m.get('interception', 1.5):g} kills", "Objective · Hijack", f2(avg.get("itc", {}).get("HJ", 0)))]
    conv.append(("Assist", f"{ver.get('assist', 0.25):g} kill", "Playmaking · every mode",
                 " · ".join(f"{a[k]:.1f} {({'HP': 'HP', 'SND': 'SnD', 'OVL': 'OVL'}).get(k, k)}" for k in ("HP", "SND", "OVL") if k in a)))
    if "SND" in modes:
        conv.append(("First-blood margin", f"{modes['SND'].get('fb_margin', 0.5):g} kill", "Playmaking · Search and Destroy", ui.sg(avg.get("fbn", {}).get("SND", 0), 2)))
    if "OVL" in modes:
        conv.append(("Kill as carrier", f"{modes['OVL'].get('kill_as_carrier', 1):g} kill", "Playmaking · Overload", f2(avg.get("kac", {}).get("OVL", 0))))
    rows = "".join(f"<div style='display:grid; grid-template-columns:minmax(0,1fr) auto; gap:2px 12px; padding:11px 0; border-bottom:1px solid {ui.RULE}'>"
                   f"<span style='font-size:14px; font-weight:600'>{s}</span><span style='font-size:14px; font-weight:600; text-align:right; color:{ui.BLUE}'>{w}</span>"
                   f"<span style='font-size:12px; color:{ui.MUTED}'>{m}</span><span style='font-size:12px; color:{ui.MUTED}; text-align:right'>3v3 avg {v}</span></div>"
                   for s, w, m, v in conv)
    rep = attrs.get("replacement", {})
    v1 = lambda v: f"{v:.1f}".replace("-", "−") if v else "—"  # noqa: E731  (none yet: a mode this season brought, before its first map)
    pm_rows = [[MODEN.get(k, k) + (f" ({cfg.get('short', season)})" if k == "HJ" and src_id != season else ""), v1(rep.get(k, m.get("replacement"))), v1(m.get("kpw"))] for k, m in modes.items()]
    kp = {k: m.get("kpw") or 0 for k, m in modes.items()}
    ratio = (kp["HP"] / kp["SND"]) if kp.get("SND") and kp.get("HP") else None
    k4 = attrs.get("kpw_4v4", {})
    four = ", ".join(f"{MODEN[k].replace('Search and Destroy', 'SnD')} {v:.1f}" for k, v in sorted(k4.items(), key=lambda x: -x[1]))
    # worked example: the season's top player, latest Hardpoint map
    ex = ""
    if e is not None and not e.empty and "HP" in modes:
        top = e.pm.groupby("player").mar.sum().idxmax()
        hp = e.pm[(e.pm.player == top) & (e.pm["mode"] == "HP") & (e.pm.team_size == 3)]
        if len(hp):
            r = hp.sort_values("seq").iloc[-1]; k = r.kpw
            ke = (r.c_net + r.c_obj + r.c_play) * k
            lines = [(f"Net kills ({int(r.kills)} − {int(r.deaths)})", ui.sg(r.c_net * k, 1), 400, ui.INK),
                     (f"Objective: hill time {ui.mmss(r.hill_time)} vs {ui.mmss(avg.get('hill', {}).get('HP', 0))} avg", ui.sg(r.c_obj * k, 1), 400, ui.INK),
                     (f"Playmaking: assists {int(r.assists) if r.assists == r.assists else '—'} vs {a.get('HP', 0):.1f} avg", ui.sg(r.c_play * k, 1), 400, ui.INK),
                     ("Kill-equivalents", f"{ke:.1f}", 500, ui.INK),
                     (f"Above replacement ({ke:.1f} + {r.c_repl * k:.1f})", f"{ke + r.c_repl * k:.1f}", 400, ui.INK),
                     (f"MAR ({ke + r.c_repl * k:.1f} ÷ {k:.1f})", ui.sg(r.mar, 2), 600, ui.BLUE)]
            ex = (f"<div style='margin-top:20px; padding:16px; background:{ui.PANEL}'><div style='{ui.CAP}; "
                  f"color:{ui.MUTED}'>Worked example</div><div style='font-size:15px; font-weight:600; margin-top:4px'>"
                  f"{top} · Hardpoint on {r['map']} · Series {int(r.series_no)}</div>"
                  + "".join(f"<div style='display:flex; justify-content:space-between; gap:12px; padding:7px 0; border-bottom:1px solid {ui.RULE}; font-size:14px'>"
                            f"<span>{l}</span><span style='font-weight:{w}; color:{c}'>{v}</span></div>" for l, v, w, c in lines) + "</div>")
    html += ("<div style='display:grid; grid-template-columns:repeat(auto-fit, minmax(max(300px, 45%), 1fr)); gap:32px 48px; margin-top:32px'>"
             f"<div>{ui.label('Conversions · ' + src.get('name', ''))}<div style='border-top:2px solid {ui.INK}; margin-top:10px'>{rows}</div></div>"
             f"<div>{ui.label('Per mode · ' + src.get('name', ''))}"
             + ui.table([("Mode", "left"), ("Replacement KE", "right"), ("KE per map win", "right")], pm_rows, min_width=300)
             + (ui.note(f"A kill matters more where kills are scarce: one SnD kill is worth about {ratio:.1f} Hardpoint kills.", 8, 13) if ratio else "")
             + (f"<div style='margin-top:16px; padding:12px 14px; background:{ui.PANEL}; border-left:3px solid {ui.BLUE}'><div style='font-size:14px; font-weight:600'>4v4 maps</div>"
                + ui.note("Four players share the objective, so hill time, overloads, carrier kills, plants and kills as carrier are compared with three-quarters "
                          f"of the 3v3 average. 4v4 maps are also won by bigger margins, so a win takes more KE: {four}. These start from a simple estimate "
                          "and move toward the real 4v4 numbers as more 4v4 maps are played.", 4, 13) + "</div>" if four else "")
             + ex + "</div></div>")
ui.html(html + "</section>")

# ------------------------------------------------------------------ terms
T = lambda term, abbr, means, how="": (term, abbr, means, how)  # noqa: E731
groups = [
    ("core", "Core Stats", [
        T("K/D", "Kill/death ratio", "Kills divided by deaths.", "Always total kills over total deaths, never an average of each map’s K/D, so one huge map can’t skew it."),
        T("+/-", "Plus/minus", "Kills minus deaths.", "Positive means you got more kills than you gave up."),
        T("Non-traded kills", "NTK", "Kills the other team didn’t answer by immediately killing you back.", "Counted inside kills, so it isn’t added to MAR separately."),
        T("Damage", "Dmg", "Total damage dealt to enemies in a map.", "Mostly turns into kills, so MAR doesn’t count it separately to avoid double-counting."),
        T("Assists", "A", "Damaged an enemy that a teammate finished.", "Worth a quarter of a kill in MAR (Playmaking)."),
        T("Best Streak", "Streak", "Most kills in a row without dying in a single map."),
        T("Match length", "mm:ss", "How long the map lasted, from the caster scoreboard. Recorded from Modern Warfare 4 on.",
          "Used for per-minute stats like fights per minute."),
        T("Fights per minute", "Engagements", "Kills plus deaths per minute: how often a player is in a fight.", "Needs match length, so it starts with MW4."),
        T("Fight win %", "", "Kills divided by kills plus deaths: the share of fights a player won.",
          "Carries the same information as K/D, on a 0–100% scale that pairs with fights per minute."),
        T("Finishing", "Kills above expected", "Kills per map beyond what a player’s damage usually turns into, using the league-wide damage-to-kills line for each mode.",
          "Positive means they finish their fights; negative means teammates often get the kill. Not added to MAR, since kills already count there.")]),
    ("hp", "Hardpoint", [
        T("Hill time", "Seconds on the hardpoint", "Time spent standing in the active hill. Teams score a point per second of control, first to 250.",
          "In MAR, 2.5 seconds of hill time is worth one net kill."),
        T("Objective kills", "Obj kills", "Kills on or around the active hill."),
        T("Average hill time", "Avg hill", "Hill time per hill played, as the caster scoreboard shows it. A map can be 7 hills or 12, so this compares maps of any length.", "From Modern Warfare 4 on; not part of MAR."),
        T("Contested hill time", "Contested", "Time spent on the hill while an enemy was on it too, so neither team was scoring. It isn’t part of hill time: the two together are all the time a player stood on the hill.", "From Modern Warfare 4 on; not part of MAR."),
        T("Kills per hill", "K/hill", "Kills per hill played, as the caster scoreboard shows it.",
          "Saved exactly as shown. The game sometimes leaves out the hill the map ended on, so it can be a little off from kills divided by hills."),
        T("Damage per hill", "Dmg/hill", "Damage per hill played, as the caster scoreboard shows it.", "Saved exactly as shown, like kills per hill.")]),
    ("snd", "Search and Destroy", [
        T("First Bloods", "FB", "Got the first kill of a round, opening a 4v3 (or 3v2)."),
        T("First deaths", "FD", "Died first in a round. Lower is better."),
        T("First-blood margin", "FB ±", "First Bloods minus first deaths.", "In MAR (Playmaking), each net first blood is worth half a kill."),
        T("Plants", "Bomb plants", "Bombs planted.", "In MAR (Objective), each plant is worth one kill."),
        T("Defuses", "Bomb defuses", "Bombs defused.", "From Modern Warfare 4 on; not part of MAR."),
        T("Kills per round", "K/round", "Kills divided by rounds played (both teams' rounds won added together).",
          "Worked out from the totals over a season, so a map that went 11 rounds counts for more than one that went 6."),
        T("Damage per round", "Dmg/round", "Damage divided by rounds played.")]),
    ("ovl", "Overload", [
        T("Overloads", "OVL", "Scored by carrying the device into the enemy goal.", "In MAR, each overload is worth three kills."),
        T("Carrier kills", "CK", "Kills on the enemy carrier, stopping a possible score.", "In MAR, each is worth an extra 1.5 kills on top of the kill itself."),
        T("Kills as carrier", "KAC", "Kills while carrying the device.", "In MAR (Playmaking), each is worth an extra kill.")]),
    ("hj", "Hijack", [
        T("Hijack", "Mode", "One Data Spike spawns mid-map. Teams carry or pass it to the enemy Comm Station and plant it, by dunking it "
                            "on foot or throwing it in from range. A planted Spike keeps uploading points until the defenders clear it. First "
                            "to 300 over two rounds, or the higher score when time runs out."),
        T("Data uploaded", "Data", "Points a player's plants earned for their team: 30 for a dunk or 15 for a remote plant, then 1 a second "
                                   "while the Spike stays planted, up to 30 more. A team's score is its players' data uploaded added up.",
          "Read from the caster scoreboard, where each team's column must add up to its score. Not counted in MAR on its own: it's mostly "
          "the points from that player's dunks and remote plants, which MAR already counts."),
        T("Plants", "Hijack", "Every Data Spike a player planted at the enemy Comm Station: dunks plus remote plants. Separate from Search and "
                              "Destroy bomb plants."),
        T("Dunks", "Hijack", "Plants made by carrying the Spike into the Comm Station on foot. Worth 30 points straight away; the carrier "
                             "has to break into the enemy base to do it.", "In MAR, each dunk is worth three kills, the same as an overload."),
        T("Remote plants", "Remote", "Plants made by throwing the Spike onto the Comm Station from a distance, often from a set lineup. Worth 15 "
                                     "points straight away; safer, but the throw can be shot down or caught.",
          "In MAR, each remote plant is worth 2.5 kills: a little less than a dunk."),
        T("Passes", "Hijack", "Passes a teammate caught, as the game counts them. A Spike that lands and gets picked up off the floor isn’t one."),
        T("Interceptions", "Int", "Enemy throws caught or shot out of the air, taking the Spike away mid-pass.",
          "In MAR, each is worth 1.5 kills, like a carrier kill in Overload: it stops a likely score.")]),
    ("radar", "Playstyle Radar", [
        T("Slaying", "Spoke", "Kills, K/D and damage per map combined."),
        T("Objective", "Spoke", "Hill time (counts double), overloads, and Hijack plants (a dunk counts as two thrown in). Carrier kills count toward Defense instead. A mode the season doesn't have is left out."),
        T("Playmaking", "Spoke", "Plays that create an advantage: first bloods, SnD plants and kills while carrying the overload."),
        T("Defense", "Spoke", "Stopping the other team: carrier kills, Hijack interceptions, kills that weren’t traded back, and staying alive."),
        T("Clutch", "Spoke", "How much better a player’s MAR is on pressure maps than on other maps. Pressure maps: a team can clinch the series, "
                             "or the map was close (Hardpoint by 25 or fewer, SnD 6–5, Overload by 1, Hijack by 30 or fewer)."),
        T("Steadiness", "Spoke", "How rarely a player has a bad night (70%) plus how often they have a good one (30%). A bad night is a map well below your own norm "
                                 "and below the league’s typical map. A quiet night that’s still above league level doesn’t count against you.",
          "Small samples are pulled lightly toward the league average."),
        T("Archetype", "", "A one-line identity built from each player’s own strongest areas across every stat and mode, recalculated every season."),
        T("Signature chips", "", "Stats where a player ranks #1 or #2 among the regulars that season.")]),
    ("proj", "Projections", [
        T("Expected", "Projection", "The middle of 20,000 simulated maps for that player on that map, built from every map they've played this season and last, "
                                    "each judged against the average player in its mode.",
          "How they play overall counts the most. How they play in respawn or Search, this season, and on this map each move it a little, and more as maps back it up."),
        T("Likely range", "8 in 10", "Where 8 of every 10 simulated maps land. For small whole-number stats (first bloods, overloads) it is the narrowest range "
                                     "that still covers at least 8 in 10."),
        T("Chance to reach", "", "The share of simulated maps at or above a target you pick, like 40+ kills."),
        T("Confidence", "Low · Medium · High", "How settled a player's average is for that stat. More maps settle it, and newer ones count more.",
          "First bloods, overloads and plants are small numbers that move a lot from map to map, so they settle the slowest."),
        T("Track record", "", "Maps already played, re-projected using only the games before them, then compared with what actually happened."),
        T("Rating", "Matchup Preview", "One number for a player's form across every stat: MAR, K/D, damage, objective play and assists. 1500 is the league average.",
          "Best stretches count extra and recent maps count a bit more. A new season starts from last season's form at half weight."),
        T("Win chance", "Matchup Preview", "How often one side should take a map from the other, from the gap between their average ratings: 50 points is about 57%, 100 points about 64%.")]),
    ("ocr", "Screenshot Entry", [
        T("Fill From Screenshot", "Scorekeeper", "Fills in a whole map from a picture of the Codcaster scoreboard: mode, map, score, game time and every player's stats.",
          "Works for Hardpoint, Search and Destroy and Hijack, 2v2 to 4v4, in Modern Warfare 4 and Black Ops 7."),
        T("OCR", "Optical character recognition", "Software that reads text from a picture. The site uses Tesseract, a free, open-source OCR engine that runs on "
                                                  "the site's own server, so screenshots never go to an outside service.",
          "Tesseract only reads characters. Finding the board, knowing which number belongs to which stat, and checking the results is done by the site."),
        T("How a board is read", "", "The site finds the scoreboard by its two colored team lines (Alpha and Bravo), then reads each column from its known "
                                     "position. Every cell is enlarged and cleaned up first, and each column may only contain the characters that fit it: "
                                     "digits for damage, a slash for kills/deaths, a colon for times.",
          "Because it's measured from the team lines, any screenshot size or crop works as long as the whole scoreboard is in the picture. A full-size PNG "
          "(1920 × 1080 or larger) reads best."),
        T("Yellow cells", "Needs a look", "A number the reader wasn't sure of. Each one shows its reason on hover, and fixing the number clears it.",
          "Reasons: faint (Tesseract reported low confidence), two readings disagree (a second pass with different image settings read something else), "
          "couldn't read it, or doesn't add up (see the next term)."),
        T("Math checks", "", "Numbers are checked against each other: non-traded kills and best streak can't exceed kills, average hill time can't exceed "
                             "hill time, and on a final scoreboard one team should be on 250 (Hardpoint) or 6 (SnD).",
          "Search and Destroy gets the strongest check: kills per round and damage per round must match kills and damage divided by the rounds played, "
          "and first bloods and first deaths must each add up to the number of rounds. In Hijack, each team's data uploaded must add up to "
          "its score. A misread number almost always breaks one of these."),
        T("Who Is Who", "Matching players", "Each scoreboard row is matched to a league player by their saved gamertags. Capitals, spaces, underscores "
                                            "and special characters are ignored, so small misreads still match.",
          "Rows that don't match (bots, or a gamertag that isn't saved yet) are picked from a dropdown. Within a session the site remembers those picks, "
          "so later maps with the same names fill in by themselves. Those picks are never saved to anyone's profile."),
        T("Mid-game scoreboard", "Warning", "A scoreboard captured before the map ended. Spotted by the streak column reading Current Streak instead of "
                                            "Highest Streak, and flagged before anything is filled in."),
        T("What's saved", "", "Only the numbers, after a person checks the review and presses Save, the same as typing them in. The screenshot itself "
                              "is never stored.")]),
    ("other", "Other Terms", [
        T("Series MVP", "Top MAR", "The player with the highest MAR in a series."),
        T("Best With and Worst Against", "Players and Wrapped", "Who a player wins the biggest share of maps with on the same team, and who they win the smallest share against on the other. It counts maps, not series, from 3 maps on.",
          "One person can be both: they win a lot together, and lose to them the most when they're apart. More maps count for more, so 3–8 against someone says more than 2–6. Nobody is picked out when two are tied."),
        T("Fill-in / replacement", "", "A bad-but-playable game: the 20th-percentile performance in that mode. MAR measures everyone against it."),
        T("Small sample", "Tag", "Shown when a number is built on few maps (under 10 overall, under 5 in one mode), so it can swing a lot."),
        T("Rivalry", "", "Two exact lineups that have met at least twice. Tagged small sample until the third meeting."),
        T("Pressure map", "", "A map where one team could clinch the series, or one that finished close (Hardpoint by 25 or fewer, SnD 6–5, Overload by 1, Hijack by 30 or fewer)."),
        T("Ended early", "Tag", "A series that stopped before either team reached the wins needed for its best-of.",
          "The Scorekeeper records the result when it ends: the leading team by default, or no result if it was tied.")])]
# ------------------------------------------------------------------ Film Room / Advanced Stats
# Everything below comes from recorded maps (VODs) read by the VOD reader. Kept apart from the scoreboard stats above,
# because it only covers the maps that were recorded.
film_groups = [
    ("fvod", "The VOD Reader", [
        T("VOD reader", "Where the Advanced stats come from", "A program that watches a recorded CODCaster broadcast of a map and turns what's on screen into a timeline: "
                                                        "every kill and death, every score change, every objective moment, and where every player stood.",
          "Run after the games and attached to the saved map it belongs to. It only adds detail to that map: it never changes the map's saved stats."),
        T("VOD'd map", "Coverage", "A saved map with a recording attached. Only these feed the Film Room and the Advanced side of Visualizations.",
          "Black Ops 7 has none, and not every Modern Warfare 4 map gets recorded, so every figure says how many maps it's from, and a "
          "Small Sample tag shows when it's under 3."),
        T("CODCaster overlay", "What gets read", "The spectator view's on-screen information: both team tables, the score, the clock, the banner under the score "
                                                "(\"Hardpoint Available\", \"Has Bomb\"…), the kill feed and the minimap."),
        T("Four looks a second", "Sampling", "The video is read 4 times every second (every 15th frame of a 60 fps recording). The kill feed is also read halfway "
                                             "between, so a feed line that's up for well under a second is still caught.",
          "A frame only counts when the overlay is clearly on screen: it's hidden during killcams, Match Point and the end screen."),
        T("Digit matching", "Reading the numbers", "The team tables and the scores use one fixed font, so each character is cut out and matched against stored "
                                                   "examples of that font. It takes microseconds a number.",
          "Tesseract (see OCR above) is used only for things that change rarely: the banner, the clock and the player names."),
        T("Counts never go down", "Cleaning the numbers", "Kills, deaths, hill time and plants only ever go up, so for each player the reader keeps the longest run "
                                                          "of readings that never goes down. One bad reading, too high or too low, can't drag the rest with it.",
          "The skull beside a player's row gives the exact moment of each death."),
        T("Data Check", "Checking the reader", "After every read, the results are tested against everything else on screen, so a mistake the final scoreboard can't show still gets caught.",
          "The game shows nearly everything twice: a kill is on the feed and in two players' counts, a hill's holder is a marker and a score ticking up, a plant is a banner and a number. "
          "The check compares them, and looks for things that can't happen: a dead player shooting, someone crossing the map in a quarter second. It also hides player "
          "numbers it did read, guesses where they were, and measures how far off the guess is. VOD Results shows how each recording did."),
        T("Kill feed", "Who killed whom", "Each line of the feed becomes one kill: the killer and the player killed (told apart by team color and name width), "
                                          "the weapon icon, and the headshot and wallbang markers.",
          "A line is followed as it drifts up the feed and timed at its first sighting; a line seen fewer than 3 times is treated as noise. Both names in "
          "the same color is a team kill. The last kill of an SnD round is often up for a fifth of a second, so its weapon is read from the Final Kill replay."),
        T("Minimap", "Where everyone is", "The broadcast minimap shows the whole map, north up, never rotating or zooming, so a spot on it is the same spot in every "
                                          "game. Each player is a team-colored arrow with their scoreboard number beside it, so the number says who it is and the "
                                          "arrow which way they're facing.",
          "Spots are kept once a second. A spot that jumps far away and straight back is a misread and is dropped; a jump that stays (a respawn) ends the "
          "route there, so a route never shoots across the map."),
        T("VOD", "The video itself", "A map's recording on YouTube, played in the Film Room with its moments to jump to. The one with the reader's marks shows what it saw drawn on top: what it read on the scoreboard and kill feed, every "
                                      "player's spot on a radar, and each kill as it was counted (trade, opening kill, fight won).",
          "Linked with the VOD button in the Scorekeeper's VOD Results. The marks are drawn on the recorder's computer with scripts/vod_render.py; either way it's uploaded to YouTube as unlisted. The How It Works clip is a short one "
          "(15 seconds of the busiest fighting)."),
        T("Callout map", "The map behind the figures", "The map under every figure that shows where things happened: the app's own drawing of it, in the minimap's shape, with its callouts "
                                                       "(what players call each part of the map) written on. Light on the light theme, dark on the dark one.",
          "It's lined up with the minimap, so everything the VOD reader measured lands where it happened. A place on the map goes by the callout it's "
          "closest to. A map that hasn't been drawn yet uses a plain picture made from its VOD's minimap instead."),
        T("Checks", "Against the scoreboard", "At the end of the map, every player's final kills, deaths and mode stat as read live must equal the end-of-map "
                                              "scoreboard (read the same way as Screenshot Entry). Anything that doesn't match is listed before the VOD is attached."),
        T("Saved scoreboard first", "Which number counts", "The saved scoreboard stays the source of every official stat: K/D, hill time, plants, MAR. The video adds "
                                                           "what a scoreboard can't: who killed whom and when, where it happened, and how the score built.",
          "Where a figure uses a saved number (K/D, plants, dunks), it says so."),
        T("Amber outline", "Reader not sure", "In How It Works, a number outlined in amber is one the reader wasn't sure of, so it kept the last reading it was "
                                              "sure of."),
        T("Late start", "Recording joined late", "A recording that starts with points on the board still lines up: the points so far say which hill it is, and "
                                                 "the hill time already on the scoreboard counts as earned before the video began."),
        T("Away time", "Short-Handed", "Stretches where a player stopped moving (AFK) or left the game, suggested by the reader and confirmed when the VOD is attached.",
          "Their spots in that time are left out of every movement figure, and SnD rounds they missed don't count toward their round numbers. Their kills and "
          "deaths still count, as does everyone else's play.")]),
    ("fgun", "Gunfights", [
        T("Opening duel", "Opening fight", "The fight that starts things off. Search and Destroy: each round's first blood. Hardpoint: each player's first fight after "
                                           "each new hill comes up. Hijack: each player's first fight after each fresh Spike (the start of each half, after every plant, "
                                           "and when it resets untouched). The killer won it; the player killed lost it.",
          "Only the opener's side counts: a kill can be one player's opening fight and not the other's, if they'd already fought."),
        T("Trade", "5 seconds", "A teammate kills your killer within 5 seconds of your death."),
        T("Deaths Traded", "Share of deaths", "When they die, how often a teammate kills the killer within 5 seconds."),
        T("Teammates Traded", "Share of chances", "The other side of it. Every time a teammate is killed close by (within 3 seconds of sprinting) is a chance; this is "
                                                   "how many of those killers they got within 5 seconds.",
          "Counted from the chances, not from their kills: a player with few kills can trade a high share of them and still leave most of their teammates untraded."),
        T("Trading", "Chart", "Both sides of trading together: across, how often a teammate trades their death; up, how often they trade a teammate who dies near them.",
          "Top right plays with the team; bottom left rarely trades either way."),
        T("Fighting With Backup", "Share of deaths", "The share of their deaths with a teammate close enough to trade: within 3 seconds of sprinting. "
                                                     "Higher means they die where someone can answer.",
          "Why 3 seconds: a death with a teammate inside it gets traded about 4 times in 10. Past it, that halves."),
        T("Fight Range", "Close · Mid · Long", "Their kills split by how far apart the killer and the player killed stood, in seconds of sprinting. The cut points split "
                                              "the league's kills into even thirds, so each range holds a third of all kills. Who Wins at Each Range is their K/D in the fights at each one.",
          "Maps are drawn at different sizes on the minimap, so distances between players are measured by how long a sprint across them takes. Shown once at least "
          "9 kills have both players' spots read."),
        T("Avg Life", "Hardpoint and Hijack", "How long their lives last on average, from spawning to dying.",
          "A player's marker can stay where they died for a few seconds: the life starts when they show up at their spawn."),
        T("Multi-Kill", "Double · Triple · Quad", "Two or more kills within 4 seconds of each other."),
        T("Unanswered run", "Runs", "Kills in a row by one team with no reply. Longest Unanswered Runs lists the runs of 7 or more."),
        T("Weapon Identity", "From the kill feed", "What they kill with, from the weapon on each kill: every mode together, each mode on its own, and everyone's "
                                                   "split to compare. Headshots and wallbangs come from the feed's markers.",
          "Kills whose weapon wasn't read still count in their kills, just not in the split.")]),
    ("fhp", "Hardpoint", [
        T("Rotation", "A hill's minute", "One hill's time up, from \"Hardpoint Available\" to the next hill. Hills come round in a fixed order on each map: "
                                         "P1 is the map's first hill, P2 the second, and so on.",
          "A hill is placed by where players stood on it across every recorded game, so its name doesn't depend on the banner being read right."),
        T("Rotations", "Already There · On Time · Killed First · Late", "Where each new hill's fight found a player. Already There: on it as it came up. On Time: on it "
                                                                       "within 12 seconds. Killed First: killed in the rotation fight and not on it in time. Late: alive, "
                                                                       "but still not on it after those 12 seconds. The percentage is the first two together. The Run is the time it typically "
                                                                       "takes them when they weren't there already.",
          "Every hill but the map's first, which has the opening break instead. Why 12 seconds: by then both teams have come, and the team with more players on the hill "
          "usually takes it, while being there first decides nothing. Late isn't always a mistake: someone holding the team's spawns gets there last on purpose."),
        T("Rotations by Hill", "The run · On Time", "The same, hill by hill: how often someone was already there, how long the run took everyone else, and how many players made it "
                                                    "within 12 seconds.",
          "The run counts players who got there without dying. On Time counts everyone. Standing on it: their hill time starting to tick, or their minimap spot inside the hill."),
        T("First There", "First to the Hill", "Seconds from a hill coming up to the first player on it. First Team Won It: the team there first went on to win "
                                               "that hill. More Players Won It: the team with more players on it after 12 seconds went on to win it. Someone Already on It: a player was "
                                               "standing on the hill as it came up."),
        T("Setting Up", "Setting Up for the Next Hill", "Being near a hill in the 12 seconds before it comes up. The figure lists the spots by callout: the time players spent "
                                                         "there, how many of those seconds they held still (Held), and how often that team won the hill.",
          "Near: inside the hill's set-up range, its own size plus a margin (the dashed ring on the map). Moving or standing still both count: players are on the "
          "move for about four of every five of those seconds."),
        T("Power Spots", "Map view", "Where the kills are made from while a hill is up, by callout, on the hill or anywhere else, and how long players held each spot.",
          "Every Second shows the ground on and around the hill in full: where players held, and where they only passed through."),
        T("New Hill Duels", "Rotation fights", "Every kill near a new hill, from 10 seconds before it comes up to 12 seconds after, by or on a player inside "
                                               "its set-up range.",
          "The window comes from the recordings. Killed more than 10 seconds before, a player is back in time for it. By 12 seconds after, both teams have come and the "
          "kills so far say the most about who takes the hill; later ones are ordinary fighting over it. The map's first hill has the opening break instead."),
        T("Hill Control", "Per full rotation", "Each player's hill time on each hill, scaled to a whole minute of that hill being up, so hills a game ended on "
                                               "early compare fairly."),
        T("Hill Time by Phase", "Early · Middle · Late", "Each player's hill time split into the map's three thirds: who takes over early, who holds the middle, "
                                                          "who closes it out.",
          "Hill time the recording didn't see still counts (before it started goes to Early, after it ended to Late), so the three add up to the official total."),
        T("Who Held the Hill", "Second by second", "Each rotation second by second: one team on it alone, both on it (contested), or nobody, read from the "
                                                   "hill's own marker on the broadcast.", "A gap is a moment the marker wasn't read."),
        T("Hill Break", "Hill won back", "A team taking a hill the other team had been scoring on. Hill Breaks lists how often each hill changes hands, how often the team "
                                          "that broke it kept it, and where the kills in the 6 seconds before came from."),
        T("Spawn area", "Spawns", "A place on the map teams come back in at, named by its callout. Spawns within a couple of seconds' sprint of each other are one area.",
          "Found from where players first show up after dying, in every Hardpoint and Hijack game on the map. Run: the typical seconds from spawning there to stepping onto the hill."),
        T("Spawn Change", "Flip · deeper · closer · shift", "A team's spawn moving at least 5 seconds' sprint from their last, and not going straight back. A flip goes to the other side: the far side of the hill, "
                                                           "or the two teams swapping sides. The rest stay on the same side: deeper is further from the hill, closer is nearer to it, a shift is about as far.",
          "Moved by: where everyone was when the team last came back at the old spawn, against where they were just before the new one. Whoever's move, kill or death did most to shut the old spawn or open the new "
          "one gets it: an enemy pushing up, someone killing the enemy keeping a spawn shut, or a teammate leaving the old one. When nobody's did much, it says No Clear Cause. Backfired: it helped the other team. "
          "A single far spawn that the next one goes back from is a stray and doesn't count. Neither does going between two halves of one base, "
          "which a team holding it comes back at in turn (Fire and Market on Lotus in Hijack)."),
        T("Spawn Replay", "Spawns", "One spawn change played back on the map, from about 8 seconds before it: everyone moving, spawns shutting and opening, and the first player up at the new one.",
          "A dashed circle is 4 seconds' sprint around a spawn: an enemy in it mostly shuts it. Drag the bar, or tap a step, to go to that moment. A dotted player is one the "
          "minimap didn't show just then (it goes away for a few seconds in some recordings), drawn where they probably were."),
        T("Holding Spawns", "Hold", "A team coming back at the same place three or more times in a row. In Hardpoint it only counts when that place was closer to the hill than the other team's, or "
                                    "about the same: that's what a team sets up for, to come back near the hill while the other team has the long run.",
          "It takes two jobs: not pushing so far that the game moves the other team in behind you, and keeping enemies away from your own side."),
        T("What Each Spawn Is Worth", "Points · Kept", "Points: what a team scored minus what it allowed, per minute, while it was coming back at a spawn. Kept: how often its next player back came up there again.",
          "A spawn near the hill is worth most when it's kept: the team gets back to the hill first, and the other team has the longer run."),
        T("Blocked", "Holding Spawns", "Time a player spent on a spawn that was closer to the hill than the one the other team was coming back at. With an enemy that near, the game rarely uses it, "
                                       "so the other team had to come in from further out."),
        T("Stayed Back", "Anchor", "Time a player was the one teammate near their team's spawn, alive a while, with the others further up. Players call it anchoring.",
          "Sitting there doesn't hold a spawn by itself. What decides it is whether an enemy gets close."),
        T("Stopped", "Pushes stopped", "An enemy killed within 5 seconds' sprint of the spawn a team was coming back at: on their way to moving it."),
        T("Spawned Out", "The long way back", "Coming back far from the hill while the other team comes back close to it. On Holding Spawns it's the other team's ring, with the seconds from there to the hill."),
        T("Past the Hill", "What Moves a Spawn", "On the side of the hill the other team is coming back on. The further a team goes past it, the more often the other team's spawn jumps, "
                                                 "usually to behind them.",
          "Measured from every respawn in Hardpoint: how many of the team were on that side of the hill just before it, against how many weren't."),
        T("What Moves a Spawn", "1.0× = average", "How often a spawn area gets used by how far the nearest enemy, or teammate, is from it, against an average area. "
                                                  "Under 1.0× it's avoided; over, it's favored."),
        T("Spawn Sheet", "Every hill at once", "Where spawns come in while each hill of a map is up. Pick a hill at the top of its column to see it on the map."),
        T("Spawn Trap", "Killed off the spawn", "A player killed within 4 seconds of spawning. The map shows where they died and where the killer stood."),
        T("Leads and Comebacks", "Score story", "Led: how long the winner was ahead. Comeback: the biggest deficit the winner came back from.")]),
    ("fsnd", "Search and Destroy", [
        T("Round goes live", "Round timing", "When the \"Has Bomb\" banner shows (or the countdown ends). Times into a round count from here, not from the killcam "
                                             "and countdown before it."),
        T("SnD Opening Win", "First bloods won", "The share of first-blood fights they won, out of every first blood they were in (as the killer or the player killed)."),
        T("Round Impact", "KAST", "The share of rounds where a player got a kill or an assist, was alive at the end, or died and had a teammate kill whoever killed them "
                                  "within 5 seconds. Valorant's KAST.",
          "The scoreboard says how many assists a player had, not when. An assist is on a teammate's kill, made while they were alive or up to 5 seconds after they died, so a round "
          "with nothing else in it counts by the chance that one of their assists was on a kill there. Tournament maps without assists on the board go without."),
        T("Survival", "Rounds alive", "The share of rounds they were alive at the end."),
        T("Last Alive", "Clutch tries", "Rounds they were their team's last player standing."),
        T("Clutch", "1vN", "A round won by a team's last player standing, shown as 1vN: how many they faced.",
          "The SnD Overview's Clutch Wins count only those against two or more."),
        T("Avg Kill Time", "Seconds into a round", "How far into a round their kills come: low is an early fighter, high is a closer."),
        T("Player Advantage", "3v2, 2v1…", "How often the team with more players alive goes on to win the round.",
          "Each situation counts once a round: a 3v2 that becomes a 3v1 counts in both."),
        T("Site Hit", "Site Hit Timing", "The first moment an attacker stands on a bomb site in a round, and which site. A round where no attacker got on a site "
                                         "counts as no hit."),
        T("Opening Routes", "Map view", "Each player's start of every round: from their spawn to 25 seconds after the round goes live, or to where they died "
                                        "before that."),
        T("After the Plant", "Holds and retakes", "Every player's path from the plant to the end of the round, on the planting side (hold) or the other (retake). Usual Spots: where "
                                                    "each player holds from, or comes from, round after round. By Callout: the whole map at once, and how many of those rounds were won.",
          "Spots held for 6 seconds or more are marked as holds."),
        T("Bomb Sites", "Where defenders lean", "Where defenders stood 25 seconds into a round, and which site they leaned toward.",
          "Defenders count toward whichever site they're closer to.")]),
    ("fhj", "Hijack", [
        T("Carry", "Holding the Spike", "From picking the Spike up to dropping it, throwing it, planting it or dying with it."),
        T("Push", "Avg Push · Best", "How far a carry got toward the enemy station: 100% means it reached the station, and a carry that scored counts as 100%.",
          "Measured against where carries are planted from on that map, so pushes on different maps compare."),
        T("Push Speed", "Track a second", "How much of the way to the station a carrier covers each second."),
        T("Carry Time", "Per map", "Time holding the Spike, per map."),
        T("Pushes Past Halfway That Scored", "Conversion", "Of the carries that got past halfway, the share that went on to score."),
        T("Carry Survival", "Survival curve", "The share of carries still alive a number of seconds after the pick-up.",
          "Only the carrier being killed ends the line; a carry that ends in a plant or a throw just leaves the count, the standard way survival curves work."),
        T("Escorts", "With · Near · Alone", "How often a carry scores, by how close the nearest teammate stayed to the carrier on average: with them, a lane "
                                            "away, or further.",
          "With: within 2.4 seconds of sprinting, the usual gap between teammates. Near: up to 4.8, which catches a teammate pushed up ahead to block. Alone: further."),
        T("Lane", "Spike Routes", "The callout a carry crossed the middle of the map at, on the way from one station to the other, and how many of the carries that went that "
                                  "way scored."),
        T("Throw", "Passes and throw-ins", "The Spike thrown along the track, passed (someone else had it within 3 seconds), or thrown into the station. Where it went "
                                           "next: a teammate, back to the thrower, the enemy, left loose (nobody had it within 8 seconds), or scored.",
          "Gain: how much further along the track the next pick-up was."),
        T("Fresh Spike", "Reset", "A new Spike to fight for: the start of each half, after every plant, and when it resets because nobody picked it up."),
        T("Spike Reset Duels", "Opening fights", "Each player's first fight after every fresh Spike."),
        T("Stopped At", "Carrier kills", "How far an enemy carrier had got when they killed them. Lower is better: stopped early."),
        T("Clear", "Helped Clear", "Finishing clearing a planted Spike off your own station. Helped Clear: standing on the station for someone else's clear."),
        T("Possession", "Holding the Spike", "Time each team held the Spike on a map."),
        T("Tug of War", "Chart", "Where the Spike was on the track through the map, and which team had it."),
        T("Pick-up spot", "Goal · Home · Field", "Where a pick-up happened for the team picking it up: right by the station they score at (a teammate grabbing "
                                                 "it to finish), right by their own station (pushing it back out), or anywhere else."),
        T("Long Carry", "20 seconds or more", "A carry of 20 seconds or more, listed in the VOD's moments to jump to.")]),
    ("fmove", "Movement and Style", [
        T("Pace", "1.00 = map average", "Ground covered a second, against everyone else on the same map, so maps of different sizes compare.",
          "Hardpoint's Off the Hill is the same, only while off the hill that's up, so holding a hill doesn't count against them."),
        T("Into a Fight", "Seconds", "Seconds from spawning (or a round going live) to their first kill or death."),
        T("Spacing", "1.00 = average", "Their average gap to the nearest teammate. A style, not better or worse."),
        T("Movement Mix", "Holding · Walking · Sprinting", "How they spend their time alive: standing still, on the move below a sprint, or sprinting.",
          "Sprinting: faster than 78% of the lobby's quick running speed on that map (its 90th percentile), set per game since maps are drawn at different scales."),
        T("What Stands Out", "Player", "What sets a player apart, each with what shows it: pick one to see it. It comes from the VODs, and the first of them is also on the Players page, under On Film.",
          "A rate is only there when it's further from everyone else's than chance would put it, so the list is short at first and grows with more maps."),
        T("By Callout", "Where They Play", "A player's fights at each callout of a map, won–lost: kills count where they stood, deaths where they died. Best Spots are the "
                                           "callouts they win most at; Where to Catch Them, the ones they lose most at.",
          "A callout needs 3 fights to be on the map (2 while there are fewer than 60 in all)."),
        T("Map Habit", "Player", "Something a player keeps doing on a map: where they open SnD rounds and which way they go, where they play a Hardpoint hill from, or where "
                                 "they are 8 seconds after a fresh Hijack Spike. Four times or more, and at least six in ten.",
          "A way through an SnD map also has to be one the others on that side mostly don't take."),
        T("Usual Spots", "Hardpoint", "Where a player spends most of a life while a hill is up, life by life (8 seconds or more of it). On the hill itself counts as one spot."),
        T("Opening Spot", "SnD and Hijack", "Where a player is 8 seconds after a round goes live, or after a fresh Spike comes up. Their usual spot is the part of the map most of their rounds open in; it's a "
                                 "set spot at four rounds or more there, and at least six in ten."),
        T("Callouts", "Maps & Modes", "A map with every callout, and its hills, bomb sites or stations. Under it, Who Plays It Best: everyone's numbers on that map in that mode, "
                                    "from the saved scoreboard."),
        T("Who Took Each Hill", "Maps & Modes", "The points each team scored on every hill of a Hardpoint game, added up over the times it was up."),
        T("Heatmaps", "Map view", "One map's fights: By Callout (the kills made from each spot and the deaths there), All Kills & Deaths (every one at once), Where They Played "
                                  "(their spot once a second), Routes and Fight Zones.",
          "One game is in its two teams' colors. With several, the teams change from game to game, so kills are blue and deaths orange."),
        T("Routes", "Heatmaps", "Paths on the minimap, each in its own shade, from an open circle (the start) to a dot (or an × for a death).",
          "Hardpoint: the run to each new hill, from 10 seconds before it comes up to stepping onto it. SnD: every round's start, from the spawn to "
          "25 seconds after the round goes live. Hijack: every Spike carry from the pick-up; a carry that scored runs on to the plant."),
        T("Fight Zones", "Heatmaps", "Where a player (or a team) wins and loses fights: each bubble is a zone of the map, blue where they won most of its fights "
                                     "(from where they stood), orange where they lost most (where they died). Bigger means more fights there."),
        T("Typical life", "Watch the Difference", "A life replayed on the map, from spawn to death, chosen as one of the player's most typical: its length and pace "
                                                  "closest to their usual ones. Watch the Difference pairs two players' lives side by side."),
        T("Scouting Report", "Six-sided chart", "Where a player ranks in the league on six things that describe how they play: hill time, opening duels won, Pace, "
                                                 "Spacing, deaths traded and rotations made on time (0 = lowest, 1 = highest).",
          "A player with no value on one side sits in the middle there."),
        T("Role", "From the chart's shape", "A rough label from the Scouting Report: Hill Anchor (top third for hill time, not a fast mover), Rotator (at new "
                                             "hills on time and on the move), Entry (top third for opening duels), Support (traded often, close to teammates) or Flex.",
          "Shown with a nickname (The Landlord, The Fast Lane, The Door Kicker, The Bodyguard, The Swiss Army Knife). Leading the league in K/D with "
          "top-two opening duels makes The Headliner; leading in Teammates Traded with top-three Deaths Traded makes The Avenger.")]),
    ("fseries", "Series and Head to Head", [
        T("Match Story", "Under the VOD", "Each team's score through the map with the picked moments marked along it. Click to jump the video there, or drag "
                                          "along it to scrub."),
        T("Kill Momentum", "One map", "The kill difference through a map: up while one team out-kills the other, down while it's the other way. Steep runs "
                                      "are momentum swings."),
        T("Kill Swing", "Whole series", "The same kill difference across a whole series, every map end to end, with each map's own difference and the running total."),
        T("Map by Map", "Series", "Each map of a series in order: the final score, who won it, and how the score built, with checkpoints along the way."),
        T("Standouts", "Series", "Who led the series in each department."),
        T("Kills Grid", "Head to Head Kills", "Each player against each other player: their kills on them, and every kill between the two either way."),
        T("Who Kills Who", "Network", "Every player once around a circle, with a ribbon for each pair who've killed each other. Each end is as wide as that "
                                      "player's kills on the other, so the wider end wins the matchup."),
        T("Trade Network", "Network", "The same circle for teammates: a ribbon for each pair who trade for each other."),
        T("Matchup", "Two players", "Every recorded map two players played against each other, and their record across every saved map.")])]


out = ""
how = FK.how_clip()


def term_rows(terms):
    return "".join(f"<div class='cb-term' data-w='{escape((find.ALSO.get(t, '') + ' ' + ALSO.get(t, '')).strip(), quote=True)}' style='display:grid; grid-template-columns:220px minmax(0,1fr); gap:6px 24px; padding:16px 0; border-bottom:1px solid {ui.RULE}'>"
                   f"<div><div style='font-size:16px; font-weight:600'>{t}</div><div style='font-size:12px; color:{ui.MUTED}; margin-top:2px'>{ab}</div></div>"
                   f"<div><p data-sc style='margin:0; font-size:14px; line-height:1.55'>{m}</p>"
                   + (f"<p data-sc style='margin:6px 0 0; font-size:13px; color:{ui.MUTED}; line-height:1.55'>{h}</p>" if h else "") + "</div></div>"
                   for t, ab, m, h in terms)


for gid, title, terms in groups:
    out += section(gid, title) + f"<div style='border-top:2px solid {ui.INK}; margin-top:12px'>{term_rows(terms)}</div></section>"
    if gid != "hj":
        continue
    # the Film Room: its own section with jump links to each part, the How It Works clip under its heading
    sub = "".join(f"<a href='#{i}' target='_self'>{l}</a>" for i, l, _ in film_groups)
    out += (section("film", "Film Room / Advanced Stats")
            + "<div class='cbg-intro'>" + note_ink("Stats read from recorded maps by the VOD reader: who killed whom and when, where everyone stood, and how each hill, round "
                       "or Spike played out. They only cover maps with a recording, so they sit apart from the scoreboard stats above, and "
                       "they never change a saved stat or MAR.", 8, 15) + "</div>"
            + f"<nav class='cb-gjump' style='display:flex; flex-wrap:wrap; gap:8px; margin-top:16px; font-size:14px'>{sub}</nav>")
    if how:
        ui.html(out + "<div class='cbg-intro'>" + note_ink("How the VOD reader turns a recording into these numbers:", 20, 15) + "</div></section>")
        out = ""
        with st.container(key="gl_how"):
            st.video(how, autoplay=True, loop=True, muted=True)
    out += "".join(f"<div id='{fid}' class='cbg-set' data-film style='scroll-margin-top:var(--gj, 84px)'>" + ui.label(ftitle, margin_top=40)
                   + f"<div style='border-top:2px solid {ui.INK}; margin-top:10px'>{term_rows(fterms)}</div></div>" for fid, ftitle, fterms in film_groups)
    out += "" if how else "</section>"
ui.html(out + "<style>@media (max-width:640px){.cb-term{grid-template-columns:minmax(0,1fr) !important}}</style>")