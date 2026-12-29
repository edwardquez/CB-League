"""VOD results in the app: the upload file, finding the saved map a VOD belongs to, who is who, and the check against
the saved scoreboard. Plain Python (no Streamlit, no database), so it can be tested on its own; the reads and writes
are in cbl/data.py and the screen is the VOD Results tab in the Scorekeeper's League Admin.

The scoreboard stays the source of every saved stat. A VOD only adds detail to a map that's already saved (who
killed whom and when, hill time over the map, Hijack carries and plants, minimap spots), and never changes its stats.

The upload file (<name>_upload.json, written by scripts/vod_read.py) is the reader's results with the bulky parts
thinned out: minimap spots once a second instead of twice, and the minimap picture as a JPEG. The app also takes the
full <name>_events.json and thins it the same way, so either file works.
"""
from __future__ import annotations

import difflib
import re

FORMAT = 1                       # the upload file's layout; bump it if the layout changes
KIND = "cbl-vod"
MODES = {"HP": "Hardpoint", "SND": "Search and Destroy", "HJ": "Hijack"}
COL4 = {"HP": "hill_time", "SND": "bombs_planted", "HJ": "data_uploaded"}
STAT_LABEL = {"kills": "Kills", "deaths": "Deaths", "hill_time": "Hill Time", "bombs_planted": "Plants", "data_uploaded": "Data Uploaded"}
# how far the video's own reading may be from the saved scoreboard and still count as a small gap (see verdict())
TOL = {"kills": 1, "deaths": 1, "hill_time": 3, "bombs_planted": 0, "data_uploaded": 5}
MAX_SMALL = 3                    # more small gaps than this on one map and it's held back for a look


# ---------------------------------------------------------------- the upload file
def is_results(d) -> bool:
    """A reader's results: the upload file, or the full events file."""
    return isinstance(d, dict) and (d.get("kind") == KIND or {"mode", "players", "kills", "final_live"} <= set(d))


def once_a_second(pts: list) -> list:
    """[[t, ...], ...] thinned to one a second (the reader keeps two)."""
    out, last = [], None
    for p in pts:
        if last is None or p[0] - last >= 0.99:
            out.append(p); last = p[0]
    return out


def slim(r: dict) -> dict:
    """The reader's results (vod.build plus what vod_read adds) as the upload file. An upload file passes through."""
    if r.get("kind") == KIND:
        return r

    def rt(t):
        return round(float(t), 2)
    pos = {}
    for s, pts in (r.get("positions") or {}).items():          # saved at 2 a second; once a second is plenty for the app
        out, last = [], None
        for p in pts:
            if last is None or p[0] - last >= 0.99:
                out.append([rt(p[0]), int(p[1]), int(p[2])]); last = p[0]
        pos[s] = out
    kills = []
    for e in r.get("kills") or []:
        k = {"t": rt(e["t"]), "killer": e.get("killer"), "victim": e.get("victim"), "by": e.get("by")}
        for f in ("traded", "victim_at", "killer_at", "weapon", "grenade", "weapon_from", "headshot", "wallbang", "team_kill"):
            if e.get(f) is not None:
                k[f] = e[f]
        kills.append(k)
    mm = r.get("minimap") or {}
    img = mm.get("jpg") or mm.get("png") or ""
    return {"kind": KIND, "format": FORMAT, "reader": r.get("reader"), "video": r.get("video"),
            "mode": r.get("mode"), "map": r.get("map") or (r.get("board") or {}).get("map"), "seconds": r.get("seconds"),
            "players": r.get("players") or {}, "board": r.get("board"), "board_read": bool(r.get("board_read")),
            "final_live": r.get("final_live") or {}, "checks": r.get("checks") or [],
            "kills": kills, "multi_kills": r.get("multi_kills") or [], "score": r.get("score") or {},
            "banners": r.get("banners") or [], "carriers": r.get("carriers") or [], "lines": r.get("lines") or {},
            "hijack": r.get("hijack"), "positions": pos, "tracked": r.get("tracked"), "guns_seen": r.get("guns_seen") or {},
            "facing": {s: once_a_second(v) for s, v in (r.get("facing") or {}).items()},
            "hill_states": r.get("hill_states") or [], "data_check": r.get("data_check") or [],
            "minimap": {"img": img, "type": "jpeg" if mm.get("jpg") else "png", "w": mm.get("w"), "h": mm.get("h"), "v": mm.get("v") or 1} if img else None}


