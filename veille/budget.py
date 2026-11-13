"""Budget du Desk : 100 $ par mois pour TOUT (veille, enquêtes, professeur), appliqué par le Desk lui-même.

Règles, vérifiées avant chaque appel de modèle (le coût maximal de l'appel est réservé d'abord) :
1. plafond mensuel strict : dépensé + réservé + cet appel ≤ MONTH_CAP_USD ;
2. plafond du jour : un jour ne dépense jamais plus de DAY_FRACTION (6 %) du budget qui restait au début du jour
   (au moins le rythme indicatif DAILY_PACE_USD, jamais plus que ce qui reste) ; une enquête importante peut
   dépasser le rythme indicatif, pas ce plafond ;
3. sous-plafond de la veille automatique (VEILLE_CAP_USD), pour qu'elle ne mange pas les enquêtes ni le professeur.

Postes mesurés séparément : appels de modèle (veille, enquête, professeur), recherche et lecture web (« web », frais de
recherche compris), et récupération des données
(table fetches : requêtes, octets, coût ; 0 $ tant que les sources sont publiques et gratuites).
Les jours et les mois sont comptés en UTC.
"""
from __future__ import annotations

import contextlib
import contextvars
import os
import time

from veille import db
from veille.config import VEILLE_CAP_USD

MONTH_CAP_USD = float(os.environ.get("DESK_MONTH_CAP_USD", "100"))
DAILY_PACE_USD = round(MONTH_CAP_USD / 30, 2)   # ≈ 3,30 $ : rythme indicatif
DAY_FRACTION = 0.06                              # part maximale du restant du mois dépensable en un jour

VEILLE_PURPOSES = ("veille-tri", "veille-analyse")


class BudgetExceeded(RuntimeError):
    pass


# Origine d'une dépense : « auto » (veille, enquêtes lancées par le Desk) ou « ali » (professeur, enquête demandée, article importé).
# Le plafond du jour ne s'applique qu'aux dépenses automatiques ; celles qu'Ali déclenche ne sont limitées que par le mois.
ORIGIN: contextvars.ContextVar[str] = contextvars.ContextVar("desk_origin", default="auto")


@contextlib.contextmanager
def by_ali():
    tok = ORIGIN.set("ali")
    try:
        yield
    finally:
        ORIGIN.reset(tok)


def category(purpose: str) -> str:
    if purpose in VEILLE_PURPOSES:
        return "veille"
    if purpose.startswith("enquete"):
        return "enquete"
    if purpose.startswith("professeur"):
        return "professeur"
    if purpose.startswith("web"):
        return "web"
    if purpose.startswith("import"):
        return "import"
    return "autre"


def month():
    return time.strftime("%Y-%m", time.gmtime())


def today():
    return time.strftime("%Y-%m-%d", time.gmtime())


def _sum(where: str, args=()) -> float:
    """Engagé (fait + réservé) sur les appels de modèle et les récupérations de données, pour une même période."""
    r = db.q("SELECT COALESCE(SUM(CASE WHEN status='done' THEN cost_usd WHEN status='reserved' THEN reserved_usd END),0) s "
             f"FROM llm_calls WHERE {where}", args)[0]["s"]
    f = 0.0 if "origin" in where else db.q(f"SELECT COALESCE(SUM(cost_usd),0) s FROM fetches WHERE {where}", args)[0]["s"]
    return r + f


