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
    assert chosen[0] == "Acme rachète Beta" and len(chosen) == 3      # le sujet d'entreprise d'abord ; au plus deux sujets de contexte


def test_page_knows_what_it_read(mem):
    text = ("Données du Desk\nTreasury 2 ans (DGS2, FRED, en %) :\n  Treasury 2 ans au 2026-11-10 (la dernière valeur disponible) : 4.73 %\n"
            "  Treasury 2 ans au 2026-11-03 (une semaine avant) : 4.61 %\n")
    mem.execute("INSERT INTO sources (id, text) VALUES ('s1', ?)", (text,))
    mem.execute("INSERT INTO events (id, sources) VALUES ('e1', ?)", (json.dumps([{"id": "s1", "role": "donnees"}]),))
    assert suite._known("e1") == {"DGS2": ("2026-11-10", 4.73)}
