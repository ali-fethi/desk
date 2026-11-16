"""Données des articles interactifs conçus dans Claude Design (gabarit repris tel quel, branché ici sur les données du Desk).

Chaque article déclare son événement, sa société et sa fenêtre de réaction du marché ; tout le reste vient des données du Desk
(comptes déposés, cours vérifiés par citation, valorisation calculée par veille.cours, réaction par veille.reaction).
"""
from __future__ import annotations

from veille import cours, db, kb, reaction

ARTICLES = {
    "ev_1db6b81174fc882a": {"page": "nvidia", "company": "NVIDIA CORP", "at": "2026-11-14T00:00:00Z", "t0": "2026-11-11", "t1": "2026-11-13",
                            "market": ("S&P 500 index", "S&P 500"), "sector": ("VanEck Semiconductor ETF SMH", "les semi-conducteurs (fonds SMH)"),
                            "pairs": ["Advanced Micro Devices", "Broadcom"]},
}


def _quarter(eid: str, at: str, concepts: list[str]) -> dict | None:
    """Dernier trimestre publié (durée d'environ 91 jours) d'un agrégat."""
    c, rows = cours._rows(eid, at, concepts)
    q = [r for r in rows if r["period_start"] and 80 <= cours._dur(r) <= 100]
    r = max(q, key=lambda r: r["period_end"], default=None)
    return {"value": r["value"], "start": r["period_start"], "end": r["period_end"]} if r else None


def data(event_id: str) -> dict | None:
    a = ARTICLES.get(event_id)
    if not a:
        return None
    v = cours.valuation(a["company"], a["at"], search=False)
    if not v:
        return None
    e = kb.resolve(a["company"])
    G = cours.GAAP[v["std"]]
    rev_q, ebit_q = _quarter(e["id"], a["at"], G["rev"]), _quarter(e["id"], a["at"], G["ebit"])
    shares = next((c for c in v["composantes"] if c["cle"] == "actions"), None)
    sh = cours.instant(e["id"], a["at"], G["shares"])
    r = reaction.window(a["company"], a["t0"], a["t1"], a["market"], a.get("sector"), shares=sh["value"] if sh else None)
    rev = cours.ltm(e["id"], a["at"], G["rev"])
    row = lambda pv: {"nom": pv["name"], "ve_ebitda": pv.get("ev_ebitda"), "croissance": pv.get("ebitda_growth"), "conversion": pv.get("conversion"),
                      "marge": pv["ebitda"] / pv["revenue"] if pv.get("ebitda") and pv.get("revenue") else None, "seance": pv["quote"]["session"]}
    comps = [row(v)]
    for n in a.get("pairs", []):   # multiples des pairs, calculés par le Desk au même jour (cours vérifié par citation, comptes déposés)
        try:
            pv = cours.valuation(n, a["at"])
        except Exception:
            pv = None
        if pv and pv.get("ev_ebitda"):
            comps.append(row(pv))
    ev_row = db.q("SELECT id, title, json_extract(page,'$.titre') t FROM events WHERE id=?", (event_id,))
    return {
        "event_id": event_id, "page": a["page"], "titre_page": (ev_row[0]["t"] if ev_row else None),
        "cours": v["quote"]["price"], "seance": v["quote"]["session"], "devise": v["currency"],
        "capitalisation": v["mcap"] / 1e9, "ve": v.get("ev", 0) / 1e9, "dette_nette": (v.get("ev", v["mcap"]) - v["mcap"]) / 1e9,
        "ebitda": v["ebitda"] / 1e9, "ve_ebitda": v.get("ev_ebitda"), "croissance_ebitda": v.get("ebitda_growth"),
        "marge_ebitda": v["ebitda"] / rev["value"] if rev else None, "conversion": v.get("conversion"),
        "trimestre": {"ca": rev_q["value"] / 1e9, "marge_op": ebit_q["value"] / rev_q["value"], "fin": rev_q["end"]} if rev_q and ebit_q and rev_q["end"] == ebit_q["end"] else None,
        "valorisation": v, "reaction": r, "actions": shares, "comparables": comps,
    }
