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
        entries = [(it.findtext("title"), it.findtext("link"), it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date"),
                    it.findtext("description")) for it in root.iter("item")]
        for e in root.iter(f"{A}entry"):
            link = e.find(f"{A}link")
            entries.append((e.findtext(f"{A}title"), link.get("href") if link is not None else "", e.findtext(f"{A}updated") or e.findtext(f"{A}published"),
                            e.findtext(f"{A}summary")))
        for title, link, pub, desc in entries:
            dt = _date(pub)
            link = (link or "").strip()
            if dt is None or dt < since or not link:
                continue
            n += _store({"id": _id(sid, link), "source": sid, "publisher": publisher, "kind": kind, "zone": zone, "url": link,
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
    stats = {"rss": rss(since), "edgar": edgar(since)}
    if with_gdelt:
        hours = int((datetime.now(timezone.utc) - since).total_seconds() // 3600) + 1
        stats["gdelt"] = gdelt(min(hours, 72))
    stats["seconds"] = round(time.time() - t, 1)
    return stats
