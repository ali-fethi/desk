"""Base de connaissances du Desk, point-in-time.

Tout ce qu'une enquête récupère est conservé ici avec sa source, sa date et la date à laquelle l'information était
disponible (available_at). Une enquête sur un événement daté T ne lit que ce qui était disponible avant T : la règle
est appliquée par les fonctions de lecture elles-mêmes, pas laissée au modèle.

Conventions de disponibilité (prudentes) :
- dépôt SEC : acceptanceDateTime ; fait XBRL SEC : date de dépôt (filed), fin de journée UTC ;
- rapport ESEF (filings.xbrl.org) : date de publication du rapport ;
- série de marché quotidienne (FRED, BCE) : lendemain de l'observation, 00:00 UTC ;
- événement du fil : date de publication de sa source.
Les récupérations passent par veille.fetch (cache disque) : une donnée déjà en base n'est pas redemandée.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
from datetime import date, datetime, timedelta

from veille import db
from veille.fetch import clean, get

ESEF = "https://filings.xbrl.org"
CAT = "enquete"

SCHEMA = """
CREATE TABLE IF NOT EXISTS kb_entities (id TEXT PRIMARY KEY, name TEXT, cik TEXT, lei TEXT, ticker TEXT, country TEXT, resolved_at TEXT);
CREATE TABLE IF NOT EXISTS kb_docs (id TEXT PRIMARY KEY, entity TEXT, kind TEXT, title TEXT, url TEXT, published_at TEXT, available_at TEXT,
  fetched_at TEXT, source TEXT, text TEXT, meta TEXT);
CREATE INDEX IF NOT EXISTS kb_docs_entity ON kb_docs(entity, available_at);
CREATE TABLE IF NOT EXISTS kb_values (id TEXT PRIMARY KEY, entity TEXT, concept TEXT, label TEXT, value REAL, unit TEXT, period_start TEXT,
  period_end TEXT, dims TEXT, form TEXT, doc_url TEXT, source TEXT, available_at TEXT, fetched_at TEXT);
CREATE INDEX IF NOT EXISTS kb_values_entity ON kb_values(entity, concept, period_end);
CREATE TABLE IF NOT EXISTS investigations (id TEXT PRIMARY KEY, event_id TEXT, trigger TEXT, status TEXT, as_of TEXT, started_at TEXT, ended_at TEXT,
  steps TEXT, result TEXT, cost_usd REAL, error TEXT, entities TEXT);
