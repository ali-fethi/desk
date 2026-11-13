"""Collecte : EDGAR (8-K, FWP des sociétés suivies), flux RSS officiels, GDELT (détection presse).
Chaque élément brut est stocké tel que publié ; aucun modèle n'intervient ici."""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote

from lxml import etree

from veille import db
from veille.config import EDGAR_FORMS, GDELT_DOMAINS, GDELT_QUERIES, RSS, WATCHLIST_SIZE
from veille.fetch import clean, get


def _id(*parts):
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------- sociétés suivies ----------
_watch = None


def watchlist() -> dict:
    """CIK -> {ticker, name} pour les WATCHLIST_SIZE premières sociétés du fichier SEC (ordre ≈ capitalisation)."""
    global _watch
    if _watch is None:
        txt, _ = get("https://www.sec.gov/files/company_tickers.json", ttl_s=7 * 86400)
        out = {}
        for v in json.loads(txt).values():
            cik = str(v["cik_str"]).zfill(10)
            if cik not in out:
                out[cik] = {"ticker": v["ticker"], "name": v["title"]}
            if len(out) >= WATCHLIST_SIZE:
                break
        _watch = out
    return _watch


def _store(row):
    if db.q("SELECT 1 FROM items WHERE id=?", (row["id"],)):
        return False
    row.setdefault("fetched_at", db.now())
    row.setdefault("status", "new")
    db.upsert("items", row)
    return True


# ---------- RSS officiels ----------
def _date(s):
    s = (s or "").strip()
    s = re.sub(r"\s(Z|UT|GMT)$", " +0000", s)  # « Tue, 10 Nov 2026 12:00:00 Z » (Banque d'Angleterre)
    try:
        dt = parsedate_to_datetime(s) if "," in s else datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def rss(since: datetime):
    """Flux RSS 2.0 et Atom. Chaque élément garde sa nature (institution, communiqué d'entreprise, presse) et sa zone."""
    n = 0
    A = "{http://www.w3.org/2005/Atom}"
    for sid, publisher, url, kind, zone in RSS:
        try:
            txt, _ = get(url, ttl_s=1800)
            root = etree.fromstring(txt.encode("utf-8"), parser=etree.XMLParser(recover=True))
        except Exception as e:
            print(f"  RSS {sid} : {e}")
            continue
        R1, DC = "{http://purl.org/rss/1.0/}", "{http://purl.org/dc/elements/1.1/}"
        entries = [(it.findtext("title"), it.findtext("link"), it.findtext("pubDate") or it.findtext(f"{DC}date"),
                    it.findtext("description"), it.findtext("source")) for it in root.iter("item")]
        entries += [(it.findtext(f"{R1}title"), it.findtext(f"{R1}link"), it.findtext(f"{DC}date"), it.findtext(f"{R1}description"), None)
                    for it in root.iter(f"{R1}item")]  # RSS 1.0 (BRI)
        for e in root.iter(f"{A}entry"):
            link = e.find(f"{A}link")
            entries.append((e.findtext(f"{A}title"), link.get("href") if link is not None else "", e.findtext(f"{A}updated") or e.findtext(f"{A}published"),
                            e.findtext(f"{A}summary"), None))
        for title, link, pub, desc, origin in entries:
            dt = _date(pub)
            link = (link or "").strip()
            if dt is None or dt < since or not link:
                continue
            # agrégateur : l'éditeur réel est celui de l'article (élément <source>), pas l'agrégateur
            n += _store({"id": _id(sid, link), "source": sid, "publisher": f"{origin} (via {publisher})" if origin else publisher, "kind": kind, "zone": zone, "url": link,
                         "title": clean(title or ""), "summary": clean(desc or "")[:800], "published_at": iso(dt)})
    return n


# ---------- EDGAR ----------
ATOM = "{http://www.w3.org/2005/Atom}"


def edgar(since: datetime):
    watch = watchlist()
    n = 0
    for form in EDGAR_FORMS:
        for start in range(0, 600, 100):
            url = f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type={form}&company=&dateb=&owner=include&start={start}&count=100&output=atom"
            try:
                txt, _ = get(url, ttl_s=1200)
            except Exception as e:
                print(f"  EDGAR {form} : {e}")
                break
            root = etree.fromstring(txt.encode("utf-8"), parser=etree.XMLParser(recover=True))
            entries = root.findall(f"{ATOM}entry")
            if not entries:
                break
            oldest = None
            for e in entries:
                title = e.findtext(f"{ATOM}title") or ""
                m = re.match(r"(\S+) - (.+) \((\d{10})\) \((\w+)\)", title)
                if not m:
                    continue
                ftype, name, cik, role = m.groups()
                upd = datetime.fromisoformat((e.findtext(f"{ATOM}updated") or "").strip())
                oldest = upd if oldest is None or upd < oldest else oldest
                if upd < since or cik not in watch or role not in ("Filer", "Subject"):
                    continue
                if ftype not in EDGAR_FORMS:
                    continue
                link = e.find(f"{ATOM}link").get("href")
                summary = clean(e.findtext(f"{ATOM}summary") or "")
                items = ",".join(re.findall(r"Item (\d+\.\d+)", summary))
                n += _store({"id": _id("edgar", link), "source": "edgar", "publisher": "SEC EDGAR", "kind": "filing", "zone": "États-Unis", "url": link,
                             "title": f"{watch[cik]['name']} ({watch[cik]['ticker']}) : {ftype}" + (f", rubriques {items}" if items else ""),
                             "summary": summary[:800], "published_at": iso(upd), "cik": cik, "company": watch[cik]["name"],
                             "form": ftype, "items": items})
            if oldest is not None and oldest < since:
                break
    return n


