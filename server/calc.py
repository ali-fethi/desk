"""Calculs exécutés côté serveur (Python), jamais « de tête » par le modèle d'IA.

Liste blanche de fonctions nommées, paramètres typés. Chaque résultat dit ce qu'il est :
identité financière (calcul certain) ou modèle nommé (approximation, avec ses hypothèses).
"""
from __future__ import annotations

import math


def _r(x, n=6):
    return round(x, n)


def price_change_duration(duration: float, shock_bp: float) -> dict:
    dy = shock_bp / 10000
    pct = -duration * dy
    return {"result_pct": _r(100 * pct), "kind": "modèle nommé : approximation de premier ordre (duration modifiée)",
            "formula": "ΔP/P ≈ −D × Δy", "inputs": {"duration": duration, "shock_bp": shock_bp}}


def price_change_duration_convexity(duration: float, convexity: float, shock_bp: float) -> dict:
    dy = shock_bp / 10000
    pct = -duration * dy + 0.5 * convexity * dy * dy
    return {"result_pct": _r(100 * pct), "kind": "modèle nommé : approximation de second ordre (duration + convexité)",
            "formula": "ΔP/P ≈ −D × Δy + ½ × C × Δy²", "inputs": {"duration": duration, "convexity": convexity, "shock_bp": shock_bp}}


def zero_coupon_convexity(modified_duration: float, yield_pct: float) -> dict:
    """Convexité d'un zéro-coupon (composition annuelle) ayant la même duration modifiée."""
    y = yield_pct / 100
    t = modified_duration * (1 + y)
    c = t * (t + 1) / (1 + y) ** 2
    return {"convexity": _r(c), "maturity_equivalent_years": _r(t),
            "kind": "modèle nommé : zéro-coupon équivalent (hypothèse — ignore la convexité négative des MBS)",
            "formula": "T = D_mod × (1+y) ; C = T(T+1)/(1+y)²", "inputs": {"modified_duration": modified_duration, "yield_pct": yield_pct}}


def zero_coupon_exact_repricing(maturity_years: float, yield_pct: float, shock_bp: float) -> dict:
    """Variation de prix exacte d'un zéro-coupon, pour juger l'erreur des approximations."""
    y = yield_pct / 100
    dy = shock_bp / 10000
    p0 = (1 + y) ** (-maturity_years)
    p1 = (1 + y + dy) ** (-maturity_years)
    dmod = maturity_years / (1 + y)
    conv = maturity_years * (maturity_years + 1) / (1 + y) ** 2
    approx_d = -dmod * dy
    approx_dc = approx_d + 0.5 * conv * dy * dy
    return {"exact_pct": _r(100 * (p1 / p0 - 1)), "approx_duration_pct": _r(100 * approx_d), "approx_duration_convexity_pct": _r(100 * approx_dc),
            "modified_duration": _r(dmod), "convexity": _r(conv),
            "kind": "identité financière (actualisation exacte d'un zéro-coupon) + comparaison aux approximations",
            "inputs": {"maturity_years": maturity_years, "yield_pct": yield_pct, "shock_bp": shock_bp}}


def portfolio_shock_loss(market_value: float, duration: float, shock_bp: float, convexity: float | None = None) -> dict:
    dy = shock_bp / 10000
    pct = -duration * dy + (0.5 * convexity * dy * dy if convexity is not None else 0)
    return {"loss_value": _r(market_value * pct, 3), "price_change_pct": _r(100 * pct),
            "kind": "modèle nommé : " + ("duration + convexité" if convexity is not None else "duration seule"),
            "formula": "Perte ≈ VM × (−D × Δy + ½ × C × Δy²)", "inputs": {"market_value": market_value, "duration": duration, "shock_bp": shock_bp, "convexity": convexity}}


