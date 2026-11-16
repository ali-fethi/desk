"""Précédents historiques datés et vérifiés.

Un précédent éclaire l'analyse s'il est daté, vérifié par une source et présenté avec les différences qui limitent l'analogie. Le modèle
propose des candidats (de mémoire : c'est une hypothèse) ; chaque candidat est ensuite cherché sur le web, et n'est retenu que si un
passage cité mot pour mot par l'outil de recherche confirme le fait et sa date. Une analogie non confirmée est écartée : une analogie
fabriquée vaut moins que pas d'analogie.
"""
from __future__ import annotations

import json

from veille import db
from veille.llm import call

PROPOSE_MODEL = "claude-sonnet-5-5"
CHECK_MODEL = "claude-haiku-5-5"
ANGLES = {"fusions et acquisitions", "opérations sur le capital", "marchés privés", "stratégie d'entreprise", "gouvernance et direction",
          "résultats et prévisions", "crédit et obligations", "banques centrales et taux", "données macroéconomiques"}

PROPOSE_SYSTEM = """Tu es un banquier d'affaires senior et un historien de la finance. Pour l'événement fourni, propose au plus trois
précédents historiques RÉELS qui éclairent vraiment son analyse (une transaction comparable, un départ de dirigeant comparable, une
introduction en Bourse comparable, une décision comparable…). Pour chacun : la date (AAAA-MM ou AAAA-MM-JJ), le fait en une phrase
précise et vérifiable, ce qu'il éclaire ici, et les différences qui limitent l'analogie (au moins une, concrète : coté contre non coté,
taille, contexte de taux, structure). Une requête de recherche web (en anglais ou en français) qui permettrait de confirmer le fait et
sa date. Si tu n'es pas certain qu'un précédent soit réel et pertinent, ne le propose pas : une liste vide vaut mieux qu'une analogie
fabriquée. Pas de précédent postérieur à la date de l'événement."""

PROPOSE_SCHEMA = {"type": "object", "properties": {"precedents": {"type": "array", "items": {"type": "object", "properties": {
    "date": {"type": "string"}, "fait": {"type": "string"}, "eclaire": {"type": "string"}, "differences": {"type": "string"}, "requete": {"type": "string"}},
    "required": ["date", "fait", "eclaire", "differences", "requete"], "additionalProperties": False}}},
    "required": ["precedents"], "additionalProperties": False}

CHECK_SYSTEM = """Tu vérifies un fait historique à partir d'extraits de pages web cités mot pour mot. Dis si un extrait confirme le fait ET sa
date (au mois près). « citation » : copie EXACTE d'un passage d'un extrait qui le confirme (vide sinon). « url » : l'adresse de cet
extrait. « date » : la date confirmée (AAAA-MM ou AAAA-MM-JJ). Ne te fie à rien d'autre qu'aux extraits."""

CHECK_SCHEMA = {"type": "object", "properties": {"confirme": {"type": "boolean"}, "citation": {"type": "string"}, "url": {"type": "string"},
                                                 "date": {"type": "string"}},
                "required": ["confirme", "citation", "url", "date"], "additionalProperties": False}


def _norm(s: str) -> str:
    return " ".join((s or "").replace("’", "'").split()).lower()


def find(event_id: str, force: bool = False) -> list[dict]:
    """Précédents vérifiés d'un événement (conservés dans events.precedents ; recalculés seulement si force)."""
    e = db.q("SELECT id, title, category, company, source_published_at, card, page, precedents FROM events WHERE id=?", (event_id,))
    if not e:
        return []
    e = e[0]
    if e["precedents"] is not None and not force:
        return json.loads(e["precedents"])
    card, page = json.loads(e["card"] or "{}"), json.loads(e["page"] or "null") or {}
    day = (e["source_published_at"] or "")[:10]
    brief = {"date": day, "titre": page.get("titre") or e["title"], "rubrique": e["category"], "societe": e["company"],
             "idee_centrale": page.get("idee_centrale") or card.get("angle"), "chapeau": page.get("chapeau") or card.get("dek")}
    r = call(PROPOSE_MODEL, PROPOSE_SYSTEM, json.dumps(brief, ensure_ascii=False), max_tokens=3000, purpose="precedents",
             ref=f"event:{event_id}", schema=PROPOSE_SCHEMA, effort="medium")
    from veille import web
    out = []
    for c in r["data"]["precedents"][:3]:
        if c["date"][:10] >= day:
            continue
        try:
            res = web.search(c["requete"], purpose="precedents", ref=f"event:{event_id}", max_uses=1,
                             question=f"Confirme ce fait et sa date exacte : {c['fait']} ({c['date']}).")
        except Exception:
            continue
        extraits = [{"url": x["url"], "titre_source": x["titre_source"], "niveau": x["niveau"], "texte": t}
                    for x in res.get("extraits", []) for t in x["extraits"]]
        if not extraits:
            continue
        chk = call(CHECK_MODEL, CHECK_SYSTEM, json.dumps({"fait": c["fait"], "date": c["date"], "extraits": extraits}, ensure_ascii=False),
                   max_tokens=800, purpose="precedents", ref=f"event:{event_id}", schema=CHECK_SCHEMA, effort="low", thinking={"type": "disabled"})["data"]
        src = next((x for x in extraits if x["url"] == chk["url"] and chk["citation"] and _norm(chk["citation"]) in _norm(x["texte"])), None)
        if not chk["confirme"] or not src:   # citation absente des extraits : non confirmé, écarté
            continue
        out.append({"date": chk["date"] or c["date"], "fait": c["fait"], "eclaire": c["eclaire"], "differences": c["differences"],
                    "source": src["titre_source"], "url": src["url"], "citation": chk["citation"][:400]})
    db.x("UPDATE events SET precedents=? WHERE id=?", (json.dumps(out, ensure_ascii=False), event_id))
    return out


def wanted(ev: dict) -> bool:
    """Recherche de précédents pour les événements qui le justifient (rubrique d'entreprise ou macro, importance suffisante)."""
    return (ev.get("category") in ANGLES) and (ev.get("importance") or 0) >= 7
