"""Reads (cached) and the writes the Scorekeeper makes."""
from __future__ import annotations

import datetime as dt

import pandas as pd
import streamlit as st

from cbl.db import COLLECTIONS, T_COLLECTIONS, VOD_COLLECTIONS, get_db
from cbl.engine import Engine


@st.cache_data(ttl=600, show_spinner=False)
def _load_docs_cached() -> dict:
    db = get_db()
    return {name: list(db[name].find()) for name in COLLECTIONS}


@st.cache_data(ttl=600, show_spinner=False)
def _load_tdocs_cached() -> dict:
    db = get_db()
    return {name: list(db[name].find()) for name in T_COLLECTIONS}


# ---------------------------------------------------------------- practice mode
# The Scorekeeper and Tournaments pages can run against a private in-memory copy of the data (mongomock)
# that lives only in this browser session. Reads and writes on those pages then go to that copy, so test
# series and test brackets never reach MongoDB, and every other page keeps showing the real data.
# The Film Room can read that copy too (see practice_here), so VOD results attached in practice show there.
def _page_hash() -> str | None:
    """The page this run is drawing (Streamlit's id for it), or None outside a page run."""
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        ctx = get_script_run_ctx()
        return getattr(ctx, "page_script_hash", None) if ctx else None
    except Exception:
        return None


def practice_here() -> bool:
    """Called at the top of a read-only page (the Film Room): while practice mode is on, this page reads the
    practice copy instead of the real data. Only the page that calls it is affected. Returns True if it's on."""
    ss = st.session_state
    h = _page_hash()
    if h:
        ss.setdefault("_practice_pages", set()).add(h)
    return practice_db() is not None


def practice_db():
    ss = st.session_state
    if not (ss.get("practice") and "practice_db" in ss):
        return None
    if ss.get("_on_scorekeeper"):
        return ss["practice_db"]
    h = _page_hash()
    if h and h in ss.get("_practice_pages", ()):
        return ss["practice_db"]
    return None


def start_practice() -> None:
    import copy
    import mongomock
    sandbox = mongomock.MongoClient()["practice"]
    real = {**_load_docs_cached(), **_load_tdocs_cached(), **{name: list(get_db()[name].find()) for name in VOD_COLLECTIONS}}
    for name in COLLECTIONS + T_COLLECTIONS + VOD_COLLECTIONS:
        if real.get(name):
            sandbox[name].insert_many(copy.deepcopy(real[name]))
    st.session_state["practice_db"] = sandbox
    st.session_state["practice"] = True
    st.session_state.pop("_practice_engines", None)


def stop_practice() -> None:
    st.session_state["practice"] = False
    st.session_state.pop("practice_db", None)
    st.session_state.pop("_practice_engines", None)


def load_docs() -> dict:
    pdb = practice_db()
    if pdb is not None:
        return {name: list(pdb[name].find()) for name in COLLECTIONS}
    return _load_docs_cached()


@st.cache_resource(show_spinner=False, max_entries=8)
def _engine(title, version: str) -> Engine:
    return Engine(load_docs(), title)


@st.cache_resource(show_spinner=False)
def _rev() -> dict:
    return {"n": 0}  # shared by every session: bumped on each write


def version() -> str:
    d = load_docs()
    return "|".join(f"{k}:{len(v)}" for k, v in d.items()) + "|" + str(_rev()["n"])


def engine(title: str | None) -> Engine:
    if practice_db() is not None:
        # practice data is private to this browser session, so its engines are cached here (not shared),
        # and dropped whenever something is saved in practice (see refresh)
        cache = st.session_state.setdefault("_practice_engines", {})
        key = (title, st.session_state.get("_practice_rev", 0))
        if key not in cache:
            cache.clear() if len(cache) > 6 else None
            cache[key] = Engine(load_docs(), title)
        return cache[key]
    return _engine(title, version())


def refresh() -> None:
    if practice_db() is not None:
        # a practice save: only this session's practice engines go stale
        st.session_state["_practice_rev"] = st.session_state.get("_practice_rev", 0) + 1
        st.session_state.pop("_practice_engines", None)
        return
    _load_docs_cached.clear()
    _load_tdocs_cached.clear()
    _vod_index_cached.clear()
    _vod_cached.clear()
    _minimap_cached.clear()
    _vod_links_cached.clear()
    _rev()["n"] += 1


