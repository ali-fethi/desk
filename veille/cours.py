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
    for c in concepts:
        rows = kb.values(eid, at, concepts=[c], limit_periods=20)
        if rows:
            return c, rows
    return None, []


def _dur(r):
    return (date.fromisoformat(r["period_end"]) - date.fromisoformat(r["period_start"])).days if r["period_start"] else 0


def ltm(eid: str, at: str, concepts: list[str]) -> dict | None:
    """Agrégat de flux sur les douze derniers mois, à partir des dépôts disponibles à la date."""
    c, rows = _rows(eid, at, concepts)
    rows = [r for r in rows if r["period_start"]]
    if not rows:
        return None
    end = max(r["period_end"] for r in rows)
    ytd = max((r for r in rows if r["period_end"] == end), key=_dur)
    if 350 <= _dur(ytd) <= 380:
        return {"concept": c, "value": ytd["value"], "detail": f"exercice clos le {end}", "end": end}
    fy = max((r for r in rows if 350 <= _dur(r) <= 380 and r["period_end"] < end), key=lambda r: r["period_end"], default=None)
    if not fy:
        return None
    prev_end = (date.fromisoformat(end) - timedelta(days=364)).isoformat()
    prev = next((r for r in rows if abs((date.fromisoformat(r["period_end"]) - date.fromisoformat(prev_end)).days) <= 8
                 and abs(_dur(r) - _dur(ytd)) <= 8), None)
    if not prev:
        return None
    v = fy["value"] + ytd["value"] - prev["value"]
    return {"concept": c, "value": v, "end": end,
            "detail": f"exercice clos le {fy['period_end']} + cumul au {end} − cumul au {prev['period_end']}"}


def instant(eid: str, at: str, concepts: list[str], on: str | None = None) -> dict | None:
    for c in concepts:
        rows = [r for r in kb.values(eid, at, concepts=[c], limit_periods=4) if not r["period_start"]]
        if on:
            rows = [r for r in rows if r["period_end"] == on]
        if rows:
            r = max(rows, key=lambda r: r["period_end"])
            return {"concept": c, "value": r["value"], "end": r["period_end"]}
    return None


REV = ["us-gaap:Revenues", "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax", "us-gaap:SalesRevenueNet"]
EBIT = ["us-gaap:OperatingIncomeLoss"]
DA = ["us-gaap:DepreciationDepletionAndAmortization", "us-gaap:DepreciationAndAmortization", "us-gaap:DepreciationAmortizationAndAccretionNet"]
EPS = ["us-gaap:EarningsPerShareDiluted"]
SHARES = ["dei:EntityCommonStockSharesOutstanding"]
DEBT = ["us-gaap:LongTermDebt", "us-gaap:LongTermDebtNoncurrent", "us-gaap:DebtInstrumentCarryingAmount"]
DEBT_ST = ["us-gaap:ShortTermBorrowings", "us-gaap:CommercialPaper"]
CASH = ["us-gaap:CashAndCashEquivalentsAtCarryingValue"]
INV = ["us-gaap:DebtSecuritiesCurrent", "us-gaap:MarketableSecuritiesCurrent", "us-gaap:ShortTermInvestments", "us-gaap:AvailableForSaleSecuritiesDebtSecuritiesCurrent"]


def multiples(company: str, at: str) -> dict | None:
    """Cours du jour, capitalisation, valeur d'entreprise et multiples LTM, avec leurs entrées (sociétés SEC)."""
    e = kb.resolve(company)
    if not e.get("cik"):
        return None
    try:
        kb.sec_facts(e["cik"], e["id"])
    except Exception:
        return None
    q = close(company, at)
    if not q or q.get("currency") not in ("USD", ""):
        return {"quote": q} if q else None
    eid, p = e["id"], q["price"]
    sh = instant(eid, at, SHARES)
    out = {"quote": q, "name": e.get("name"), "ticker": e.get("ticker")}
    if not sh:
        return out
    mcap = p * sh["value"]
    out["shares"], out["mcap"] = sh, mcap
    cash = instant(eid, at, CASH)
    if cash:
        debt = instant(eid, at, DEBT, on=cash["end"]) or {"value": 0.0, "concept": "aucune dette déclarée"}
        st = instant(eid, at, DEBT_ST, on=cash["end"])
        inv = instant(eid, at, INV, on=cash["end"])
        net = debt["value"] + (st["value"] if st else 0) - cash["value"] - (inv["value"] if inv else 0)
        out["ev"] = mcap + net
        out["net_debt"] = {"value": net, "end": cash["end"], "detail": " + ".join(x for x in [debt["concept"], st and st["concept"]] if x)
                           + " − " + " − ".join(x for x in [cash["concept"], inv and inv["concept"]] if x)}
    rev, ebit, da, eps = ltm(eid, at, REV), ltm(eid, at, EBIT), ltm(eid, at, DA), ltm(eid, at, EPS)
    out.update(rev=rev, ebit=ebit, da=da, eps=eps)
    if ebit and da and ebit["end"] == da["end"]:
        out["ebitda"] = {"value": ebit["value"] + da["value"], "end": ebit["end"], "detail": f"résultat d'exploitation + amortissements, {ebit['detail']}"}
    if "ev" in out and out.get("ebitda") and out["ebitda"]["value"] > 0:
        out["ev_ebitda"] = out["ev"] / out["ebitda"]["value"]
    if "ev" in out and rev and rev["value"] > 0:
        out["ev_sales"] = out["ev"] / rev["value"]
    if eps and eps["value"] > 0:
        out["pe"] = p / eps["value"]
    return out


