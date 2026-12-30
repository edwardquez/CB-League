"""Oreo, the league cat, lying on the league's name at the top of the menu (and in the bar at the top of a phone). cbl/ui/logo.js draws him; his
colours in each theme are here."""
from __future__ import annotations

from cbl.config import ROOT

JS = (ROOT / "cbl" / "ui" / "logo.js").read_text(encoding="utf-8")


def colors(c: dict, dark: bool) -> str:
    """For styles.py. He's black in both themes; in the dark one a thin edge of light sets him off from the menu behind him."""
    own = (dict(fur="#040405", rim="#6E86AA", rw="1.25", tw="5.65", wu="transparent", w="#F4F5F2", sheen="#36435A", ear="#33292E", earh="#9A9096", y="#E8C944", nose="#4A5262") if dark else
           dict(fur="#070809", rim="#070809", rw=".3", tw="4.4", wu="rgba(70,84,90,.6)", w="#FFFFFF", sheen="#343C46", ear="#4A3D42", earh="#A89EA3", y="#E8C233", nose="#474E58"))
    return "; ".join(f"--{k}: {v}" for k, v in dict(i=c["ink"], **own).items())
