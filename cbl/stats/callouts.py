"""Callouts: what players call each part of a map, and where that is on the app's minimaps.

    from cbl.stats import callouts
    spots = callouts.on(map_name, hills, sites)      # [(name, x, y)] in minimap pixels, [] for a map that isn't known
    callouts.nearest(spots, x, y)                    # "Laundry"

The positions were read off a callout sheet for each map and lined up with the map's minimap by its walls; the hills and
bomb sites the VOD reader found itself land on the same labels. Coal and Sentry have no minimap to line up with yet, so
theirs are still in the sheet's own pixels, and are placed by the hills (or both bomb sites) of the VODs at hand: good to
about ten pixels of the minimap's 630. "P1/Laundry" is the first hill, called Laundry.
"""
from __future__ import annotations

import math
import re

# minimap pixels
_ON_MAP = {
    "Lithium": """Cat 206,99; Water 283,101; Pit 132,126; B Site 239,135; P1 268,135; Tarp 310,138; Gens 401,138; Lockers 194,158; Underpass
        336,169; P3/Washroom 371,189; P6 189,192; Silos 103,197; Gate 454,222; Fire 231,233; P5 359,241; L 148,247; Skip
        358,261; A Site 244,282; P4/Forklift 206,292; P2 291,299; Excavator 247,305; Long 361,310""",
    "Lotus": """Water 171,296; Dock 242,283; Tank 317,280; Flowers 391,278; P5/Restaurant 275,263; Dock 175,245; Gate 242,236; P3/Fire 130,234;
        L 388,223; Benches 76,220; P1/Fish 210,209; Mid Tank 256,196; Tank 153,178; P2/Hostel 317,175; P6/Market 113,135; P4/Gun
        280,130; Statue 132,105; Alley 201,85""",
    "Munition": """P1 304,125; Convoy 234,131; P5 427,180; Security 275,188; Maps 364,191; Gens 475,194; Courtyard 399,197; P4/Bridge 313,198; Lab
        364,207; Hangar 235,208; Caution 276,208; P3/Shack 472,228; Mid Street 320,236; Square 274,239; Gate 440,242; God Truck
        177,252; P2/Missiles 315,278; Loading 382,284; Mural 486,293; P6/Water Tower 200,295""",
    "Reactor U92": """Dark 331,64; Small 273,81; A Site 284,111; Ring 331,111; Control 416,115; P4 195,116; Water 226,116; P1 336,147; Short 230,150;
        Broken 265,168; Mid Cut 365,173; Closet 244,179; Dubs 446,179; Statue 127,206; Train 231,209; P3/Mid 367,209; Engine
        518,231; Lockers 236,242; Pillars 480,268; Plat 278,271; P2/Barrels 205,277; P5/Gens 367,295; Forklift 295,308; Office
        481,307; B Site 272,322""",
    "Rooftops": """Scaffold 346,149; P5/Bar 275,177; P3/Greenhouse 470,185; Construction 321,190; Vents 108,198; P2/Fans 161,199; Server 222,209; L
        376,214; Storage 406,227; Mid 331,235; Parking 76,235; P1/Laundry 269,243; Square 220,244; Boiler 376,244; Glass
        437,258; P6/Pigeon 411,268; Heli 94,280; Graffiti 531,280; Tower 368,298; P4 331,303; Gens 193,306; AC 266,310; Catwalk
        464,313""",
    "Silkworm": """Courtyard 93,231; Storage 98,181; P5 127,190; BBQ 145,162; Karaoke 152,230; Pillars 164,127; Steps 169,300; P1/Tickets 208,190;
        P3/Vending 208,107; Trash 209,332; Main Street 227,236; Shopping 229,150; P2 231,278; B Site 232,111; A Site 239,304;
        Alley 253,355; Store 268,117; Corner 280,216; Z 286,288; Bikes 329,344; Crab 331,207; P4 332,185; Long 344,265; Parking
        375,151""",
}
# the callout sheet's own pixels
_ON_SHEET = {
    "Coal": """Plat 396,168; P2/Garage 505,172; P4/Pillars 656,175; Tractors 259,233; Underpass 665,239; Office 526,250; Top Tracks 665,272;
        Tin 828,274; P1/Tracks 665,355; Tube 383,366; Broken 272,413; Low Tracks 665,433; Brick 935,449; Barrels 466,464; P5/Gen
        834,493; P3 664,503; Catwalk 567,504; River 401,536""",
    "Sentry": """P2 712,193; Shack 467,193; Green 654,214; A Site 712,232; Block Heady 449,253; Tanker 340,265; Heli 928,276; Containers 808,332;
        Gate 296,365; P4/Flag 404,366; P5/Vents 785,404; P1/Mid 596,404; Gas Tanks 902,415; Broken 666,436; Silo 476,447; Vent
        785,467; Rails 566,490; Gens 919,530; B Site 680,536; P3 625,540; Garage 399,546; Containers 497,561; Servers 785,564;
        Cat 648,569""",
}
_FAR = 62.0          # further than this from every label (about a tenth of the map's width) a place has no name


def _read(txt: str) -> list[tuple[str, float, float]]:
    return [(q[0].strip(), float(q[1]), float(q[2])) for q in re.findall(r"([^;]+?)\s(\d+),(\d+)", re.sub(r"\s+", " ", txt))]


