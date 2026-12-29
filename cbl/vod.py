"""Read a CODCaster VOD: the live overlay (both team tables, the score, the clock and the event banner), turned into a
timeline of kills, deaths, score changes and mode events, checked against the end-of-map scoreboard.

    from cbl import vod
    result = vod.read_video("map3.mp4")          # dict, plain types (see read_video)

How it reads the overlay
- The video is sampled 4 times a second (every 15th frame at 60 fps).
- Every number in the team tables (K/D, streak, and the mode's fourth column: hill time, plants or data uploaded) and
  the two big scores use one fixed font, so each character is cut out and matched against stored examples of that font
  (cbl/vod_digits.npz). That takes microseconds; Tesseract would take a tenth of a second per number.
- Tesseract is used only for things that change rarely: the event banner under the score (only when it changes),
  the clock, and the player names.
- A frame only counts when the overlay is clearly on screen (it's hidden during killcams, "Match Point" and the end
  screen), and only confident readings are used.
- Counts never go down, so for each player the longest run of readings that never goes down is kept. One bad reading,
  too high or too low, can't drag the rest with it.
- The skull beside a row marks a dead player, which gives the exact moment of each death.

Checks
The final live numbers must equal the end-of-map scoreboard (read with cbl.ocr, the same reader the Scorekeeper uses)
for every player: kills, deaths, and the fourth column. Anything that doesn't match is listed in result["checks"].
"""
from __future__ import annotations

import os
import queue
import re
import threading
from collections import Counter
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

import numpy as np

DIGITS = Path(__file__).resolve().parent / "vod_digits.npz"
FPS = 4                       # samples per second of video
CONF = 0.35                   # a character must beat the runner-up by this margin to count
W, H = 1920, 1080             # overlay positions are for a 1920x1080 frame; other sizes are scaled to it
ROWS = [113, 145, 177, 209]   # row centres of the four player rows in each team table
SLOTS = ["A1", "A2", "A3", "A4", "B5", "B6", "B7", "B8"]
READER_VERSION = "2026.12.29"   # saved with every result, so results from an older reader can be found and rebuilt
MODES = {"HP": "Hardpoint", "SND": "Search and Destroy", "HJ": "Hijack"}
COL4 = {"HP": ("hill_time", "Hill time"), "SND": ("bombs_planted", "Plants"), "HJ": ("data_uploaded", "Data uploaded")}
TRADE_SEC = 5                 # a death is traded when a teammate kills the killer within this many seconds
MULTI_SEC = 4                 # kills this close together by one player make a multi-kill


def _regions() -> dict:
    r = {}
    for i, y in enumerate(ROWS):
        a, b = f"A{i + 1}", f"B{i + 5}"
        r[a + ".kd"], r[a + ".c3"], r[a + ".c4"] = (450, y - 15, 532, y + 15), (532, y - 15, 585, y + 15), (585, y - 15, 655, y + 15)
        r[b + ".kd"], r[b + ".c3"], r[b + ".c4"] = (1672, y - 15, 1757, y + 15), (1757, y - 15, 1808, y + 15), (1808, y - 15, 1878, y + 15)
        r[a + ".nm"], r[b + ".nm"] = (85, y - 15, 450, y + 15), (1305, y - 15, 1672, y + 15)
    r.update({"sa": (780, 40, 900, 112), "sb": (1020, 40, 1140, 112), "clk": (905, 28, 1015, 68), "banner": (725, 132, 1195, 170)})
    return r


REG = _regions()


def _read_kds(r: dict) -> list[str]:
    """The players whose K/D could be read for sure on this frame."""
    return [s for s in SLOTS if _kd(r.get(s + ".kd")) and r.get(s + ".kd~", 0) >= CONF]


def _need(rows: dict) -> int:
    """How many K/Ds have to be readable for a frame to count as live play. rows: {player row: frames it was read on}.
    A 3v3 or a 4v4 needs four, as always: with six or eight rows on screen one or two can be unreadable for a moment. A 2v2 only
    has four, so asking for four would throw away every frame with one hard-to-read row: there it's one fewer than the lobby."""
    top = max(rows.values(), default=0)
    lobby = sum(1 for n in rows.values() if n >= top * .3)
    return 4 if top < 20 or lobby > 4 else max(2, lobby - 1)


# ---------------------------------------------------------------- the digit matcher
GH, GW = 18, 14   # every character is scaled into this box


def _mask(gray: np.ndarray) -> np.ndarray:
    """Text pixels. Ordinary rows have light text on dark; the highlighted row (the player being watched) has dark
    text on a light or mid-grey bar. Whichever side of the cut covers less of the cell is the text."""
    import cv2
    if int(gray.max()) - int(gray.min()) < 8:
        return np.zeros(gray.shape, bool)
    t, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)   # the cut that best separates text from background
    bright = gray > t
    if bright.mean() <= .5:
        return gray > max(t, 95)
    return gray < min(t, 170)


def glyphs(gray: np.ndarray) -> list[np.ndarray]:
    """The characters in a cell, left to right, each scaled into a GHxGW box."""
    import cv2
    m = _mask(gray)
    m[:, m.mean(axis=0) > 0.8] = False                 # table dividers: a column lit for nearly the full height is a line
    n, lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    boxes = [[st[i, 0], st[i, 0] + st[i, 2], st[i, 1], st[i, 1] + st[i, 3], i] for i in range(1, n) if st[i, 4] >= 4]
    if not boxes:
        return []
    th = max(b[3] - b[2] for b in boxes)
    if th < 6:
        return []
    boxes.sort()
    merged = []
    for b in boxes:                                    # pieces that overlap left to right are one character (a colon's dots)
        if merged and b[0] < merged[-1][1] - 1:
            p = merged[-1]; p[0], p[1], p[2], p[3] = min(p[0], b[0]), max(p[1], b[1]), min(p[2], b[2]), max(p[3], b[3]); p.append(b[4])
        else:
            merged.append(b)
    tall = [b for b in merged if b[3] - b[2] >= th * .7]
    top, bot = min(b[2] for b in tall), max(b[3] for b in tall)
    out = []
    for b in merged:
        if b[3] < top + 1 or b[2] > bot - 1:
            continue
        sub = np.isin(lab[top:bot, b[0]:b[1]], b[4:]).astype(np.float32)
        out.append(_norm(sub))
    return out


def _norm(sub: np.ndarray) -> np.ndarray:
    import cv2
    h, w = sub.shape
    nw = max(1, min(GW, int(round(w * GH / max(h, 1)))))
    z = cv2.resize(sub, (nw, GH), interpolation=cv2.INTER_AREA if h > GH else cv2.INTER_LINEAR)
    box = np.zeros((GH, GW), np.float32)
    off = (GW - nw) // 2
    box[:, off:off + nw] = z
    return box


def _blur(g: np.ndarray) -> np.ndarray:
    import cv2
    return cv2.GaussianBlur(g, (0, 0), 1.0)


class Digits:
    """Stored examples of each character, per font ("tbl" for the team tables, "big" for the two scores)."""

    def __init__(self, path: Path | str = DIGITS):
        d = np.load(path)
        self.fonts = {f: (str(d[f + "_chars"]), d[f + "_mat"]) for f in ("tbl", "big", "mini") if f + "_chars" in d}

    def read(self, font: str, gray: np.ndarray) -> tuple[str, float]:
        chars, M = self.fonts[font]
        out, worst = "", 1.0
        for g in glyphs(gray):
            d = ((M - _blur(g).reshape(1, -1)) ** 2).mean(axis=1)
            i = int(d.argmin()); s = np.sort(d)
            conf = 1 - s[0] / (s[1] + 1e-6) if len(s) > 1 else 1.0   # how clearly the best match beats the runner-up
            out += chars[i]; worst = min(worst, conf)
        return out, (worst if out else 0.0)

    def classify(self, font: str, glyph: np.ndarray) -> tuple[str, float]:
        """One already-cut character: the best match and how clearly it beats the runner-up."""
        chars, M = self.fonts[font]
        d = ((M - _blur(glyph).reshape(1, -1)) ** 2).mean(axis=1)
        i = int(d.argmin()); s = np.sort(d)
        return chars[i], float(1 - s[0] / (s[1] + 1e-6))


def learn(examples: dict[tuple[str, str], list[np.ndarray]], path: Path | str = DIGITS) -> None:
    """Save stored examples: {(font, char): [glyph, ...]} -> the median of each, blurred like a reading."""
    out = dict(np.load(path)) if Path(path).exists() else {}   # fonts not being learned here are kept
    for font in sorted({f for f, _ in examples}):
        items = sorted((c, np.median(np.stack(v), axis=0)) for (f, c), v in examples.items() if f == font and len(v) >= 2)
        out[font + "_chars"] = np.array("".join(c for c, _ in items))
        out[font + "_mat"] = np.stack([_blur(m).reshape(-1) for _, m in items]).astype(np.float32)
    np.savez_compressed(path, **out)


# ---------------------------------------------------------------- Tesseract, for the rare things
# Each reading starts Tesseract as its own program (a tenth of a second), so while the video plays they run beside it, a few
# at a time, and are put in their places at the end (_settle). The words come out the same, only sooner.
def _start(pool, fn, img: np.ndarray, *args):
    """fn(img, ...) now, or (with a pool) soon: a stand-in that _settle() swaps for the text."""
    return pool.submit(fn, img.copy(), *args) if pool else fn(img, *args)


def _settle(v):
    """Every reading still on its way in a frame (or a feed line, or a dict of names), waited for and put in place."""
    if isinstance(v, Future):
        return v.result()
    if isinstance(v, dict):
        for k in v:
            v[k] = _settle(v[k])
    elif isinstance(v, list):
        for i, x in enumerate(v):
            if isinstance(x, (Future, dict, list)):
                v[i] = _settle(x)
    return v