def status() -> dict:
    m, d = month(), today()
    month_total = _sum("month=?", (m,))
    before_today = _sum("month=? AND substr(at,1,10) < ?", (m, d))
    today_total = _sum("month=? AND substr(at,1,10) = ?", (m, d))
    today_auto = _sum("month=? AND substr(at,1,10) = ? AND COALESCE(origin,'auto')='auto'", (m, d))
    by_origin = {r["o"]: round(r["s"], 4) for r in db.q(
        "SELECT COALESCE(origin,'auto') o, COALESCE(SUM(CASE WHEN status='done' THEN cost_usd WHEN status='reserved' THEN reserved_usd END),0) s "
        "FROM llm_calls WHERE month=? GROUP BY o", (m,))}
    start_remaining = max(0.0, MONTH_CAP_USD - before_today)
    day_cap = min(start_remaining, max(DAILY_PACE_USD, DAY_FRACTION * start_remaining))
    by_cat = {}
    for r in db.q("SELECT purpose, status, cost_usd, reserved_usd FROM llm_calls WHERE month=?", (m,)):
        c = category(r["purpose"])
        v = r["cost_usd"] if r["status"] == "done" else (r["reserved_usd"] if r["status"] == "reserved" else 0)
        by_cat[c] = by_cat.get(c, 0) + (v or 0)
    fx = db.q("SELECT COUNT(*) n, COALESCE(SUM(bytes),0) b, COALESCE(SUM(cost_usd),0) c, SUM(CASE WHEN cached THEN 1 ELSE 0 END) hits "
              "FROM fetches WHERE month=?", (m,))[0]
    veille = sum(v for k, v in by_cat.items() if k == "veille")
    web = db.q("SELECT COUNT(*) n, COALESCE(SUM(cost_usd),0) c FROM llm_calls WHERE month=? AND status='done' AND purpose LIKE 'web%'", (m,))[0]
    return {"month": m, "day": d, "month_cap_usd": MONTH_CAP_USD, "month_spent_usd": round(month_total, 4),
            "month_remaining_usd": round(MONTH_CAP_USD - month_total, 4), "daily_pace_usd": DAILY_PACE_USD,
            "day_cap_usd": round(day_cap, 4), "day_spent_usd": round(today_total, 4), "day_auto_spent_usd": round(today_auto, 4),
            "by_origin": by_origin, "veille_cap_usd": VEILLE_CAP_USD,
            "veille_spent_usd": round(veille, 4),
            "by_category": {k: round(v, 4) for k, v in sorted(by_cat.items())},
            "web": {"calls": web["n"], "cost_usd": round(web["c"], 4)},
            "data": {"requests": fx["n"], "bytes": fx["b"], "cost_usd": round(fx["c"], 4), "cache_hits": fx["hits"] or 0}}


def check(reserve: float, purpose: str):
    """Lève BudgetExceeded si cet appel (coût maximal réservé) ferait dépasser un plafond. À appeler sous verrou."""
    s = status()
    if s["month_spent_usd"] + reserve > MONTH_CAP_USD:
        raise BudgetExceeded(f"plafond du mois : {s['month_spent_usd']:.2f} $ engagés + {reserve:.2f} $ > {MONTH_CAP_USD:.0f} $")
    if ORIGIN.get() == "auto" and s["day_auto_spent_usd"] + reserve > s["day_cap_usd"]:
        raise BudgetExceeded(f"plafond du jour (dépenses automatiques) : {s['day_auto_spent_usd']:.2f} $ engagés aujourd'hui + {reserve:.2f} $ > "
                             f"{s['day_cap_usd']:.2f} $ ({int(DAY_FRACTION * 100)} % de ce qui restait ce matin)")
    if category(purpose) == "veille" and s["veille_spent_usd"] + reserve > VEILLE_CAP_USD:
        raise BudgetExceeded(f"plafond de veille : {s['veille_spent_usd']:.2f} $ engagés + {reserve:.2f} $ > {VEILLE_CAP_USD:.0f} $")


def log_fetch(url: str, host: str, nbytes: int, cached: bool, category_: str = "donnees", cost_usd: float = 0.0):
    """Récupération de données : mesurée à part (requêtes, octets, coût éventuel d'une source payante)."""
    try:
        db.upsert("fetches", {"id": db.new_id("fx"), "at": db.now(), "month": month(), "host": host, "url": url[:300],
                              "bytes": nbytes, "cached": 1 if cached else 0, "category": category_, "cost_usd": cost_usd})
    except Exception:
        pass
