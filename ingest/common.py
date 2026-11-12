"""Outils partagés par les scripts d'ingestion : cache local, HTTP identifié, empreintes."""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
CACHE = ROOT / "data" / "cache"
CURATION = Path(__file__).resolve().parent / "curation"
CACHE.mkdir(parents=True, exist_ok=True)

GENERIC_UA = "Desk-V0 personal research prototype (python-httpx)"


def sec_user_agent() -> str:
    ua = os.environ.get("SEC_USER_AGENT", "").strip().strip('"')
    if not ua or "@" not in ua:
        raise SystemExit(
            "SEC_USER_AGENT absent ou sans email dans .env : la SEC exige « Nom email ». Ingestion EDGAR interrompue."
        )
    return ua


def cache_path(namespace: str, key: str) -> Path:
    safe = key.replace("/", "_").replace("?", "_").replace("&", "_").replace("=", "-")
    p = CACHE / namespace / safe
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def fetch(url: str, namespace: str, key: str, *, headers: dict | None = None, refresh: bool = False,
          min_interval: float = 0.0) -> tuple[bytes, dict]:
    """Télécharge une URL avec cache. Renvoie (contenu, métadonnées de provenance)."""
    p = cache_path(namespace, key)
    meta_p = p.with_name(p.name + ".meta.json")
    if p.exists() and meta_p.exists() and not refresh:
        return p.read_bytes(), json.loads(meta_p.read_text())
    if min_interval:
        time.sleep(min_interval)
    h = {"User-Agent": GENERIC_UA}
    h.update(headers or {})
    r = httpx.get(url, headers=h, timeout=60, follow_redirects=True)
    if r.status_code >= 400:
        raise RuntimeError(f"HTTP {r.status_code} pour {redact(url)} : {r.text[:300]}")
    body = r.content
    meta = {
        "url": redact(url),
        "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "http_status": r.status_code,
        "content_type": r.headers.get("content-type", ""),
        "sha256": hashlib.sha256(body).hexdigest(),
        "bytes": len(body),
    }
    p.write_bytes(body)
    meta_p.write_text(json.dumps(meta, indent=2))
    return body, meta


def redact(url: str) -> str:
    """Retire toute clé d'API d'une URL avant de l'écrire (cache, couche de preuves, journaux)."""
    import re
    return re.sub(r"(api_key=)[^&]+", r"\1REDACTED", url)


def load_curation(name: str):
    return json.loads((CURATION / name).read_text())