CREATE INDEX IF NOT EXISTS investigations_event ON investigations(event_id, started_at);
CREATE TABLE IF NOT EXISTS kb_fetched (key TEXT PRIMARY KEY, at TEXT);
"""


def init():
    db.conn()   # les tables sont créées à l'ouverture de la base (veille.db.conn)


def _hid(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def _iso(d: str, end_of_day=False, plus_days=0) -> str:
    d = d[:10]
    t = datetime.fromisoformat(d) + timedelta(days=plus_days)
    return t.strftime("%Y-%m-%dT23:59:59Z" if end_of_day else "%Y-%m-%dT00:00:00Z")


def _once(key: str, ttl_days: float) -> bool:
    """Vrai si cette récupération doit être (re)faite ; la base sert sinon sans redemander."""
    r = db.q("SELECT at FROM kb_fetched WHERE key=?", (key,))
    if r and (datetime.utcnow() - datetime.fromisoformat(r[0]["at"].rstrip("Z"))).total_seconds() < ttl_days * 86400:
        return False
    return True


def _done(key: str):
    db.upsert("kb_fetched", {"key": key, "at": db.now()}, key="key")


# ---------------------------------------------------------------- entités
def _sec_tickers():
    txt, _ = get("https://www.sec.gov/files/company_tickers.json", ttl_s=7 * 86400, category=CAT)
    return list(json.loads(txt).values())


def _norm_name(s):
    s = re.sub(r"\s/[a-z]{2,3}/?$", "", (s or "").lower().strip())     # « APPLIED MATERIALS INC /DE »
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = re.sub(r"\b(inc|corp|corporation|co|ltd|plc|sa|se|nv|ag|group|groupe|holdings?|the|company|s a)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def resolve(name: str) -> dict:
    """Nom → identifiants (CIK SEC pour les sociétés cotées aux États-Unis, LEI GLEIF pour toutes)."""
    key = _norm_name(name)
    if not key:
        return {"name": name, "error": "nom vide"}
    r = db.q("SELECT * FROM kb_entities WHERE id=?", (key,))
    if r:
        return r[0]
    ent = {"id": key, "name": name, "cik": None, "lei": None, "ticker": None, "country": None, "resolved_at": db.now()}
    for t in _sec_tickers():
        if _norm_name(t["title"]) == key or t["ticker"].lower() == name.strip().lower():
            ent.update(cik=str(t["cik_str"]).zfill(10), ticker=t["ticker"], name=t["title"])
            break
    try:
        from urllib.parse import quote
        txt, _ = get(f"https://api.gleif.org/api/v1/lei-records?filter[entity.legalName]={quote(name)}&page[size]=10", ttl_s=30 * 86400, category=CAT)
        recs = json.loads(txt).get("data", [])
        if not recs:
            txt, _ = get(f"https://api.gleif.org/api/v1/fuzzycompletions?field=entity.legalName&q={quote(name)}", ttl_s=30 * 86400, category=CAT)
            ids = [d.get("relationships", {}).get("lei-records", {}).get("data", {}).get("id") for d in json.loads(txt).get("data", [])]
            recs = [{"id": i, "attributes": {"entity": {"legalName": {"name": v["attributes"]["value"]}, "legalAddress": {}}}}
                    for i, v in zip(ids, json.loads(txt).get("data", [])) if i]
        best = None
        for d in recs:
            nm = d["attributes"]["entity"]["legalName"]["name"]
            if _norm_name(nm) == key:
                best = d
                break
        best = best or (recs[0] if recs and key in _norm_name(recs[0]["attributes"]["entity"]["legalName"]["name"]) else None)
        if best:
            ent["lei"] = best["id"]
            ent["country"] = best["attributes"]["entity"].get("legalAddress", {}).get("country")
    except Exception as e:  # GLEIF indisponible : on garde ce qu'on a
        ent["error"] = f"GLEIF : {e}"
    db.upsert("kb_entities", {k: v for k, v in ent.items() if k != "error"})
    return ent


# ---------------------------------------------------------------- dépôts SEC
def sec_filings(cik: str, entity: str):
    key = f"sec-sub:{cik}"
    if _once(key, 1):
        txt, meta = get(f"https://data.sec.gov/submissions/CIK{cik}.json", ttl_s=86400, category=CAT)
        rec = json.loads(txt)["filings"]["recent"]
        for i, form in enumerate(rec["form"]):
            if form not in ("10-K", "10-Q", "8-K", "6-K", "20-F", "424B2", "FWP", "DEF 14A", "S-4", "SC TO-T"):
                continue
            acc = rec["accessionNumber"][i]
            url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{rec['primaryDocument'][i]}"
            acc_t = rec["acceptanceDateTime"][i]
            db.upsert("kb_docs", {"id": "d_" + _hid("sec", acc), "entity": entity, "kind": f"SEC {form}",
                                  "title": f"{form} du {rec['filingDate'][i]}" + (f" (rubriques {rec['items'][i]})" if rec.get("items") and rec["items"][i] else "")
                                           + (f" : {rec['primaryDocDescription'][i]}" if rec["primaryDocDescription"][i] else ""),
                                  "url": url, "published_at": rec["filingDate"][i], "available_at": acc_t[:19] + "Z" if acc_t else _iso(rec["filingDate"][i], True),
                                  "fetched_at": db.now(), "source": "SEC EDGAR", "meta": {"accession": acc, "cik": cik, "form": form}})
        _done(key)


def sec_facts(cik: str, entity: str):
    """Faits XBRL de la SEC (companyfacts) : historique tel que déposé, avec date de dépôt."""
    key = f"sec-facts:{cik}"
    if not _once(key, 1):
        return
    txt, _ = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", ttl_s=86400, category=CAT)
    facts = json.loads(txt).get("facts", {})
    rows = []
    for tax in ("us-gaap", "ifrs-full", "dei"):
        for concept, body in facts.get(tax, {}).items():
            for unit, obs in body.get("units", {}).items():
                for o in obs:
                    if o.get("form") not in ("10-K", "10-Q", "20-F", "10-K/A", "10-Q/A", "6-K"):
                        continue
                    rows.append((f"v_{_hid('sec', cik, concept, unit, o.get('start'), o['end'], o['filed'], o.get('accn'))}", entity, f"{tax}:{concept}",
                                 body.get("label") or concept, o["val"], unit, o.get("start"), o["end"], None, o.get("form"),
                                 f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{o.get('accn', '').replace('-', '')}/", "SEC XBRL companyfacts",
                                 _iso(o["filed"], True), db.now()))
    db.many("INSERT OR IGNORE INTO kb_values VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    _done(key)


# ---------------------------------------------------------------- rapports ESEF (émetteurs européens)
def esef_facts(lei: str, entity: str, max_reports=4):
    key = f"esef:{lei}"
    if not _once(key, 7):
        return
    txt, _ = get(f"{ESEF}/api/filings?filter[entity.identifier]={lei}&sort=-period_end&page[size]=12", ttl_s=86400, category=CAT)
    seen_periods, n = set(), 0
    for f in json.loads(txt).get("data", []):
        a = f["attributes"]
        if a["period_end"] in seen_periods or not a.get("json_url"):
            continue
        seen_periods.add(a["period_end"])
        avail = (a.get("published") or a.get("date_added") or "")[:19].replace(" ", "T") + "Z"
        db.upsert("kb_docs", {"id": "d_" + _hid("esef", a["fxo_id"]), "entity": entity, "kind": "Rapport financier annuel (ESEF)",
                              "title": f"Rapport annuel, exercice clos le {a['period_end']}", "url": ESEF + (a.get("viewer_url") or a["json_url"]),
                              "published_at": avail[:10], "available_at": avail, "fetched_at": db.now(), "source": "filings.xbrl.org (ESEF)",
                              "meta": {"lei": lei, "fxo_id": a["fxo_id"]}})
        try:
            jt, _ = get(ESEF + a["json_url"], ttl_s=None, category=CAT)
            facts = json.loads(jt).get("facts", {})
        except Exception:
            continue
        rows = []
        for fid, fact in facts.items():
            d = dict(fact.get("dimensions", {}))
            concept, period, unit = d.pop("concept", ""), d.pop("period", ""), d.pop("unit", "")
            d.pop("entity", None)
            d.pop("language", None)
            try:
                v = float(fact.get("value"))
            except (TypeError, ValueError):
                continue
            ps, pe = (period.split("/") + [None])[:2] if "/" in period else (None, period)
            pe = (datetime.fromisoformat(pe[:19]) - timedelta(seconds=1)).strftime("%Y-%m-%d") if pe and "T00:00:00" in pe else (pe or "")[:10]
            unit = unit.replace("iso4217:", "")
            rows.append((f"v_{_hid('esef', a['fxo_id'], fid)}", entity, concept, concept.split(":")[-1], v, unit, (ps or "")[:10] or None, pe,
                         json.dumps(d, ensure_ascii=False) if d else None, "ESEF", ESEF + (a.get("viewer_url") or ""), "filings.xbrl.org (ESEF)", avail, db.now()))
        db.many("INSERT OR IGNORE INTO kb_values VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        n += 1
        if n >= max_reports:
            break
    _done(key)


# ---------------------------------------------------------------- marchés
FRED_MARKET = {
    "DGS2": "Treasury 2 ans", "DGS5": "Treasury 5 ans", "DGS7": "Treasury 7 ans", "DGS10": "Treasury 10 ans", "DGS30": "Treasury 30 ans",
    "BAMLC0A0CM": "Spread (OAS) des obligations d'entreprise IG en dollars, ICE BofA", "BAMLC0A4CBBB": "Spread (OAS) des obligations BBB en dollars, ICE BofA",
    "BAMLC0A3CA": "Spread (OAS) des obligations A en dollars, ICE BofA", "BAMLH0A0HYM2": "Spread (OAS) haut rendement en dollars, ICE BofA",
    "BAMLHE00EHYIOAS": "Spread (OAS) haut rendement en euros, ICE BofA", "BAMLEMCBPIOAS": "Spread (OAS) des émergents, ICE BofA",
    "DFF": "Taux effectif des fonds fédéraux", "SOFR": "SOFR", "ECBDFR": "Taux de la facilité de dépôt de la BCE",
}
MARKET_META = {k: {"currency": "USD" if not k.startswith(("BAMLHE", "ECB")) else "EUR"} for k in FRED_MARKET}


def fred(series: str, start: str, end: str):
    k = os.environ.get("FRED_API_KEY", "").strip()
    key = f"fred:{series}:{start}:{end}"
    if not _once(key, 0.5):
        return
    url = (f"https://api.stlouisfed.org/fred/series/observations?series_id={series}&observation_start={start}&observation_end={end}"
           f"&file_type=json&api_key={k}")
    txt, _ = get(url, ttl_s=6 * 3600, category=CAT)
    rows = []
    have = {r["id"]: r["available_at"] for r in db.q("SELECT id, available_at FROM kb_values WHERE entity='marché' AND concept=? AND period_end >= ?",
                                                      (f"FRED:{series}", start))}
    now = db.now()
    for o in json.loads(txt).get("observations", []):
        if o["value"] in (".", ""):
            continue
        vid = f"v_{_hid('fred', series, o['date'])}"
        # disponibilité : le lendemain de la date au plus tôt, et jamais avant que le Desk l'ait vue (FRED publie avec retard)
        avail = have.get(vid) or max(_iso(o["date"], plus_days=1), now)
        rows.append((vid, "marché", f"FRED:{series}", FRED_MARKET.get(series, series), float(o["value"]), "%", None,
                     o["date"], None, None, f"https://fred.stlouisfed.org/series/{series}", "FRED (Federal Reserve Bank of St. Louis)",
                     avail, db.now()))
    db.many("INSERT OR REPLACE INTO kb_values VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    _done(key)


def ecb_curve(years: int, start: str, end: str):
    """Courbe des emprunts d'État notés AAA de la zone euro (taux zéro-coupon, BCE)."""
    key = f"ecb:{years}:{start}:{end}"
    if not _once(key, 0.5):
        return
    sid = f"B.U2.EUR.4F.G_N_A.SV_C_YM.SR_{years}Y"
    txt, _ = get(f"https://data-api.ecb.europa.eu/service/data/YC/{sid}?format=csvdata&startPeriod={start}&endPeriod={end}", ttl_s=6 * 3600, category=CAT)
    rows = []
    for r in csv.DictReader(io.StringIO(txt)):
        if not r.get("OBS_VALUE"):
            continue
        rows.append((f"v_{_hid('ecb', sid, r['TIME_PERIOD'])}", "marché", f"ECB:AAA_{years}Y", f"Taux zéro-coupon {years} ans des États de la zone euro notés AAA (BCE)",
                     float(r["OBS_VALUE"]), "%", None, r["TIME_PERIOD"], None, None, f"https://data.ecb.europa.eu/data/datasets/YC/YC.{sid}",
                     "BCE, courbe des taux de la zone euro", _iso(r["TIME_PERIOD"], plus_days=1), db.now()))
    db.many("INSERT OR REPLACE INTO kb_values VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    _done(key)


# ---------------------------------------------------------------- lecture point-in-time
def values(entity: str, as_of: str, keywords: list[str] | None = None, concepts: list[str] | None = None, dims: bool = False,
           limit_periods: int = 8) -> list[dict]:
    """Dernière version disponible à as_of de chaque (concept, période). Annuel d'abord ; dimensions (segments) sur demande."""
    sql = "SELECT * FROM kb_values WHERE entity=? AND available_at <= ?"
    args = [entity, as_of]
    if concepts:
        sql += f" AND concept IN ({','.join('?' * len(concepts))})"
        args += concepts
    elif keywords:
        sql += " AND (" + " OR ".join("(lower(concept) LIKE ? OR lower(label) LIKE ?)" for _ in keywords) + ")"
        for k in keywords:
            args += [f"%{k.lower()}%", f"%{k.lower()}%"]
    sql += " AND dims IS " + ("NOT NULL" if dims else "NULL")
    rows = db.q(sql + " ORDER BY available_at", args)
    best = {}
    for r in rows:  # la version la plus récente disponible à as_of l'emporte (révisions comprises, jamais celles d'après)
        best[(r["concept"], r["unit"], r["period_start"], r["period_end"], r["dims"])] = r
    out = sorted(best.values(), key=lambda r: (r["concept"], r["dims"] or "", r["period_end"]), reverse=True)
    per = {}
    res = []
    for r in out:
        k = (r["concept"], r["dims"])
        per[k] = per.get(k, 0) + 1
        if per[k] <= limit_periods:
            res.append(r)
    return res


def market(series: str, as_of: str, start: str | None = None) -> list[dict]:
    rows = db.q("SELECT * FROM kb_values WHERE entity='marché' AND concept=? AND available_at <= ? AND period_end >= ? ORDER BY period_end",
                (series, as_of, start or "1900-01-01"))
    return rows


def docs(entity: str, as_of: str, kinds: list[str] | None = None, limit=25) -> list[dict]:
    sql = "SELECT id, kind, title, url, published_at, available_at, source, length(text) n FROM kb_docs WHERE entity=? AND available_at <= ?"
    args = [entity, as_of]
    if kinds:
        sql += " AND (" + " OR ".join("kind LIKE ?" for _ in kinds) + ")"
        args += [f"%{k}%" for k in kinds]
    return db.q(sql + " ORDER BY available_at DESC LIMIT ?", args + [limit])


def doc_text(doc_id: str, as_of: str) -> dict:
    r = db.q("SELECT * FROM kb_docs WHERE id=?", (doc_id,))
    if not r:
        raise ValueError("document inconnu de la base : passer par la liste des dépôts d'abord")
    d = db.loads(r[0], "meta")
    if d["available_at"] > as_of:
        raise ValueError(f"document publié après l'événement ({d['available_at']}) : interdit par la règle point-in-time")
    if not d.get("text"):
        meta = d.get("meta") or {}
        parts = []
        if d["source"] == "SEC EDGAR" and meta.get("form") in ("8-K", "6-K"):
            base = d["url"].rsplit("/", 1)[0]
            idx, _ = get(base + "/index.json", ttl_s=None, category=CAT)
            for it in json.loads(idx).get("directory", {}).get("item", []):
                nm = it["name"].lower()
                if nm.endswith((".htm", ".html", ".txt")) and ("ex99" in nm or "ex-99" in nm or "dex99" in nm):
                    t, _ = get(f"{base}/{it['name']}", ttl_s=None, category=CAT)
                    parts.append(clean(t))
        if d["source"] == "filings.xbrl.org (ESEF)":
            raise ValueError("le rapport ESEF se lit par ses chiffres (financial_history), pas en texte intégral")
        t, _ = get(d["url"], ttl_s=None, category=CAT)
        text = clean(t) + ("\n\n[Annexes 99]\n" + "\n\n".join(parts) if parts else "")
        db.x("UPDATE kb_docs SET text=?, fetched_at=? WHERE id=?", (text, db.now(), doc_id))
        d["text"] = text
    return d


def passages(text: str, keywords: list[str], k=4, width=900) -> list[dict]:
    kws = [w.lower() for w in keywords if w.strip()]
    low = text.lower()
    hits = []
    for w in kws:
        for m in re.finditer(re.escape(w), low):
            hits.append(m.start())
    hits.sort()
    windows, last = [], -10 ** 9
    for h in hits:
        if h - last < width:
            continue
        a = max(0, h - width // 3)
        seg = text[a:a + width]
        score = sum(seg.lower().count(w) for w in kws)
        windows.append((score, a, seg))
        last = h
    windows.sort(key=lambda x: -x[0])
    return [{"offset": a, "extrait": seg} for _, a, seg in windows[:k]]


def as_of_date(iso: str) -> str:
    return (iso or date.today().isoformat())[:10]