def _md(v):
    return f"{v / 1e9:,.1f} Md$".replace(",", " ").replace(".", ",")


FR = {"us-gaap:LongTermDebt": "dette financière", "us-gaap:LongTermDebtNoncurrent": "dette à long terme", "us-gaap:DebtInstrumentCarryingAmount": "dette financière",
      "us-gaap:ShortTermBorrowings": "emprunts à court terme", "us-gaap:CommercialPaper": "billets de trésorerie",
      "us-gaap:CashAndCashEquivalentsAtCarryingValue": "trésorerie", "us-gaap:DebtSecuritiesCurrent": "placements de trésorerie",
      "us-gaap:MarketableSecuritiesCurrent": "placements de trésorerie", "us-gaap:ShortTermInvestments": "placements à court terme",
      "us-gaap:AvailableForSaleSecuritiesDebtSecuritiesCurrent": "placements de trésorerie", "aucune dette déclarée": "aucune dette déclarée"}


def _fr_concepts(s: str) -> str:
    for k, v in FR.items():
        s = s.replace(k, v)
    return s


def lines(company: str, at: str) -> list[str]:
    """Lignes « Données du Desk » : cours du jour et multiples, chacun avec sa formule et ses entrées."""
    try:
        m = multiples(company, at)
    except Exception:
        return []
    if not m or not m.get("quote"):
        return []
    q, nm = m["quote"], m.get("name") or company
    f = lambda v, d=2: f"{v:,.{d}f}".replace(",", " ").replace(".", ",")
    L = [f"Cours et multiples de {nm}, calculés par le Desk (cours de clôture trouvé par recherche web ; agrégats SEC XBRL) :",
         f"  {nm}, cours de clôture du {q['session']} : {f(q['price'])} {q['currency'] or 'USD'} (source : {q['source']} ; « {q['citation'][:160]} »)"]
    if m.get("mcap"):
        L.append(f"  {nm}, capitalisation au {q['session']} : {_md(m['mcap'])} (cours × {f(m['shares']['value'] / 1e9, 2)} Md d'actions en circulation au {m['shares']['end']})")
    if m.get("ev") is not None:
        nd = m["net_debt"]
        net = f"dette nette de {_md(nd['value'])}" if nd["value"] >= 0 else f"moins une trésorerie nette de {_md(-nd['value'])}"
        L.append(f"  {nm}, valeur d'entreprise au {q['session']} : {_md(m['ev'])} (capitalisation {'+ ' if nd['value'] >= 0 else ''}{net} au bilan du {nd['end']} : "
                 f"{_fr_concepts(nd['detail'])})")
    if m.get("rev"):
        L.append(f"  {nm}, chiffre d'affaires sur douze mois glissants : {_md(m['rev']['value'])} ({m['rev']['detail']})")
    if m.get("ebitda"):
        L.append(f"  {nm}, EBITDA sur douze mois glissants : {_md(m['ebitda']['value'])} ({m['ebitda']['detail']})")
    if m.get("ev_ebitda"):
        L.append(f"  {nm}, VE/EBITDA sur douze mois glissants au {q['session']} : {f(m['ev_ebitda'], 1)} x")
    if m.get("ev_sales"):
        L.append(f"  {nm}, VE/chiffre d'affaires sur douze mois glissants au {q['session']} : {f(m['ev_sales'], 1)} x")
    if m.get("pe"):
        L.append(f"  {nm}, P/E (cours ÷ BPA dilué sur douze mois glissants de {f(m['eps']['value'])} $) au {q['session']} : {f(m['pe'], 1)} x")
    return L
