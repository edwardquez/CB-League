"""The app's own drawing of every map, with its callouts: light on the light theme, dark on the dark one.

    from cbl.ui import callout_map as CM
    a = CM.art("Reactor U92")            # the map, or None when it isn't one of the maps drawn
    CM.html(a, mode="HP")                # the map for a page: names, hills, and whatever is laid over it
    CM.picture(a)                        # the same map as a picture to put under a chart (film_kit.minimap)

The shapes (cbl/ui/map_shapes.json: floor, rooms, blocks, walls and lines as SVG paths) are in the minimap's own pixels, so
anything the VOD reader measured lands where it happened. Coal and Sentry were drawn from their callout sheets before any
VOD of them was read, so they're moved onto the minimap by their hills or bomb sites (learn()).

Everything laid over a map takes its colours from M, which follows the theme: M.a and M.b (the two teams; attack and
defence; losses and wins), M.ink (names, rings), M.halo (the thin edge that keeps a mark apart from the map), M.grey.
"""
from __future__ import annotations

import base64
import json
import math
from functools import lru_cache
from pathlib import Path

from cbl.stats import callouts
from cbl.ui import styles as ui

PIC = (630, 372)          # a minimap picture's size, in its own pixels
SHEET = .54               # the drawings of the sheet-only maps are the sheet's pixels times this
FONT = "Hanken Grotesk"
_CH = .54                 # a letter's width, in font sizes
_MOVED = {("Silkworm", "Alley"): (262, 333)}      # labels that sit better a little off their spot

LIGHT = dict(floor="#F8FAF9", inner="#E3EAEB", line="#A3B4BA", solid="#9FB4BB", wall="#5B717A", edge="#33474F", halo="#F8FAF9", ink="#1F2F37",
             a="#C93F16", b="#0F7296", on="#F4F6F4", grey="#5F747D", even="#9AA9AF", dim="#81939B", ring="#1F2F37",
             warm=["#C93F16", "#8F3B12", "#E8764F", "#6B2A14", "#B5522F", "#E39A7E", "#A32D1F", "#D4613A"],          # (routes: shades of the two teams' own colours)
             cool=["#0F7296", "#173F58", "#4AA3C0", "#5F8496", "#0B567A", "#2C86A6", "#2B5E78", "#7DB3C6"])
DARK = dict(floor="#14213C", inner="#1B2C4B", line="#4B6684", solid="#24395A", wall="#B9CAD6", edge="#D5E1E9", halo="#101B33", ink="#EEF0EA",
            a="#EE7350", b="#7CC0DE", on="#0B1428", grey="#B2C2CE", even="#B2C2CE", dim="#8796A5", ring="#FFFFFF",
            warm=["#EE7350", "#F7B9A2", "#C8553D", "#FF9E8A", "#D9694A", "#F4D3C6", "#B4492F", "#E98A6C"],
            cool=["#7CC0DE", "#D3EAF5", "#4896BF", "#A9CDDF", "#5FB2DA", "#EEF6FA", "#6F9DB8", "#94D3EE"])


class _Marks:
    """The colours of a map and what's drawn on it, for the theme in use when they're asked for."""
    def __getattr__(self, k: str):
        try:
            return (DARK if ui.is_dark() else LIGHT)[k]
        except KeyError:
            raise AttributeError(k) from None


M = _Marks()


class ByTheme(dict):
    """{"A": "a", …}: a dict whose values are M's colours, looked up as they're used."""
    def __getitem__(self, k):
        return getattr(M, dict.__getitem__(self, k))

    def get(self, k, d=None):
        return self[k] if k in self else d

    def values(self):
        return [self[k] for k in self]

    def items(self):
        return [(k, self[k]) for k in self]


class ListByTheme:
    """One of M's lists of shades, looked up as it's used."""
    def __init__(self, k: str):
        self._k = k

    def __getitem__(self, i):
        return getattr(M, self._k)[i]

    def __len__(self):
        return len(LIGHT[self._k])

    def __iter__(self):
        return iter(getattr(M, self._k))


# ---------------------------------------------------------------- the maps
@lru_cache(maxsize=1)
def _shapes() -> dict:
    try:
        return json.loads((Path(__file__).parent / "map_shapes.json").read_text(encoding="utf-8"))
    except Exception:          # the file didn't come along: the VOD's own pictures are used instead
        return {}


_FIT: dict = {}           # {a sheet-only map: (what it was lined up from, how its sheet sits on the minimap)}: the same for everyone