def data_check(up: dict) -> dict | None:
    """The reader's Data Check (see cbl/vod_check.py) in short, as kept on the VOD: {ok, n, bad: [{name, got}]}. None for a
    recording read or rebuilt before 2026.12.28."""
    ran = [c for c in up.get("data_check") or [] if c.get("ok") is not None]
    return {"ok": sum(1 for c in ran if c["ok"]), "n": len(ran), "bad": [{"name": c["name"], "got": c["got"]} for c in ran if not c["ok"]]} if ran else None


def problems(up: dict) -> list[str]:
    """Reasons an upload can't be used at all."""
    out = []
    if up.get("format", FORMAT) > FORMAT:
        out.append("This file was made by a newer version of the VOD reader than the app knows. Update the app's files first.")
    if up.get("mode") not in MODES:
        out.append("The VOD reader couldn't tell which mode this map was, so it can't be matched to a saved map.")
    if not up.get("players"):
        out.append("No players were read from this VOD.")
    return out


def alpha_score(up: dict) -> tuple[int | None, int | None]:
    """Alpha's and Bravo's final score: the end-of-map scoreboard's, or else the last one read during play."""
    b = (up.get("board") or {}).get("score")
    if b and len(b) == 2 and None not in b:
        return int(b[0]), int(b[1])
    sc = up.get("score") or {}
    a, bb = sc.get("sa") or [], sc.get("sb") or []
    return (a[-1][1] if a else None), (bb[-1][1] if bb else None)


def board_rows(up: dict) -> dict:
    """The end-of-map scoreboard's rows by slot (A1-A4, B5-B8)."""
    out = {}
    for row in (up.get("board") or {}).get("rows") or []:
        s = f"A{row['slot']}" if row["team"] == "alpha" else f"B{row['slot'] + 4}"
        out[s] = row
    return out


def slot_stats(up: dict, s: str) -> dict:
    """The best stats there are for one slot: the end scoreboard's, filled in from what the video read."""
    st = dict(board_rows(up).get(s, {}).get("stats") or {})
    for k, v in (up.get("final_live") or {}).get(s, {}).items():
        if st.get(k) is None and v is not None:
            st[k] = v
    return st


# ---------------------------------------------------------------- which saved map, and who is who
def _norm(s) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def _name_sim(name: str, player: str, tags: list[str]) -> float:
    n = _norm(name)
    if not n:
        return 0.0
    return max([difflib.SequenceMatcher(None, n, _norm(t)).ratio() for t in tags + [player] if _norm(t)] or [0.0])


def _stat_sim(a: dict, b: dict) -> tuple[int, int]:
    """(stats that agree, stats both have)."""
    keys = [k for k in a if k in b and a[k] is not None and b[k] is not None and not isinstance(a[k], (list, dict))]
    return sum(1 for k in keys if float(a[k]) == float(b[k])), len(keys)


def assign(up: dict, rows: list[dict], tags: dict[str, list[str]] | None = None) -> tuple[dict, str]:
    """Which saved player each VOD slot is, and which saved team Alpha was. rows: the saved map's player rows
    ({player, team: A|B, stats...}). Matched mainly on the stats (the VOD's end scoreboard is the same scoreboard the
    map was saved from), with gamertag likeness to settle near-ties. Returns ({slot: player}, "A" or "B")."""
    tags = tags or {}
    slots = list(up.get("players") or {})
    scored = []
    for s in slots:
        mine = slot_stats(up, s)
        for r in rows:
            agree, both = _stat_sim(mine, r)
            frac = agree / both if both else 0.0
            scored.append((frac + 0.25 * _name_sim(up["players"][s], r["player"], tags.get(r["player"], [])), s, r["player"]))
    out, used = {}, set()
    for sc, s, p in sorted(scored, reverse=True):
        if s not in out and p not in used and sc >= 0.45:          # a weak guess stays on No One: better asked than wrong
            out[s] = p; used.add(p)
    team = {r["player"]: r["team"] for r in rows}
    alpha = [team[p] for s, p in out.items() if s[0] == "A"]
    bravo = [team[p] for s, p in out.items() if s[0] == "B"]
    votes = alpha.count("A") + bravo.count("B") - alpha.count("B") - bravo.count("A")
    return out, "A" if votes >= 0 else "B"


