"""The x-ray overlay: a VOD redrawn with what the VOD reader sees on top of it, in the app's own style (Hanken Grotesk,
Night Shade colours, frosted panels). scripts/vod_render.py turns a recording plus the reader's results into a video
with it; nothing here touches the database or Streamlit.

Two cuts of the same overlay:
    full         every panel for the whole map: the "x-ray" version of a VOD.
    how it works the same overlay on a short stretch (15 seconds of the busiest fighting), for the top of the Film
                 Room and the Glossary.

What's on screen, all from the reader's own results (<name>_raw.json: what it read on every frame it sampled;
<name>_events.json: the kills, positions and checks it worked out):
    hairlines    round every number on the broadcast scoreboard the reader reads (amber when it wasn't sure)
    scoreboard   a panel under each team's table: gamertag, league name, K/D and the mode's stat as read, and what's
                 happening (on the hill, carrying, dead, unsure)
    kill feed    each feed line as the reader turned it into "who killed whom"
    minimap      a ring on every player number found on the in-game minimap
    radar        the same spots on a large clean map, with the last 4 seconds of movement and recent deaths
    reader log   the last few seconds as the Film Room sees them: kills, trades, opening kills, fights won
    status       mode, map, players matched, kills read so far

Fast enough for a whole map: each panel's text is drawn once per change (the reader samples 4 times a second) and
reused between, and only the radar's moving dots are drawn on every frame.
"""
from __future__ import annotations

import base64
import bisect
import difflib
import re
import unicodedata
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from cbl import vod

W, H = 1920, 1080
FONTS = Path(__file__).resolve().parent.parent / "static" / "fonts"

# Night Shade, the app's dark theme (RGB)
BG, INK, MUT, RULE2 = (13, 22, 42), (238, 240, 234), (178, 194, 206), (46, 74, 110)
BLUE, RUST, WARN = (124, 192, 222), (238, 115, 80), (240, 203, 174)
TEAM = {"A": BLUE, "B": RUST}                     # the broadcast's own team colours: Alpha cyan, Bravo orange
TEAM_NAME = {"A": "Alpha", "B": "Bravo"}
SHORT = {"HP": "HARDPOINT", "SND": "SND", "HJ": "HIJACK"}
STAT = {"HP": ("HILL", "Hill time"), "SND": ("PLANTS", "Plants"), "HJ": ("DATA", "Data uploaded")}

# where each panel sits on a 1920x1080 broadcast (x0, y0, x1, y1)
P_SB = {"A": (42, 200, 652, 0), "B": (1266, 200, 1876, 0)}       # bottom worked out from the number of players
P_STATUS = (735, 214, 1185, 330)
P_FEED = (388, 548, 790, 0)
P_RADAR = (1340, 372, 1890, 790)
P_LOG = (560, 888, 1385, 1066)

# ---------------------------------------------------------------- small helpers
_font_cache: dict = {}


def font(w: int, size: int):
    k = (w, size)
    if k not in _font_cache:
        try:
            _font_cache[k] = ImageFont.truetype(str(FONTS / f"HankenGrotesk-{w}.ttf"), size)
        except OSError:                                # fonts missing: the default font still works
            _font_cache[k] = ImageFont.load_default(size)
    return _font_cache[k]


def clean(name: str | None) -> str:
    """A gamertag the app font can draw: Latin letters and common marks (the font has no Japanese, for one)."""
    s = "".join(c for c in str(name or "") if ord(c) < 0x180 or c in "·–")
    return re.sub(r"\s+", " ", s).strip(" /|\\_-") or "?"


def _plain(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower())


def match_name(tag: str, names: dict) -> str:
    """The league name for a gamertag as the reader read it, from --names (accents, capitals and small misreads don't matter)."""
    if not names:
        return ""
    t = _plain(tag)
    best = max(names, key=lambda k: difflib.SequenceMatcher(None, t, _plain(k)).ratio())
    return names[best] if difflib.SequenceMatcher(None, t, _plain(best)).ratio() >= 0.7 else ""


