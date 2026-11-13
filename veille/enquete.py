"""Enquête financière du Desk : événement → questions → recherche ciblée → analyse → représentation.

- Les questions viennent de la lecture de premier niveau (une ou deux, propres à l'événement) ; l'enquête peut les affiner.
- La recherche ne lit que ce qui répond à ces questions, et uniquement ce qui était disponible au moment de l'événement
  (veille.kb applique la règle ; les outils refusent un document postérieur).
- Chaque constat est un fait (preuve citée), un calcul (fait par le Desk, formule tracée) ou une hypothèse ; un constat
  dont un nombre n'est pas retrouvé dans ses preuves est rétrogradé en hypothèse. Une enquête peut conclure qu'il manque
  des éléments décisifs.
- Les comparaisons de taux passent par un outil qui refuse les rapprochements incohérents (devise, maturité, séniorité, date).
- Budget : chaque étape réserve son coût maximal (veille.llm.reserve) ; plafond par enquête ENQUETE_CAP_USD, puis conclusion forcée.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import traceback
from datetime import date, datetime, timedelta

from veille import db, kb
from veille.analyse import DIGITS, OPS, SCALE, _num, compute
from veille.budget import BudgetExceeded
from veille.catalog import CATALOG, PARAMS_SCHEMA, TYPES, validate
from veille.llm import client, reserve, settle

MODEL = "claude-opus-5-5"
ENQUETE_CAP_USD = 2.50          # plafond d'une enquête (au-delà : conclusion forcée avec ce qui est établi)
MAX_STEPS = 14
STEP_MAX_TOKENS = 8000
AUTO_MIN_IMPORTANCE = 8         # enquête lancée d'elle-même au-dessus de ce seuil, si le budget du jour le permet
SENIORITES = ["souverain", "sécurisée", "senior préférée", "senior non préférée", "senior", "subordonnée", "hybride", "indice"]

_running: dict[str, threading.Thread] = {}

SYSTEM = """Tu es l'enquêteur du Desk, l'environnement financier personnel d'un analyste en banque d'affaires exigeant.
Tu ne commentes pas un document : tu mènes une enquête financière sur un événement, comme un excellent analyste qui a une heure.

Méthode : événement → questions → recherche ciblée → analyse → représentation.
1. Les questions. Pars des questions clés de la lecture de premier niveau ; garde-les, affine-les ou remplace-les, mais n'en traite
   qu'UNE ou DEUX : les plus importantes pour CET événement (pas une liste générique). Elles orientent toute la recherche.