def implied_parallel_shock(unrealized_loss: float, market_value: float, duration: float) -> dict:
    """Choc de taux parallèle qui expliquerait une perte latente donnée, au premier ordre (lecture inverse)."""
    book = market_value + unrealized_loss
    pct = -unrealized_loss / book
    dy_bp = -pct / duration * 10000
    return {"implied_shock_bp": _r(dy_bp, 2), "loss_pct_of_cost": _r(100 * pct),
            "kind": "modèle nommé : inversion de l'approximation de duration (ordre de grandeur, ignore convexité et échéancement)",
            "inputs": {"unrealized_loss": unrealized_loss, "market_value": market_value, "duration": duration}}


def ratio(numerator: float, denominator: float, as_percent: bool = True) -> dict:
    if denominator == 0:
        return {"error": "dénominateur nul"}
    v = numerator / denominator * (100 if as_percent else 1)
    return {"result": _r(v), "unit": "%" if as_percent else "x", "kind": "identité (calcul certain)", "inputs": {"numerator": numerator, "denominator": denominator}}


def difference(a: float, b: float) -> dict:
    return {"result": _r(a - b), "kind": "identité (calcul certain)", "inputs": {"a": a, "b": b}}


def change_bp(rate_from_pct: float, rate_to_pct: float) -> dict:
    return {"result_bp": _r((rate_to_pct - rate_from_pct) * 100, 4), "kind": "identité (calcul certain)",
            "inputs": {"rate_from_pct": rate_from_pct, "rate_to_pct": rate_to_pct}}


REGISTRY = {
    "price_change_duration": (price_change_duration, "Variation de prix en % par la duration seule. Args: duration (années), shock_bp."),
    "price_change_duration_convexity": (price_change_duration_convexity, "Variation de prix en % par duration + convexité. Args: duration, convexity, shock_bp."),
    "zero_coupon_convexity": (zero_coupon_convexity, "Convexité d'un zéro-coupon de même duration modifiée. Args: modified_duration, yield_pct."),
    "zero_coupon_exact_repricing": (zero_coupon_exact_repricing, "Repricing exact d'un zéro-coupon vs approximations. Args: maturity_years, yield_pct, shock_bp."),
    "portfolio_shock_loss": (portfolio_shock_loss, "Perte d'un portefeuille pour un choc parallèle. Args: market_value, duration, shock_bp, convexity (optionnel)."),
    "implied_parallel_shock": (implied_parallel_shock, "Choc parallèle implicite expliquant une perte latente. Args: unrealized_loss, market_value, duration."),
    "ratio": (ratio, "Ratio a/b (en % par défaut). Args: numerator, denominator, as_percent."),
    "difference": (difference, "Différence a − b. Args: a, b."),
    "change_bp": (change_bp, "Variation en points de base entre deux taux en %. Args: rate_from_pct, rate_to_pct."),
}


def run(name: str, args: dict) -> dict:
    if name not in REGISTRY:
        return {"error": f"calcul inconnu : {name}", "available": list(REGISTRY)}
    fn = REGISTRY[name][0]
    try:
        clean = {k: (float(v) if isinstance(v, (int, float, str)) and k != "as_percent" else v) for k, v in (args or {}).items() if v is not None}
        out = fn(**clean)
    except (TypeError, ValueError) as e:
        return {"error": f"arguments invalides : {e}"}
    if any(isinstance(v, float) and (math.isnan(v) or math.isinf(v)) for v in out.values()):
        return {"error": "résultat non fini"}
    out["calc"] = name
    out["engine"] = "Python côté serveur (server/calc.py)"
    return out


def _bond_price(ytm_pct: float, coupon_pct: float, years: float, freq: int = 2) -> float:
    """Prix (en % du nominal) d'une obligation à coupons fixes, date de règlement = date de départ des coupons."""
    y, c = ytm_pct / 100 / freq, coupon_pct / 100 / freq
    n = round(years * freq)
    return 100 * (c * (1 - (1 + y) ** -n) / y + (1 + y) ** -n) if y else 100 * (c * n + 1)


