"""Lecture de banquier d'affaires : agrégats sur douze mois, mécanismes transaction et résultats, sélection pondérée par l'angle,
et ce qu'une page connaissait (page vivante)."""
import json
import sqlite3

import pytest

from veille import catalog, cours, db, histoires, kb, suite


@pytest.fixture()
def mem(monkeypatch):
    c = sqlite3.connect(":memory:", check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.executescript(db.SCHEMA)
    c.executescript(kb.SCHEMA)
    c.executescript(histoires.SCHEMA)
    for col in ("statut", "story", "domain", "zone", "links", "quality", "angle", "page", "precedents"):
        c.execute(f"ALTER TABLE events ADD COLUMN {col} TEXT")
    monkeypatch.setattr(db, "_conn", c)
    return c


def test_ltm_from_annual_and_year_to_date(mem):
    rows = [("2025-01-27", "2026-01-25", 130.0), ("2026-01-26", "2026-07-26", 117.0), ("2025-01-27", "2025-07-27", 55.0)]
    for i, (a, b, v) in enumerate(rows):
        mem.execute("INSERT INTO kb_values (id, entity, concept, label, value, unit, period_start, period_end, available_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (f"v{i}", "acme", "us-gaap:OperatingIncomeLoss", "ebit", v, "USD", a, b, "2026-08-01T00:00:00Z"))
    r = cours.ltm("acme", "2026-11-01T00:00:00Z", ["us-gaap:OperatingIncomeLoss"])
    assert r["value"] == 130.0 + 117.0 - 55.0 and r["end"] == "2026-07-26"
    assert cours.ltm("acme", "2026-02-01T00:00:00Z", ["us-gaap:OperatingIncomeLoss"]) is None   # rien de disponible avant le dépôt


def test_transaction_and_results_mechanisms_validate():
    f = lambda v, u: {"value": v, "unit": u, "verified": True, "label": "x"}
    figs = [f(10, "Md$"), f(1.2, "Md$"), f(300, "M$"), f(5, "Md€")]
    ok, why = catalog.validate({"type": "transaction", "prix_fig": 0, "agregat_fig": 1, "synergies_fig": 2, "why": ""}, figs)
    assert ok and ok["params"]["base"] == "ve"
    assert catalog.validate({"type": "transaction", "prix_fig": 0, "agregat_fig": 3, "why": ""}, figs)[0] is None   # devises différentes
    figs = [f(50, "Md$"), f(40, "Md$"), f(20, "Md$"), f(14, "Md$")]
    assert catalog.validate({"type": "resultats", "ca_fig": 0, "ca_prec_fig": 1, "res_fig": 2, "res_prec_fig": 3, "why": ""}, figs)[0]


def test_selection_prefers_company_stories(monkeypatch):
    from veille import editorial
    pool = [{"histoire": "Fed : les taux", "score": 7.6, "domaine": "macro", "category": "banques centrales et taux"},
            {"histoire": "Acme rachète Beta", "score": 7.2, "domaine": "m&a", "category": "fusions et acquisitions"},
            {"histoire": "BCE : discours", "score": 7.5, "domaine": "macro2", "category": "banques centrales et taux"},
            {"histoire": "Courbe des taux", "score": 7.4, "domaine": "macro3", "category": "marchés"}]
    monkeypatch.setattr(editorial, "stories", lambda: pool)
    monkeypatch.setattr(editorial, "_covered", lambda g: False)
    monkeypatch.setattr(editorial, "merge", lambda p: p)
    monkeypatch.setattr(editorial.db, "q", lambda *a, **k: [])
    chosen = [g["histoire"] for g in editorial.select(4)]
    assert chosen[0] == "Acme rachète Beta" and len(chosen) == 4      # le sujet d'entreprise d'abord ; la macro importante passe, sans quota


def test_page_knows_what_it_read(mem):
    text = ("Données du Desk\nTreasury 2 ans (DGS2, FRED, en %) :\n  Treasury 2 ans au 2026-11-10 (la dernière valeur disponible) : 4.73 %\n"
            "  Treasury 2 ans au 2026-11-03 (une semaine avant) : 4.61 %\n")
    mem.execute("INSERT INTO sources (id, text) VALUES ('s1', ?)", (text,))
    mem.execute("INSERT INTO events (id, sources) VALUES ('e1', ?)", (json.dumps([{"id": "s1", "role": "donnees"}]),))
    assert suite._known("e1") == {"DGS2": ("2026-11-10", 4.73)}


def _fact(c, ent, concept, a, b, v, avail="2026-09-05T00:00:00Z", i=[0]):
    i[0] += 1
    c.execute("INSERT INTO kb_values (id, entity, concept, label, value, unit, period_start, period_end, available_at) VALUES (?,?,?,?,?,?,?,?,?)",
              (f"f{i[0]}", ent, concept, concept, v, "USD", a, b, avail))


def test_latest_concept_wins_over_stale_one(mem):
    _fact(mem, "acme", "us-gaap:Revenues", "2017-07-30", "2018-07-28", 49.0, "2018-09-06T00:00:00Z")
    _fact(mem, "acme", "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax", "2025-07-27", "2026-07-25", 63.0)
    r = cours.ltm("acme", "2026-11-12T00:00:00Z", cours.GAAP["us"]["rev"])
    assert r["value"] == 63.0 and r["end"] == "2026-07-25"


def test_acquired_intangibles_counted_once(mem, monkeypatch):
    # Cisco : la dépréciation seule sous DepreciationDepletionAndAmortization, les incorporels à part → ajoutés
    for ent, da, dep, am in (("cisco", 0.7, None, 0.916), ("nvidia", 2.843, 2.4, 0.44)):
        _fact(mem, ent, "us-gaap:OperatingIncomeLoss", "2025-07-27", "2026-07-25", 15.0)
        _fact(mem, ent, "us-gaap:DepreciationDepletionAndAmortization", "2025-07-27", "2026-07-25", da)
        _fact(mem, ent, "us-gaap:AmortizationOfIntangibleAssets", "2025-07-27", "2026-07-25", am)
        if dep:
            _fact(mem, ent, "us-gaap:Depreciation", "2025-07-27", "2026-07-25", dep)
        _fact(mem, ent, "dei:EntityCommonStockSharesOutstanding", None, "2026-08-27", 10.0)
    monkeypatch.setattr(cours.kb, "resolve", lambda n: {"id": n, "name": n, "cik": "1"})
    monkeypatch.setattr(cours.kb, "sec_facts", lambda *a: None)
    mem.execute(cours.SCHEMA_SQL)
    for ent in ("cisco", "nvidia"):
        mem.execute("INSERT INTO quotes (id, entity, day, price, currency, session, source) VALUES (?,?,?,?,?,?,?)", (f"{ent}:d", ent, "2026-11-12", 1.0, "USD", "2026-11-12", "x"))
    assert round(cours.valuation("cisco", "2026-11-12T20:00:00Z", search=False)["ebitda"], 3) == round(15.0 + 0.7 + 0.916, 3)
    assert round(cours.valuation("nvidia", "2026-11-12T20:00:00Z", search=False)["ebitda"], 3) == round(15.0 + 2.843, 3)


def test_valuation_mechanisms_validate():
    ok = catalog.validate({"type": "scenarios", "why": "", "scenarios": [
        {"nom": "Continuité", "ecart_croissance_pts": 0, "marge_pts": 0, "prime_pts": 0, "probabilite": 60},
        {"nom": "Transition", "ecart_croissance_pts": -3, "marge_pts": -3, "prime_pts": 0, "probabilite": 40}]}, [])[0]
    assert ok and ok["params"]["scenarios"][1]["dg"] == -3
    # sans scénario de continuité, l'écart pondéré n'aurait pas de référence : refusé
    assert catalog.validate({"type": "scenarios", "why": "", "scenarios": [
        {"nom": "A", "ecart_croissance_pts": -1, "marge_pts": 0, "prime_pts": 0, "probabilite": 50},
        {"nom": "B", "ecart_croissance_pts": -2, "marge_pts": 0, "prime_pts": 0, "probabilite": 50}]}, [])[0] is None
    assert catalog.validate({"type": "precedent_compare", "why": "", "precedent": "2008-01-07", "lignes": [{"critere": "x", "precedent": "a", "cas": "b", "pourquoi": "c"}]}, [])[0] is None


def test_abnormal_return_window(monkeypatch):
    from veille import reaction
    px = {("Acme", "2026-11-11"): 100.0, ("Acme", "2026-11-12"): 95.0, ("Acme", "2026-11-13"): 93.1,
          ("Idx", "2026-11-11"): 1000.0, ("Idx", "2026-11-12"): 996.0, ("Idx", "2026-11-13"): 992.0}
    monkeypatch.setattr(reaction.cours, "close", lambda n, at: {"session": at[:10], "price": px[(n, at[:10])], "source": "s"})
    r = reaction.window("Acme", "2026-11-11", "2026-11-13", ("Idx", "indice"), shares=1e9)
    assert round(r["cumul"]["societe"], 4) == -0.069 and round(r["bhar_marche"], 4) == round(0.931 / 0.992 - 1, 4)
    assert round(r["valeur_anormale_marche"] / 1e9, 2) == round(100 * r["bhar_marche"], 2)


def test_business_model_from_published_statement():
    from veille import redaction
    text = ("CONSOLIDATED STATEMENTS OF OPERATIONS\n(In millions, except per-share amounts)\nREVENUE:\nProduct | 14,667 | 11,077\nServices | 3,850 | 3,806\n"
            "Total revenue | 18,517 | 14,883\nCOST OF SALES:\nProduct | 5,610 | 3,934\nServices | 1,119 | 1,204\nTotal cost of sales | 6,729 | 5,138\n")
    out = {"figures": [], "blocs": [{"type": "concept", "titre": "x", "corps": [], "approfondir": []}]}
    redaction._add_business_model(out, {"category": "résultats et prévisions"}, [{"role": "primaire", "text": text, "publisher": "SEC EDGAR"}])
    b = out["blocs"][1]
    assert b["visuel"]["mechanism"]["type"] == "modele_economique"
    seg = b["visuel"]["mechanism"]["params"]["segments"]
    F = out["figures"]
    assert [s["nom"] for s in seg] == ["Produits", "Services"]
    assert F[seg[0]["ca_fig"]]["quote"] == "Product | 14,667 | 11,077" and F[seg[0]["marge_fig"]]["value"] == round((14667 - 5610) / 14667 * 100, 2)
    out2 = {"figures": [], "blocs": []}   # sans tableau ventilé : aucun bloc
    redaction._add_business_model(out2, {"category": "résultats et prévisions"}, [{"role": "primaire", "text": "(In millions)\nREVENUE:\nTotal revenue | 1 | 2\n"}])
    assert out2["blocs"] == []