def mmss(t: float) -> str:
    t = max(0, int(round(t)))
    return f"{t // 60}:{t % 60:02d}"


class Layer:
    """One panel's text and lines: an RGBA picture drawn with PIL, then blended onto each frame until it changes."""

    def __init__(self, box):
        x0, y0, x1, y1 = box
        self.box = (x0, y0, x1, y1)
        self.im = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)
        self.ox, self.oy = x0, y0

    # drawing in screen coordinates
    def text(self, x, y, s, f, fill, a=255, anchor="la", stroke=0):
        self.d.text((x - self.ox, y - self.oy), s, font=f, fill=fill + (a,), anchor=anchor,
                    stroke_width=stroke, stroke_fill=BG + (210,) if stroke else None)

    def line(self, pts, fill, a=255, w=1):
        self.d.line([(x - self.ox, y - self.oy) for x, y in pts], fill=fill + (a,), width=w)

    def rect(self, x0, y0, x1, y1, outline, a=255, w=1):
        self.d.rectangle((x0 - self.ox, y0 - self.oy, x1 - self.ox, y1 - self.oy), outline=outline + (a,), width=w)

    def ellipse(self, x0, y0, x1, y1, outline=None, fill=None, a=255, w=1):
        self.d.ellipse((x0 - self.ox, y0 - self.oy, x1 - self.ox, y1 - self.oy), outline=outline + (a,) if outline else None,
                       fill=fill + (a,) if fill else None, width=w)

    def tlen(self, s, f):
        return self.d.textlength(s, font=f)

    def spaced(self, x, y, s, f, fill, a=255, track=1.6, right=False):
        """Uppercase labels with letter-spacing, like the app's small labels."""
        wd = sum(self.tlen(c, f) + track for c in s) - track
        if right:
            x -= wd
        for c in s:
            self.text(x, y, c, f, fill, a)
            x += self.tlen(c, f) + track
        return x

    def eyebrow(self, x0, y0, x1, s, right=None):
        self.spaced(x0, y0, s, font(600, 12), MUT)
        if right:
            self.spaced(x1, y0, right, font(500, 12), MUT, 200, right=True)
        self.line([(x0, y0 + 22), (x1, y0 + 22)], INK, 230)

    def arrow(self, x, y, col=MUT, L=16):
        self.line([(x, y), (x + L, y)], col)
        self.line([(x + L - 5, y - 4), (x + L, y)], col); self.line([(x + L - 5, y + 4), (x + L, y)], col)
        return x + L

    def ticks(self, x0, y0, x1, y1, col=INK, L=11, a=255):
        for x, y, dx, dy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
            self.line([(x, y), (x + dx * L, y)], col, a, 2); self.line([(x, y), (x, y + dy * L)], col, a, 2)

    def done(self):
        """Ready for blending: the drawn parts only, as small tiles (most of a panel is empty space between the text),
        each (x0, y0, x1, y1, colour × alpha, 256 − alpha) in 16-bit, BGR."""
        a = np.asarray(self.im)
        al = a[..., 3]
        if not al.any():
            return None
        T = 32
        tiles = []
        h, w = al.shape
        for ty in range(0, h, T):
            for tx in range(0, w, T):
                sub = al[ty:ty + T, tx:tx + T]
                if not sub.any():
                    continue
                ys, xs = np.nonzero(sub)
                y0, y1, x0, x1 = ty + ys.min(), ty + ys.max() + 1, tx + xs.min(), tx + xs.max() + 1
                px = a[y0:y1, x0:x1].astype(np.uint16)
                aa = px[..., 3:4] + (px[..., 3:4] > 0)          # 0..256
                tiles.append((self.ox + x0, self.oy + y0, self.ox + x1, self.oy + y1, px[..., 2::-1] * aa, 256 - aa))
        return tiles


def blend(frame, part) -> None:
    if not part:
        return
    fh, fw = frame.shape[:2]
    for x0, y0, x1, y1, rgb, inv in part:
        if x0 >= fw or y0 >= fh:
            continue
        x1, y1 = min(x1, fw), min(y1, fh)
        reg = frame[y0:y1, x0:x1]
        reg[:] = ((reg * inv[:y1 - y0, :x1 - x0] + rgb[:y1 - y0, :x1 - x0]) >> 8).astype(np.uint8)


