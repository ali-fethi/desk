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
    "scenario": "Un MONTANT vérifié (chiffre d'affaires, résultat, coût, flux) et 2 à 4 variantes en pourcentage de ce montant, présentées comme hypothèses ; pas pour un taux, un écart en pb ou une décision de politique monétaire. Paramètres : base_fig, scenarios [{label, pct}].",
    "controle": "Offre publique ou montée au capital : la participation de l'acquéreur face aux seuils du droit français (majorité, deux tiers en assemblée extraordinaire, 90 % du retrait obligatoire), et ce que change la part des titres restants apportés. Paramètres : detention_fig (% du capital), prix_fig (facultatif).",
    "transaction": "Transaction (acquisition, fusion, prise de participation) : le multiple payé selon le prix, et ce que les synergies changent. Paramètres : prix_fig (montant payé : valeur d'entreprise, ou valeur des titres si base = « titres »), base (« ve » ou « titres »), agregat_fig (EBITDA, chiffre d'affaires ou résultat de la cible, sur la même période), synergies_fig (facultatif, synergies annuelles annoncées), dette_nette_fig (facultatif, dette nette de la cible, pour passer de la valeur des titres à la valeur d'entreprise).",
    "resultats": "Résultats : décomposition de la variation du résultat entre l'effet croissance (chiffre d'affaires à marge constante) et l'effet marge, avec une marge supposée à faire varier. Paramètres : ca_fig, ca_prec_fig (chiffre d'affaires de la période et de la période comparable), res_fig, res_prec_fig (résultat d'exploitation ou autre résultat, mêmes périodes).",
    "modele_economique": "Modèle économique : le chiffre d'affaires par activité (produits, services, segments) de la période et de la période comparable, et si possible la marge de chaque activité ; le Desk calcule la contribution de chacune à la croissance, l'effet mix et l'effet taux sur la marge. Paramètres : segments [{nom, ca_fig, ca_prec_fig, marge_fig (facultatif, %), marge_prec_fig (facultatif, %)}], deux à cinq activités, montants publiés (pas des taux de croissance).",
    "lecture_inverse": "Lecture inverse du multiple (société cotée dont le Desk calcule la valorisation) : la croissance de l'EBITDA compatible avec la valeur d'entreprise du jour, flux intermédiaires compris (DCF résolu), avec durée, multiple de sortie, marge, taux et conversion en trésorerie réglables. Aucun paramètre.",
    "scenarios": "Scénarios pondérés (société cotée dont le Desk calcule la valorisation) : deux ou trois histoires valorisées par le même DCF ; l'exécution passe par la croissance et la marge, l'incertitude par une prime ajoutée au taux, le multiple de sortie est commun (aucun risque compté deux fois). L'écart pondéré découle des réglages, jamais une valeur attribuable à une personne. Paramètres : scenarios [{nom, description, ecart_croissance_pts, marge_pts (écart de marge d'EBITDA en fin de période), prime_pts, probabilite, invalide_si}].",
    "comparables": "Comparables décomposés : le multiple VE/EBITDA de la société face à une à trois sociétés cotées comparables (valorisations calculées par le Desk), avec croissance et marge d'EBITDA de chacune, pour voir quelle part de l'écart s'explique par la croissance, la marge, le risque ou le modèle économique. Paramètres : pairs [noms exacts de sociétés cotées].",
    "precedent_compare": "Précédent comparé : un tableau critère par critère entre un précédent de « precedents_verifies » et le cas, chaque ligne dépliable pour dire ce qu'elle change. Paramètres : precedent (sa date exacte dans precedents_verifies), lignes [{critere, precedent, cas, pourquoi}] (deux à quatre).",
    "ipo": "Introduction en Bourse : capitalisation implicite selon le prix dans la fourchette (et au-delà), produit levé, multiple d'un revenu publié. Paramètres : prix_bas_fig, prix_haut_fig, actions_apres_fig (actions en circulation après l'opération), actions_offertes_fig (facultatif), revenu_fig (facultatif, ex. revenu annualisé).",
}
TYPES = list(CATALOG)

