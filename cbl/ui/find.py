"""Find a Visual: one search box over every figure a page can show, wherever it sits (Visualizations: both halves, every tab, every menu;
Tournaments: the Stats menu). It looks through the names, the words people use for the same thing ("refrag" finds Deaths Traded) and where each one is,
in the browser, as you type (motion.js), so nothing is sent to the app until one is picked. With nothing typed it lists them all, by section.

    find.bar("vn", [find.entry("Rotations", "Advanced › Tendencies › Objective", aim="x:fr_lbx_None", to=(...))], go)

A pick runs go(entry), which puts the page's own choices (half, tab, mode, menu) where that figure is; motion.js then brings it into view."""
from __future__ import annotations

from html import escape
from types import SimpleNamespace

import streamlit as st

from cbl.ui import film_kit as K, icons, styles as ui

# what else people call them: only words that aren't in the name already
ALSO = {
    "Percentile Rankings": "rank best worst compare league player card", "Playstyle": "radar archetype slayer shape profile compare", "MAR Race": "value over time season line war replacement wins",
    "Kills per Map": "kpm slaying average", "K/D in Wins vs Losses": "kill death ratio win loss", "Consistency · Kills per Map": "steady spread box median swing", "Finishing · Kills vs Damage": "damage per kill steals stolen",
    "Fight Profile": "pace fights per minute engagements", "Kills vs Deaths": "kd scatter quadrant", "Hill Time vs K/D": "hardpoint objective time slayer", "Time on the Hill": "hardpoint contested hill time objective", "First Bloods vs First Deaths": "snd opening fb fd entry",
    "Plants vs K/D": "hijack spike dunk objective slayer", "Scoring vs Stopping": "overload carrier", "Form by Month": "hot cold trend streak", "Who Steps Up": "clutch pressure close deciding", "Teammate Chemistry": "duo together with pairs win", "Player vs Player": "head to head against h2h rivalry record",
    "Rivalry Record by Map": "team series map wins", "Who Plays Each Map Best": "map specialist best player heatmap",
    "SnD Overview": "search destroy survival clutch plants last alive", "Round Impact": "kast snd kill survived traded rounds valorant", "Hijack Overview": "spike carry dunk plants carrier push depth", "All Gunfight Stats": "everything summary leaders fights", "K/D": "kill death ratio kd",
    "Opening Duels": "first blood fb entry first fight", "Deaths Traded": "refrag trade avenged", "Teammates Traded": "refrag trade avenge", "Trading": "refrag trade quadrant scatter", "Fighting With Backup": "alone solo support close teammate",
    "Fight Range": "distance close mid long", "Multi-Kills": "double triple quad 2 piece 3 piece 4 piece", "New Hill Duels": "p1 p2 p3 p4 p5 break hardpoint new point", "Rotations": "rotate rotating new hill early late hardpoint", "Hill Time by Phase": "hardpoint early late game",
    "Spike Reset Duels": "hijack fresh spike first fight", "Spawns": "flip block hold spawn trap push", "Pace and Aggression": "speed movement spacing rusher slow fast", "Movement Mix": "sprint walk hold still standing", "Watch the Difference": "life replay compare two players pace video",
    "Weapons and Headshots": "gun han vel sang headshot hs accuracy loadout class", "Kills Grid": "h2h matrix who kills", "Who Kills Who": "h2h network rivalry", "Trade Network": "refrag links partners", "Unanswered Runs": "streak run in a row momentum", "Matchup": "1v1 two players h2h versus",
    "What Stands Out": "strengths weaknesses summary takeaways", "Map by Map": "best worst maps", "Opponents": "h2h matchups against", "Weapon Identity": "gun favorite class han vel sang", "Map Habits": "tendencies patterns", "Where They Play": "heatmap position", "Opening Spots": "setup start round positions",
    "Hill Spots": "hardpoint position", "Spike Openings": "hijack start", "Callouts": "names locations map spots", "Who Took Each Hill": "hardpoint control p1 p2 p3 p4 p5", "Heatmaps": "heat map kills deaths positions", "Usual Spots": "position hardpoint setup", "Setting Up": "hardpoint setup before hill",
    "Power Spots": "hardpoint best position", "Hill Breaks": "break retake hardpoint", "Spawn Traps": "trapped stuck", "Spawn Sheet": "where spawn table", "Rotations by Hill": "rotate early late", "Opening Routes": "snd paths start round", "First Bloods": "snd fb opening", "After the Plant": "snd post plant retake",
    "Bomb Sites": "snd a b site plant", "Site Hit Timing": "snd plant when", "Spike Routes": "hijack path carry", "Pick-Ups and Carrier Deaths": "hijack spike pickup", "Carry Survival": "hijack spike carrier alive", "Every Map": "compare all maps overview",
    "Overview": "leaders stats table players", "Past Winners": "champions history honors", "Teams": "duos team play road to final",
}


