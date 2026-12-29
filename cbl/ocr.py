"""Read a CDL caster scoreboard (Codcaster) screenshot.

    from cbl import ocr
    if ocr.available():
        board = ocr.read(image_bytes, known_maps=["Silkworm", ...])

The board is found by its two team lines (cyan under Alpha, orange under Bravo), so the screenshot can be any size
or crop as long as the whole scoreboard is in it. Its numbers are read by the shape of their digits (_by_shape); names,
map and mode are words, which Tesseract reads, and it also gets any number the shapes can't settle: then its own
confidence counts, and a second reading with different image settings when it's unsure. The two big scores are also
settled by the rest of the board (_settle_score). Every number is checked: its form (a time has a colon, damage is
digits) and the math between columns (non-traded kills can't exceed kills; in SnD kills/round must equal kills /
rounds). Anything that fails is returned in the row's `flags`, with the reason, so the app can highlight it for a person
to check. Hardpoint, Search and Destroy and Hijack are supported.
"""
from __future__ import annotations

import difflib
import math
import os
import re
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

# board column -> app stat. "kd" becomes kills + deaths; times become seconds.
COLUMNS = {
    "HP": ["kd", "assists", "non_traded_kills", "highest_streak", "damage", "hill_time", "avg_hill_time", "objective_kills",
           "contested_hill_time", "kills_per_hill", "dmg_per_hill"],
    "SND": ["kd", "assists", "non_traded_kills", "highest_streak", "damage", "bombs_planted", "bombs_defused", "first_bloods",
            "first_deaths", "kills_per_round", "dmg_per_round"],
    "HJ": ["kd", "assists", "non_traded_kills", "highest_streak", "damage", "data_uploaded", "hj_plants", "dunks", "remote_plants",
           "passes", "interceptions"],
}
TIMES = {"hill_time", "avg_hill_time", "contested_hill_time"}
RATIOS = {"kills_per_hill", "dmg_per_hill", "kills_per_round", "dmg_per_round"}
SUPPORTED = set(COLUMNS)

# Layout, measured on a 1920x1080 frame. Positions are stored relative to the team line, so other sizes scale.
_L0, _L1 = 196, 1826                                   # left / right end of the team lines
_XC = [723, 829, 935, 1041, 1147, 1276, 1376, 1476, 1576, 1676, 1776]   # column centres
_ROW0, _PITCH, _HALF = 34, 60, 24                      # first row centre below the line, row spacing, half row height
_CONF_OK = 80                                          # Tesseract confidence at or above this needs no second reading

# Each Tesseract run is a separate program using about 35 MB. The free Streamlit server has about 1 GB, so the whole
# app runs at most this many at once, however many people upload together; extra uploads wait their turn.
_SLOTS = threading.BoundedSemaphore(4)
os.environ.setdefault("OMP_THREAD_LIMIT", "1")   # one CPU thread per run, so runs don't fight over the server's CPUs

_TESS_PLACES = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
    "/usr/bin/tesseract", "/usr/local/bin/tesseract", "/opt/homebrew/bin/tesseract",
]


@lru_cache(maxsize=1)
def tesseract_cmd() -> str | None:
    found = shutil.which("tesseract")
    if found:
        return found
    return next((p for p in _TESS_PLACES if os.path.isfile(p)), None)


@lru_cache(maxsize=1)
def available() -> bool:
    """True when Tesseract and the Python packages are installed. The app hides the feature otherwise."""
    try:
        import cv2  # noqa: F401
        import numpy  # noqa: F401
        import pytesseract
    except Exception:
        return False
    cmd = tesseract_cmd()
    if not cmd:
        return False
    pytesseract.pytesseract.tesseract_cmd = cmd
    try:
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- low-level reading
def _prep(c, scale, mode="otsu"):
    import cv2
    import numpy as np
    if c.size == 0 or min(c.shape[:2]) * scale < 2:                 # nothing there to read: a blank page
        return np.full((60, 60), 255, np.uint8)
    g = cv2.cvtColor(c, cv2.COLOR_BGR2GRAY) if c.ndim == 3 else c
    g = cv2.resize(g, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC if scale > 1 else cv2.INTER_AREA)
    if scale > 1:
        g = cv2.GaussianBlur(g, (3, 3), 0)
    if mode == "otsu":
        _, t = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    else:
        _, t = cv2.threshold(g, 120, 255, cv2.THRESH_BINARY_INV)
    return cv2.copyMakeBorder(t, 24, 24, 24, 24, cv2.BORDER_CONSTANT, value=255)


