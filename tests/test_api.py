"""API : routes, mémoire, dossiers figés et « ce qui a changé », compris sur preuve, export Excel."""
import hashlib
import io
import os
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from server.app import app

c = TestClient(app)


def test_fact_point_in_time():
    assert c.get("/api/fact/e_afs_loss", params={"as_of": "A"}).status_code == 404
    assert c.get("/api/fact/e_afs_loss", params={"as_of": "A2"}).json()["value"] == 1.8
    assert c.get("/api/entity/btfp", params={"as_of": "A"}).status_code == 404
    assert c.get("/api/doc/joint-2023-03-12", params={"as_of": "A2"}).status_code == 404


def test_feed_has_enigma_without_answer():
    evs = c.get("/api/feed", params={"as_of": "A"}).json()["events"]
    en = [e for e in evs if e["enigma"]]
    assert len(en) == 1 and "{{f:c_htm_unrealized_loss}}" in en[0]["body"]
    assert "AOCI" not in en[0]["body"] and "opt" not in en[0]["body"].lower()


def test_dossier_frozen_and_diff():
    ws = c.get("/api/workspace").json()
    c.put("/api/workspace", json={**ws, "overrides": {}})
    model = {"cells": [{"addr": "B13", "row": 13, "label": "UST 2 ans", "kind": "series", "series": "DGS2", "value": 4.78, "nature": "original"},
                       {"addr": "B5", "row": 5, "label": "HTM coût amorti", "kind": "fact", "fact": "x_htm_amortized_cost", "value": 91327, "nature": "original"},
                       {"addr": "B14", "row": 14, "label": "Perte vente AFS", "kind": "fact", "fact": "e_afs_loss", "value": None, "nature": "original", "unavailable": True}]}
    d = c.post("/api/dossiers", json={"title": "test", "snapshot": "A", "fact_ids": ["c_htm_unrealized_loss"], "model": model, "pages": [{"route": "/feed", "title": "Fil"}]}).json()
    p = Path(os.environ["DESK_MEMORY_DIR"]) / "dossiers" / f"{d['id']}.json"
    h0 = hashlib.sha256(p.read_bytes()).hexdigest()
    diff = c.get(f"/api/dossiers/{d['id']}/diff", params={"as_of": "B"}).json()
    ust = next(m for m in diff["model_inputs"] if m["addr"] == "B13")
    assert ust["before"] == 4.78 and ust["after"] == 4.14 and ust["after_date"] == "2023-03-16"
    afs = next(m for m in diff["model_inputs"] if m["addr"] == "B14")
    assert afs["before"] is None and afs["after"] == 1.8
    assert any(f["id"] == "e_afs_loss" for f in diff["new_facts"])
    assert any(s["revised"] for s in diff["series"] if s["series_id"] == "DPSACBW027SBOG")
    assert hashlib.sha256(p.read_bytes()).hexdigest() == h0, "le dossier d'origine doit rester intact"
    assert not os.access(p, os.W_OK)
    assert c.get(f"/api/dossiers/{d['id']}").json()["snapshot"] == "A"


def test_positions_and_understood_require_proof():
    assert c.post("/api/positions", json={"text": "x"}).status_code == 400
    assert c.post("/api/positions", json={"text": "Les pertes HTM comptent", "confidence": 60, "snapshot": "A"}).status_code == 200
    assert c.post("/api/understood", json={"concept": "duration", "snapshot": "A", "explanation": "court"}).status_code == 400
    long = "La duration modifiée mesure la sensibilité du prix au rendement ; au premier ordre ΔP/P ≈ −D × Δy pour un petit choc."
    r = c.post("/api/understood", json={"concept": "duration", "snapshot": "A", "explanation": long, "exercise_answer": "-3"})
    assert r.status_code == 422 and r.json()["accepted"] is False
    r = c.post("/api/understood", json={"concept": "duration", "snapshot": "A", "explanation": long, "exercise_answer": "-6,2"})
    assert r.status_code == 200 and r.json()["accepted"] is True


def test_export_excel_formulas_and_sources():
    ws = c.get("/api/workspace").json()
    c.put("/api/workspace", json={**ws, "overrides": {"B17": {"value": 150, "at": "2026-11-11T00:00:00"}}})
    r = c.get("/api/model/export", params={"as_of": "A"})
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Modèle", "Sources", "Légende"]
    m = wb["Modèle"]
    assert m["B23"].value == "=B5-B6" and m["B17"].value == 150 and m["B5"].value == 91327
    assert m["B14"].value is None  # pas encore publié à la date A
    src = wb["Sources"]
    ids = [src.cell(r, 6).value for r in range(2, src.max_row + 1)]
    assert "k_htm_fv" in ids and "e_afs_loss" not in ids
    c.put("/api/workspace", json={**ws, "overrides": {}})


def test_layout_pref_persisted():
    ws = c.get("/api/workspace").json()
    c.put("/api/workspace", json={**ws, "prefs": {**ws.get("prefs", {}), "layout": "triptych"}})
    assert c.get("/api/workspace").json()["prefs"]["layout"] == "triptych"