def fit(spots, anchors: dict) -> tuple | None:
    """How the sheet's pixels sit on the minimap: the turn (a quarter at a time), size and shift that bring its own hills or
    sites closest to where the VODs have them, as (a, b, c, d): (x, y) goes to (a·x - b·y + c, b·x + a·y + d). None with fewer
    than two to go by, or when they don't line up."""
    lab = {n.split("/")[0]: (x, y) for n, x, y in spots}
    ks = [k for k in anchors if k in lab]
    if len(ks) < 2:
        return None
    s, d = [lab[k] for k in ks], [anchors[k] for k in ks]
    mean = lambda v: (sum(p[0] for p in v) / len(v), sum(p[1] for p in v) / len(v))  # noqa: E731
    (sx, sy), (dx, dy) = mean(s), mean(d)
    best = None
    for c, i in ((1, 0), (0, 1), (-1, 0), (0, -1)):
        r = [(c * (x - sx) - i * (y - sy), i * (x - sx) + c * (y - sy)) for x, y in s]
        k = sum(a * (p - dx) + b * (q - dy) for (a, b), (p, q) in zip(r, d)) / max(sum(a * a + b * b for a, b in r), 1e-6)
        e = math.sqrt(sum((k * a - p + dx) ** 2 + (k * b - q + dy) ** 2 for (a, b), (p, q) in zip(r, d)) / len(d))
        if .35 < k < .75 and (best is None or e < best[0]):
            best = (e, k * c, k * i)
    if best is None or best[0] > 24:
        return None
    _, c, i = best
    return c, i, dx - c * sx + i * sy, dy - i * sx - c * sy


def _place(spots, anchors: dict) -> list:
    """The sheet's labels moved onto the minimap, [] when they can't be (see fit)."""
    f = fit(spots, anchors)
    return [(n, f[0] * x - f[1] * y + f[2], f[1] * x + f[0] * y + f[3]) for n, x, y in spots] if f else []


def sheet(map_name: str) -> list[tuple[str, float, float]]:
    """A sheet-only map's callouts in the sheet's own pixels (Coal, Sentry), [] for the rest."""
    return _read(_ON_SHEET[map_name]) if map_name in _ON_SHEET else []


def anchors(hills=None, sites: dict | None = None) -> dict:
    """What a sheet is lined up by: three hills or more, else both bomb sites."""
    an = {c["name"]: tuple(c["spot"]) for c in hills or []}
    return an if len(an) >= 3 else {f"{k} Site": tuple(v) for k, v in (sites or {}).items() if v}


def on(map_name: str, hills=None, sites: dict | None = None) -> list[tuple[str, float, float]]:
    """The map's callouts in minimap pixels. hills: F.hill_map()'s; sites: {"A": (x, y), "B": (x, y)}."""
    if map_name in _ON_MAP:
        return _read(_ON_MAP[map_name])
    if map_name not in _ON_SHEET:
        return []
    return _place(sheet(map_name), anchors(hills, sites))


def said(name: str, hill: bool = False) -> str:
    """How a callout is said: "P1/Laundry" is Laundry (hill=True: "P1, Laundry"); "P4" alone stays P4."""
    p, _, word = name.partition("/")
    return name if not word else f"{p}, {word}" if hill else word


def _which(x: float, y: float, u: float, v: float) -> str:
    """Which of two places this one is: "Left", "Right", "Top" or "Bottom" of the other."""
    return ("Left" if x < u else "Right") if abs(x - u) >= abs(y - v) else ("Top" if y < v else "Bottom")


def placed(spots, at: list[tuple[float, float]]) -> list[str]:
    """Names for some places on a map (spawn areas), one each and no two the same: the callout each is nearest to; a callout a
    map has twice says which ("Dock (Left)"), and where two places share one, the further is named by the side of it it's on
    ("Market (Top)"), as is a place out past the callouts. Without callouts: Area 1, Area 2…"""
    if not spots:
        return [f"Area {i + 1}" for i in range(len(at))]
    said_ = [said(n) for n, *_ in spots]
    out: list = [None] * len(at)
    near = [min((math.dist(p, (x, y)), k) for k, (_, x, y) in enumerate(spots)) for p in at]
    first: dict = {}
    for i in sorted(range(len(at)), key=lambda i: near[i]):
        d, k = near[i]; x, y = spots[k][1:]
        twin = next((j for j, w in enumerate(said_) if w == said_[k] and j != k), None)
        if k not in first and d <= _FAR:
            nm = said_[k] + (f" ({_which(x, y, *spots[twin][1:])})" if twin is not None else "")
        else:
            nm = f"{said_[k]} ({_which(*at[i], x, y)})"
        first.setdefault(k, i)
        q = nm
        while q in out:                                       # a third on the same side
            q = f"{nm[:-1]} {2 + sum(str(o).startswith(nm[:-1] + ' ') for o in out)})" if nm.endswith(")") else f"{nm} (Far)"
        out[i] = q
    return out


def nearest(spots, x: float, y: float) -> str | None:
    """The callout a place is at, or None when it's far from all of them."""
    b = min(((math.hypot(x - a, y - c), n) for n, a, c in spots), default=None)
    return said(b[1]) if b and b[0] <= _FAR else None