def entry(name: str, at: str, aim: str, to=None, icon: str = "", words: str = "") -> SimpleNamespace:
    """One figure: its name, where it is ("Advanced › Tendencies › Gunfights"), what to bring into view once it's there ("h:" and a title on the page, or
    "x:" and the key of the menu it's in, with the view as the menu names it), and whatever go() needs to open it."""
    return SimpleNamespace(name=name, at=at, aim=aim, to=to, icon=icon or icons.of(name) or icons.of(at.split(" › ")[-1]), words=f"{ALSO.get(name, '')} {words}".strip())


def bar(key: str, entries: list, go, what: str = "Visual") -> None:
    """The box. Draw it once on a page, outside any part() of it."""
    if not entries:
        return
    press = K.presser(f"find_{key}", range(len(entries)), lambda n: go(entries[n]))
    q = lambda t: escape(t, quote=True)  # noqa: E731
    rows, was = "", None
    for n, e in enumerate(entries):
        if e.at != was:
            rows += f"<div class='cbf-s'>{escape(e.at).replace(' › ', '<i>›</i>')}</div>"; was = e.at
        rows += (f"<button type='button' role='option' tabindex='-1' id='cbf-{q(key)}-{n}' class='cbf-o' {press(n)} data-w='{q(e.words)}' data-a='{q(e.aim)}'>{e.icon or '<svg></svg>'}<span>{escape(e.name)}</span>"
                 f"<small>{escape(e.at).replace(' › ', '<i>›</i>')}</small></button>")
    # (its styles are in the same piece as the box, so the two always come and go together)
    st.markdown(f"<div><style>{css().strip()}</style><div class='cbf' role='search'><svg viewBox='0 0 20 20' aria-hidden='true'><path d='M8.8 3.2a5.6 5.6 0 1 0 0 11.2a5.6 5.6 0 1 0 0-11.2M13 13l4 4' fill='none' stroke='currentColor' stroke-width='1.6' stroke-linecap='round'/></svg>"
                f"<input type='text' id='cbf-{q(key)}' role='combobox' aria-expanded='false' aria-autocomplete='list' aria-controls='cbf-{q(key)}-l' aria-label='Find a {what}' placeholder='Find a {what}' autocomplete='off' autocapitalize='off' autocorrect='off' spellcheck='false' enterkeyhint='go' data-1p-ignore='' data-lpignore='true'>"
                f"<em>{len(entries)} {what}{'s' if len(entries) != 1 else ''}</em><button type='button' class='cbf-x' aria-label='Clear'><svg viewBox='0 0 12 12' aria-hidden='true'><path d='M2 2l8 8M10 2l-8 8' fill='none' stroke='currentColor' stroke-width='1.6' stroke-linecap='round'/></svg></button>"
                f"<div class='cbf-l' id='cbf-{q(key)}-l' role='listbox' aria-label='{what}s'>{rows}<div class='cbf-n'>Nothing by that name. Try a stat, a mode or a place on the map.</div></div></div></div>", unsafe_allow_html=True)