def _text(img, cfg) -> str:
    import pytesseract
    with _SLOTS:
        return pytesseract.image_to_string(img, config=cfg).strip()


def _text_conf(img, cfg) -> tuple[str, float]:
    import pytesseract
    with _SLOTS:
        d = pytesseract.image_to_data(img, config=cfg, output_type=pytesseract.Output.DICT)
    words = [(w, float(c)) for w, c in zip(d["text"], d["conf"]) if str(w).strip()]
    if not words:
        return "", 0.0
    return "".join(w for w, _ in words), min(c for _, c in words)


_WL = {"kd": "0123456789/", "time": "0123456789:", "ratio": "0123456789.", "int": "0123456789"}
_SHAPE = {"kd": r"\d{1,3}/\d{1,3}", "time": r"\d{1,2}:[0-5]\d", "ratio": r"\d{1,4}\.\d\d", "int": r"\d{1,5}"}


def _kind(col):
    return "kd" if col == "kd" else "time" if col in TIMES else "ratio" if col in RATIOS else "int"


# ---------------------------------------------------------------- the board's own digits
# The game draws every number on the board in one font, so its characters can be recognised by shape instead of read as
# text: cbl/board_digits.npz holds what each one looks like, averaged over thousands read from end boards. It's exact,
# it's instant, and it says when a character isn't one it knows (another game's board, a blurry picture); only those
# cells go on to Tesseract. "big" is the font of the two scores, "time" that of the total game time.
_SHAPES = Path(__file__).with_name("board_digits.npz")
_GOOD, _CLEAR = 0.80, 0.05                             # how alike a character has to be, and how much more than the runner-up


@lru_cache(maxsize=4)
def _font(which: str = ""):
    import numpy as np
    if not _SHAPES.exists():
        return None
    z = np.load(_SHAPES)
    return str(z[which + "chars"]), z[which + "mat"].astype(np.float32), z[which + "dims"].astype(np.float32)


def _glyphs(g, k, least, tall=0.0):
    """The characters in a gray crop, left to right: [(picture, width, height)], sizes in 1080p pixels. k: how much to
    enlarge it, to three times its 1080p size. least: pixels a speck needs to count; tall: the height it needs."""
    import cv2
    import numpy as np
    g = cv2.resize(g, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC if k > 1 else cv2.INTER_AREA)
    lo, hi = float(np.percentile(g, 20)), float(g.max())
    if hi - lo < 60:
        return []
    m = (g > (lo + hi) / 2).astype(np.uint8)
    _, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    b = sorted([int(v) for v in q[:4]] + [i] for i, q in enumerate(st)
               if i and q[4] >= least and q[3] > tall and q[0] > 0 and q[0] + q[2] < g.shape[1])
    out = []
    for q in b:
        o = out[-1] if out else None
        if o and q[3] < 24 and o[3] < 24 and abs(q[0] + q[2] / 2 - o[0] - o[2] / 2) < 6:      # the two dots of a colon
            x, y = min(o[0], q[0]), min(o[1], q[1])
            out[-1] = [x, y, max(o[0] + o[2], q[0] + q[2]) - x, max(o[1] + o[3], q[1] + q[3]) - y, None]
        else:
            out.append(q)
    res = []
    for x, y, w, h, i in out:
        z = np.clip((g[y:y + h, x:x + w].astype(np.float32) - lo) / (hi - lo), 0, 1)
        if i is not None:                                   # without a neighbour that leans into its box
            z = z * cv2.dilate((lab[y:y + h, x:x + w] == i).astype(np.uint8), np.ones((3, 3), np.uint8))
        f = cv2.GaussianBlur(cv2.resize(z, (16, 24), interpolation=cv2.INTER_AREA), (3, 3), 0)
        f = f - f.mean()
        res.append(((f / (np.linalg.norm(f) + 1e-6)).reshape(-1), w / 3, h / 3))
    return res


def _by_shape(glyphs, which: str = "") -> str | None:
    """The text those characters spell, or None as soon as one isn't clearly one of the font's."""
    import numpy as np
    font = _font(which)
    if not glyphs or font is None:
        return None
    chars, mat, dims = font
    out = ""
    for f, w, h in glyphs:
        sc = mat @ f - 0.04 * np.abs(dims[:, 0] - w) - (0 if which else 0.06 * np.abs(dims[:, 1] - h))
        i = int(sc.argmax())
        if sc[i] < _GOOD or sc[i] - np.partition(sc, -2)[-2] < _CLEAR:
            return None
        out += chars[i]
    return out