def bond_ytm(price_pct: float, coupon_pct: float, years: float, freq: float = 2) -> dict:
    """Rendement actuariel à partir du prix : on résout prix(rendement) = prix observé (dichotomie)."""
    lo, hi = -0.99, 50.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if _bond_price(mid, coupon_pct, years, int(freq)) > price_pct:
            lo = mid
        else:
            hi = mid
    ytm = (lo + hi) / 2
    return {"ytm_pct": _r(ytm, 4), "coupon_pct": coupon_pct, "gap_bp": _r((ytm - coupon_pct) * 100, 2),
            "kind": "identité financière (actualisation des flux), convention semestrielle, sans couru",
            "formula": "prix = Σ c/(1+y)^t + 100/(1+y)^n, résolu en y", "inputs": {"price_pct": price_pct, "coupon_pct": coupon_pct, "years": years, "freq": freq}}


def bond_price(ytm_pct: float, coupon_pct: float, years: float, freq: float = 2) -> dict:
    return {"price_pct": _r(_bond_price(ytm_pct, coupon_pct, years, int(freq)), 4), "kind": "identité financière (actualisation des flux)",
            "inputs": {"ytm_pct": ytm_pct, "coupon_pct": coupon_pct, "years": years, "freq": freq}}


def issue_discount(issue_price: float, reference_price: float) -> dict:
    return {"discount_pct": _r(100 * (1 - issue_price / reference_price), 4), "kind": "identité (calcul certain)",
            "inputs": {"issue_price": issue_price, "reference_price": reference_price}}


REGISTRY.update({
    "bond_ytm": (bond_ytm, "Rendement actuariel d'une obligation à partir de son prix. Args: price_pct, coupon_pct, years, freq (2)."),
    "bond_price": (bond_price, "Prix d'une obligation pour un rendement donné. Args: ytm_pct, coupon_pct, years, freq (2)."),
    "issue_discount": (issue_discount, "Décote d'émission en % d'un cours de référence. Args: issue_price, reference_price."),
})


def oracle_tranche(tranche: str, coupon_pct: float, ytm_pct: float = None, price_pct: float = None,
                   d_treasury_bp: float = 0, d_spread_bp: float = 0) -> dict:
    """Tranche Oracle (FWP) avec son échéancier contractuel : rendement depuis le prix, duration, convexité,
    effet d'un mouvement du Treasury puis du spread sur le prix théorique."""
    from server import bonds
    b = bonds.oracle_bond(str(int(tranche)), coupon_pct)
    if ytm_pct is None and price_pct is not None:
        ytm_pct = bonds.ytm(b, price_pct)
    a = bonds.analytics(b, ytm_pct)
    s = bonds.scenario(b, ytm_pct, d_treasury_bp, d_spread_bp)
    return {"tranche": str(int(tranche)), "ytm_pct": _r(ytm_pct, 4), "price_pct": _r(a["price_pct"], 4), "modified_duration": _r(a["modified_duration"], 3),
            "convexity": _r(a["convexity"], 2), "dv01_per_100": _r(a["dv01_per_100"], 5),
            "ytm_new_pct": _r(s["ytm_new_pct"], 4), "price_new_pct": _r(s["price_new_pct"], 4), "dprice_pct": _r(s["dprice_pct"], 4),
            "effect_treasury_pct": _r(s["effect_treasury_pct"], 4), "effect_spread_pct": _r(s["effect_spread_pct"], 4),
            "kind": "identité financière sur l'échéancier contractuel (FWP), 30/360, semestriel ; prix théorique, pas un prix de marché ; options de remboursement ignorées",
            "inputs": {"tranche": tranche, "coupon_pct": coupon_pct, "ytm_pct": ytm_pct, "d_treasury_bp": d_treasury_bp, "d_spread_bp": d_spread_bp}}


REGISTRY["oracle_tranche"] = (oracle_tranche, "Tranche obligataire Oracle avec son échéancier réel. Args: tranche (2029, 2031, 2033, 2037, 2046), coupon_pct, ytm_pct ou price_pct, d_treasury_bp, d_spread_bp.")