def learn(name: str, key, hills=None, sites: dict | None = None) -> None:
    """Line a sheet-only map up with the minimap, from its hills or bomb sites. key: what they came from (so it's done once)."""
    if name in _FIT and _FIT[name][0] == key:
        return
    f = callouts.fit(callouts.sheet(name), callouts.anchors(hills, sites))
    if f or name not in _FIT:
        _FIT[name] = (key, f)


def needs(name: str) -> bool:
    """Is this one of the maps that has to be lined up first."""
    return bool(callouts.sheet(name))


def _split(n: str) -> tuple[str, str]:
    """A callout as (what its pin says, its name): "P1/Laundry" is ("P1", "Laundry"), "A Site" is ("A", ""), "Mid" is ("", "Mid")."""
    p, _, word = n.partition("/")
    if len(p) == 2 and p[0] == "P" and p[1].isdigit():
        return p, word
    return (n[0], "") if n in ("A Site", "B Site") else ("", n)


def art(name: str | None, loose: bool = False) -> dict | None:
    """A map ready to draw: {name, paths, mat (how the drawing sits on the minimap, None: as it is), box (x0, y0, x1, y1), spots
    [(pin, name, x, y)]}. None for a map that isn't drawn, or one that can't be lined up with the minimap yet; loose=True
    draws that one anyway, on its own (nothing the VOD reader measured can go on it)."""
    v = _shapes().get(name or "")
    if not v:
        return None
    mat, box = None, tuple(v["box"])
    if needs(name):
        f = (_FIT.get(name) or (None, None))[1]
        if f:
            a, b, c, d = f[0] / SHEET, f[1] / SHEET, f[2], f[3]
            mat = (a, b, -b, a, c, d)
            xs, ys = zip(*[(a * x - b * y + c, b * x + a * y + d) for x in (box[0], box[2]) for y in (box[1], box[3])])
            box = (min(xs), min(ys), max(xs), max(ys))
            spots = [(n, f[0] * x - f[1] * y + f[2], f[1] * x + f[0] * y + f[3]) for n, x, y in callouts.sheet(name)]
        elif loose:
            spots = [(n, x * SHEET, y * SHEET) for n, x, y in callouts.sheet(name)]
        else:
            return None
    else:
        spots = callouts.on(name)
    return {"name": name, "paths": v, "mat": mat, "box": box,
            "spots": [(*_split(n), *_MOVED.get((name, n), (x, y))) for n, x, y in spots]}


def _geo(a: dict) -> str:
    """The map itself as SVG, in this theme's colours."""
    p, rnd = a["paths"], "stroke-linejoin='round' stroke-linecap='round'"
    g = (f"<path d='{p['floor']}' fill='{M.floor}' fill-rule='evenodd'/><path d='{p['inner']}' fill='{M.inner}' fill-rule='evenodd'/>"
         f"<path d='{p['line']}' fill='none' stroke='{M.line}' stroke-width='.8' {rnd}/>"
         f"<path d='{p['solid']}' fill='{M.solid}' stroke='{M.wall}' stroke-width='1' stroke-linejoin='round' fill-rule='evenodd'/>"
         f"<path d='{p['wall']}' fill='none' stroke='{M.wall}' stroke-width='1.1' {rnd}/>"
         f"<path d='{p['floor']}' fill='none' stroke='{M.edge}' stroke-width='2.2' {rnd}/>")
    return f"<g transform='matrix({' '.join(f'{x:.5g}' for x in a['mat'])})'>{g}</g>" if a["mat"] else g


@lru_cache(maxsize=48)
def _picture(name: str, dark: bool, mat, scale: int) -> str:
    W, H = PIC
    s = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {W} {H}' width='{W * scale}' height='{H * scale}'>"
         + _geo({"paths": _shapes()[name], "mat": mat}) + "</svg>")
    return "data:image/svg+xml;base64," + base64.b64encode(s.encode()).decode()


def picture(a: dict, scale: int = 3) -> str:
    """The map as a picture (an SVG in a data: address) the size and place of the minimap's own."""
    return _picture(a["name"], ui.is_dark(), a["mat"], scale)


# ---------------------------------------------------------------- which names fit
def _wide(t: str, fs: float) -> float:
    return len(t) * fs * _CH


