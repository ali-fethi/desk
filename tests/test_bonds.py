"""Calcul obligataire contractuel (Oracle, FWP du 2 novembre 2026)."""
import re
import sqlite3
from datetime import datetime

from server.bonds import ORACLE_TRANCHES, analytics, oracle_bond, price, scenario, ytm
from server.evidence import DB_PATH, Evidence

ev = Evidence()
F = {f["id"]: f["value"] for f in ev.facts("O2")}


def test_schedule_matches_fwp_text():
    db = sqlite3.connect(DB_PATH)
    for k, t in ORACLE_TRANCHES.items():
        mat = db.execute("SELECT text FROM doc_blocks WHERE source_id='orcl-fwp:primary' AND block_id=?", (t["maturity_block"],)).fetchone()[0]
        dates = db.execute("SELECT text FROM doc_blocks WHERE source_id='orcl-fwp:primary' AND block_id=?", (t["dates_block"],)).fetchone()[0]
        assert datetime.strptime(mat.split("|")[1].strip(), "%B %d, %Y").date() == t["maturity"], k
        first = re.search(r"commencing ([A-Z][a-z]+ \d+, \d{4})", dates).group(1)
        assert datetime.strptime(first, "%B %d, %Y").date() == t["first"], k


def test_yield_from_issue_price_reproduces_fwp():
    for k in ORACLE_TRANCHES:
        b = oracle_bond(k, F[f"o_b{k}_coupon"])
        assert abs(ytm(b, F[f"o_b{k}_price"]) - F[f"o_b{k}_ytm"]) < 0.0005, k   # < 0,05 pb


def test_price_from_fwp_yield_reproduces_issue_price():
    for k in ORACLE_TRANCHES:
        b = oracle_bond(k, F[f"o_b{k}_coupon"])
        assert abs(price(b, F[f"o_b{k}_ytm"]) - F[f"o_b{k}_price"]) < 0.005, k


def test_longer_tranche_is_more_sensitive_and_convex():
    a29 = analytics(oracle_bond("2029", F["o_b2029_coupon"]), F["o_b2029_ytm"])
    a46 = analytics(oracle_bond("2046", F["o_b2046_coupon"]), F["o_b2046_ytm"])
    assert a46["modified_duration"] > 3 * a29["modified_duration"]
    assert a46["convexity"] > 10 * a29["convexity"]


def test_scenario_decomposition_and_convexity():
    b = oracle_bond("2046", F["o_b2046_coupon"])
    s = scenario(b, F["o_b2046_ytm"], 40, 60)
    total = (1 + s["effect_treasury_pct"] / 100) * (1 + s["effect_spread_pct"] / 100) - 1
    assert abs(total * 100 - s["dprice_pct"]) < 1e-9
    assert s["approx_duration_pct"] < s["dprice_pct"]                  # la duration seule surestime la perte
    assert abs(s["approx_duration_convexity_pct"] - s["dprice_pct"]) < 0.05
    up, down = scenario(b, F["o_b2046_ytm"], 100, 0), scenario(b, F["o_b2046_ytm"], -100, 0)
    assert down["dprice_pct"] > -up["dprice_pct"]                       # convexité : on gagne plus qu'on ne perd
