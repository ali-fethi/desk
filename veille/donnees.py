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
    # statistiques macro (mensuelles ou trimestrielles) : le Desk calcule lui-même glissements et variations
    "CPIAUCSL": ("Indice des prix à la consommation (CPI), États-Unis", "indice", "FRED"), "CPILFESL": ("CPI hors alimentation et énergie, États-Unis", "indice", "FRED"),
    "PCEPILFE": ("Déflateur PCE hors alimentation et énergie, États-Unis", "indice", "FRED"), "UNRATE": ("Taux de chômage, États-Unis", "%", "FRED"),
    "PAYEMS": ("Emplois salariés non agricoles, États-Unis", "milliers", "FRED"), "A191RL1Q225SBEA": ("Croissance du PIB réel, rythme annualisé, États-Unis", "%", "FRED"),
}
MACRO = {"CPIAUCSL", "CPILFESL", "PCEPILFE", "UNRATE", "PAYEMS", "A191RL1Q225SBEA"}
# délai de publication après la fin de la période (jours) : une statistique n'est connue qu'après sa publication, jamais à la date de
# la période elle-même (sinon une page du 5 novembre « connaîtrait » l'inflation d'octobre, publiée vers le 12)
PUB_LAG = {"CPIAUCSL": 10, "CPILFESL": 10, "UNRATE": 3, "PAYEMS": 3, "PCEPILFE": 26, "A191RL1Q225SBEA": 26}