def candidates(up: dict, maps: list[dict]) -> list[dict]:
    """The saved maps this VOD could be, best first. maps: [{id, mode, map, score_a, score_b, rows, ...}]. Only maps
    of the same mode count; the map name, the final score and the players' stats rank them."""
    sa, sb = alpha_score(up)
    out = []
    for m in maps:
        if m.get("mode") != up.get("mode"):
            continue
        sc = 0.0
        if _norm(m.get("map")) and _norm(m.get("map")) == _norm(up.get("map")):
            sc += 2
        if sa is not None and {sa, sb} == {m.get("score_a"), m.get("score_b")}:
            sc += 3
        if len(m.get("rows") or []) == len(up.get("players") or {}):
            sc += 0.5
        agree = both = 0
        pick, _ = assign(up, m.get("rows") or [])
        rows = {r["player"]: r for r in m.get("rows") or []}
        for s, p in pick.items():
            a, b = _stat_sim(slot_stats(up, s), rows[p])
            agree += a; both += b
        sc += 4 * (agree / both if both else 0)
        out.append({**m, "fit": round(sc, 3)})
    out.sort(key=lambda m: str(m.get("date") or ""), reverse=True)       # on a tie, the most recent first
    return sorted(out, key=lambda m: -m["fit"])


# ---------------------------------------------------------------- the check against the saved map
def compare(up: dict, slot_player: dict, alpha: str, m: dict) -> dict:
    """The video's own reading next to the saved scoreboard, player by player. Returns
    {rows: [{player, slot, stat, video, saved, diff, ok, small}], header: [problems with mode/map/score], verdict, gaps}."""
    mode = up.get("mode")
    saved = {r["player"]: r for r in m.get("rows") or []}
    header = []
    if m.get("mode") != mode:
        header.append(f"The VOD is {MODES.get(mode, mode)}, but the saved map is {MODES.get(m.get('mode'), m.get('mode'))}.")
    if _norm(up.get("map")) and _norm(m.get("map")) and _norm(up.get("map")) != _norm(m.get("map")):
        header.append(f"The VOD is on {up.get('map')}, but the saved map is {m.get('map')}.")
    sa, sb = alpha_score(up)
    if sa is not None:
        want = (m.get("score_a"), m.get("score_b"))
        got = (sa, sb) if alpha == "A" else (sb, sa)
        if tuple(got) != tuple(want):
            header.append(f"The VOD's final score is {got[0]}–{got[1]}, but the saved map is {want[0]}–{want[1]}.")
    missing = [p for p in saved if p not in slot_player.values()]
    if missing:
        header.append(f"No VOD player is matched to {', '.join(missing)}.")
    rows = []
    for s, p in sorted(slot_player.items()):
        live = (up.get("final_live") or {}).get(s, {})
        for stat in ("kills", "deaths", COL4.get(mode)):
            if stat is None:
                continue
            v, w = live.get(stat), (saved.get(p) or {}).get(stat)
            if w is None:                       # not on the saved map (entered by hand without it): nothing to check
                continue
            diff = None if v is None else v - w
            ok = diff == 0
            small = diff is not None and abs(diff) <= TOL.get(stat, 0)
            rows.append({"player": p, "slot": s, "stat": stat, "video": v, "saved": w, "diff": diff, "ok": ok, "small": small})
    gaps = [r for r in rows if not r["ok"]]
    if header:
        verdict = "hold"
    elif not gaps:
        verdict = "match"
    elif all(r["small"] for r in gaps) and len(gaps) <= MAX_SMALL:
        verdict = "small"
    else:
        verdict = "hold"
    return {"rows": rows, "header": header, "verdict": verdict, "gaps": gaps}


VERDICT = {"match": ("Matches the Saved Scoreboard", "Every kill, death and objective number the video read agrees with the saved map."),
           "small": ("Small Gaps", "A few numbers are off by a little, usually the last second or last kill of the map. "
                                   "The saved scoreboard stays as it is; figures built from this VOD note what it missed."),
           "hold": ("Needs a Look", "The video and the saved map disagree by more than a little. Check it's the right map and "
                                    "the right players before attaching it.")}