# ---------------------------------------------------------------- titles / seasons
def titles() -> dict:
    return {t["_id"]: t for t in sorted(load_docs()["titles"], key=lambda t: t.get("order", 0))}


def titles_with_data() -> list[str]:
    have = {s["title"] for s in load_docs()["series"]}
    return [t for t in titles() if t in have]


def current_title() -> str:
    ts = titles()
    for t, d in ts.items():
        if d.get("current"):
            return t
    return list(ts)[-1] if ts else "BO7"


def season_options(allow_all: bool = True) -> list[tuple[str, str]]:
    """(value, label): current title first, then older ones, then All time."""
    ts = titles(); opts = []
    for tid in sorted(ts, key=lambda t: -ts[t].get("order", 0)):
        opts.append((tid, f"{ts[tid]['name']} ({ts[tid]['year']})"))
    if allow_all:
        opts.append(("ALL", "All time"))
    return opts


def default_season() -> str:
    cur = current_title()
    have = titles_with_data()
    return cur if cur in have else (have[-1] if have else cur)


def season_label(value: str) -> str:
    if value == "ALL":
        return "All time · every title"
    t = titles().get(value, {})
    return f"{t.get('name', value)} · {t.get('year', '')}"


# ---------------------------------------------------------------- writes
def _db():
    pdb = practice_db()
    return pdb if pdb is not None else get_db()


def add_player(name: str, gamertag: str | None) -> None:
    tags = [{"tag": gamertag.strip(), "since": dt.date.today().isoformat()}] if gamertag else []
    _db().players.update_one({"_id": name.strip()}, {"$setOnInsert": {"gamertags": tags, "active": True}}, upsert=True)
    refresh()


def add_gamertag(name: str, tag: str) -> None:
    _db().players.update_one({"_id": name}, {"$push": {"gamertags": {"tag": tag.strip(), "since": dt.date.today().isoformat()}}})
    refresh()


def next_series_no(title: str) -> int:
    nums = [s["series_no"] for s in load_docs()["series"] if s["title"] == title]
    return (max(nums) + 1) if nums else 1


def create_series(title: str, date, fmt: str, best_of: int, team_a: list[str], team_b: list[str],
                  public_note: str | None, private_note: str | None) -> str:
    no = next_series_no(title); sid = f"{title}-S{no:03d}"
    _db().series.insert_one({"_id": sid, "title": title, "series_no": no, "date": pd.Timestamp(date).date().isoformat(),
                             "format": fmt, "best_of": int(best_of), "team_a": team_a, "team_b": team_b,
                             "public_note": public_note or None, "private_note": private_note or None,
                             "status": "open", "result_override": None})
    refresh()
    return sid


def save_veto(sid: str, veto: dict | None) -> None:
    """The finished map veto for a series (cbl/veto.py), or None to clear it."""
    _db().series.update_one({"_id": sid}, {"$set": {"veto": veto}}); refresh()


def update_series(sid: str, **fields) -> None:
    _db().series.update_one({"_id": sid}, {"$set": fields}); refresh()


def next_match_no(title: str) -> int:
    nums = [int(m["_id"].split("-M")[-1]) for m in load_docs()["matches"] if m["title"] == title]
    return (max(nums) + 1) if nums else 1


def save_map(series: dict, mode: str, map_name: str, score_a: int, score_b: int, length_sec, board: str,
             rows: list[dict], match_id: str | None = None, extra: dict | None = None) -> str:
    """extra: optional map facts kept on the match, e.g. {"picked_by": "A", "side": "good", "side_by": "B"} from the veto."""
    db = _db(); title = series["title"]
    if match_id is None:
        match_id = f"{title}-M{next_match_no(title):03d}"
        map_no = 1 + sum(1 for m in load_docs()["matches"] if m["series_id"] == series["_id"])
    else:
        map_no = next(m["map_no"] for m in load_docs()["matches"] if m["_id"] == match_id)
    winner = "A" if score_a > score_b else "B"
    db.matches.replace_one({"_id": match_id}, {"_id": match_id, "title": title, "series_id": series["_id"], "map_no": map_no,
                                               "mode": mode, "map": map_name, "score_a": int(score_a), "score_b": int(score_b),
                                               "winner": winner, "length_sec": length_sec, "board": board, **(extra or {})}, upsert=True)
    db.player_matches.delete_many({"match_id": match_id})
    docs = []
    for r in rows:
        d = {"_id": f"{match_id}-{r['player']}", "title": title, "series_id": series["_id"], "match_id": match_id,
             "player": r["player"], "team": r["team"], "mode": mode, "map": map_name, "result": "W" if r["team"] == winner else "L"}
        d.update({k: v for k, v in r.items() if k not in ("player", "team")})
        docs.append(d)
    if docs:
        db.player_matches.insert_many(docs)
    refresh()
    return match_id