PACKS = [  # (motifs, séries) : le premier motif trouvé dans l'histoire ajoute ses séries
    (r"treasur|obligat|rendement|yield|taux|fed\b|fomc|waller|bowman|powell|bond|dette souveraine|courbe", ["DGS2", "DGS10", "THREEFYTP10", "DFF"]),
    (r"inflation|cpi|pce|prix à la consommation|désinflation", ["CPIAUCSL", "CPILFESL", "PCEPILFE"]),
    (r"emploi|chômage|payroll|jobs report|nonfarm|marché du travail|salaires", ["UNRATE", "PAYEMS"]),
    (r"\bpib\b|\bgdp\b|croissance économique|récession", ["A191RL1Q225SBEA"]),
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


COMPANY_CONCEPTS = [  # (mots-clés de concept XBRL ou ESEF, libellé)
    (["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "ifrs-full:Revenue"], "Chiffre d'affaires"),
    (["OperatingIncomeLoss", "ProfitLossFromOperatingActivities"], "Résultat opérationnel"),
    (["NetIncomeLoss", "ifrs-full:ProfitLoss"], "Résultat net"),
    (["LongTermDebt", "LongTermDebtNoncurrent", "ifrs-full:Borrowings", "NoncurrentBorrowings"], "Dette financière"),
    (["CashAndCashEquivalentsAtCarryingValue", "ifrs-full:CashAndCashEquivalents"], "Trésorerie"),
]


def company_lines(company: str, at: str) -> tuple[list[str], str]:
    """Historique financier déposé (SEC XBRL ou ESEF) tel que disponible à la date : les quatre dernières périodes par grandeur."""
    if not company:
        return [], ""
    from veille.enquete import _scale_value, _unit
    e = kb.resolve(company)
    if not e.get("cik") and not e.get("lei"):
        return [], ""
    try:
        if e.get("cik"):
            kb.sec_facts(e["cik"], e["id"])
        elif e.get("lei"):
            kb.esef_facts(e["lei"], e["id"])
    except Exception:
        return [], ""
    lines = []
    for concepts, lab in COMPANY_CONCEPTS:
        best = []
        for c in concepts:   # le concept le plus récemment déposé (une société change parfois de concept : Revenues → RevenueFromContract…)
            full = c if ":" in c else None
            rows = kb.values(e["id"], at, concepts=[full] if full else None, keywords=None if full else [c], limit_periods=12)
            rows = [r for r in rows if (r["concept"] == full if full else r["concept"].split(":")[-1] == c)]
            if rows and (not best or max(r["period_end"] for r in rows) > max(r["period_end"] for r in best)):
                best = rows
        per_end = {}
        for r in best:   # une valeur par date de clôture : la période la plus courte (le trimestre plutôt que le cumul)
            dur = (date.fromisoformat(r["period_end"]) - date.fromisoformat(r["period_start"])).days if r["period_start"] else 0
            if r["period_end"] not in per_end or dur < per_end[r["period_end"]][0]:
                per_end[r["period_end"]] = (dur, r)
        for _, r in sorted(per_end.values(), key=lambda x: x[1]["period_end"], reverse=True)[:4]:
            v, u = _scale_value(r["value"], _unit(r["unit"]))
            per = f"du {r['period_start']} au {r['period_end']}" if r["period_start"] else f"au {r['period_end']}"
            lines.append(f"  {e['name']}, {lab} {per} ({r['concept']}, {r['form']}, déposé le {r['available_at'][:10]}) : {v:.3f} {u}")
    return ([f"{e['name']} ({'SEC XBRL' if e.get('cik') else 'ESEF'}) :"] + lines) if lines else [], ("SEC XBRL" if e.get("cik") else "ESEF")


def macro_lines(sid: str, at: str) -> list[str]:
    """Statistique macro telle que publiée à la date : dernier point, glissement sur un an (indices), variation sur un mois."""
    label, unit, src = SERIES[sid]
    day = at[:10]
    start = (date.fromisoformat(day) - timedelta(days=430)).isoformat()
    def published(d):   # fin de la période (mois ou trimestre) + délai de publication
        d0 = date.fromisoformat(d)
        m = d0.month + (3 if sid == "A191RL1Q225SBEA" else 1)
        end = date(d0.year + (m - 1) // 12, (m - 1) % 12 + 1, 1) - timedelta(days=1)
        return (end + timedelta(days=PUB_LAG.get(sid, 10))).isoformat() <= day
    obs = [o for o in observations(sid, start, day, as_of=at) if published(o[0])]
    if len(obs) < 2:
        return []
    mois = lambda d: date.fromisoformat(d).strftime("%m/%Y")
    last, prev = obs[-1], obs[-2]
    L = [f"{label} ({sid}, {src}), telle que publiée au {day} :"]
    if unit == "indice":
        yr = _at_or_before(obs, (date.fromisoformat(last[0]) - timedelta(days=360)).isoformat())
        want = (date.fromisoformat(last[0]) - timedelta(days=365)).isoformat()[:7]
        if yr and yr[0][:7] == want:
            L.append(f"  {label}, glissement sur un an en {mois(last[0])} : {100 * (last[1] / yr[1] - 1):.1f} % (indice {last[1]:.3f} contre {yr[1]:.3f} en {mois(yr[0])})")
        else:
            L.append(f"  {label}, glissement sur un an en {mois(last[0])} : non calculable, aucune valeur publiée pour {want[5:]}/{want[:4]}")
        L.append(f"  {label}, variation sur un mois en {mois(last[0])} : {100 * (last[1] / prev[1] - 1):.1f} %")
    elif unit == "milliers":
        L.append(f"  {label}, variation en {mois(last[0])} : {last[1] - prev[1]:+.0f} milliers (niveau {last[1]:.0f} milliers)")
    else:
        L.append(f"  {label} au {last[0]} : {last[1]:.1f} % (période précédente, {prev[0]} : {prev[1]:.1f} %)")
    return L


def pack(text: str, at: str, company: str = "", category: str | None = None) -> dict | None:
    """Source « Données du Desk » pour une histoire datée « at » : séries de marché (valeurs à la date, il y a une semaine, un mois,
    trois mois), statistiques macro (glissements calculés par le Desk), et pour une société son historique financier déposé, son cours
    du jour et ses multiples, tels que disponibles à cette date. Un sujet d'entreprise ne reçoit pas de courbes de marché par défaut :
    la lecture est celle d'un banquier d'affaires, les taux et indices n'y entrent que s'ils changent la décision ou la valeur."""
    from veille.lecture import ANGLE
    corporate = ANGLE.get(category or "", "neutre") in ("coeur", "complement")
    ids = [] if corporate else choose(text)
    macro = [i for i in ids if i in MACRO]
    ids = [i for i in ids if i not in MACRO]
    clines, csrc = company_lines(company, at)
    qlines = []
    if company:
        from veille import cours
        qlines = cours.lines(company, at)
    mlines = []
    for sid in macro:
        try:
            mlines += macro_lines(sid, at)
        except Exception:
            continue
    clines = mlines + clines + qlines
    if not ids and not clines:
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
    lines += clines
    if not lines:
        return None
    text = ("Données du Desk, telles qu'elles étaient disponibles le " + day + " (séries quotidiennes : une observation est disponible "
            "le lendemain de sa date). Les écarts et variations se calculent à partir de ces valeurs.\n" + "\n".join(lines))
    used += macro
    srcs = {SERIES[s][2] for s in used} | ({csrc} if csrc else set()) | ({"cours du jour"} if qlines else set())
    return {"role": "donnees", "niveau": "officiel", "publisher": "Données du Desk (" + ", ".join(sorted(x for x in srcs if x)) + ")",
            "url": "desk:donnees:" + ",".join(used) + ":" + (company or "").lower().replace(" ", "-")[:40] + ":" + day + ":"
                   + __import__("hashlib").sha1(text.encode()).hexdigest()[:10],   # une source par contenu : jamais réécrite par un autre événement
            "title": "Données de marché du Desk", "published_at": at, "text": text,
            "lu": "séries du Desk", "series": used}
