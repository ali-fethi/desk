"""Conversion HTML → paragraphes ancrés (id stable, section), pour lecture et citation."""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

BLOCK = ["p", "div", "td", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr"]
ITEM_RE = re.compile(r"^(Item\s+\d+[A-C]?\.)\s", re.I)


def html_to_blocks(html: bytes, *, table_rows: bool = True) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    for t in soup(["script", "style", "noscript", "header", "footer", "nav"]):
        t.decompose()
    for t in soup.find_all(lambda x: x.name and x.name.startswith("ix:header")):
        t.decompose()
    blocks: list[dict] = []
    section = "Début du document"
    seen = set()
    for el in soup.find_all(["p", "div", "tr", "h1", "h2", "h3", "h4", "li"]):
        # ne garder que les éléments feuilles (pas de bloc enfant)
        if el.name == "div" and el.find(["div", "p", "table"]):
            continue
        if el.name in ("p", "li", "h1", "h2", "h3", "h4") and el.find_parent("tr"):
            continue
        if el.name == "div" and el.find_parent("tr"):
            continue
        if el.name == "tr":
            cells = [c.get_text(" ", strip=True) for c in el.find_all(["td", "th"])]
            cells = [c for c in cells if c and c not in ("$", "%", ")")]
            text = " | ".join(cells)
            kind = "row"
        else:
            text = el.get_text(" ", strip=True)
            kind = "p"
        text = re.sub(r"\s+", " ", text).replace("\xa0", " ").strip()
        if not text or len(text) < 2:
            continue
        key = (text, kind)
        if kind == "p" and len(text) > 40 and key in seen:
            continue
        seen.add(key)
        m = ITEM_RE.match(text)
        if kind == "p" and m and len(text) < 160:
            section = text
        blocks.append({"id": f"b{len(blocks):05d}", "kind": kind, "section": section, "text": text})
    return blocks
