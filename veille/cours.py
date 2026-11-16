"""Cours du jour et multiples calculés par le Desk.

Pas d'historique de cours à ce stade : un seul cours de clôture par société et par jour (la dernière séance à la date de l'événement),
trouvé par la recherche web de l'API (aucun site interrogé directement, aucune restriction contournée) et retenu seulement si un passage
cité mot pour mot par l'outil contient le prix, la séance et la devise. Il est conservé (table quotes) avec sa source.

Multiples (sociétés déposant à la SEC, données XBRL telles que disponibles à la date) :
- capitalisation = cours × actions en circulation (page de garde du dernier dépôt) ;
- valeur d'entreprise = capitalisation + dette financière − trésorerie et placements courants (même date de bilan) ;
- agrégats sur les douze derniers mois (LTM) = dernier exercice + cumul de l'exercice en cours − cumul comparable de l'exercice précédent ;
- EBITDA = résultat d'exploitation + dotations aux amortissements ; P/E = cours ÷ BPA dilué LTM.
Chaque ligne dit sa formule et ses entrées : le lecteur peut refaire le calcul.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta

from veille import db, kb
from veille.llm import call

CHECK_MODEL = "claude-haiku-5-5"
SCHEMA_SQL = """CREATE TABLE IF NOT EXISTS quotes (id TEXT PRIMARY KEY, entity TEXT, day TEXT, price REAL, currency TEXT, session TEXT,
source TEXT, url TEXT, citation TEXT, fetched_at TEXT)"""

QUOTE_SYSTEM = """Tu lis des extraits de pages web cités mot pour mot. Trouve le cours de CLÔTURE de l'action demandée à la séance demandée
(ou à la dernière séance avant cette date). « citation » : copie EXACTE d'un passage d'un extrait qui contient le prix (et si possible la
date) ; « raw » : le prix tel qu'écrit dans la citation ; « seance » : AAAA-MM-JJ ; « devise » : USD, EUR, GBP… ; « url » : l'adresse de
l'extrait. Préfère les extraits de niveau « officiel » ou « reference » (bourse, émetteur, presse financière de référence). Si aucun
extrait ne donne clairement ce cours de clôture, « trouve » = false. N'utilise rien d'autre que les extraits."""
QUOTE_SCHEMA = {"type": "object", "properties": {"trouve": {"type": "boolean"}, "raw": {"type": "string"}, "seance": {"type": "string"},
                                                 "devise": {"type": "string"}, "citation": {"type": "string"}, "url": {"type": "string"}},
                "required": ["trouve", "raw", "seance", "devise", "citation", "url"], "additionalProperties": False}


def _init():
    db.x(SCHEMA_SQL)


def _n(s: str) -> str:
    return " ".join((s or "").replace("’", "'").split()).lower()


def close(company: str, at: str) -> dict | None:
    """Cours de clôture de la dernière séance à la date « at » (une recherche par société et par jour, puis cache)."""
    _init()
    e = kb.resolve(company)
    day = at[:10]
    have = db.q("SELECT * FROM quotes WHERE entity=? AND day=?", (e["id"], day))
    if have:
        if have[0]["price"]:
            return have[0]
        from datetime import datetime, timezone
        age_h = (datetime.now(timezone.utc) - datetime.fromisoformat(have[0]["fetched_at"].replace("Z", "+00:00"))).total_seconds() / 3600
        if age_h < 6:                                  # un échec est réessayé au bout de six heures
            return None
    d = date.fromisoformat(day)
    while d.weekday() >= 5:                            # week-end : la dernière séance est le vendredi
        d -= timedelta(days=1)
    seance = d.isoformat()
    from veille import web
    from veille.analyse import _num
    name, tick = e.get("name") or company, e.get("ticker")
    row = {"id": f"{e['id']}:{day}", "entity": e["id"], "day": day, "price": None, "fetched_at": db.now()}
    rank = {"officiel": 0, "reference": 1}
    label = f"{name}{f' ({tick})' if tick else ''}"
    # deux formulations : la seconde cherche une phrase d'actualité (« shares closed at »), plus citable qu'un tableau sans en-têtes
    for q in (f"{name} {tick or ''} stock closing price {seance}".strip(), f"{name} shares closed at {seance}"):
        res = web.search(q, purpose="cours", ref=f"cours:{e['id']}:{day}", max_uses=1, entity=name,
                         question=f"Quel est le cours de clôture de l'action {label} à la séance du {seance}, ou à la dernière séance avant "
                                  f"cette date ? Donne la date de la séance, le prix et la devise.")
        extraits = sorted(({"url": x["url"], "source": x["titre_source"], "niveau": x["niveau"], "texte": t} for x in res.get("extraits", []) for t in x["extraits"]),
                          key=lambda x: rank.get(x["niveau"], 2))   # sources officielles et de référence d'abord
        if not extraits:
            continue
        r = call(CHECK_MODEL, QUOTE_SYSTEM, json.dumps({"societe": name, "ticker": tick, "seance_demandee": seance, "extraits": extraits}, ensure_ascii=False),
                 max_tokens=600, purpose="cours", ref=f"cours:{e['id']}:{day}", schema=QUOTE_SCHEMA, effort="low", thinking={"type": "disabled"})["data"]
        src = next((x for x in extraits if x["url"] == r["url"] and r["citation"] and _n(r["citation"]) in _n(x["texte"])), None)
        v = _num(r["raw"]) if r["trouve"] else None
        ok_day = bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["seance"] or "")) and \
            (date.fromisoformat(day) - timedelta(days=6)).isoformat() <= r["seance"] <= day
        if src and v and ok_day and r["raw"] in r["citation"]:
            row.update(price=v, currency=(r["devise"] or "").upper()[:3], session=r["seance"], source=src["source"], url=src["url"], citation=r["citation"][:400])
            break
    db.upsert("quotes", row)
    return row if row["price"] else None


# ---------------------------------------------------------------- agrégats déposés
def _rows(eid, at, concepts):
    """Le concept le plus récemment déposé parmi les candidats (une société change de concept : Revenues → RevenueFromContract…)."""
    best, best_rows = None, []
    for c in concepts:
        rows = kb.values(eid, at, concepts=[c], limit_periods=20)
        if rows and (not best_rows or max(r["period_end"] for r in rows) > max(r["period_end"] for r in best_rows)):
            best, best_rows = c, rows
    return best, best_rows


def _dur(r):
    return (date.fromisoformat(r["period_end"]) - date.fromisoformat(r["period_start"])).days if r["period_start"] else 0


def ltm(eid: str, at: str, concepts: list[str]) -> dict | None:
    """Agrégat de flux sur les douze derniers mois, à partir des dépôts disponibles à la date (exercice, ou exercice + cumul − cumul)."""
    c, rows = _rows(eid, at, concepts)
    rows = [r for r in rows if r["period_start"]]
    if not rows:
        return None
    end = max(r["period_end"] for r in rows)
    ytd = max((r for r in rows if r["period_end"] == end), key=_dur)
    if 350 <= _dur(ytd) <= 380:
        return {"concept": c, "value": ytd["value"], "detail": f"exercice clos le {end}", "end": end, "annuel": True}
    fy = max((r for r in rows if 350 <= _dur(r) <= 380 and r["period_end"] < end), key=lambda r: r["period_end"], default=None)
    if not fy or (date.fromisoformat(end) - date.fromisoformat(fy["period_end"])).days > 370:   # jamais un exercice ancien avec un cumul récent
        return None
    prev_end = (date.fromisoformat(end) - timedelta(days=364)).isoformat()
    prev = next((r for r in rows if abs((date.fromisoformat(r["period_end"]) - date.fromisoformat(prev_end)).days) <= 8
                 and abs(_dur(r) - _dur(ytd)) <= 8), None)
    if not prev:   # pas de cumul comparable : le dernier exercice, dit comme tel
        return {"concept": c, "value": fy["value"], "detail": f"exercice clos le {fy['period_end']}", "end": fy["period_end"], "annuel": True}
    return {"concept": c, "value": fy["value"] + ytd["value"] - prev["value"], "end": end, "annuel": False,
            "detail": f"exercice clos le {fy['period_end']} + cumul au {end} − cumul au {prev['period_end']}"}


def previous_fy(eid: str, at: str, concepts: list[str], before: str) -> dict | None:
    """Exercice précédent (pour le contrôle de cohérence avec l'historique)."""
    c, rows = _rows(eid, at, concepts)
    rows = [r for r in rows if r["period_start"] and 350 <= _dur(r) <= 380 and r["period_end"] < before]
    r = max(rows, key=lambda r: r["period_end"], default=None)
    return {"concept": c, "value": r["value"], "end": r["period_end"]} if r else None


def instant(eid: str, at: str, concepts: list[str], on: str | None = None) -> dict | None:
    best = None
    for c in concepts:
        rows = [r for r in kb.values(eid, at, concepts=[c], limit_periods=4) if not r["period_start"]]
        if on:
            rows = [r for r in rows if r["period_end"] == on]
        if rows:
            r = max(rows, key=lambda r: r["period_end"])
            if not best or r["period_end"] > best["end"]:
                best = {"concept": c, "value": r["value"], "end": r["period_end"]}
    return best


# Concepts par référentiel. US GAAP (SEC) : agrégats trimestriels, d'où des douze mois glissants. IFRS (ESEF, sociétés européennes) :
# rapports annuels (et parfois semestriels) ; la dette locative IFRS 16 entre dans la dette nette, puisque l'EBITDA IFRS exclut les loyers.
GAAP = {
    "us": {"rev": ["us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax", "us-gaap:Revenues", "us-gaap:SalesRevenueNet"],
           "ebit": ["us-gaap:OperatingIncomeLoss"],
           "da": ["us-gaap:DepreciationDepletionAndAmortization", "us-gaap:DepreciationAndAmortization", "us-gaap:DepreciationAmortizationAndAccretionNet"],
           "dep": ["us-gaap:Depreciation", "us-gaap:OtherDepreciationAndAmortization", "us-gaap:DepreciationNonproduction"],
           "amort": ["us-gaap:AmortizationOfIntangibleAssets"],
           "sbc": ["us-gaap:ShareBasedCompensation", "us-gaap:AllocatedShareBasedCompensationExpense"],
           "eps": ["us-gaap:EarningsPerShareDiluted"], "shares": ["dei:EntityCommonStockSharesOutstanding"],
           "diluted": ["us-gaap:WeightedAverageNumberOfDilutedSharesOutstanding"],
           "debt": ["us-gaap:LongTermDebt", "us-gaap:LongTermDebtNoncurrent", "us-gaap:DebtInstrumentCarryingAmount"],
           "debt_st": ["us-gaap:ShortTermBorrowings", "us-gaap:CommercialPaper"], "leases": [],
           "cash": ["us-gaap:CashAndCashEquivalentsAtCarryingValue"],
           "inv": ["us-gaap:DebtSecuritiesCurrent", "us-gaap:MarketableSecuritiesCurrent", "us-gaap:ShortTermInvestments", "us-gaap:AvailableForSaleSecuritiesDebtSecuritiesCurrent"],
           "cfo": ["us-gaap:NetCashProvidedByUsedInOperatingActivities"],
           "capex": ["us-gaap:PaymentsToAcquirePropertyPlantAndEquipment", "us-gaap:PaymentsToAcquireProductiveAssets"],
           "src": "SEC XBRL"},
    "ifrs": {"rev": ["ifrs-full:Revenue", "ifrs-full:RevenueFromContractsWithCustomers"], "ebit": ["ifrs-full:ProfitLossFromOperatingActivities"],
             "da": ["ifrs-full:DepreciationAndAmortisationExpense", "ifrs-full:AdjustmentsForDepreciationAndAmortisationExpense",
                    "ifrs-full:DepreciationAmortisationAndImpairmentLossReversalOfImpairmentLossRecognisedInProfitOrLoss",
                    "ifrs-full:AdjustmentsForDepreciationAndAmortisationExpenseAndImpairmentLossReversalOfImpairmentLossRecognisedInProfitOrLoss"],
             "dep": [], "amort": [], "sbc": ["ifrs-full:AdjustmentsForSharebasedPayments", "ifrs-full:ExpenseFromSharebasedPaymentTransactionsWithEmployees"],
             "eps": ["ifrs-full:DilutedEarningsLossPerShare"], "shares": ["ifrs-full:NumberOfSharesOutstanding"],
             "diluted": ["ifrs-full:AdjustedWeightedAverageShares", "ifrs-full:WeightedAverageShares"],
             "debt": ["ifrs-full:LongtermBorrowings", "ifrs-full:NoncurrentPortionOfNoncurrentBorrowings", "ifrs-full:NoncurrentBorrowings"],
             "debt_st": ["ifrs-full:CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings", "ifrs-full:ShorttermBorrowings",
                         "ifrs-full:CurrentPortionOfLongtermBorrowings", "ifrs-full:CurrentBorrowings"],
             "leases": ["ifrs-full:NoncurrentLeaseLiabilities", "ifrs-full:CurrentLeaseLiabilities"],
             "cash": ["ifrs-full:CashAndCashEquivalents"], "inv": ["ifrs-full:CurrentInvestments"],
             "cfo": ["ifrs-full:CashFlowsFromUsedInOperatingActivities"],
             "capex": ["ifrs-full:PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"], "src": "ESEF"},
}
FR = {"LongTermDebt": "dette financière", "LongTermDebtNoncurrent": "dette à long terme", "DebtInstrumentCarryingAmount": "dette financière",
      "ShortTermBorrowings": "emprunts à court terme", "CommercialPaper": "billets de trésorerie", "CashAndCashEquivalentsAtCarryingValue": "trésorerie",
      "DebtSecuritiesCurrent": "placements de trésorerie", "MarketableSecuritiesCurrent": "placements de trésorerie", "ShortTermInvestments": "placements à court terme",
      "AvailableForSaleSecuritiesDebtSecuritiesCurrent": "placements de trésorerie", "LongtermBorrowings": "dette financière à long terme",
      "NoncurrentPortionOfNoncurrentBorrowings": "dette financière à long terme", "NoncurrentBorrowings": "dette financière à long terme",
      "CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings": "dette financière à court terme", "ShorttermBorrowings": "emprunts à court terme",
      "CurrentPortionOfLongtermBorrowings": "part à moins d'un an de la dette à long terme", "CurrentBorrowings": "emprunts à court terme",
      "NoncurrentLeaseLiabilities": "dette locative à long terme (IFRS 16)", "CurrentLeaseLiabilities": "dette locative à court terme (IFRS 16)",
      "CashAndCashEquivalents": "trésorerie", "CurrentInvestments": "placements à court terme"}


def _fr(concept: str) -> str:
    return FR.get(concept.split(":")[-1], concept.split(":")[-1])


def _money(v: float, cur: str) -> str:
    sym = {"USD": "$", "EUR": "€", "GBP": "£"}.get(cur, cur)
    a = abs(v)
    if a >= 1e9:
        t = f"{v / 1e9:,.{0 if a >= 1e11 else 1}f} Md{sym}"
    else:
        t = f"{v / 1e6:,.0f} M{sym}"
    return t.replace(",", " ").replace(".", ",")


def valuation(company: str, at: str, search: bool = True) -> dict | None:
    """Cours du jour, capitalisation, VE, agrégats et multiples, avec toutes leurs composantes et des contrôles de cohérence.
    search=False : n'utilise que les cours déjà trouvés (lecture d'une page, sans nouvelle recherche)."""
    e = kb.resolve(company)
    std = "us" if e.get("cik") else "ifrs" if e.get("lei") else None
    if not std:
        return None
    try:
        if std == "us":
            kb.sec_facts(e["cik"], e["id"])
        else:
            kb.esef_facts(e["lei"], e["id"])
    except Exception:
        pass
    if search:
        q = close(company, at)
    else:
        q = (db.q("SELECT * FROM quotes WHERE entity=? AND day=? AND price IS NOT NULL", (e["id"], at[:10])) or [None])[0]
    if not q:
        return None
    G, eid, p, cur = GAAP[std], e["id"], q["price"], (q.get("currency") or ("USD" if std == "us" else "EUR"))
    out = {"name": e.get("name") or company, "ticker": e.get("ticker"), "std": std, "source": G["src"], "quote": q, "currency": cur,
           "composantes": [], "multiples": [], "controles": [], "ajustements": []}
    C, K = out["composantes"], out["controles"]
    C.append({"cle": "cours", "label": "Cours de clôture", "valeur": f"{p:,.2f} {cur}".replace(",", " ").replace(".", ","),
              "detail": f"séance du {q['session']}, source : {q['source']}"})
    sh = instant(eid, at, G["shares"])
    dil = ltm(eid, at, G["diluted"])
    if not sh and dil:
        sh = {"concept": dil["concept"], "value": dil["value"], "end": dil["end"], "moyenne": True}
    if not sh:
        K.append({"statut": "à vérifier", "texte": "Nombre d'actions introuvable dans les dépôts : capitalisation non calculée."})
        return out
    mcap = p * sh["value"]
    C.append({"cle": "actions", "label": "Actions retenues", "valeur": f"{sh['value'] / 1e6:,.0f} M".replace(",", " "),
              "detail": ("moyenne pondérée diluée de l'exercice (le nombre exact d'actions en circulation n'est pas déposé)" if sh.get("moyenne")
                         else f"actions en circulation au {sh['end']}")})
    C.append({"cle": "capitalisation", "label": "Capitalisation", "valeur": _money(mcap, cur), "detail": "cours × actions"})
    out["mcap"] = mcap
    if dil and not sh.get("moyenne") and abs(dil["value"] / sh["value"] - 1) > 0.10:
        K.append({"statut": "à vérifier", "texte": f"Actions en circulation ({sh['value'] / 1e6:,.0f} M) et moyenne diluée ({dil['value'] / 1e6:,.0f} M) "
                                                    "diffèrent de plus de 10 % : rachats, émission ou instruments dilutifs à examiner.".replace(",", " ")})
    # dette nette (même date de bilan que la trésorerie)
    cash = instant(eid, at, G["cash"])
    special = db.q("SELECT 1 FROM kb_values WHERE entity=? AND (concept LIKE '%SalesFinancing%' OR concept LIKE '%FinancialServicesSegment%') LIMIT 1", (eid,))
    if special:
        K.append({"statut": "limite", "texte": "Le groupe consolide une activité de financement (crédit aux clients) : sa dette n'est pas une dette "
                                               "d'entreprise ordinaire. La valeur d'entreprise et les multiples de VE ne sont pas calculés."})
    elif cash:
        parts, plus = [], 0.0
        debt = instant(eid, at, G["debt"], on=cash["end"])
        st = [instant(eid, at, [c], on=cash["end"]) for c in G["debt_st"]]
        st = [x for x in st if x]
        if st and st[0]["concept"].endswith("CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings"):
            st = st[:1]            # agrégat : ne pas additionner ses composantes
        leases = [x for x in (instant(eid, at, [c], on=cash["end"]) for c in G["leases"]) if x]
        inv = instant(eid, at, G["inv"], on=cash["end"])
        for x in [debt] + st + leases:
            if x:
                plus += x["value"]
                parts.append(f"{_fr(x['concept'])} {_money(x['value'], cur)}")
        minus = cash["value"] + (inv["value"] if inv else 0)
        net = plus - minus
        detail = (" + ".join(parts) or "aucune dette déclarée") + f" − trésorerie {_money(cash['value'], cur)}" + (f" − {_fr(inv['concept'])} {_money(inv['value'], cur)}" if inv else "")
        C.append({"cle": "dette_nette", "label": "Dette nette" if net >= 0 else "Trésorerie nette", "valeur": _money(abs(net), cur),
                  "detail": f"bilan du {cash['end']} : {detail}"})
        out["ev"] = mcap + net
        C.append({"cle": "ve", "label": "Valeur d'entreprise", "valeur": _money(out["ev"], cur), "detail": "capitalisation + dette nette"})
        if leases:
            out["ajustements"].append("La dette locative (IFRS 16) est comptée dans la dette nette, comme l'EBITDA IFRS exclut les loyers.")
        prev_cash = instant(eid, (date.fromisoformat(cash["end"]) - timedelta(days=1)).isoformat() + "T23:59:59Z", G["cash"])
        if prev_cash and abs(cash["value"] - prev_cash["value"]) > 0.25 * mcap:
            K.append({"statut": "à vérifier", "texte": "La trésorerie a varié de plus d'un quart de la capitalisation depuis le bilan précédent."})
    # agrégats
    rev, ebit, eps = ltm(eid, at, G["rev"]), ltm(eid, at, G["ebit"]), ltm(eid, at, G["eps"])
    if ebit and rev and ebit["end"] < rev["end"]:   # dernier rapport : résultat d'exploitation non déclaré sous le concept standard
        K.append({"statut": "limite", "texte": f"Le résultat d'exploitation du dernier exercice ({rev['end']}) n'est pas déclaré sous le concept standard "
                                               "(la société utilise sa propre définition, ex. résultat opérationnel courant) : pas d'EBITDA calculé."})
        ebit = None
    if eps and rev and eps["end"] < rev["end"]:
        eps = None
    ref_end = rev["end"] if rev else ebit["end"] if ebit else None
    stale = ref_end and (date.fromisoformat(at[:10]) - date.fromisoformat(ref_end)).days > 460
    if stale:
        K.append({"statut": "limite", "texte": f"Dernières comptes disponibles au {ref_end} : trop anciens pour un multiple sur le résultat ; seule la capitalisation est donnée."})
        return out
    horizon = "douze mois glissants" if ebit and not ebit.get("annuel") else "dernier exercice"
    if rev:
        out["revenue"] = rev["value"]
        C.append({"cle": "ca", "label": f"Chiffre d'affaires, {horizon}", "valeur": _money(rev["value"], cur), "detail": rev["detail"]})
    if ebit:
        da = ltm(eid, at, G["da"])
        da_v, da_txt = (da["value"], f"amortissements {_money(da['value'], cur)}") if da and da["end"] == ebit["end"] else (None, "")
        used = [da["concept"]] if da_v is not None else []   # concepts réellement additionnés : l'exercice précédent se refait avec les mêmes
        amort = ltm(eid, at, G["amort"]) if G["amort"] else None
        if da_v is None and G["dep"]:   # pas de total à jour : dépréciation + amortissement des incorporels, déclarés séparément (AMD, Broadcom)
            dep_c = ltm(eid, at, G["dep"])
            if dep_c and dep_c["end"] == ebit["end"]:
                da_v = dep_c["value"] + (amort["value"] if amort and amort["end"] == ebit["end"] else 0)
                used = [dep_c["concept"]] + ([amort["concept"]] if amort and amort["end"] == ebit["end"] else [])
                da_txt = f"dépréciation {_money(dep_c['value'], cur)}" + (f" + amortissement des incorporels acquis {_money(amort['value'], cur)}" if amort and amort["end"] == ebit["end"] else "")
                amort = None
        if da_v is not None and amort and amort["end"] == ebit["end"] and amort["value"] > 0:
            # l'amortissement des incorporels acquis est-il déjà dans le total ? On compare sur un même exercice : total ≈ dépréciation +
            # incorporels (Nvidia) → déjà inclus ; pas de dépréciation déclarée à part et total faible face aux incorporels (Cisco) → à ajouter
            fy_da = previous_fy(eid, at, G["da"], "9999")
            fy_dep = previous_fy(eid, at, G["dep"], "9999") if G["dep"] else None
            fy_am = previous_fy(eid, at, G["amort"], "9999")
            same = fy_da and fy_dep and fy_am and fy_da["end"] == fy_dep["end"] == fy_am["end"]
            already = (same and abs(fy_da["value"] - (fy_dep["value"] + fy_am["value"])) <= 0.15 * fy_da["value"]) or \
                      (same and fy_da["value"] > fy_dep["value"] * 1.05) or (not fy_dep and da_v >= 2 * amort["value"])
            if not already:
                da_v += amort["value"]
                used.append(amort["concept"])
                da_txt += f" + amortissement des incorporels acquis {_money(amort['value'], cur)}"
                K.append({"statut": "ok", "texte": "La société déclare séparément l'amortissement des incorporels acquis : il est ajouté aux amortissements pour l'EBITDA."})
        if da_v is not None:
            ebitda = ebit["value"] + da_v
            out["ebitda"] = ebitda
            C.append({"cle": "ebitda", "label": f"EBITDA publié, {horizon}", "valeur": _money(ebitda, cur),
                      "detail": f"résultat d'exploitation {_money(ebit['value'], cur)} + {da_txt} ({ebit['detail']})"})
            sbc = ltm(eid, at, G["sbc"])
            if sbc and sbc["end"] == ebit["end"] and sbc["value"] > 0.02 * ebitda:
                out["ebitda_adj"] = ebitda + sbc["value"]
                out["ajustements"].append(f"EBITDA hors rémunération en actions : {_money(out['ebitda_adj'], cur)} (+ {_money(sbc['value'], cur)} de charge non "
                                          "monétaire réintégrée, comme dans les présentations « ajustées » des sociétés ; elle reste un coût réel pour l'actionnaire).")
            prev = previous_fy(eid, at, G["ebit"], ebit["end"])
            parts_prev = [previous_fy(eid, at, [c], ebit["end"]) for c in used]
            same = prev and all(x and x["end"] == prev["end"] for x in parts_prev)
            prev_da = {"value": sum(x["value"] for x in parts_prev)} if same else None
            # le dernier exercice clos n'est comparable qu'à un EBITDA annuel : en douze mois glissants, l'écart mêle deux horizons
            if prev and prev_da and prev["value"] + prev_da["value"] > 0 and ebitda > 0 and (date.fromisoformat(ebit["end"]) - date.fromisoformat(prev["end"])).days <= 370:
                ch = (ebitda / (prev["value"] + prev_da["value"]) - 1) * 100
                out["ebitda_growth"] = ch / 100
                if abs(ch) > 50:
                    K.append({"statut": "à vérifier", "texte": f"EBITDA en variation de {ch:+.0f} % sur l'exercice précédent : le multiple dépend d'une base qui a fortement bougé."})
                else:
                    K.append({"statut": "ok", "texte": f"EBITDA cohérent avec l'exercice précédent ({ch:+.0f} %)."})
    # conversion en trésorerie : flux disponible (flux d'exploitation − investissements) ÷ EBITDA, sur la même période
    if out.get("ebitda"):
        cfo, capex = ltm(eid, at, G["cfo"]), ltm(eid, at, G["capex"])
        if cfo and capex and cfo["end"] == capex["end"] == ebit["end"]:
            out["fcf"] = cfo["value"] - capex["value"]
            out["conversion"] = out["fcf"] / out["ebitda"]
            C.append({"cle": "fcf", "label": f"Flux disponible, {horizon}", "valeur": _money(out["fcf"], cur),
                      "detail": f"flux d'exploitation {_money(cfo['value'], cur)} − investissements {_money(capex['value'], cur)}, soit "
                                f"{out['conversion'] * 100:.0f} % de l'EBITDA".replace(".", ",")})
    f1 = lambda v: f"{v:,.{2 if abs(v) < 1 else 1}f}".replace(",", " ").replace(".", ",")   # 0,24 x mais 24,1 x
    if out.get("ev") and out.get("ebitda") and out["ebitda"] > 0:
        out["ev_ebitda"] = out["ev"] / out["ebitda"]
        out["multiples"].append({"label": f"VE/EBITDA, {horizon}", "valeur": f"{f1(out['ev_ebitda'])} x", "formule": "valeur d'entreprise ÷ EBITDA publié"})
        if out.get("ebitda_adj"):
            out["multiples"].append({"label": "VE/EBITDA hors rémunération en actions", "valeur": f"{f1(out['ev'] / out['ebitda_adj'])} x",
                                     "formule": "valeur d'entreprise ÷ EBITDA ajusté"})
    if out.get("ev") and rev and rev["value"] > 0:
        out["ev_sales"] = out["ev"] / rev["value"]
        out["multiples"].append({"label": f"VE/chiffre d'affaires, {horizon}", "valeur": f"{f1(out['ev_sales'])} x", "formule": "valeur d'entreprise ÷ chiffre d'affaires"})
    if eps and eps["value"] > 0:
        out["pe"] = p / eps["value"]
        out["multiples"].append({"label": f"P/E, {horizon}", "valeur": f"{f1(out['pe'])} x",
                                 "formule": f"cours ÷ bénéfice par action dilué ({str(round(eps['value'], 2)).replace('.', ',')} {cur})"})
    elif eps:
        K.append({"statut": "limite", "texte": "Bénéfice par action négatif : le P/E n'a pas de sens."})
    # historique de la société : multiples aux cours déjà relevés (sans invalider un multiple inhabituel)
    if out.get("ev_ebitda"):
        older = db.q("SELECT day, price FROM quotes WHERE entity=? AND price IS NOT NULL AND day < ? ORDER BY day DESC", (eid, (date.fromisoformat(at[:10]) - timedelta(days=60)).isoformat()))
        for o in older[:1]:
            past = (o["price"] * sh["value"] + (out["ev"] - mcap)) / out["ebitda"]
            if abs(out["ev_ebitda"] / past - 1) > 0.3:
                K.append({"statut": "à vérifier", "texte": f"VE/EBITDA de {f1(out['ev_ebitda'])} x contre {f1(past)} x au cours du {o['day']} : écart de plus de 30 %, composantes revues ci-dessus."})
    return out


def multiples(company: str, at: str) -> dict | None:   # compatibilité
    return valuation(company, at)


def lines(company: str, at: str) -> list[str]:
    """Lignes « Données du Desk » : cours du jour et multiples, chacun avec ses composantes, ajustements et contrôles."""
    try:
        v = valuation(company, at)
    except Exception:
        return []
    if not v:
        return []
    nm = v["name"]
    L = [f"Valorisation de {nm} calculée par le Desk (cours de clôture trouvé par recherche web ; comptes {v['source']}) :"]
    q = v["quote"]
    L.append(f"  {nm}, cours de clôture du {q['session']} : {str(q['price']).replace('.', ',')} {v['currency']} (« {(q.get('citation') or '')[:160]} »)")
    for c in v["composantes"][1:]:
        lab = c["label"] if c["label"][:2].isupper() else c["label"][0].lower() + c["label"][1:]
        L.append(f"  {nm}, {lab} : {c['valeur']} ({c['detail']})")
    for m in v["multiples"]:
        L.append(f"  {nm}, {m['label']} au {q['session']} : {m['valeur']} ({m['formule']})")
    for a in v["ajustements"]:
        L.append(f"  Ajustement : {a}")
    for k in v["controles"]:
        L.append(f"  Contrôle ({k['statut']}) : {k['texte']}")
    return L
