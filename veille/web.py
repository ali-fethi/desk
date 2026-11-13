"""Accès web du Desk : recherche (outil web_search de l'API) et lecture de pages (outil web_fetch), avec hiérarchie des sources.

Hiérarchie (règle de publication) :
- officiel : l'émetteur lui-même, ses distributeurs d'information réglementée, les régulateurs, banques centrales, bourses.
  Un chiffre cité ici est « vérifié ».
- référence : grandes agences et presse financière de référence. Un chiffre cité ici est « rapporté par <titre> », attribué,
  jamais présenté comme confirmé.
- secondaire : blogs, agrégateurs, sites de données. Détection seulement : jamais un fait publié.

Murs payants : le Desk lit ce qui est accessible (titre, chapeau, article ouvert) ; la lecture passe par l'outil web_fetch de
l'API, qui respecte robots.txt et les restrictions des sites ; rien n'est contourné.

Coût : chaque appel réserve son coût maximal (veille.llm.reserve) sous un objet « web-… », compté à part dans le budget ;
la recherche coûte 10 $ / 1 000 requêtes en plus des tokens ; la lecture, les tokens seulement. Une page déjà lue est relue en base.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

from veille import db
from veille.llm import client, reserve, settle

MODEL = "claude-haiku-5-5"
SEARCH_FEE_USD = 0.01

OFFICIAL_DOMAINS = {
    "sec.gov", "amf-france.org", "info-financiere.fr", "globenewswire.com", "businesswire.com", "prnewswire.com", "webdisclosure.com",
    "webdisclosure.fr", "actusnews.com", "euronext.com", "londonstockexchange.com", "investegate.co.uk", "federalreserve.gov",
    "ecb.europa.eu", "bankofengland.co.uk", "europa.eu", "bis.org", "imf.org", "worldbank.org", "treasury.gov", "bls.gov", "bea.gov",
    "insee.fr", "banque-france.fr", "bundesbank.de", "centralbank.ae", "sama.gov.sa", "tadawul.com.sa", "saudiexchange.sa", "adx.ae",
    "dfm.ae", "nasdaq.com/press-release", "hkexnews.hk", "fca.org.uk", "gov.uk", "economie.gouv.fr", "opec.org", "iea.org",
}
REFERENCE = {  # domaine → titre
    "reuters.com": "Reuters", "bloomberg.com": "Bloomberg", "ft.com": "Financial Times", "wsj.com": "Wall Street Journal",
    "lesechos.fr": "Les Échos", "thenationalnews.com": "The National", "nikkei.com": "Nikkei", "asia.nikkei.com": "Nikkei Asia",
    "economist.com": "The Economist", "cnbc.com": "CNBC", "marketwatch.com": "MarketWatch", "barrons.com": "Barron's", "apnews.com": "AP",
    "afp.com": "AFP", "bbc.co.uk": "BBC", "bbc.com": "BBC", "theguardian.com": "The Guardian", "nytimes.com": "New York Times",
    "lemonde.fr": "Le Monde", "lefigaro.fr": "Le Figaro", "latribune.fr": "La Tribune", "agefi.fr": "L'Agefi", "handelsblatt.com": "Handelsblatt",
    "boursorama.com": "Boursorama (dépêches AOF)", "techcrunch.com": "TechCrunch", "semafor.com": "Semafor", "cityam.com": "City AM",
    "axios.com": "Axios", "theinformation.com": "The Information", "agbi.com": "AGBI", "arabnews.com": "Arab News", "khaleejtimes.com": "Khaleej Times",
    "gulfnews.com": "Gulf News", "zawya.com": "Zawya", "spglobal.com": "S&P Global", "moodys.com": "Moody's", "fitchratings.com": "Fitch",
    "globalcapital.com": "GlobalCapital", "ifre.com": "IFR", "pitchbook.com": "PitchBook", "privateequityinternational.com": "PEI",
    "investing.com/news/stock-market-news": "Investing.com (dépêches)", "faz.net": "FAZ", "elpais.com": "El País", "expansion.com": "Expansión",
    "ilsole24ore.com": "Il Sole 24 Ore", "scmp.com": "SCMP", "caixinglobal.com": "Caixin", "politico.eu": "Politico Europe",
}


ENTITY_SUFFIXES = {"group", "groupe", "inc", "corp", "ir", "investors", "investor", "global", "sa", "plc", "ag", "se", "hq", "holdings", "co", "corporate"}


def _host(url: str) -> str:
    h = (urlparse(url).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def tier_of(url: str, entity: str = "") -> tuple[str, str]:
    """(niveau, titre) d'une URL. Le site de l'émetteur lui-même est officiel si son domaine porte son nom."""
    h, full = _host(url), (_host(url) + urlparse(url).path).lower()
    for d in OFFICIAL_DOMAINS:
        if full.startswith(d) or h == d or h.endswith("." + d) or h.endswith(".gov") or h.endswith(".gouv.fr"):
            return "officiel", h
    for d, name in REFERENCE.items():
        if full.startswith(d) or h == d or h.endswith("." + d):
            return "reference", name
    # le site de l'émetteur : son nom de domaine est son nom (renaultgroup.com, investors.tesla.com), pas un site qui le contient (teslarati.com)
    key = re.sub(r"[^a-z0-9]", "", (entity or "").lower().split(" ")[0]) if entity else ""
    if key and len(key) >= 3:
        labels = [re.sub(r"[^a-z0-9]", "", x) for x in h.split(".")[:-1]]
        sld = labels[-1] if labels else ""
        if sld == key or (sld.startswith(key) and sld[len(key):] in ENTITY_SUFFIXES):
            return "officiel", h
    return "secondaire", h


def _cost_call(params: dict, purpose: str, ref: str, n_in_est: int, n_search: int):
    """Appel avec réservation : tokens estimés + frais de recherche maximaux."""
    from veille.llm import _price
    pin, pout, _, _ = _price(MODEL, n_in_est)
    cid = reserve(MODEL, n_in_est, params["max_tokens"], purpose, ref)
    if n_search:  # frais de recherche réservés en plus, sur la même ligne
        db.x("UPDATE llm_calls SET reserved_usd = reserved_usd + ? WHERE id=?", (n_search * SEARCH_FEE_USD, cid))
    try:
        r = client().messages.create(**params)
    except Exception as e:
        settle(cid, MODEL, None, str(e))
        raise
    settle(cid, MODEL, r.usage.model_dump())
    return r


def search(query: str, *, purpose="web-recherche", ref="", max_uses=2, entity="", recent_days: int | None = None,
           question: str | None = None) -> list[dict] | dict:
    """Recherche web. Sans « question » : la liste des résultats (url, titre, ancienneté, niveau). Avec « question » : en plus, les
    extraits que l'API cite mot pour mot dans les pages trouvées (citations « cited_text », extraites par l'API, pas rédigées par le
    modèle) ; la réponse rédigée du modèle n'est jamais conservée."""
    tools = [{"type": "web_search_20250305", "name": "web_search", "max_uses": max_uses}]
    msg = (f"Recherche sur le web : {query}\n" + (f"Privilégie les {recent_days} derniers jours.\n" if recent_days else "")
           + (f"Puis réponds brièvement à : {question}\nCite tes sources pour chaque chiffre et chaque fait." if question
              else "Lance la recherche, puis réponds seulement « fait »."))
    params = dict(model=MODEL, max_tokens=1500 if question else 600, tools=tools, messages=[{"role": "user", "content": msg}],
                  thinking={"type": "disabled"})
    r = _cost_call(params, purpose, ref or query[:80], 1500 + 9000 * max_uses, max_uses)
    out, seen, snips = [], set(), {}
    for b in r.content:
        if b.type == "web_search_tool_result" and isinstance(b.content, list):
            for x in b.content:
                if x.url in seen:
                    continue
                seen.add(x.url)
                tier, pub = tier_of(x.url, entity)
                out.append({"url": x.url, "titre": x.title, "anciennete": x.page_age, "niveau": tier, "titre_source": pub})
        for c in (getattr(b, "citations", None) or []) if b.type == "text" else []:
            if getattr(c, "type", "") == "web_search_result_location" and c.cited_text:
                tier, pub = tier_of(c.url, entity)
                d = snips.setdefault(c.url, {"url": c.url, "titre": c.title, "niveau": tier, "titre_source": pub, "extraits": []})
                if c.cited_text not in d["extraits"]:
                    d["extraits"].append(c.cited_text)
    if question:
        return {"resultats": out, "extraits": list(snips.values())}
    return out