def layout(a: dict, width: float, fs: float, pins=(), busy=(), skip=(), pin_d: float = 1.75, bubbles: dict | None = None, gap: float = .46, box=None, under=(), nudge: bool = False) -> list[dict]:
    """The names that fit when the map is `width` pixels wide and its names fs pixels tall, none over another: [{i (which
    callout), x, y, off (pixels below its spot), dx (pixels right of it), t, s}]. pins: the pins drawn ("P1", "A"…), whose names go under them (or over,
    where under is taken); busy: other things on the map to keep clear of, [(x, y, w, h)] with x, y in the map's units and
    w, h in pixels; skip: callouts named some other way; bubbles: {i: diameter in pixels} for spots under a bubble; under:
    spots with a label on them, named below it or above it; nudge: a name may sit a little off its spot rather than go missing.
    A name with no room at that size is tried again smaller and a little off its spot (s: the size it got, 1 for the usual), and only left out when that doesn't fit either."""
    x0, y0, x1, y1 = box or a["box"]
    k = (x1 - x0) / max(width, 1)                      # map units to a pixel
    taken = [(x, y, w * k, h * k) for x, y, w, h in busy]
    hit = lambda x, y, w, h: any(abs(b[0] - x) < (b[2] + w) * (gap + .05) and abs(b[1] - y) < (b[3] + h) * gap for b in taken)  # noqa: E731
    bubbles = bubbles or {}
    size = {}
    for i, (pin, _, x, y) in enumerate(a["spots"]):
        d = bubbles.get(i) or (fs * pin_d if pin and pin in pins else 0)
        size[i] = d
        if d:
            taken.append((x, y, d * k, d * k))
    out, missed = [], []
    # bubbles are named first, then pins, then the rest; among equals the sheet's own order
    for i, (pin, name, x, y) in sorted(enumerate(a["spots"]), key=lambda q: -(2 if q[0] in bubbles else 1 if size[q[0]] else 0)):
        t = name or ((f"{pin} Site" if pin in "AB" else pin) if i in bubbles else "")
        if not t or t in skip:
            continue
        w, h, d = _wide(t, fs) * k, fs * k, size[i]
        tries = [d / 2 + fs * .62, -(d / 2 + fs * .62)] if d else [fs * 1.55, -fs * 1.55] if i in under else [0, *((q * fs for q in (.6, -.6, 1.1, -1.1, 1.7, -1.7)) if nudge else ())]
        if d and nudge:
            tries += [d / 2 + fs * 1.3, -(d / 2 + fs * 1.3)]
        side = d / 2 + _wide(t, fs) / 2 + fs * .35
        for off, dx in [(v, 0) for v in tries] + ([(0, side), (0, -side)] if d and nudge else []):          # under it or over it, else beside it
            ly, lx = y + off * k, x + dx * k
            if not hit(lx, ly, w, h) and x0 - 2 <= lx - w / 2 + w * .1 and lx + w / 2 - w * .1 <= x1 + 2:
                taken.append((lx, ly, w, h))
                out.append({"i": i, "x": x, "y": y, "off": off, "dx": dx, "t": t, "b": i in bubbles, "s": 1})
                break
        else:
            missed.append((i, t, x, y, d))
    small = max(.82, min(1, 7.8 / fs)); f = fs * small
    for i, t, x, y, d in missed:
        w, h, r = _wide(t, f) * k, f * k, d / 2
        up, side = (r + f * .62 if d else 0), r + _wide(t, f) / 2 + f * .35
        spot_ = ([(up, 0), (-up, 0), (0, side), (0, -side)] if d else [(0, 0)]) + [(s_ * (r + q * f), v * side) for q in (.7, 1.2, 1.7, 2.3) for s_ in (1, -1) for v in (0, .5, -.5, 1, -1)]
        for off, dx in spot_:
            ly, lx = y + off * k, x + dx * k
            if not hit(lx, ly, w, h) and x0 - 2 <= lx - w * .4 and lx + w * .4 <= x1 + 2 and y0 <= ly - h * .4 and ly + h * .4 <= y1:
                taken.append((lx, ly, w, h))
                out.append({"i": i, "x": x, "y": y, "off": off, "dx": dx, "t": t, "b": i in bubbles, "s": small})
                break
    return out


# widths a map comes in: names are chosen for each, and the page shows the ones for the width the map really has
_STEPS = (0, 250, 300, 350, 400, 470, 560, 680, 820)


