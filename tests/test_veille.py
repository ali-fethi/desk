"""Veille : vérification des chiffres par citation exacte, catalogue fermé des mécanismes, plafond budgétaire appliqué avant l'appel."""
import sqlite3
from datetime import date, timedelta

import pytest

from veille import budget, catalog, db, llm
from veille.analyse import _unsourced_numbers, verify_figures

SRC = """McDonald's Corporation
USD 600,000,000 5.200% Medium-Term Notes Due 2031
Issue Price: 99.844% of the principal amount
Yield to Maturity: 5.236%
Spread to Benchmark Treasury: T + 55 basis points"""


def fig(label, raw, value, unit, quote):
    return {"label": label, "raw": raw, "value": value, "unit": unit, "period": "", "quote": quote}


def test_figure_verified_only_with_exact_quote_and_matching_number():
    figs = verify_figures([
        fig("coupon", "5.200", 5.2, "%", "USD 600,000,000 5.200% Medium-Term Notes Due 2031"),
        fig("rendement", "5.236", 5.236, "%", "Yield to Maturity: 5.236%"),
        fig("montant", "600,000,000", 600_000_000, "$", "USD 600,000,000 5.200% Medium-Term Notes"),
        fig("citation inventée", "5.5", 5.5, "%", "Yield to Maturity: 5.5%"),          # absente de la source
        fig("valeur trahie", "5.236", 5.3, "%", "Yield to Maturity: 5.236%"),          # nombre ≠ valeur
        fig("trop court", "55", 55, "pb", "T + 55"),                                  # citation trop courte
    ], SRC)
    assert [f["verified"] for f in figs] == [True, True, True, False, False, False]


def test_quote_matching_tolerates_typography_and_spaces():
    figs = verify_figures([fig("prix", "99.844", 99.844, "%", "Issue  Price:   99.844% of the principal amount")], SRC.replace("'", "’"))
    assert figs[0]["verified"]


def test_card_numbers_must_come_from_verified_figures():
    figs = [{"value": 5.2, "verified": True}, {"value": 600, "verified": True}]
    card = {"headline": "McDonald's emprunte 600 M$ à 5,2 % (8-K, Exhibit 99.1)", "dek": "Échéance 2031.", "points": [{"text": "Un spread de 55 pb."}], "caveat": ""}
    assert _unsourced_numbers(card, figs) == ["55"]   # 8-K, 99.1 et l'année sont ignorés ; 55 n'est pas sourcé


def test_catalog_rejects_unverified_or_mismatched_parameters():
    figs = [{"label": "coupon", "value": 5.2, "unit": "%", "verified": True}, {"label": "rendement", "value": 5.236, "unit": "%", "verified": True},
            {"label": "montant", "value": 600, "unit": "M$", "verified": True}, {"label": "faux", "value": 1, "unit": "%", "verified": False}]
    future = (date.today() + timedelta(days=2000)).isoformat()
    ok, _ = catalog.validate({"type": "bond_sensitivity", "coupon_fig": 0, "yield_fig": 1, "maturity": future, "why": "x"}, figs)
    assert ok and ok["params"]["maturity"] == future
    assert catalog.validate({"type": "bond_sensitivity", "coupon_fig": 0, "yield_fig": 3, "maturity": future}, figs)[0] is None   # non vérifié
    assert catalog.validate({"type": "bond_sensitivity", "coupon_fig": 2, "yield_fig": 1, "maturity": future}, figs)[0] is None   # mauvaise unité
    assert catalog.validate({"type": "bond_sensitivity", "coupon_fig": 0, "yield_fig": 1, "maturity": "2020-01-01"}, figs)[0] is None
    assert catalog.validate({"type": "comparison", "items": [{"label": "a", "fig": 0}, {"label": "b", "fig": 2}]}, figs)[0] is None  # unités ≠
    assert catalog.validate({"type": "series_chart", "series": ["NOPE", "DGS10"]}, figs)[0]["params"]["series"] == ["DGS10"]
    assert catalog.validate({"type": "rm -rf"}, figs)[0] is None


class FakeClient:
    """Compte de tokens connu ; tout appel réel au modèle ferait échouer le test."""
    class messages:
        @staticmethod
        def count_tokens(**kw):
            return type("C", (), {"input_tokens": 50_000})()

        @staticmethod
        def create(**kw):
            raise AssertionError("l'appel aurait dû être refusé avant d'atteindre l'API")


