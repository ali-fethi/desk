"""Base de cours du professeur : PDF d'Ali rangés dans cours/, indexés en local (SQLite FTS5, page par page).

- Les cours servent pour les MÉTHODES (comptabilité, valorisation, DCF, LBO, fusions). Les FAITS viennent des sources primaires.
- L'index est local (cours/index.db, non versionné). Les passages retrouvés pour répondre à une question sont envoyés à l'API
  du modèle (Anthropic) avec la question, au moment du traitement, comme tout résultat d'outil du professeur.
- Le professeur cite le passage utilisé : [cours: <titre>, p. <page>].

Usage : python -m server.cours   (reconstruit l'index)
"""
from __future__ import annotations

import re
import sqlite3
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "cours"
DB = DIR / "index.db"
TITLES = {  # nom de fichier → titre court cité par le professeur
    "1.-Accounting-Guide WS.pdf": "BIWS, Accounting Guide",
    "3- Valuation-Guide.pdf": "BIWS, Valuation Guide",
    "4-Equity-Value-Enterprise-Value-Metrics-Multiples.pdf": "BIWS, Equity Value, Enterprise Value, Metrics & Multiples",
    "5- DCF-Guide.pdf": "BIWS, DCF Guide",
    "6- Bridge _ equity value.pdf": "BIWS, Bridge to Equity Value",
    "7- lbo.pdf": "BIWS, LBO Guide",
    "8-merger_model.pdf": "BIWS, Merger Model Guide",
    "WSP The Red Book (TRB).pdf": "Wall Street Prep, The Red Book",
}


def _pages(pdf: Path) -> list[str]:
    out = subprocess.run(["pdftotext", "-q", "-enc", "UTF-8", "-layout", str(pdf), "-"], capture_output=True, timeout=300)
    return out.stdout.decode("utf-8", "replace").split("\f")


def build() -> dict:
    DIR.mkdir(exist_ok=True)
    if DB.exists():
        DB.unlink()
    c = sqlite3.connect(DB)
    c.execute("CREATE VIRTUAL TABLE passages USING fts5(doc, title, page UNINDEXED, text, tokenize='unicode61 remove_diacritics 2')")
    stats = {}
    for pdf in sorted(DIR.glob("*.pdf")):
        title = TITLES.get(pdf.name, pdf.stem)
        n = 0
        for i, page in enumerate(_pages(pdf), start=1):
            txt = re.sub(r"[ \t]+", " ", page)
            txt = re.sub(r"\n\s*\n+", "\n", txt).strip()
            if len(txt) < 80:
                continue
            # pages longues : morceaux d'environ 1 500 caractères, coupés sur une fin de ligne
            chunk = ""
            for line in txt.split("\n"):
                if len(chunk) + len(line) > 1500 and chunk:
                    c.execute("INSERT INTO passages VALUES (?,?,?,?)", (pdf.name, title, i, chunk.strip()))
                    n += 1
                    chunk = ""
                chunk += line + "\n"
            if chunk.strip():
                c.execute("INSERT INTO passages VALUES (?,?,?,?)", (pdf.name, title, i, chunk.strip()))
                n += 1
        stats[title] = n
    c.commit()
    c.close()
    return stats


def search(query: str, k: int = 5) -> list[dict]:
    """Passages les plus pertinents (BM25). Requête en mots-clés, idéalement en anglais (les cours sont en anglais)."""
    if not DB.exists():
        return []
    words = [w for w in re.findall(r"[\w'-]+", query.lower()) if len(w) > 2]
    if not words:
        return []
    fts = " OR ".join(f'"{w}"' for w in words[:12])
    c = sqlite3.connect(DB)
    rows = c.execute("SELECT title, page, snippet(passages, 3, '', '', ' … ', 64), text, bm25(passages) FROM passages WHERE passages MATCH ? "
                     "ORDER BY bm25(passages) LIMIT ?", (fts, k)).fetchall()
    c.close()
    return [{"cours": t, "page": p, "citation": f"[cours: {t}, p. {p}]", "extrait": txt[:1400]} for t, p, _snip, txt, _s in rows]


if __name__ == "__main__":
    import json
    print(json.dumps(build(), ensure_ascii=False, indent=1))
    print(json.dumps(search("accretion dilution cost of debt foregone interest", 2), ensure_ascii=False, indent=1)[:1500])