def delete_map(match_id: str) -> None:
    db = _db(); db.matches.delete_one({"_id": match_id}); db.player_matches.delete_many({"match_id": match_id})
    db.vods.delete_one({"_id": match_id}); refresh()


def save_title(doc: dict, log_text: str) -> None:
    db = _db(); db.titles.replace_one({"_id": doc["_id"]}, doc, upsert=True)
    db.settings_log.insert_one({"_id": f"{doc['_id']}-{dt.datetime.now().strftime('%Y%m%d%H%M%S%f')}", "title": doc["_id"],
                                "date": dt.date.today().isoformat(), "text": log_text})
    refresh()


def backup_csv() -> bytes:
    """Every series, map and player stat in one CSV (one row per player per map)."""
    d = load_docs()
    pm = pd.DataFrame(d["player_matches"]); m = pd.DataFrame(d["matches"]); s = pd.DataFrame(d["series"])
    if pm.empty:
        return b""
    m = m.rename(columns={"_id": "match_id"}).drop(columns=["title", "mode", "map", "series_id"], errors="ignore")
    s = s.rename(columns={"_id": "series_id"})[["series_id", "series_no", "date", "format", "best_of", "public_note", "private_note"]]
    out = pm.merge(m, on="match_id", how="left").merge(s, on="series_id", how="left")
    return out.to_csv(index=False).encode("utf-8")


# ---------------------------------------------------------------- tournaments
# Separate collections: none of this is read by load_docs(), so tournament games never reach the Series
# Log, standings, MAR, records or any other page.
def load_tdocs() -> dict:
    pdb = practice_db()
    if pdb is not None:
        return {name: list(pdb[name].find()) for name in T_COLLECTIONS}
    return _load_tdocs_cached()


def next_tournament_id() -> str:
    nums = [int(t["_id"][1:]) for t in load_tdocs()["tournaments"] if str(t["_id"])[1:].isdigit()]
    return f"T{(max(nums) + 1) if nums else 1:03d}"


def save_tournament(doc: dict) -> None:
    _db().tournaments.replace_one({"_id": doc["_id"]}, doc, upsert=True)
    refresh()


def delete_tournament(tid: str) -> None:
    db = _db()
    db.tournaments.delete_one({"_id": tid}); db.t_matches.delete_many({"tournament_id": tid})
    db.t_player_matches.delete_many({"tournament_id": tid})
    db.vods.delete_many({"tournament_id": tid})
    refresh()


def save_tmap(t: dict, bmatch: str, team_a: str, team_b: str, mode: str, map_name: str, score_a: int, score_b: int,
              length_sec, board: str, rows: list[dict], map_id: str | None = None) -> str:
    """One tournament map. rows: {player, team: A|B, stats...}. team_a / team_b are tournament team ids."""
    db = _db(); tid = t["_id"]
    mine = [m for m in load_tdocs()["t_matches"] if m["tournament_id"] == tid and m["bmatch"] == bmatch]
    if map_id is None:
        map_no = 1 + max([m["map_no"] for m in mine], default=0)
        map_id = f"{tid}-{bmatch}-{map_no}"
    else:
        map_no = next(m["map_no"] for m in mine if m["_id"] == map_id)
    winner = "A" if score_a > score_b else "B"
    db.t_matches.replace_one({"_id": map_id}, {"_id": map_id, "tournament_id": tid, "title": t.get("title"), "bmatch": bmatch, "map_no": map_no,
                                               "team_a": team_a, "team_b": team_b, "mode": mode, "map": map_name, "score_a": int(score_a),
                                               "score_b": int(score_b), "winner": winner, "length_sec": length_sec, "board": board,
                                               "date": t.get("date")}, upsert=True)
    db.t_player_matches.delete_many({"map_id": map_id})
    docs = []
    for r in rows:
        d = {"_id": f"{map_id}-{r['player']}", "tournament_id": tid, "title": t.get("title"), "map_id": map_id, "bmatch": bmatch,
             "player": r["player"], "team": r["team"], "team_id": team_a if r["team"] == "A" else team_b, "mode": mode, "map": map_name,
             "result": "W" if r["team"] == winner else "L"}
        d.update({k: v for k, v in r.items() if k not in ("player", "team")})
        docs.append(d)
    if docs:
        db.t_player_matches.insert_many(docs)
    refresh()
    return map_id


