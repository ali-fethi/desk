"""Rédacteur en chef du Desk : de l'intelligence produite par les moteurs à une page conçue comme un tout.

Les moteurs (veille, analyse, données, enquête, mémoire) produisent des faits, des chiffres vérifiés, des calculs, des preuves, des
révisions. Rien de cela n'est affiché tel quel. Le rédacteur en chef :
- choisit l'idée centrale (ce que l'événement permet de comprendre, pas le fait lui-même) ;
- choisit le visuel qui la démontre, avec la bonne échelle, la bonne période et les annotations qui comptent ;
- compose les blocs utiles à CET événement (aucun gabarit, aucun nombre de sections imposé), sans répétition ni contradiction ;
- garde à chaque affirmation son statut (établi, calculé, rapporté, hypothèse, non démontré) et le statut de confirmation de l'événement ;
- laisse les traces techniques hors du contenu (elles restent accessibles dans les sources et l'atelier).

Garde-fous appliqués par le code après la composition :
- un chiffre nouveau n'entre que s'il est cité mot pour mot dans une source de l'événement (même vérification que l'analyse) ;
- tout nombre écrit dans la page doit correspondre à un chiffre vérifié ou calculé ; sinon une passe de correction, puis le passage est retiré ;
- un visuel n'est retenu que si ses séries existent ou si ses paramètres passent la validation du catalogue ;
- le statut « confirmé » exige une source primaire parmi les sources de l'événement.
La page est enregistrée dans events.page ; le rendu (web/src/design/EventPage.tsx) l'affiche avec l'identité du design d'origine.
"""
from __future__ import annotations

import json
import re

from veille import db
from veille.analyse import LIMITES, REPAIR_SYSTEM, _unsourced_numbers, compute, verify_figures_multi
from veille.catalog import CATALOG, REGLES, validate
from veille.config import ANALYSIS_MODEL
from veille.llm import call

from veille.lecture import GRILLES, HIERARCHIE, INFORMER_ENSEIGNER  # noqa: E402

PRINCIPES = """Principes de rédaction (ils expliquent la qualité des pages de référence ; ils ne sont pas un gabarit) :
1. Une idée centrale, en une phrase : pas le fait, mais ce qu'il signifie ou ce qu'il a de moins évident. Tout le reste la sert.
2. Le titre dit le fait et son sens (70 caractères au plus, au conditionnel si l'information n'est que rapportée). Le chapeau dit, en deux ou
   trois phrases, ce qui s'est passé et pourquoi ça compte : en trente secondes, le lecteur a compris.
3. Le visuel central DÉMONTRE l'idée centrale. Il est choisi pour ce qu'il fait comprendre : courbes cadrées sur la période qui compte
   (annotations datées), mécanisme manipulable quand une variable change le sens (prix d'une introduction, part apportée à une offre,
   choc de taux), chronologie quand l'enchaînement est l'information, chiffres clés quand rien ne se manipule utilement. La légende dit ce
   qu'il faut y voir ; « a_explorer » propose ce qu'on peut y manipuler et ce qu'on y observera (une phrase, pas une question de quiz).
4. Puis les blocs que l'événement justifie, et eux seuls : souvent deux à quatre, parfois un seul. Un concept financier s'explique par le
   cas, à l'endroit où le fait en a besoin (définition en une phrase, puis « ici » sur les chiffres du cas) : jamais un cours détaché. Une lecture discutable se présente avec ses appuis et son statut. Les acteurs, quand les
   gains et pertes diffèrent. Les inconnues, une seule fois, quand elles empêchent de conclure — avec ce qu'elles changeraient.
5. Corps court, profondeur à la demande : « approfondir » contient le développement, la nuance technique, le raisonnement complet.
6. Aucune répétition entre le chapeau et les blocs ; aucune contradiction avec les chiffres, leurs unités et leurs dates.
7. Rien d'interne dans le texte : pas de « chiffre non retrouvé », « lu par titre et chapeau », « révision », « contre-lecture », noms
   d'outils ou de séries techniques (DGS10 → « le rendement du Treasury à 10 ans »). Les sources, calculs et enquêtes restent accessibles
   à côté ; le texte, lui, parle du monde.
8. Un événement simple reçoit une page simple (profondeur « simple ») : titre, chapeau, un visuel ou les chiffres, au plus un bloc.
9. Chaque affirmation garde son statut ; si les éléments ne permettent pas de conclure, la page le dit clairement à l'endroit utile.
10. Les chiffres se lisent sans effort : unité claire, arrondi lisible (trois chiffres significatifs pour un montant), libellé explicite.
""" + INFORMER_ENSEIGNER + "\n\n" + HIERARCHIE + "\n\n" + GRILLES