# ---------------------------------------------------------------- away time (AFK, or left the game)
# A player who stood still for a long stretch (went AFK) or vanished from the minimap (left the game). Their spots in
# that time say nothing about how they play, so the Film Room leaves them out of everything built from movement
# (heatmaps, routes, pace, spacing, rotations, life length) and, in SnD, out of their own round numbers. Kills and
# deaths still count, and the map counts as played for everyone else; it's marked Short-Handed. Stored on the VOD as
# away: [{slot, t0, t1, how: "afk" | "left"}] in video seconds. The Scorekeeper suggests these (away_guess) and the
# person attaching the VOD keeps, edits or adds to them.
STILL_PX = 8          # minimap pixels: moving less than this from where they stopped is standing still
AWAY_SEC = 60         # standing still this long is away (an angle held for a while stays well under it)
JOIN_SEC = 40         # still stretches this close together (a round reset, a death) are one away stretch
PART_SEC = 20         # ...as long as each is at least this long
UNSEEN_SEC = 75       # not on the minimap at all for this long, in Hardpoint or Hijack: left the game
HOW = {"afk": "AFK", "left": "Left the Game"}


def round_spans(d: dict) -> list[tuple[float, float]]:
    """SnD rounds from the score: [(start, end)] in video seconds. A round ends when either score goes up."""
    sc = d.get("score") or {}
    ends = []
    for line in (sc.get("sa") or [], sc.get("sb") or []):
        for (_, v0), (t1, v1) in zip(line, line[1:]):
            if v1 > v0:
                ends += [float(t1)] * int(v1 - v0)
    ends.sort()
    firsts = [ln[0][0] for ln in (sc.get("sa"), sc.get("sb")) if ln]
    out, start = [], float(min(firsts)) if firsts else 0.0
    for e in ends:
        out.append((start, e)); start = e
    return out


def rounds_in(spans, t0: float, t1: float) -> list[int]:
    """The rounds (1, 2, ...) an away stretch takes up most of."""
    out = []
    for i, (a, b) in enumerate(spans):
        if b > a and (min(b, t1) - max(a, t0)) / (b - a) >= 0.5:
            out.append(i + 1)
    return out


def _still(pts) -> list[tuple[float, float]]:
    """Stretches where a player stays within STILL_PX of where they stopped: [(t0, t1)], gaps allowed (not seen, dead)."""
    out, i = [], 0
    while i < len(pts):
        t0, x0, y0 = pts[i][0], pts[i][1], pts[i][2]
        j = i
        while j + 1 < len(pts) and ((pts[j + 1][1] - x0) ** 2 + (pts[j + 1][2] - y0) ** 2) ** .5 <= STILL_PX:
            j += 1
        if pts[j][0] - t0 >= PART_SEC:
            out.append((float(t0), float(pts[j][0])))
        i = j + 1
    return out


def _merge(ws):
    out = []
    for a, b, how in sorted(ws):
        if out and a <= out[-1][1] + 1:
            out[-1] = (out[-1][0], max(out[-1][1], b), "afk" if "afk" in (out[-1][2], how) else how)
        else:
            out.append((a, b, how))
    return out


