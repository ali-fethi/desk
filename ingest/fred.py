"""Ingestion FRED / ALFRED, point-in-time.

Pour chaque série et chaque instantané, on télécharge le *vintage* tel qu'il était connu
à la date de l'instantané (ALFRED). Avec FRED_API_KEY : API officielle (titre, vintages,
date de première publication de chaque observation). Sans clé : téléchargement CSV public
d'ALFRED, et la date de publication est bornée par la date du vintage (« connu au plus tard le »).
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import sys

from ingest.common import CACHE, fetch, load_curation

API = "https://api.stlouisfed.org/fred"


def _key() -> str | None:
    k = os.environ.get("FRED_API_KEY", "").strip()
    return k or None


def series_title(sid: str) -> tuple[str, str]:
    key = _key()
    if key:
        body, meta = fetch(f"{API}/series?series_id={sid}&api_key={key}&file_type=json", "fred", f"series_{sid}.json")
        meta["url"] = meta["url"].replace(key, "REDACTED")
        s = json.loads(body)["seriess"][0]
        return s["title"], "api"
    body, _ = fetch(f"https://fred.stlouisfed.org/series/{sid}", "fred", f"page_{sid}.html")
    m = re.search(r"<title>([^<|]*)", body.decode("utf-8", "replace"))
    title = (m.group(1) if m else "").strip()
    title = re.sub(r"\s*\(%s\)\s*$" % sid, "", title)
    return title, "page"


def vintage_obs(sid: str, start: str, vintage: str) -> tuple[list[list], dict]:
    key = _key()
    if key:
        url = (f"{API}/series/observations?series_id={sid}&api_key={key}&file_type=json"
               f"&observation_start={start}&realtime_start={vintage}&realtime_end={vintage}")
        try:
            body, meta = fetch(url, "fred", f"obs_{sid}_{vintage}.json")
        except RuntimeError as e:  # la série n'existait pas encore dans ALFRED à cette date
            if "does not exist in ALFRED" in str(e):
                return [], {"url": url.replace(key, "REDACTED"), "mode": "api", "absent": True}
            raise
        meta = dict(meta, url=meta["url"].replace(key, "REDACTED"), mode="api")
        rows = [[o["date"], float(o["value"])] for o in json.loads(body)["observations"] if o["value"] not in (".", "")]
        return rows, meta
    url = f"https://alfred.stlouisfed.org/graph/alfredgraph.csv?id={sid}&vintage_date={vintage}&cosd={start}"
    try:
        body, meta = fetch(url, "fred", f"alfred_{sid}_{vintage}.csv")
    except Exception as e:  # 404 : la série n'existait pas encore à cette date
        if "HTTP 404" in str(e):
            return [], {"url": url, "mode": "alfred_csv", "absent": True}
        raise
    meta = dict(meta, mode="alfred_csv")
    rd = csv.reader(io.StringIO(body.decode()))
    header = next(rd)
    rows = []
    for r in rd:
        if len(r) < 2 or r[1] in (".", ""):
            continue
        rows.append([r[0], float(r[1])])
    meta["csv_header"] = header
    return rows, meta


def first_release(sid: str, start: str, end: str) -> dict | None:
    """Date de première publication de chaque observation (API seulement)."""
    key = _key()
    if not key:
        return None
    # premier vintage existant dans la fenêtre (une série peut n'apparaître dans ALFRED qu'en cours de route)
    vb, _ = fetch(f"{API}/series/vintagedates?series_id={sid}&api_key={key}&file_type=json&realtime_start={start}&realtime_end={end}",
                  "fred", f"vintagedates_{sid}_{end}.json")
    vds = json.loads(vb).get("vintage_dates") or []
    if not vds:
        return {}
    url = (f"{API}/series/observations?series_id={sid}&api_key={key}&file_type=json"
           f"&observation_start={start}&realtime_start={vds[0]}&realtime_end={end}")
    body, _ = fetch(url, "fred", f"rt_{sid}_{end}.json")
    # chaque ligne = (observation, période de validité) ; la première publication = le plus petit realtime_start
    first: dict = {}
    for o in json.loads(body)["observations"]:
        if o["realtime_start"] < first.get(o["date"], "9999"):
            first[o["date"]] = o["realtime_start"]
    return first


def run() -> dict:
    series = load_curation("series.json")
    snaps = load_curation("snapshots.json")
    out = {"mode": "api" if _key() else "alfred_csv", "series": {}}
    errors = []
    for s in series:
        sid = s["id"]
        title, title_src = series_title(sid)
        discontinued = "(DISCONTINUED)" in title
        norm = title.replace("(DISCONTINUED)", "").strip()
        title_ok = norm.lower() == s["expected_title"].strip().lower()
        if not title_ok:
            errors.append(f"{sid}: titre « {title} » ≠ attendu « {s['expected_title']} »")
        entry = {"meta": s, "title": title, "title_source": title_src, "title_verified": title_ok,
                 "discontinued_today": discontinued, "vintages": {}}
        for sn in snaps:
            rows, meta = vintage_obs(sid, s["start"], sn["date"])
            if meta.get("absent"):
                entry["vintages"][sn["id"]] = {"vintage_date": sn["date"], "obs": [], "provenance": meta,
                                               "absent": "série inexistante dans ALFRED à cette date"}
                continue
            if not rows and s["start"] > sn["date"]:  # fenêtre d'étude postérieure à cet instantané : rien à montrer
                entry["vintages"][sn["id"]] = {"vintage_date": sn["date"], "obs": [], "provenance": meta, "absent": "hors de la fenêtre d'étude"}
                continue
            # contrôles automatiques : non vide, dates triées, aucune date d'observation postérieure au vintage
            assert rows, f"{sid}@{sn['date']}: vide"
            assert all(rows[i][0] < rows[i + 1][0] for i in range(len(rows) - 1)), f"{sid}: dates non triées"
            assert rows[-1][0] <= sn["date"], f"{sid}@{sn['date']}: observation postérieure au vintage"
            entry["vintages"][sn["id"]] = {"vintage_date": sn["date"], "obs": rows, "provenance": meta}
        entry["first_release"] = first_release(sid, s["start"], snaps[-1]["date"])
        out["series"][sid] = entry
        print(f"  {sid:18s} titre {'OK' if title_ok else 'ÉCART'} · " + " · ".join(
            (f"{k}:{len(v['obs'])} obs → {v['obs'][-1][0]}={v['obs'][-1][1]}" if v['obs'] else f"{k}: absente") for k, v in entry["vintages"].items()))
    out["errors"] = errors
    (CACHE / "fred_normalized.json").write_text(json.dumps(out, indent=1))
    if errors:
        print("ERREURS :", *errors, sep="\n  ")
        sys.exit(1)
    return out


if __name__ == "__main__":
    run()