def _tess(gray: np.ndarray, cfg: str = "--psm 7") -> str:
    import cv2
    import pytesseract
    if min(gray.shape) < 4 or gray.std() < 4:
        return ""
    g = cv2.resize(gray, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    if g.mean() < 128:
        g = 255 - g
    _, t = cv2.threshold(g, 110, 255, cv2.THRESH_BINARY)
    return pytesseract.image_to_string(t, config=cfg).strip()


def _tess_name(gray: np.ndarray) -> str:
    """A player's name on the scoreboard, without the number in front of it."""
    return re.sub(r"^\W*\d+\s*", "", _tess(gray))


def _tess_banner(bgr: np.ndarray) -> str:
    """The banner's words are white on a cyan, orange or dark bar: keep the near-white pixels as black-on-white text."""
    import cv2
    import pytesseract
    b, g, r = (bgr[..., i].astype(int) for i in range(3))
    cyan = ((b > 150) & (g > 150) & (r < 120)).mean() > .35    # Alpha's cyan bar has dark writing
    if cyan:
        text = bgr.max(axis=2) < 110
    else:
        text = bgr.min(axis=2) > 190                          # the orange and dark bars have white writing
    if text.mean() < .01:
        return ""
    t = np.where(text, 0, 255).astype(np.uint8)
    t = cv2.resize(t, None, fx=2, fy=2, interpolation=cv2.INTER_LINEAR)
    return pytesseract.image_to_string(t, config="--psm 7").strip()


def _skull(bgr: np.ndarray, x0: int, y: int) -> bool:
    """The skull beside a row: white on the dark rows, black on the highlighted (watched) row. Other icons sit in the
    same place, like SnD's bomb-carrier badge, but they're coloured; the skull has no colour."""
    import cv2
    c = bgr[y - 14:y + 14, x0:x0 + 32]
    g = cv2.cvtColor(c, cv2.COLOR_BGR2GRAY)
    a = (g < 90) if np.median(g) > 140 else (g > 200)
    if not .12 < a.mean() < .6:
        return False
    hsv = cv2.cvtColor(c, cv2.COLOR_BGR2HSV)
    bright = hsv[..., 2] > 120                      # colour only counts where it's bright (dark pixels' colour is noise)
    return bool(not bright.any() or (hsv[..., 1][bright] > 90).mean() < .15)


# ---------------------------------------------------------------- the kill feed
FEED_Y = [649 - 24 * k for k in range(6)]   # centres of the kill feed's lines, newest at the bottom
FEED_X = (70, 560)
CHAR_W = 9.4                                # the feed's font is fixed-width: each character is about 9.4 px wide


def _feed_masks(bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Team-coloured writing: cyan (Alpha) and orange-red (Bravo), brighter and more saturated than what's behind it."""
    import cv2
    h = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.int32)
    hue, sat, val = h[..., 0], h[..., 1], h[..., 2]
    out = []
    cyan = (hue >= 82) & (hue <= 104)
    for band in (cyan, (hue <= 14) | (hue >= 170)):
        sc = np.where(band, sat * val // 255, 0).astype(np.uint8)
        if sc.max() < 60:
            out.append(np.zeros(sc.shape, bool)); continue
        t, _ = cv2.threshold(sc, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        m = sc > max(t, 70)
        if m.mean() > .12:
            # the line's backing has taken the colour too (a feed over blue water reads as one long cyan bar): split
            # the coloured pixels alone, so only the brighter, more saturated letters stay
            if band is cyan:
                sc = np.where(hue <= 99, sc, 0).astype(np.uint8)   # blue water sits at the top of the cyan range
            on = sc[sc > 0]
            t2, _ = cv2.threshold(on.reshape(1, -1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU) if len(on) else (255, 0)
            m = sc > max(t2, 70)
        out.append(m)
    return out[0], out[1]


def _ocr_mask(m: np.ndarray) -> str:
    import cv2
    import pytesseract
    t = np.where(m, 0, 255).astype(np.uint8)
    t = cv2.copyMakeBorder(t, 6, 6, 6, 6, cv2.BORDER_CONSTANT, value=255)
    t = cv2.resize(t, None, fx=3, fy=3, interpolation=cv2.INTER_LINEAR)
    return pytesseract.image_to_string(t, config="--psm 7").strip()


# What killed: the white icon between the two names. Each is told apart by its size on screen (at 1080p): the HAN 86
# is the long rifle, the VEL 46 the short SMG, the Sang 9MM the pistol, the knife a long thin blade, a grenade (frag or
# semtex) a tall narrow one. After it, a skull means a headshot and a cross a wallbang.
GUNS = ("HAN 86", "VEL 46", "SANG 9MM")      # the guns in the league (the main two, and the pistol)
PRIMARY = ("HAN 86", "VEL 46")


def _icon_groups(band: np.ndarray, names: np.ndarray, a: int, b: int) -> list[tuple]:
    """The white icons between the names on a feed line: [(x, width, height, pixels)], left to right."""
    import cv2
    if b - a < 8:
        return []
    sub = band[:, a:b]
    v = sub.max(axis=2).astype(np.int32)
    s_ = cv2.cvtColor(sub, cv2.COLOR_BGR2HSV)[..., 1].astype(np.int32)
    m = (v > max(np.median(v) + 45, 150)) & (s_ < 80)
    if np.median(s_) > 120:
        # a strongly coloured background behind the line (blue water): the icon is the only grey-white thing there,
        # and its thin parts (the VEL 46's barrel) aren't much brighter than the background
        m |= (s_ < 50) & (v > 150)
    m &= ~names[:, a:b]
    xs = np.flatnonzero(m.any(axis=0))
    gs: list[list[int]] = []
    for x in xs:
        if gs and x - gs[-1][1] <= 6:
            gs[-1][1] = x
        else:
            gs.append([x, x])
    out = []
    for x0, x1 in gs:
        g = m[:, x0:x1 + 1]
        ys = np.flatnonzero(g.any(axis=1))
        if g.sum() >= 20:
            out.append((int(a + x0), int(x1 - x0 + 1), int(ys[-1] - ys[0] + 1), int(g.sum())))
    return out


def feed_icon(groups: list[tuple]) -> tuple[str | None, str]:
    """(what killed, markers) from a feed line's icons: what is "HAN 86", "VEL 46", "SANG 9MM", "Knife", "Frag" or
    "Semtex" (None when it doesn't look like any of them, e.g. the line was caught mid-slide); markers has "h" for the
    headshot skull and "w" for the wallbang cross."""
    if not groups:
        return None, ""
    _, w, h, _ = groups[0]
    if w >= 30 and h <= 8:
        what = "Knife"
    elif w >= 36 and h >= 9:
        what = "HAN 86"
    elif 22 <= w <= 33 and h >= 13:
        what = "VEL 46"
    elif w <= 17 and h >= 18:
        what = "Semtex" if w <= 12 else "Frag"
    elif 17 <= w <= 23 and 12 <= h <= 17:
        what = "SANG 9MM"
    else:
        what = None
    marks = ""
    for _, w, h, n in groups[1:]:
        if n < 25:
            continue
        if h >= 17 and 12 <= w <= 24:
            # the skull is solid (45% of its box or more); the wallbang (a wall with an arrow through it) is just as tall but thin (under 27%)
            marks += "h" if n >= .34 * w * h else "w"
        elif 9 <= w <= 16 and 10 <= h <= 17:
            marks += "w"
    return what, marks


def feed_marks(bgr: np.ndarray) -> list[list]:
    """The kill feed's lines without reading the names: [killer team, killer width, victim team, victim width, markers]."""
    return [[ln[0], ln[1], ln[2], ln[3], ln[7]] for ln in feed_lines(bgr, text=False) if ln]


def feed_lines(bgr: np.ndarray, cache: dict | None = None, pool=None, text: bool = True) -> list[list]:
    """The kill feed's lines, newest first: [killer team, killer width, victim team, victim width, killer text,
    victim text, what killed, markers]. Widths are in pixels; since the font is fixed-width they give each name's
    length, which is the main clue to who it is. The text is a rough reading, used only to tell apart names of the
    same length. What killed and the markers: see feed_icon (readers before 2026.11.27 saved the first six only)."""
    x0, x1 = FEED_X
    import cv2
    out = []
    for c in FEED_Y:
        band = bgr[c - 11:c + 11, x0:x1]
        cy, orr = _feed_masks(band)
        xs = np.flatnonzero((cy | orr).any(axis=0))
        if not len(xs) or not 8 <= xs[0] <= 24:          # a feed line starts at its bar's left edge; anything else isn't one
            break
        spans = []
        for x in xs:                                     # letters a few px apart are one name; the weapon icon makes the big gap
            if spans and x - spans[-1][1] <= 14:
                spans[-1][1] = x
            else:
                spans.append([x, x])
        spans = [sp for sp in spans if sp[1] - sp[0] >= 12]
        if len(spans) < 2:                               # one name only (a fall, a suicide): not a kill
            out.append(None); continue

        def part(sp):
            a, b = sp
            nc, no = cy[:, a:b + 1].sum(), orr[:, a:b + 1].sum()
            return ("A" if nc >= no else "B"), int(b - a), (cy if nc >= no else orr)[:, a:b + 1]
        kc, kw, km = part(spans[0]); vc, vw, vm = part(spans[-1])

        def sig(m):
            # a rough picture of the letters (12 x 4 cells): two names of the same length ("Nomo" and "Goat") mustn't
            # share a reading, while the same name on the next frame (a few cells off from noise) should
            return cv2.resize(m.astype(np.uint8) * 255, (12, 4), interpolation=cv2.INTER_AREA).ravel() > 90
        # the pieces each name is in go in the key too: "Nomo ノモ" is two pieces and "Goat" one, which the letter
        # pictures below can't be trusted to tell apart over a busy background
        key = (kc, kw // 2, vc, vw // 2, len(spans))
        ks, vs = sig(km), sig(vm)
        hit = None
        if cache is not None:
            for cks, cvs, txt in cache.get(key, []):
                if (cks != ks).sum() <= 8 and (cvs != vs).sum() <= 8:
                    hit = txt
                    break
        if hit:
            kt, vt = hit
        elif not text:
            kt = vt = ""
        else:
            kt, vt = _start(pool, _ocr_mask, km), _start(pool, _ocr_mask, vm)
            if cache is not None:
                cache.setdefault(key, []).append((ks, vs, (kt, vt)))
        # the icon sits in the widest gap between name pieces (a name with a space, like "Nomo ノモ", is two pieces)
        gaps = [(sp2[0] - sp1[1], sp1[1] + 1, sp2[0]) for sp1, sp2 in zip(spans, spans[1:])]
        _, ga, gb = max(gaps)
        what, marks = feed_icon(_icon_groups(band, cy | orr, ga, gb))
        out.append([kc, kw, vc, vw, kt, vt, what, marks])
    return out


# ---------------------------------------------------------------- whose view, and what they're holding
# The watched player's row on the scoreboard is lit up white, and the gun in their hands is written under the ammo
# count (bottom right). Each gun's name is matched against how it looks there (white letters, right-aligned).
GUN_BOX = (1770, 846, 1882, 872)     # x0, y0, x1, y1 of the gun's name under the ammo count
_GUN_MASKS = {
    "HAN 86": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAECAgMAANgbAAAAAAAAAQIDAwABDCCAAAAAAAABAgUDAAIEAIAAAAAAAAECBQKAAgRAwAAAAAAAAQIFAoACBEAAAAAAAAABAggCQAIEAAAAAAAAAAECCIJAAgQAAAAAAAAAAQIIggABCE8AAAAAAAABwgCCIACYMIAAAAAAAAECAIIgAAwggAAAAAAAAQIAQjACBEDAAAAAAAABAhBCEAIEQMAAAAAAAAECH8IEAgRAwAAAAAAAAQIQQgwCBADAAAAAAAABAiACDAIEAMAAAAAAAAECICIMAgQggAAAAAAAAQIgAAQB+B8AAAAAAAAAAAAAAABgDgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA==",
    "VEL 46": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAgI/iAAAgbAAAAAAAAACAiAIAAGCCAAAAAAAAAMAIAgAAYAIAAAAAAAAAwAgCAACgAwAAAAAAAABBCAIAACAAAAAAAAAAAEEIAgAAIAAAAAAAAAAAAQgCAAMhAAAAAAAAAAABCAIAAiE8AAAAAAAAACIMAgAAIcIAAAAAAAAAIggCAAQhggAAAAAAAAAiCAIACCADAAAAAAAAADIIAgAIIAMAAAAAAAAAEAgCAA/wAwAAAAAAAAAUCAIAADADAAAAAAAAABQIAgAAIAMAAAAAAAAAHAgCAAAgggAAAAAAAAAID+P4ACB8AAAAAAAAAAAAAAAAADgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA==",
    "SANG 9MM": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAATAwECDIAPgwGMAgAAACADAYIIQBDDAYwHAAAAAIKBwhAgIEMCiAcAAABAgoFCECAgQwKKAwAAAEAAgUIQACBCAooLAAAAAACBAhAAIAKCigsAAAAgBEEiEAAgQICJCwAAABAEQQIQACBAhIkDAAAADARBEhDgMMBEiQMAAAACCEESECAYQECIAwAAAAEIAQIQIABASIgTAAAAAIghChAgAEAIiIMAAAAAj+EKECAAQCiIowAAAECIIQYQIABAIIijAAAAAIAxBhAgIEAwiGMAAAAAkBECEAAQQDCIYwAAAB8QEQIPwAuAEIhDAAAADAAAAAMAAwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA==",
}
_GUN_T: dict = {}


def _gun_templates() -> dict:
    if not _GUN_T:
        import base64
        h, w = GUN_BOX[3] - GUN_BOX[1], GUN_BOX[2] - GUN_BOX[0]
        for n, b64 in _GUN_MASKS.items():
            _GUN_T[n] = np.unpackbits(np.frombuffer(base64.b64decode(b64), np.uint8))[:h * w].reshape(h, w).astype(bool)
    return _GUN_T


def gun_in_hand(bgr: np.ndarray) -> str | None:
    """The gun the watched player is holding, from its name under the ammo count: "HAN 86", "VEL 46", "SANG 9MM", or
    None when it can't be told (a bright background behind the letters, a knife or grenade in hand, no HUD)."""
    x0, y0, x1, y1 = GUN_BOX
    m = bgr[y0:y1, x0:x1].min(axis=2) > 185
    if not .02 < m.mean() < .3:                       # nothing written, or a white background (snow) swamping it
        return None
    best = []
    for n, t in _gun_templates().items():
        sc = -9.0
        for dx in range(-3, 4):
            for dy in range(-2, 3):
                tt = np.roll(np.roll(t, dx, 1), dy, 0)
                sc = max(sc, (tt & m).sum() / max(tt.sum(), 1) - .5 * (m & ~tt).sum() / max(m.sum(), 1))
        best.append((sc, n))
    best.sort(reverse=True)
    return best[0][1] if best[0][0] >= .75 and best[0][0] - best[1][0] >= .3 else None


def watched_rows(g: np.ndarray) -> list[str]:
    """The scoreboard rows lit up white: the watched player's (only one row is, while the overlay is up)."""
    out = []
    for s in SLOTS:
        y = ROWS[int(s[1]) - (1 if s[0] == "A" else 5)]
        x0 = 100 if s[0] == "A" else 1330
        if np.median(g[y - 12:y + 12, x0:x0 + 340]) > 200:
            out.append(s)
    return out


# ---------------------------------------------------------------- the minimap
# The CODCaster minimap shows the whole map, north-up, never rotating or zooming, so a spot on it is the same spot on
# that map in every game. Each player is an arrow in team colour with their scoreboard number beside it (1-4 Alpha,
# 5-8 Bravo), so the number alone says who it is. The numbers are found and read (same matcher as the scoreboard, with
# examples of the minimap's digits); the player's spot is a fixed step from their number, where the arrow sits.
MINI = (10, 680, 640, 1052)        # the minimap's area: x0, y0, x1, y1 (wide enough for the widest maps)
MINI_OFF = (-22, 8)                # from the centre of a player's number to the centre of their arrow


def mini_labels(bgr: np.ndarray, dg: "Digits") -> list[list[int]]:
    """[[number, x, y], ...]: each player number on the minimap and its player's spot, in minimap pixels."""
    import cv2
    x0, y0, x1, y1 = MINI
    sub = bgr[y0:y1, x0:x1]
    lo = sub.min(axis=2)
    g = cv2.cvtColor(sub, cv2.COLOR_BGR2GRAY)
    found: dict[int, tuple] = {}

    def take(glyph, cx, cy):
        c, conf = dg.classify("mini", glyph)
        if c in "12345678" and conf >= .2:
            k = int(c)
            if k not in found or conf > found[k][0]:
                found[k] = (conf, cx + MINI_OFF[0], cy + MINI_OFF[1])

    # ordinary numbers: bold white on a dark edge
    n, lab, st, _ = cv2.connectedComponentsWithStats((lo > 215).astype(np.uint8), connectivity=8)
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if not (10 <= h <= 17 and 3 <= w <= 13 and a >= 12 and a / (w * h) > .25):
            continue
        X0, Y0 = max(0, x - 3), max(0, y - 3)
        ring = g[Y0:y + h + 3, X0:x + w + 3]; inner = lab[Y0:y + h + 3, X0:x + w + 3] == i
        if ring[~inner].mean() >= 140:                 # a number always sits on a dark outline
            continue
        take(_norm((lab[y:y + h, x:x + w] == i).astype(np.float32)), x + w / 2, y + h / 2)
    # the watched player's number: dark, on a light grey box (which can touch light floor on the map, so the number is
    # found by itself: a dark mark of a number's size with light all round it)
    n, lab, st, _ = cv2.connectedComponentsWithStats((g < 70).astype(np.uint8), connectivity=8)
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if not (10 <= h <= 17 and 3 <= w <= 13 and a >= 12 and a / (w * h) > .25):
            continue
        X0, Y0 = max(0, x - 3), max(0, y - 3)
        ring = g[Y0:y + h + 3, X0:x + w + 3]; inner = lab[Y0:y + h + 3, X0:x + w + 3] == i
        if ring[~inner].mean() <= 170:
            continue
        take(_norm((lab[y:y + h, x:x + w] == i).astype(np.float32)), x + w / 2, y + h / 2)
    return [[k, int(round(v[1])), int(round(v[2]))] for k, v in sorted(found.items())]


def arrow_facing(c: np.ndarray) -> int | None:
    """Which way a single player arrow points, in degrees (0 = right/east, 90 = down/south, as on the minimap), or None
    when its shape isn't a clean arrow (covered by another icon, two arrows touching). The arrow is a paper-plane:
    a narrow tip and two wings with a notch between them. Two independent readings must agree within 30 degrees:
    the tip of the smallest triangle around it (its sharpest corner), and the way the shape leans inside its outline
    (the notch at the back leaves the outline's middle behind the shape's own)."""
    import cv2
    import math
    if len(c) < 8:
        return None
    _, tri = cv2.minEnclosingTriangle(c.astype(np.float32))
    tri = tri.reshape(3, 2)
    corners = []
    for k in range(3):
        p, q, r_ = tri[k], tri[(k + 1) % 3], tri[(k + 2) % 3]
        v1, v2 = q - p, r_ - p
        n = np.linalg.norm(v1) * np.linalg.norm(v2)
        if n == 0:
            return None
        corners.append(math.degrees(math.acos(float(np.clip(v1 @ v2 / n, -1, 1)))))
    srt = sorted(corners)
    if not (34 <= srt[0] <= 52 and srt[1] >= 52):               # not a clean arrow's triangle
        return None
    k = int(np.argmin(corners))
    tip, base = tri[k], (tri[(k + 1) % 3] + tri[(k + 2) % 3]) / 2
    a1 = math.atan2(tip[1] - base[1], tip[0] - base[0])
    fill = np.zeros((int(c[:, 0, 1].max()) + 3, int(c[:, 0, 0].max()) + 3), np.uint8)
    cv2.drawContours(fill, [c], -1, 1, -1)
    ys, xs = np.nonzero(fill)
    hm = cv2.moments(cv2.convexHull(c))
    if not hm["m00"] or not len(xs):
        return None
    a2 = math.atan2(ys.mean() - hm["m01"] / hm["m00"], xs.mean() - hm["m10"] / hm["m00"])
    d = abs((math.degrees(a1 - a2) + 180) % 360 - 180)
    if d > 30:
        return None
    a = math.degrees(math.atan2(math.sin(a1) + math.sin(a2), math.cos(a1) + math.cos(a2)))
    return int(round(a)) % 360


def mini_arrows(bgr: np.ndarray) -> list[list[int]]:
    """[[team (0 Alpha, 1 Bravo), x, y, how many, facing], ...]: the team-coloured player arrows on the minimap.
    Arrows that overlap merge into one bigger shape, so its size says how many players it holds. Filled round shapes
    (objective and carrier badges) aren't arrows. facing: which way a lone arrow points (arrow_facing), else None
    (readers before 2026.11.27 saved the first four only)."""
    import cv2
    x0, y0, x1, y1 = MINI
    h = cv2.cvtColor(bgr[y0:y1, x0:x1], cv2.COLOR_BGR2HSV).astype(np.int32)
    H, S, V = h[..., 0], h[..., 1], h[..., 2]
    out = []
    for team, m in enumerate(((H >= 82) & (H <= 104) & (S > 110) & (V > 140),
                              ((H <= 14) | (H >= 168)) & (S > 110) & (V > 140))):
        m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        n, lab, st, cen = cv2.connectedComponentsWithStats(m, connectivity=8)
        for i in range(1, n):
            x, y, w, hh, a = st[i]
            if 90 <= a <= 900 and 8 <= w <= 60 and 8 <= hh <= 60 and a / (w * hh) < .62:
                cnt = int(min(4, max(1, round(a / 165))))
                face = None
                if cnt == 1:
                    cs, _ = cv2.findContours((lab[y:y + hh, x:x + w] == i).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
                    if cs:
                        face = arrow_facing(max(cs, key=cv2.contourArea))
                out.append([team, int(cen[i][0]), int(cen[i][1]), cnt, face])
    return out


# ---------------------------------------------------------------- the final killcam
# After the last kill of an SnD round (and of every map), the game replays it under a "FINAL KILL" title, with the
# killer's name bottom left and the gun's name bottom right. That kill's feed line is often up for a fifth of a second,
# too quick to read at 4 frames a second, so the killcam is where its weapon comes from.
FK_TITLE = (420, 28, 760, 108)
FK_GUN = (1470, 895, 1780, 942)
FK_KILLER = (100, 912, 440, 965)


def final_kill(g: np.ndarray, cache: dict, now: float = 0.0, pool=None) -> list[str] | None:
    """[gun text, killer text] while the final killcam is on screen, else None. The title is checked by its look (big
    white letters on the dark bar), then read once; the two names are read again every second (the bar slides in, so
    an early reading can be cut off) and the readings are voted on afterwards."""
    x0, y0, x1, y1 = FK_TITLE
    t = g[y0:y1, x0:x1]
    if not (.08 < (t > 200).mean() < .35 and (t < 60).mean() > .55):
        cache.pop("names", None)            # the next killcam's names are read afresh
        return None
    small = t[::4, ::4].astype(np.int16)
    prev = cache.get("title")
    if prev is None or np.abs(small - prev[0]).mean() > 6:
        prev = (small, "KILL" in _tess(t).upper()); cache["title"] = prev       # "FINAL KILL", "ROUND WINNING KILL", ...
    if not prev[1]:
        cache.pop("names", None)
        return None
    x0, y0, x1, y1 = FK_GUN
    kx0, ky0, kx1, ky1 = FK_KILLER
    # both names' pixels decide whether to read again (two killcams in a row often share the gun but not the killer)
    gs = np.concatenate([g[y0:y1, x0:x1][::3, ::3].ravel(), g[ky0:ky1, kx0:kx1][::3, ::3].ravel()]).astype(np.int16)
    got = cache.get("names")
    if got is None or np.abs(gs - got[0]).mean() > 6 or now - got[2] >= 1.0:
        got = (gs, [_start(pool, _tess, g[y0:y1, x0:x1]), _start(pool, _tess, g[ky0:ky1, kx0:kx1])], now); cache["names"] = got
    return got[1]


def killcam_weapon(txt: str) -> str | None:
    """The final killcam's gun name, as the kill feed names it ("Han 86" -> "HAN 86"). Also knows the Krait P68, a
    rarely used pistol the feed's icons don't tell apart."""
    u = re.sub(r"[^A-Z0-9]", "", (txt or "").upper())
    for key, name in (("KRAIT", "KRAIT P68"), ("P68", "KRAIT P68"), ("HAN", "HAN 86"), ("VEL", "VEL 46"), ("SANG", "SANG 9MM"), ("9MM", "SANG 9MM"), ("KNIFE", "Knife"),
                      ("FRAG", "Frag"), ("SEMTEX", "Semtex")):
        if key in u:
            return name
    return None


# ---------------------------------------------------------------- Hardpoint: the hill's state
# Between the scores, Hardpoint shows the hill: filled in a team's colour while that team holds it, a dark disc with a
# white chevron while nobody does, and a dark disc with a split cyan/orange ring and "!" while it's contested.
HILL_BOX = (895, 74, 1000, 121)


def hill_state(bgr: np.ndarray) -> str | None:
    """"A" or "B" (that team holds the hill), "C" (contested), "N" (neutral: nobody on it), or None (no hill icon, or
    it can't be told). Only means anything in Hardpoint (SnD's site icons sit in the same place)."""
    x0, y0, x1, y1 = HILL_BOX
    sub = bgr[y0:y1, x0:x1]
    cy, orr = _team_colour(sub)
    c, o = int(cy.sum()), int(orr.sum())
    white = int((sub.min(axis=2) > 200).sum())
    if c >= 400 and o < 60:
        return "A"
    if o >= 400 and c < 60:
        return "B"
    if 60 <= c <= 320 and 60 <= o <= 320:
        return "C"
    if c < 30 and o < 30 and white >= 150:
        return "N"
    return None


# Hijack: "SPIKE RESET" and a countdown show under the track, in the colour of the team that last had the Spike, while
# that push lasts (carried or lying on the ground); at zero the Spike goes back to its spot. The countdown's whole
# seconds are its big digits: two of them down to 10 seconds, then one. The moment it drops to one digit says when it
# will run out (10 seconds later), which is all that's needed to tell a reset (it ran out) from a push that ended
# another way (a plant, a pick-up by the other team).
RESET_TITLE = (905, 238, 1015, 258)
RESET_NUM = (900, 258, 1020, 292)


def spike_reset(bgr: np.ndarray) -> tuple[str, int] | None:
    """While the Spike reset countdown shows: (its team, "A" cyan or "B" orange; how many big digits its seconds have:
    2 for 10 seconds or more left, 1 for under 10, 0 when they can't be made out); None when it doesn't show."""
    import cv2

    def colours(b):
        # Alpha's countdown is a pale cyan (less saturated than the team colour elsewhere); Bravo's is the usual orange
        h = cv2.cvtColor(b, cv2.COLOR_BGR2HSV).astype(np.int32)
        H, S, V = h[..., 0], h[..., 1], h[..., 2]
        return (H >= 84) & (H <= 100) & (S >= 50) & (V >= 190), _team_colour(b)[1]
    x0, y0, x1, y1 = RESET_TITLE
    cy, orr = colours(bgr[y0:y1, x0:x1])
    if max(cy.sum(), orr.sum()) < 300:
        return None
    team = "A" if cy.sum() > orr.sum() else "B"
    x0, y0, x1, y1 = RESET_NUM
    cn, on = colours(bgr[y0:y1, x0:x1])
    n, lab, st, _ = cv2.connectedComponentsWithStats((cn if team == "A" else on).astype(np.uint8))
    big = [i for i in range(1, n) if st[i][3] >= 18 and st[i][4] >= 40]
    return team, (len(big) if len(big) <= 2 else 0)


# ---------------------------------------------------------------- Hijack's Spike track, and the carrier badge
# Under the score in Hijack: a track from Alpha's Comm Station (left, cyan) to Bravo's (right, orange). The Spike icon
# sits along it to show how close it is to each station. While a team moves it, the track behind it turns that team's
# colour. A planted Spike sits inside the station it was planted in (Bravo plants in Alpha's station, on the left).
TRACK_Y, TRACK_X0, TRACK_X1 = 209, 819, 1100


def _team_colour(bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    import cv2
    h = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.int32)
    H, S, V = h[..., 0], h[..., 1], h[..., 2]
    return ((H >= 82) & (H <= 104) & (S > 110) & (V > 140)), (((H <= 16) | (H >= 168)) & (S > 110) & (V > 140))


def hj_widget(bgr: np.ndarray) -> list:
    """[Spike x on the track or -1, who's moving it ("A", "B", "F" for nobody, "" if not seen),
    planted in a station ("A" left / "B" right / "")]."""
    band = bgr[TRACK_Y - 18:TRACK_Y + 20, 790:1130]
    white = band.min(axis=2) > 225
    white[16:22, :] = False                                   # the track line itself
    cols = white.sum(axis=0)
    x = -1
    xs = np.flatnonzero(cols >= 5)
    if len(xs):
        runs = []
        for c in xs:
            if runs and c - runs[-1][1] <= 3:
                runs[-1][1] = c
            else:
                runs.append([c, c])
        runs = [r for r in runs if 5 <= r[1] - r[0] <= 24]  # the Spike icon's width
        if runs:
            r = max(runs, key=lambda r: cols[r[0]:r[1] + 1].sum())
            x = int((r[0] + r[1]) / 2 + 790)
    st = ""
    if x >= 0:
        line = bgr[TRACK_Y - 2:TRACK_Y + 3, TRACK_X0:TRACK_X1]
        cy, org = _team_colour(line)
        keep = np.ones(line.shape[1], bool); keep[max(0, x - TRACK_X0 - 26):max(0, x - TRACK_X0 + 26)] = False
        c, o = cy[:, keep].any(axis=0).mean(), org[:, keep].any(axis=0).mean()
        st = "A" if c > .15 and c > o else "B" if o > .15 else "F"
    plant = ""
    for side, (x0, x1) in (("A", (764, 802)), ("B", (1124, 1162))):
        if (bgr[TRACK_Y - 18:TRACK_Y + 18, x0:x1].min(axis=2) > 225).sum() >= 45:
            plant = side
    return [x, st, plant]


def carrier_badge(bgr: np.ndarray, rows=None) -> str:
    """The player with the objective (Hijack's Spike, SnD's bomb): a team-coloured badge where the death skull goes.
    rows: the rows somebody is in, once that's known (in a 3v3 the game shows through the empty ones, and a bright wall
    there could outshine the real badge)."""
    best, who = .12, ""
    for sl in rows or SLOTS:
        x0 = 45 if sl[0] == "A" else 1270
        y = ROWS[int(sl[1]) - (1 if sl[0] == "A" else 5)]
        cy, org = _team_colour(bgr[y - 14:y + 14, x0:x0 + 32])
        f = cy.mean() if sl[0] == "A" else org.mean()
        if f > best:
            best, who = f, sl
    return who


def _png64(img: np.ndarray) -> str:
    import base64
    import cv2
    ok, png = cv2.imencode(".png", img)
    return base64.b64encode(png.tobytes()).decode() if ok else ""


def live_board(bgr: np.ndarray, cache: dict, t: float) -> dict | None:
    """The full-screen scoreboard, when it's up during play (the caster shows it, or it's the end screen). The small
    scoreboard isn't on screen then, so each player's K/D and the mode's stat (hill time, plants, data) are read from
    the big one instead: {slot: [K/D, stat]}. Tesseract is slow, so it's read at most every 2 seconds."""
    from cbl import ocr
    a, b = ocr._find_line(bgr, "cyan"), ocr._find_line(bgr, "orange")
    if not a or not b or b[0] - a[0] < 150:
        return None
    if t - cache.get("t", -99) < 2:
        return cache.get("last")
    x0, x1 = min(a[1], b[1]), max(a[2], b[2])
    sc = (x1 - x0) / (ocr._L1 - ocr._L0)
    if sc < .8:
        return None

    def X(x):
        return int(x0 + (x - ocr._L0) / (ocr._L1 - ocr._L0) * (x1 - x0))
    # mid-game boards say "Current Streak"; the end-of-map board says "Highest Streak" and is the one the results are
    # checked against, so it isn't read here
    ya = a[0]
    lbl = ocr._text(ocr._prep(bgr[max(int(ya - 45 * sc), 0):int(ya - 5 * sc), X(990):X(1095)], 2 / sc), "--psm 6").upper()
    if "CURR" not in lbl:
        cache["t"], cache["last"] = t, None
        return None
    out = {}
    for yl, team in ((a[0], "A"), (b[0], "B")):
        for k in range(4):
            yc = yl + (ocr._ROW0 + k * ocr._PITCH) * sc
            y0, y1 = max(int(yc - ocr._HALF * sc), 0), int(yc + ocr._HALF * sc)
            strip = bgr[y0:y1, X(700):X(1820)]
            if strip.size == 0 or (strip.mean(axis=2) > 170).sum() < 40:
                break
            kd, _ = ocr._cell(bgr[y0:y1, X(ocr._XC[0] - 52):X(ocr._XC[0] + 52)], "kd", 2 / sc)
            cell = bgr[y0:y1, X(ocr._XC[5] - 52):X(ocr._XC[5] + 52)]
            c4 = None
            for kind in ([cache["kind"]] if "kind" in cache else ["time", "int"]):   # hill time is m:ss; plants and data are numbers
                c4, _ = ocr._cell(cell, kind, 2 / sc)
                if c4:
                    cache["kind"] = kind
                    break
            out[f"{team}{k + 1 if team == 'A' else k + 5}"] = [kd or "", c4 or ""]
    cache["t"], cache["last"] = t, out or None
    return out or None


# ---------------------------------------------------------------- pass 1: read every sampled frame
def _played(cap, step: int, half: int, halves):
    """The video's frames as they're needed, [(number, picture, seconds)]: every step-th one, and the one halfway to the next (half)
    while halves() says so. seconds is the video's own time for that frame. They're decoded ahead on a thread of their own, a few at a time, so the video plays on while
    the frames before are being read."""
    import cv2
    q: queue.Queue = queue.Queue(maxsize=10)
    stop = threading.Event()

    def play():
        idx = 0
        try:
            while not stop.is_set():
                want = idx % step == 0 or (half and idx % step == half and halves())
                ok, bgr = cap.read() if want else (cap.grab(), None)
                if not ok:
                    break
                if want:
                    own = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
                    if bgr.shape[1] != W or bgr.shape[0] != H:
                        bgr = cv2.resize(bgr, (W, H), interpolation=cv2.INTER_AREA)
                    while not stop.is_set():
                        try:
                            q.put((idx, bgr, own), timeout=.5); break
                        except queue.Full:
                            pass
                idx += 1
            q.put(None)
        except Exception as e:                                      # told where the frames are used, not lost with the thread
            q.put(e)
    t = threading.Thread(target=play, daemon=True)
    t.start()
    try:
        while (got := q.get()) is not None:
            if isinstance(got, Exception):
                raise got
            yield got
    finally:
        stop.set()
        while t.is_alive():                                         # make room, so it sees the stop
            try:
                q.get_nowait()
            except queue.Empty:
                t.join(.05)


def read_frames(path: str, fps: int = FPS, progress=None) -> tuple[list[dict], list[np.ndarray], float, str]:
    """Read the overlay from `fps` frames a second. Returns (frames, last frames in colour, video fps). The last few
    colour frames are kept so the end-of-map scoreboard can be read from them."""
    with ThreadPoolExecutor(min(6, max(2, (os.cpu_count() or 2) - 1))) as pool:
        frames, tail, vfps, bg = _read_frames(path, fps, progress, pool)
        return _settle(frames), tail, vfps, bg


def _read_frames(path: str, fps: int, progress, pool) -> tuple[list[dict], list[np.ndarray], float, str]:
    import cv2
    from cbl import ocr
    if not ocr.available():
        raise RuntimeError("Tesseract isn't installed on this computer (see cbl/ocr.py for where it's looked for).")
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError(f"Couldn't open the video: {path}")
    vfps = cap.get(cv2.CAP_PROP_FPS) or 60
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    step = max(1, round(vfps / fps))
    dg = Digits()
    frames, tail = [], []
    rare: dict[str, tuple] = {}
    feed_cache: dict = {}
    fk_cache: dict = {}
    board_cache: dict = {}
    mini_bg: list = []
    half = step // 2 if step >= 2 else 0
    feed_mid = None                              # the kill feed read halfway between two frames (see below)
    mode_seen = {"SND": 0, "OTHER": 0}           # the banner's mode, as the video goes: the halfway reads are for SnD
    rows_seen: dict[str, int] = {}               # how often each player's row has been read: the size of the lobby
    sure = False                                 # ... settled once it's been seen enough: then no banner is waited for
    # the kill feed is also read halfway between frames, so a line that's up for well under a second (the last kill of an
    # SnD round, a quick trade) is seen often enough to be trusted (only SnD needs it: Hardpoint and Hijack lines stay up
    # long enough, and it costs them ~20% more time)
    halves = lambda: not (mode_seen["OTHER"] >= 8 and mode_seen["OTHER"] > 3 * mode_seen["SND"])  # noqa: E731
    start = None                                 # the first frame's own time (some recordings don't start at 0)
    for idx, bgr, own in _played(cap, step, half, halves):
        # a frame's time is its number over the frame rate, as recorders keep a steady one. One that doesn't (some phones
        # and screen recorders drop or stretch frames) would slide out of step, so then the video's own clock counts
        start = own if start is None else start
        t = idx / vfps
        slid = own > 0 and abs(own - start - t) > .15
        if slid:
            t = own - start
        if idx % step:
            if halves():                         # (one decoded ahead, before the mode was known, isn't needed any more)
                feed_mid = [round(t, 2), feed_lines(bgr, feed_cache, pool)]
            continue
        g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        r = {"t": round(t, 2)}
        if slid:
            r["f"] = idx                         # which frame this was, for the closer looks later
        for k, (x0, y0, x1, y1) in REG.items():
            if k.endswith(".nm"):
                continue
            crop = g[y0:y1, x0:x1]
            if k in ("clk", "banner"):          # Tesseract, only when the pixels change
                small = crop[::3, ::3].astype(np.int16); prev = rare.get(k)
                if prev is None or np.abs(small - prev[0]).mean() > (4 if k == "banner" else 3):
                    prev = (small, _start(pool, _tess_banner, bgr[y0:y1, x0:x1]) if k == "banner"
                            else _start(pool, _tess, crop, "--psm 7 -c tessedit_char_whitelist=0123456789:.")); rare[k] = prev
                r[k] = prev[1]
            else:
                txt, conf = dg.read("big" if k in ("sa", "sb") else "tbl", crop)
                r[k], r[k + "~"] = txt, round(float(conf), 2)
        if not sure:
            b_ = (_settle(r.get("banner")) or "").upper()
            if "DESTROY" in b_:
                mode_seen["SND"] += 1
            elif "HARDPOINT" in b_ or "HIJACK" in b_:
                mode_seen["OTHER"] += 1
            lo_, hi_ = sorted(mode_seen.values())
            sure = hi_ >= 60 and hi_ > 6 * lo_
        seen_now = _read_kds(r)
        for s in seen_now:
            rows_seen[s] = rows_seen.get(s, 0) + 1
        live = len(seen_now) >= _need(rows_seen)
        fk = None if live else final_kill(g, fk_cache, t, pool)
        if fk:
            r["fk"] = fk
        fb = None if live or fk else live_board(bgr, board_cache, t)
        if fb:                                  # the full-screen scoreboard covers the game: nothing else on screen to read
            r["fb"] = fb
            r["feed"], r["hj"], r["cb"], r["mm"], r["ar"] = [], None, None, [], []
            r["dead"] = {s: False for s in SLOTS}
            frames.append(r)
            tail = (tail + [bgr])[-8 * fps:]
            if progress and len(frames) % (fps * 15) == 0:
                progress(idx, total)
            continue
        r["feed"] = feed_lines(bgr, feed_cache, pool)
        if feed_mid is not None:
            r["feed_mid"] = feed_mid
            feed_mid = None
        hs = hill_state(bgr)
        if hs:
            r["hill"] = hs
        sr = spike_reset(bgr)
        if sr is not None:
            r["sr"], r["srt"] = sr[1], sr[0]
        r["hj"] = hj_widget(bgr)
        most = max(rows_seen.values(), default=0)
        r["cb"] = carrier_badge(bgr, [s for s in SLOTS if rows_seen.get(s, 0) >= .2 * most] if most >= 5 * fps else None)
        if "mini" in dg.fonts:
            r["mm"] = mini_labels(bgr, dg)
            r["ar"] = mini_arrows(bgr)
            if live and len(frames) % (fps * 3) == 0:  # a minimap picture every 3 s while play is on screen; their median is the map without players
                x0, y0, x1, y1 = MINI
                mini_bg.append(bgr[y0:y1, x0:x1].copy())
                if len(mini_bg) > 80:
                    mini_bg = mini_bg[::2]
        r["dead"] = {s: _skull(bgr, 45 if s[0] == "A" else 1270, ROWS[int(s[1]) - (1 if s[0] == "A" else 5)]) for s in SLOTS}
        if live:                                # whose view it is, and what they're holding
            r["pov"] = watched_rows(g)
            gb = g[GUN_BOX[1]:GUN_BOX[3], GUN_BOX[0]:GUN_BOX[2]][::2, ::2].astype(np.int16); prev = rare.get("gun")
            if prev is None or np.abs(gb - prev[0]).mean() > 2:
                prev = (gb, gun_in_hand(bgr)); rare["gun"] = prev
            r["gun"] = prev[1]
        if len(frames) % (fps * 10) == 0:      # names: every 10 seconds; the most common reading wins
            r["names"] = {s: _start(pool, _tess_name, g[y0:y1, x0:x1]) for s in SLOTS
                          for (x0, y0, x1, y1) in [REG[s + ".nm"]] if _kd(r.get(s + ".kd"))}
        frames.append(r)
        tail = (tail + [bgr])[-8 * fps:]        # the last 8 seconds, in colour
        if progress and len(frames) % (fps * 15) == 0:
            progress(idx, total)
    cap.release()
    bg = _png64(clean_minimap(mini_bg)) if mini_bg else ""
    return frames, tail, vfps, bg


PICTURE = 3              # how the minimap picture is made (saved with it): 3 = clean_minimap now, 2 = its first version, 1 or none = a plain median


def icon_mask(sub: np.ndarray) -> np.ndarray:
    """Where one minimap picture has a player drawn over the map: their arrow (team-coloured, never filled round, so the
    Hijack stations and objective badges are left alone) and the number beside it (white on a dark edge, or dark on the
    light box of the player being watched; only next to an arrow, so the bomb sites' letters stay), with a margin.
    1 = drawn over."""
    import cv2
    hsv = cv2.cvtColor(sub, cv2.COLOR_BGR2HSV).astype(np.int32)
    H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    out = np.zeros(sub.shape[:2], np.uint8)
    cents = []
    for m in (((H >= 82) & (H <= 104) & (S > 110) & (V > 140)), (((H <= 14) | (H >= 168)) & (S > 110) & (V > 140))):
        m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        n, lab, st, cen = cv2.connectedComponentsWithStats(m, connectivity=8)
        for i in range(1, n):
            x, y, w, hh, a = st[i]
            if abs(w - hh) <= 5 and w >= 22:                    # round, about a station's size: a station or badge ring
                continue
            if 20 <= a <= 900 and w <= 60 and hh <= 60 and a / (w * hh) < .62:
                out[lab == i] = 1; cents.append(cen[i])
    for cx, cy in cents:                                      # the arrow's number and soft edges: a box around it
        x0, y0 = max(0, int(cx) - 26), max(0, int(cy) - 26)
        out[y0:int(cy) + 27, x0:int(cx) + 27] = 1
    if cents:
        lo = sub.min(axis=2)
        g = cv2.cvtColor(sub, cv2.COLOR_BGR2GRAY)
        for m in ((lo > 215), (g < 70)):
            n, lab, st, cen = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
            for i in range(1, n):
                x, y, w, hh, a = st[i]
                if 8 <= hh <= 18 and 3 <= w <= 14 and a >= 10 and min(abs(cen[i][0] - c[0]) + abs(cen[i][1] - c[1]) for c in cents) <= 45:
                    out[max(0, y - 5):y + hh + 5, max(0, x - 5):x + w + 5] = 1
    return cv2.dilate(out, np.ones((7, 7), np.uint8))


def clean_minimap(shots: list[np.ndarray]) -> np.ndarray:
    """The map with nothing drawn on it, from minimap pictures taken through the game: in each picture the players are
    masked out (icon_mask: their arrows and numbers, with a box round each arrow so its number and soft edges go too),
    then each pixel takes the median of what's left. A player who stands in one place for part of the game (everyone
    frozen in their spawn for the countdown before each SnD round, a player AFK) is masked in every picture they're in,
    so the floor under them shows instead of a faint arrow. What the game always shows stays: walls, the SnD bomb
    sites, the Hijack stations (whose look changes through the game, which the median rides out)."""
    if not shots:
        return np.zeros((MINI[3] - MINI[1], MINI[2] - MINI[0], 3), np.uint8)
    stk = np.stack(shots)                                         # (n, h, w, 3) uint8
    masks = np.stack([icon_mask(x) for x in shots]).astype(bool)  # (n, h, w)
    out = np.median(stk, axis=0).astype(np.uint8)                 # where every picture is masked, the plain median
    h = stk.shape[1]
    import warnings
    for y0 in range(0, h, 48):                                    # a band of rows at a time, to keep memory small
        band = stk[:, y0:y0 + 48].astype(np.float32)
        band[masks[:, y0:y0 + 48]] = np.nan
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            med = np.nanmedian(band, axis=0)
        ok = ~np.isnan(med).any(axis=2)
        sl = out[y0:y0 + 48]
        sl[ok] = med[ok].astype(np.uint8)
    return out


def minimap_picture(path: str, fps: int = FPS, progress=None) -> str:
    """Only the minimap picture, from a video already read (scripts/vod_read.py --picture): a picture every 3 seconds
    while the live scoreboard is up, made the same way as when reading. Much quicker than reading the whole video."""
    import cv2
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError(f"Couldn't open the video: {path}")
    vfps = cap.get(cv2.CAP_PROP_FPS) or 60
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    step = max(1, round(vfps * 3))
    dg = Digits()
    rows_seen: dict[str, int] = {}
    shots, idx = [], 0
    while True:
        if idx % step:
            if not cap.grab():
                break
            idx += 1
            continue
        ok, bgr = cap.read()
        if not ok:
            break
        if bgr.shape[1] != W or bgr.shape[0] != H:
            bgr = cv2.resize(bgr, (W, H), interpolation=cv2.INTER_AREA)
        g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        n_ok = 0
        for s in SLOTS:
            x0, y0, x1, y1 = REG[s + ".kd"]
            txt, conf = dg.read("tbl", g[y0:y1, x0:x1])
            if _kd(txt) and conf >= CONF:
                n_ok += 1; rows_seen[s] = rows_seen.get(s, 0) + 1
        if n_ok >= _need(rows_seen):                                            # the live overlay is up: play is on screen
            x0, y0, x1, y1 = MINI
            shots.append(bgr[y0:y1, x0:x1].copy())
        if progress and total:
            progress(idx, total)
        idx += 1
    cap.release()
    return _png64(clean_minimap(shots)) if shots else ""


# ---------------------------------------------------------------- pass 2: turn readings into events
def _kd(s):
    m = re.fullmatch(r"(\d{1,3})/(\d{1,3})", s or "")
    return (int(m[1]), int(m[2])) if m else None


def _num(s):
    if re.fullmatch(r"\d{1,2}:[0-5]\d", s or ""):
        a, b = s.split(":"); return int(a) * 60 + int(b)
    return int(s) if re.fullmatch(r"\d{1,3}", s or "") else None


def _never_down(seq: list[tuple], le=None) -> list[tuple]:
    """The longest run of (time, value) readings that never goes down."""
    if le is None:                                  # plain numbers: the quick way
        import bisect
        tails, idx, prev = [], [], [-1] * len(seq)
        for i, (_, v) in enumerate(seq):
            j = bisect.bisect_right(tails, v)
            if j == len(tails):
                tails.append(v); idx.append(i)
            else:
                tails[j] = v; idx[j] = i
            prev[i] = idx[j - 1] if j else -1
        out, i = [], idx[-1] if idx else -1
        while i >= 0:
            out.append(seq[i]); i = prev[i]
        return out[::-1]
    n = len(seq)
    if not n:
        return []
    best, prev = [1] * n, [-1] * n
    for i in range(n):
        for j in range(max(0, i - 400), i):
            if le(seq[j][1], seq[i][1]) and best[j] + 1 > best[i]:
                best[i], prev[i] = best[j] + 1, j
    i = max(range(n), key=lambda k: (best[k], k))
    out = []
    while i >= 0:
        out.append(seq[i]); i = prev[i]
    return out[::-1]


def _steps(clean: list[tuple]) -> list[tuple]:
    return [(t1, v0, v1) for (t0, v0), (t1, v1) in zip(clean, clean[1:]) if v1 != v0]


def build(frames: list[dict], board: dict | None = None) -> dict:
    for r in frames:                    # the full-screen scoreboard during play counts as the small one, with sure readings
        for s, (kd, c4) in (r.get("fb") or {}).items():
            if _kd(kd):
                r[s + ".kd"], r[s + ".kd~"] = kd, 1.0
            if _num(c4) is not None:
                r[s + ".c4"], r[s + ".c4~"] = c4, 1.0
    rows_seen: dict[str, int] = {}
    for r in frames:
        for s in _read_kds(r):
            rows_seen[s] = rows_seen.get(s, 0) + 1
    need = _need(rows_seen)
    up = [r for r in frames if len(_read_kds(r)) >= need]
    slots = [s for s in SLOTS if sum(1 for r in up if _kd(r.get(s + ".kd"))) >= max(3, len(up) * .2)]

    # mode: the banner's resting text names it
    words = " ".join(r.get("banner", "") for r in frames).upper()
    mode = max(("HP", "SND", "HJ"), key=lambda m: words.count({"HP": "HARDPOINT", "SND": "DESTROY", "HJ": "HIJACK"}[m]))
    if board and board.get("mode") in COL4:
        mode = board["mode"]

    # names: the end scoreboard's when it was read, otherwise the most common live reading
    names = {}
    for s in slots:
        c = Counter(n for r in frames for k, n in (r.get("names") or {}).items() if k == s and n)
        names[s] = c.most_common(1)[0][0] if c else s
    if board and board.get("ok"):
        for row in board.get("rows", []):
            s = f"A{row['slot']}" if row["team"] == "alpha" else f"B{row['slot'] + 4}"
            if s in names and row.get("name"):
                names[s] = row["name"]

    # per player: K/D and the fourth column, cleaned
    kd_line, c4_line, kills, deaths = {}, {}, [], []
    for s in slots:
        seq = [(r["t"], _kd(r[s + ".kd"])) for r in up if _kd(r.get(s + ".kd")) and r.get(s + ".kd~", 0) >= CONF]
        clean = _never_down(seq, lambda a, b: a[0] <= b[0] and a[1] <= b[1])
        kd_line[s] = clean
        for t, (k0, d0), (k1, d1) in _steps(clean):
            kills += [{"t": t, "by": s}] * (k1 - k0)
            deaths += [{"t": t, "who": s, "up": t} for _ in range(d1 - d0)]            # up: when the scoreboard's count went up
        sq = [(r["t"], _num(r[s + ".c4"])) for r in up if _num(r.get(s + ".c4")) is not None and r.get(s + ".c4~", 0) >= CONF]
        c4_line[s] = _never_down(sq)

    # a death's exact moment: when the skull appears beside the row (the K/D can update a few seconds later)
    for d in deaths:
        s = d["who"]
        on = [r["t"] for a, r in zip(frames, frames[1:]) if r["dead"].get(s) and not a["dead"].get(s) and d["t"] - 4 <= r["t"] <= d["t"] + .5]
        if on:
            d["t"] = max(on)

    # who killed whom. First the kill feed: each new line names a killer and a victim (by colour and name length, with a
    # rough reading to split names of the same length), and is matched to that killer's kill and that victim's death on
    # the scoreboard. Then, for anything the feed didn't cover (it's hidden during killcams), a death and an enemy's
    # kill that land close together are paired, closest first.
    kills.sort(key=lambda k: k["t"]); deaths.sort(key=lambda d: d["t"])
    used_d, used_k, pair, how = set(), set(), {}, {}
    feed_all = _feed_events(frames)
    feed = [fe for fe in feed_all if not fe["team_kill"]]
    team_feed = [fe for fe in feed_all if fe["team_kill"] and not fe["copy"]]
    info = {}                               # death index -> the feed line it was matched to (what killed, headshot, ...)

    def fits(team, width, texts):
        """The players a feed name could be: the best fit plus anyone close behind it. Two names of the same length on
        one team (Goat and Nomo, say) can't be told apart by width, and the rough reading may not settle it either;
        then the scoreboard does, since only the real killer's kill count goes up."""
        f = sorted(((_name_fit(names[x], width, texts), x) for x in slots if x[0] == team), reverse=True)
        if not f:
            return [], False
        if f[0][0] < 1.0:                      # this name couldn't be read (a non-Latin gamertag, gameplay behind it):
            return [(0.0, x) for _, x in f], False   # anyone on that team, and the scoreboard says who it was
        return [(sc, x) for sc, x in f if sc >= f[0][0] - .35], True
    # the clearest lines first (seen longest), so a doubtful one can't take a kill a clear one needs
    for fe in sorted(feed, key=lambda e: (e["copy"], -e["seen"])):
        best = None
        kf, kok = fits(fe["kc"], fe["kw"], fe["k"])
        vf, vok = fits(fe["vc"], fe["vw"], fe["v"])
        if not (kok or vok):                    # at least one name on the line has to be read
            continue
        for ks, K in kf:
            for vs, Vt in vf:
                dd = min(((abs(d["t"] - fe["t"]), i) for i, d in enumerate(deaths) if i not in used_d and d["who"] == Vt
                          and -5.5 <= d["t"] - fe["t"] <= 6), default=None)
                dk = min(((abs(k["t"] - fe["t"]), i) for i, k in enumerate(kills) if i not in used_k and k["by"] == K
                          and -5.5 <= k["t"] - fe["t"] <= 8), default=None)
                if dd and dk and min(deaths[dd[1]]["t"], kills[dk[1]]["t"]) - fe["t"] < -3 \
                        and (abs(deaths[dd[1]]["t"] - kills[dk[1]]["t"]) > .5 or not (kok and vok)):
                    dd = None    # a line first seen over 3 s late (a banner or medal covered the feed) counts only
                                 # when both its names were read and its kill and death updated on the scoreboard together
                if dd and dk:                            # both ends found on the scoreboard
                    sc = .2 * (ks + vs) - (dd[0] + dk[0])   # among look-alike names, timing decides
                    if not vok:
                        # the victim's name couldn't be read (a line caught mid-slide): one kill's kill and death
                        # land on the scoreboard together, so the death that updated with this killer's kill is the one
                        sc -= 2 * abs(deaths[dd[1]]["t"] - kills[dk[1]]["t"])
                    if best is None or sc > best[0]:
                        best = (sc, dk[1], dd[1])
        if best:
            _, ki, di = best
            used_k.add(ki); used_d.add(di); pair[di] = ki; how[di] = "feed"; info[di] = fe
    # team kills: a teammate's line (both names one colour) matches the victim's death; no kill count went up for it
    tk = {}
    for fe in sorted(team_feed, key=lambda e: -e["seen"]):
        vf, vok = fits(fe["vc"], fe["vw"], fe["v"])
        kf, kok = fits(fe["kc"], fe["kw"], fe["k"])
        best = None
        for vs, Vt in vf:
            dd = min(((abs(d["t"] - fe["t"]), i) for i, d in enumerate(deaths) if i not in used_d and d["who"] == Vt
                      and -3 <= d["t"] - fe["t"] <= 6), default=None)
            if dd and (best is None or vs - dd[0] > best[0]):
                best = (vs - dd[0], dd[1])
        if best and (vok or len(vf) == 1):
            di = best[1]
            vt0 = deaths[di]
            if any(ki not in used_k and k["by"][0] != vt0["who"][0] and -3 <= k["t"] - vt0["t"] <= 8 for ki, k in enumerate(kills)):
                continue          # an enemy's kill count went up right then: a normal kill with its colours misread, not a team kill
            K = kf[0][1] if kok and len(kf) == 1 else None      # the teammate who did it, when the name says who
            if K == deaths[di]["who"]:
                K = None
            used_d.add(di); tk[di] = K; how[di] = "feed"; info[di] = fe
    # third_look's lines, known by the names' own pictures: they settle kills the feed's letters couldn't
    named = [ln for r in frames for ln in r.get("feed_names") or [] if ln[3] >= 3 and ln[4] >= .55]
    for t, K, V, _, _, what in sorted(named, key=lambda ln: -ln[4]):
        dd = min(((abs(d["t"] - t), i) for i, d in enumerate(deaths) if i not in used_d and d["who"] == V and -5 <= d["t"] - t <= 3), default=None)
        dk = min(((abs(k["t"] - t), i) for i, k in enumerate(kills) if i not in used_k and k["by"] == K and -5 <= k["t"] - t <= 5), default=None)
        if dd and dk:
            used_d.add(dd[1]); used_k.add(dk[1]); pair[dd[1]] = dk[1]; how[dd[1]] = "feed"
            info[dd[1]] = {"what": what, "headshot": False, "wallbang": False}
    # a kill and a death with no other of either left within 10 s belong together, whatever the feed showed: the
    # scoreboard alone is proof. More than one of either, and the closest in time go together, which is a judgement
    open_d = [di for di in range(len(deaths)) if di not in used_d]; open_k = [ki for ki in range(len(kills)) if ki not in used_k]

    def _only(di, ki):
        t0, t1 = sorted((deaths[di]["t"], kills[ki]["t"]))
        return (all(o == ki or not t0 - 10 <= kills[o]["t"] <= t1 + 10 or kills[o]["by"][0] == deaths[di]["who"][0] for o in open_k)
                and all(o == di or not t0 - 10 <= deaths[o]["t"] <= t1 + 10 or deaths[o]["who"][0] == kills[ki]["by"][0] for o in open_d))
    cand = sorted((abs(k["t"] - d["t"]), di, ki) for di, d in enumerate(deaths) for ki, k in enumerate(kills)
                  if di not in used_d and ki not in used_k and k["by"][0] != d["who"][0] and -4.5 <= k["t"] - d["t"] <= 4.5)
    for _, di, ki in cand:
        if di not in used_d and ki not in used_k:
            used_d.add(di); used_k.add(ki); pair[di] = ki; how[di] = "scoreboard" if _only(di, ki) else "timing"
    # last: a kill and a death still left over, a bit further apart (a round-end screen or killcam can delay one of
    # the two updates by several seconds)
    cand = sorted((abs(k["t"] - d["t"]), di, ki) for di, d in enumerate(deaths) for ki, k in enumerate(kills)
                  if di not in used_d and ki not in used_k and k["by"][0] != d["who"][0] and abs(k["t"] - d["t"]) <= 10)
    for _, di, ki in cand:
        if di not in used_d and ki not in used_k:
            used_d.add(di); used_k.add(ki); pair[di] = ki; how[di] = "scoreboard" if _only(di, ki) else "timing"
    # the scoreboard adds a kill to one player and a death to the other at the same moment. Two kills whose counts went up
    # seconds apart, and that fit exactly with their killers the other way round, were the other way round: two names of one
    # length, or a feed line too broken to read. (Everyone's totals come out right either way, so no total can show it)
    apart = lambda di, ki: abs(deaths[di]["up"] - kills[ki]["t"])  # noqa: E731
    off = [di for di, ki in pair.items() if apart(di, ki) > 1.0]
    for a in off:
        for b in off:
            if a < b and deaths[a]["who"][0] == deaths[b]["who"][0] and apart(a, pair[a]) > 1.0 and apart(b, pair[b]) > 1.0 \
                    and apart(a, pair[b]) <= .5 and apart(b, pair[a]) <= .5:
                if kills[pair[a]]["by"] != kills[pair[b]]["by"]:
                    how[a] = how[b] = "scoreboard"
                pair[a], pair[b] = pair[b], pair[a]
    events = [{"t": d["t"], "killer": kills[pair[di]]["by"] if di in pair else tk.get(di), "victim": d["who"], "by": how.get(di),
               "_n": (info.get(di) or {}).get("n"), "_seen": (info.get(di) or {}).get("seen")} for di, d in enumerate(deaths)]
    for di, e in enumerate(events):
        if di in tk:
            e["team_kill"] = True
        fe = info.get(di)
        if fe:
            if fe["what"]:
                e["weapon"] = "Grenade" if fe["what"] in ("Frag", "Semtex") else fe["what"]
                if fe["what"] in ("Frag", "Semtex"):
                    e["grenade"] = fe["what"]
            if fe["headshot"]:
                e["headshot"] = True
            if fe["wallbang"]:
                e["wallbang"] = True
    # a kill still without a weapon: a feed line left unused right then whose two names have the right colours and
    # lengths says what it was (two lines for one moment can each fit both kills; the matching above takes one each)
    # (second_look's closer readings only ever add to these: they name weapons, never change who killed whom, as
    # over a bad picture the extra frames also make lines out of noise)
    spare = [fe for fe in feed if fe["what"] and not any(fe is f2 for f2 in info.values())]
    spare += [fe for fe in _feed_events(frames, more=True) if fe["what"]]
    for e in events:
        if not e["killer"] or e.get("weapon") or e.get("team_kill"):
            continue
        near = [fe for fe in spare if fe["kc"] == e["killer"][0] and fe["vc"] == e["victim"][0] and abs(fe["t"] - e["t"]) <= 2
                and _name_fit(names[e["killer"]], fe["kw"], []) >= 1 and _name_fit(names[e["victim"]], fe["vw"], []) >= 1]
        if near and len({fe["what"] for fe in near}) == 1:
            fe = min(near, key=lambda f: abs(f["t"] - e["t"]))
            spare = [f for f in spare if f is not fe]
            e["weapon"] = "Grenade" if fe["what"] in ("Frag", "Semtex") else fe["what"]
            if fe["what"] in ("Frag", "Semtex"):
                e["grenade"] = fe["what"]
            e["weapon_from"] = "nearby feed line"
    # last feed-based try, for a picture so bad no line's names could be measured (the grain after the Reactor water
    # glitch): if this is the only kill one way between the teams (Alpha on Bravo, say) for 3 s either side, every line
    # in those colours then is this kill's, and if they all show one gun, that's it (checked against kills the feed
    # did read: right 459 times of 460)
    lines = [fe for fe in feed_all + _feed_events(frames, more=True) if fe["kc"] != fe["vc"]]
    for e in events:
        if not e["killer"] or e.get("weapon") or e.get("team_kill"):
            continue
        way = e["killer"][0] + e["victim"][0]
        if any(o is not e and o["killer"] and o["killer"][0] + o["victim"][0] == way and abs(o["t"] - e["t"]) <= 3
               for o in events):
            continue
        ws = {fe["what"] for fe in lines if fe["kc"] + fe["vc"] == way and -1.5 <= fe["t"] - e["t"] <= 3}
        if len(ws) == 1 and None not in ws:
            w = ws.pop()
            e["weapon"] = "Grenade" if w in ("Frag", "Semtex") else w
            if w in ("Frag", "Semtex"):
                e["grenade"] = w
            e["weapon_from"] = "feed line in the team colours"
    # and the gun on a line known by its names' own pictures (right 28 times of 28 on kills the feed had read)
    for e in events:
        if e["killer"] and not e.get("weapon") and not e.get("team_kill"):
            g = {ln[5] for ln in named if (ln[1], ln[2]) == (e["killer"], e["victim"]) and ln[5] and -1.5 <= ln[0] - e["t"] <= 4.5}
            if len(g) == 1:
                w = g.pop(); e["weapon"] = "Grenade" if w in ("Frag", "Semtex") else w
                if w in ("Frag", "Semtex"):
                    e["grenade"] = w
    events += [{"t": k["t"], "killer": k["by"], "victim": None, "by": None} for ki, k in enumerate(kills) if ki not in used_k]
    events.sort(key=lambda e: e["t"])
    # kills in the same quarter second go in the order the feed listed them (which was first blood, who traded whom)
    i = 0
    while i < len(events):
        j = i
        while j + 1 < len(events) and events[j + 1]["t"] == events[i]["t"]:
            j += 1
        if j > i and all(e.get("_n") for e in events[i:j + 1]):
            events[i:j + 1] = sorted(events[i:j + 1], key=lambda e: e["_n"])
        i = j + 1
    thin = {id(e) for e in events if e.get("_seen") and e["_seen"] < 10}      # kills whose feed line was hardly seen
    for e in events:
        e.pop("_n", None); e.pop("_seen", None)

    # where everyone was: the minimap's player numbers, cleaned, and the spot of every kill and death
    pos = _positions(up, slots)        # only while the live overlay is up (the end screen's player numbers aren't the minimap)
    for e in events:
        if e["victim"]:
            e["victim_at"] = _spot(pos[e["victim"]], e["t"], 2.5, .25)
        if e["killer"]:
            e["killer_at"] = _spot(pos[e["killer"]], e["t"], 1.5, 1.5)

    # trades and multi-kills
    _killcam_weapons(frames, events, names)
    for i, e in enumerate(events):
        e["traded"] = bool(e["killer"] and e["victim"] and not e.get("team_kill")
                           and any(f["victim"] == e["killer"] and f["killer"] and not f.get("team_kill") and f["killer"][0] == e["victim"][0]
                                   and f["killer"] != e["victim"]           # (their own grenade getting them back isn't a teammate's trade)
                                   and 0 <= f["t"] - e["t"] <= TRADE_SEC for f in events[i + 1:]))
    multi = []
    for s in slots:
        ts = [e["t"] for e in events if e["killer"] == s and not e.get("team_kill")]
        run = ts[:1]
        for t in ts[1:] + [None]:
            if t is not None and t - run[-1] <= MULTI_SEC:
                run.append(t)
            else:
                if len(run) >= 2:
                    multi.append({"t": run[0], "player": s, "kills": len(run)})
                run = [t] if t is not None else []

    # score, and the banner's events
    score = {}
    for side in ("sa", "sb"):
        sq = [(r["t"], _num(r.get(side))) for r in up if re.fullmatch(r"\d{1,3}", r.get(side, "")) and r.get(side + "~", 0) >= CONF]
        line = _never_down(sq)                       # worked out once (working it out per reading made long maps crawl)
        line += _last_points(up, side, line, (board or {}).get("score"), mode)
        score[side] = [(t, v) for i, (t, v) in enumerate(line) if i == 0 or v != line[i - 1][1]]
    banners = _banner_events(frames, names, mode)

    if mode == "SND":
        _plant_times(banners, c4_line, slots)

    h2h = {a: {b: 0 for b in slots if b[0] != a[0]} for a in slots}
    for e in events:
        if e["killer"] and e["victim"] and not e.get("team_kill") and e["victim"] in h2h.get(e["killer"], {}):
            h2h[e["killer"]][e["victim"]] += 1

    # checks against the end-of-map scoreboard
    checks, final = [], {}
    for s in slots:
        k, d = kd_line[s][-1][1] if kd_line[s] else (None, None)
        c4 = c4_line[s][-1][1] if c4_line[s] else None
        final[s] = {"kills": k, "deaths": d, COL4[mode][0]: c4}
    if board and board.get("ok"):
        for row in board.get("rows", []):
            s = f"A{row['slot']}" if row["team"] == "alpha" else f"B{row['slot'] + 4}"
            if s not in final:
                continue
            for stat in ("kills", "deaths", COL4[mode][0]):
                want, got = row["stats"].get(stat), final[s].get(stat)
                checks.append({"player": names.get(s, s), "stat": stat, "video": got, "scoreboard": want, "ok": want == got})

    carriers = _carriers(frames, up, slots, [b for b in banners if b["event"] == "Has Data Spike" and b.get("player")] if mode == "HJ" else ())
    enemy_events = [e if not e.get("team_kill") else {**e, "killer": None} for e in events]   # Hijack's carrier kills: enemies only
    hijack = _hijack(frames, up, slots, names, enemy_events, board, carriers, c4_line, banners, pos) if mode == "HJ" else None
    guns = _guns_seen(up, slots)
    # a feed line only glimpsed, naming a smaller gun than the one in the killer's hands on screen at that moment: an icon
    # can lose its thin parts but never gain them, so it was the one in their hands
    size = {"SANG 9MM": 0, "VEL 46": 1, "HAN 86": 2}
    for e in events:
        if id(e) in thin and e.get("weapon") in size and e["killer"]:
            held = {g for a, b, g in guns.get(e["killer"]) or [] if a - .1 <= e["t"] - .25 <= b + .1}
            if len(held) == 1 and size.get(g := next(iter(held)), -1) > size[e["weapon"]]:
                e["weapon"] = g; e["weapon_from"] = "in hand"
    # last resort for a kill no feed line or killcam named: if the video was on the killer's view at that moment, the
    # gun in their hands (it agreed with the feed on 101 of 102 kills where both were read)
    for e in events:
        if e["killer"] and not e.get("weapon") and not e.get("team_kill"):
            held = [g for a, b, g in guns.get(e["killer"]) or [] if a - .5 <= e["t"] <= b + .5]
            if len(set(held)) == 1:
                e["weapon"] = held[0]; e["weapon_from"] = "in hand"
                continue
            # not on screen at that moment, but seen shortly before and after (the caster cycling to their view):
            # the same gun on both sides
            sp = guns.get(e["killer"]) or []
            before = [(e["t"] - b, g) for a, b, g in sp if 0 < e["t"] - b <= 6]
            after = [(a - e["t"], g) for a, b, g in sp if 0 < a - e["t"] <= 8]
            if before and after and min(before)[1] == min(after)[1]:
                e["weapon"] = min(before)[1]; e["weapon_from"] = "in hand just before and after"
    # and finally the killer's other kills in the same life (no death in between): if the one just before and the one
    # just after were with the same gun, so was this. Guns only (a grenade isn't what they were holding); against the
    # kills the feed did read this was right 118 times of 122 (the misses were someone pulling their pistol)
    guns_ = ("HAN 86", "VEL 46", "SANG 9MM", "KRAIT P68")
    died: dict[str, list[float]] = {}
    for e in events:
        if e.get("victim"):
            died.setdefault(e["victim"], []).append(e["t"])
    known = [e for e in events if e["killer"] and e.get("weapon") in guns_ and not e.get("team_kill")]
    for e in events:
        if not e["killer"] or e.get("weapon") or e.get("team_kill"):
            continue
        ds = died.get(e["killer"], [])
        d0 = max((d for d in ds if d < e["t"]), default=-1.0)
        d1 = min((d for d in ds if d > e["t"]), default=float("inf"))
        life = [o for o in known if o["killer"] == e["killer"] and d0 < o["t"] < d1]
        bef = max((o for o in life if o["t"] < e["t"]), key=lambda o: o["t"], default=None)
        aft = min((o for o in life if o["t"] > e["t"]), key=lambda o: o["t"], default=None)
        if bef and aft and bef["weapon"] == aft["weapon"]:
            e["weapon"] = bef["weapon"]; e["weapon_from"] = "same gun as their kills before and after"
    facing = _facing(up, pos, slots)
    hills_state = _hill_states(up) if mode == "HP" else []
    if hijack is not None:
        loose = _spike_loose(up)
        hijack["loose"] = loose
        for lz in loose:                       # the countdown ran out: the Spike went back to its spot untouched
            if lz["reset"] and not any(abs(lz["t1"] - x) <= 10 for x in hijack["resets"]):
                hijack["resets"].append(lz["t1"])
        hijack["resets"].sort()

    return {"mode": mode, "map": (board or {}).get("map"), "players": {s: names[s] for s in slots},
            "carriers": carriers, "hijack": hijack,
            "seconds": frames[-1]["t"] if frames else 0, "overlay_frames": len(up), "frames": len(frames),
            "kills": events, "multi_kills": multi, "feed_lines": len(feed), "guns_seen": guns, "facing": facing, "hill_states": hills_state,
            "positions": {k: [[t, x, y, how] for t, x, y, how in v[::2]] for k, v in pos.items()},
            "tracked": (sum(len(v) for v in pos.values()) / max(1, sum(1 for r in up for x in slots if not r["dead"].get(x)))), "head_to_head": h2h, "score": score, "banners": banners,
            "lines": {s: {"kd": [[t, k, d] for i, (t, (k, d)) in enumerate(kd_line[s]) if i == 0 or (k, d) != kd_line[s][i - 1][1]],
                          "c4": [[t, v] for i, (t, v) in enumerate(c4_line[s]) if i == 0 or v != c4_line[s][i - 1][1]]} for s in slots},
            "final_live": final, "board_read": bool(board and board.get("ok")), "board_score": (board or {}).get("score"),
            "checks": checks}


def _killcam_weapons(frames: list[dict], events: list[dict], names: dict) -> None:
    """Fill in the weapon of each round's (and the map's) last kill from the final killcam when the kill feed missed
    it: the killcam's killer has to be that kill's killer (by name), and the kill has to come in the 30 seconds
    before the killcam. The killcam's name replaces what the feed's icon read when the two disagree. Marks it weapon_from: "final killcam"."""
    import difflib
    spans: list[dict] = []
    for r in frames:
        fk = r.get("fk")
        if not fk:
            continue
        if spans and r["t"] - spans[-1]["t1"] <= 2:
            sp = spans[-1]; sp["t1"] = r["t"]
        else:
            sp = {"t0": r["t"], "t1": r["t"], "gun": [], "killer": []}; spans.append(sp)
        sp["gun"].append(fk[0]); sp["killer"].append(fk[1])
    for sp in spans:
        w = Counter(x for x in (killcam_weapon(g) for g in sp["gun"]) if x).most_common(1)
        votes = Counter()
        for txt in sp["killer"]:            # each reading names its closest player; the most named one is the killer
            if not txt:
                continue
            sc = {s: difflib.SequenceMatcher(None, (names.get(s) or "").lower(), txt.lower()).ratio() for s in names}
            s_ = max(sc, key=sc.get)
            if sc[s_] >= .6:
                votes[s_] += 1
        if not w or not votes:
            continue
        best = votes.most_common(1)[0][0]
        # the killcam shows the kill that ended the round: this player's, at the very end of it. (CODCaster's card can get
        # stuck on an earlier round's kill for a whole map; then the last kill isn't theirs, and it says nothing)
        end = max((e["t"] for e in events if e["killer"] and e.get("victim") and sp["t0"] - 30 <= e["t"] <= sp["t0"]), default=None)
        cands = [e for e in events if e["killer"] == best and not e.get("team_kill") and sp["t0"] - 30 <= e["t"] <= sp["t0"]
                 and end is not None and e["t"] >= end - 3]
        if cands:
            e = cands[-1]
            if e.get("by") in ("timing", "scoreboard"):
                e["by"] = "killcam"           # the overlay goes a second after a round's last kill, before the feed shows it
            # the killcam names the gun in text, which beats the feed's icon: the icon can read a VEL 46 as a Sang
            # 9MM (its barrel drops out) and has no shape of its own for a rarer gun like the Krait P68
            what = w[0][0]
            if e.get("weapon") != ("Grenade" if what in ("Frag", "Semtex") else what):
                e["weapon"] = "Grenade" if what in ("Frag", "Semtex") else what
                if what in ("Frag", "Semtex"):
                    e["grenade"] = what
                else:
                    e.pop("grenade", None)
                e["weapon_from"] = "final killcam"


def _guns_seen(up: list[dict], slots: list[str]) -> dict[str, list[list]]:
    """What each player was holding whenever the video was on their view: {slot: [[from, to, gun]]}, a stretch per
    steady reading (half a second or more of the same gun, alive, theirs the only lit-up row). Readers before
    2026.11.27 didn't look, so it's empty for them."""
    out: dict[str, list[list]] = {s: [] for s in slots}
    for r in up:
        pov = [s for s in (r.get("pov") or []) if s in out]
        g = r.get("gun")
        if len(pov) != 1 or not g or (r.get("dead") or {}).get(pov[0]):
            continue
        sp = out[pov[0]]
        if sp and sp[-1][2] == g and r["t"] - sp[-1][1] <= 1.5:
            sp[-1][1] = r["t"]
        else:
            sp.append([r["t"], r["t"], g])
    return {s: [[round(a, 2), round(b, 2), g] for a, b, g in sp if b - a >= .5] for s, sp in out.items()}


def _facing(up: list[dict], pos: dict, slots: list[str]) -> dict[str, list[list]]:
    """Which way each player was facing, from their minimap arrow: {slot: [[t, degrees]]} (0 = east/right, 90 =
    south/down), at most twice a second, only from a lone arrow whose shape read cleanly, the only one of their
    team's within 16 pixels of where that player was placed (by their number, or their arrow). Readers before
    2026.11.27 didn't keep it."""
    at = {sl: {round(t, 2): (x, y) for t, x, y, how in pos.get(sl) or [] if how in ("n", "a")} for sl in slots}
    out: dict[str, list[list]] = {sl: [] for sl in slots}
    for r in up:
        ars = [a for a in r.get("ar") or [] if len(a) >= 5 and a[4] is not None]
        if not ars:
            continue
        t = round(r["t"], 2)
        for sl in slots:
            p = at[sl].get(t)
            if p is None:
                continue
            team = 0 if sl[0] == "A" else 1
            near = [(abs(a[1] - p[0]) + abs(a[2] - p[1]), a[4]) for a in ars if a[0] == team]
            near = [q for q in near if q[0] <= 16]
            if len(near) == 1 and (not out[sl] or t - out[sl][-1][0] >= .49):
                out[sl].append([t, int(near[0][1])])
    # short gaps (1.5 seconds or less) between two readings that agree within 45 degrees are filled in between them,
    # marked [t, degrees, 1]: someone doesn't spin round and back in that time without it showing
    for sl, v in out.items():
        full = []
        for (t0, a0), (t1, a1) in zip(v, v[1:] + [v[-1]] if v else []):
            full.append([t0, a0])
            d = (a1 - a0 + 180) % 360 - 180
            if .75 <= t1 - t0 <= 1.5 and abs(d) <= 45:
                k = int(round((t1 - t0) / .5))
                for j in range(1, k):
                    full.append([round(t0 + (t1 - t0) * j / k, 2), int(round(a0 + d * j / k)) % 360, 1])
        out[sl] = full
    return out


ALIKE = {"8": "689", "6": "68", "9": "98", "0": "08", "3": "38", "5": "56", "7": "79"}      # what each unsure digit could really be


def _last_points(up: list[dict], side: str, line: list[tuple], final, mode: str) -> list[tuple]:
    """Hardpoint: a team's last points, when its score stopped being read surely before the end (a 6 and an 8 are nearly
    the same shape in the big font). An unsure reading counts as its closest look-alike that fits between the last sure score and the final one on
    the end-of-map scoreboard, with a point a second at most. All or nothing: it has to end on the final score."""
    import itertools
    end = (final or [None, None])[0 if side == "sa" else 1] if mode == "HP" else None
    if not line or not isinstance(end, int) or not 0 < end - line[-1][1] <= 30:
        return []
    out, (t0, v0) = [], line[-1]
    for r in up:
        x = r.get(side) or ""
        if r["t"] <= t0 or not re.fullmatch(r"\d{1,3}", x):
            continue
        # each number it could be, with how many digits that changes: the fewest wins, a tie says nothing
        could = {int("".join(c)): sum(a != b for a, b in zip(c, x)) for c in itertools.product(*(ALIKE.get(c, c) for c in x))}
        could = {v: n for v, n in could.items() if v0 <= v <= min(end, v0 + int(r["t"] - t0) + 1)}
        if could and list(could.values()).count(min(could.values())) == 1:
            t0, v0 = r["t"], min(could, key=could.get); out.append((t0, v0))
    return out if v0 == end else []


def _plant_times(banners: list[dict], c4: dict, slots: list[str]) -> None:
    """SnD plants, timed and named by the planter's own Plants count on the live scoreboard, which goes up the moment
    the bomb is down. The banner names the site, but waits its turn when another message (a first blood, say) is up, by
    up to a couple of seconds, and it only names the team. A plant with no banner at all is added, with no site."""
    ups = sorted((t1, s) for s in slots for (t0, v0), (t1, v1) in zip(c4.get(s) or [], (c4.get(s) or [])[1:]) if v1 == v0 + 1)
    used: set[int] = set()
    for t, s in ups:
        near = [b for b in banners if b["event"].startswith("Bomb Planted") and id(b) not in used and -3 <= b["t"] - t <= 8 and b["team"] in (None, s[0])]
        if near:
            b = min(near, key=lambda b: abs(b["t"] - t)); used.add(id(b))
            b["t"] = min(b["t"], t); b["player"] = b["player"] or s; b["team"] = s[0]
        else:
            banners.append({"t": t, "player": s, "team": s[0], "event": "Bomb Planted"})
    banners.sort(key=lambda b: b["t"])


def _hill_states(up: list[dict]) -> list[list]:
    """Hardpoint: the hill's state over the map, [[from, to, state]], state "A"/"B" (held by that team), "C"
    (contested) or "N" (nobody on it). A state has to show on two readings in a row to start (one odd frame isn't a
    change), and a stretch survives a gap of a second (the icon hidden behind the full scoreboard, say)."""
    out: list[list] = []
    prev = None
    for r in up:
        st = r.get("hill")
        if st is None:
            prev = None
            continue
        if out and out[-1][2] == st and r["t"] - out[-1][1] <= 1.0:
            out[-1][1] = r["t"]
        elif prev is not None and prev[1] == st:
            out.append([prev[0], r["t"], st])
        prev = (r["t"], st)
    return [[round(a, 2), round(b, 2), st] for a, b, st in out]


def _spike_loose(up: list[dict]) -> list[dict]:
    """Hijack: each run of the Spike reset countdown: {t0, t1, team (whose push: the countdown's colour), reset}.
    reset: the countdown ran out (the Spike went back to its spot) rather than the push ending another way: it was
    still showing 9 seconds or more after it dropped under 10 seconds. A run that started under 10 seconds can't be
    told (reset None)."""
    spans: list[dict] = []
    for r in up:
        v = r.get("sr")
        if v is None:
            continue
        team = r.get("srt") or "B"
        if spans and r["t"] - spans[-1]["t1"] <= 1.0 and spans[-1]["team"] == team:
            sp = spans[-1]; sp["t1"] = r["t"]
        else:
            sp = {"t0": r["t"], "t1": r["t"], "two": False, "t10": None, "team": team}; spans.append(sp)
        sp.setdefault("vals", []).append((r["t"], v))
        if v == 2:
            sp["two"] = True
    out = []
    for sp in spans:
        if sp["t1"] - sp["t0"] < 1.5:           # a flicker of colour under the track, not a push
            continue
        # under 10 seconds: a steady run of one-digit readings (a second or more; a thin "1" can drop out of a single
        # frame and fake one), with no two-digit reading after it (the countdown never goes back up)
        vals = sp.get("vals") or []
        for i, (t, v) in enumerate(vals):
            if v == 1 and sp["two"] and len(vals) - i >= 4 and all(w == 1 for _, w in vals[i:i + 4]) and not any(w == 2 for _, w in vals[i:]):
                sp["t10"] = t
                break
        reset = (sp["t1"] >= sp["t10"] + 9.0) if sp["t10"] is not None else (False if sp["two"] else None)
        out.append({"t0": round(sp["t0"], 2), "t1": round(sp["t1"], 2), "team": sp["team"], "reset": reset})
    return out


def _carriers(frames: list[dict], up: list[dict], slots: list[str], grabs: list[dict] = ()) -> list[dict]:
    """Who held the objective, and when: [{player, t0, t1}], from the carrier badge on the live scoreboard (Hijack's
    Spike, SnD's bomb). A badge has to show for half a second to count, and a hold survives a gap of up to a second
    (the overlay flickers, or a killcam covers it). grabs: Hijack's "<NAME> HAS DATA SPIKE" banners. The game names
    everyone who picks it up, so a grab gone in a blink (picked up and thrown, or dunked at once) counts too."""
    upset = {id(r) for r in up}
    out: list[dict] = []
    run = None

    def close():
        if run and run["n"] >= 2:
            out.append(run)
    for r in frames:
        if id(r) not in upset:
            continue
        who = r.get("cb") or None
        if who not in slots:                                        # an empty row (3v3) can't be holding anything
            who = None
        if who and r["dead"].get(who):
            who = None
        if run and who == run["player"] and r["t"] - run["t1"] <= 1.0:
            run["t1"] = r["t"]; run["n"] += 1
        elif who is None:
            if run and r["t"] - run["t1"] > 1.0:
                close(); run = None
        else:
            close(); run = {"player": who, "t0": r["t"], "t1": r["t"], "n": 1}
    close()
    merged: list[dict] = []
    for c in out:                                                   # the same player again after a blip: one hold
        if merged and merged[-1]["player"] == c["player"] and c["t0"] - merged[-1]["t1"] <= 1.0:
            merged[-1]["t1"] = c["t1"]
        else:
            merged.append({"player": c["player"], "t0": c["t0"], "t1": c["t1"]})
    for b in grabs:
        sl, tb = b["player"], b["t"]
        if sl not in slots or any(c["player"] == sl and c["t0"] - 1.5 <= tb <= c["t1"] + 2.5 for c in merged):
            continue
        near = [r for r in up if tb - 1 <= r["t"] <= tb + 1.5]
        # their badge, a glow on a row nobody is in (which hid theirs), or the Spike moving in their team's colour
        on = [r["t"] for r in near if (r.get("cb") == sl or (r.get("cb") and r["cb"] not in slots) or (r.get("hj") or [0, ""])[1] == sl[0]) and not r["dead"].get(sl)]
        t0 = min([t for t in on if t <= tb] or [tb]); t1 = t0
        for t in on:
            if t1 < t <= t1 + .5:
                t1 = t
        before = max((c["t1"] for c in merged if c["t0"] < t0), default=-1.0)
        after = min((c["t0"] for c in merged if c["t0"] > t0), default=1e9)
        t0 = max(t0, before + .25); t1 = max(t0, min(t1, after - .25))
        if t0 < after:
            merged.append({"player": sl, "t0": t0, "t1": t1})
    return sorted(merged, key=lambda c: c["t0"])


def _hijack(frames: list[dict], up: list[dict], slots: list[str], names: dict, events: list[dict],
            board: dict | None, carriers: list[dict], data_line: dict, banners: list[dict],
            pos: dict | None = None) -> dict:
    """Hijack from the Spike track: how far each carry got, how it ended (planted, carrier killed, passed,
    intercepted, thrown, dropped), plants (dunked or thrown in, and how long they uploaded), resets, and the Spike's
    position over the whole map. Distances are shares of the track: 0% is the team's own side, 100% is the enemy
    station it scores in. Alpha scores on the right (Bravo's station), Bravo on the left."""
    span = TRACK_X1 - TRACK_X0
    upset = {id(r) for r in up}
    track = []                                                      # (t, x share 0-1 from the left, who's moving it)
    plants_raw = []                                                 # (t, station)
    for r in frames:
        if id(r) not in upset or not r.get("hj"):
            continue
        x, st, pl = r["hj"]
        if pl:
            plants_raw.append((r["t"], pl))
        if x >= 0:
            track.append((r["t"], min(1.0, max(0.0, (x - TRACK_X0) / span)), st))

    # one reading can catch something else bright on the bar; the median of the readings around it can't be fooled that way
    sm = []
    for i, (t, p, st) in enumerate(track):
        near = [q[1] for q in track[max(0, i - 3):i + 4] if abs(q[0] - t) <= .75]
        sm.append((t, float(np.median(near)), st))
    track = sm

    def prog(team, p):
        return p if team == "A" else 1 - p

    def at(t, before=1.0, after=1.0):
        c = [q for q in track if t - before <= q[0] <= t + after]
        return min(c, key=lambda q: abs(q[0] - t))[1] if c else None

    # plants: the Spike sitting in a station for at least 2 s (shorter is a misread); gaps up to 1.5 s are the same plant
    plants = []
    for t, st in plants_raw:
        if plants and plants[-1]["station"] == st and t - plants[-1]["t1"] <= 3:
            plants[-1]["t1"] = t
        else:
            plants.append({"t": t, "t1": t, "station": st})
    plants = [p for p in plants if p["t1"] - p["t"] >= 2]
    merged = []                                                     # a blip of the other station inside a plant is a misread
    for p in plants:
        if merged and merged[-1]["station"] == p["station"] and p["t"] - merged[-1]["t1"] <= 4.5:
            merged[-1]["t1"] = p["t1"]
        else:
            merged.append(p)
    spans = merged                                                  # the Spike seen sitting in a station

    # plants. The surest signs: the banner ("<NAME> - DATA SPIKE PLANTED") and the planter's live Data number, which
    # jumps by 30 for a dunk or 15 for a throw-in the moment the Spike goes in, then ticks up while it uploads.
    jumps = []                                                      # (t, player, size, value after)
    for sl in slots:
        L = data_line.get(sl) or []
        for (t0, v0), (t1, v1) in zip(L, L[1:]):
            if v1 - v0 >= 12:
                jumps.append((t1, sl, v1 - v0, v1))
    anchors = []
    for b in banners:
        if b["event"] == "Data Spike Planted" and not any(abs(b["t"] - a["t"]) <= 6 for a in anchors):
            anchors.append({"t": b["t"], "player": b.get("player"), "team": b.get("team")})
    used, plants = set(), []
    for a in anchors:
        cand = [j for j in jumps if j not in used and -6 <= j[0] - a["t"] <= 30
                and (j[1] == a["player"] if a["player"] else (not a["team"] or j[1][0] == a["team"]))]
        j = min(cand, key=lambda j: abs(j[0] - a["t"])) if cand else None
        if j:
            used.add(j)
        plants.append({"t": min(a["t"], j[0]) if j else a["t"], "player": j[1] if j else a["player"],
                       "team": (j[1][0] if j else (a["player"] or "")[:1] or a["team"]), "jump": j})
    for j in jumps:                                                 # a Data jump with no banner (the banner was missed)
        if j not in used:
            plants.append({"t": j[0], "player": j[1], "team": j[1][0], "jump": j})
    plants.sort(key=lambda p: p["t"])
    for i, p in enumerate(plants):
        j = p.pop("jump")
        p["how"] = None if not j else ("dunk" if j[2] >= 23 else "thrown in")
        if j:                                                       # points uploaded: the ticks after the jump, until their next plant
            L = data_line.get(j[1]) or []
            nxt = next((q[0] for q in jumps if q[1] == j[1] and q[0] > j[0]), 1e9)
            later = [v for t, v in L if j[0] <= t < nxt]
            p["points"] = int(max(later) - j[3]) if later else 0
        else:
            p["points"] = None
        sp = next((x for x in spans if x["t"] - 3 <= p["t"] <= x["t1"] + 1), None)
        p["t1"] = sp["t1"] if sp else p["t"] + 15                   # station not seen: refined below from who cleared it
        p["seen"] = bool(sp)
        p["station"] = "A" if p["team"] == "B" else "B"

    # the half (or the map) ending on a plant: the live overlay goes away within a few seconds of it going in
    up_t = [r["t"] for r in up]
    for p in plants:
        after = [t for t in up_t if p["t"] < t <= p["t"] + 4]
        p["ended"] = None
        if not after or after[-1] - p["t"] < 2:
            p["ended"] = "map ended" if not any(t > p["t"] + 4 for t in up_t) else "half ended"
            p["t1"] = p["t"]

    track = [q for q in track if not any(pl["t"] - .5 <= q[0] <= pl["t1"] + .5 for pl in plants)]

    deaths = {}
    for e in events:
        if e["victim"]:
            deaths.setdefault(e["victim"], []).append(e)

    # a defender holding the Spike while it's planted in their station is clearing it, not carrying it
    clears, holds = [], []
    for c in carriers:
        p = next((p for p in plants if p["team"] != c["player"][0] and c["t0"] <= p["t1"] + .5 and c["t1"] >= p["t"] - .5), None)
        if p:
            clears.append({"player": c["player"], "t0": c["t0"], "t1": c["t1"], "plant_t": p["t"],
                           "killed": any(-1 <= e["t"] - c["t1"] <= 1.5 for e in deaths_of(events, c["player"]))})
        else:
            holds.append(c)
    def spot(sl, t0, t1, only_read=False):
        return [(q[1], q[2]) for q in (pos or {}).get(sl, []) if t0 <= q[0] <= t1 and (q[3] == "n" or not only_read)]

    for p in plants:
        mine = [c for c in clears if c["plant_t"] == p["t"]]
        if not p.pop("seen") and mine and p["ended"] is None:      # it ended when the last defender on it let go
            p["t1"] = max(c["t1"] for c in mine)
        p["uploaded_s"] = round(p["t1"] - p["t"] + (.25 if p["ended"] is None else 0), 2)
        # cleared by: the defender holding it the moment it stopped uploading (the one the game shows, and credits)
        last = [c for c in mine if abs(c["t1"] - p["t1"]) <= 1.0]
        p["cleared_by"] = last[-1]["player"] if last and p["ended"] is None else None
        if p["ended"] is None:
            p["ended"] = "cleared" if p["cleared_by"] else "full upload" if (p["points"] or 0) >= 28 else "unclear"
        p["full"] = p["ended"] == "full upload"
        # also clearing: defenders standing on the station in its last 4 seconds. Several can clear together, but the
        # badge only shows one of them; the minimap shows the rest. The station's spot is where the badge holders stood.
        p["also_clearing"] = []
        if p["ended"] == "cleared" and pos:
            here = [xy for c in mine for xy in spot(c["player"], c["t0"], c["t1"], True)]
            if here:
                sx, sy = float(np.median([a for a, _ in here])), float(np.median([b for _, b in here]))
                for sl in slots:
                    if sl[0] == p["team"] or sl == p["cleared_by"]:
                        continue
                    near = [1 for x, y in spot(sl, p["t1"] - 4, p["t1"] + .5) if ((x - sx) ** 2 + (y - sy) ** 2) ** .5 <= 35]
                    held = any(c["player"] == sl and c["t1"] >= p["t1"] - 4 for c in mine)
                    if len(near) >= 4 or held:                     # a second or more on it
                        p["also_clearing"].append(sl)

    carries = []
    carriers = holds
    for i, c in enumerate(carriers):
        team = c["player"][0]
        ps = [prog(team, q[1]) for q in track if c["t0"] - .25 <= q[0] <= c["t1"] + .25]
        first = [prog(team, q[1]) for q in track if c["t0"] - .25 <= q[0] <= c["t0"] + .75]
        last_ = [prog(team, q[1]) for q in track if c["t1"] - .75 <= q[0] <= c["t1"] + .25]
        start = float(np.median(first)) if first else None          # medians: one stray reading can't move them
        end = float(np.median(last_)) if last_ else None
        nxt = carriers[i + 1] if i + 1 < len(carriers) else None
        killed = next((e for e in deaths.get(c["player"], []) if -1.0 <= e["t"] - c["t1"] <= 1.5), None)
        # their own plant only: a teammate's dunk straight after a hand-off is the teammate's (their carry shows it ending below)
        planted = next((p for p in plants if p["team"] == team and -1 <= p["t"] - c["t1"] <= 4
                        and (p.get("player") in (None, c["player"]))), None)
        if planted:
            how = "planted" if planted["how"] == "dunk" else "thrown in"
        elif killed:
            how = "carrier killed"
        elif nxt and nxt["t0"] - c["t1"] <= 3:
            # the next holder within 3 s. The video can't tell a catch from a pick-up off the floor, so these are named by
            # who ended up with it; the game's own pass and interception counts come from the scoreboard
            how = "to a teammate" if nxt["player"][0] == team else "to an enemy"
        else:
            after = [prog(team, q[1]) for q in track if c["t1"] < q[0] <= c["t1"] + 2]
            how = "thrown" if after and end is not None and abs(max(after, key=lambda v: abs(v - end)) - end) > .04 else "dropped"
        carries.append({"player": c["player"], "t0": c["t0"], "t1": c["t1"], "seconds": round(c["t1"] - c["t0"] + .25, 2),
                        "start": None if start is None else round(start, 3), "end": None if end is None else round(end, 3),
                        "deepest": round(float(np.percentile(ps, 90)), 3) if ps else None, "ended": how,
                        "killer": killed["killer"] if killed else None,
                        "next": nxt["player"] if nxt and nxt["t0"] - c["t1"] <= 3 else None})

    # resets: the Spike back on the centre mark with nobody moving it, after being somewhere else
    resets, last_off, centre = [], -99.0, []
    for t, p, st in track:
        if any(pl["t"] - 1 <= t <= pl["t1"] + 1 for pl in plants):
            continue                                                # nothing on the track moves while a Spike is planted
        if abs(p - .5) > .1:
            last_off, centre = t, []
        elif abs(p - .5) <= .02 and st == "F":
            centre.append(t)
            # back on the centre mark and staying there for a second, soon after being somewhere else
            if len(centre) >= 4 and centre[0] - last_off <= 3 and (not resets or centre[0] - resets[-1] > 10):
                resets.append(centre[0])

    # per player and per team
    per = {}
    for sl in slots:
        mine = [c for c in carries if c["player"] == sl]
        deep = [c["deepest"] for c in mine if c["deepest"] is not None]
        kd = [c["end"] for c in mine if c["ended"] == "carrier killed" and c["end"] is not None]
        per[sl] = {"carry_s": round(sum(c["seconds"] for c in mine), 1), "carries": len(mine),
                   "avg_deepest": round(sum(deep) / len(deep), 3) if deep else None, "deepest": max(deep) if deep else None,
                   "killed_carrying": len(kd), "avg_killed_at": round(sum(kd) / len(kd), 3) if kd else None,
                   "throws": sum(1 for c in mine if c["ended"] in ("thrown", "to a teammate", "to an enemy", "thrown in")),
                   "took_from_enemy": sum(1 for c in carries if c["ended"] == "to an enemy" and c["next"] == sl),
                   "dunks": sum(1 for p in plants if p.get("player") == sl and p["how"] == "dunk"),
                   "thrown_in": sum(1 for p in plants if p.get("player") == sl and p["how"] == "thrown in"),
                   "carrier_kills": sum(1 for c in carries if c["ended"] == "carrier killed" and c["killer"] == sl)}
    teams = {}
    for tm in "AB":
        on = [q for q in track if q[2] == tm]
        teams[tm] = {"possession_s": round(sum(c["seconds"] for c in carries if c["player"][0] == tm), 1),
                     "plants": sum(1 for p in plants if p["team"] == tm),
                     "time_in_their_half_s": round(sum(.25 for q in track if prog(tm, q[1]) > .55), 1),   # clearly past the middle: a Spike resting on the centre mark is nobody's
                     "deepest_avg": round(sum(prog(tm, q[1]) for q in on) / len(on), 3) if on else None}

    # checks against the scoreboard: dunks and thrown-in (remote) plants per player
    checks = []
    first = [r for r in up if re.fullmatch(r"\d{1,3}", r.get("sa", "")) and re.fullmatch(r"\d{1,3}", r.get("sb", ""))][:8]
    from_start = bool(first) and sorted(int(r["sa"]) + int(r["sb"]) for r in first)[len(first) // 2] <= 5
    if board and board.get("ok") and from_start:      # plants before the clip began can't be seen, so only check whole maps
        for row in board.get("rows", []):
            sl = f"A{row['slot']}" if row["team"] == "alpha" else f"B{row['slot'] + 4}"
            if sl not in per:
                continue
            for stat, mine in (("dunks", per[sl]["dunks"]), ("remote_plants", per[sl]["thrown_in"])):
                if row["stats"].get(stat) is not None:
                    checks.append({"player": names.get(sl, sl), "stat": stat, "video": mine, "scoreboard": row["stats"][stat],
                                   "ok": mine == row["stats"][stat]})

    line = []
    for t, p, st in track:                                          # the Spike's position, twice a second, for the chart
        if not line or t - line[-1][0] >= .5:
            who = next((c["player"][0] for c in carries if c["t0"] - .25 <= t <= c["t1"] + .25), "F")   # coloured by who holds it
            line.append([t, round(p, 3), who])
    for sl in per:
        per[sl]["clears"] = sum(1 for p in plants if p.get("cleared_by") == sl)
        per[sl]["helped_clear"] = sum(1 for p in plants if sl in p.get("also_clearing", []))
        per[sl]["passes"] = per[sl]["interceptions"] = None
    if board and board.get("ok"):                                  # passes and interceptions: the game's own counts
        for row in board.get("rows", []):
            sl = f"A{row['slot']}" if row["team"] == "alpha" else f"B{row['slot'] + 4}"
            if sl in per:
                per[sl]["passes"] = row["stats"].get("passes")
                per[sl]["interceptions"] = row["stats"].get("interceptions")
    return {"track": line, "carries": carries, "plants": plants, "clears": clears, "resets": resets, "players": per,
            "teams": teams, "checks": checks, "from_start": from_start}


def deaths_of(events: list[dict], sl: str) -> list[dict]:
    return [e for e in events if e["victim"] == sl]


ROUTE_JUMP = 6.0      # sightings of their number it takes to believe someone jumped across the map (see _route)


def _route(S: list[tuple], top: float) -> list[tuple]:
    """One life's sightings with the ones they can't have run to left out. The whole life is weighed at once: the kept
    sightings are the best-supported run in which each can be reached from the one before at a sprint (top, pixels a
    second). A stray (a digit misread, a marker caught sliding from where they fell to where they came back) is outvoted
    by the real ones around it. A real jump happens too (a new round, sides switching): it needs ROUTE_JUMP numbers' worth
    of sightings to pay for it."""
    WORTH = {"n": 1.0, "a": .4, "s": .2}; WOBBLE = {"n": 14, "a": 20, "s": 26}
    n = len(S)
    if n < 2:
        return S
    score = [0.0] * n; prev = [-1] * n; top_i = -1; best_so_far = 0.0
    for i, p in enumerate(S):
        w = WORTH[p[3]]; score[i], prev[i] = w, -1
        if top_i >= 0 and best_so_far - ROUTE_JUMP + w > score[i]:
            score[i], prev[i] = best_so_far - ROUTE_JUMP + w, top_i
        for j in range(i - 1, max(-1, i - 80), -1):
            if score[j] + w > score[i]:
                q = S[j]
                if ((p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2) ** .5 <= max(WOBBLE[p[3]], WOBBLE[q[3]]) + top * (p[0] - q[0]):
                    score[i], prev[i] = score[j] + w, j
        if score[i] > best_so_far:
            best_so_far, top_i = score[i], i
    keep = []; i = top_i
    while i >= 0:
        keep.append(S[i]); i = prev[i]
    return keep[::-1]


def _positions(frames: list[dict], slots: list[str]) -> dict[str, list[tuple]]:
    """Each player's minimap spots over time: (t, x, y, how it was found). Players stack up and cover each other's
    numbers, so three things fill in for a hidden number:
      "n" their number was read;
      "a" their number was hidden, but an arrow of their team sits close to where they just were (arrows that overlap
          merge into one bigger shape, which can stand for more than one player);
      "s" neither number nor arrow can be told apart, but they were last seen right on top of another player: they're
          kept with that player, as that player moves, for up to 4 seconds;
      "i" a gap of up to 2 seconds between two sightings close together is filled in along the line between them.
    A death clears a player's last spot (they respawn somewhere new). The minimap keeps a dead player's number and arrow
    where they fell until they're back, and for a moment after, so those are never taken for a player: not for them once
    they've respawned, nor for a teammate walking past. A number read far from where the player just was is a misread,
    unless it's read there again right after: then that's where they are, and whatever stood in for them since is dropped.
    Each life is then checked as one route (_route), which leaves out whatever they couldn't have run to.
    Icons that don't move (Hijack's stations and the Hardpoint, which wear a team's color) aren't arrows. At the end, a filled-in spot goes if the
    player couldn't have run there from their last number, or from it to their next one."""
    num = {int(x[1]): x for x in slots}
    seen: dict[str, list] = {x: [] for x in slots}
    last: dict[str, tuple] = {}
    alive_t: dict[str, list] = {x: [] for x in slots}
    # a real death lasts: marked dead for under 1.5 s and then alive again is a misread row, not a respawn
    dead: dict[str, list] = {}
    for x in slots:
        D = [bool(r["dead"].get(x)) for r in frames]; i = 0
        while i < len(D):
            j = i
            while j + 1 < len(D) and D[j + 1] == D[i]:
                j += 1
            if D[i] and i and j + 1 < len(D) and frames[j + 1]["t"] - frames[i]["t"] < 1.5:
                D[i:j + 1] = [False] * (j + 1 - i)
            i = j + 1
        dead[x] = D
    grave: dict[str, tuple] = {}         # where a dead player's marker is (kept until they're read somewhere else)
    back: dict[str, float] = {}          # when they came back, while their number hasn't been read away from the marker yet
    far: dict[str, list] = {x: [] for x in slots}        # numbers read too far from where the player just was, waiting for a second look
    # what stays in one place: over the whole map (the stations), or for most of half a minute (the hill that's up)
    cells = [{(round(a[1] / 8), round(a[2] / 8)) for a in r.get("ar") or [] if a[3] > 0} for r in frames]
    whole = {c for c, n in Counter(c for C in cells for c in C).items() if n >= max(.12 * len(frames), 40)}
    part: dict[int, list] = {}
    for r, C in zip(frames, cells):
        part.setdefault(int(r["t"] // 30), []).append(C)
    fixed = {k: [(8 * x, 8 * y) for x, y in whole | {c for c, n in Counter(c for C in P for c in C).items() if n >= max(.4 * len(P), 12)}] for k, P in part.items()}
    step = lambda a, b: ((a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** .5  # noqa: E731
    for fi, r in enumerate(frames):
        t = r["t"]
        alive = [x for x in slots if not dead[x][fi]]
        read: dict[str, list] = {}
        for k, x, y in r.get("mm") or []:
            if num.get(k):
                read.setdefault(num[k], []).append((t, x, y))
        for x in slots:
            if dead[x][fi]:
                if x in last:
                    grave[x] = last.pop(x)
                if x in read and (x not in grave or step(read[x][0], grave[x]) <= 40):
                    grave[x] = read[x][0]
                back.pop(x, None); far[x] = []
            elif x in grave and x not in back and x not in last:
                back[x] = t
        for x in alive:
            alive_t[x].append(t)
        now: dict[str, tuple] = {}
        for sl in alive:
            for q in sorted(read.get(sl) or [], key=lambda q: step(q, last[sl]) if sl in last else 0):
                if sl in back:                                     # just respawned: their old marker isn't them
                    if step(q, grave[sl]) <= (22 if t - back[sl] <= 1 else 14) and t - back[sl] <= 4:
                        continue                                   # (it's drawn a little off, just as they come back)
                    back.pop(sl); grave.pop(sl, None)
                p = last.get(sl)
                if p and t - p[0] <= 2.5 and step(q, p) > 20 + 60 * (t - p[0]):
                    F = [f for f in far[sl] if t - f[0] <= 1.1]
                    if F and step(q, F[-1]) <= 12 + 60 * (t - F[-1][0]):
                        F.append(q)
                    else:
                        F = [q]
                    far[sl] = F
                    # their number itself read where they were within the last second: hold out for a third reading
                    # (always for a "1", which an edge of the map can look like)
                    own = sl[1] == "1" or any(h == "n" and t - s <= 1 for s, _, _, h in seen[sl][-6:])
                    if len(F) >= (3 if own else 2):
                        t0 = F[0][0]
                        seen[sl] = [s for s in seen[sl] if s[0] < t0] + [(*f, "n") for f in F[:-1]]
                        now[sl] = (q[1], q[2], "n"); far[sl] = []
                        break
                    continue                                   # too far from a moment ago: a misread, unless it's read there again
                now[sl] = (q[1], q[2], "n"); far[sl] = []
                break
        arrows = [list(a) for a in r.get("ar") or [] if not any(abs(a[1] - x) + abs(a[2] - y) <= 14 for x, y in fixed[int(t // 30)])]

        def take(team, x, y):                                  # one arrow accounted for
            near = [a for a in arrows if a[0] == team and a[3] > 0 and abs(a[1] - x) + abs(a[2] - y) <= 22]
            if near:
                min(near, key=lambda a: abs(a[1] - x) + abs(a[2] - y))[3] -= 1
        for sl, (x, y, _) in now.items():                      # arrows the read numbers already account for
            take(0 if sl[0] == "A" else 1, x, y)
        for sl, g in grave.items():                            # and the markers of the dead
            take(0 if sl[0] == "A" else 1, g[1], g[2])
        hidden = [x for x in alive if x not in now and x in last and t - last[x][0] <= 6]
        cand = []
        for sl in hidden:
            team = 0 if sl[0] == "A" else 1; lt, lx, ly = last[sl]
            for i, a in enumerate(arrows):
                d = ((a[1] - lx) ** 2 + (a[2] - ly) ** 2) ** .5
                near = 25 + 70 * (t - lt)
                # someone in a pile a moment ago is still in it, unless their arrow is right there or is clearly an arrow (its
                # facing can be read): while a team waits at its spawn, colors flickering behind the map look like loose arrows
                if seen[sl] and seen[sl][-1][3] == "s" and not (len(a) > 4 and a[4] is not None):
                    near = min(near, 16 + 70 * (t - seen[sl][-1][0]))
                if a[0] == team and a[3] > 0 and d <= near:
                    cand.append((d, sl, i))
        for d, sl, i in sorted(cand):
            if sl not in now and arrows[i][3] > 0:
                arrows[i][3] -= 1; now[sl] = (arrows[i][1], arrows[i][2], "a")
        for sl in hidden:
            if sl in now or t - last[sl][0] > 4:
                continue
            _, lx, ly = last[sl]
            near = [(abs(p[0] - lx) + abs(p[1] - ly), p) for o, p in now.items() if o != sl and p[2] != "s"]
            near = [q for q in near if q[0] <= 24]
            if near:                                           # stay with the player they're stacked on, as that player moves
                p = min(near)[1]
                now[sl] = (p[0], p[1], "s")
        for sl, (x, y, how) in now.items():
            seen[sl].append((t, x, y, how))
            if how != "s":
                last[sl] = (t, x, y)
            else:
                last[sl] = (last[sl][0], x, y)              # a stack keeps the time they were last really seen
    # nobody outruns a sprint: the fastest this map's numbers moved over a second, with room for a wobble
    fast = sorted(step(a, b) / (b[0] - a[0]) for S in seen.values() for N in [[p for p in S if p[3] == "n"]] for a, b in zip(N, N[4:]) if .9 <= b[0] - a[0] <= 1.1)
    if len(fast) >= 50:
        top = 1.35 * fast[int(.99 * len(fast))]
        for sl in slots:
            S = seen[sl]; keep = []; ends = [r["t"] for r, a, b in zip(frames[1:], dead[sl], dead[sl][1:]) if a != b]       # where lives start and end
            for i, p in enumerate(S):
                if p[3] != "n":
                    a = next((q for q in reversed(S[max(0, i - 40):i]) if q[3] == "n"), None); b = next((q for q in S[i + 1:i + 41] if q[3] == "n"), None)
                    if any(q and not any(min(q[0], p[0]) < e <= max(q[0], p[0]) for e in ends) and step(p, q) > 14 + top * abs(q[0] - p[0]) for q in (a, b)):
                        continue
                keep.append(p)
            route, k = [], 0                                        # and then each life as a whole
            for end in ends + [float("inf")]:
                L = []
                while k < len(keep) and keep[k][0] < end:
                    L.append(keep[k]); k += 1
                route += _route(L, top)
            seen[sl] = route
    # short gaps: straight line between two close sightings
    pos: dict[str, list] = {}
    for sl in slots:
        S = seen[sl]; out = []
        have = {p[0] for p in S}
        for a, b in zip(S, S[1:] + [None]):
            out.append(a)
            if b is None:
                continue
            gap = b[0] - a[0]
            if .3 < gap <= 2 and ((b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2) ** .5 <= 25 + 40 * gap:
                for t in alive_t[sl]:
                    if a[0] < t < b[0] and t not in have:
                        f = (t - a[0]) / gap
                        out.append((t, int(round(a[1] + f * (b[1] - a[1]))), int(round(a[2] + f * (b[2] - a[2]))), "i"))
        pos[sl] = sorted(out)
    return pos


def _spot(P: list[tuple], t: float, before: float, after: float) -> list[int] | None:
    """A player's spot at time t: the last one seen up to `before` seconds earlier, or the first up to `after` later."""
    prior = [p for p in P if t - before <= p[0] <= t]
    if prior:
        return [prior[-1][1], prior[-1][2]]
    later = [p for p in P if t < p[0] <= t + after]
    return [later[0][1], later[0][2]] if later else None


def _gun_of(whats: list) -> str | None:
    """What most of a line's readings say killed, or None while none has."""
    c = Counter(w for w in whats if w)
    return c.most_common(1)[0][0] if c else None


def _line_up(L: list[tuple], live: list[dict]) -> list[dict | None]:
    """Which line each of one reading's lines is: a line already going, or None for a new one. L is (row, line), oldest
    first; live is the lines going, oldest first. The feed is a stack (new lines come in at one end and the order never
    changes), so the whole reading is matched at once, in order, by the two names' lengths and what killed. Lines of
    the same length can be up together (one player killing Nomo and Goat), so length alone isn't enough."""
    live = sorted(live, key=lambda tr: tr["n"])
    NEW = 12.5
    def cost(ln, tr):
        if ln[0] != tr["kc"] or ln[2] != tr["vc"]:
            return None
        dk, dv = abs(float(np.median(tr["kw"])) - ln[1]), abs(float(np.median(tr["vw"])) - ln[3])
        if dk > 6 or dv > 6:
            return None
        a, b = ln[6] if len(ln) >= 8 else None, _gun_of(tr["what"])
        if a and b and a != b:
            if (a in GUNS) != (b in GUNS):
                return None                                    # a grenade's or knife's icon is never taken for a gun's
            return dk + dv + 5                                 # a gun can read as a smaller one for a moment
        return dk + dv
    n, m = len(L), len(live)
    # best[i][j]: the cheapest way to place the first i lines on the first j going lines
    best = [[(0.0, None)] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        best[i][0] = (best[i - 1][0][0] + NEW, "new")
    for i in range(n + 1):
        for j in range(1, m + 1):
            opts = [(best[i][j - 1][0] + .01 * j, "skip")]     # not seen this time; the older of two alike goes first
            if i:
                opts.append((best[i - 1][j][0] + NEW - .001 * j, "new"))
                c = cost(L[i - 1][1], live[j - 1])
                if c is not None:
                    opts.append((best[i - 1][j - 1][0] + c, "same"))
            best[i][j] = min(opts, key=lambda o: o[0])
    out: list = [None] * n; i, j = n, m
    while i or j:
        how = best[i][j][1]
        if how == "same":
            out[i - 1] = live[j - 1]; i -= 1; j -= 1
        elif how == "new":
            i -= 1
        else:
            j -= 1
    return out


def _feed_events(frames: list[dict], more: bool = False) -> list[dict]:
    """The kill feed's lines as kills, in order. A line stays up for several seconds and drifts up as newer ones
    arrive, and single readings can be off (gameplay shows through the bar), so every sighting is grouped into the
    line it belongs to: same team colours and the same name widths, seen continuously. Each line becomes one event,
    timed at its first sighting, with its widths taken from its best readings. Lines seen fewer than 3 times are noise.
    Each also says what killed (a vote across its readings), headshot, wallbang, and team_kill: both names in the same
    team colour (a teammate killed them; nobody's kill count goes up for it)."""
    tracks: list[dict] = []
    reads = []
    for r in frames:
        if more:                                             # second_look's extra readings, on their own
            reads += [{"t": t_, "feed": lines} for t_, lines in r.get("feed_more") or []]
            continue
        if r.get("feed_mid"):
            reads.append({"t": r["feed_mid"][0], "feed": r["feed_mid"][1]})
        reads.append(r)
    for ri, r in enumerate(reads):
        L = [(i, ln) for i, ln in enumerate(r.get("feed") or []) if ln is not None][::-1]      # oldest first (the feed is read newest first)
        if not L:
            continue
        live = [tr for tr in tracks if r["t"] - tr["last"] <= 3 and r["t"] - tr["t"] <= 9]
        found = _line_up(L, live)
        for at_, (tr, (i, ln)) in enumerate(zip(found, L)):
            kc, kw, vc, vw, kt, vt = ln[:6]
            what, marks = (ln[6], ln[7]) if len(ln) >= 8 else (None, "")
            if tr is None:
                tr = {"t": r["t"], "last": r["t"], "kc": kc, "vc": vc, "kw": [], "vw": [], "k": [], "v": [], "what": [], "marks": []}
                # its place in the feed, from oldest to newest: just before the next line up that's known, or on top
                up_ = next((q["n"] for q in found[at_ + 1:] if q is not None), None)
                under = max((q["n"] for q in tracks if up_ is None or q["n"] < up_), default=0.0 if up_ is None else up_ - 2)
                tr["n"] = under + 1 if up_ is None else (under + up_) / 2
                found[at_] = tr; tracks.append(tr)
            tr["last"] = r["t"]; tr["kw"].append(kw); tr["vw"].append(vw); tr["k"].append(kt); tr["v"].append(vt)
            tr["what"].append(what); tr["marks"].append(marks)
    out = []
    for tr in tracks:
        n = len(tr["kw"])
        if n < 3:
            continue
        # what killed: the most common reading, if it's most of the readings that saw an icon; a marker counts when
        # it was seen on at least 2 readings (a line caught mid-slide can miss it, never invent it)
        votes = Counter(w for w in tr["what"] if w)
        what = None
        if votes:
            w0, c0 = votes.most_common(1)[0]
            what = w0 if c0 >= 2 and c0 >= .6 * sum(votes.values()) else None
            # an icon's thin parts (the VEL's barrel, the HAN's stock) drop out against a bright background, so a gun
            # can read as a smaller one, never a bigger one: a bigger gun seen steadily wins over a smaller one
            for g in ("HAN 86", "VEL 46", "SANG 9MM"):
                if votes[g] >= 2 and votes[g] >= .3 * sum(votes.values()):
                    if what in GUNS or what is None:
                        what = g
                    break
        # a mark is on nearly every reading of its line (9 in 10); one that slipped in from a line above is on a few
        looked = [x for x in tr["marks"] if x.startswith("!")] or tr["marks"]        # "!": read again, closely (see mark_look)
        marked = lambda c: sum(c in x for x in looked) >= max(1 if looked[0].startswith("!") else 2, .45 * len(looked))  # noqa: E731
        out.append({"t": tr["t"], "kc": tr["kc"], "vc": tr["vc"], "kw": float(np.percentile(tr["kw"], 75)),
                    "vw": float(np.percentile(tr["vw"], 75)), "k": tr["k"], "v": tr["v"], "seen": n,
                    "what": what, "headshot": marked("h"), "wallbang": marked("w"), "n": tr["n"],
                    "team_kill": tr["kc"] == tr["vc"]})
    out.sort(key=lambda e: e["t"])
    # CODCaster sometimes shows the same kill twice, as two identical lines at once. The same killer can't kill the
    # same victim again within 2 seconds (the victim is still respawning), so a matching line that close may be a copy,
    # or a second victim whose name is as long: it's matched after all the others, and only if the scoreboard has a kill left for it.
    for i, e in enumerate(out):
        e["copy"] = any(k["kc"] == e["kc"] and k["vc"] == e["vc"] and abs(k["kw"] - e["kw"]) <= 6 and abs(k["vw"] - e["vw"]) <= 6
                        and e["t"] - k["t"] <= 2 and not k["copy"] for k in out[:i])
    return out


def _name_fit(name: str, width: float, texts: list[str]) -> float:
    """How well a player's name fits a feed name: its length against the width on screen (fixed-width font), plus how
    close the best of its rough readings is."""
    import difflib
    core = re.sub(r"[^A-Za-z0-9_. ]", "", name or "").strip()     # a space takes a character's width on screen too
    off = abs(width / CHAR_W - len(core)) if core else 9
    # a reading counts in proportion to how often it came up (full weight from a quarter of them): one stray frame
    # reading "Goat" among twenty that don't must not make a line Goat's
    cnt = Counter(t for t in texts if t); n = sum(cnt.values())
    sim = max((difflib.SequenceMatcher(None, re.sub(r"\W", "", t.lower()), core.lower()).ratio() * min(1.0, 4 * c / n)
               for t, c in cnt.items()), default=0) if core else 0
    return max(0.0, 1 - off / 1.5) * 1.5 + sim


PHRASES = ["FIRST BLOOD", "LAST ALIVE", "HAS BOMB", "BOMB PLANTED AT A", "BOMB PLANTED AT B", "BOMB DEFUSED",
           "HAS DATA SPIKE", "KILLED THE SPIKE CARRIER", "DATA SPIKE PLANTED", "HARDPOINT AVAILABLE"]


def _banner_events(frames: list[dict], names: dict, mode: str) -> list[dict]:
    """The banner's messages as events: {t, player (slot or None), team (A/B or None), event}. Readings that don't
    match a phrase the game uses are dropped, and a message only counts once while it stays up."""
    import difflib
    norm = lambda x: re.sub(r"[^A-Z0-9]", "", x.upper())  # noqa: E731
    pl = {norm(v): k for k, v in names.items()}
    out, last = [], {}
    for r in frames:
        raw = r.get("banner", "").upper()
        if len(raw) < 6:
            continue
        parts = [p.strip() for p in re.split(r"\s*[-–—~=]+\s*", raw) if p.strip()]
        ev = None
        for p in parts[::-1]:
            m = difflib.get_close_matches(p, PHRASES, 1, .72)
            if m:
                ev = m[0]; break
        if not ev:
            hills = re.sub(r"[^A-Z ]", "", raw).strip()
            if mode == "HP" and len(parts) == 1 and 4 <= len(hills) <= 20 and not re.search(r"CDL|HARDPOINT|HIJACK|DESTROY|HYJACK", hills):
                ev = "HILL: " + hills.title()        # a hill name shows when that hill goes live
            else:
                continue
        if ev.startswith("BOMB PLANTED AT"):          # the site letter is the last character the banner shows
            site = re.search(r"\b([AB])\W*$", raw)
            ev = "BOMB PLANTED AT " + (site[1] if site else ev[-1])
        who = team = None
        if len(parts) > 1:
            first = norm(parts[0])
            if difflib.get_close_matches(first, ["ALPHA", "BRAVO"], 1, .6) or first in ("ALPH", "BRVO"):
                team = "A" if first.startswith("AL") else "B"     # SnD plants and Hijack plants name the team
            else:
                m = difflib.get_close_matches(first, list(pl), 1, .65)
                if m:
                    who = pl[m[0]]; team = who[0]
            if ev == "DATA SPIKE PLANTED" and len(parts) > 2:     # "ALOË - BRAVO - DATA SPIKE PLANTED"
                m = difflib.get_close_matches(first, list(pl), 1, .55)
                who = pl[m[0]] if m else who
                t2 = norm(parts[1])
                team = "A" if t2.startswith("AL") else "B" if t2.startswith("BR") else (who[0] if who else team)
        prev = last.get(ev)
        fill = prev is not None and prev["player"] is None and r["t"] - prev["t"] <= 3   # a name read a moment later
        if prev is not None and r["t"] - prev["seen"] <= 8 and (who is None or who == prev["player"] or fill):
            prev["player"] = prev["player"] or who; prev["team"] = prev["team"] or team; prev["seen"] = r["t"]
            continue                                   # the same message still up (a later reading may fill in the name)
        e = {"t": r["t"], "player": who, "team": team, "event": ev.title(), "seen": r["t"]}
        out.append(e); last[ev] = e
    for e in out:
        e.pop("seen")
    return out


# ---------------------------------------------------------------- the end-of-map scoreboard
def read_board(tail: list[np.ndarray]) -> dict | None:
    """Try the last frames, newest first, for the full end-of-map scoreboard."""
    import cv2
    from cbl import ocr
    for bgr in reversed(tail[::2]):
        ok, png = cv2.imencode(".png", bgr)
        if not ok:
            continue
        try:
            b = ocr.read(png.tobytes())
        except Exception:                          # a frame that only looks like a board mustn't cost the whole reading
            continue
        if b.get("ok") and b.get("rows"):
            return b
    return None


def read_video(path: str, fps: int = FPS, progress=None) -> dict:
    """Everything in one go. Returns build()'s dict plus "raw": the per-frame readings (for checking the reader)."""
    frames, tail, vfps, mini_bg = read_frames(path, fps, progress)
    board = read_board(tail)
    out = build(frames, board)
    if second_look(path, frames, out, fps):
        out = build(frames, board)
    out["minimap"] = {"png": mini_bg, "w": MINI[2] - MINI[0], "h": MINI[3] - MINI[1]}
    out["video"] = os.path.basename(str(path)); out["video_fps"] = vfps; out["raw"] = frames
    out["board"] = slim_board(board)
    return out


def _frame_no(frames: list[dict], t: float, vfps: float) -> int:
    """The number of the video's frame at time t: t times the frame rate, unless the recording's rate isn't steady."""
    if not any("f" in r for r in frames):
        return int(round(t * vfps))
    import bisect
    T = [r["t"] for r in frames]; i = max(0, bisect.bisect_right(T, t) - 1); r = frames[i]
    return int(round(r.get("f", r["t"] * vfps) + (t - r["t"]) * vfps))


def _frame_time(frames: list[dict], idx: int, vfps: float) -> float:
    """The other way round: the time of a frame."""
    if not any("f" in r for r in frames):
        return idx / vfps
    import bisect
    N = [r.get("f", r["t"] * vfps) for r in frames]; i = max(0, bisect.bisect_right(N, idx) - 1)
    return frames[i]["t"] + (idx - N[i]) / vfps


def second_look(path: str, frames: list[dict], built: dict, fps: int = FPS, progress=None) -> int:
    """A second, closer look at the kill feed around every kill that still has no weapon: the video is read again at
    30 frames a second for 1.5 s before to 3.5 s after the kill, so a line that was only up for a moment (just before
    a round ends or the screen cuts away), or only readable on a few frames, gets dozens of chances instead of a few.
    The readings are added to `frames` (as "feed_more" on the frame they follow), so build() uses them and a rebuild
    from the saved reading keeps them. They only fill in weapons: who killed whom stays as the first pass found it. Returns how many kills were looked at."""
    import cv2
    want = [e["t"] for e in built.get("kills") or [] if e.get("killer") and not e.get("team_kill") and not e.get("weapon")]
    if not want or not frames:
        return 0
    spans: list[list[float]] = []
    for t in sorted(want):
        a, b = max(0.0, t - 1.5), t + 3.5
        if spans and a <= spans[-1][1]:
            spans[-1][1] = b
        else:
            spans.append([a, b])
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        return 0
    vfps = cap.get(cv2.CAP_PROP_FPS) or 60
    step = max(1, round(vfps / fps)); half = step // 2 if step >= 2 else 0
    times = [r["t"] for r in frames]
    import bisect
    for n, (a, b) in enumerate(spans):
        i0, i1 = _frame_no(frames, a, vfps), _frame_no(frames, b, vfps)
        cap.set(cv2.CAP_PROP_POS_FRAMES, i0)
        cache: dict = {}
        every = max(1, round(vfps / 30))                      # 30 readings a second
        for idx in range(i0, i1 + 1):
            if idx % step in (0, half) or (idx - i0) % every:  # the first pass already read the first two
                if not cap.grab():
                    break
                continue
            ok, bgr = cap.read()
            if not ok:
                break
            if bgr.shape[1] != W or bgr.shape[0] != H:
                bgr = cv2.resize(bgr, (W, H), interpolation=cv2.INTER_AREA)
            t = round(_frame_time(frames, idx, vfps), 3)
            # only lines naming one player of each team: this is for kills, and over a busy background the extra
            # readings would otherwise turn specks into same-colour lines that look like team kills
            lines = [ln for ln in feed_lines(bgr, cache) if ln and ln[0] != ln[2]]
            if lines:
                k = max(0, bisect.bisect_right(times, t) - 1)
                frames[k].setdefault("feed_more", []).append([t, lines])
        if progress:
            progress(n + 1, len(spans))
    cap.release()
    return len(want)


def mark_look(path: str, frames: list[dict], built: dict, progress=None) -> int:
    """For a video read before the reader could tell a wallbang from a headshot (2026.12.27 and earlier called both a
    headshot): the feed line of every such kill is looked at again on a few of the frames it was read on. What's seen
    goes in the saved reading as that line's marks, with "!" in front (read closely), so rebuilding keeps it. Returns
    how many kills were looked at."""
    import cv2
    want = [e for e in built.get("kills") or [] if e.get("killer") and (e.get("headshot") or e.get("wallbang"))]
    if not want or not frames:
        return 0
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        return 0
    vfps = cap.get(cv2.CAP_PROP_FPS) or 60
    seen = 0
    for n, e in enumerate(sorted(want, key=lambda e: e["t"])):
        # the readings of its line that carry a mark (a kill can be on the feed up to a second before the scoreboard moves)
        at = [(r, ln) for r in frames if e["t"] - 1.5 <= r["t"] <= e["t"] + 7 for ln in r.get("feed") or []
              if ln and len(ln) >= 8 and ln[7] and ln[0] == e["killer"][0] and ln[2] == e["victim"][0]]
        if not at:
            continue
        at = at[:: max(1, len(at) // 8)][:9]                       # spread over the time it was up
        looked = 0; last = None; img = None
        for r, ln in at:
            if r["t"] != last:
                idx = _frame_no(frames, r["t"], vfps)
                now = int(cap.get(cv2.CAP_PROP_POS_FRAMES))
                if not 0 <= idx - now <= 2 * vfps:                 # a jump costs more than playing on a second or two
                    cap.set(cv2.CAP_PROP_POS_FRAMES, idx); now = idx
                while now < idx and cap.grab():
                    now += 1
                ok, img = cap.read(); last = r["t"]
                if not ok:
                    img = None; continue
                if img.shape[1] != W or img.shape[0] != H:
                    img = cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA)
            if img is None:
                continue
            again = [q for q in feed_marks(img) if q[0] == ln[0] and q[2] == ln[2] and abs(q[1] - ln[1]) <= 3 and abs(q[3] - ln[3]) <= 3]
            if len(again) == 1:
                ln[7] = "!" + again[0][4]; looked += 1
        seen += bool(looked)
        if progress:
            progress(n + 1, len(want))
    cap.release()
    return seen


# ── a third look: names by their own picture ─────────────────────────────────────────────────────────────────────────
# Over grain, bright walls or water the feed's letters break up and can't be measured or read, but a name is always
# drawn the same way, so once a video's clear lines have shown what each player's name looks like, a line can be
# recognised by laying those pictures over it. A third of a second of frames is averaged first: the line stands still
# while the game moves behind it, so the background washes out and the names stay.
NAME_PAD = 10                    # how much of the bar around a name its picture keeps
_FEED_TOP = FEED_Y[-1] - 14


def _feed_stacks(cap, vfps: float, a: float, b: float, n: int = 10, frames: list[dict] = ()):
    """(time, picture) for every third of a second of the feed's corner from a to b seconds, each the middle value of
    n frames. frames: the first pass's readings, which know which frame is when if the recording's rate isn't steady."""
    import cv2
    i0 = max(0, int(a * vfps)); slip = 0.0
    if any("f" in r for r in frames):
        i0 = max(0, _frame_no(frames, a, vfps)); slip = max(0.0, a) - i0 / vfps
    cap.set(cv2.CAP_PROP_POS_FRAMES, i0)
    every = max(1, round(vfps / 30)); got: list = []; i = i0; t0 = i / vfps
    while i / vfps + slip <= b:
        if (i - i0) % every:
            if not cap.grab():
                break
            i += 1; continue
        ok, f = cap.read()
        if not ok:
            break
        if f.shape[1] != W or f.shape[0] != H:
            f = cv2.resize(f, (W, H), interpolation=cv2.INTER_AREA)
        if not got:
            t0 = i / vfps
        got.append(f[_FEED_TOP:FEED_Y[0] + 14, FEED_X[0]:FEED_X[1]].copy()); i += 1
        if len(got) == n:
            yield round((t0 + i / vfps) / 2 + slip, 2), np.median(np.stack(got), axis=0).astype(np.uint8)
            got = []


def _feed_ink(pic: np.ndarray) -> np.ndarray:
    """How cyan (above zero) or orange (below) each pixel is against its surroundings; white, grey and black are zero."""
    import cv2
    q = pic.astype(np.float32); s = (q[..., 0] + q[..., 1]) / 2 - q[..., 2]
    return s - cv2.blur(s, (61, 1))


def _ink_spans(band: np.ndarray) -> list[tuple[int, int, str]]:
    cy, orr = _feed_masks(band); xs = np.flatnonzero((cy | orr).any(axis=0))
    if not len(xs) or not 8 <= xs[0] <= 24:
        return []
    sp: list[list[int]] = []
    for x in xs:
        if sp and x - sp[-1][1] <= 18:
            sp[-1][1] = int(x)
        else:
            sp.append([int(x), int(x)])
    return [(a, b, "A" if cy[:, a:b + 1].sum() >= orr[:, a:b + 1].sum() else "B") for a, b in sp if b - a >= 12]


def name_pictures(cap, vfps: float, kills: list[dict], names: dict, per: int = 8, looks: int = 60, frames: list[dict] = ()) -> dict[str, np.ndarray]:
    """What each player's name looks like in this video's feed, learnt from kills whose line was read clearly."""
    ex: dict[str, list] = {s: [] for s in names}
    ks = [e for e in kills if e.get("by") == "feed" and e.get("killer") and e.get("victim") and not e.get("team_kill")]
    for e in ks:
        if looks <= 0 or all(len(v) >= per for v in ex.values()):
            break
        K, V = e["killer"], e["victim"]
        if len(ex[K]) >= per and len(ex[V]) >= per:
            continue
        looks -= 1
        for _, pic in _feed_stacks(cap, vfps, e["t"] + .35, e["t"] + .75, frames=frames):
            ink = _feed_ink(pic)
            for y in FEED_Y:
                y0 = y - _FEED_TOP; sp = _ink_spans(pic[y0 - 11:y0 + 11])
                if len(sp) < 2 or (sp[0][2], sp[-1][2]) != (K[0], V[0]):
                    continue
                ends = ((K, *sp[0][:2]), (V, *sp[-1][:2]))
                if any(_name_fit(names[w], x1 - x0, []) < .7 for w, x0, x1 in ends):
                    continue
                for w, x0, x1 in ends:
                    if x0 >= NAME_PAD and x1 + NAME_PAD < ink.shape[1]:
                        ex[w].append(ink[y0 - 11:y0 + 11, x0 - NAME_PAD:x1 + NAME_PAD + 1].copy())
                break
            break
    out = {}
    for who, L in ex.items():
        if len(L) < 2:                       # one example could be a misread line
            continue
        w = int(np.median([q.shape[1] for q in L])); acc = np.zeros((22, w), np.float32); n = 0
        for q in L:
            if abs(q.shape[1] - w) > 3:
                continue
            q = np.pad(q, ((3, 3), (4, 4 + max(0, w - q.shape[1]))), mode="edge"); best = None
            for dy in range(7):
                for dx in range(9):
                    z = q[dy:dy + 22, dx:dx + w]
                    if z.shape != (22, w):
                        continue
                    sc = (float((z * acc).sum() / (np.linalg.norm(z) * np.linalg.norm(acc) + 1e-6)) if n
                          else -(abs(dy - 3) + abs(dx - 4)))
                    if best is None or sc > best[0]:
                        best = (sc, z)
            if best and (not n or best[0] > .25):
                acc += best[1] / (np.linalg.norm(best[1]) + 1e-6); n += 1
        if n >= 2:
            out[who] = (acc / n).astype(np.float32)
    return out


def _named_line(pic: np.ndarray, ink: np.ndarray, y: int, pics: dict) -> tuple | None:
    """(killer, victim, how well both names match 0-1, what killed) for one line of the feed, or None."""
    import cv2
    y0 = y - _FEED_TOP; b = ink[max(0, y0 - 14):y0 + 14]; pairs = []
    for k, t in pics.items():
        x = 14 - NAME_PAD - 4
        z = b[:, x:x + t.shape[1] + 12]
        if z.shape[0] < 22 or z.shape[1] < t.shape[1]:
            continue
        r = cv2.matchTemplate(z, t, cv2.TM_CCOEFF_NORMED); kc = float(r.max())
        if kc < .3:
            continue
        xe = x + int(np.unravel_index(r.argmax(), r.shape)[1]) + t.shape[1] - NAME_PAD      # where the killer's name ends
        for v, tv in pics.items():
            if v[0] == k[0]:
                continue
            z2 = b[:, xe + 8:xe + 150 + tv.shape[1]]
            if z2.shape[1] < tv.shape[1]:
                continue
            r2 = cv2.matchTemplate(z2, tv, cv2.TM_CCOEFF_NORMED); vc = float(r2.max())
            xs = xe + 8 + int(np.unravel_index(r2.argmax(), r2.shape)[1]) + NAME_PAD
            pairs.append((.5 * min(kc, vc) + .25 * (kc + vc), k, v, xe, xs))
    pairs.sort(reverse=True)
    if not pairs or pairs[0][0] < .45 or (len(pairs) > 1 and pairs[0][0] - pairs[1][0] < .05):
        return None
    sc, k, v, xe, xs = pairs[0]
    band = pic[y0 - 11:y0 + 11]
    what, _ = feed_icon(_icon_groups(band, np.zeros(band.shape[:2], bool), xe + 4, xs - 4))
    return k, v, sc, what


def third_look(path: str, frames: list[dict], built: dict, progress=None) -> int:
    """Kills matched by timing alone, or still without a weapon, looked up in the feed by the players' names' own
    pictures (above). What is found is added to `frames` (as "feed_names") for build() to use, and a rebuild from the
    saved reading keeps it. Returns how many kills were looked at."""
    import bisect
    import cv2
    want = [e for e in built.get("kills") or [] if e.get("killer") and e.get("victim") and not e.get("team_kill")
            and (e.get("by") in ("timing", "scoreboard") or not e.get("weapon"))]
    if not want or not frames:
        return 0
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        return 0
    vfps = cap.get(cv2.CAP_PROP_FPS) or 60
    try:
        pics = name_pictures(cap, vfps, built["kills"], built["players"], frames=frames)
        times = [r["t"] for r in frames]
        for n, e in enumerate(want):
            if e["killer"] in pics and e["victim"] in pics:
                hits = []
                for t, pic in _feed_stacks(cap, vfps, e["t"] - .7, e["t"] + 4.5, frames=frames):
                    ink = _feed_ink(pic)
                    hits += [(t, *h) for h in (_named_line(pic, ink, y, pics) for y in FEED_Y) if h]
                k = max(0, bisect.bisect_right(times, e["t"]) - 1)
                for pr in {(h[1], h[2]) for h in hits}:
                    hs = [h for h in hits if (h[1], h[2]) == pr]
                    guns = Counter(h[4] for h in hs if h[4]).most_common(1)
                    frames[k].setdefault("feed_names", []).append(
                        [round(min(h[0] for h in hs), 2), *pr, len({h[0] for h in hs}), round(max(h[3] for h in hs), 2),
                         guns[0][0] if guns and guns[0][1] >= 2 else None])
            if progress:
                progress(n + 1, len(want))
    finally:
        cap.release()
    return len(want)


def slim_board(board: dict | None) -> dict | None:
    """The scoreboard reading without its pictures, small enough to save with the results (so they can be rebuilt)."""
    if not board:
        return None
    keep = {k: board.get(k) for k in ("ok", "mode", "map", "score", "game_time", "final")}
    keep["rows"] = [{k: r.get(k) for k in ("team", "slot", "name", "stats")} for r in board.get("rows", [])]
    return keep