"""Modèle du workspace : portefeuille de titres de SVB, choc de taux, pertes latentes.

Le modèle est décrit en données (format ouvert, JSON) : une ligne par cellule de la colonne B.
- fact      : cellule sourcée, liée à un fait de la couche de preuves
- series    : cellule sourcée, dernière observation connue d'une série à la date de l'instantané
- hyp       : hypothèse (valeur ou formule posée par quelqu'un)
- formula   : donnée calculée (identité) ou simulation selon `nature`
Les formules sont en syntaxe Excel, interprétées telles quelles par HyperFormula (client) et Excel (export).
"""
from __future__ import annotations

ROWS = [
    {"row": 1, "label": "Modèle SVB — choc de taux sur le portefeuille de titres", "style": "title"},
    {"row": 2, "label": "Toutes les valeurs en M$ sauf mention contraire. Les couleurs indiquent la nature de chaque cellule.", "style": "note"},
    {"row": 4, "label": "Données sourcées", "style": "section"},
    {"row": 5, "label": "Titres HTM — coût amorti", "kind": "fact", "fact": "x_htm_amortized_cost", "unit": "M$"},
    {"row": 6, "label": "Titres HTM — juste valeur", "kind": "fact", "fact": "k_htm_fv", "unit": "M$"},
    {"row": 7, "label": "Titres AFS — coût amorti", "kind": "fact", "fact": "k_afs_cost", "unit": "M$"},
    {"row": 8, "label": "Titres AFS — juste valeur", "kind": "fact", "fact": "k_afs_fv", "unit": "M$"},
    {"row": 9, "label": "Capitaux propres part du groupe", "kind": "fact", "fact": "k_equity", "unit": "M$"},
    {"row": 10, "label": "CET1 capital (holding)", "kind": "fact", "fact": "k_cet1_capital", "unit": "M$"},
    {"row": 11, "label": "Duration HTM (publiée)", "kind": "fact", "fact": "k_htm_duration", "unit": "ans"},
    {"row": 12, "label": "Duration AFS (publiée)", "kind": "fact", "fact": "k_afs_duration", "unit": "ans"},
    {"row": 13, "label": "UST 2 ans — dernière valeur connue", "kind": "series", "series": "DGS2", "unit": "%"},
    {"row": 14, "label": "Perte après impôt annoncée sur la vente des AFS", "kind": "fact", "fact": "e_afs_loss", "unit": "Md$"},
    {"row": 16, "label": "Hypothèses", "style": "section"},
    {"row": 17, "label": "Choc de taux parallèle", "kind": "hyp", "value": 100, "unit": "pb",
     "note": "Hypothèse de scénario (valeur par défaut du modèle), modifiable."},
    {"row": 18, "label": "Rendement de référence pour la convexité", "kind": "hyp", "formula": "=B13", "unit": "%",
     "note": "Hypothèse : le 2 ans sert de niveau de rendement pour approcher la convexité."},
    {"row": 19, "label": "Convexité HTM (zéro-coupon équivalent)", "kind": "hyp", "formula": "=B11*(B11*(1+B18/100)+1)/(1+B18/100)", "unit": "",
     "note": "Modèle nommé : zéro-coupon de même duration modifiée. Non publiée par SVB. Ignore la convexité négative des MBS."},
    {"row": 20, "label": "Convexité AFS (zéro-coupon équivalent)", "kind": "hyp", "formula": "=B12*(B12*(1+B18/100)+1)/(1+B18/100)", "unit": "",
     "note": "Même modèle nommé que la ligne 19."},
    {"row": 22, "label": "Calculs (identités comptables)", "style": "section"},
    {"row": 23, "label": "Perte latente HTM", "kind": "formula", "formula": "=B5-B6", "unit": "M$", "nature": "calculated"},
    {"row": 24, "label": "Perte latente AFS", "kind": "formula", "formula": "=B7-B8", "unit": "M$", "nature": "calculated"},
    {"row": 25, "label": "Perte latente totale", "kind": "formula", "formula": "=B23+B24", "unit": "M$", "nature": "calculated"},
    {"row": 26, "label": "Perte latente totale / capitaux propres", "kind": "formula", "formula": "=B25/B9*100", "unit": "%", "nature": "calculated"},
    {"row": 27, "label": "Perte latente HTM / CET1 capital", "kind": "formula", "formula": "=B23/B10*100", "unit": "%", "nature": "calculated"},
    {"row": 29, "label": "Simulation : choc parallèle instantané (approximation, ne prédit aucune réaction de marché)", "style": "section"},
    {"row": 30, "label": "ΔPrix HTM — duration seule", "kind": "formula", "formula": "=-B11*B17/10000*100", "unit": "%", "nature": "simulation", "sim_kind": "modèle nommé : duration"},
    {"row": 31, "label": "ΔPrix HTM — duration + convexité", "kind": "formula", "formula": "=(-B11*B17/10000+0.5*B19*(B17/10000)^2)*100", "unit": "%", "nature": "simulation", "sim_kind": "modèle nommé : duration + convexité"},
    {"row": 32, "label": "ΔPrix AFS — duration seule", "kind": "formula", "formula": "=-B12*B17/10000*100", "unit": "%", "nature": "simulation", "sim_kind": "modèle nommé : duration"},
    {"row": 33, "label": "ΔPrix AFS — duration + convexité", "kind": "formula", "formula": "=(-B12*B17/10000+0.5*B20*(B17/10000)^2)*100", "unit": "%", "nature": "simulation", "sim_kind": "modèle nommé : duration + convexité"},
    {"row": 34, "label": "Variation de valeur HTM — duration seule", "kind": "formula", "formula": "=B6*B30/100", "unit": "M$", "nature": "simulation", "sim_kind": "modèle nommé : duration"},
    {"row": 35, "label": "Variation de valeur HTM — duration + convexité", "kind": "formula", "formula": "=B6*B31/100", "unit": "M$", "nature": "simulation", "sim_kind": "modèle nommé : duration + convexité"},
    {"row": 36, "label": "Variation de valeur AFS — duration seule", "kind": "formula", "formula": "=B8*B32/100", "unit": "M$", "nature": "simulation", "sim_kind": "modèle nommé : duration"},
    {"row": 37, "label": "Variation de valeur AFS — duration + convexité", "kind": "formula", "formula": "=B8*B33/100", "unit": "M$", "nature": "simulation", "sim_kind": "modèle nommé : duration + convexité"},
    {"row": 38, "label": "Perte latente totale après choc (D + C)", "kind": "formula", "formula": "=B25-B35-B37", "unit": "M$", "nature": "simulation", "sim_kind": "modèle nommé : duration + convexité"},
    {"row": 39, "label": "Perte latente après choc / capitaux propres", "kind": "formula", "formula": "=B38/B9*100", "unit": "%", "nature": "simulation", "sim_kind": "modèle nommé : duration + convexité"},
    {"row": 40, "label": "Écart d'approximation : duration seule − (D + C)", "kind": "formula", "formula": "=(B34+B36)-(B35+B37)", "unit": "M$", "nature": "simulation", "sim_kind": "comparaison de deux modèles nommés"},
]