# Règles de droit sur lesquelles reposent certains mécanismes : données au rédacteur et au professeur quand elles s'appliquent,
# pour que pages, histoires et réponses présentent les mêmes seuils, avec leurs conditions exactes.
REGLES = {
    "controle": (
        "Droit français des offres publiques et des sociétés (règles, non des faits de l'événement) :\n"
        "- Majorité simple des voix exprimées en assemblée générale ordinaire (comptes, dividende, nomination des administrateurs).\n"
        "- Majorité des deux tiers des voix exprimées en assemblée générale extraordinaire (modification des statuts, augmentation de "
        "capital, fusion) (C. com., art. L. 225-96).\n"
        "- Retrait obligatoire (C. mon. fin., art. L. 433-4 ; RG AMF, art. 237-1 et s.) : à l'issue d'une offre publique, l'initiateur peut le "
        "demander si les actionnaires minoritaires ne représentent pas plus de 10 % du capital ET des droits de vote, dans les trois mois "
        "suivant la clôture de l'offre ; l'indemnisation est au moins égale au prix de l'offre, avec un rapport d'expert indépendant. Le "
        "seuil est donc de 90 % du capital et des droits de vote détenus par l'initiateur (seul ou de concert).\n"
        "- La part non détenue par l'initiateur n'est pas le flottant : elle comprend aussi d'éventuels autres actionnaires de référence, "
        "l'autodétention et les titres des dirigeants ; le flottant, au sens des indices, les exclut. Sans donnée sur ces blocs, ne pas "
        "chiffrer le flottant."),
}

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
        "base_fig": {"type": "integer"}, "detention_fig": {"type": "integer"},
        "prix_bas_fig": {"type": "integer"}, "prix_haut_fig": {"type": "integer"}, "actions_apres_fig": {"type": "integer"},
        "actions_offertes_fig": {"type": "integer"}, "revenu_fig": {"type": "integer"},
        "prix_fig": {"type": "integer"}, "base": {"type": "string"}, "agregat_fig": {"type": "integer"}, "synergies_fig": {"type": "integer"},
        "dette_nette_fig": {"type": "integer"}, "ca_fig": {"type": "integer"}, "ca_prec_fig": {"type": "integer"}, "res_fig": {"type": "integer"},
        "res_prec_fig": {"type": "integer"},
        "scenarios": {"type": "array", "items": {"type": "object", "properties": {"label": {"type": "string"}, "pct": {"type": "number"}},
                                                 "required": ["label", "pct"], "additionalProperties": False}},
        "pairs": {"type": "array", "items": {"type": "string"}}, "precedent": {"type": "string"},
        "segments": {"type": "array", "items": {"type": "object", "properties": {"nom": {"type": "string"}, "ca_fig": {"type": "integer"}, "ca_prec_fig": {"type": "integer"},
                                                                            "marge_fig": {"type": "integer"}, "marge_prec_fig": {"type": "integer"}},
                                               "required": ["nom", "ca_fig", "ca_prec_fig"], "additionalProperties": False}},
        "lignes": {"type": "array", "items": {"type": "object", "properties": {"critere": {"type": "string"}, "precedent": {"type": "string"},
                                                                          "cas": {"type": "string"}, "pourquoi": {"type": "string"}},
                                             "required": ["critere", "precedent", "cas", "pourquoi"], "additionalProperties": False}},
        "why": {"type": "string"},
    },
    "required": ["type", "why"],
    "additionalProperties": False,
}

MONEY = {"$", "M$", "Md$", "k$", "€", "M€", "Md€", "£", "M£", "Md£", "USD", "EUR"}