_grain: dict = {}


def frost(frame, box, a=0.64) -> None:
    """Frosted glass in the app's night colour: the game behind blurred, tinted, with a little grain."""
    x0, y0, x1, y1 = box
    reg = frame[y0:y1, x0:x1]
    h, w = reg.shape[:2]
    if h < 4 or w < 4:
        return
    small = cv2.resize(reg, (max(1, w // 10), max(1, h // 10)), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (5, 5), 0)
    up = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR).astype(np.float32)
    if box not in _grain:
        _grain[box] = np.random.default_rng(x0 + y0).normal(0, 3.2, (h, w, 1)).astype(np.float32)
    tint = np.array(BG[::-1], np.float32)
    reg[:] = np.clip(up * (1 - a) + tint * a + _grain[box], 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- the reader's results, by time
class Reading:
    """The reader's results for one recording, looked up by time."""

    def __init__(self, raw: list[dict], ev: dict, names: dict | None = None):
        self.raw = raw
        self.ts = [r["t"] for r in raw]
        self.ev = ev
        self.mode = ev.get("mode") or "HP"
        self.map = ev.get("map") or ""
        self.players = {s: clean(n) for s, n in (ev.get("players") or {}).items()}
        self.real = {s: match_name(n, names or {}) for s, n in self.players.items()}
        self.slots = list(self.players)
        self.kills = sorted([k for k in ev.get("kills") or [] if k.get("t") is not None], key=lambda k: k["t"])
        self.kt = [k["t"] for k in self.kills]
        self.pos = {s: sorted((p[0], p[1], p[2]) for p in pts) for s, pts in (ev.get("positions") or {}).items()}
        self.post = {s: [p[0] for p in v] for s, v in self.pos.items()}
        self.carriers = ev.get("carriers") or []
        self.banners = ev.get("banners") or []
        self._opening = self._openers()

    def frame(self, t: float) -> dict:
        i = bisect.bisect_right(self.ts, t) - 1
        return self.raw[max(i, 0)] if self.raw else {}

    def frame_index(self, t: float) -> int:
        return max(bisect.bisect_right(self.ts, t) - 1, 0)

    def recent(self, t: float, sec: float) -> list[dict]:
        a, b = bisect.bisect_right(self.kt, t - sec), bisect.bisect_right(self.kt, t)
        return self.kills[a:b]

    def kills_so_far(self, t: float) -> int:
        return bisect.bisect_right(self.kt, t)

    def spot(self, s: str, t: float):
        """Where a player is at time t, between their two nearest minimap spots (None when they weren't seen)."""
        ts = self.post.get(s)
        if not ts:
            return None
        i = bisect.bisect_right(ts, t)
        if i == 0 or i >= len(ts):
            p = self.pos[s][min(i, len(ts) - 1)]
            return (p[1], p[2]) if abs(p[0] - t) <= 0.6 else None
        a, b = self.pos[s][i - 1], self.pos[s][i]
        if b[0] - a[0] > 1.6:                              # a gap (dead, or not seen): no guessing across it
            return (a[1], a[2]) if t - a[0] <= 0.6 else None
        f = (t - a[0]) / max(b[0] - a[0], 1e-6)
        return a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f

    def trail(self, s: str, t: float, sec: float = 4.0):
        ts = self.post.get(s) or []
        a, b = bisect.bisect_left(ts, t - sec), bisect.bisect_right(ts, t)
        pts = self.pos[s][a:b]
        out = []
        for p in pts:                                      # break the trail at a respawn jump
            if out and (abs(p[1] - out[-1][1]) + abs(p[2] - out[-1][2]) > 60 or p[0] - out[-1][0] > 1.6):
                out = []
            out.append(p)
        return [(x, y) for _, x, y in out]

    def _openers(self) -> set:
        """Opening kills: the first kill after 8 quiet seconds (Hardpoint, Hijack); the reader log marks them."""
        out, last = set(), -99.0
        for i, k in enumerate(self.kills):
            if k["t"] - last >= 8:
                out.add(i)
            last = k["t"]
        return out

    def note(self, k: dict) -> tuple[str, tuple]:
        """What a kill was, for the reader log."""
        i = self.kills.index(k)
        prior = [p for p in self.kills[max(0, i - 8):i] if p.get("killer") and k["t"] - vod.TRADE_SEC <= p["t"] < k["t"]
                 and p["killer"] == k.get("victim")]
        if prior:
            return f"Trade, for {self.players.get(prior[-1]['victim'], '?')}", INK
        if i in self._opening and self.mode != "SND":
            return "Opening kill", INK
        return "Kill", MUT

    def clock(self, t: float) -> str:
        """The game clock as read at t, or the time into the video when the clock isn't a clock (Hijack's upload timer)."""
        def secs(c):
            m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(c or ""))
            return int(m[1]) * 60 + int(m[2]) if m else None
        i = self.frame_index(t)
        near = [secs(r.get("clk")) + (r["t"] - t) for r in self.raw[max(0, i - 12):i + 13] if secs(r.get("clk")) is not None]
        if not near:                                     # not a clock (Hijack's upload timer): time into the video
            return mmss(t)
        mid = sorted(near)[len(near) // 2]               # the game clock counts down, so each read is moved to time t first;
        own = secs(self.frame(t).get("clk"))             # a single misread (1:06 for 3:28) loses to its neighbours
        return mmss(own if own is not None and abs(own - mid) <= 3 else mid)

    def carrier(self, t: float):
        for c in self.carriers:
            if c.get("t0", 0) <= t <= c.get("t1", -1):
                return c.get("player")
        return None


# ---------------------------------------------------------------- the panels
def team_slots(rd: Reading, side: str) -> list[str]:
    return [s for s in rd.slots if s[0] == side]


def sb_box(rd: Reading, side: str):
    x0, y0, x1, _ = P_SB[side]
    return (x0, y0, x1, y0 + 52 + 34 * max(len(team_slots(rd, side)), 1) + 14)


def draw_scoreboard(rd: Reading, side: str, t: float) -> Layer:
    box = sb_box(rd, side)
    x0, y0, x1, _ = box
    L = Layer(box)
    fr, prev = rd.frame(t), rd.frame(t - 1.25)
    L.eyebrow(x0 + 16, y0 + 12, x1 - 16, f"SCOREBOARD · {TEAM_NAME[side].upper()}")
    L.spaced(x1 - 290, y0 + 12, "K/D", font(600, 12), MUT, right=True)
    L.spaced(x1 - 190, y0 + 12, STAT[rd.mode][0], font(600, 12), MUT, right=True)
    carrier = rd.carrier(t) if rd.mode == "HJ" else None
    y = y0 + 46
    for s in team_slots(rd, side):
        col = TEAM[side]
        L.line([(x0 + 16, y + 2), (x0 + 16, y + 20)], col, 255, 3)
        nm = rd.players[s]
        L.text(x0 + 28, y, nm, font(500, 18), INK)
        if rd.real.get(s):
            L.text(x0 + 36 + L.tlen(nm, font(500, 18)), y + 3, rd.real[s], font(400, 14), MUT)
        kd = fr.get(s + ".kd") if fr.get(s + ".kd~", 0) >= vod.CONF else prev.get(s + ".kd")
        L.text(x1 - 290, y, kd or "—", font(400, 18), INK, anchor="ra")
        good = fr.get(s + ".c4~", 0) >= vod.CONF
        hv = fr.get(s + ".c4") if good else prev.get(s + ".c4")
        L.text(x1 - 190, y, hv or "—", font(400, 18), INK if good else WARN, anchor="ra")
        conf = float(fr.get(s + ".c4~", 0) or 0)
        L.line([(x1 - 240, y + 25), (x1 - 190, y + 25)], RULE2, 255, 2)
        L.line([(x1 - 240, y + 25), (x1 - 240 + max(2, 50 * min(conf, 1)), y + 25)], INK if good else WARN, 255, 2)
        dead = (fr.get("dead") or {}).get(s)
        a_, b_ = vod._num(prev.get(s + ".c4")), vod._num(fr.get(s + ".c4"))
        if dead:
            L.text(x1 - 16, y + 2, "dead", font(500, 14), MUT, anchor="ra")
        elif not good:
            L.text(x1 - 16, y + 2, "unsure, kept last", font(500, 14), WARN, anchor="ra")
        elif rd.mode == "HP" and a_ is not None and b_ is not None and b_ > a_:
            L.text(x1 - 16, y + 2, "on the hill", font(500, 14), col, anchor="ra")
        elif carrier == s:
            L.text(x1 - 16, y + 2, "carrying the Spike", font(500, 14), col, anchor="ra")
        y += 34
    return L


def draw_reads(rd: Reading, t: float, score=True, feed=True, mini=True) -> Layer:
    """Hairlines round what the reader reads on the broadcast itself."""
    L = Layer((0, 0, W, H))
    fr = rd.frame(t)
    if score:
        for s in rd.slots:
            for c in ("kd", "c3", "c4"):
                x0, y0, x1, y1 = vod.REG[f"{s}.{c}"]
                ok = fr.get(f"{s}.{c}~", 0) >= vod.CONF
                L.rect(x0 + 3, y0 + 2, x1 - 3, y1 - 2, INK if ok else WARN, 235, 2)
        for k in ("sa", "sb", "clk", "banner"):
            L.ticks(*vod.REG[k])
    if feed:
        lines = [y for y, ln in zip(vod.FEED_Y, fr.get("feed") or []) if ln]
        if lines:
            L.spaced(74, min(lines) - 32, "READING", font(600, 12), INK)
        for y in lines:
            L.rect(vod.FEED_X[0] + 4, y - 12, 380, y + 12, INK, 235, 2)
    if mini:
        mx0, my0, mx1, my1 = vod.MINI
        found = fr.get("mm") or []
        dead = sum(1 for s in rd.slots if (fr.get("dead") or {}).get(s))
        L.ticks(40, 735, 500, 1048, L=16)
        L.spaced(40, 712, f"MINIMAP  ·  {len(found)} OF {len(rd.slots)} FOUND{f', {dead} DEAD' if dead else ''}", font(600, 12), INK)
        for n, x, y in found:
            X, Y = mx0 + x, my0 + y
            L.ellipse(X - 13, Y - 13, X + 13, Y + 13, outline=INK, a=255, w=2)
    return L


def draw_status(rd: Reading, t: float, matched: int, final: str | None = None) -> Layer:
    x0, y0, x1, y1 = P_STATUS
    L = Layer(P_STATUS)
    L.eyebrow(x0 + 18, y0 + 10, x1 - 18, "CB LEAGUE VOD READER", f"{SHORT.get(rd.mode, rd.mode)}{' · ' + rd.map.upper() if rd.map else ''}")
    kills = str(rd.kills_so_far(t))
    fr = rd.frame(t)
    score = f"{fr.get('sa') or '?'}–{fr.get('sb') or '?'}"
    items = ([(final, "Match the scoreboard"), (f"{matched}/{len(rd.slots)}", "Players matched"), (kills, "Kills read")] if final else
             [(score, "Score read"), (f"{matched}/{len(rd.slots)}", "Players matched"), (kills, "Kills read so far")])
    for i, (num, lab) in enumerate(items):
        x = x0 + 18 + i * 142
        L.text(x, y0 + 40, num, font(200, 34), INK)
        L.text(x, y0 + 84, lab, font(400, 13), MUT)
    return L


def draw_feed(rd: Reading, t: float):
    fr = rd.frame(t)
    lines = [y for y, ln in zip(vod.FEED_Y, fr.get("feed") or []) if ln]
    ks = [k for k in rd.recent(t, 6.5) if k.get("killer") and k.get("victim")][-max(len(lines), 1):]
    if not ks:
        return None, None
    x0, y0, x1, _ = P_FEED
    box = (x0, y0, x1, y0 + 44 + 24 * len(ks) + 8)
    L = Layer(box)
    L.eyebrow(x0 + 10, y0 + 8, x1 - 16, "KILL FEED", "NAMES MATCHED")
    y = y0 + 52
    for k in ks:
        x = x0 + 10
        a, b = rd.players.get(k["killer"], "?"), rd.players.get(k["victim"], "?")
        L.text(x, y - 11, a, font(500, 17), TEAM.get(k["killer"][0], INK)); x += L.tlen(a, font(500, 17)) + 8
        x = L.arrow(x, y, MUT) + 8
        L.text(x, y - 11, b, font(500, 17), TEAM.get(k["victim"][0], INK))
        if k.get("by") in ("timing", "scoreboard"):
            L.text(x1 - 16, y - 9, "feed hidden, " + ("proved by" if k["by"] == "scoreboard" else "matched on") + " scoreboard", font(500, 14), WARN, anchor="ra")
        else:
            L.text(x1 - 16, y - 9, "read", font(500, 14), MUT, anchor="ra")
        y += 24
    return box, L


def fights_done(rd: Reading, t: float):
    """A fight that just ended (kills no more than 4 s apart, then 2 s quiet): (team that won it, a, b) or None."""
    ks = rd.recent(t, 12)
    if not ks or t - ks[-1]["t"] < 2 or t - ks[-1]["t"] > 6:
        return None
    run = [ks[-1]]
    for k in reversed(ks[:-1]):
        if run[0]["t"] - k["t"] > 4:
            break
        run.insert(0, k)
    if len(run) < 2:
        return None
    a = sum(1 for k in run if (k.get("killer") or " ")[0] == "A"); b = sum(1 for k in run if (k.get("killer") or " ")[0] == "B")
    if a == b:
        return None
    return ("A" if a > b else "B"), max(a, b), min(a, b)


def draw_log(rd: Reading, t: float) -> Layer:
    x0, y0, x1, y1 = P_LOG
    L = Layer(P_LOG)
    L.eyebrow(x0 + 20, y0 + 10, x1 - 20, "READER LOG", "LAST 6 SECONDS")
    rows = []
    for k in rd.recent(t, 6):
        if not (k.get("killer") and k.get("victim")):
            continue
        note, col = rd.note(k)
        rows.append(("kill", k, note, col))
    fd = fights_done(rd, t)
    if fd:
        rows.append(("fight", fd, None, None))
    y = y0 + 44
    for kind, k, note, col in rows[-5:]:
        if kind == "kill":
            L.text(x0 + 20, y, rd.clock(k["t"]), font(400, 16), MUT)
            x = x0 + 90
            a, b = rd.players.get(k["killer"], "?"), rd.players.get(k["victim"], "?")
            L.text(x, y, a, font(500, 17), TEAM.get(k["killer"][0], INK)); x += L.tlen(a, font(500, 17)) + 8
            x = L.arrow(x, y + 11, MUT) + 8
            L.text(x, y, b, font(500, 17), TEAM.get(k["victim"][0], INK))
            L.text(x1 - 20, y + 1, note, font(500, 15), col, anchor="ra")
        else:
            side, a, b = k
            L.text(x0 + 20, y, rd.clock(t), font(400, 16), MUT)
            L.text(x0 + 90, y, f"Fight won by {TEAM_NAME[side]}, {a}–{b}", font(500, 17), TEAM[side])
        L.line([(x0 + 20, y + 28), (x1 - 20, y + 28)], RULE2)
        y += 32
    if not rows:
        L.text(x0 + 20, y, "Nothing yet: the log fills in as fights happen.", font(400, 15), MUT)
    return L


# ---------------------------------------------------------------- the radar (redrawn every frame)
class Radar:
    """The minimap, cleaned of players (the reader's own median picture of it), large in the corner."""

    def __init__(self, rd: Reading, mini_png: str | None, box=P_RADAR):
        self.rd = rd
        x0, y0, x1, y1 = box
        self.box = box
        ix0, iy0, ix1, iy1 = x0 + 20, y0 + 40, x1 - 20, y1 - 30
        img = None
        if mini_png:
            img = cv2.imdecode(np.frombuffer(base64.b64decode(mini_png), np.uint8), cv2.IMREAD_COLOR)
        mw, mh = vod.MINI[2] - vod.MINI[0], vod.MINI[3] - vod.MINI[1]
        if img is None:
            img = np.full((mh, mw, 3), 24, np.uint8)
        img = cv2.resize(img, (mw, mh), interpolation=cv2.INTER_AREA)
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        ys, xs = np.where(g > 170)                           # the map's bright outline: crop to it
        if len(xs) > 200:
            cx0, cx1 = max(0, int(np.percentile(xs, .5)) - 12), min(mw, int(np.percentile(xs, 99.5)) + 12)
            cy0, cy1 = max(0, int(np.percentile(ys, .5)) - 12), min(mh, int(np.percentile(ys, 99.5)) + 12)
        else:
            cx0, cy0, cx1, cy1 = 0, 0, mw, mh
        crop = img[cy0:cy1, cx0:cx1]
        z = min((ix1 - ix0) / crop.shape[1], (iy1 - iy0) / crop.shape[0])
        cw, ch = int(crop.shape[1] * z), int(crop.shape[0] * z)
        self.z, self.c0 = z, (cx0, cy0)
        self.at = (ix0 + (ix1 - ix0 - cw) // 2, iy0 + (iy1 - iy0 - ch) // 2)
        self.map = cv2.resize(crop, (cw, ch), interpolation=cv2.INTER_CUBIC)
        self.sprites = {}
        lab = Layer(box)
        lab.eyebrow(x0 + 20, y0 + 12, x1 - 20, "RADAR", f"{rd.map.upper() or 'MINIMAP'} · {vod.MODES.get(rd.mode, '').upper()}")
        ly = y1 - 22
        x = x0 + 20
        for col, t in ((BLUE, "Alpha"), (RUST, "Bravo")):
            lab.ellipse(x, ly + 5, x + 9, ly + 14, fill=col); lab.text(x + 15, ly, t, font(400, 14), MUT); x += 80
        lab.text(x, ly, "×  died in the last 6 s      —  last 4 s of movement", font(400, 14), MUT)
        self.labels = lab.done()
        for s, nm in rd.players.items():                     # each name once, as a small picture
            f = font(500, 15)
            tmp = Image.new("RGBA", (int(ImageDraw.Draw(Image.new("RGBA", (1, 1))).textlength(nm, font=f)) + 12, 26), (0, 0, 0, 0))
            ImageDraw.Draw(tmp).text((3, 3), nm, font=f, fill=INK + (255,), stroke_width=3, stroke_fill=BG + (255,))
            a = np.asarray(tmp).astype(np.uint16); aa = a[..., 3:4] + (a[..., 3:4] > 0)
            self.sprites[s] = (a[..., 2::-1] * aa, 256 - aa)

    def to_px(self, x, y):
        return (self.at[0] + (x - self.c0[0]) * self.z, self.at[1] + (y - self.c0[1]) * self.z)

    def draw(self, frame, t: float, show_names=True) -> None:
        ax, ay = self.at
        h, w = self.map.shape[:2]
        frame[ay:ay + h, ax:ax + w] = self.map
        rd = self.rd
        S = 4                                               # sub-pixel drawing for smooth lines
        for s in rd.slots:
            tr = rd.trail(s, t)
            if len(tr) > 1:
                pts = np.array([[int(px * S), int(py * S)] for px, py in (self.to_px(x, y) for x, y in tr)], np.int32)
                cv2.polylines(frame, [pts], False, TEAM[s[0]][::-1], 2, cv2.LINE_AA, shift=2)
        for k in rd.recent(t, 6):
            if k.get("victim_at") and k.get("victim"):
                X, Y = self.to_px(*k["victim_at"])
                c = TEAM.get(k["victim"][0], INK)[::-1]
                cv2.line(frame, (int(X - 6), int(Y - 6)), (int(X + 6), int(Y + 6)), c, 2, cv2.LINE_AA)
                cv2.line(frame, (int(X - 6), int(Y + 6)), (int(X + 6), int(Y - 6)), c, 2, cv2.LINE_AA)
        for s in rd.slots:
            p = rd.spot(s, t)
            if p is None:
                continue
            X, Y = self.to_px(*p)
            cv2.circle(frame, (int(X * S), int(Y * S)), 7 * S, TEAM[s[0]][::-1], -1, cv2.LINE_AA, shift=2)
            cv2.circle(frame, (int(X * S), int(Y * S)), 8 * S, BG[::-1], 2, cv2.LINE_AA, shift=2)
            if show_names and s in self.sprites:
                rgb, inv = self.sprites[s]
                sx, sy = int(X + 10), int(Y - 13)
                hh, ww = rgb.shape[:2]
                x1, y1 = min(sx + ww, self.box[2] - 4), min(sy + hh, self.box[3])
                if x1 > sx and y1 > sy and sx >= 0 and sy >= 0:
                    reg = frame[sy:y1, sx:x1]
                    reg[:] = ((reg * inv[:y1 - sy, :x1 - sx] + rgb[:y1 - sy, :x1 - sx]) >> 8).astype(np.uint8)


# ---------------------------------------------------------------- one frame
class Painter:
    """Draws the overlay onto frames, keeping each panel's picture until what it shows changes."""

    def __init__(self, rd: Reading, mini_png: str | None):
        self.rd = rd
        self.radar = Radar(rd, mini_png)
        self.cache: dict = {}
        self.matched = sum(1 for s in rd.slots if rd.real.get(s)) or len(rd.slots)
        checks = rd.ev.get("checks") or []
        self.final = f"{sum(1 for c in checks if c.get('ok'))}/{len(checks)}" if checks else None

    def _get(self, key, make):
        hit = self.cache.get(key[0])
        if hit and hit[0] == key:
            return hit[1]
        val = make()
        self.cache[key[0]] = (key, val)
        return val

    def paint(self, frame, t: float) -> None:
        rd = self.rd
        fi = rd.frame_index(t)
        fr = rd.frame(t)
        if fr.get("fb"):                                 # the full-screen scoreboard is up: just say what's happening
            frost(frame, P_STATUS)
            blend(frame, self._get(("status_fb", fi), lambda: draw_status(rd, t, self.matched, self.final).done()))
            return
        show = {"score": True, "feed": True, "mini": True, "log": True, "status": True}
        blend(frame, self._get(("reads", fi, show["score"], show["feed"], show["mini"]),
                               lambda: draw_reads(rd, t, show["score"], show["feed"], show["mini"]).done()))
        if show["score"]:
            for side in ("A", "B"):
                if team_slots(rd, side):
                    frost(frame, sb_box(rd, side))
                    blend(frame, self._get((f"sb{side}", fi), lambda: draw_scoreboard(rd, side, t).done()))
        if show["status"]:
            frost(frame, P_STATUS)
            blend(frame, self._get(("status", fi, rd.kills_so_far(t)), lambda: draw_status(rd, t, self.matched).done()))
        if show["feed"]:
            box_l = self._get(("feed", fi, rd.kills_so_far(t)), lambda: (lambda b_: (b_[0], b_[1].done() if b_[1] else None))(draw_feed(rd, t)))
            if box_l[0]:
                frost(frame, box_l[0]); blend(frame, box_l[1])
        if show["mini"]:
            frost(frame, P_RADAR)
            blend(frame, self.radar.labels)
            self.radar.draw(frame, t)
        if show["log"]:
            frost(frame, P_LOG)
            blend(frame, self._get(("log", fi, rd.kills_so_far(t), round(t * 2)), lambda: draw_log(rd, t).done()))

def busiest(rd: Reading, length: float) -> float:
    """The start of the stretch of `length` seconds with the most kills (for the how-it-works clip)."""
    if not rd.kt:
        return 0.0
    best, start = -1, 0.0
    for t0 in rd.kt:
        s = max(0.0, t0 - 4)
        n = len(rd.recent(s + length, length))
        if n > best:
            best, start = n, s
    return start
