"""Ingestion des communiqués officiels (Fed, FDIC, Trésor). Contenu du domaine public (US Government works)."""
from __future__ import annotations

import json

from ingest.common import CACHE, fetch, load_curation

UA = {"User-Agent": "Mozilla/5.0 (compatible; Desk-V0 personal research prototype)"}


def run() -> list:
    out = []
    for r in load_curation("releases.json"):
        if r.get("archive_ts"):
            # version archivée au moment de la publication (Internet Archive), pour le point-in-time :
            # la page actuelle a pu être modifiée après coup.
            src = f"https://web.archive.org/web/{r['archive_ts']}id_/{r['url']}"
            body, meta = fetch(src, "releases", r["id"] + ".html", headers=UA, min_interval=1.0)
            meta["archived_at"] = r["archive_ts"]
        else:
            body, meta = fetch(r["url"], "releases", r["id"] + ".html", headers=UA, min_interval=0.3)
        out.append({**r, "provenance": meta, "cache_key": r["id"] + ".html"})
        print(f"  {r['id']:22s} {meta['bytes']:>8d} o  sha256 {meta['sha256'][:12]}")
    (CACHE / "releases_normalized.json").write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    run()