SYSTEM = """Tu es le rédacteur en chef d'une publication d'intelligence financière de premier plan, et un excellent professeur. Ton lecteur a
une formation de banquier d'affaires et veut aller beaucoup plus loin. Tu reçois tout ce que la rédaction sait d'un événement : la carte de
l'analyste, les chiffres vérifiés (avec leur identifiant et leur nature), les sources (dont les données du Desk), l'enquête et l'histoire
suivie s'il y en a. Compose la page, en français, comme un tout.

""" + PRINCIPES + """

Exactitude :
- Un chiffre que tu écris est un chiffre fourni (identifiant fig…/calc…) ou un chiffre que tu ajoutes dans « nouveaux_chiffres » avec la
  citation EXACTE d'une source (numéro « source »), raw tel qu'écrit dans la citation. Unités : %, pb, $, M$, Md$, €, M€, Md€, £, M£, Md£,
  actions, M actions, Md actions, x, jours, ans, points, pts (points de pourcentage, pour l'écart entre deux parts ou marges), emplois,
  personnes (jamais d'unité vague ; un « trillion » s'écrit en Md$). Un calcul (écart, ratio, part, variation) se déclare dans « calculs » sur des identifiants.
- Les nouveaux chiffres ont pour identifiant « new0 », « new1 »… dans l'ordre ; les calculs « k0 », « k1 »…
- Tout nombre dérivé que tu écris (une part du capital, un multiple, un écart, une variation, une capitalisation) est déclaré dans
  « calculs » (op parmi somme, difference, ratio, part_pct, variation_pct, applique_pct ; inputs = identifiants), sinon il sera retiré :
  ex. « environ 6 % du capital » → {"label": "Part des actions offertes dans le capital", "op": "part_pct", "inputs": ["fig2", "new0"]}.
- Statut de l'événement (« statut ») : « confirmé » seulement si une source primaire le confirme ; « partiellement confirmé » quand le
  cadre est confirmé par une source primaire mais que l'information phare n'est que rapportée ; sinon « rapporté ». « statut_detail »
  dit en une phrase ce qui est confirmé, par quoi, et ce qui ne l'est pas — sans dire comment une source a été lue (accès payant, titre,
  chapeau, extrait) : seulement qui affirme quoi.
- Statuts dans « lecture » : établi, calculé, rapporté, hypothèse, non démontré.
""" + LIMITES + """

Visuels (« visuel_central » et blocs de type visuel) : « type » = series | mecanisme | chronologie | chiffres | aucun ; « params_json » :
- series : {{"series": [identifiants des données du Desk], "avant": jours, "apres": jours, "annotations": [{{"date": "AAAA-MM-JJ", "texte": "…"}}],
  "mesure": ["AAAA-MM-JJ", "AAAA-MM-JJ"] (facultatif : la variation à montrer d'emblée)} ;
- mecanisme : {{"type": un type du catalogue, et ses paramètres où chaque …_fig est un IDENTIFIANT de chiffre (ex. "fig0", "new1", "k0")}} ;
- chronologie : {{"etapes": [{{"date": "AAAA-MM-JJ", "texte": "…"}}]}} ;
- chiffres : {{"ids": [identifiants]}}.
Catalogue des mécanismes :
{catalog}

Blocs (« blocs ») : « type » = texte | concept | lecture | acteurs | inconnues | precedent | visuel ; « titre » court (phrase nominale, pas de
numérotation) ; « corps » : paragraphes courts ; « approfondir » : développement facultatif ; « items_json » selon le type :
- concept : {{"terme": "…", "definition": "…", "ici": "…"}} ;
- lecture : [{{"affirmation": "…", "statut": "établi|calculé|rapporté|hypothèse|non démontré", "appui": "…"}}] ;
- acteurs : [{{"acteur": "…", "position": "…", "enjeu": "…"}}] ;
- inconnues : [{{"manque": "…", "ce_que_ca_changerait": "…"}}] ;
- precedent : [{{"date": "…", "fait": "…", "ce_qui_eclaire": "…", "differences": "…", "source": "…"}}], UNIQUEMENT à partir de
  « precedents_verifies » (date, fait et source repris tels quels) ; les différences qui limitent l'analogie sont obligatoires. Sans
  précédent vérifié, pas de bloc precedent et aucune analogie historique dans le texte ;
- visuel : un visuel comme ci-dessus ({{"type": …, "legende": …, "params_json": …}}).
Un bloc concept ne répète pas sa définition dans « corps » : le corps, s'il existe, dit ce que le concept fait comprendre de plus
dans ce cas. Aucun bloc ne répète le chapeau.
« regles_applicables » : des règles de droit, exactes ; utilise-les telles quelles (seuils, conditions, références), sans les
présenter comme inconnues, et sans confondre la part non détenue par un acquéreur avec le flottant.
« rubrique » et « zone » : ceux de l'événement lui-même (la zone de l'acteur, pas celle du journal qui le rapporte).
Parcours d'apprentissage : chaque mécanisme interactif du Desk propose de lui-même des pistes de raisonnement (« Et si… ? ») dont
l'explication est calculée ; ton rôle est de choisir et d'assembler les blocs qui servent l'événement, pas d'écrire ces calculs. Assemble
selon la nature de l'événement, sans gabarit fixe :
- résultats : « resultats » (effet volume et effet marge, sur le résultat de la période et de la période comparable, avec des montants
  publiés) ; « modele_economique » quand la source publie le chiffre d'affaires par activité pour les deux périodes (ajoute ces MONTANTS
  dans « nouveaux_chiffres » avec leur citation exacte, et les marges par activité si elles sont publiées pour toutes) ; « lecture_inverse »
  si « valorisation_du_desk_disponible », pour raisonner sur la performance future que le prix suppose. Nomme chaque marge (brute,
  opérationnelle ; publiée ou ajustée) ;
- transaction : « transaction », et « comparables » quand des sociétés cotées comparables existent ;
- direction, gouvernance, choc sur une société cotée : « scenarios » et « lecture_inverse » si la valorisation est disponible,
  « precedent_compare » si un précédent est vérifié ;
- introduction en Bourse : « ipo » ; macro et taux : séries et données du Desk.
Un mécanisme par bloc « visuel », placé là où il sert le raisonnement ; deux ou trois au plus. Aucun texte ne présente comme chiffrée une
décomposition qui n'est pas calculée.
Mécanismes de valorisation (lecture_inverse, scenarios, comparables, precedent_compare) : choisis-les seulement quand l'événement pose
une question de valeur (que suppose le prix, que vaut l'entreprise selon les histoires possibles, l'écart avec les comparables tient-il,
le précédent ressemble-t-il vraiment) ; jamais par habitude. lecture_inverse et scenarios exigent « valorisation_du_desk_disponible » ;
precedent_compare exige un précédent de « precedents_verifies ». Les probabilités et écarts des scénarios sont tes hypothèses : dis-le.
« chiffres_cles » : deux à quatre identifiants, les chiffres qui portent l'idée centrale et l'analyse (prix et multiple payés,
valorisation au cours du jour, croissance, marge, montant en jeu), pas ceux que le visuel montre déjà, jamais un détail anecdotique
(âge d'un dirigeant, date, numéro d'article).
« pistes » : au plus trois sujets que le lecteur pourrait vouloir creuser avec le professeur, formulés comme des pistes d'analyse."""