OUTPUT_ROWS = [23, 25, 26, 27, 34, 35, 38, 39, 40]


def template() -> dict:
    return {"version": 1, "sheet": "Modèle", "rows": ROWS, "outputs": OUTPUT_ROWS}


def build(ev, as_of: str, overrides: dict) -> dict:
    """Même résolution que le client (web/src/model.ts), côté serveur : sert à l'export direct et aux tests."""
    cells = []
    for r in ROWS:
        c = {"addr": f"B{r['row']}", "row": r["row"], "label": r["label"]}
        if r.get("style"):
            c["style"] = r["style"]
            cells.append(c)
            continue
        c.update({k: r[k] for k in ("kind", "unit", "note", "sim_kind") if k in r})
        if r["kind"] in ("fact", "series"):
            f = ev.fact(as_of, r["fact"]) if r["kind"] == "fact" else ev.series_point(as_of, r["series"])
            c["fact" if r["kind"] == "fact" else "series"] = r.get("fact") or r.get("series")
            c["nature"] = "original"
            if f:
                src = f.get("source") or {}
                c["value"] = f["value"]
                c["original_value"] = f["value"]
                c["source"] = {**src, "id": f["id"], "period": f["period"], "published_at": f["published_at"],
                               "verification_label": f["verification_label"], "verification_detail": f.get("verification_detail"),
                               "definition": f["definition"], "quote": f.get("quote"), "block_id": f.get("block_id")}
            else:
                c["value"] = None
                c["unavailable"] = True
                c["unavailable_reason"] = "pas encore publié à la date de l'instantané"
        elif r["kind"] == "hyp":
            c["nature"] = "hypothesis"
            if r.get("formula"):
                c["formula"] = r["formula"]
            else:
                c["value"] = r["value"]
        else:
            c["nature"] = r["nature"]
            c["formula"] = r["formula"]
        ov = overrides.get(c["addr"])
        if ov:
            c["overridden"] = True
            c["nature"] = "hypothesis"
            if ov.get("formula"):
                c["formula"], c["value"] = ov["formula"], None
            else:
                c.pop("formula", None)
                c["value"] = ov.get("value")
        cells.append(c)
    return {"sheet": "Modèle", "cells": cells}
