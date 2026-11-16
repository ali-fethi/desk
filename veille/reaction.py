"""Réaction du marché à un événement : rendement anormal sur une fenêtre d'événement.

Méthode (étude d'événement, version simple) :
- fenêtre d'événement : de la dernière clôture avant l'annonce (t0) à la clôture du dernier jour retenu (t1) ;
- rendement de la société sur la fenêtre, comparé à celui du marché (indice large) et du secteur (fonds sectoriel) ;
- rendement anormal ajusté du marché : rendement de la société − rendement de la référence (bêta supposé égal à 1, faute d'historique
  de cours pour l'estimer) ; cumulé jour par jour (somme) et en achat-conservation ;
- effet en valeur : rendement anormal × capitalisation à t0.
Ce que la méthode ne fait pas : isoler parfaitement la cause (d'autres nouvelles tombent les mêmes jours, l'information a pu fuiter
avant t0, la société pèse elle-même dans l'indice et le fonds sectoriel, le bêta réel diffère de 1).
Les cours viennent de veille.cours.close (recherche web vérifiée par citation, une valeur par jour), jamais d'un historique simulé.
"""
from __future__ import annotations

from datetime import date, timedelta

from veille import cours


def _days(d0: str, d1: str) -> list[str]:
    out, d = [], date.fromisoformat(d0)
    while d <= date.fromisoformat(d1):
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def _closes(name: str, days: list[str]) -> list[dict]:
    res = []
    for d in days:
        q = cours.close(name, d + "T23:00:00Z")
        if q and q["session"] == d:
            res.append({"day": d, "price": q["price"], "source": q["source"], "citation": q.get("citation")})
    return res


def window(company: str, t0: str, t1: str, market: tuple[str, str], sector: tuple[str, str] | None = None, shares: float | None = None) -> dict | None:
    """t0 : dernière séance avant l'annonce ; t1 : dernière séance de la fenêtre. market/sector : (nom de recherche, libellé)."""
    days = _days(t0, t1)
    series = {"societe": (company, company), "marche": market}
    if sector:
        series["secteur"] = sector
    px = {k: _closes(n, days) for k, (n, _) in series.items()}
    common = sorted(set.intersection(*[{x["day"] for x in v} for v in px.values()]))
    if len(common) < 2 or common[0] != t0:
        return None
    get = {k: {x["day"]: x for x in v} for k, v in px.items()}
    out = {"t0": t0, "t1": common[-1], "jours": [], "methode": "rendement anormal ajusté du marché (bêta supposé égal à 1)",
           "references": {k: lab for k, (_, lab) in series.items()}, "sources": {}}
    for k in series:
        out["sources"][k] = sorted({get[k][d]["source"] for d in common if get[k][d].get("source")})
    for a, b in zip(common, common[1:]):
        r = {k: get[k][b]["price"] / get[k][a]["price"] - 1 for k in series}
        out["jours"].append({"jour": b, **{f"r_{k}": r[k] for k in series},
                             "ar_marche": r["societe"] - r["marche"], **({"ar_secteur": r["societe"] - r["secteur"]} if sector else {})})
    cum = {k: get[k][common[-1]]["price"] / get[k][t0]["price"] - 1 for k in series}
    out["cumul"] = cum
    out["car_marche"] = sum(j["ar_marche"] for j in out["jours"])
    out["bhar_marche"] = (1 + cum["societe"]) / (1 + cum["marche"]) - 1
    if sector:
        out["car_secteur"] = sum(j["ar_secteur"] for j in out["jours"])
        out["bhar_secteur"] = (1 + cum["societe"]) / (1 + cum["secteur"]) - 1
    if shares:
        cap0 = get["societe"][t0]["price"] * shares
        out["cap_t0"] = cap0
        out["valeur_brute"] = cap0 * cum["societe"]
        out["valeur_anormale_marche"] = cap0 * out["bhar_marche"]
        if sector:
            out["valeur_anormale_secteur"] = cap0 * out["bhar_secteur"]
    out["limites"] = ["Le bêta n'est pas estimé (pas d'historique de cours) : une action plus sensible que le marché amplifie mécaniquement ses mouvements.",
                      "D'autres nouvelles ont pu tomber les mêmes jours ; l'information a pu circuler avant la première séance retenue.",
                      "La société pèse elle-même dans l'indice et dans le fonds sectoriel : la référence est en partie contaminée."]
    return out