def _cell(c, kind, scale, s=1.0):
    """Read one cell. Returns (text, problem or None). By shape first; Tesseract, twice, for what that can't settle."""
    import cv2
    t = _by_shape(_glyphs(cv2.cvtColor(c, cv2.COLOR_BGR2GRAY), 3 / s, 20))
    if t and re.fullmatch(_SHAPE[kind], t):
        return t, None
    cfg = f"--psm 7 -c tessedit_char_whitelist={_WL[kind]}"
    t1, conf = _text_conf(_prep(c, scale), cfg)
    ok1 = re.fullmatch(_SHAPE[kind], t1) is not None
    if ok1 and conf >= _CONF_OK:
        return t1, None
    t2 = _text(_prep(c, scale * 1.5, "fixed"), cfg)
    ok2 = re.fullmatch(_SHAPE[kind], t2) is not None
    if ok1 and t1 == t2:
        return t1, None
    if ok1 and ok2:
        return t1, f"two readings disagree ({t1} or {t2})"
    if ok1:
        return t1, "faint, worth a look"
    if ok2:
        return t2, "faint, worth a look"
    return None, "couldn't read it"


# ---------------------------------------------------------------- the two big scores
_BIG = "--psm 7 -c tessedit_char_whitelist=0123456789"
_MAX_SCORE = {"HP": 250, "SND": 6}                       # no score on the board can be higher (Hijack's can pass 300)
_BIG_LOOKS = [(34, "grey"), (20, "grey"), (34, "fixed"), (34, "otsu"), (20, "otsu")]   # (digit height in pixels, treatment)


def _big_digits(c, s):
    """The big digits in a score crop: (the crop cut tight around them, how many there are, their height), or None.
    They're found as shapes of a digit's size, all on one line, so the clock's corner or a mouse pointer poking into
    the crop is left out, and the count says how long the score has to be: a reading that drops a thin 1 is caught."""
    import cv2
    import numpy as np
    g = cv2.cvtColor(c, cv2.COLOR_BGR2GRAY)
    _, m = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    _, _, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    b = [tuple(int(v) for v in q[:4]) for q in st[1:]]
    b = [(x, y, w, h) for x, y, w, h in b if 18 * s <= h <= 45 * s and w <= 30 * s and x > 1 and x + w < g.shape[1] - 1]
    if not b:
        return None
    top, tall = float(np.median([q[1] for q in b])), float(np.median([q[3] for q in b]))
    b = [q for q in b if abs(q[1] - top) <= 5 * s + 1 and abs(q[3] - tall) <= 5 * s + 1]
    if not 1 <= len(b) <= 3:
        return None
    pad = max(2, round(4 * s))
    x0, x1 = min(q[0] for q in b) - pad, max(q[0] + q[2] for q in b) + pad
    y0, y1 = min(q[1] for q in b) - pad, max(q[1] + q[3] for q in b) + pad
    return g[max(y0, 0):y1, max(x0, 0):x1], len(b), tall