def _schema():
    s, a = {"type": "string"}, lambda t: {"type": "array", "items": t}
    o = lambda props, req: {"type": "object", "properties": props, "required": req, "additionalProperties": False}
    visual = o({"type": {"type": "string", "enum": ["series", "mecanisme", "chronologie", "chiffres", "aucun"]}, "legende": s, "a_explorer": s, "params_json": s},
               ["type", "legende", "a_explorer", "params_json"])
    return o({
        "idee_centrale": s, "profondeur": {"type": "string", "enum": ["simple", "riche"]},
        "rubrique": {"type": "string", "enum": __import__("veille.analyse", fromlist=["DOMAINES"]).DOMAINES},
        "zone": {"type": "string", "enum": ["États-Unis", "Europe", "Golfe", "Asie", "Monde"]}, "chiffres_cles": a(s),
        "titre": s, "chapeau": s, "statut": {"type": "string", "enum": ["confirmé", "partiellement confirmé", "rapporté"]}, "statut_detail": s,
        "visuel_central": visual,
        "blocs": a(o({"type": {"type": "string", "enum": ["texte", "concept", "lecture", "acteurs", "inconnues", "precedent", "visuel"]}, "titre": s,
                      "corps": a(s), "approfondir": a(s), "items_json": s}, ["type", "titre", "corps", "approfondir", "items_json"])),
        "nouveaux_chiffres": a(o({"label": s, "raw": s, "value": {"type": "number"}, "unit": s, "period": s, "quote": s, "source": {"type": "integer"}},
                                 ["label", "raw", "value", "unit", "period", "quote", "source"])),
        "calculs": a(o({"label": s, "op": s, "inputs": a(s)}, ["label", "op", "inputs"])),
        "pistes": a(s)},
        ["idee_centrale", "profondeur", "rubrique", "zone", "chiffres_cles", "titre", "chapeau", "statut", "statut_detail", "visuel_central", "blocs", "nouveaux_chiffres", "calculs", "pistes"])


def _sources(ev) -> list[dict]:
    out = []
    for s in ev["sources"] or []:
        r = db.q("SELECT text FROM sources WHERE id=?", (s.get("id"),)) if s.get("id") else []
        out.append({**s, "text": r[0]["text"] if r else ""})
    return out


def _precedents(ev) -> list:
    """Précédents vérifiés (veille.precedents) pour les événements qui le justifient ; jamais bloquant."""
    try:
        from veille import precedents
        return precedents.find(ev["id"]) if precedents.wanted(ev) else []
    except Exception:
        return []


def _has_valo(ev) -> bool:
    """Les mécanismes lecture_inverse et scenarios n'ont de sens que si le Desk calcule la valorisation de la société."""
    try:
        from veille import cours
        v = cours.valuation(ev.get("company") or "", _valo_at(ev), search=False) if ev.get("company") else None
        return bool(v and v.get("ev") and v.get("ebitda", 0) > 0 and v.get("conversion"))
    except Exception:
        return False


