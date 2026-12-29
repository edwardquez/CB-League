"""Wrapped: a player's season as a story of slides, one folder per title (bo7/<player>.html).

The slides are finished pages: their numbers are fixed, because a title only gets a Wrapped once its season is over.
This module puts every player's slides, the player that runs them (player.js) and the frame (player.css) into a single page
for pages/13_Wrapped.py to show. The page is the same whoever is picked, so the music carries on from one player to the next;
the app tells it who to show with now().

Clips, pictures and songs are not in the repo (share/ holds the ones that Save as Image and Save as Video hand out). They are read from static/wrapped/<title>/ on this computer, or from an
online copy of that folder once .streamlit/secrets.toml has its address:

    [wrapped]
    media_url = "https://…"        # the folder that holds bo7/
"""
from __future__ import annotations

import mimetypes
import re
from functools import lru_cache
from html import escape
from pathlib import Path

from cbl.config import ROOT

mimetypes.add_type("audio/mp4", ".m4a")       # so every computer serves the songs and pictures as what they are
mimetypes.add_type("image/webp", ".webp")
HERE = Path(__file__).resolve().parent
MEDIA = ROOT / "static" / "wrapped"
PLAYERS = {"bo7": ["Arath", "Carl", "Miguel", "Vera", "Sal", "Jason", "Fonz", "Ed"]}    # in the order they're listed


def titles() -> list[str]:
    """Titles with a Wrapped, newest first, by the app's own ids (BO7)."""
    return [t.upper() for t in reversed(PLAYERS)]


def players(title: str) -> list[str]:
    return [p for p in PLAYERS.get(title.lower(), []) if (HERE / title.lower() / f"{p.lower()}.html").exists()]


def media_url(online: str | None, title: str) -> str | None:
    """Where the clips are: the online copy if there is one, else this computer's folder, else None.
    Never the bucket's own address: nothing limits that one, so every view could end up on a bill (see scripts/clips_worker.js)."""
    online = str(online or "").strip().rstrip("/")
    if online and not re.search(r"\.r2\.(dev|cloudflarestorage\.com)", online, re.I):
        return f"{online}/{title.lower()}/"
    return f"app/static/wrapped/{title.lower()}/" if (MEDIA / title.lower() / "media.json").exists() else None


@lru_cache(maxsize=16)
def _text(path: Path, stamp: float) -> str:
    return path.read_text(encoding="utf-8")


def _read(path: Path) -> str:
    return _text(path, path.stat().st_mtime)     # read again only after the file changes


def best_map(title: str, player: str) -> str:
    """The player's best map, as their own Your Map slide has it: the picture behind the page."""
    m = re.search(r"maps/back_(\w+)\.webp", _read(HERE / title.lower() / f"{player.lower()}.html"))
    return m.group(1) if m else "Hacienda"


def now(title: str, player: str, slide: str = "", dark: bool = False) -> str:
    """The note the page reads to know whose Wrapped to show, which slide a link asked for, and the app's theme."""
    return (f'<div class="wr-now" data-season="{escape(title, quote=True)}" data-player="{escape(player, quote=True)}"'
            f' data-slide="{escape(slide, quote=True)}" data-dark="{int(dark)}"></div>')


def page(title: str, media: str) -> str:
    """The whole page for one title, ready for an iframe."""
    folder = HERE / title.lower()
    slides = "\n".join(f"<template id=\"w-{p.lower()}\" data-name=\"{escape(p, quote=True)}\">\n{_read(folder / f'{p.lower()}.html')}</template>"
                       for p in players(title))
    if media.startswith("http"):                 # clips on another address: see own() in player.js
        slides = re.sub(r"@media/([\w./-]+\.(?:mp4|m4a))", r"@media/\1?app", slides)
        slides = re.sub(r'(poster="@media/[\w./-]+)"', r'\1?app"', slides)       # (a clip's still is asked for the same way as the clip)
    slides = slides.replace("@media/", media)
    return ("<!doctype html>\n"
            f"<html lang=\"en\" data-media=\"{escape(media, quote=True)}\" data-season=\"{escape(title, quote=True)}\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            f"<title>Wrapped</title>\n<style>\n{_read(HERE / 'fonts.css')}{_read(HERE / 'player.css')}</style>\n</head>\n<body>\n"
            "<div id=\"back\"></div>\n<div id=\"frame\"><div id=\"stage\"></div></div>\n"
            "<div id=\"hint\">Tap right for next,<br>left for back</div>\n"
            "<div id=\"act\"><button type=\"button\" id=\"whole\" hidden></button><button type=\"button\" id=\"minute\" hidden></button>"
            "<button type=\"button\" id=\"video\" hidden></button><button type=\"button\" id=\"copy\"></button>"
            "<button type=\"button\" id=\"image\"></button><button type=\"button\" id=\"full\"><span class=\"l\">Full Screen</span><span class=\"s\">Full Screen</span></button></div>\n"
            f"<div id=\"slides\" hidden></div>\n{slides}\n<script>\n{_read(HERE / 'player.js')}Wrapped.run();\n</script>\n</body>\n</html>")
