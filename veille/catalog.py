"""Catalogue fermé des mécanismes. Le modèle choisit un type et des paramètres ; ce module les valide.
Un paramètre chiffré renvoie toujours à un chiffre vérifié (index dans la liste des chiffres de l'événement)."""
from __future__ import annotations

import re
from datetime import date

from veille.config import FRED_ALLOWED

CATALOG = {
    "bond_sensitivity": "Obligation émise ou citée avec coupon, rendement (ou prix) et échéance : sensibilité du prix à un choc de taux. Paramètres : coupon_fig, yield_fig, maturity (AAAA-MM-JJ).",
    "treasury_spread": "Rendement d'une émission décomposé en taux de référence sans risque + spread. Paramètres : tsy_fig, spread_fig, ref (nom court de la référence si ce n'est pas un Treasury, ex. « Taux AAA euro 5 ans »).",
    "capex_vs_cfo": "Investissements comparés au flux de trésorerie d'exploitation. Paramètres : capex_fig, cfo_fig.",
    "dilution": "Émission d'actions nouvelles face aux actions existantes. Paramètres : new_shares_fig, shares_out_fig.",
    "real_rate": "Taux directeur moins inflation sur un an (FRED). Aucun paramètre.",
    "data_revision": "Première publication contre valeur actuelle d'une statistique (FRED/ALFRED). Paramètre : series (un identifiant).",
    "series_chart": "Courbes de séries du Desk (FRED, BCE) cadrées sur l'événement. Paramètre : series (1 à 3 identifiants parmi ceux de la source « Données du Desk »).",
    "comparison": "Barres comparant 2 à 6 chiffres vérifiés de même unité. Paramètre : items [{label, fig}].",
    "timeline": "Chronologie de 2 à 8 dates tirées de la source. Paramètre : events [{date, label}].",
    "scenario": "Un chiffre vérifié et 2 à 4 variantes en pourcentage, présentées comme hypothèses. Paramètres : base_fig, scenarios [{label, pct}].",
}
TYPES = list(CATALOG)

PARAMS_SCHEMA = {
    "type": "object",
    "properties": {
        "type": {"type": "string", "enum": TYPES + ["none"]},
        "coupon_fig": {"type": "integer"}, "yield_fig": {"type": "integer"}, "maturity": {"type": "string"},
        "tsy_fig": {"type": "integer"}, "spread_fig": {"type": "integer"}, "ref": {"type": "string"},
        "capex_fig": {"type": "integer"}, "cfo_fig": {"type": "integer"},
        "new_shares_fig": {"type": "integer"}, "shares_out_fig": {"type": "integer"},
        "series": {"type": "array", "items": {"type": "string"}},
        "items": {"type": "array", "items": {"type": "object", "properties": {"label": {"type": "string"}, "fig": {"type": "integer"}},
                                             "required": ["label", "fig"], "additionalProperties": False}},
        "events": {"type": "array", "items": {"type": "object", "properties": {"date": {"type": "string"}, "label": {"type": "string"}},
                                              "required": ["date", "label"], "additionalProperties": False}},
        "base_fig": {"type": "integer"},
        "scenarios": {"type": "array", "items": {"type": "object", "properties": {"label": {"type": "string"}, "pct": {"type": "number"}},
                                                 "required": ["label", "pct"], "additionalProperties": False}},
        "why": {"type": "string"},
    },
    "required": ["type", "why"],
    "additionalProperties": False,
}

MONEY = {"$", "M$", "Md$", "k$", "€", "M€", "Md€", "USD", "EUR"}


def _fig(figs, i, units=None):
    if not isinstance(i, int) or i < 0 or i >= len(figs) or not figs[i].get("verified"):
        raise ValueError(f"chiffre {i} absent ou non vérifié")
    f = figs[i]
    if units and f["unit"] not in units:
        raise ValueError(f"unité « {f['unit']} » inattendue pour {f['label']}")
    return i


def validate(m: dict | None, figs: list[dict]) -> tuple[dict | None, str]:
    """Renvoie (mécanisme normalisé, motif). Mécanisme None si rien d'adapté ou paramètres invalides."""
    if not m or m.get("type") in (None, "none"):
        return None, "aucun mécanisme adapté"
    t = m["type"]
    try:
        if t == "bond_sensitivity":
            out = {"coupon_fig": _fig(figs, m.get("coupon_fig"), {"%"}), "yield_fig": _fig(figs, m.get("yield_fig"), {"%"})}
            mat = str(m.get("maturity", ""))
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", mat) or date.fromisoformat(mat) <= date.today():
                raise ValueError("échéance absente ou passée")
            out["maturity"] = mat
        elif t == "treasury_spread":
            out = {"tsy_fig": _fig(figs, m.get("tsy_fig"), {"%"}), "spread_fig": _fig(figs, m.get("spread_fig"), {"pb", "%"})}
            if m.get("ref"):
                out["ref"] = str(m["ref"])[:32]
        elif t == "capex_vs_cfo":
            a, b = _fig(figs, m.get("capex_fig"), MONEY), _fig(figs, m.get("cfo_fig"), MONEY)
            if figs[a]["unit"] != figs[b]["unit"]:
                raise ValueError("unités différentes")
            out = {"capex_fig": a, "cfo_fig": b}
        elif t == "dilution":
            out = {"new_shares_fig": _fig(figs, m.get("new_shares_fig"), {"actions", "M actions", "Md actions"}),
                   "shares_out_fig": _fig(figs, m.get("shares_out_fig"), {"actions", "M actions", "Md actions"})}
        elif t == "real_rate":
            out = {}
        elif t in ("data_revision", "series_chart"):
            from veille.donnees import SERIES
            s = [x for x in (m.get("series") or []) if x in FRED_ALLOWED or x in SERIES]
            if not s:
                raise ValueError("aucune série autorisée")
            out = {"series": s[:1] if t == "data_revision" else s[:3]}
        elif t == "comparison":
            items = [{"label": str(i["label"])[:60], "fig": _fig(figs, i["fig"])} for i in (m.get("items") or [])][:6]
            if len(items) < 2 or len({figs[i["fig"]]["unit"] for i in items}) != 1:
                raise ValueError("comparaison : au moins deux chiffres de même unité")
            out = {"items": items}
        elif t == "timeline":
            ev = [{"date": e["date"], "label": str(e["label"])[:90]} for e in (m.get("events") or []) if re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", e.get("date", ""))][:8]
            if len(ev) < 2:
                raise ValueError("chronologie : au moins deux dates")
            out = {"events": sorted(ev, key=lambda e: e["date"])}
        elif t == "scenario":
            sc = [{"label": str(s["label"])[:50], "pct": float(s["pct"])} for s in (m.get("scenarios") or []) if abs(float(s["pct"])) <= 100][:4]
            if len(sc) < 2:
                raise ValueError("scénario : au moins deux variantes")
            out = {"base_fig": _fig(figs, m.get("base_fig")), "scenarios": sc}
        else:
            return None, f"type inconnu {t}"
    except (ValueError, TypeError, KeyError) as e:
        return None, f"{t} refusé : {e}"
    return {"type": t, "params": out, "why": str(m.get("why", ""))[:200]}, "ok"
