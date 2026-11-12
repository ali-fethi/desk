"""Ingestion EDGAR (SEC) multi-sociétés : index des dépôts, documents, faits XBRL.
Respecte l'identification (SEC_USER_AGENT) et le débit SEC (≤ 10 req/s)."""
from __future__ import annotations

import json

from ingest.common import CACHE, cache_path, fetch, load_curation, sec_user_agent

DEFAULT_CIK = "0000719739"  # SVB Financial Group (premier cas)


def get(url: str, key: str):
    p = cache_path("edgar", key)
    if p.exists() and p.with_name(p.name + ".meta.json").exists():
        return fetch(url, "edgar", key)  # depuis le cache : aucune requête vers la SEC
    return fetch(url, "edgar", key, headers={"User-Agent": sec_user_agent(), "Accept-Encoding": "gzip, deflate"},
                 min_interval=0.15)


def _suffix(cik):  # noms de cache historiques conservés pour SVB
    return "" if cik == DEFAULT_CIK else f"_{cik}"


def run() -> dict:
    filings = load_curation("filings.json")
    ciks = sorted({f.get("cik", DEFAULT_CIK) for f in filings})
    out = {"companies": {}, "filings": []}
    index = {}
    for cik in ciks:
        sub, sub_meta = get(f"https://data.sec.gov/submissions/CIK{cik}.json", f"submissions{_suffix(cik)}.json")
        sub = json.loads(sub)
        recent = sub["filings"]["recent"]
        for i in range(len(recent["form"])):
            index[recent["accessionNumber"][i]] = {k: recent[k][i] for k in recent}
        facts, fmeta = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", f"companyfacts{_suffix(cik)}.json")
        out["companies"][cik] = {"name": sub["name"], "cik": cik, "tickers": sub.get("tickers", []), "submissions_provenance": sub_meta,
                                 "companyfacts_provenance": fmeta, "submissions_key": f"submissions{_suffix(cik)}.json",
                                 "companyfacts_key": f"companyfacts{_suffix(cik)}.json"}
        print(f"  {sub['name']} (CIK {cik}) : {len(json.loads(facts)['facts'].get('us-gaap', {}))} concepts us-gaap")
    for f in filings:
        cik = f.get("cik", DEFAULT_CIK)
        acc = f["accession"]
        rec = index[acc]  # KeyError = l'accession n'existe pas : on veut que ça casse
        assert rec["form"] == f["form"], (acc, rec["form"], f["form"])
        nodash = acc.replace("-", "")
        base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{nodash}"
        full, _ = get(f"{base}/{acc}.txt", f"{nodash}_full.txt")
        types = {}
        for chunk in full.decode("latin-1").split("<DOCUMENT>")[1:]:
            t = chunk.split("<TYPE>")[1].split("\n")[0].strip()
            fn = chunk.split("<FILENAME>")[1].split("\n")[0].strip()
            types.setdefault(t, fn)
        docs = []
        for d in f["docs"]:
            fn = rec["primaryDocument"] if d == "primary" else types[d]
            body, meta = get(f"{base}/{fn}", f"{nodash}_{fn}")
            docs.append({"role": d, "filename": fn, "provenance": meta, "cache_key": f"{nodash}_{fn}"})
        out["filings"].append({**f, "cik": cik, "filingDate": rec["filingDate"], "acceptanceDateTime": rec["acceptanceDateTime"],
                               "items": rec.get("items", ""), "reportDate": rec.get("reportDate", ""),
                               "index_url": f"{base}/{acc}-index.htm", "documents": docs})
        print(f"  {acc} {rec['form']:6s} déposé {rec['filingDate']} accepté {rec['acceptanceDateTime']} · {len(docs)} doc(s)")
    # compatibilité : anciens champs utilisés par build.py pour SVB
    svb = out["companies"].get(DEFAULT_CIK)
    if svb:
        out["companyfacts_provenance"] = svb["companyfacts_provenance"]
    (CACHE / "edgar_normalized.json").write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    run()