def delete_tmap(map_id: str) -> None:
    db = _db(); db.t_matches.delete_one({"_id": map_id}); db.t_player_matches.delete_many({"map_id": map_id})
    db.vods.delete_one({"_id": map_id}); refresh()


def clear_tmatch(tid: str, bmatch: str) -> None:
    """Undo a bracket match: its maps, player stats and any winner-only result."""
    db = _db()
    db.t_matches.delete_many({"tournament_id": tid, "bmatch": bmatch})
    db.t_player_matches.delete_many({"tournament_id": tid, "bmatch": bmatch})
    db.vods.delete_many({"tournament_id": tid, "bmatch": bmatch})
    db.tournaments.update_one({"_id": tid}, {"$unset": {f"manual.{bmatch}": ""}})
    refresh()

# ---------------------------------------------------------------- VOD results
# Detail on top of a saved map (cbl/vod_store.py). Kept out of load_docs(), so every other page loads as fast as before:
# the index is small (no results), and one map's results are fetched only when something shows them.
@st.cache_data(ttl=600, show_spinner=False)
def _vod_index_cached() -> list[dict]:
    return list(get_db().vods.find({}, {"data": 0}))


@st.cache_data(ttl=600, show_spinner=False, max_entries=64)
def _vod_cached(map_id: str) -> dict | None:
    return get_db().vods.find_one({"_id": map_id})


@st.cache_data(ttl=3600, show_spinner=False, max_entries=32)
def _minimap_cached(key: str) -> dict | None:
    return get_db().vod_minimaps.find_one({"_id": key})


@st.cache_data(ttl=600, show_spinner=False)
def _vod_links_cached() -> dict:
    return {d["_id"]: d.get("url") for d in get_db().vod_links.find()}


def vod_links() -> dict:
    """Each map's overlay video (scripts/vod_render.py), as a YouTube link: {map id: link}."""
    pdb = practice_db()
    return {d["_id"]: d.get("url") for d in pdb.vod_links.find()} if pdb is not None else _vod_links_cached()


def save_vod_link(key: str, url: str | None) -> None:
    """Save (or, with no link, remove) a map's overlay video link (key: the map's id)."""
    db = _db()
    if url:
        db.vod_links.replace_one({"_id": key}, {"_id": key, "url": url.strip(), "updated": dt.datetime.now().isoformat(timespec="seconds")}, upsert=True)
    else:
        db.vod_links.delete_one({"_id": key})
    refresh()


def vod_index() -> list[dict]:
    """Every attached VOD, without its results: which maps have one, who played, the verdict."""
    pdb = practice_db()
    return list(pdb.vods.find({}, {"data": 0})) if pdb is not None else _vod_index_cached()


def vod(map_id: str) -> dict | None:
    """One map's VOD results, or None."""
    pdb = practice_db()
    return pdb.vods.find_one({"_id": map_id}) if pdb is not None else _vod_cached(map_id)


def vod_minimap(name: str, mode: str) -> dict | None:
    """One map's minimap picture in one mode (pictures are kept per map and mode, see vod_store.pic_id)."""
    from cbl.vod_store import pic_id
    key = pic_id(name, mode)
    pdb = practice_db()
    return pdb.vod_minimaps.find_one({"_id": key}) if pdb is not None else _minimap_cached(key)


def save_vod(doc: dict, minimap: dict | None) -> None:
    """Attach (or replace) one map's VOD results. The saved map and its stats are not touched."""
    db = _db()
    db.vods.replace_one({"_id": doc["_id"]}, doc, upsert=True)
    if minimap:                     # a newer picture replaces the one kept, unless that one was made the cleaner way
        old = db.vod_minimaps.find_one({"_id": minimap["_id"]}, {"v": 1})
        if not old or (minimap.get("v") or 1) >= (old.get("v") or 1):
            db.vod_minimaps.replace_one({"_id": minimap["_id"]}, minimap, upsert=True)
    refresh()


