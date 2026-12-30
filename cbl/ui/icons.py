"""Small line icons for the menus of views (film_kit.explorer), drawn for the app in the manner of the marks on a Call of Duty HUD: a
crosshair for gunfights, a hill's flag, a bomb, a skull. Each is 20 by 20, drawn in the colour of the words beside it.

    icons.of("Gunfights")        # the icon for a view or a group of them, "" when it has none
"""
from __future__ import annotations

# stroke paths; "f:" before one means filled, "g:" a filled outline 24 by 14
_ART = {
    "cross": ["M10 2.2v4M10 13.8v4M2.2 10h4M13.8 10h4", "M10 4.6a5.4 5.4 0 1 0 0 10.8a5.4 5.4 0 1 0 0-10.8", "f:M10 8.9a1.1 1.1 0 1 0 0 2.2a1.1 1.1 0 1 0 0-2.2"],
    "flag": ["M5 2.6v14.8", "M5 3.6c3.4-1.7 6.2 1.7 10.4 0v7.2c-4.2 1.7-7-1.7-10.4 0", "M2.8 17.4h4.4"],
    "sprint": ["M3.4 4.4l5.4 5.6l-5.4 5.6", "M10.6 4.4l5.4 5.6l-5.4 5.6"],
    # the VEL 46, from its own outline: a wide icon (24 by 14), since a gun squeezed into a square can't be read
    "vel": ["g:M0 2.7h2.9V1.5c0-.4.3-.7.7-.7h1.5L5.7 0h1.4l.6.8h8.5L16.8 0h1.4l.6.8h.6c.4 0 .7.3.7.7v.9h2V1.8H24v4.6c0 .4-.3.7-.7.7-.6 0-1.1-1.6-1.1-2.5V3.5h-2.1v1c0 .4-.3.7-.7.7h-4l-.3 3.9h-.3l-.6 4.3c0 .3-.3.6-.6.6h-2.1c-.4 0-.6-.3-.6-.7l.7-4.2-.3-.2.3-1.9H9.4c-.4 0-.7-.3-.7-.7V5.2H3.6c-.4 0-.7-.3-.7-.7V3.8H0z"
            "M9.7 5.2v.9h2.1l.1-.9z"],
    "bomb": ["M3.2 7.4h13.6v8.4H3.2z", "M6.6 7.4V5.2h6.8v2.2", "M6 10.4h5v2.6H6z", "f:M13.2 10.3h1.4v1.2h-1.4zM13.2 12.2h1.4v1.2h-1.4z"],
    "spike": ["M10 2.2l5.2 7.8l-5.2 7.8l-5.2-7.8z", "M4.8 10h10.4", "M10 2.2v15.6"],
    "star": ["M10 2.6l2.3 4.7l5.1.7l-3.7 3.6l.9 5.1l-4.6-2.4l-4.6 2.4l.9-5.1l-3.7-3.6l5.1-.7z"],
    "map": ["M2.8 5l4.8-1.8l4.8 1.8l4.8-1.8v11.8l-4.8 1.8l-4.8-1.8l-4.8 1.8z", "M7.6 3.2V15M12.4 5v11.8"],
    "versus": ["M7.6 5.2L2.8 10l4.8 4.8", "M12.4 5.2l4.8 4.8l-4.8 4.8", "M10 3.4v13.2"],
    "ping": ["M10 17.6c3.7-4 5.6-6.9 5.6-9.5a5.6 5.6 0 1 0-11.2 0c0 2.6 1.9 5.5 5.6 9.5z", "f:M10 6.1a2 2 0 1 0 0 4a2 2 0 1 0 0-4"],
    "heat": ["M9.6 2.8c4.4-.6 7.6 2.6 7.6 6.6c0 4.4-3 7.8-7.4 7.8c-4.2 0-7-3-7-6.8c0-4 2.6-7 6.8-7.6z", "M9.8 6.2c2.4-.3 4 1.4 4 3.5c0 2.3-1.6 4-3.9 4c-2.2 0-3.7-1.5-3.7-3.5c0-2.1 1.4-3.7 3.6-4z", "f:M9.9 8.9a1.1 1.1 0 1 0 0 2.2a1.1 1.1 0 1 0 0-2.2"],
    "man": ["M10 3a2.7 2.7 0 1 0 0 5.4a2.7 2.7 0 1 0 0-5.4", "M4.4 17v-1.6c0-2.8 2.4-4.4 5.6-4.4s5.6 1.6 5.6 4.4V17"],
    "team": ["M7.4 4a2.4 2.4 0 1 0 0 4.8a2.4 2.4 0 1 0 0-4.8", "M2.6 16.2v-1.1c0-2.4 2-3.8 4.8-3.8s4.8 1.4 4.8 3.8v1.1", "M12.6 4.2a2.4 2.4 0 0 1 0 4.6M14.4 11.7c1.9.5 3 1.7 3 3.4v1.1"],
    "clock": ["M10 5a6.3 6.3 0 1 0 0 12.6a6.3 6.3 0 1 0 0-12.6", "M10 8.2v3.3l2.2 1.4", "M8 2.4h4M10 2.4V5"],
    "bolt": ["M11.4 2.4L4.8 11.2h4.4l-.8 6.4l6.8-9h-4.6z"],
    "spawn": ["M4.2 13.6a6.6 6.6 0 1 1 11.6 0", "M10 6.8v9.4M6.9 13.2l3.1 3.1l3.1-3.1"],
    "break": ["M10 2.6l6.2 2.2v4.6c0 3.9-2.5 6.6-6.2 8c-3.7-1.4-6.2-4.1-6.2-8V4.8z", "M11.2 5.4L8.4 9.2l3.2 1.6l-2.4 3.6"],
    "trap": ["M6.4 3H3v3.4M13.6 3H17v3.4M6.4 17H3v-3.4M13.6 17H17v-3.4", "f:M10 7.4a2.6 2.6 0 1 0 0 5.2a2.6 2.6 0 1 0 0-5.2"],
    "sheet": ["M3 4h14v12H3z", "M3 8h14M3 12h14M8 4v12"],
    "rotate": ["M16.6 8.6a6.8 6.8 0 0 0-12.4-2.2M3.4 11.4a6.8 6.8 0 0 0 12.4 2.2", "M4 2.8v3.8h3.8M16 17.2v-3.8h-3.8"],
    "route": ["M4.8 13.2a1.9 1.9 0 1 0 0 3.8a1.9 1.9 0 1 0 0-3.8", "M15.2 3a1.9 1.9 0 1 0 0 3.8a1.9 1.9 0 1 0 0-3.8", "M6.8 15.1h5.4a2.9 2.9 0 0 0 0-5.8H8a2.2 2.2 0 0 1 0-4.4h5.2"],
    "blood": ["M10 2.6c3.2 4.1 5 6.7 5 9.4a5 5 0 1 1-10 0c0-2.7 1.8-5.3 5-9.4z", "M7.6 12.2a2.4 2.4 0 0 0 2.2 2.4"],
    "skull": ["M10 2.8c-4 0-6.6 2.6-6.6 6.2c0 2.2 1 3.7 2.6 4.7v2.9h8v-2.9c1.6-1 2.6-2.5 2.6-4.7c0-3.6-2.6-6.2-6.6-6.2z", "f:M7.3 8a1.5 1.5 0 1 0 0 3a1.5 1.5 0 1 0 0-3zM12.7 8a1.5 1.5 0 1 0 0 3a1.5 1.5 0 1 0 0-3z", "M8.7 16.6v-2M11.3 16.6v-2"],
    "site": ["M3.2 3.2h13.6v13.6H3.2z", "M6.8 13.8L10 6.2l3.2 7.6M8 11.2h4"],
    "score": ["M4 16.8v-5.4M8 16.8V6.6M12 16.8v-7.6M16 16.8V3.2"],
    "swing": ["M2.4 10h2.8l2.2-6l4 12.4l2.4-6.4h3.8"],
    "grid": ["M3.2 3.2h5.4v5.4H3.2zM11.4 3.2h5.4v5.4h-5.4zM3.2 11.4h5.4v5.4H3.2zM11.4 11.4h5.4v5.4h-5.4z"],
    "links": ["M10 3a2 2 0 1 0 0 4a2 2 0 1 0 0-4M4.4 12.6a2 2 0 1 0 0 4a2 2 0 1 0 0-4M15.6 12.6a2 2 0 1 0 0 4a2 2 0 1 0 0-4", "M9 6.8l-3.6 6M11 6.8l3.6 6M6.4 14.6h7.2"],
    "streak": ["M4.4 9.4L10 4l5.6 5.4", "M4.4 13.6L10 8.2l5.6 5.4", "M4.4 17.2L10 12.4l5.6 4.8"],
    "cup": ["M5.8 3h8.4v5a4.2 4.2 0 0 1-8.4 0z", "M5.8 4.4H3v1.2a3 3 0 0 0 3 3M14.2 4.4H17v1.2a3 3 0 0 1-3 3", "M10 12.2v3M6.8 17h6.4"],
    "share": ["M3 5h14M3 10h9M3 15h5.6"],
    "radar": ["M10 2.6l7.2 5.3l-2.8 8.5H5.6L2.8 7.9z", "M10 6.8l3.2 2.4l-1.2 3.8H8L6.8 9.2z"],
    "line": ["M2.6 14.8l4.8-5.2l3.4 3l6.6-7.4", "M13.4 5h4v4"],
}
_FOR = {
    "Gunfights": "cross", "Objective": "flag", "Movement": "sprint", "Weapons": "vel", "Weapon Identity": "vel", "SnD Overview": "bomb", "Round Impact": "grid", "Hijack Overview": "spike",
    "What Stands Out": "star", "Standouts": "star", "Map by Map": "map", "Opponents": "versus", "Matchup": "versus", "On the Map": "ping", "Callouts": "ping",
    "Who Took Each Hill": "flag", "Heatmaps": "heat", "Usual Spots": "man", "Setting Up": "clock", "Power Spots": "bolt", "Spawns": "spawn", "Hill Breaks": "break", "Spawn Traps": "trap",
    "Spawn Sheet": "sheet", "Rotations by Hill": "rotate", "Opening Spots": "man", "Opening Routes": "route", "Spike Routes": "route", "First Bloods": "blood", "After the Plant": "bomb",
    "Bomb Sites": "site", "Site Hit Timing": "clock", "Pick-Ups and Carrier Deaths": "skull", "Carry Survival": "swing",
    "Score": "score", "Scoreboard": "sheet", "Kill Momentum": "swing", "Kill Swing": "swing", "Tug of War": "versus", "Kill Timeline": "clock", "Hill by Hill": "flag", "Who Held the Hill": "man",
    "Hill Control": "share", "Hill Time Over the Map": "score", "Round by Round": "grid", "Plants": "spike", "Head to Head Kills": "skull",
    "Kills Grid": "grid", "Who Kills Who": "skull", "Trade Network": "links", "Unanswered Runs": "streak", "Overview": "score", "Percentile Rankings": "score", "Playstyle": "radar", "MAR Race": "line", "Kills per Map": "share", "K/D in Wins vs Losses": "versus", "Consistency · Kills per Map": "swing",
    "Finishing · Kills vs Damage": "cross", "Fight Profile": "bolt", "Kills vs Deaths": "skull", "Hill Time vs K/D": "flag", "Time on the Hill": "flag", "Plants vs K/D": "spike", "First Bloods vs First Deaths": "blood", "Scoring vs Stopping": "spike", "Form by Month": "line",
    "Who Steps Up": "streak", "Teammate Chemistry": "team", "Player vs Player": "versus", "Hardpoint Maps": "map", "SnD Maps": "map", "Overload Maps": "map", "Hijack Maps": "map", "Rivalry Record by Map": "sheet",
    "Who Plays Each Map Best": "grid", "Every Map": "map", "Map Habits": "route", "Where They Play": "heat", "Hill Spots": "flag", "Spike Openings": "spike", "Past Winners": "cup", "Teams": "team",
}


def of(name: str) -> str:
    art = _ART.get(_FOR.get(name, ""))
    if not art:
        return ""
    if art[0].startswith("g:"):
        return f"<svg class='w' viewBox='0 0 24 14' aria-hidden='true'><path d='{art[0][2:]}' fill='currentColor' fill-rule='evenodd'/></svg>"
    return "<svg viewBox='0 0 20 20' aria-hidden='true'>" + "".join(
        f"<path d='{p[2:]}' fill='currentColor'/>" if p.startswith("f:") else f"<path d='{p}' fill='none' stroke='currentColor' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'/>" for p in art) + "</svg>"