def _px(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


CSS = ("<style>.cbm { position: relative; width: 100%; font-family: inherit; line-height: 1; --fs: var(--fd); }"
       " .cbm > svg { position: absolute; inset: 0; width: 100%; height: 100%; display: block; overflow: visible; }"
       " .cbm-n { position: absolute; inset: 0; container-type: inline-size; pointer-events: none; }"
       " .cbm-n span { display: none; position: absolute; transform: translate(-50%, -50%); font-size: var(--fs); line-height: 1; white-space: nowrap; font-weight: 500; }"
       " .cbm-n span.b { font-weight: 600; }"
       # a mark sits in the middle of a box of no size at its spot (never moved with a transform: a hover box pinned to a phone's screen would be pinned to the mark instead)
       " .cbm .pt { position: absolute; width: 0; height: 0; display: flex; align-items: center; justify-content: center; }"
       " .cbm .mk { flex: none; box-sizing: border-box; border-radius: 50%; display: flex; align-items: center; justify-content: center; line-height: 1; white-space: nowrap; font-variant-numeric: tabular-nums; }"
       " .cbm .pn { width: calc(var(--fs) * 1.75); height: calc(var(--fs) * 1.75); font-size: calc(var(--fs) * .78); font-weight: 700; }"
       " .cbm .ch { border-radius: 0; padding: calc(var(--fs) * .32) calc(var(--fs) * .55); font-size: var(--fs); font-weight: 600; line-height: 1.1; }"
       " .cbm .cb-tap.pt:hover, .cbm .cb-tap.pt:focus { z-index: 30; }"
       " .cbm .fp { display: none; }"
       + "".join(f" @container (min-width: {lo}px){'' if j + 1 == len(_STEPS) else f' and (max-width: {_STEPS[j + 1] - .02}px)'} {{ .cbm-n span.w{j} {{ display: block; }} }}"
                 for j, lo in enumerate(_STEPS))
       + " @media (max-width: 640px) { .cbm { --fs: var(--fp); } .cbm .fd { display: none; } .cbm .fp { display: flex; } }"
       # a small laptop: beside a menu the map is hardly wider than a phone's, so it takes the phone's lettering
       " @media (min-width: 1001px) and (max-width: 1180px) { [data-testid='stColumn'] [class*='st-key-cbxb_'] .cbm { --fs: var(--fp); } [data-testid='stColumn'] [class*='st-key-cbxb_'] .cbm .fd { display: none; } [data-testid='stColumn'] [class*='st-key-cbxb_'] .cbm .fp { display: flex; }"
       " } @media (min-width: 769px) and (max-width: 950px) { [class*='st-key-cbxb_'] .cbm { --fs: var(--fp); } [class*='st-key-cbxb_'] .cbm .fd { display: none; } [class*='st-key-cbxb_'] .cbm .fp { display: flex; } }</style>")


def _spread(items: list, width: float, fs: float, box, clear=()) -> list[tuple[float, float]]:
    """Where the middles of these labels go so that none covers another, or a pin: [(x, y, text)], as close to where they
    belong as they can be, and inside the map. clear: the pins, [(x, y, width in pixels)]."""
    k = (box[2] - box[0]) / max(width, 1)
    pos = [[x, y] for x, y, _ in items]
    half = [((_wide(t, fs) + fs * 1.1) * k / 2 + 1.5 * k, (fs * 1.75) * k / 2 + 1.5 * k) for *_, t in items]
    for _ in range(160):
        moved = False
        for i in range(len(pos)):
            for j in range(i + 1, len(pos)):
                dx, dy = pos[j][0] - pos[i][0], pos[j][1] - pos[i][1]
                ox, oy = half[i][0] + half[j][0] - abs(dx), half[i][1] + half[j][1] - abs(dy)
                if ox > 0 and oy > 0:
                    moved = True
                    if oy <= ox * 1.4:                 # apart up and down when that's the shorter way (labels are wide)
                        s = (oy / 2 + .05) * (1 if dy > 0 or (dy == 0 and j > i) else -1)
                        pos[i][1] -= s; pos[j][1] += s
                    else:
                        s = (ox / 2 + .05) * (1 if dx > 0 or (dx == 0 and j > i) else -1)
                        pos[i][0] -= s; pos[j][0] += s
        for q, (hw, hh) in zip(pos, half):
            for x, y, d in clear:                      # a pin stays where it is: the label goes over or under it
                ox, oy = hw + d * k / 2 - abs(q[0] - x), hh + d * k / 2 - abs(q[1] - y)
                if ox > .1 and oy > .1:
                    moved = True
                    q[1] += oy * (1 if q[1] >= y else -1)
            q[0] = min(max(q[0], box[0] + hw), box[2] - hw); q[1] = min(max(q[1], box[1] + hh), box[3] - hh)
        if not moved:
            break

    def over(i, x, y):                                 # how much of something else a label would cover there
        hw, hh = half[i]
        return (sum(max(0, hw + half[j][0] - abs(pos[j][0] - x)) * max(0, hh + half[j][1] - abs(pos[j][1] - y)) for j in range(len(pos)) if j != i)
                + sum(max(0, hw + d * k / 2 - abs(x - u)) * max(0, hh + d * k / 2 - abs(y - v)) for u, v, d in clear))
    for i, (hw, hh) in enumerate(half):                # one with nowhere to be pushed to (against the map's edge, say): the nearest clear place instead
        if over(i, *pos[i]) > .5:
            x0, y0, _ = items[i]
            near = [(x0 + a * hh, y0 + b * hh) for a in range(-8, 9) for b in range(-6, 7)]
            near = [(x, y) for x, y in near if box[0] + hw <= x <= box[2] - hw and box[1] + hh <= y <= box[3] - hh]
            if near:
                pos[i] = list(min(near, key=lambda q: (over(i, *q) * 4 + math.hypot(q[0] - x0, q[1] - y0))))  # noqa: B023
    return [tuple(q) for q in pos]


def _arc(x: float, y: float, r: float) -> str:
    return f"M{_px(x - r)} {_px(y)}a{_px(r)} {_px(r)} 0 1 0 {_px(2 * r)} 0a{_px(r)} {_px(r)} 0 1 0 {_px(-2 * r)} 0Z"


def _line(pts) -> str:
    return "M" + "L".join(f"{_px(x)} {_px(y)}" for x, y in pts)


def html(a: dict, mode: str | None = None, w: tuple = (620, 361), fs: tuple = (12, 10), names: bool = True, pins: bool = True, hills=None, sites: dict | None = None,
         fights: dict | None = None, rings=(), routes=(), dots=(), chips=(), fit: float | None = None, pad: float = 3, label: str = "", nudge: bool = False, marks=(), arrows=(), base: str = "") -> str:
    """The map for a page, at the width of whatever it's put in.

    mode: which pins it has (Hardpoint's hills, SnD's sites, None: neither); hills / sites: where the VODs have them.
    w: about how wide it will be on a computer and on a phone; fs: how tall its names are on each.
    fights: {which callout: (won, lost, tip)}: a bubble there, sized by the fights, in the colour of whoever won most.
    rings: [(x, y, r, side)]; routes: [(points, side, solid?)]; dots: [(x, y, side, filled?, tip)] (side: "a", "b" or "ink");
    chips: [(x, y, text, side, filled?, tip)]: labels, moved apart where they would cover each other.
    (A ring, route, dot or chip can carry one thing more at its end: a class name, so the page can hide it: see K.switches and K.sides.)
    marks: [(x, y, name, text, size, background, text colour, tip)]: bubbles of anything else (spawns, kills, seconds), with
    their own name under them in place of the map's; size: 0 to 1, how big among them.
    arrows: [(from (x, y), to (x, y), side, how thick: 0 to 1)]: curved arrows from one spot to another.
    fit: the shape (width / height) of the box it has to fill; nudge: see layout().
    base: a class with the bare map as its background (backdrop()), for a figure that shows the same map many times over: each
    then holds only what's drawn on it."""
    x0, y0, x1, y1 = a["box"]
    x0, y0, x1, y1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad
    if fit:
        bw, bh = x1 - x0, y1 - y0
        if bw / bh < fit:
            c = (x0 + x1) / 2; x0, x1 = c - bh * fit / 2, c + bh * fit / 2
        else:
            c = (y0 + y1) / 2; y0, y1 = c - bw / fit / 2, c + bw / fit / 2
    box = (x0, y0, x1, y1); bw, bh = x1 - x0, y1 - y0
    px = lambda x: f"{100 * (x - x0) / bw:.2f}%"  # noqa: E731
    py = lambda y: f"{100 * (y - y0) / bh:.2f}%"  # noqa: E731
    col = lambda s: M.a if s == "a" else M.b if s == "b" else M.ink  # noqa: E731
    # pins: the VODs' own places for the hills and sites when they're known, else the callout sheet's
    show = {"HP": "P", "SND": "AB"}.get(mode or "", "") if pins else ""
    at = {c["name"]: tuple(c["spot"]) for c in hills or []} | {k: tuple(v) for k, v in (sites or {}).items() if v}
    fights = {i: (*v, None) for i, v in (fights or {}).items()}
    # (off Hardpoint a hill without a name of its own is still a callout: it's written, "P4", in place of its pin)
    spots = [(p, n or (p if names and p[:1] == "P" and "P" not in show else n), *(at.get(p, (x, y)) if p and p[0] in show else (x, y))) for p, n, x, y in a["spots"]]
    spots += [(k, "", *v) for k, v in at.items() if k[0] in show and all(p != k for p, *_ in spots)]      # a site the sheet doesn't have
    twice = [m[2].split(" (")[0] for m in marks]
    for x, y, full, txt, size, bg, fg, tip in marks:
        nm = full.split(" (")[0]                           # (where it is shows which one it is, unless two on the map share the name)
        j = min((i for i, (p, n, *_) in enumerate(spots) if i not in fights and (n == nm or not n and nm in (p, f"{p} Site"))), key=lambda i: math.hypot(spots[i][2] - x, spots[i][3] - y), default=None)
        if j is not None and spots[j][1]:                  # the map's own name for it makes way (a hill's pin stays)
            spots[j] = (spots[j][0], "", *spots[j][2:])
        fights[len(spots)] = (0, 0, tip, (txt, size, bg, fg))
        spots.append(("", full if twice.count(nm) > 1 else nm, x, y))
    art_ = {**a, "spots": spots}
    P = [(i, p, x, y) for i, (p, _, x, y) in enumerate(art_["spots"]) if p and p[0] in show and i not in fights]
    dia = {i: (1.75 + 1.5 * q[1]) if q else 1.9 + min(w_ + l_, 24) / 15 for i, (w_, l_, _, q) in fights.items()}          # a bubble's size, in font sizes
    if len(fights) > 1:                                 # bubbles too close to read on the smaller of the two maps ease apart
        k = max(fs[j] * bw / max(w[j], 1) for j in (0, 1))
        ids = sorted(fights)
        for _ in range(40):
            moved = False
            for n, i in enumerate(ids):
                for j in ids[n + 1:]:
                    (xa, ya), (xb, yb) = spots[i][2:], spots[j][2:]
                    d, need = math.hypot(xb - xa, yb - ya), (dia[i] + dia[j]) * k / 2 * .92
                    if d < need:
                        moved = True
                        ux, uy = ((xb - xa) / d, (yb - ya) / d) if d > .5 else (1.0, 0.0)
                        s = (need - d) / 2 + .05
                        spots[i] = (*spots[i][:2], xa - ux * s, ya - uy * s); spots[j] = (*spots[j][:2], xb + ux * s, yb + uy * s)
            if not moved:
                break
    if fights:                                          # a pin beside a bubble steps out from under it
        k = max(fs[j] * bw / max(w[j], 1) for j in (0, 1))          # (room for it on the smaller of the two maps)
        for q, (i, p, x, y) in enumerate(P):
            round_ = [(*spots[j][2:], (dia[j] + 1.75) * k / 2 + .5) for j in fights] + [(u, v, 1.75 * k + .5) for n, (*_, u, v) in enumerate(P) if n != q]
            under = lambda u, v: sum(max(0, r - math.hypot(u - a_, v - b_)) for a_, b_, r in round_)  # noqa: E731, B023
            if under(x, y) > .01:                       # the nearest place around it that's clear of every bubble and pin
                near = [(x + r * k * math.cos(t * math.pi / 12), y + r * k * math.sin(t * math.pi / 12)) for r in (.5, 1, 1.5, 2, 2.5, 3, 3.5, 4) for t in range(24)]
                near = [(u, v) for u, v in near if x0 + k * .9 < u < x1 - k * .9 and y0 + k * .9 < v < y1 - k * .9] or near
                x, y = min(near, key=lambda c: (under(*c) * 6 + math.hypot(c[0] - x, c[1] - y)))  # noqa: B023
            P[q] = (i, p, x, y)
            spots[i] = (*spots[i][:2], x, y)
    # what's drawn on it: rings, then every route's casing, then the routes
    over = ""
    for x, y, r, s, *c in rings:
        over += f"<path{f' class={c[0]}' if c and c[0] else ''} d='{_arc(x, y, r)}' fill='{col(s)}' fill-opacity='.2' stroke='{col(s)}' stroke-width='1.4'/>"
    if routes:
        th = min(1.0, 620 / max(w[0], 1))                    # a map drawn big keeps its lines about as thin as one drawn small
        rnd = "stroke-linejoin='round' stroke-linecap='round'"
        cls = list(dict.fromkeys(r[3] if len(r) > 3 else "" for r in routes))
        of = lambda c: [r for r in routes if (r[3] if len(r) > 3 else "") == c]  # noqa: E731
        for c in cls:
            over += f"<path{f' class={c}' if c else ''} d='{''.join(_line(r[0]) for r in of(c))}' fill='none' stroke='{M.halo}' stroke-width='{5.4 * th:.2f}' stroke-opacity='.9' {rnd}/>"
        for s in ("b", "a", "ink"):
            for solid in (False, True):
                for c in cls:
                    d = "".join(_line(r[0]) for r in of(c) if r[1] == s and bool(r[2]) == solid)
                    if d:
                        over += (f"<path{f' class={c}' if c else ''} d='{d}' fill='none' stroke='{col(s)}' {rnd} " + (f"stroke-width='{2.8 * th:.2f}'/>" if solid else f"stroke-width='{1.8 * th:.2f}' stroke-opacity='.85' stroke-dasharray='4 4'/>"))
    for (ax, ay), (bx, by), s, k in arrows:
        d = math.hypot(bx - ax, by - ay)
        if d < 14:
            continue
        ux, uy = (bx - ax) / d, (by - ay) / d
        cx, cy = (ax + bx) / 2 - uy * d * .16, (ay + by) / 2 + ux * d * .16                   # a slight bow, so there and back don't lie on each other
        vx, vy = bx - cx, by - cy; v = math.hypot(vx, vy) or 1; vx, vy = vx / v, vy / v
        wx, wy = cx - ax, cy - ay; w_ = math.hypot(wx, wy) or 1
        sx, sy = ax + wx / w_ * 8, ay + wy / w_ * 8                                            # (clear of the spot it leaves, and stopping short of the one it reaches)
        tx, ty = bx - vx * 5, by - vy * 5; wd = 2.2 + 2.6 * k; hd = 7.5 + 4 * k
        ex, ey = tx - vx * hd * .8, ty - vy * hd * .8
        path = f"M{_px(sx)} {_px(sy)}Q{_px(cx)} {_px(cy)} {_px(ex)} {_px(ey)}"
        head_ = f"M{_px(tx)} {_px(ty)}L{_px(tx - vx * hd - vy * hd * .55)} {_px(ty - vy * hd + vx * hd * .55)}L{_px(tx - vx * hd + vy * hd * .55)} {_px(ty - vy * hd - vx * hd * .55)}Z"
        over += (f"<path d='{path}' fill='none' stroke='{M.halo}' stroke-width='{wd + 2.6:.1f}' stroke-linecap='round'/><path d='{head_}' fill='{M.halo}' stroke='{M.halo}' stroke-width='2.6' stroke-linejoin='round'/>"
                 f"<path d='{path}' fill='none' stroke='{col(s)}' stroke-width='{wd:.1f}' stroke-linecap='round'/><path d='{head_}' fill='{col(s)}'/>")
    drawn = ""
    for i, p, x, y in P:
        hill = p[0] == "P"
        drawn += (f"<span class='pt' style='left:{px(x)}; top:{py(y)}'><span class='mk pn' style='background:{M.ink if hill else M.halo}; color:{M.halo if hill else M.ink}; "
                  f"border:1.5px solid {M.halo if hill else M.ink}'>{p}</span></span>")
    tap = lambda tip: "class='pt{} cb-tap' tabindex='0'" if tip else "class='pt{}'"  # noqa: E731
    for i, (won, lost, tip, own) in sorted(fights.items(), key=lambda q: -dia[q[0]]):
        x, y = art_["spots"][i][2:]
        txt, c_, fg = (own[0], own[2], own[3]) if own else (f"{won}–{lost}", M.b if won > lost else M.a if lost > won else M.even, M.on if won != lost else "#0B1428")
        drawn += (f"<span {tap(tip).format('')} style='left:{px(x)}; top:{py(y)}'><span class='mk' style='width:calc(var(--fs) * {dia[i]:.2f}); height:calc(var(--fs) * {dia[i]:.2f}); background:{c_}; "
                  f"color:{fg}; border:1.5px solid {M.halo}; font-size:max(8.5px, calc(var(--fs) * .84)); font-weight:600'>{txt}</span>{tip}</span>")
    for x, y, s, filled, tip, *c in dots:
        drawn += (f"<span {tap(tip).format(f' {c[0]}' if c and c[0] else '')} style='left:{px(x)}; top:{py(y)}'><span class='mk' style='width:max(9px, var(--fs)); height:max(9px, var(--fs)); background:{col(s) if filled else M.floor}; "
                  f"border:2px solid {col(s)}'></span>{tip}</span>")
    busy = {0: [], 1: []}
    if chips:
        for j in (0, 1):                                              # laid out for each of the two widths
            spots_ = _spread([(c[0], c[1], c[2]) for c in chips], w[j], fs[j], box, [(x, y, fs[j] * 1.75) for *_, x, y in P] + [(x, y, max(9, fs[j])) for x, y, *_ in dots] + [(*spots[i][2:], d * fs[j]) for i, d in dia.items()])
            for (x, y), (_, _, t, s, filled, tip, *c) in zip(spots_, chips):
                drawn += (f"<span {tap(tip).format((' fd' if j == 0 else ' fp') + (f' {c[0]}' if c and c[0] else ''))} style='left:{px(x)}; top:{py(y)}'><span class='mk ch' style='background:{col(s) if filled else M.halo}; "
                          f"color:{M.on if filled and s != 'ink' else M.halo if filled else col(s)}; border:1.5px solid {M.halo if filled else col(s)}'>{t}</span>{tip}</span>")
                busy[j].append((x, y, _wide(t, fs[j]) + fs[j] * 1.1, fs[j] * 1.8))
    names_ = ""
    if names:
        said = {t.split(" · ")[0].split(", ")[0] for _, _, t, *_ in chips}
        seen: dict = {}
        for j, lo in enumerate(_STEPS):
            ww = max(lo, 200) if lo else 220
            ph = 1 if ww < 440 and w[0] > 440 else 0                 # a wide map only gets this narrow on a phone
            f_ = fs[ph]
            extra = [(x, y, max(9, f_) + 2, max(9, f_) + 2) for x, y, *_ in dots] + busy[ph] + (busy[0] if ph and lo >= 350 else busy[1] if not ph and lo < 560 else [])      # (a small laptop shows the computer's labels on a map this narrow, or the phone's on one this wide)
            for q in layout(art_, ww, f_, pins=[p for _, p, *_ in P], busy=extra, skip=said, bubbles={i: d * f_ for i, d in dia.items()}, box=box, nudge=nudge,
                            under={i for i, (_, _, x, y) in enumerate(spots) if any(math.hypot(x - c[0], y - c[1]) < 16 for c in chips)}):
                seen.setdefault((q["i"], round(q["off"] / f_, 2), round(q["dx"] / f_, 2), round(q["s"], 2)), [q, []])[1].append(j)
        # a name that got room at one width keeps it at every wider one where it isn't placed some other way
        for (i, off, dx, sm), (q, js) in seen.items():
            x_ = px(q["x"]) if not dx else f"calc({px(q['x'])} + var(--fs) * {dx:.2f})"
            y_ = py(q["y"]) if not off else f"calc({py(q['y'])} + var(--fs) * {off:.2f})"
            size_ = f"; font-size:calc(var(--fs) * {sm:.2f})" if sm < 1 else ""
            names_ += f"<span class='{'b ' if q['b'] else ''}{' '.join(f'w{j}' for j in js)}' style='left:{x_}; top:{y_}{size_}'>{q['t']}</span>"
        halo = M.halo
        sh = ", ".join(f"{dx}px {dy}px {b}px {halo}" for dx, dy, b in ((0, 0, 2), (0, 0, 2), (0, 0, 3), (1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1)))
        names_ = f"<div class='cbm-n' style='color:{M.ink}; text-shadow:{sh}'>{names_}</div>"
    return (f"<div class='cbm{' ' + base if base else ''}' data-sc data-nocu style='--fd:{fs[0]}px; --fp:{fs[1]}px; aspect-ratio:{bw:.1f} / {bh:.1f}; color:{M.ink}'>"
            f"<svg viewBox='{_px(x0)} {_px(y0)} {_px(bw)} {_px(bh)}' role='img' aria-label='{label or a['name'] + ' with its callouts'}'>{'' if base else _geo(a)}{over}</svg>{names_}{drawn}</div>")


def backdrop(a: dict, cls: str, pad: float = 3) -> str:
    """The style that puts the bare map behind everything with this class: see html(base=…)."""
    x0, y0, x1, y1 = a["box"]
    x0, y0, x1, y1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad
    bw, bh = x1 - x0, y1 - y0; W, H = PIC
    return (f"<style>.cbm.{cls} {{ background: url({picture(a)}) no-repeat; background-size: {100 * W / bw:.3f}% {100 * H / bh:.3f}%; "
            f"background-position: {100 * x0 / (W - bw):.3f}% {100 * y0 / (H - bh):.3f}%; }}</style>")