def _context(ev, srcs) -> str:
    from veille.analyse import long_excerpt
    c = ev["card"]
    inv = db.q("SELECT result FROM investigations WHERE event_id=? AND status='done' ORDER BY started_at DESC LIMIT 1", (ev["id"],))
    inv = json.loads(inv[0]["result"]) if inv else None
    th = None
    try:
        from veille import histoires
        h = histoires.of_event(ev["id"])
        if h:
            t = histoires.thread(h["thread"]["id"])
            th = {"titre": t["title"], "comprehension": t["comprehension"], "hypotheses": t["hypotheses"],
                  "episodes": [{"date": e["at"][:10], "evenement": e.get("event_title"), "change": e["change"]} for e in t["entries"] if e["kind"] != "revision"]}
    except Exception:
        pass
    figs = [{"id": f["id"], "label": f["label"], "value": f["value"], "unit": f["unit"], "nature": f.get("nature") or ("calcul" if f.get("calc") else "verifie"),
             **({"formule": f["calc"]["formula"]} if f.get("calc") else {"citation": (f.get("quote") or "")[:160], "source": f.get("source_publisher")})} for f in ev["figures"]]
    blocks = []
    for i, s in enumerate(srcs):
        t = s["text"] or ""
        room = 30000 if s["role"] == "primaire" else 9000 if s["role"] == "donnees" else 6000
        t = long_excerpt(t, room) if len(t) > room else t
        blocks.append(f'<source n="{i}" role="{s.get("role")}" titre_source="{s.get("publisher")}" date="{s.get("published_at")}" lecture="{s.get("lu") or ""}">\n{t}\n</source>')
    payload = {"evenement": {"id": ev["id"], "date": ev["source_published_at"], "categorie": ev["category"], "domaine": ev.get("domain"),
                             "statut_sources": ev.get("statut") or "confirmé", "societe": ev.get("company")},
               "carte_de_l_analyste": {k: c.get(k) for k in ("headline", "dek", "points", "caveat", "angle", "comprendre", "raisonnement")},
               "chiffres": figs,
               "series_du_desk": (c.get("donnees") or {}).get("series", []),
               "enquete": {k: inv.get(k) for k in ("questions", "conclusion", "manque_decisif")} if inv else None,
               "regles_applicables": [REGLES[k] for k in REGLES if k == "controle" and (ev.get("domain") in ("fusions-acquisitions",) or ev["category"] in ("fusions et acquisitions", "opérations sur le capital"))],
               "histoire_suivie": th,
               "precedents_verifies": _precedents(ev),
               "valorisation_du_desk_disponible": _has_valo(ev)}
    return json.dumps(payload, ensure_ascii=False) + "\n\n" + "\n\n".join(blocks)


def _texts(page) -> list[tuple[str, str]]:
    """(chemin, texte) de tout ce qui s'affiche, pour le contrôle des nombres."""
    out = [("titre", page["titre"]), ("chapeau", page["chapeau"]), ("statut_detail", page["statut_detail"]),
           ("visuel_central.legende", page["visuel_central"].get("legende", "")), ("visuel_central.a_explorer", page["visuel_central"].get("a_explorer", ""))]
    for i, b in enumerate(page["blocs"]):
        out.append((f"blocs.{i}.titre", b["titre"]))
        out += [(f"blocs.{i}.corps.{j}", t) for j, t in enumerate(b["corps"])]
        out += [(f"blocs.{i}.approfondir.{j}", t) for j, t in enumerate(b["approfondir"])]
        for k, v in (b.get("items") or {}).items() if isinstance(b.get("items"), dict) else []:
            out.append((f"blocs.{i}.items.{k}", str(v)))
        for j, it in enumerate(b.get("items") if isinstance(b.get("items"), list) else []):
            for k, v in it.items():
                out.append((f"blocs.{i}.items.{j}.{k}", str(v)))
    return out


def _bad(text, figs) -> list[str]:
    return _unsourced_numbers({"headline": text, "dek": "", "points": [], "caveat": ""}, figs)


_ROW = re.compile(r"^\s*([A-Z][A-Za-z&,' /-]{1,40}?)\s*\|\s*\$?\s*([\d,]+(?:\.\d+)?)\s*\|\s*\$?\s*([\d,]+(?:\.\d+)?)\s*$")


def _statement_block(text: str, head: str, total: str) -> list[tuple[str, str, str, str]]:
    """Lignes « Libellé | période | période comparable » entre un titre (REVENUE:) et sa ligne de total, dans un tableau publié."""
    i = text.find(head)
    if i < 0:
        return []
    j = text.find(total, i)
    if j < 0 or j - i > 1500:
        return []
    rows = []
    for line in text[i + len(head):j].splitlines():
        m = _ROW.match(line)
        if m:
            rows.append((m.group(1).strip(), m.group(2), m.group(3), line.strip()))
    return rows


