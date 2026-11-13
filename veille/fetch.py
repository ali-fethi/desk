"""HTTP de la veille : cache disque avec durée de vie, identification adaptée au site.
L'identification SEC (nom + email d'Ali) n'est envoyée qu'à sec.gov ; partout ailleurs, une identification générique."""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from urllib.parse import urlparse

import httpx

from ingest.common import redact, sec_user_agent
from veille.config import CACHE_DIR, GENERIC_UA

_last = {}
_lock = threading.Lock()
MIN_INTERVAL = {"www.sec.gov": 0.15, "data.sec.gov": 0.15, "api.gdeltproject.org": 12}


def _headers(url):
    host = urlparse(url).hostname or ""
    if host.endswith("sec.gov"):
        return {"User-Agent": sec_user_agent(), "Accept-Encoding": "gzip, deflate"}
    return {"User-Agent": GENERIC_UA}


def _throttle(host):
    gap = MIN_INTERVAL.get(host, 0.3)
    with _lock:
        wait = _last.get(host, 0) + gap - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[host] = time.time()


def get(url: str, ttl_s: float = 3 * 3600, *, binary=False, category="veille"):
    """Contenu d'une URL (texte), depuis le cache s'il a moins de ttl_s secondes. ttl_s=None : jamais rafraîchi.
    Chaque récupération est mesurée (budget.log_fetch) : requêtes, octets, cache, catégorie (veille, enquête)."""
    from veille.budget import log_fetch
    key = hashlib.sha256(url.encode()).hexdigest()[:32]
    p, mp = CACHE_DIR / key, CACHE_DIR / f"{key}.meta.json"
    if p.exists() and mp.exists():
        meta = json.loads(mp.read_text())
        if ttl_s is None or time.time() - meta["t"] < ttl_s:
            b = p.read_bytes()
            log_fetch(redact(url), urlparse(url).hostname or "", len(b), True, category)
            return (b if binary else b.decode("utf-8", "replace")), meta
    host = urlparse(url).hostname or ""
    _throttle(host)
    to = httpx.Timeout(30, connect=10)
    r = httpx.get(url, headers=_headers(url), timeout=to, follow_redirects=True)
    if r.status_code == 429 and not host.endswith("gdeltproject.org"):  # SEC : on attend puis on réessaie une fois ; GDELT : on passe
        time.sleep(20)
        r = httpx.get(url, headers=_headers(url), timeout=to, follow_redirects=True)
    if r.status_code >= 400:
        raise RuntimeError(f"HTTP {r.status_code} pour {redact(url)}")
    meta = {"t": time.time(), "url": redact(url), "status": r.status_code, "content_type": r.headers.get("content-type", ""),
            "sha256": hashlib.sha256(r.content).hexdigest(), "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    log_fetch(redact(url), host, len(r.content), False, category)
    p.write_bytes(r.content)
    mp.write_text(json.dumps(meta))
    return (r.content if binary else r.content.decode(r.encoding or "utf-8", "replace")), meta


def clean(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&#39;", "'"), ("&nbsp;", " "), ("\xa0", " ")):
        s = s.replace(a, b)
    return re.sub(r"\s+", " ", s).strip()