_META_DATE = re.compile(r"(?:article:published_time|datePublished|publish(?:ed)?[_-]?date|og:published_time|dc\.date|pubdate)[\"':\s=]+\"?(\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2})?(?:[+-]\d{2}:?\d{2}|Z)?)?)", re.I)


def _published(text: str) -> str | None:
    m = _META_DATE.search(text[:8000])
    if not m:
        return None
    s = m.group(1)
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00")) if "T" in s else datetime.fromisoformat(s + "T00:00:00+00:00")
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None


def fetch(url: str, *, purpose="web-lecture", ref="", entity="", max_content_tokens=14000) -> dict:
    """Texte d'une page tel que récupéré par l'outil web_fetch (jamais réécrit par le modèle). Conservé dans kb_docs."""
    did = "d_web_" + hashlib.sha1(url.encode()).hexdigest()[:14]
    have = db.q("SELECT * FROM kb_docs WHERE id=? AND text IS NOT NULL", (did,))
    if have:
        d = db.loads(have[0], "meta")
        return {"id": did, "url": url, "text": d["text"], "published_at": d["published_at"], "title": d["title"], "niveau": (d["meta"] or {}).get("niveau"),
                "titre_source": d["source"], "cached": True}
    tier, pub = tier_of(url, entity)
    tools = [{"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": 1, "max_content_tokens": max_content_tokens}]
    params = dict(model=MODEL, max_tokens=400, tools=tools, tool_choice={"type": "tool", "name": "web_fetch"},
                  messages=[{"role": "user", "content": f"Récupère cette page : {url}"}])
    r = _cost_call(params, purpose, ref or url[:80], max_content_tokens + 3000, 0)
    for b in r.content:
        if b.type == "web_fetch_tool_result":
            ct = b.content
            if ct.type != "web_fetch_result":
                raise RuntimeError(f"page inaccessible ({getattr(ct, 'error_code', 'erreur')}) : le Desk ne contourne pas les restrictions des sites")
            src = ct.content.source
            if getattr(src, "type", "") != "text":
                raise RuntimeError("contenu non textuel (PDF lu ailleurs)")
            text = src.data
            published = _published(text)
            title = (re.search(r"(?:og:title|meta-og:title):\s*(.+)", text) or re.search(r"^#\s+(.+)$", text, re.M))
            title = title.group(1).strip()[:200] if title else url
            db.upsert("kb_docs", {"id": did, "entity": entity or "", "kind": f"page web ({tier})", "title": title, "url": url,
                                  "published_at": (published or "")[:10] or None, "available_at": published, "fetched_at": db.now(),
                                  "source": pub, "text": text[:300_000], "meta": {"niveau": tier, "retrieved_at": ct.retrieved_at}})
            return {"id": did, "url": url, "text": text, "published_at": published, "title": title, "niveau": tier, "titre_source": pub, "cached": False}
    raise RuntimeError("aucun résultat de lecture")


def tier_of_item(item: dict, entity: str = "") -> tuple[str, str]:
    """Niveau d'un élément collecté. Un lien d'agrégateur (Google Actualités) prend le niveau de l'éditeur d'origine, s'il est connu ;
    son texte lisible se limite alors au titre que l'éditeur a écrit."""
    url = item.get("url") or ""
    if "news.google.com" in url:
        origin = re.sub(r"\s*\(via .*\)$", "", item.get("publisher") or "").strip().lower()
        for name in REFERENCE.values():
            if origin and (origin == name.lower() or origin.startswith(name.lower().split(" (")[0])):
                return "reference", name
        return "secondaire", origin or "news.google.com"
    return tier_of(url, entity)