def _big_look(g, tall, want, how) -> str:
    import cv2
    k = want / tall
    z = cv2.resize(g, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC if k > 1 else cv2.INTER_AREA)
    if how == "otsu":
        _, z = cv2.threshold(z, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    elif how == "fixed":
        _, z = cv2.threshold(z, 120, 255, cv2.THRESH_BINARY_INV)
    else:
        z = 255 - z
    return _text(cv2.copyMakeBorder(z, 24, 24, 24, 24, cv2.BORDER_CONSTANT, value=255), _BIG)


def _big_score(c, s, mode) -> tuple[int | None, list[int], str | None]:
    """Read one of the two big scores: (value, every reading that could be it, best first; what's unsure, or None).
    Three looks at it; if they agree, and have as many digits as there are on the board, that's the score. Otherwise two
    more, and the reading most of them give wins."""
    from collections import Counter
    top = _MAX_SCORE.get(mode, 999)
    cut = _big_digits(c, s)
    if cut is None:                                       # digits not found as shapes (a tiny or blurred picture): the plain way
        got = [_text(_prep(c, .5 / s, "fixed"), _BIG), _text(_prep(c, .75 / s), _BIG)]
        n = max((len(t) for t in got if t.isdigit()), default=0)
    else:
        g, n, tall = cut
        t = _by_shape(_glyphs(g, 51 / tall, 20, 35), "big_")
        if t and len(t) == n and int(t) <= top:
            return int(t), [int(t)], None
        got = [_big_look(g, tall, *look) for look in _BIG_LOOKS[:3]]
        if not (got[0] == got[1] == got[2] and got[0].isdigit() and len(got[0]) == n and int(got[0]) <= top):
            got += [_big_look(g, tall, *look) for look in _BIG_LOOKS[3:]]
    fits = Counter(int(t) for t in got if t.isdigit() and len(t) == n and int(t) <= top)
    rest = [int(t) for t in got if t.isdigit() and int(t) <= top and int(t) not in fits]
    order = [v for v, _ in fits.most_common()] + list(dict.fromkeys(rest))
    if not order:
        return None, [], "couldn't read the score"
    if not fits or fits.most_common(1)[0][1] * 2 <= len(got):
        return order[0], order, "the readings disagree (" + " or ".join(str(v) for v in order[:3]) + ")" if len(order) > 1 else "faint, worth a look"
    return order[0], order, None


# ---------------------------------------------------------------- the board
NOT_FOUND = ("Couldn't find the scoreboard in this picture. Use a screenshot of the full Codcaster scoreboard (the Alpha and Bravo "
             "tables, with the map name above them).")


def _find_line(img, colour):
    import cv2
    import numpy as np
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, sat, val = (hsv[:, :, i].astype(int) for i in range(3))
    hue = (h >= 80) & (h <= 112) if colour == "cyan" else (h <= 15) | (h >= 172)    # cyan or blue (BO7) / orange or red (BO7)
    mask = hue & (sat > 110) & (val > 110)
    per_row = mask.sum(axis=1)
    y = int(np.argmax(per_row))
    if per_row[y] < img.shape[1] * 0.3:
        return None
    xs = np.where(mask[y])[0]
    return y, int(xs.min()), int(xs.max())


def _squared_up(img):
    """The board as it would look on a plain 1920x1080 screenshot, taken out of a harder picture: tilted, a photo of a screen
    at an angle, a phone's screenshot with the video small or dimmed on it. The two team lines say where it is: their four
    ends are pulled to where a screenshot has them, then the writing is brought up to full white. None without the lines."""
    import cv2
    import numpy as np
    k = 1600 / img.shape[1]
    sm = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC) if abs(k - 1) > .02 else img
    k = sm.shape[1] / img.shape[1]
    hsv = cv2.cvtColor(sm, cv2.COLOR_BGR2HSV); h, sat, val = cv2.split(hsv)
    long = []
    for hue in ((h >= 80) & (h <= 112), (h <= 15) | (h >= 170)):
        m = (hue & (sat > 80) & (val > 60)).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((1, 25), np.uint8))                  # only what runs along a line
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 45), np.uint8))
        _, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
        bits = []
        for i in range(1, len(st)):
            x, y, w, hh, n = (int(v) for v in st[i])
            if w < sm.shape[1] * .07 or n > w * 14 or hh > w * .16 + 14:
                continue
            ys, xs = np.nonzero(lab[y:y + hh, x:x + w] == i)
            a, b = np.polyfit(xs + x, ys + y, 1)
            if np.abs(ys + y - a * (xs + x) - b).mean() < 5:
                bits.append((w, x, x + w - 1, a, b))
        found = []
        for w, x0, x1, a, b in sorted(bits, reverse=True)[:12]:                               # one line, though something may cover part of it
            on = [q for q in bits if max(abs(a * q[1] + b - q[3] * q[1] - q[4]), abs(a * q[2] + b - q[3] * q[2] - q[4])) < 5 + .012 * abs(q[1] - x0)]
            lo, hi = min(on, key=lambda q: q[1]), max(on, key=lambda q: q[2])
            if hi[2] - lo[1] >= sm.shape[1] * .25 and sum(q[0] for q in on) >= .5 * (hi[2] - lo[1]):
                found.append(((lo[1], lo[3] * lo[1] + lo[4]), (hi[2], hi[3] * hi[2] + hi[4]), hi[2] - lo[1]))
        long.append(found)
    best = None
    for (a0, a1, wa) in long[0]:
        for (b0, b1, wb) in long[1]:
            w, down = (wa + wb) / 2, ((b0[1] + b1[1]) - (a0[1] + a1[1])) / 2
            if .8 < wa / wb < 1.25 and .17 < down / w < .29 and abs((a0[0] + a1[0]) - (b0[0] + b1[0])) / 2 < .12 * w and (best is None or w > best[0]):
                best = (w, np.float32([a0, a1, b0, b1]) / k)
    if best is None:
        return None
    flat = cv2.warpPerspective(img, cv2.getPerspectiveTransform(best[1], np.float32([(_L0, 312), (_L1, 312), (_L0, 672), (_L1, 672)])), (1920, 1080), flags=cv2.INTER_CUBIC)
    g = cv2.cvtColor(flat, cv2.COLOR_BGR2GRAY)
    cells = [g[312 + d + _ROW0 + k * _PITCH - 20:312 + d + _ROW0 + k * _PITCH + 20, x - 40:x + 40] for d in (0, 360) for k in range(3) for x in _XC]
    lo, hi = float(np.median([np.median(c) for c in cells])), float(np.median([c.max() for c in cells]))     # the ground and the writing
    if hi - lo > 25 and (hi < 215 or lo > 60):
        flat = np.clip((flat.astype(np.float32) - lo * .8) * (245 / (hi - lo * .8)), 0, 255).astype(np.uint8)
    return flat