def away_guess(d: dict) -> list[dict]:
    """Suggested away time from a VOD's results (the upload file, or a stored VOD's data): [{slot, t0, t1, how}].
    AFK goes by movement: from when they stopped to when they moved again (in SnD it still counts against every round
    it takes up most of, see rounds_in). Left the game: in SnD, whole rounds they're missing from."""
    T = float(d.get("seconds") or 0)
    snd = d.get("mode") == "SND"
    spans = round_spans(d) if snd else []
    if spans and T > spans[-1][1]:
        spans[-1] = (spans[-1][0], max(spans[-1][1], T))
    out = []
    for s, pts in (d.get("positions") or {}).items():
        pts = sorted(pts)
        ws = []
        # standing still: a stretch of AWAY_SEC or more, joined with the still stretches right beside it
        st_ = _still(pts)
        groups, cur = [], []
        for a, b in st_:
            if cur and a - cur[-1][1] <= JOIN_SEC:
                cur.append((a, b))
            else:
                if cur:
                    groups.append(cur)
                cur = [(a, b)]
        if cur:
            groups.append(cur)
        for g in groups:
            if max(b - a for a, b in g) >= AWAY_SEC:
                a, b = g[0][0], g[-1][1]
                if not any(q[0] > b + 1 for q in pts):           # never moved again: away to the end
                    b = T
                ws.append((max(0.0, a - 2), min(T, b + 1) if T else b + 1, "afk"))
        # not on the minimap at all
        if snd:
            miss = [i for i, (a, b) in enumerate(spans) if b - a >= 15 and not any(a + 5 <= q[0] <= b for q in pts)]
            run = []
            for i in miss + [None]:
                if run and (i is None or i != run[-1] + 1):
                    if len(run) >= 2:
                        ws.append((spans[run[0]][0], spans[run[-1]][1], "left"))
                    run = []
                if i is not None:
                    run.append(i)
        else:
            ts = [0.0] + [q[0] for q in pts] + [T]
            for a, b in zip(ts, ts[1:]):
                if b - a >= UNSEEN_SEC:
                    ws.append((a, b, "left"))
        for a, b, how in _merge(ws):
            out.append({"slot": s, "t0": round(a, 2), "t1": round(b, 2), "how": how})
    return sorted(out, key=lambda w: (w["t0"], w["slot"]))


def clean_away(rows, T: float | None = None) -> list[dict]:
    """Away entries as stored: each {slot, t0, t1, how}, in order, with t0 < t1 inside the video."""
    out = []
    for w in rows or []:
        try:
            a, b = float(w["t0"]), float(w["t1"])
        except (KeyError, TypeError, ValueError):
            continue
        if T:
            a, b = max(0.0, min(a, T)), max(0.0, min(b, T))
        if w.get("slot") and b > a:
            out.append({"slot": w["slot"], "t0": round(a, 2), "t1": round(b, 2), "how": w.get("how") if w.get("how") in HOW else "afk"})
    return sorted(out, key=lambda w: (w["t0"], w["slot"]))


def mmss(t: float) -> str:
    t = max(0, int(round(float(t))))
    return f"{t // 60}:{t % 60:02d}"


def parse_mmss(s) -> float | None:
    """'5:40' or '340' as seconds, or None."""
    s = str(s or "").strip()
    m = re.fullmatch(r"(\d{1,3}):([0-5]?\d)(\.\d+)?", s)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2)) + float(m.group(3) or 0)
    if re.fullmatch(r"\d{1,4}(\.\d+)?", s):
        return float(s)
    return None


# ---------------------------------------------------------------- the stored document
def to_doc(up: dict, m: dict, slot_player: dict, alpha: str, cmp_: dict, when: str, away: list | None = None,
           accepted: bool = False) -> tuple[dict, dict | None]:
    """(the VOD document, the minimap picture or None). The picture is kept per map and mode, not per VOD.
    away: the away time kept when attaching (see away_guess). accepted: the small gaps were looked at and the saved
    scoreboard is right, so the VOD counts as matching (the gaps are kept, as accepted_gaps)."""
    data = {k: v for k, v in up.items() if k != "minimap"}
    mm = up.get("minimap")
    doc = {"_id": m["id"], "kind": m["kind"], "title": m.get("title"), "series_id": m.get("series_id"),
           "tournament_id": m.get("tournament_id"), "bmatch": m.get("bmatch"), "mode": m.get("mode"), "map": m.get("map"),
           "players": slot_player, "alpha": alpha, **verdict_fields(cmp_, accepted),
           "header": cmp_["header"], "reader": up.get("reader"), "format": up.get("format", FORMAT),
           "video": up.get("video"), "seconds": up.get("seconds"), "uploaded": when, "data_check": data_check(up),
           "away": clean_away([w for w in away or [] if w.get("slot") in slot_player], up.get("seconds")), "data": data}
    pic = ({"_id": pic_id(m.get("map"), m.get("mode")), "map": m.get("map"), "mode": m.get("mode"), "img": mm["img"], "type": mm.get("type", "png"),
            "w": mm.get("w"), "h": mm.get("h"), "v": mm.get("v") or 1, "updated": when}
           if mm and mm.get("img") and m.get("map") else None)
    return doc, pic