def _add_business_model(out: dict, ev: dict, srcs: list) -> None:
    """Modèle économique : quand le compte de résultat publié ventile le chiffre d'affaires (et le coût des ventes) par activité, le
    code lit ces lignes (citations exactes du tableau), calcule les marges brutes par activité et ajoute le bloc « modele_economique ».
    Rien n'est estimé : sans tableau ventilé, aucun bloc."""
    if ev.get("category") != "résultats et prévisions":
        return
    if any(((b.get("visuel") or {}).get("mechanism") or {}).get("type") == "modele_economique" for b in out["blocs"]):
        return
    prim = next((s for s in srcs if s.get("role") == "primaire" and s.get("text")), None)
    if not prim:
        return
    t = prim["text"]
    unit = "M$" if re.search(r"\(In millions", t) else None
    if not unit:
        return
    rev = _statement_block(t, "REVENUE:", "Total revenue")
    cos = {r[0]: r for r in _statement_block(t, "COST OF SALES:", "Total cost of sales")}
    if len(rev) < 2:
        return
    num = lambda x: float(x.replace(",", ""))
    figs, segs, base = out["figures"], [], len(out["figures"])
    nom_fr = {"Product": "Produits", "Products": "Produits", "Services": "Services", "Service": "Services"}
    for name, a, b, line in rev:
        lab = nom_fr.get(name, name)
        ids = []
        for val, raw, per in ((num(a), a, "période"), (num(b), b, "période comparable")):
            figs.append({"id": f"st{len(figs)}", "label": f"Chiffre d'affaires {lab.lower()}, {per}", "raw": raw, "value": val, "unit": unit, "period": per,
                         "quote": line, "source": 0, "verified": True, "nature": "verifie", "source_publisher": prim.get("publisher")})
            ids.append(len(figs) - 1)
        seg = {"nom": lab, "ca_fig": ids[0], "ca_prec_fig": ids[1]}
        c = cos.get(name)
        if c:
            mids = []
            for k, (rv, cv) in enumerate(((num(a), num(c[1])), (num(b), num(c[2])))):
                figs.append({"id": f"st{len(figs)}", "label": f"Marge brute {lab.lower()} (publiée), {'période' if k == 0 else 'période comparable'}",
                             "value": round((rv - cv) / rv * 100, 2), "unit": "%", "period": "", "quote": "", "raw": "", "verified": True,
                             "calc": {"op": "marge", "formula": f"({rv:,.0f} − {cv:,.0f}) ÷ {rv:,.0f}".replace(",", " "),
                                      "inputs": [{"label": f"Chiffre d'affaires {lab.lower()}", "value": rv, "unit": unit, "quote": line},
                                                 {"label": f"Coût des ventes {lab.lower()}", "value": cv, "unit": unit, "quote": c[3]}]}})
                mids.append(len(figs) - 1)
            seg.update(marge_fig=mids[0], marge_prec_fig=mids[1])
        segs.append(seg)
    mech, why = validate({"type": "modele_economique", "segments": segs, "why": ""}, figs)
    if not mech:
        del figs[base:]
        return
    names = " et ".join(x["nom"].lower() for x in segs)
    block = {"type": "visuel", "titre": f"Le modèle économique : {names}", "corps": [], "approfondir": [], "items_json": "",
             "visuel": {"type": "mecanisme", "legende": "", "a_explorer": "", "mechanism": mech}}
    pos = next((i for i, b in enumerate(out["blocs"]) if b["type"] in ("concept", "lecture")), None)
    out["blocs"].insert(pos + 1 if pos is not None else 0, block)   # après la notion qui l'introduit


def _valo_at(ev: dict) -> str:
    """Date d'information de la valorisation : celle de la source « Données du Desk » de l'événement."""
    d = next((x for x in ev.get("sources") or [] if x.get("role") == "donnees"), None)
    return (d or {}).get("published_at") or ev["source_published_at"]


def _enrich(mech: dict, ev: dict) -> dict | None:
    """Mécanismes de valorisation : ils n'existent que si les données existent (valorisation du Desk, comparables calculés, précédent
    vérifié). Sinon le visuel est retiré plutôt que montré vide ou alimenté par des chiffres inventés."""
    from veille import cours
    t, at = mech["type"], _valo_at(ev)
    if t in ("lecture_inverse", "scenarios"):
        v = cours.valuation(ev.get("company") or "", at, search=False) if ev.get("company") else None
        return mech if v and v.get("ev") and v.get("ebitda", 0) > 0 and v.get("conversion") else None
    if t == "comparables":
        own = cours.valuation(ev.get("company") or "", at, search=False) if ev.get("company") else None
        if not own or not own.get("ev_ebitda"):
            return None
        row = lambda n, v: {"nom": n, "ve_ebitda": v.get("ev_ebitda"), "croissance": v.get("ebitda_growth"),
                            "marge": (v["ebitda"] / v["revenue"]) if v.get("revenue") and v.get("ebitda") else None,
                            "conversion": v.get("conversion"), "seance": v["quote"]["session"], "source": v["source"]}
        data = [row(own["name"], own)]
        for n in mech["params"]["pairs"]:
            try:
                pv = cours.valuation(n, at)
            except Exception:
                pv = None
            if pv and pv.get("ev_ebitda"):
                data.append(row(pv["name"], pv))
        if len(data) < 2:
            return None
        mech["params"]["donnees"] = data
        return mech
    if t == "precedent_compare":
        prec = json.loads(db.q("SELECT precedents FROM events WHERE id=?", (ev["id"],))[0]["precedents"] or "[]")
        p = next((x for x in prec if x["date"][:7] == mech["params"]["precedent"][:7]), None)
        if not p:
            return None
        mech["params"]["verifie"] = {k: p[k] for k in ("date", "fait", "source", "url", "differences")}
        return mech
    return mech