def _cur(unit: str) -> str:
    """Devise d'une unité monétaire (M$ → $, Md€ → €)."""
    return {"USD": "$", "EUR": "€"}.get(unit, re.sub(r"^(Md|M|k)", "", unit))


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
        elif t == "scenario" and figs[m.get("base_fig", 0) if isinstance(m.get("base_fig"), int) and 0 <= m.get("base_fig") < len(figs) else 0]["unit"] in ("%", "pb"):
            raise ValueError("un scénario s'applique à un montant, pas à un taux")
        elif t == "scenario":
            sc = [{"label": str(s["label"])[:50], "pct": float(s["pct"])} for s in (m.get("scenarios") or []) if abs(float(s["pct"])) <= 100][:4]
            if len(sc) < 2:
                raise ValueError("scénario : au moins deux variantes")
            out = {"base_fig": _fig(figs, m.get("base_fig")), "scenarios": sc}
        elif t == "controle":
            out = {"detention_fig": _fig(figs, m.get("detention_fig"), {"%"})}
            if not 0 < figs[out["detention_fig"]]["value"] < 100:
                raise ValueError("participation hors de 0-100 %")
            if m.get("prix_fig") is not None:
                out["prix_fig"] = _fig(figs, m.get("prix_fig"), MONEY)
        elif t == "ipo":
            out = {"prix_bas_fig": _fig(figs, m.get("prix_bas_fig"), MONEY), "prix_haut_fig": _fig(figs, m.get("prix_haut_fig"), MONEY),
                   "actions_apres_fig": _fig(figs, m.get("actions_apres_fig"), {"actions", "M actions", "Md actions"})}
            for k, units in (("actions_offertes_fig", {"actions", "M actions", "Md actions"}), ("revenu_fig", MONEY)):
                if m.get(k) is not None:
                    out[k] = _fig(figs, m.get(k), units)
            if figs[out["prix_bas_fig"]]["value"] > figs[out["prix_haut_fig"]]["value"]:
                raise ValueError("fourchette inversée")
        elif t == "transaction":
            out = {"prix_fig": _fig(figs, m.get("prix_fig"), MONEY), "agregat_fig": _fig(figs, m.get("agregat_fig"), MONEY),
                   "base": "titres" if m.get("base") == "titres" else "ve"}
            for k in ("synergies_fig", "dette_nette_fig"):
                if m.get(k) is not None:
                    out[k] = _fig(figs, m.get(k), MONEY)
            cur = {_cur(figs[i]["unit"]) for k, i in out.items() if k.endswith("_fig")}
            if len(cur) != 1:
                raise ValueError("devises différentes")
            if figs[out["agregat_fig"]]["value"] <= 0:
                raise ValueError("agrégat négatif ou nul : pas de multiple")
        elif t == "resultats":
            out = {k: _fig(figs, m.get(k), MONEY) for k in ("ca_fig", "ca_prec_fig", "res_fig", "res_prec_fig")}
            if len({_cur(figs[i]["unit"]) for i in out.values()}) != 1:
                raise ValueError("devises différentes")
            if min(figs[out["ca_fig"]]["value"], figs[out["ca_prec_fig"]]["value"]) <= 0:
                raise ValueError("chiffre d'affaires nul")
        elif t == "lecture_inverse":
            out = {}
        elif t == "modele_economique":
            seg = []
            for x in (m.get("segments") or [])[:5]:
                r = {"nom": str(x["nom"])[:40], "ca_fig": _fig(figs, x.get("ca_fig"), MONEY), "ca_prec_fig": _fig(figs, x.get("ca_prec_fig"), MONEY)}
                if x.get("marge_fig") is not None and x.get("marge_prec_fig") is not None:
                    r.update(marge_fig=_fig(figs, x["marge_fig"], {"%"}), marge_prec_fig=_fig(figs, x["marge_prec_fig"], {"%"}))
                seg.append(r)
            if len(seg) < 2:
                raise ValueError("modèle économique : au moins deux activités avec leurs montants")
            if len({_cur(figs[i]["unit"]) for r in seg for i in (r["ca_fig"], r["ca_prec_fig"])}) != 1:
                raise ValueError("devises différentes")
            if 0 < sum(1 for r in seg if "marge_fig" in r) < len(seg):   # marges pour toutes ou pour aucune : sinon l'effet mix serait faux
                seg = [{k: v for k, v in r.items() if not k.startswith("marge")} for r in seg]
            out = {"segments": seg}
        elif t == "scenarios" and m.get("scenarios") and isinstance(m["scenarios"][0], dict) and "nom" in m["scenarios"][0]:
            sc = []
            for x in m["scenarios"][:3]:
                sc.append({"nom": str(x["nom"])[:40], "description": str(x.get("description", ""))[:220], "invalide_si": str(x.get("invalide_si", ""))[:200],
                           "dg": max(-15.0, min(10.0, float(x.get("ecart_croissance_pts", 0)))), "dm": max(-20.0, min(10.0, float(x.get("marge_pts", 0)))),
                           "prime": max(0.0, min(6.0, float(x.get("prime_pts", 0)))), "w": max(0.0, min(100.0, float(x.get("probabilite", 0))))})
            if len(sc) < 2 or not any(x["dg"] == 0 and x["dm"] == 0 and x["prime"] == 0 for x in sc):
                raise ValueError("scénarios : au moins deux, dont une continuité (aucun écart)")
            out = {"scenarios": sc}
        elif t == "comparables":
            pairs = [str(x)[:60] for x in (m.get("pairs") or []) if str(x).strip()][:3]
            if not pairs:
                raise ValueError("comparables : au moins une société")
            out = {"pairs": pairs}
        elif t == "precedent_compare":
            lignes = [{k: str(x[k])[:240] for k in ("critere", "precedent", "cas", "pourquoi")} for x in (m.get("lignes") or [])][:4]
            if len(lignes) < 2 or not m.get("precedent"):
                raise ValueError("précédent comparé : un précédent vérifié et au moins deux lignes")
            out = {"precedent": str(m["precedent"])[:10], "lignes": lignes}
        else:
            return None, f"type inconnu {t}"
    except (ValueError, TypeError, KeyError) as e:
        return None, f"{t} refusé : {e}"
    return {"type": t, "params": out, "why": str(m.get("why", ""))[:200]}, "ok"