def css() -> str:
    I, R2, MU = ui.INK, ui.RULE2, ui.MUTED
    return f"""
[data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] .cbf) {{ position:relative; z-index:40; }}
.cbf {{ position:relative; display:flex; align-items:center; gap:11px; height:46px; padding:0 8px 0 15px; border:1px solid {R2}; background:{ui.GLASS2}; color:{I}; transition:border-color .15s; }}
.cbf:hover, .cbf:focus-within {{ border-color:{I}; }} .cbf svg {{ flex:none; width:18px; height:18px; }} .cbf > svg {{ opacity:.8; }}
.cbf input {{ all:unset; flex:1; min-width:0; height:100%; font:inherit; font-size:15.5px; color:{I}; caret-color:{I}; cursor:text; }} .cbf input::placeholder {{ color:{MU}; opacity:1; }}
.cbf em {{ flex:none; padding-right:8px; font-style:normal; font-size:13px; color:{MU}; white-space:nowrap; }} .cbf.typed em {{ display:none; }}
.cbf-x {{ all:unset; display:none; box-sizing:border-box; flex:none; width:34px; height:34px; align-items:center; justify-content:center; cursor:pointer; color:{MU}; }} .cbf.typed .cbf-x {{ display:flex; }} .cbf-x:hover {{ color:{I}; }} .cbf .cbf-x svg {{ width:12px; height:12px; }}
.cbf-l {{ display:none; position:absolute; left:-1px; right:-1px; top:calc(100% + 5px); max-height:min(56vh, 460px); overflow-y:auto; overscroll-behavior:contain; scrollbar-width:thin; padding:6px; border:1px solid {R2}; background:{ui.PANEL}; box-shadow:0 18px 40px rgba(2,5,14,.34); flex-direction:column; }}
.cbf.open .cbf-l {{ display:flex; }}
.cbf-s {{ flex:none; padding:14px 11px 6px; font-size:12.5px; font-weight:500; line-height:1.3; color:{MU}; }} .cbf-s:first-child {{ padding-top:8px; }} .cbf-l i {{ font-style:normal; margin:0 6px; opacity:.8; }}
.cbf-o {{ all:unset; box-sizing:border-box; flex:none; display:flex; align-items:center; gap:11px; width:100%; min-height:40px; padding:7px 11px; cursor:pointer; font-size:15px; line-height:1.25; -webkit-tap-highlight-color:transparent; }}
.cbf-o svg {{ opacity:.72; }} .cbf-o svg.w {{ width:27px; height:16px; margin:0 -5px 0 -4px; }} .cbf-o span {{ flex:1 1 auto; min-width:0; }} .cbf-o span b {{ font-weight:600; }} .cbf-o small {{ display:none; font-size:12.5px; color:{MU}; text-align:right; }}
.cbf-o.at {{ background:var(--cb-navon); }} .cbf-o.at svg {{ opacity:1; }} .cbf.typed .cbf-s, .cbf-o.no {{ display:none; }} .cbf.typed .cbf-o small {{ display:block; }}
.cbf-n {{ display:none; padding:14px 11px; font-size:14px; color:{MU}; }} .cbf.none .cbf-n {{ display:block; }}
@media (max-width:640px) {{ .cbf {{ height:48px; padding-left:13px; }} .cbf input {{ font-size:16px; }} .cbf-l {{ max-height:min(46vh, 380px); }} .cbf-o {{ min-height:44px; }} .cbf.typed .cbf-o {{ flex-wrap:wrap; row-gap:1px; padding:8px 11px; }} .cbf.typed .cbf-o small {{ flex:1 1 100%; padding-left:29px; text-align:left; font-size:12px; }} }}
.cbf-hit {{ animation:cbfHit 1.5s ease-out; }} @keyframes cbfHit {{ 0%, 45% {{ background:color-mix(in srgb, {ui.BLUE} 26%, transparent); box-shadow:0 0 0 6px color-mix(in srgb, {ui.BLUE} 26%, transparent); }} 100% {{ background:transparent; box-shadow:0 0 0 6px transparent; }} }}
"""