@pytest.fixture()
def memdb(monkeypatch):
    c = sqlite3.connect(":memory:", check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.executescript(db.SCHEMA)
    monkeypatch.setattr(db, "_conn", c)
    monkeypatch.setattr(llm, "_client", FakeClient())
    return c


def test_budget_cap_refuses_call_before_spending(memdb, monkeypatch):
    monkeypatch.setattr(budget, "VEILLE_CAP_USD", 30.0)
    # 29,90 $ déjà dépensés ce mois : un appel Sonnet de 50 k tokens + 12 k en sortie (≈ 0,22 $ max) dépasserait 30 $
    db.upsert("llm_calls", {"id": "c1", "at": "2000-01-01T00:00:00Z", "month": llm.month(), "model": "claude-sonnet-5-5", "purpose": "veille-analyse",
                            "status": "done", "cost_usd": 29.90, "reserved_usd": 0})
    with pytest.raises(llm.BudgetExceeded):
        llm.call("claude-sonnet-5-5", "système", "contenu", max_tokens=12000, purpose="veille-analyse")
    assert db.q("SELECT COUNT(*) n FROM llm_calls")[0]["n"] == 1   # rien n'a été réservé ni appelé


def _spend(purpose, usd, at=None):
    db.upsert("llm_calls", {"id": db.new_id("c"), "at": at or db.now(), "month": llm.month(), "model": "claude-opus-5-5", "purpose": purpose,
                            "status": "done", "cost_usd": usd, "reserved_usd": 0})


def test_month_cap_covers_everything(memdb):
    # 99,95 $ engagés hier, tous postes confondus : la réservation d'un appel du professeur est refusée
    _spend("professeur", 60, "2000-01-01T00:00:00Z"); _spend("enquete", 39.95, "2000-01-01T00:00:00Z")
    with pytest.raises(budget.BudgetExceeded, match="mois"):
        llm.reserve("claude-opus-5-5", 2000, 4000, "professeur", "x")


def test_day_cap_is_a_fraction_of_what_remained_this_morning(memdb):
    _spend("enquete", 60, "2000-01-01T00:00:00Z")          # reste 40 $ ce matin → plafond du jour 3,30 $ (rythme indicatif, 6 % donnant 2,40 $)
    s = budget.status()
    assert abs(s["day_cap_usd"] - budget.DAILY_PACE_USD) < 1e-9
    _spend("enquete", 3.2)                                   # déjà 3,20 $ aujourd'hui
    with pytest.raises(budget.BudgetExceeded, match="jour"):
        llm.reserve("claude-opus-5-5", 20_000, 8000, "enquete", "x")   # ≈ 0,24 $ de plus
    cid = llm.reserve("claude-haiku-5-5", 100, 100, "enquete", "x")    # minuscule : passe
    assert llm.settle(cid, "claude-haiku-5-5", {"input_tokens": 100, "output_tokens": 100}) > 0


def test_data_fetches_are_measured_apart(memdb):
    budget.log_fetch("https://data.sec.gov/x", "data.sec.gov", 1234, False)
    budget.log_fetch("https://data.sec.gov/x", "data.sec.gov", 1234, True)
    d = budget.status()["data"]
    assert d["requests"] == 2 and d["cache_hits"] == 1 and d["cost_usd"] == 0


def test_professor_spend_does_not_count_against_veille_cap(memdb):
    llm.record("claude-opus-5-5", {"input_tokens": 1_000_000, "output_tokens": 0}, "professeur", "ev_x")
    assert llm.spent()["total"] == 0
    assert abs(llm.spent(("professeur",))["done"] - 4.0) < 1e-9


def test_cost_uses_cache_prices():
    u = {"input_tokens": 1000, "output_tokens": 1000, "cache_read_input_tokens": 10_000, "cache_creation_input_tokens": 2000}
    # Sonnet 5.5 : 2 $ entrée, 10 $ sortie, 0,20 $ lecture de cache, 2,50 $ écriture
    assert abs(llm.cost("claude-sonnet-5-5", u) - (1000 * 2 + 1000 * 10 + 10_000 * 0.2 + 2000 * 2.5) / 1e6) < 1e-12


def test_value_may_be_expressed_in_unit_scale():
    src = "Aggregate Gross Proceeds to the Issuer: | $3,995,715,000"
    f = verify_figures([fig("total", "3,995,715,000", 3995.715, "M$", "Aggregate Gross Proceeds to the Issuer: | $3,995,715,000")], src)
    assert f[0]["verified"]
    card = {"headline": "Qualcomm lève près de 4 Md$", "dek": "", "points": [], "caveat": ""}
    assert _unsourced_numbers(card, f) == []      # 4 Md$ ≈ 3 995,7 M$ (arrondi admis à 5 %)


def test_calculated_figures_are_traced_and_need_verified_inputs():
    from veille.analyse import compute
    figs = [{"label": "2028", "value": 750, "unit": "M$", "quote": "q", "verified": True},
            {"label": "2031", "value": 1000, "unit": "M$", "quote": "q", "verified": True},
            {"label": "coupon", "value": 5.8, "unit": "%", "quote": "q", "verified": True},
            {"label": "faux", "value": 9, "unit": "M$", "quote": "q", "verified": False}]
    out, refused = compute([{"label": "total", "op": "somme", "inputs": [0, 1]}, {"label": "coupon annuel", "op": "applique_pct", "inputs": [2, 1]},
                            {"label": "x", "op": "somme", "inputs": [0, 3]}, {"label": "y", "op": "ratio", "inputs": [0, 2]}], figs)
    assert [(c["label"], c["value"], c["unit"]) for c in out] == [("total", 1750, "M$"), ("coupon annuel", 58, "M$")]
    assert out[0]["calc"]["formula"] == "750 M$ + 1000 M$" and len(out[0]["calc"]["inputs"]) == 2
    assert len(refused) == 2


def test_calc_chaining_and_label_consistency():
    from veille.analyse import compute
    figs = [{"label": "tranche 2031", "value": 1750, "unit": "M€", "quote": "q", "verified": True},
            {"label": "tranche 2065", "value": 1500, "unit": "M€", "quote": "q", "verified": True}]
    out, refused = compute([{"label": "Total", "op": "somme", "inputs": [0, 1]},
                            {"label": "Part de la 2065 dans le total", "op": "part_pct", "inputs": [1, 2]},     # 2 = le total calculé
                            {"label": "Part de la 2065 dans le total", "op": "part_pct", "inputs": [1, 0]}], figs)  # dénominateur faux
    assert [round(c["value"], 2) for c in out] == [3250, 46.15]
    assert len(refused) == 1 and "total" in refused[0]


def test_web_search_fees_are_counted_and_web_is_a_separate_budget_line(memdb):
    u = {"input_tokens": 10_000, "output_tokens": 100, "server_tool_use": {"web_search_requests": 2}}
    assert abs(llm.cost("claude-haiku-5-5", u) - ((10_000 * 0.10 + 100 * 0.50) / 1e6 + 0.02)) < 1e-12
    cid = llm.reserve("claude-haiku-5-5", 1000, 100, "web-recherche", "q")
    llm.settle(cid, "claude-haiku-5-5", u)
    s = budget.status()
    assert s["by_category"]["web"] > 0.02 and s["web"]["calls"] == 1


def test_day_cap_is_six_percent_of_what_remained(memdb):
    _spend("enquete", 10, "2000-01-01T00:00:00Z")   # reste 90 $ → 6 % = 5,40 $
    assert abs(budget.status()["day_cap_usd"] - 5.4) < 1e-9


def test_spending_triggered_by_ali_is_exempt_from_the_daily_cap_but_not_the_month(memdb):
    _spend("enquete", 10, "2000-01-01T00:00:00Z")      # plafond du jour : 5,40 $
    _spend("veille-analyse", 5.39)                     # dépenses automatiques du jour presque au plafond
    with pytest.raises(budget.BudgetExceeded, match="jour"):
        llm.reserve("claude-opus-5-5", 20_000, 8000, "enquete", "auto")
    with budget.by_ali():
        cid = llm.reserve("claude-opus-5-5", 20_000, 8000, "enquete", "ali")   # passe : demandé par Ali
    assert db.q("SELECT origin FROM llm_calls WHERE id=?", (cid,))[0]["origin"] == "ali"
    _spend("professeur", 84.5)
    with budget.by_ali(), pytest.raises(budget.BudgetExceeded, match="mois"):
        llm.reserve("claude-opus-5-5", 20_000, 8000, "professeur", "x")


def test_french_decimal_commas_are_read():
    from veille.analyse import _num
    assert _num("69,3") == 69.3 and _num("81,16") == 81.16 and _num("1,250") == 1250 and _num("1.250,5") == 1250.5 and _num("4.73") == 4.73


def test_numbers_with_words_and_accounting_parentheses():
    from veille.analyse import _num
    assert _num("13,086,672,593 shares") == 13086672593 and _num("$ (104,039)") == -104039 and _num("(1,260)") == -1260 and _num("$70.00") == 70