def _resolve_visual(v: dict, idx: dict, figs: list, series_ok: set, ev: dict | None = None) -> dict | None:
    """Visuel validé et prêt à rendre (identifiants de chiffres → indices), ou None."""
    raw = v.get("params_json") or "{}"
    try:   # dans un bloc « visuel », items_json est lui-même du JSON : params_json y arrive souvent déjà décodé
        p = raw if isinstance(raw, dict) else json.loads(raw)
    except ValueError:
        return None
    t = v.get("type")
    base = {"type": t, "legende": v.get("legende", ""), "a_explorer": v.get("a_explorer", "")}
    if t == "series":
        ser = [x for x in p.get("series", []) if x in series_ok][:4]
        if not ser:
            return None
        ann = [a for a in p.get("annotations", []) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(a.get("date", "")))][:4]
        mes = p.get("mesure") if isinstance(p.get("mesure"), list) and len(p["mesure"]) == 2 else None
        return {**base, "series": ser, "avant": int(p.get("avant") or 45), "apres": int(p.get("apres") or 7), "annotations": ann, "mesure": mes}
    if t == "mecanisme":
        m = dict(p)
        for k, val in list(m.items()):
            if k.endswith("_fig"):
                if val not in idx:
                    return None
                m[k] = idx[val]
        if "items" in m:
            m["items"] = [{**i, "fig": idx.get(i.get("fig"), -1)} for i in m["items"]]
        mech, why = validate({**m, "why": v.get("legende", "")}, figs)
        if mech and ev is not None:
            mech = _enrich(mech, ev)
        return {**base, "mechanism": mech} if mech else None
    if t == "chronologie":
        et = [e for e in p.get("etapes", []) if re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", str(e.get("date", "")))][:10]
        return {**base, "etapes": et} if len(et) >= 2 else None
    if t == "chiffres":
        ids = [i for i in p.get("ids", []) if i in idx][:6]
        return {**base, "figs": [idx[i] for i in ids]} if ids else None
    return None


def compose(event_id: str, model: str = ANALYSIS_MODEL, effort: str = "high") -> dict:
    ev = db.loads(db.q("SELECT * FROM events WHERE id=?", (event_id,))[0], "card", "figures", "sources", "mechanism")
    srcs = _sources(ev)
    system = SYSTEM.replace("{{", "{").replace("}}", "}").replace("{catalog}", "\n".join(f"  * {k} : {v}" for k, v in CATALOG.items()))
    r = call(model, system, _context(ev, srcs), max_tokens=32000, purpose="veille-analyse", ref=event_id + ":page", schema=_schema(), effort=effort)
    page, cost = r["data"], r["cost"]
    # chiffres : ceux de l'analyse, ceux que le rédacteur a relevés (vérifiés mot pour mot), puis ses calculs
    figs = [dict(f, verified=True) for f in ev["figures"]]
    ids = [f["id"] for f in ev["figures"]]
    new = verify_figures_multi(page["nouveaux_chiffres"], srcs) if page["nouveaux_chiffres"] else []
    for j, f in enumerate(new):
        f["id"] = f"new{j}"
    figs += new
    ids += [f"new{j}" for j in range(len(new))]
    idx_all = {i: n for n, i in enumerate(ids)}
    calcs, _ = compute([{"label": c["label"], "op": c["op"], "inputs": [idx_all[i] for i in c["inputs"] if i in idx_all]}
                        for c in page["calculs"] if all(i in idx_all for i in c["inputs"])], figs)
    for j, c in enumerate(calcs):
        c["id"] = f"k{j}"
    figs += calcs
    kept = [f for f in figs if f.get("verified")]
    idx = {f["id"]: n for n, f in enumerate(kept)}
    # items des blocs
    for b in page["blocs"]:
        try:
            b["items"] = json.loads(b.pop("items_json") or "null")
        except ValueError:
            b["items"] = None
    # nombres : chaque nombre affiché correspond à un chiffre vérifié ou calculé ; sinon correction, puis retrait
    bad = [(p, t, _bad(t, kept)) for p, t in _texts(page)]
    bad = [x for x in bad if x[2]]
    if bad:
        fix = call(model, REPAIR_SYSTEM.replace("une carte d'événement financier", "des passages d'une page financière"),
                   json.dumps({"passages": [{"chemin": p, "texte": t, "nombres_non_sources": b} for p, t, b in bad],
                               "chiffres_verifies": [{"label": f["label"], "value": f["value"], "unit": f["unit"]} for f in kept]}, ensure_ascii=False),
                   max_tokens=6000, purpose="veille-analyse", ref=event_id + ":page-repair",
                   schema={"type": "object", "properties": {"passages": {"type": "array", "items": {"type": "object", "properties": {
                       "chemin": {"type": "string"}, "texte": {"type": "string"}}, "required": ["chemin", "texte"], "additionalProperties": False}}},
                       "required": ["passages"], "additionalProperties": False}, effort="low")
        cost += fix["cost"]
        for x in fix["data"]["passages"]:
            _set(page, x["chemin"], x["texte"])
    dropped = []
    for p, t in _texts(page):
        if _bad(t, kept):
            dropped.append(p)
            _set(page, p, None)
    if not page.get("chapeau"):   # le chapeau ne disparaît jamais : repli sur celui de l'analyste, déjà vérifié
        page["chapeau"] = ev["card"].get("dek") or ""
    if not page.get("titre"):
        page["titre"] = ev["card"].get("headline") or ev["title"]
    _clean(page)
    # statut de confirmation : « confirmé » exige une source primaire
    has_primary = any(s.get("role") == "primaire" for s in srcs)
    if not has_primary and page["statut"] != "rapporté":
        page["statut"] = "rapporté"
    series_ok = set((ev["card"].get("donnees") or {}).get("series", []))
    from veille.donnees import SERIES
    series_ok |= set(SERIES)
    vc = _resolve_visual(page["visuel_central"], idx, kept, series_ok, ev)
    for b in page["blocs"]:
        if b["type"] == "visuel" and isinstance(b.get("items"), dict):
            b["visuel"] = _resolve_visual(b["items"], idx, kept, series_ok, ev)
    page["blocs"] = [b for b in page["blocs"] if b["type"] != "visuel" or b.get("visuel")]
    out = {"version": 1, "idee_centrale": page["idee_centrale"], "profondeur": page["profondeur"], "rubrique": page.get("rubrique"), "zone": page.get("zone"),
           "chiffres_cles": [idx[i] for i in page.get("chiffres_cles", []) if i in idx][:4], "titre": page["titre"], "chapeau": page["chapeau"],
           "statut": page["statut"], "statut_detail": page["statut_detail"], "visuel": vc, "blocs": page["blocs"], "pistes": page["pistes"][:3],
           "figures": kept, "sources": _dedupe([{k: s.get(k) for k in ("role", "publisher", "url", "published_at", "lu", "niveau")} for s in srcs]),
           "retires": dropped, "chiffres_refuses": [{k: f.get(k) for k in ("label", "raw", "unit", "quote", "source")} for f in new if not f.get("verified")],
           "cost_usd": cost, "at": db.now()}
    try:   # résultats : le modèle économique, lu dans le compte de résultat publié, s'il ventile le chiffre d'affaires par activité
        _add_business_model(out, ev, srcs)
    except Exception:
        pass
    try:
        out = short_labels(out)
    except Exception:
        pass
    db.x("UPDATE events SET page=? WHERE id=?", (json.dumps(out, ensure_ascii=False, default=str), event_id))
    try:   # l'histoire suit : sa compréhension actuelle reprend les faits établis par la page (les épisodes passés restent datés)
        from veille import histoires
        h = histoires.of_event(event_id)
        if h:
            histoires.narrate(h["thread"]["id"])
    except Exception:
        pass
    if ev["status"] == "held" and (ev.get("reason") or "").startswith("chiffres sans citation"):
        # la carte de l'analyste avait un nombre non sourcé ; la page, elle, ne contient que des chiffres vérifiés : elle peut paraître
        db.x("UPDATE events SET status='published', published_at=COALESCE(published_at, ?) WHERE id=?", (db.now(), event_id))
    return out


def _dedupe(sources):
    """Une source par titre et par rôle (deux articles du même journal sur la même histoire s'affichent une fois)."""
    seen, out = set(), []
    for x in sources:
        k = (x.get("role"), (x.get("publisher") or "").split(" (")[0].strip().lower())
        if k in seen:
            continue
        seen.add(k)
        out.append(x)
    return out


def _set(page, path, value):
    parts = path.split(".")
    obj = page
    for k in parts[:-1]:
        obj = obj[int(k)] if isinstance(obj, list) else obj[k]
    last = parts[-1]
    if isinstance(obj, list):
        obj[int(last)] = value
    else:
        obj[last] = value


def _clean(page):
    for b in page["blocs"]:
        b["corps"] = [t for t in b["corps"] if t]
        b["approfondir"] = [t for t in b["approfondir"] if t]
        if isinstance(b.get("items"), list):
            b["items"] = [it for it in b["items"] if all(v is not None for v in it.values())]
    page["blocs"] = [b for b in page["blocs"] if b["corps"] or b.get("items") or b["type"] == "visuel"]
    for k in ("titre", "chapeau", "statut_detail"):
        page[k] = page.get(k) or ""


def simple_page(event_id: str) -> dict:
    """Page simple, sans appel de modèle (budget du jour atteint, ou composition impossible) : titre, chapeau, le mécanisme de l'analyste
    s'il existe, puis ses points en texte. Même rendu, mêmes garde-fous (le contenu vient de la carte déjà vérifiée)."""
    ev = db.loads(db.q("SELECT * FROM events WHERE id=?", (event_id,))[0], "card", "figures", "sources", "mechanism")
    c = ev["card"]
    figs = [dict(f, verified=True) for f in ev["figures"]]
    vis = None
    if ev.get("mechanism"):
        m = ev["mechanism"]
        if m["type"] == "series_chart":
            vis = {"type": "series", "legende": m.get("why", ""), "a_explorer": "", "series": m["params"]["series"], "avant": 60, "apres": 5,
                   "annotations": [], "mesure": None}
        else:
            vis = {"type": "mecanisme", "legende": m.get("why", ""), "a_explorer": "", "mechanism": m}
    elif figs:
        vis = {"type": "chiffres", "legende": "", "a_explorer": "", "figs": list(range(min(4, len(figs))))}
    blocs = [{"type": "texte", "titre": p["title"], "corps": [p["text"]], "approfondir": [], "items": None} for p in c.get("points") or []]
    has_primary = any(s.get("role") == "primaire" for s in ev["sources"] or [])
    out = {"version": 1, "idee_centrale": c.get("angle") or "", "profondeur": "simple", "titre": c["headline"], "chapeau": c["dek"],
           "statut": "confirmé" if has_primary else "rapporté", "statut_detail": "", "visuel": vis, "blocs": blocs, "pistes": (c.get("questions") or [])[:3],
           "figures": figs, "sources": _dedupe([{k: s.get(k) for k in ("role", "publisher", "url", "published_at", "lu", "niveau")} for s in ev["sources"] or []]),
           "retires": [], "cost_usd": 0.0, "at": db.now(), "simple": True}
    db.x("UPDATE events SET page=? WHERE id=?", (json.dumps(out, ensure_ascii=False, default=str), event_id))
    return out


def ensure_page(event_id: str, effort: str | None = None) -> dict:
    """Compose la page d'un événement ; en cas de budget atteint ou d'échec, une page simple (jamais de page vide).
    Effort : « medium » pour la composition automatique (veille), « high » quand Ali la déclenche (import, recomposition demandée)."""
    from veille.budget import ORIGIN, BudgetExceeded
    effort = effort or ("high" if ORIGIN.get() == "ali" else "medium")
    try:
        return compose(event_id, effort=effort)
    except BudgetExceeded:
        return simple_page(event_id)
    except Exception as e:
        p = simple_page(event_id)
        p["erreur_composition"] = f"{type(e).__name__}: {str(e)[:160]}"
        return p


SHORT_SYSTEM = """Pour chaque chiffre, donne un libellé court (40 caractères au plus) qui dit EXACTEMENT ce qu'il mesure et de qui il s'agit,
sans la valeur, sans abréviation obscure, en français. Le lecteur ne voit que le libellé et le nombre : il doit comprendre sans autre
contexte. Ex. « Variation du 2 ans sur une semaine (pb) » → « Treasury 2 ans, variation sur la semaine » ; « Participation d'EP Group au
capital et aux droits de vote » → « Part du capital détenue par EP Group » ; « Actions des deux investisseurs » (valeur des titres
détenus) → « Valeur des titres d'Altimeter et Atreides » ; « CA Nvidia, trimestre 2026 » → « Chiffre d'affaires Nvidia, T3 2026 »."""


def short_labels(page: dict) -> dict:
    """Libellés courts des chiffres clés (affichés dans des rangées étroites : accueil, en-tête de page), jamais tronqués."""
    ids = page.get("chiffres_cles") or []
    if not ids:
        return page
    items = [{"n": i, "libelle": page["figures"][i]["label"]} for i in ids if i < len(page["figures"])]
    from veille.config import TRIAGE_MODEL
    r = call(TRIAGE_MODEL, SHORT_SYSTEM, json.dumps(items, ensure_ascii=False), max_tokens=800, purpose="veille-analyse", ref="libelles-courts",
             schema={"type": "object", "properties": {"libelles": {"type": "array", "items": {"type": "object", "properties": {
                 "n": {"type": "integer"}, "court": {"type": "string"}}, "required": ["n", "court"], "additionalProperties": False}}},
                 "required": ["libelles"], "additionalProperties": False}, effort="low", thinking={"type": "disabled"})
    for x in r["data"]["libelles"]:
        if 0 <= x["n"] < len(page["figures"]) and x["court"].strip():
            c = x["court"].strip()
            page["figures"][x["n"]]["court"] = c   # jamais tronqué : la mise en page passe à la ligne
    return page