def same_reading(up: dict, doc: dict) -> bool:
    """Is this upload the recording already attached as doc, worked out again? The same video and mode, the same player in each
    row, and the same deaths: who and when, give or take 2 seconds. Who killed them and the rest is what a better reader corrects,
    so that can differ. (Who is who, and everything settled when it was attached, then still holds.)"""
    old = doc.get("data") or {}
    if not up.get("video") or up.get("video") != (doc.get("video") or old.get("video")) or up.get("mode") != doc.get("mode"):
        return False
    if set(up.get("players") or {}) != set(old.get("players") or {}):
        return False

    def fell(d):
        out: dict = {}
        for e in d.get("kills") or []:
            if e.get("victim"):
                out.setdefault(e["victim"], []).append(float(e["t"]))
        return {k: sorted(v) for k, v in out.items()}
    a, b = fell(up), fell(old)
    n = max(sum(map(len, a.values())), sum(map(len, b.values())))
    same = 0
    for s, ts in a.items():
        left = list(b.get(s, []))
        for t in ts:
            hit = min(left, key=lambda u: abs(u - t), default=None)
            if hit is not None and abs(hit - t) <= 2:
                left.remove(hit); same += 1
    return n > 0 and same >= .95 * n


def detail(d: dict | None) -> tuple[int, int]:
    """How much a reading holds beyond the kills: (kills with a weapon, seconds of facing). Readers before 2026.12.24 had neither."""
    d = d or {}
    return (sum(1 for e in d.get("kills") or [] if e.get("weapon")), sum(len(v) for v in (d.get("facing") or {}).values()))


def loses(up: dict, old: dict | None) -> str | None:
    """What would be lost by putting this reading in place of old: an older copy of the same video, rebuilt, can carry the
    newest version number and still have no weapons in it. None when nothing much would be."""
    (w1, f1), (w0, f0) = detail(up), detail(old)
    if w0 and w1 < .8 * w0:
        return f"{'no weapons' if not w1 else f'only {w1} weapons'} (the one attached has {w0})"
    if f0 and f1 < .5 * f0:
        return "less on where players faced than the one attached"
    return None


def verdict_fields(cmp_: dict, accepted: bool = False) -> dict:
    """The verdict as stored on a VOD: {verdict, gaps, accepted, accepted_gaps}. Accepting turns small gaps (or a held
    VOD whose only problems are numbers) into a match; the gaps are kept as accepted_gaps for the record."""
    gaps = [{k: g[k] for k in ("player", "stat", "video", "saved")} for g in cmp_["gaps"]]
    if accepted and gaps and not cmp_["header"]:
        return {"verdict": "match", "gaps": [], "accepted": True, "accepted_gaps": gaps}
    return {"verdict": cmp_["verdict"], "gaps": gaps, "accepted": False, "accepted_gaps": []}


def apply_fixes(m: dict, fixes: dict) -> dict:
    """The saved map with some of its numbers changed (fixes: {(player, stat): value}), for checking before saving."""
    rows = [dict(r, **{st: v for (p, st), v in fixes.items() if p == r["player"]}) for r in m.get("rows") or []]
    return {**m, "rows": rows}


def pic_id(map_name, mode) -> str:
    """A minimap picture is kept per map and mode ("HP:Lithium"): the game draws each mode's own markers on the
    minimap (Hijack's stations, SnD's bomb sites), so Lithium in Hardpoint and Lithium in Hijack each get their own."""
    return f"{mode}:{map_name}"


def team_of(doc: dict, slot: str) -> str:
    """The saved team (A or B) a VOD slot played for."""
    a = doc.get("alpha", "A")
    return a if slot[0] == "A" else ("B" if a == "A" else "A")


def as_players(doc: dict) -> dict:
    """The VOD's results with slots swapped for saved player names, for the figures."""
    P = doc.get("players") or {}
    d = doc.get("data") or {}
    nm = lambda s: P.get(s) if s else None  # noqa: E731
    kills = [{**e, "killer": nm(e.get("killer")), "victim": nm(e.get("victim"))} for e in d.get("kills") or []]
    return {"kills": kills, "lines": {P[s]: v for s, v in (d.get("lines") or {}).items() if s in P},
            "positions": {P[s]: v for s, v in (d.get("positions") or {}).items() if s in P},
            "team": {p: team_of(doc, s) for s, p in P.items()}}