def _secs(t):
    m = re.fullmatch(r"(\d+):(\d\d)", t or "")
    return int(m[1]) * 60 + int(m[2]) if m else None


def _match_map(raw: str, known: list[str]) -> str:
    if not raw:
        return ""
    by = {k.lower(): k for k in known}
    if raw.lower() in by:
        return by[raw.lower()]
    close = difflib.get_close_matches(raw.lower(), list(by), n=1, cutoff=0.6)
    return by[close[0]] if close else raw.title()


def read(image: bytes, known_maps: list[str] | tuple = ()) -> dict:
    """Read a scoreboard. Returns a dict (all plain types, safe for session state):

    ok, error, mode (HP/SND/HJ/?), map, score [a, b] (Alpha, Bravo; None if unreadable), game_time (sec),
    final (False on a mid-game board), warnings [str], header_flags {field: reason},
    rows [{team: alpha|bravo, slot, name, stats {app stat: value}, flags {app stat: reason}, crop (png bytes)}]
    """
    import cv2
    import numpy as np
    if not available():
        return {"ok": False, "error": "Tesseract isn't installed on this computer."}
    img = cv2.imdecode(np.frombuffer(image, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return {"ok": False, "error": "That file isn't an image the reader can open. Use a PNG or JPG."}
    out = _read(img, known_maps)
    if _holes(out):                                   # not found, or numbers missing: once more with the board squared up
        flat = _squared_up(img)
        if flat is not None:
            again = _read(flat, known_maps)
            if _holes(again) < _holes(out):
                again["warnings"].append("This picture was tilted, small or dim, so it was straightened first. Check the numbers "
                                         "against it, or use a full-size screenshot.")
                return again
    return out


def _holes(b: dict) -> int:
    """How much of a board didn't get read."""
    if not b.get("ok") or not b.get("rows"):
        return 1000
    return (sum(v is None for r in b["rows"] for v in r["stats"].values()) + 3 * sum(v is None for v in b["score"]) + (b["game_time"] is None)
            + 12 * abs(sum(1 if r["team"] == "alpha" else -1 for r in b["rows"])))


def _read(img, known_maps) -> dict:
    import cv2
    import numpy as np
    a, b = _find_line(img, "cyan"), _find_line(img, "orange")
    if not a or not b or b[0] <= a[0]:
        return {"ok": False, "error": NOT_FOUND}
    ya, yb = a[0], b[0]
    x0, x1 = min(a[1], b[1]), max(a[2], b[2])          # the line ends; take the wider of the two (a skull icon can clip one)
    s = (x1 - x0) / (_L1 - _L0)                      # size compared with a 1920x1080 frame
    if not .2 < s < 5 or not .7 < (yb - ya) / s / 360 < 1.35:          # the lines are always 360 pixels apart there: these are something else
        return {"ok": False, "error": NOT_FOUND}
    cs = 2 / s                                       # upscale so small text is read at the same size

    def X(x):
        return int(x0 + (x - _L0) / (_L1 - _L0) * (x1 - x0))

    def crop(y0, y1, xl, xr):
        return img[max(int(y0), 0):max(int(y1), 1), max(X(xl), 0):max(X(xr), 1)]

    # header: mode / map / total game time, the two big scores, and the streak label (Highest = final, Current = mid-game)
    hdr = _text(_prep(crop(ya - 260 * s, ya - 130 * s, 222, 700), cs), "--psm 6")
    up = hdr.upper()
    mode = "SND" if "SEARCH" in up else "HP" if "HARD" in up else "HJ" if "HIJACK" in up else "?"
    lines = [ln.strip() for ln in hdr.splitlines() if ln.strip()]
    raw_map = re.sub(r"[^A-Za-z0-9 ]", "", lines[1]).strip() if len(lines) > 1 else ""
    gt = re.search(r"(\d{1,2}:\d\d)\s*$", lines[2] if len(lines) > 2 else hdr)
    # the game time is read by shape too (Tesseract could take 5:34 for 9:34 without a doubt in its voice); when the shapes
    # can't settle it, Tesseract looks at the time alone as well, and the two have to agree
    clock = crop(ya - 170 * s, ya - 138 * s, 420, 520)
    gt, look, doubt = gt.group(1) if gt else None, _by_shape(_glyphs(cv2.cvtColor(clock, cv2.COLOR_BGR2GRAY), 3 / s, 20), "time_") if clock.size else None, None
    if look and re.fullmatch(_SHAPE["time"], look):
        gt = look
    elif clock.size:
        again = _text(_prep(clock, cs * 1.5), f"--psm 7 -c tessedit_char_whitelist={_WL['time']}")
        if re.fullmatch(_SHAPE["time"], again) and again != gt:
            gt, doubt = gt or again, f"two readings disagree ({gt} or {again})" if gt else "faint, worth a look"
    out = {"ok": True, "error": None, "mode": mode, "map": _match_map(raw_map, list(known_maps)),
           "game_time": _secs(gt) if gt else None, "warnings": [], "header_flags": {"game_time": doubt} if doubt else {}, "rows": []}
    lbl = _text(_prep(crop(ya - 45 * s, ya - 5 * s, 990, 1095), cs), "--psm 6").upper()
    out["final"] = "CURRENT" not in lbl
    if mode == "?":   # header unreadable: the column headings still tell Hardpoint (Hill Time) from SnD (Bombs Planted)
        col6 = _text(_prep(crop(ya - 45 * s, ya - 5 * s, 1215, 1340), cs), "--psm 6").upper()
        mode = out["mode"] = ("HP" if "HILL" in col6 else "SND" if "BOMB" in col6 else "HJ" if "DATA" in col6 or "UPLOAD" in col6 else "?")
    if mode == "?":   # nor can the headings: the numbers do. Only Hardpoint has a time in the sixth column, and Hijack no decimals in the tenth
        see = lambda i: [[(w, h) for _, w, h in q] for yl in (ya, yb) for k in range(3)  # noqa: E731
                         for c in [crop(yl + (_ROW0 + k * _PITCH - _HALF) * s, yl + (_ROW0 + k * _PITCH + _HALF) * s, _XC[i] - 52, _XC[i] + 52)]
                         if c.size for q in [_glyphs(cv2.cvtColor(c, cv2.COLOR_BGR2GRAY), 3 / s, 20)] if q]
        six, ten = see(5), see(9)
        if len(six) >= 2 and len(ten) >= 2:
            colon, dot = sum(any(w < 5.5 and 9 < h < 15.5 for w, h in q) for q in six), sum(any(w < 5.5 and h < 5.5 for w, h in q) for q in ten)
            mode = out["mode"] = "HP" if colon * 2 > len(six) else "SND" if dot * 2 > len(ten) else "HJ"
    big = [_big_score(crop(ya - 270 * s, ya - 202 * s, xc - 60, xc + 60), s, mode) for xc in (852, 1067)]
    score = out["score"] = [v for v, _, _ in big]
    if s < 0.6:
        out["warnings"].append("This picture is small or low quality, so misreads are more likely. Check every number, "
                               "or use a full-size screenshot (VLC's Take Snapshot).")
    if mode not in SUPPORTED:
        out["ok"] = False
        out["error"] = "Couldn't tell which mode this is. The reader knows Hardpoint, Search and Destroy and Hijack."
        return out
    if out["game_time"] is None:
        out["header_flags"]["game_time"] = "couldn't read the total game time"
    if not out["final"]:
        out["warnings"].append("This looks like a mid-game scoreboard (the streak column says Current Streak). "
                               "Use the one from the end of the map.")
    cols = COLUMNS[mode]

    def team_rows(yline, team):
        found = []
        for k in range(4):
            yc = yline + (_ROW0 + k * _PITCH) * s
            strip = crop(yc - _HALF * s, yc + _HALF * s, 700, 1820)
            if strip.size == 0 or (cv2.cvtColor(strip, cv2.COLOR_BGR2GRAY) > 170).sum() < 40 * s:
                break
            found.append((k, yc))

        def one(arg):
            k, yc = arg
            y0, y1 = yc - _HALF * s, yc + _HALF * s
            name = re.sub(r"\s+", " ", _text(_prep(crop(y0, y1, 318, 668), cs), "--psm 7")).strip()   # BO7 names can have spaces
            stats, flags, raw = {}, {}, {}
            for col, xc in zip(cols, _XC):
                t, prob = _cell(crop(y0, y1, xc - 52, xc + 52), _kind(col), cs, s)
                raw[col] = t
                if col == "kd":
                    kd = re.fullmatch(r"(\d+)/(\d+)", t or "")
                    stats["kills"], stats["deaths"] = (int(kd[1]), int(kd[2])) if kd else (None, None)
                    if prob:
                        flags["kills"] = flags["deaths"] = prob
                    continue
                if t is None:
                    stats[col] = None
                elif col in TIMES:
                    stats[col] = _secs(t)
                elif col in RATIOS:
                    stats[col] = float(t)
                else:
                    stats[col] = int(t)
                if prob:
                    flags[col] = prob
            # the row as two stacked halves (name to damage, then the mode stats), so it stays readable on a phone
            ys0, ys1 = max(int(yc - 28 * s), 0), int(yc + 28 * s)
            left, right = img[ys0:ys1, max(X(312), 0):X(1205)], img[ys0:ys1, X(1205):x1]
            pad = np.zeros((right.shape[0], max(left.shape[1] - right.shape[1], 0), 3), np.uint8)
            right = np.hstack([right, pad])[:, :left.shape[1]]
            ok, png = cv2.imencode(".png", np.vstack([left, right]))
            return {"team": team, "slot": k + 1, "name": name, "stats": stats, "flags": flags, "raw": raw,
                    "crop": png.tobytes() if ok else None}

        def ghost(row, yc):
            """Something else on the screen where a row would be (a phone's buttons, subtitles): not a number read, and hardly a
            cell with anything of a number's size in it."""
            if any(v is not None for v in row["stats"].values()):
                return False
            cells = [crop(yc - _HALF * s, yc + _HALF * s, xc - 52, xc + 52) for xc in _XC]
            return sum(any(12 < h < 22 for _, _, h in _glyphs(cv2.cvtColor(c, cv2.COLOR_BGR2GRAY), 3 / s, 20)) for c in cells if c.size) <= 4

        with ThreadPoolExecutor(6) as ex:
            rows = list(ex.map(one, found))
        while len(rows) > 1 and ghost(rows[-1], found[len(rows) - 1][1]):
            rows.pop()
        return rows

    out["rows"] = team_rows(ya, "alpha") + team_rows(yb, "bravo")
    _settle_score(out, big)
    _check(out)
    return out


def _settle_score(b: dict, big) -> None:
    """The rest of the board knows the score too, so an unsure or impossible reading is settled by it. Hijack: a team's
    score is its players' data uploaded added up. Search and Destroy: kills and damage per round give how many rounds were
    played. Only a number that was one of the readings is taken, so two things have to agree before anything changes."""
    score, unsure = b["score"], [why for _, _, why in big]
    if b["mode"] == "HJ":
        for i, team in enumerate(("alpha", "bravo")):
            vals = [r["stats"].get("data_uploaded") for r in b["rows"] if r["team"] == team]
            if vals and None not in vals and (sum(vals) == score[i] or sum(vals) in big[i][1]):
                score[i], unsure[i] = sum(vals), None
    elif b["mode"] == "SND" and b["rows"]:
        fit = [n for n in range(1, 14) if all(_trunc_ok(r["stats"].get("kills_per_round"), r["stats"].get("kills"), n)
                                              and _trunc_ok(r["stats"].get("dmg_per_round"), r["stats"].get("damage"), n) for r in b["rows"])]
        if len(fit) == 1 and any(r["stats"].get("damage") for r in b["rows"]):
            pairs = [(x, y) for x in big[0][1] for y in big[1][1] if x + y == fit[0]]
            if len(pairs) == 1:
                score[:], unsure = pairs[0], [None, None]
    if None in score:
        b["header_flags"]["score"] = "couldn't read the score"
    elif any(unsure):
        b["header_flags"]["score"] = next(w for w in unsure if w)


def _trunc_ok(value, num, den):
    """The game shows ratios cut to 2 decimals (6/7 shows 0.85, and 737/10 can show 73.69); accept cut or rounded."""
    if value is None or num is None or not den:
        return True
    x = num / den
    return x - 0.0101 <= value <= x + 0.0051


def _check(b: dict) -> None:
    """Math checks between columns. Adds flags to the cells that don't add up."""
    def flag(r, col, why):
        r["flags"].setdefault(col, why)

    sa, sb = b["score"]
    rounds = sa + sb if b["mode"] == "SND" and None not in (sa, sb) else None
    for r in b["rows"]:
        st = r["stats"]; k = st.get("kills")
        if k is not None:
            if st.get("non_traded_kills") is not None and st["non_traded_kills"] > k:
                flag(r, "non_traded_kills", "more than their kills"); flag(r, "kills", "fewer than their non-traded kills")
            if b["final"] and st.get("highest_streak") is not None and st["highest_streak"] > k:
                flag(r, "highest_streak", "longer than their kills")
        if b["mode"] == "HP":
            if None not in (st.get("avg_hill_time"), st.get("hill_time")) and st["avg_hill_time"] > st["hill_time"]:
                flag(r, "avg_hill_time", "more than their total hill time")
        if rounds:
            if not _trunc_ok(st.get("kills_per_round"), k, rounds):
                flag(r, "kills_per_round", f"doesn't match kills / {rounds} rounds"); flag(r, "kills", f"doesn't match kills/round x {rounds}")
            if not _trunc_ok(st.get("dmg_per_round"), st.get("damage"), rounds):
                flag(r, "dmg_per_round", f"doesn't match damage / {rounds} rounds"); flag(r, "damage", f"doesn't match damage/round x {rounds}")
            if st.get("bombs_planted") is not None and st["bombs_planted"] > rounds:
                flag(r, "bombs_planted", "more plants than rounds")
    if b["mode"] == "HJ" and None not in (sa, sb):
        # a team's Hijack score is the data its players uploaded, so each team's column must add up to its score
        for team, score in (("alpha", sa), ("bravo", sb)):
            vals = [r["stats"].get("data_uploaded") for r in b["rows"] if r["team"] == team]
            if None not in vals and sum(vals) != score:
                b["warnings"].append(f"{team.title()}'s data uploaded adds up to {sum(vals)}, but its score is {score}. One of them is probably misread.")
                b["header_flags"].setdefault("score", f"{team.title()}'s data uploaded adds up to {sum(vals)}")
                for r in b["rows"]:
                    if r["team"] == team:
                        flag(r, "data_uploaded", f"{team.title()}'s data uploaded should add up to its score, {score}")
    if rounds:
        for col, label in (("first_bloods", "first bloods"), ("first_deaths", "first deaths")):
            vals = [r["stats"].get(col) for r in b["rows"]]
            if None not in vals and sum(vals) != rounds:
                b["warnings"].append(f"The {label} add up to {sum(vals)}, but {rounds} rounds were played. One of them is probably misread.")
                for r in b["rows"]:
                    flag(r, col, f"{label} don't add up to the {rounds} rounds")
    win = {"HP": 250, "SND": 6, "HJ": 300}[b["mode"]]
    if b["final"] and None not in (sa, sb):
        # (a Hijack score that both teams' data uploaded adds up to is known to be right: that map just ended on time)
        added = [[r["stats"].get("data_uploaded") for r in b["rows"] if r["team"] == t] for t in ("alpha", "bravo")]
        proven = b["mode"] == "HJ" and all(v and None not in v and sum(v) == x for v, x in zip(added, (sa, sb)))
        if max(sa, sb) < win and not proven:
            b["warnings"].append(f"Neither team is on {win}. Fine if the map was ended early{'' if win == 6 else ' or on time'}; "
                                 "otherwise check the score.")
            b["header_flags"].setdefault("score", f"no team on {win}")
        if sa == sb:
            b["header_flags"]["score"] = "the score is tied"
    na, nb = (sum(1 for r in b["rows"] if r["team"] == t) for t in ("alpha", "bravo"))
    if na != nb:
        b["warnings"].append(f"Found {na} Alpha players and {nb} Bravo players. Check that the whole scoreboard is in the picture.")


def flag_count(b: dict) -> int:
    return len(b.get("header_flags", {})) + sum(len(r["flags"]) for r in b.get("rows", []))


# ---------------------------------------------------------------- matching gamertags to players
def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def match_players(names: list[str], tags: dict[str, list[str]], remembered: dict[str, str] | None = None,
                  cutoff: float = 0.8) -> list[str | None]:
    """Guess which player each board row is. tags: player -> gamertags (newest last). remembered: board name -> player
    from earlier maps this session (bot names that stay the same between maps). Underscores and case are ignored,
    because the reader drops long runs of underscores. Each player is used at most once."""
    remembered = remembered or {}
    flat = [(_norm(t), p) for p, ts in tags.items() for t in ts + [p] if _norm(t)]
    out: list[str | None] = [None] * len(names)
    used: set[str] = set()
    scored = []
    for i, n in enumerate(names):
        if n in remembered and remembered[n] in tags:
            scored.append((2.0, i, remembered[n]))
        nn = _norm(n)
        for t, p in flat:
            if nn and t:
                scored.append((1.0 if nn == t else difflib.SequenceMatcher(None, nn, t).ratio(), i, p))
    for sc, i, p in sorted(scored, reverse=True):
        if sc < cutoff:
            break
        if out[i] is None and p not in used:
            out[i] = p; used.add(p)
    return out