# ---------- information réglementée française (DILA, « flux AMF », données ouvertes) ----------
AMF_API = "https://www.info-financiere.gouv.fr/api/explore/v2.1/catalog/datasets/flux-amf-new-prod/records"
# sous-types gardés : informations privilégiées et communiqués, émissions d'emprunts, offres publiques, information trimestrielle, seuils
AMF_KEEP = {"001001", "001002", "001004", "001005", "001006", "001007", "001008", "015000", "005000", "005001", "005002", "023000",
            "009001", "009002", "009003", "009004", "009005", "009006", "009007"}


def amf(since: datetime):
    """Communiqués réglementés des émetteurs français : source primaire officielle (dépôt auprès de l'AMF, diffusé par la DILA)."""
    from urllib.parse import urlencode
    n = 0
    where = f"informationdeposee_inf_dat_emt >= date'{since.strftime('%Y-%m-%d')}' AND informationdeposee_inf_dat_emt <= now()"
    for offset in (0, 100, 200):
        url = AMF_API + "?" + urlencode({"where": where, "order_by": "informationdeposee_inf_dat_emt desc", "limit": 100, "offset": offset})
        try:
            txt, _ = get(url, ttl_s=1200)
            recs = json.loads(txt).get("results", [])
        except Exception as e:
            print(f"  AMF : {e}")
            break
        for r in recs:
            code = str(r.get("informationdeposee_inf_stp_inf") or r.get("informationdeposee_inf_stp_pri") or "")
            dt = _date(r.get("informationdeposee_inf_dat_emt"))
            isin = str(r.get("identificationsociete_iso_cd_isi") or "")
            if code not in AMF_KEEP or dt is None or dt < since or not r.get("url_de_recuperation") or isin.startswith("9999"):
                continue
            name = (r.get("identificationsociete_iso_nom_soc") or "").strip()
            n += _store({"id": _id("amf", r["url_de_recuperation"]), "source": "amf", "publisher": "Information réglementée (AMF / DILA)",
                         "kind": "regulatory", "zone": "Europe", "url": r["url_de_recuperation"], "company": name,
                         "title": f"{name} : {clean(r.get('informationdeposee_inf_tit_inf') or '')}", "summary": f"type {code}",
                         "published_at": iso(dt), "form": code, "items": "CAC 40" if str(r.get("cac40")) == "1" else ""})
        if len(recs) < 100:
            break
    return n


# ---------- GDELT (détection uniquement) ----------
def gdelt(hours: int = 6):
    n = 0
    dom = " OR ".join(f"domainis:{d}" for d in GDELT_DOMAINS)
    for qy in GDELT_QUERIES:
        url = ("https://api.gdeltproject.org/api/v2/doc/doc?query=" + quote(f"{qy} ({dom}) sourcelang:english")
               + f"&mode=artlist&format=json&maxrecords=75&sort=datedesc&timespan={max(1, hours)}h")
        try:
            txt, _ = get(url, ttl_s=1800)
            arts = json.loads(txt).get("articles", []) if txt.strip().startswith("{") else []
        except Exception as e:
            print(f"  GDELT : {e}")
            continue
        for a in arts:
            try:
                dt = datetime.strptime(a["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            except Exception:
                continue
            n += _store({"id": _id("gdelt", a["url"]), "source": "gdelt", "publisher": a.get("domain", ""), "kind": "press", "zone": "",
                         "url": a["url"], "title": clean(a.get("title", "")), "summary": "", "published_at": iso(dt)})
    return n


def collect(since: datetime | None = None, *, with_gdelt=True):
    from veille.config import LOOKBACK_HOURS
    last = db.q("SELECT started_at FROM runs WHERE ended_at IS NOT NULL AND error IS NULL ORDER BY started_at DESC LIMIT 1")
    if since is None:
        since = (datetime.fromisoformat(last[0]["started_at"].replace("Z", "+00:00")) - timedelta(hours=1)) if last \
            else datetime.now(timezone.utc) - timedelta(hours=LOOKBACK_HOURS)
    t = time.time()
    stats = {"rss": rss(since), "edgar": edgar(since), "amf": amf(since)}
    if with_gdelt:
        hours = int((datetime.now(timezone.utc) - since).total_seconds() // 3600) + 1
        stats["gdelt"] = gdelt(min(hours, 72))
    stats["seconds"] = round(time.time() - t, 1)
    return stats