def update_vod(map_id: str, fields: dict) -> None:
    """Change an attached VOD: its away time (a player AFK or gone), its verdict once gaps are accepted. Only the VOD
    changes here; a saved map's numbers change only through fix_saved_stats."""
    _db().vods.update_one({"_id": map_id}, {"$set": fields}); refresh()


def refresh_vods(ups: dict) -> None:
    """Newer workings-out of recordings already attached (ups: {map id: upload}): their detail is replaced, and who is who, the
    away time and the check stay as they were settled."""
    from cbl.vod_store import data_check
    db = _db()
    for map_id, up in ups.items():
        db.vods.update_one({"_id": map_id}, {"$set": {"data": {k: v for k, v in up.items() if k != "minimap"}, "reader": up.get("reader"), "seconds": up.get("seconds"),
                                                      "data_check": data_check(up)}})
    refresh()


def save_vod_away(map_id: str, away: list[dict]) -> None:
    update_vod(map_id, {"away": away})


def fix_saved_stats(target: dict, fixes: dict) -> None:
    """Correct numbers on a saved map (fixes: {(player, stat): value}) from the VOD check, when the saved scoreboard was
    the one that was wrong. target: a vod_targets() row (league or tournament map)."""
    if not fixes:
        return
    db = _db()
    coll, key = (db.player_matches, "match_id") if target.get("kind") != "tournament" else (db.t_player_matches, "map_id")
    for (p, stat), v in fixes.items():
        coll.update_one({key: target["id"], "player": p}, {"$set": {stat: v}})
    refresh()


def delete_vod(map_id: str) -> None:
    _db().vods.delete_one({"_id": map_id}); refresh()


def vod_targets() -> list[dict]:
    """Every saved map a VOD could be attached to, league and tournament, with its player rows:
    [{id, kind, label, sub, date, title, series_id | tournament_id, bmatch, mode, map, score_a, score_b, rows}]."""
    d, td = load_docs(), load_tdocs()
    ts = titles()
    series = {s["_id"]: s for s in d["series"]}
    by_match: dict = {}
    for r in d["player_matches"]:
        by_match.setdefault(r["match_id"], []).append(r)
    out = []
    for m in d["matches"]:
        s = series.get(m["series_id"], {})
        out.append({"id": m["_id"], "kind": "league", "title": m.get("title"), "series_id": m["series_id"], "mode": m["mode"],
                    "map": m["map"], "score_a": m["score_a"], "score_b": m["score_b"], "date": s.get("date"),
                    "label": f"{ts.get(m.get('title'), {}).get('short', m.get('title'))} Series {s.get('series_no', '?')} · Map {m['map_no']}",
                    "short": f"Series {s.get('series_no', '?')} · Map {m['map_no']}",
                    "team_a": " · ".join(s.get("team_a", [])), "team_b": " · ".join(s.get("team_b", [])),
                    "rows": by_match.get(m["_id"], [])})
    tours = {t["_id"]: t for t in td["tournaments"]}
    by_tmap: dict = {}
    for r in td["t_player_matches"]:
        by_tmap.setdefault(r["map_id"], []).append(r)
    for m in td["t_matches"]:
        t = tours.get(m["tournament_id"], {})
        tnames = {tm["id"]: tm.get("name") for tm in t.get("teams", [])}
        labs = [x.get("label") or x["id"] for x in t.get("matches", [])]            # "Winners Final"; two of a name are numbered
        k_ = next((i for i, x in enumerate(t.get("matches", [])) if x["id"] == m["bmatch"]), None)
        mname = m["bmatch"] if k_ is None else labs[k_] + (f", Match {labs[:k_ + 1].count(labs[k_])}" if labs.count(labs[k_]) > 1 else "")
        out.append({"id": m["_id"], "kind": "tournament", "title": m.get("title"), "tournament_id": m["tournament_id"],
                    "bmatch": m["bmatch"], "mode": m["mode"], "map": m["map"], "score_a": m["score_a"], "score_b": m["score_b"],
                    "date": m.get("date") or t.get("date"), "label": f"{t.get('name', 'Tournament')} · {mname} · Map {m['map_no']}",
                    "team_a": tnames.get(m.get("team_a"), "Team A"), "team_b": tnames.get(m.get("team_b"), "Team B"),
                    "rows": by_tmap.get(m["_id"], [])})
    return out