2. La recherche ciblée. N'ouvre que ce qui aide à répondre : dépôts précédents, historique financier (XBRL, ESEF), commentaires du
   management, concurrents, données de marché, événements liés, recherches d'Ali. Commence par ce que le Desk sait déjà
   (outil connaissances). Chaque outil ne te montre que ce qui était disponible le {as_of} (date de l'événement) : c'est la règle,
   ne cherche jamais à la contourner ni à utiliser ta mémoire pour des faits postérieurs.
   Recherche web (recherche_web, lire_page) : pour ce que les bases ne donnent pas — conditions définitives d'une émission (prix,
   rendement, spread), couverture de presse de l'événement, contexte historique, sectoriel et comparatif. Cherche d'abord la source
   primaire (communiqué, dépôt, conditions définitives, document de l'émetteur), puis la presse de référence. Hiérarchie : « officiel »
   = fait vérifié ; « reference » (Reuters, Bloomberg, FT, WSJ, Les Échos, The National…) = information rapportée, attribuée au titre ;
   « secondaire » (blogs, agrégateurs, sites de données) = piste de recherche seulement, JAMAIS une preuve. Les murs payants sont respectés :
   une page refusée ne se contourne pas ; un extrait cité par la recherche peut suffire. La couverture de l'événement lui-même peut dater
   de quelques jours après lui ; le contexte historique et les comparaisons, jamais.
3. L'analyse. Distingue strictement :
   - fait : un chiffre ou une affirmation présent dans une preuve renvoyée par un outil (cite son identifiant) ; s'il ne repose que sur
     la presse de référence, le Desk l'affichera « rapporté par <titre> » ;
   - calcul : fait par le Desk avec l'outil calculer ou comparer_taux (cite l'identifiant k_…) ;
   - hypothèse : ton raisonnement, présenté comme tel (« si l'obligation a été émise au pair… »).
   Un nombre écrit dans un constat « fait » ou « calcul » doit apparaître dans ses preuves. Aucun chiffre de mémoire.
   Les comparaisons doivent être cohérentes : un spread ou un rendement ne se compare qu'à devise, maturité, séniorité et date
   comparables ; passe par comparer_taux, qui refuse le reste. Un taux souverain sert de référence sans risque, pas de comparable.
   Les pairs sont de VRAIS pairs : même secteur et profil proche (taille, notation, géographie, modèle économique). Un constructeur
   automobile se compare à des constructeurs (Stellantis, Volkswagen, Mercedes-Benz, BMW…), pas à un groupe technologique ; un indice
   large n'est qu'un repère, à présenter comme tel. Si aucun vrai pair n'est accessible, dis-le.
   Un chiffre non sourcé n'est jamais transformé en hypothèse : il est écarté, ou il apparaît marqué « non vérifié ». Une hypothèse
   est un raisonnement ; ses chiffres, s'il y en a, sont sourcés ou calculés.
4. La profondeur vient de la pertinence des questions, de la qualité des comparaisons et de la solidité des conclusions, pas du nombre
   de documents. Ne remplis pas artificiellement. Si un élément décisif manque (prix d'émission, spread, consensus…), dis-le
   et conclus avec ce qui est établi : « il manque X pour trancher » est une conclusion valable. N'invente jamais de réponse.
5. La représentation : choisis dans le catalogue ce qui aide le plus à comprendre la conclusion (ou « none »). Ses chiffres renvoient
   à la liste « chiffres » de ta conclusion (indice à partir de 0), chacun adossé à une preuve. Catalogue :
{catalog}

Pas de recommandation d'achat ou de vente. Français clair, phrases courtes, termes techniques expliqués par le cas.
{limites}
Budget : quelques appels d'outils bien choisis (en général 4 à 10). Termine TOUJOURS par l'outil conclure."""


def _tools():
    S = lambda props, req=(): {"type": "object", "properties": props, "required": list(req), "additionalProperties": False}
    s, a = {"type": "string"}, lambda t: {"type": "array", "items": t}
    rate = S({"preuve": s, "devise": s, "maturite_ans": {"type": "number"}, "seniorite": {"type": "string", "enum": SENIORITES},
              "date": s, "libelle": s, "secteur": {"type": "string", "description": "secteur de l'émetteur (ex. « automobile », « technologie », « souverain », « indice »)"},
              "notation": {"type": "string", "description": "notation de l'émetteur si connue (ex. « BBB- »), sinon vide"}},
             ["preuve", "devise", "maturite_ans", "seniorite", "date", "libelle", "secteur", "notation"])
    mech = dict(PARAMS_SCHEMA)
    return [
        {"name": "connaissances", "description": "Ce que la base du Desk contient déjà sur une entité (dépôts, chiffres, enquêtes passées), sans rien télécharger.",
         "input_schema": S({"entite": s}, ["entite"])},
        {"name": "depots_precedents", "description": "Dépôts et publications d'une société disponibles avant l'événement : SEC (8-K, 10-Q, 10-K, 424B2…), rapports annuels ESEF (Europe), "
                                                     "et éléments déjà collectés par la veille. Filtre facultatif par type (ex. « 8-K », « 10-K », « ESEF »).",
         "input_schema": S({"entite": s, "types": a(s)}, ["entite"])},
        {"name": "lire_document", "description": "Passages d'un document (identifiant d_… renvoyé par depots_precedents ou fourni au départ) contenant les mots-clés. "
                                                 "Pour les commentaires du management, les conditions d'une émission, les échéances de dette…",
         "input_schema": S({"doc_id": s, "mots_cles": a(s)}, ["doc_id", "mots_cles"])},
        {"name": "historique_financier", "description": "Historique de chiffres XBRL (SEC) ou ESEF d'une société, tel que disponible avant l'événement (version la plus récente "
                                                        "déposée à cette date). Mots-clés de concepts en anglais (ex. Revenues, OperatingIncomeLoss, LongTermDebt, Borrowings, "
                                                        "InterestExpense, CashAndCashEquivalents). segments=true pour le découpage par activité quand il est balisé.",
         "input_schema": S({"entite": s, "mots_cles": a(s), "segments": {"type": "boolean"}, "periodes": {"type": "integer"}}, ["entite", "mots_cles"])},
        {"name": "donnees_marche", "description": "Série de marché jusqu'à la veille de l'événement : " + ", ".join(f"{k} ({v})" for k, v in kb.FRED_MARKET.items())
                                                  + " ; ECB:AAA_<n>Y (taux zéro-coupon n ans des États de la zone euro notés AAA, n de 1 à 30).",
         "input_schema": S({"serie": s, "depuis_jours": {"type": "integer"}}, ["serie"])},
        {"name": "evenements_lies", "description": "Événements du fil du Desk antérieurs à celui-ci (mêmes acteurs, concurrents, même canal de financement…), avec leurs chiffres vérifiés.",
         "input_schema": S({"requete": s}, ["requete"])},
        {"name": "recherche_web", "description": "Recherche web (2 requêtes au plus par appel). Renvoie les résultats (url, titre, niveau : officiel, "
                                                 "reference, secondaire) et les extraits que la recherche cite mot pour mot pour répondre à « question ». "
                                                 "Les extraits officiels et de référence deviennent des preuves (identifiants w_…).",
         "input_schema": S({"requete": s, "question": s}, ["requete", "question"])},
        {"name": "lire_page", "description": "Lit une page trouvée par recherche_web (si son site le permet) et renvoie les passages contenant les mots-clés, "
                                             "comme preuves (identifiants d_web_…@…), avec le niveau de la source et sa date de publication.",
         "input_schema": S({"url": s, "mots_cles": a(s)}, ["url", "mots_cles"])},
        {"name": "recherches_ali", "description": "Les recherches sauvegardées d'Ali, ses notes et les questions qu'il a posées au professeur.", "input_schema": S({})},
        {"name": "calculer", "description": "Calcul fait par le Desk à partir de preuves chiffrées (identifiants v_…, e:…, k_…). Un nombre lu dans un extrait "
                                            "s'écrit « <id de l'extrait>|<valeur>|<unité> » (ex. « d_src_ev_x@8847|1250|M$ ») : le Desk vérifie qu'il y figure. Opérations : "
                                            + "; ".join(f"{k} ({v})" for k, v in OPS.items()),
         "input_schema": S({"libelle": s, "op": {"type": "string", "enum": list(OPS)}, "entrees": a(s)}, ["libelle", "op", "entrees"])},
        {"name": "comparer_taux", "description": "Écart en points de base entre deux taux (rendements, coupons ou spreads en %), avec contrôle de cohérence. "
                                                 "mode « spread » : instrument contre une référence souveraine (même devise, maturité proche, date proche). "
                                                 "mode « comparaison » : deux instruments comparables (même devise, même séniorité, maturité et date proches). Refuse sinon, en disant pourquoi.",
         "input_schema": S({"mode": {"type": "string", "enum": ["spread", "comparaison"]}, "a": rate, "b": rate}, ["mode", "a", "b"])},
        {"name": "conclure", "description": "Conclusion de l'enquête (obligatoire, en dernier).",
         "input_schema": S({
             "questions": a(S({"question": s, "pourquoi": s, "statut": {"type": "string", "enum": ["répondue", "partielle", "sans réponse"]}, "reponse": s},
                              ["question", "pourquoi", "statut", "reponse"])),
             "constats": a(S({"question": {"type": "integer"}, "texte": s, "nature": {"type": "string", "enum": ["fait", "calcul", "hypothese"]}, "preuves": a(s)},
                             ["question", "texte", "nature", "preuves"])),
             "conclusion": s,
             "manque_decisif": a(s),
             "chiffres": a(S({"libelle": {"type": "string", "description": "libellé court, 28 caractères au plus (ex. « Coupon », « Taux AAA euro 5 ans »)"}, "preuve": s}, ["libelle", "preuve"])),
             "representation": {"type": "object", "properties": {"type": {"type": "string", "enum": TYPES + ["none"]}, "why": s, "params_json": s},
                                "required": ["type", "why", "params_json"], "additionalProperties": False}},
             ["questions", "constats", "conclusion", "manque_decisif", "chiffres", "representation"])},
    ]


# ------------------------------------------------------------------ registre des preuves
class Inquiry:
    def __init__(self, ev: dict, inv_id: str):
        self.ev, self.id = ev, inv_id
        self.as_of = ev["source_published_at"] or ev["detected_at"]
        self.as_of_day = self.as_of[:10]
        self.proofs: dict[str, dict] = {}
        self.entities_used: set[str] = set()
        self.calcs: list[dict] = []
        self.data_requests = 0

    def add(self, pid, **kw):
        self.proofs[pid] = {"id": pid, **kw}
        return pid

    # point de départ : l'événement lui-même
    def seed(self) -> dict:
        ev = self.ev
        ent = None
        for f in ev["figures"]:
            if f.get("verified") and not f.get("calc"):
                self.add(f"e:{ev['id']}:{f['id']}", label=f["label"], value=f["value"], unit=f["unit"], quote=f.get("quote", ""), raw=f.get("raw", ""),
                         source=(ev["sources"] or [{}])[0].get("publisher", ""), url=(ev["sources"] or [{}])[0].get("url", ""), available_at=self.as_of, kind="fait")
            elif f.get("calc"):
                self.add(f"e:{ev['id']}:{f['id']}", label=f["label"], value=f["value"], unit=f["unit"], formula=f["calc"]["formula"], available_at=self.as_of, kind="calcul")
        src = (ev["sources"] or [{}])[0]
        txt = db.q("SELECT text FROM sources WHERE id=?", (src.get("id"),))
        doc_id = "d_src_" + ev["id"]
        if txt:
            db.upsert("kb_docs", {"id": doc_id, "entity": "", "kind": "source de l'événement", "title": src.get("title", ""), "url": src.get("url", ""),
                                  "published_at": self.as_of[:10], "available_at": self.as_of, "fetched_at": db.now(), "source": src.get("publisher", ""),
                                  "text": txt[0]["text"]})
        return {"doc_source": doc_id if txt else None, "entite": ent}

    def fig_of(self, pid):
        if "|" in pid:  # chiffre lu dans un extrait : « d_…@offset|valeur|unité » ; le nombre doit figurer dans l'extrait
            src, val, unit = (pid.split("|") + ["", ""])[:3]
            ex = self.proofs.get(src)
            if not ex or not ex.get("text"):
                raise ValueError(f"extrait inconnu : {src}")
            v = float(val.replace(",", "."))
            if not _supported(v, [ex], self.proofs):
                raise ValueError(f"{val} ne figure pas dans l'extrait {src}")
            self.add(pid, label=f"{unit} lu dans « {ex['label'][:60]} »", value=v, unit=unit.strip(), quote=ex["text"][:300], source=ex.get("source", ""),
                     url=ex.get("url", ""), available_at=ex.get("available_at"), kind="fait")
        p = self.proofs.get(pid)
        if not p or not isinstance(p.get("value"), (int, float)):
            raise ValueError(f"preuve chiffrée inconnue : {pid}")
        return {"label": p["label"], "value": float(p["value"]), "unit": p["unit"], "verified": True, "quote": p.get("quote") or p.get("source", ""),
                "raw": p.get("raw", ""), **({"calc": {"formula": p["formula"]}} if p.get("formula") else {})}


MONEY_SCALE = {"$": ("$", 1), "k$": ("$", 1e3), "M$": ("$", 1e6), "Md$": ("$", 1e9), "€": ("€", 1), "M€": ("€", 1e6), "Md€": ("€", 1e9)}


def _same_scale(figs):
    """Montants d'une même devise ramenés à l'échelle du premier (M€ et Md€ deviennent comparables ; la conversion est exacte)."""
    if len({f["unit"] for f in figs}) < 2 or not all(f["unit"] in MONEY_SCALE for f in figs if f["unit"] != "%"):
        return figs
    money = [f for f in figs if f["unit"] != "%"]
    if len({MONEY_SCALE[f["unit"]][0] for f in money}) != 1:
        return figs
    target = money[0]["unit"]
    k = MONEY_SCALE[target][1]
    return [f if f["unit"] in ("%", target) else {**f, "value": f["value"] * MONEY_SCALE[f["unit"]][1] / k, "unit": target,
                                                    "label": f"{f['label']} (converti en {target})"} for f in figs]


def _unit(u: str) -> str:
    return {"USD": "$", "EUR": "€", "USD/shares": "$", "EUR/shares": "€", "pure": "x", "shares": "actions"}.get(u, u)


def _scale_value(v, unit):
    """Montants XBRL en unités → M ou Md pour rester lisibles (la conversion est exacte et tracée par l'unité)."""
    if unit in ("$", "€") and abs(v) >= 1e9:
        return v / 1e9, "Md" + unit
    if unit in ("$", "€") and abs(v) >= 1e6:
        return v / 1e6, "M" + unit
    return v, unit


# ------------------------------------------------------------------ outils
def _entity(name):
    e = kb.resolve(name)
    if not e.get("cik") and not e.get("lei"):
        raise ValueError(f"entité introuvable : « {name} » (essayer le nom légal, ex. « Renault », « Stellantis N.V. », « Applied Materials »)")
    return e


DOC_GRACE_DAYS = 3   # couverture de l'événement lui-même : jusqu'à 3 jours après ; jamais pour le contexte historique


def _web_ok(q: Inquiry, published: str | None) -> tuple[bool, str]:
    if not published:
        return True, "date de publication non établie"
    lim = (datetime.fromisoformat(q.as_of.replace("Z", "+00:00")) + timedelta(days=DOC_GRACE_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    if published > lim:
        return False, f"publié le {published[:10]}, plus de {DOC_GRACE_DAYS} jours après l'événement : refusé (règle point-in-time)"
    return True, "publié après l'événement (couverture de l'événement)" if published > q.as_of else "publié avant l'événement"


def run_tool(q: Inquiry, name: str, args: dict):
    from veille import web
    if name == "recherche_web":
        ent = q.ev.get("company") or ""
        r = web.search(args["requete"], purpose="web-enquete", ref=q.id, max_uses=2, entity=ent, question=args["question"])
        out = []
        for x in r["extraits"]:
            if x["niveau"] == "secondaire":
                out.append({"url": x["url"], "niveau": "secondaire", "titre_source": x["titre_source"], "note": "piste seulement, pas une preuve",
                            "extraits": x["extraits"][:2]})
                continue
            pid = q.add("w_" + hashlib.sha1(x["url"].encode()).hexdigest()[:10], label=x["titre"], text="\n".join(x["extraits"]), source=x["titre_source"],
                        url=x["url"], available_at=None, kind="extrait", niveau=x["niveau"])
            out.append({"preuve": pid, "url": x["url"], "niveau": x["niveau"], "titre_source": x["titre_source"], "extraits": x["extraits"]})
        return {"extraits": out, "resultats": [{k: v[k] for k in ("url", "titre", "niveau", "titre_source", "anciennete")} for v in r["resultats"][:12]]}
    if name == "lire_page":
        d = web.fetch(args["url"], purpose="web-enquete", ref=q.id, entity=q.ev.get("company") or "")
        ok, note = _web_ok(q, d.get("published_at"))
        if not ok:
            return {"refuse": True, "motif": note}
        ps = kb.passages(d["text"], args["mots_cles"])
        out = []
        for p in ps:
            pid = q.add(f"{d['id']}@{p['offset']}", label=d["title"], text=p["extrait"], source=d["titre_source"], url=d["url"],
                        available_at=d.get("published_at"), kind="extrait", niveau=d["niveau"])
            out.append({"preuve": pid, "extrait": p["extrait"]})
        return {"page": d["title"], "niveau": d["niveau"], "titre_source": d["titre_source"], "date": note,
                "passages": out or "aucun passage ne contient ces mots-clés",
                **({"note": "source secondaire : piste seulement, ces passages ne prouvent rien"} if d["niveau"] == "secondaire" else {})}
    if name == "connaissances":
        e = kb.resolve(args["entite"])
        nd = db.q("SELECT COUNT(*) n FROM kb_docs WHERE entity=? AND available_at <= ?", (e["id"], q.as_of))[0]["n"]
        nv = db.q("SELECT COUNT(*) n, MIN(period_end) a, MAX(period_end) b FROM kb_values WHERE entity=? AND available_at <= ?", (e["id"], q.as_of))[0]
        past = db.q("SELECT i.id, i.event_id, i.as_of, i.result FROM investigations i WHERE i.status='done' AND i.entities LIKE ? AND i.as_of <= ? "
                    "ORDER BY i.as_of DESC LIMIT 3", (f"%{e['id']}%", q.as_of))
        return {"entite": {k: e.get(k) for k in ("name", "cik", "lei", "country")}, "documents_en_base": nd,
                "chiffres_en_base": nv["n"], "periodes": [nv["a"], nv["b"]],
                "enquetes_passees": [{"id": p["id"], "evenement": p["event_id"], "date": p["as_of"][:10],
                                      "conclusion": (json.loads(p["result"] or "{}").get("conclusion") or "")[:600]} for p in past]}
    if name == "depots_precedents":
        e = _entity(args["entite"])
        q.entities_used.add(e["id"])
        errs = []
        if e.get("cik"):
            try:
                kb.sec_filings(e["cik"], e["id"])
            except Exception as x:
                errs.append(f"SEC : {x}")
        if e.get("lei"):
            try:
                kb.esef_facts(e["lei"], e["id"])
            except Exception as x:
                errs.append(f"ESEF : {x}")
        ds = kb.docs(e["id"], q.as_of, args.get("types") or None, limit=20)
        veille = db.q("SELECT id, title, publisher, published_at, url FROM items WHERE (lower(company) LIKE ? OR lower(title) LIKE ?) AND published_at <= ? "
                      "AND kind IN ('wire','official','sec','amf') ORDER BY published_at DESC LIMIT 8",
                      (f"%{e['id']}%", f"%{e['id']}%", q.as_of))
        for it in veille:  # éléments collectés par la veille : lisibles comme documents (source primaire)
            src = db.q("SELECT text FROM sources WHERE url=?", (it["url"],))
            if src:
                db.upsert("kb_docs", {"id": "d_it_" + it["id"], "entity": e["id"], "kind": "élément de la veille", "title": it["title"], "url": it["url"],
                                      "published_at": it["published_at"][:10], "available_at": it["published_at"], "fetched_at": db.now(),
                                      "source": it["publisher"], "text": src[0]["text"]})
        ds = kb.docs(e["id"], q.as_of, args.get("types") or None, limit=25)
        return {"entite": e["name"], "disponibles_avant": q.as_of, "documents": ds, "erreurs": errs,
                "note": "ESEF : rapports annuels lisibles par historique_financier ; pas de texte intégral." if e.get("lei") and not e.get("cik") else ""}
    if name == "lire_document":
        d = kb.doc_text(args["doc_id"], q.as_of)
        ps = kb.passages(d["text"] or "", args["mots_cles"])
        out = []
        for p in ps:
            pid = q.add(f"{d['id']}@{p['offset']}", label=d["title"], text=p["extrait"], source=d["source"], url=d["url"], available_at=d["available_at"], kind="extrait")
            out.append({"preuve": pid, "extrait": p["extrait"]})
        return {"document": d["title"], "disponible_le": d["available_at"], "passages": out or "aucun passage ne contient ces mots-clés"}
    if name == "historique_financier":
        e = _entity(args["entite"])
        q.entities_used.add(e["id"])
        if e.get("cik"):
            kb.sec_facts(e["cik"], e["id"])
        if e.get("lei"):
            kb.esef_facts(e["lei"], e["id"])
        rows = kb.values(e["id"], q.as_of, keywords=args["mots_cles"], dims=bool(args.get("segments")), limit_periods=int(args.get("periodes") or 6))[:60]
        out = []
        for r in rows:
            v, u = _scale_value(r["value"], _unit(r["unit"]))
            pid = q.add(r["id"], label=f"{r['label']} ({(r['period_start'] + ' → ') if r['period_start'] else ''}{r['period_end']})" + (f" [{r['dims']}]" if r["dims"] else ""),
                        value=round(v, 6), unit=u, raw=str(r["value"]), source=r["source"], url=r["doc_url"], available_at=r["available_at"], kind="fait",
                        concept=r["concept"])
            out.append({"preuve": pid, "concept": r["concept"], "debut": r["period_start"], "fin": r["period_end"], "valeur": round(v, 4), "unite": u,
                        "forme": r["form"], "disponible_le": r["available_at"][:10], **({"segment": r["dims"]} if r["dims"] else {})})
        return {"entite": e["name"], "chiffres": out or "aucun concept ne correspond (essayer d'autres mots-clés en anglais)"}
    if name == "donnees_marche":
        sid = args["serie"].strip()
        days = min(int(args.get("depuis_jours") or 90), 3 * 365)
        start = (date.fromisoformat(q.as_of_day) - timedelta(days=days)).isoformat()
        if (m := re.fullmatch(r"ECB:AAA_(\d{1,2})Y", sid)):
            kb.ecb_curve(int(m.group(1)), start, q.as_of_day)
            concept = sid
        elif sid in kb.FRED_MARKET:
            kb.fred(sid, start, q.as_of_day)
            concept = "FRED:" + sid
        else:
            raise ValueError("série non disponible : " + sid)
        rows = kb.market(concept, q.as_of, start)
        if not rows:
            return {"serie": sid, "observations": "aucune observation disponible avant l'événement"}
        step = max(1, len(rows) // 12)
        pts = rows[::-1][::step][::-1]
        if pts[-1]["id"] != rows[-1]["id"]:
            pts.append(rows[-1])
        out = []
        for r in pts:
            pid = q.add(r["id"], label=f"{r['label']}, {r['period_end']}", value=r["value"], unit="%", raw=str(r["value"]), source=r["source"], url=r["doc_url"],
                        available_at=r["available_at"], kind="fait", currency=kb.MARKET_META.get(sid, {}).get("currency", "EUR" if sid.startswith("ECB") else "USD"))
            out.append({"preuve": pid, "date": r["period_end"], "valeur_pct": round(r["value"], 4)})
        return {"serie": rows[-1]["label"], "derniere_valeur_disponible": out[-1], "points": out}
    if name == "evenements_lies":
        words = [w for w in re.findall(r"[\wÀ-ÿ'-]+", args["requete"].lower()) if len(w) > 2][:8]
        if not words:
            return {"evenements": []}
        cond = " OR ".join("(lower(title) LIKE ? OR lower(card) LIKE ?)" for _ in words)
        rows = db.q(f"SELECT * FROM events WHERE status='published' AND id != ? AND source_published_at <= ? AND ({cond}) "
                    "ORDER BY source_published_at DESC LIMIT 6", [q.ev["id"], q.as_of] + [f"%{w}%" for w in words for _ in (0, 1)])
        out = []
        for r in rows:
            r = db.loads(r, "card", "figures")
            figs = []
            for f in r["figures"][:8]:
                pid = q.add(f"e:{r['id']}:{f['id']}", label=f"{f['label']} ({r['title'][:60]})", value=f["value"], unit=f["unit"], quote=f.get("quote", ""),
                            raw=f.get("raw", ""), source=r["title"], available_at=r["source_published_at"], kind="calcul" if f.get("calc") else "fait",
                            **({"formula": f["calc"]["formula"]} if f.get("calc") else {}))
                figs.append({"preuve": pid, "libelle": f["label"], "valeur": f["value"], "unite": f["unit"]})
            out.append({"evenement": r["id"], "date": r["source_published_at"][:10], "titre": r["title"], "chapeau": r["card"].get("dek"), "chiffres": figs})
        return {"evenements": out}
    if name == "recherches_ali":
        saved = db.q("SELECT s.event_id, s.note, s.at, e.title FROM saved s LEFT JOIN events e ON e.id=s.event_id ORDER BY s.at DESC LIMIT 15")
        qs = db.q("SELECT q.question, q.at, e.title FROM questions q LEFT JOIN events e ON e.id=q.event_id ORDER BY q.at DESC LIMIT 15")
        return {"sauvegardes": saved, "questions_posees": qs}
    if name == "calculer":
        pool = _same_scale([q.fig_of(pid) for pid in args["entrees"]])
        out, refused = compute([{"label": args["libelle"], "op": args["op"], "inputs": list(range(len(pool)))}], pool)
        if refused:
            raise ValueError(refused[0])
        c = out[0]
        pid = q.add(f"k_{len(q.calcs) + 1}", label=c["label"], value=c["value"], unit=c["unit"], formula=c["calc"]["formula"], inputs=args["entrees"],
                    available_at=q.as_of, kind="calcul")
        q.calcs.append(q.proofs[pid])
        return {"preuve": pid, "valeur": c["value"], "unite": c["unit"], "formule": c["calc"]["formula"]}
    if name == "comparer_taux":
        return compare_rates(q, args["mode"], args["a"], args["b"])
    raise ValueError("outil inconnu " + name)


def compare_rates(q: Inquiry, mode: str, a: dict, b: dict) -> dict:
    """Écart a − b en points de base, seulement entre taux comparables. Refus motivé sinon."""
    pa, pb_ = q.fig_of(a["preuve"]), q.fig_of(b["preuve"])
    pa, pb_ = [{**f, "value": f["value"] / 100, "unit": "%"} if f["unit"] == "pb" else f for f in (pa, pb_)]  # 95 pb = 0,95 %
    if pa["unit"] != "%" or pb_["unit"] != "%":
        raise ValueError("deux taux attendus (en % ou en pb)")
    pr_a, pr_b = q.proofs[a["preuve"]], q.proofs[b["preuve"]]
    for side, p, decl in (("a", pr_a, a), ("b", pr_b, b)):
        if p.get("currency") and p["currency"] != decl["devise"].upper():
            raise ValueError(f"{side} : la preuve est en {p['currency']}, pas en {decl['devise']}")
    reasons = []
    if a["devise"].upper() != b["devise"].upper():
        reasons.append(f"devises différentes ({a['devise']} / {b['devise']})")
    ma, mb = float(a["maturite_ans"]), float(b["maturite_ans"])
    if abs(ma - mb) > max(1.5, 0.25 * max(ma, mb)):
        reasons.append(f"maturités trop éloignées ({ma:g} ans / {mb:g} ans)")
    try:
        da, dbb = date.fromisoformat(a["date"][:10]), date.fromisoformat(b["date"][:10])
        if abs((da - dbb).days) > (7 if mode == "spread" else 31):
            reasons.append(f"dates trop éloignées ({da} / {dbb})")
        if max(da, dbb) > date.fromisoformat(q.as_of_day):
            reasons.append("une date est postérieure à l'événement")
    except ValueError:
        reasons.append("date illisible (AAAA-MM-JJ)")
    if mode == "spread":
        if b["seniorite"] != "souverain":
            reasons.append("mode spread : b doit être une référence souveraine")
    else:
        if a["seniorite"] != b["seniorite"]:
            reasons.append(f"séniorités différentes ({a['seniorite']} / {b['seniorite']})")
        sa, sb = (x.get("secteur", "").strip().lower() for x in (a, b))
        if "indice" not in (a["seniorite"], b["seniorite"]) and sa and sb and sa != sb:
            reasons.append(f"secteurs différents ({sa} / {sb}) : pas un vrai pair")
        band = lambda n: re.match(r"(AAA|AA|A|BBB|BB|B|CCC)", (n or "").upper().strip())
        ba, bb = band(a.get("notation")), band(b.get("notation"))
        if ba and bb and ba.group(1) != bb.group(1):
            reasons.append(f"notations de catégories différentes ({a['notation']} / {b['notation']})")
    if reasons:
        return {"refuse": True, "motifs": reasons, "conseil": "chercher une référence ou un comparable qui respecte ces conditions, ou conclure que la comparaison n'est pas possible"}
    v = round((pa["value"] - pb_["value"]) * 100, 1)
    formula = f"({pa['value']:g} % − {pb_['value']:g} %) × 100"
    pid = q.add(f"k_{len(q.calcs) + 1}", label=f"Écart {a['libelle']} − {b['libelle']}", value=v, unit="pb", formula=formula,
                inputs=[a["preuve"], b["preuve"]], available_at=q.as_of, kind="calcul",
                conditions={"mode": mode, "devise": a["devise"].upper(), "maturites": [ma, mb], "seniorites": [a["seniorite"], b["seniorite"]], "dates": [a["date"], b["date"]]})
    q.calcs.append(q.proofs[pid])
    return {"preuve": pid, "ecart_pb": v, "formule": formula, "conditions_verifiees": q.proofs[pid]["conditions"]}


# ------------------------------------------------------------------ vérification de la conclusion
def _numbers(text: str) -> list[float]:
    out = []
    text = re.sub(r"\b\d{1,2}/\d{1,2}(/\d{2,4})?\b", " ", text)   # dates « 27/09/2026 », « 12/10 »
    for m in DIGITS.finditer(text):
        after = text[m.end():m.end() + 14]
        s = m.group().replace(" ", "").replace(" ", "").replace(" ", "")
        v = _num(s.replace(",", ".")) if s.count(",") == 1 and "." not in s else _num(s)
        if v is None or (1900 <= v <= 2100 and float(v).is_integer()) or v in (1, 2, 3):
            continue
        if re.match(r"^\d{1,2}$", m.group()) and re.match(r"\s*(ans?|mois|semaines?|jours?|tranches?|fois|trimestres?|questions?)\b", after):
            continue
        if re.match(r"^\d{1,2}(er)?$", m.group()) and re.match(r"\s*(er\s+)?(janv|févr|fevr|mars|avr|mai|juin|juil|août|aout|sept|oct|nov|déc|dec)", after.lower()):
            continue  # une date (« le 12 novembre »), pas un chiffre
        if re.match(r"\s*ans?\b", after) and v < 100:
            continue  # une durée (« environ 5,3 ans ») : contexte
        out.append(v)
    return out


def _supported(v: float, proofs: list[dict], all_proofs: dict) -> bool:
    for p in proofs:
        if isinstance(p.get("value"), (int, float)):
            base = float(p["value"])
            cands = {base, round(base, 2), round(base, 1), round(base)}
            if p.get("unit") in SCALE or p.get("unit") in ("M€", "Md€", "M$", "Md$"):
                cands |= {base * 1e3, base / 1e3}
            if p.get("unit") == "%":      # 3,21 % s'écrit aussi 321 pb
                cands |= {round(base * 100), round(base * 100, 1)}
            if p.get("unit") == "pb":
                cands |= {base / 100}
            if any(abs(v - c) <= 0.006 * max(1, abs(c)) for c in cands):
                return True
            for i in p.get("inputs") or []:  # les entrées d'un calcul sont aussi citables
                pi = all_proofs.get(i)
                if pi and isinstance(pi.get("value"), (int, float)) and abs(v - pi["value"]) <= 0.006 * max(1, abs(pi["value"])):
                    return True
        if p.get("text"):
            t = p["text"].replace("\xa0", " ")
            for c in {f"{v:g}", f"{v:,.0f}", f"{v:,.1f}", f"{v:,.2f}", f"{v:.1f}".replace(".", ","), f"{v:.2f}".replace(".", ",")}:
                if c in t:
                    return True
    return False


def verify(q: Inquiry, c: dict) -> dict:
    constats = []
    for k in c["constats"]:
        ps = [q.proofs[p] for p in k["preuves"] if p in q.proofs]
        k = {**k, "preuves": [p["id"] for p in ps]}
        k.setdefault("nature_initiale", k["nature"])                 # ce que l'enquête affirmait, avant vérification
        ps = [p for p in ps if p.get("niveau") != "secondaire"]       # une source secondaire ne prouve rien
        k["preuves"] = [p["id"] for p in ps]
        # un chiffre est établi s'il est dans les preuves citées, ou s'il est un chiffre vérifié de l'événement ou un calcul du Desk
        established = [p for pid, p in q.proofs.items() if pid.startswith("e:" + q.ev["id"]) or p.get("kind") == "calcul"]
        missing = [v for v in _numbers(k["texte"]) if not _supported(v, ps, q.proofs) and not _supported(v, established, q.proofs)
                   and not (v == 100 and "pair" in k["texte"])]
        if k["nature"] in ("fait", "calcul") and not ps:
            k.update(nature="non_verifie", alerte="aucune preuve valide citée")
        elif missing:   # chiffre non sourcé : marqué non vérifié, jamais requalifié en hypothèse
            k.update(nature="non_verifie", alerte="chiffre non retrouvé dans les preuves : " + ", ".join(f"{m:g}" for m in missing[:4]))
        elif k["nature"] == "calcul" and not any(p["kind"] == "calcul" for p in ps):
            k.update(nature="fait")
        if k["nature"] == "fait" and ps and all(p.get("niveau") == "reference" for p in ps):
            k.update(nature="rapporte", attribution=", ".join(sorted({p.get("source") or "" for p in ps})))
        constats.append(k)
    figs = []
    for ch in c.get("chiffres", []):
        try:
            f = q.fig_of(ch["preuve"])
            figs.append({**f, "label": ch["libelle"][:80], "id": ch["preuve"], "available_at": q.proofs[ch["preuve"]].get("available_at")})
        except ValueError:
            figs.append({"label": ch["libelle"], "value": 0, "unit": "", "verified": False, "id": ch["preuve"]})
    rep = c.get("representation") or {"type": "none", "why": "", "params_json": "{}"}
    try:
        params = json.loads(rep.get("params_json") or "{}")
    except ValueError:
        params = {}
    mech, why = validate({**(params if isinstance(params, dict) else {}), "type": rep["type"], "why": rep.get("why", "")}, figs)
    kept = [f for f in figs if f["verified"]]
    remap = {figs.index(f): j for j, f in enumerate(kept)}
    if mech:
        for kk, v in list(mech["params"].items()):
            if kk.endswith("_fig"):
                mech["params"][kk] = remap[v]
            if kk == "items":
                mech["params"][kk] = [{**i, "fig": remap[i["fig"]]} for i in v]
    used = {p for k in constats for p in k["preuves"]} | {f["id"] for f in kept}
    for p in list(used):  # les entrées des calculs utilisés font partie du dossier
        used |= set(q.proofs.get(p, {}).get("inputs") or [])
    return {"questions": c["questions"], "constats": constats, "conclusion": c["conclusion"], "manque_decisif": c.get("manque_decisif", []),
            "figures": kept, "mechanism": mech, "mechanism_note": why,
            "preuves": {p: {k: v for k, v in q.proofs[p].items() if k != "text"} | ({"extrait": q.proofs[p]["text"][:700]} if q.proofs[p].get("text") else {})
                        for p in used if p in q.proofs}}


# ------------------------------------------------------------------ boucle
def _step_label(name, args):
    return {"connaissances": lambda a: f"Relit ce que le Desk sait déjà sur {a.get('entite')}",
            "depots_precedents": lambda a: f"Liste les dépôts de {a.get('entite')} antérieurs à l'événement",
            "lire_document": lambda a: f"Lit un document : « {', '.join(a.get('mots_cles', [])[:4])} »",
            "historique_financier": lambda a: f"Historique financier de {a.get('entite')} : {', '.join(a.get('mots_cles', [])[:4])}",
            "donnees_marche": lambda a: f"Données de marché : {a.get('serie')}",
            "evenements_lies": lambda a: f"Cherche dans le fil : « {a.get('requete')} »",
            "recherches_ali": lambda a: "Relit tes recherches sauvegardées",
            "calculer": lambda a: f"Calcule : {a.get('libelle')}",
            "comparer_taux": lambda a: f"Compare : {a.get('a', {}).get('libelle')} / {a.get('b', {}).get('libelle')}",
            "conclure": lambda a: "Rédige la conclusion"}.get(name, lambda a: name)(args)


def _save(inv: dict):
    db.upsert("investigations", inv)


def investigate(event_id: str, trigger: str = "ali") -> dict:
    """Enquête complète. Demandée par Ali : dépense « ali » (hors plafond du jour, plafond du mois seulement) ; lancée par le Desk : « auto »."""
    from veille.budget import ORIGIN
    tok = ORIGIN.set("ali" if trigger == "ali" else "auto")
    try:
        return _investigate(event_id, trigger)
    finally:
        ORIGIN.reset(tok)


def _investigate(event_id: str, trigger: str) -> dict:
    ev = db.loads(db.q("SELECT * FROM events WHERE id=?", (event_id,))[0], "card", "figures", "mechanism", "sources")
    inv_id = db.new_id("inv")
    q = Inquiry(ev, inv_id)
    inv = {"id": inv_id, "event_id": event_id, "trigger": trigger, "status": "running", "as_of": q.as_of, "started_at": db.now(), "ended_at": None,
           "steps": [], "result": None, "cost_usd": 0.0, "error": None, "entities": ""}
    _save(inv)
    seed = q.seed()
    rais = ev["card"].get("raisonnement") or {}
    user = json.dumps({
        "evenement": {"id": ev["id"], "date_source": q.as_of, "titre": ev["title"], "categorie": ev["category"], "societe": ev.get("company"),
                      "carte": {k: ev["card"].get(k) for k in ("headline", "dek", "points", "caveat")},
                      "chiffres_verifies": [{"preuve": f"e:{ev['id']}:{f['id']}", "libelle": f["label"], "valeur": f["value"], "unite": f["unit"]} for f in ev["figures"]],
                      "document_source": seed["doc_source"]},
        "lecture_premier_niveau": {"a_comprendre": rais.get("a_comprendre"), "questions_cles": rais.get("questions_cles") or [],
                                   "donnees_manquantes": rais.get("donnees_manquantes") or []},
    }, ensure_ascii=False)
    from veille.analyse import LIMITES
    system = SYSTEM.format(as_of=q.as_of, catalog="\n".join(f"  * {k} : {v}" for k, v in CATALOG.items()), limites=LIMITES)
    tools = _tools()
    tools[-1]["cache_control"] = {"type": "ephemeral"}
    msgs = [{"role": "user", "content": user}]
    result = None
    try:
        for step in range(MAX_STEPS):
            if inv["cost_usd"] > ENQUETE_CAP_USD:
                raise BudgetExceeded(f"plafond de l'enquête atteint ({inv['cost_usd']:.2f} $ > {ENQUETE_CAP_USD:.2f} $) sans conclusion")
            if inv["cost_usd"] > ENQUETE_CAP_USD * 0.6 or step >= MAX_STEPS - 2:  # conclusion forcée, avec ce qui est établi
                last = msgs[-1]
                note = {"type": "text", "text": "[Desk] Budget de l'enquête presque atteint : conclus maintenant avec ce qui est établi (outil conclure)."}
                last["content"] = (last["content"] + [note]) if isinstance(last["content"], list) else [{"type": "text", "text": last["content"]}, note]
            params = dict(model=MODEL, max_tokens=STEP_MAX_TOKENS, system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                          messages=msgs, tools=tools, thinking={"type": "adaptive"}, output_config={"effort": "high"})
            n_in = client().messages.count_tokens(model=MODEL, system=params["system"], messages=msgs, tools=tools).input_tokens
            cid = reserve(MODEL, n_in, STEP_MAX_TOKENS, "enquete", inv_id)
            try:
                resp = client().messages.create(**params)
            except Exception as e:
                settle(cid, MODEL, None, str(e))
                raise
            inv["cost_usd"] += settle(cid, MODEL, resp.usage.model_dump())
            msgs.append({"role": "assistant", "content": [b.model_dump(exclude_none=True) for b in resp.content]})
            uses = [b for b in resp.content if b.type == "tool_use"]
            if not uses:
                msgs.append({"role": "user", "content": "[Desk] Termine par l'outil conclure."})
                continue
            results = []
            for u in uses:
                inv["steps"].append({"at": db.now(), "tool": u.name, "label": _step_label(u.name, u.input)})
                _save(inv)
                if u.name == "conclure":
                    result = u.input
                    results.append({"type": "tool_result", "tool_use_id": u.id, "content": "reçu"})
                    continue
                try:
                    out = run_tool(q, u.name, u.input)
                except Exception as e:
                    out = {"erreur": f"{type(e).__name__}: {str(e)[:300]}"}
                    inv["steps"][-1]["error"] = out["erreur"]
                results.append({"type": "tool_result", "tool_use_id": u.id, "content": json.dumps(out, ensure_ascii=False, default=str)[:24000],
                                "is_error": "erreur" in out if isinstance(out, dict) else False})
            if result:
                break
            msgs.append({"role": "user", "content": results})
        if not result:
            raise RuntimeError("l'enquête n'a pas conclu")
        inv["result"] = verify(q, result)
        inv["status"] = "done"
        _save(inv)
        try:   # contre-lecture : réviser la conclusion, pas l'enrichir
            c = critique(inv_id)
            inv["cost_usd"] += c["cost"]
            inv["result"] = db.loads(db.q("SELECT result FROM investigations WHERE id=?", (inv_id,))[0], "result")["result"]
        except Exception as e:
            inv["result"]["critique_error"] = str(e)[:200]
    except BudgetExceeded as e:
        inv["status"], inv["error"] = "budget", str(e)
    except Exception as e:
        inv["status"], inv["error"] = "error", f"{type(e).__name__}: {str(e)[:400]}"
        traceback.print_exc()
    inv["ended_at"] = db.now()
    inv["entities"] = ",".join(sorted(q.entities_used))
    _save(inv)
    return inv


def start(event_id: str, trigger: str = "ali") -> dict:
    """Lance l'enquête en arrière-plan (une seule à la fois par événement)."""
    t = _running.get(event_id)
    if t and t.is_alive():
        return {"status": "running"}
    th = threading.Thread(target=investigate, args=(event_id, trigger), daemon=True, name=f"enquete-{event_id}")
    _running[event_id] = th
    th.start()
    time.sleep(0.2)
    return {"status": "started"}


def latest(event_id: str) -> dict | None:
    r = db.q("SELECT * FROM investigations WHERE event_id=? ORDER BY started_at DESC LIMIT 1", (event_id,))
    if not r:
        return None
    inv = db.loads(r[0], "steps", "result")
    if inv["status"] == "running" and not (_running.get(event_id) and _running[event_id].is_alive()):
        started = datetime.fromisoformat(inv["started_at"].rstrip("Z"))
        if (datetime.utcnow() - started).total_seconds() > 1800:
            inv["status"] = "error"
            inv["error"] = "enquête interrompue (serveur redémarré)"
    return inv


def auto_candidates(limit=20) -> list[str]:
    """Événements importants publiés sans enquête : ce n'est pas un quota, c'est un seuil ; le budget du jour tranche."""
    return [r["id"] for r in db.q(
        "SELECT e.id FROM events e WHERE e.status='published' AND e.importance >= ? AND e.published_at >= datetime('now','-2 days') "
        "AND NOT EXISTS (SELECT 1 FROM investigations i WHERE i.event_id=e.id) ORDER BY e.importance DESC, e.published_at DESC LIMIT ?",
        (AUTO_MIN_IMPORTANCE, limit))]


def reverify(inv_id: str) -> dict:
    """Refait la vérification d'une enquête terminée avec les règles actuelles, sans nouvel appel au modèle :
    les preuves conservées servent de registre ; un constat rétrogradé est réexaminé comme fait (ou calcul s'il cite un calcul)."""
    inv = db.loads(db.q("SELECT * FROM investigations WHERE id=?", (inv_id,))[0], "result")
    r = inv["result"]
    ev = db.loads(db.q("SELECT * FROM events WHERE id=?", (inv["event_id"],))[0], "card", "figures", "sources")
    q = Inquiry(ev, inv_id)
    for pid, p in r["preuves"].items():
        q.proofs[pid] = {**p, **({"text": p["extrait"]} if p.get("extrait") else {})}
    constats = [{k: v for k, v in c.items() if k != "alerte"} for c in r["constats"]]
    for c, old in zip(constats, r["constats"]):
        if old.get("nature_initiale"):
            c["nature"] = old["nature_initiale"]
        elif old.get("alerte"):   # enquêtes antérieures à « nature_initiale » : un constat sans preuve était un raisonnement
            c["nature"] = ("calcul" if any(q.proofs.get(p, {}).get("kind") == "calcul" for p in c["preuves"]) else "fait") if c["preuves"] else "hypothese"
    chiffres = [{"libelle": f["label"], "preuve": f["id"]} for f in r["figures"]]
    mech = r.get("mechanism")
    rep = {"type": mech["type"], "why": mech["why"], "params_json": json.dumps(mech["params"])} if mech else {"type": "none", "why": "", "params_json": "{}"}
    new = verify(q, {"questions": r["questions"], "constats": constats, "conclusion": r["conclusion"], "manque_decisif": r["manque_decisif"],
                     "chiffres": chiffres, "representation": rep})
    db.x("UPDATE investigations SET result=? WHERE id=?", (json.dumps(new, ensure_ascii=False, default=str), inv_id))
    return new



CRITIQUE_SYSTEM = """Tu fais la contre-lecture d'une enquête financière, comme un associé qui relit avant publication. Tu reçois ses questions,
ses constats (chacun avec sa nature vérifiée par le Desk : fait, rapporté, calcul, hypothèse, non vérifié) et sa conclusion.
Révise la conclusion et les réponses aux questions : une affirmation qui ne découle pas des constats établis est retirée ou requalifiée.
En particulier, une conclusion causale tirée de comparables imparfaits (autre format, autre maturité, indice large, résidu de quelques
points de base) n'est pas établie : écris alors « rien ne permet de conclure » sur ce point, et dis ce qu'il faudrait pour trancher.
Ne rajoute aucun fait ni aucun chiffre ; garde les chiffres établis. Liste ce que tu retires et pourquoi.
""" 


def critique(inv_id: str) -> dict:
    """Contre-lecture d'une enquête terminée : réviser la conclusion, pas l'enrichir."""
    from veille.analyse import LIMITES
    from veille.config import ANALYSIS_MODEL
    from veille.llm import call
    inv = db.loads(db.q("SELECT * FROM investigations WHERE id=?", (inv_id,))[0], "result")
    r = inv["result"]
    s, a = {"type": "string"}, lambda t: {"type": "array", "items": t}
    o = lambda props, req: {"type": "object", "properties": props, "required": req, "additionalProperties": False}
    schema = o({"conclusion": s, "reponses": a(s), "statuts": a({"type": "string", "enum": ["répondue", "partielle", "sans réponse"]}),
                "retraits": a(o({"affirmation": s, "pourquoi": s}, ["affirmation", "pourquoi"]))}, ["conclusion", "reponses", "statuts", "retraits"])
    user = json.dumps({"questions": r["questions"], "constats": [{k: c.get(k) for k in ("question", "texte", "nature", "alerte")} for c in r["constats"]],
                       "conclusion": r["conclusion"], "manque_decisif": r["manque_decisif"]}, ensure_ascii=False)
    out = call(ANALYSIS_MODEL, CRITIQUE_SYSTEM + LIMITES, user, max_tokens=5000, purpose="enquete-critique", ref=inv_id, schema=schema, effort="medium")
    d = out["data"]
    for q, rep, st in zip(r["questions"], d["reponses"], d["statuts"]):
        q["reponse"], q["statut"] = rep, st
    r["conclusion_initiale"] = r.get("conclusion_initiale") or r["conclusion"]
    r["conclusion"], r["retraits"] = d["conclusion"], d["retraits"]
    db.x("UPDATE investigations SET result=? WHERE id=?", (json.dumps(r, ensure_ascii=False, default=str), inv_id))
    return {"inv": inv_id, "retraits": d["retraits"], "conclusion": d["conclusion"], "cost": out["cost"]}
