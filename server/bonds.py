"""Calcul obligataire fondé sur les caractéristiques contractuelles (FWP) : échéancier réel, 30/360, coupons semestriels.

Convention : prix « propre » à la date de règlement, actualisation actuarielle semestrielle sur des fractions de période
30/360 (convention de marché américaine pour un rendement d'émission). Le règlement ayant lieu à la date d'émission,
il n'y a pas de coupon couru. Le même algorithme est porté à l'identique dans web/src/desk3/bond.ts.

Limite assumée : rendement à l'échéance contractuelle ; les options de remboursement (make-whole, par call) sont ignorées.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


def d30360(a: date, b: date) -> int:
    """Nombre de jours 30/360 (convention US « bond basis »)."""
    d1, d2 = min(a.day, 30), b.day
    if d1 == 30 and d2 == 31:
        d2 = 30
    return 360 * (b.year - a.year) + 30 * (b.month - a.month) + (d2 - d1)


def add_months(d: date, m: int) -> date:
    y, mo = divmod(d.month - 1 + m, 12)
    return date(d.year + y, mo + 1, d.day)


@dataclass
class Bond:
    coupon_pct: float
    maturity: date
    first_coupon: date
    issue: date            # date de départ des intérêts (= règlement ici)
    freq: int = 2

    def schedule(self):
        """Dates de paiement, du premier coupon à l'échéance."""
        out, d = [], self.maturity
        while d >= self.first_coupon:
            out.append(d)
            d = add_months(d, -12 // self.freq)
        return sorted(out)

    def flows(self):
        """(date, montant pour 100 de nominal). Premier coupon proratisé s'il est court (30/360)."""
        sch, c = self.schedule(), 100 * self.coupon_pct / 100 / self.freq
        res = []
        for i, d in enumerate(sch):
            amt = c * (d30360(self.issue, d) / (360 / self.freq)) if i == 0 else c
            if d == self.maturity:
                amt += 100
            res.append((d, amt))
        return res


def price(b: Bond, ytm_pct: float, settle: date | None = None) -> float:
    settle = settle or b.issue
    y = ytm_pct / 100 / b.freq
    per = 360 / b.freq
    return sum(cf / (1 + y) ** (d30360(settle, d) / per) for d, cf in b.flows())


def ytm(b: Bond, price_pct: float, settle: date | None = None) -> float:
    lo, hi = -50.0, 100.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if price(b, mid, settle) > price_pct:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def analytics(b: Bond, ytm_pct: float, settle: date | None = None) -> dict:
    """Duration de Macaulay et modifiée (années), convexité (années²), DV01 pour 100 de nominal."""
    settle = settle or b.issue
    y = ytm_pct / 100 / b.freq
    per = 360 / b.freq
    p, dmac, conv = 0.0, 0.0, 0.0
    for d, cf in b.flows():
        t = d30360(settle, d) / per                    # en périodes
        pv = cf / (1 + y) ** t
        p += pv
        dmac += t * pv
        conv += cf * t * (t + 1) / (1 + y) ** (t + 2)
    dmac_years = dmac / p / b.freq
    dmod = dmac_years / (1 + y)
    convexity = conv / p / b.freq ** 2
    return {"price_pct": p, "macaulay_years": dmac_years, "modified_duration": dmod, "convexity": convexity, "dv01_per_100": dmod * p * 1e-4}


def scenario(b: Bond, ytm0_pct: float, d_treasury_bp: float, d_spread_bp: float) -> dict:
    """Effet d'un mouvement du Treasury puis du spread sur le prix théorique (identité financière, pas une prévision)."""
    p0 = price(b, ytm0_pct)
    y1 = ytm0_pct + d_treasury_bp / 100
    y2 = y1 + d_spread_bp / 100
    p1, p2 = price(b, y1), price(b, y2)
    a = analytics(b, ytm0_pct)
    dy = (d_treasury_bp + d_spread_bp) / 1e4
    return {"ytm_new_pct": y2, "price0_pct": p0, "price_new_pct": p2, "dprice_pct": (p2 / p0 - 1) * 100,
            "effect_treasury_pct": (p1 / p0 - 1) * 100, "effect_spread_pct": (p2 / p1 - 1) * 100,
            "approx_duration_pct": -a["modified_duration"] * dy * 100,
            "approx_duration_convexity_pct": (-a["modified_duration"] * dy + 0.5 * a["convexity"] * dy * dy) * 100}


# Les cinq tranches Oracle du 2 novembre 2026 (FWP, acc. 0001193125-26-443918) — dates contractuelles
ORACLE_SETTLE = date(2026, 11, 4)
ORACLE_TRANCHES = {
    "2029": {"maturity": date(2029, 11, 4), "first": date(2027, 5, 4), "maturity_block": "b00017", "dates_block": "b00020"},
    "2031": {"maturity": date(2031, 11, 4), "first": date(2027, 5, 4), "maturity_block": "b00038", "dates_block": "b00041"},
    "2033": {"maturity": date(2033, 11, 4), "first": date(2027, 5, 4), "maturity_block": "b00059", "dates_block": "b00062"},
    "2037": {"maturity": date(2037, 2, 4), "first": date(2027, 2, 4), "maturity_block": "b00080", "dates_block": "b00083"},
    "2046": {"maturity": date(2046, 11, 4), "first": date(2027, 5, 4), "maturity_block": "b00101", "dates_block": "b00104"},
}


def oracle_bond(tranche: str, coupon_pct: float) -> Bond:
    t = ORACLE_TRANCHES[tranche]
    return Bond(coupon_pct=coupon_pct, maturity=t["maturity"], first_coupon=t["first"], issue=ORACLE_SETTLE)
