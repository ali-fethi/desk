"""Données du Desk, avant la presse.

Pour chaque histoire, le Desk choisit les séries qui l'éclairent (taux, prime de terme, pétrole, crédit, actions, change, BCE…),
les lit telles qu'elles étaient disponibles à la date de l'événement (veille.kb, point-in-time) et les donne à l'analyse comme
une source vérifiée : « Données du Desk ». Les variations (une semaine, un mois, trois mois) se calculent à partir de ces valeurs,
au lieu d'empiler « selon le FT, selon Bloomberg ».

Ce que ces données ne démontrent pas est dit dans les prompts (veille.analyse.LIMITES) : des rendements ne disent pas ce que le marché
anticipe pour les taux directeurs (il faudrait les futures ou les OIS) ; le 2 ans et le 10 ans seuls n'isolent pas la prime de terme
(l'estimation Kim-Wright, THREEFYTP10, est un modèle, présenté comme tel).
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from veille import kb

# séries explorables : identifiant → (libellé, unité, source)
SERIES = {
    "DGS2": ("Treasury 2 ans", "%", "FRED"), "DGS5": ("Treasury 5 ans", "%", "FRED"), "DGS10": ("Treasury 10 ans", "%", "FRED"),
    "DGS30": ("Treasury 30 ans", "%", "FRED"), "T10Y2Y": ("Écart 10 ans − 2 ans (Treasuries)", "%", "FRED"),
    "THREEFYTP10": ("Prime de terme à 10 ans, estimation Kim-Wright (modèle)", "%", "FRED"),
    "DFF": ("Taux effectif des fonds fédéraux", "%", "FRED"), "SOFR": ("SOFR", "%", "FRED"), "T10YIE": ("Inflation anticipée à 10 ans (point mort)", "%", "FRED"),
    "DCOILWTICO": ("Pétrole WTI", "$", "FRED"), "DCOILBRENTEU": ("Pétrole Brent", "$", "FRED"),
    "BAMLC0A0CM": ("Spread des obligations IG en dollars (OAS)", "%", "FRED"), "BAMLC0A4CBBB": ("Spread des obligations BBB en dollars (OAS)", "%", "FRED"),
    "BAMLH0A0HYM2": ("Spread haut rendement en dollars (OAS)", "%", "FRED"), "BAMLHE00EHYIOAS": ("Spread haut rendement en euros (OAS)", "%", "FRED"),
    "SP500": ("S&P 500", "points", "FRED"), "NASDAQCOM": ("Nasdaq Composite", "points", "FRED"), "VIXCLS": ("VIX", "points", "FRED"),
    "DTWEXBGS": ("Dollar, indice large", "points", "FRED"), "DEXUSEU": ("Dollar par euro", "$", "FRED"), "DEXJPUS": ("Yens par dollar", "¥", "FRED"),
    "CBBTCUSD": ("Bitcoin (Coinbase)", "$", "FRED"), "ECBDFR": ("Taux de la facilité de dépôt de la BCE", "%", "FRED"),
    "ECB:AAA_2Y": ("Taux zéro-coupon 2 ans, zone euro AAA (BCE)", "%", "BCE"), "ECB:AAA_10Y": ("Taux zéro-coupon 10 ans, zone euro AAA (BCE)", "%", "BCE"),
}

PACKS = [  # (motifs, séries) : le premier motif trouvé dans l'histoire ajoute ses séries
    (r"treasur|obligat|rendement|yield|taux|fed\b|fomc|waller|bowman|powell|bond|dette souveraine|courbe", ["DGS2", "DGS10", "THREEFYTP10", "DFF"]),
    (r"inflation|cpi|pce|prix à la consommation", ["T10YIE", "DGS10"]),
    (r"pétrol|petrol|\boil\b|brent|wti|opep|opec|\baie\b|\biea\b|iran|brut", ["DCOILBRENTEU", "DCOILWTICO"]),
    (r"\bbce\b|\becb\b|zone euro|eurozone|lagarde|schnabel", ["ECB:AAA_2Y", "ECB:AAA_10Y", "ECBDFR", "DEXUSEU"]),
    (r"spread|crédit privé|high yield|haut rendement|junk|crédit|private credit", ["BAMLC0A0CM", "BAMLH0A0HYM2"]),
    (r"action|bourse|s&p|nasdaq|marché actions|krach|rout|ipo|introduction en bourse|valorisation|nvidia|tech\b", ["SP500", "NASDAQCOM", "VIXCLS"]),
    (r"dollar|change|devise", ["DTWEXBGS", "DEXUSEU"]),
    (r"\byen\b|japon|boj", ["DEXJPUS"]),
    (r"bitcoin|crypto|stablecoin", ["CBBTCUSD"]),
]
MAX_SERIES = 5


def choose(text: str) -> list[str]:
    t = (text or "").lower()
    out: list[str] = []
    for pat, ids in PACKS:
        if re.search(pat, t):
            out += [i for i in ids if i not in out]
    return out[:MAX_SERIES]


def _load(sid: str, start: str, end: str):
    if sid.startswith("ECB:AAA_"):
        kb.ecb_curve(int(re.search(r"(\d+)Y", sid).group(1)), start, end)
        return sid
    kb.fred(sid, start, end)
    return "FRED:" + sid


def observations(sid: str, start: str, end: str, as_of: str | None = None) -> list[tuple[str, float]]:
    """Observations d'une série, chacune telle qu'elle était disponible (as_of : date d'information, sinon aujourd'hui)."""
    concept = _load(sid, start, end)
    rows = kb.market(concept, as_of or "9999-12-31", start)
    return [(r["period_end"], float(r["value"])) for r in rows if r["period_end"] <= end]


def _at_or_before(obs, d):
    best = None
    for o in obs:
        if o[0] <= d:
            best = o
    return best


def pack(text: str, at: str) -> dict | None:
    """Source « Données du Desk » pour une histoire datée « at » : valeurs à la date, il y a une semaine, un mois, trois mois."""
    ids = choose(text)
    if not ids:
        return None
    day = at[:10]
    start = (date.fromisoformat(day) - timedelta(days=100)).isoformat()
    lines, used = [], []
    for sid in ids:
        try:
            obs = observations(sid, start, day, as_of=at)
        except Exception:
            continue
        if not obs:
            continue
        label, unit, src = SERIES[sid]
        last = obs[-1]
        refs = [("la dernière valeur disponible", last)]
        for k, lbl in ((7, "une semaine avant"), (30, "un mois avant"), (91, "trois mois avant")):
            o = _at_or_before(obs, (date.fromisoformat(last[0]) - timedelta(days=k)).isoformat())
            if o:
                refs.append((lbl, o))
        lo, hi = min(obs, key=lambda o: o[1]), max(obs, key=lambda o: o[1])
        u = "" if unit == "points" else f" {unit}"
        lines.append(f"{label} ({sid}, {src}, en {unit}) :")
        for lbl, o in refs:
            lines.append(f"  {label} au {o[0]} ({lbl}) : {o[1]:.2f}{u}")
        lines.append(f"  {label}, plus bas sur 100 jours : {lo[1]:.2f}{u} le {lo[0]} ; plus haut : {hi[1]:.2f}{u} le {hi[0]}")
        used.append(sid)
    if not lines:
        return None
    text = ("Données du Desk, telles qu'elles étaient disponibles le " + day + " (séries quotidiennes : une observation est disponible "
            "le lendemain de sa date). Les écarts et variations se calculent à partir de ces valeurs.\n" + "\n".join(lines))
    return {"role": "donnees", "niveau": "officiel", "publisher": "Données du Desk (" + ", ".join(sorted({SERIES[s][2] for s in used})) + ")",
            "url": "desk:donnees:" + ",".join(used) + ":" + day, "title": "Données de marché du Desk", "published_at": at, "text": text,
            "lu": "séries du Desk", "series": used}
