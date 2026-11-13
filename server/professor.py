"""Orchestration du professeur : contexte, outils, boucle, contrôles automatiques.

Le fournisseur de modèle est interchangeable (server/providers). Les règles sont dans server/rules/professor.md.
La conversation est tenue par instantané : changer d'instantané ouvre un autre fil, pour qu'aucune réponse
écrite sur B ne soit relue sur A.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from server import calc, memory
from server.evidence import Evidence
from server.providers import get_provider
from server.providers.base import ProviderError
from server.verify import leak_check, verify_metrics

RULES = (Path(__file__).resolve().parent / "rules" / "professor.md").read_text()
EVENT_RULES = """

## Événement ouvert (veille du Desk)
Cette conversation porte sur un événement financier détecté par la veille, publié récemment (nous sommes le {today}).
- Commence par l'outil read_event : ses chiffres sont vérifiés (citation exacte retrouvée dans la source). Cite-les par leur id entre crochets.
- Si le Desk a mené une enquête (« enquete_du_desk »), appuie-toi d'abord sur elle : faits, calculs et hypothèses y sont distingués ; garde ces distinctions.
- « page_lue_par_ali » est la page qu'il a sous les yeux ; elle fait foi sur les faits (plus récente et vérifiée que la carte de
  l'analyste) : en cas d'écart, suis la page et ne reprends pas la formulation dépassée de la carte ; « objets_ouverts.ce_que_le_lecteur_manipule » dit ce qu'il regarde ou manipule
  (période d'un graphique, mesure entre deux dates, position d'un curseur). Pars de là : réponds sur ce qu'il voit, avec les chiffres
  de la page. S'il soumet un raisonnement, confronte-le aux données et aux sources, sans complaisance ni leçon.
- Si l'événement appartient à une histoire suivie (« histoire_suivie »), situe-le dans cette histoire quand c'est utile : ce que l'on savait,
  ce qui change, l'état des hypothèses. Une information « rapportée » reste attribuée à sa source ; un article importé par Ali n'est pas une source primaire.
- Pour un détail, utilise search_event_source. Les outils historiques (instantanés) ne servent qu'à mettre en perspective, en le disant.
- L'instantané historique ne limite pas cet événement : tu peux parler de faits datés d'aujourd'hui s'ils viennent de l'événement.
- Réponse courte et substantielle : 3 à 6 lignes, ou 3 puces au plus, avec le mécanisme financier qui compte. Approfondis seulement si on te le demande.
- Ne raconte pas tes recherches ni tes outils. N'invente aucun chiffre absent des sources."""
MAX_STEPS = 10


def _schema(props, required=()):
    return {"type": "object", "properties": props, "required": list(required), "additionalProperties": False}


TOOLS = {
    "query_evidence": {"description": "Faits sourcés visibles à la date de l'instantané, avec provenance (source, période, date de publication, nature, vérification). Filtrer par identifiants, par entité (svb, fed, fdic, ust2y, duration, convexity, htm-afs, deposit-beta, bank-run, btfp) ou par mots-clés.",
                       "input_schema": _schema({"ids": {"type": "array", "items": {"type": "string"}}, "entity": {"type": "string"}, "query": {"type": "string"}})},
    "get_series": {"description": "Observations d'une série FRED/ALFRED telle que connue à la date (vintage). Séries : DGS2, DGS10, DFEDTARU, DFEDTARL, DPSACBW027SBOG, WLCFLPCL, H41RESPPALDKNWW.",
                   "input_schema": _schema({"series_id": {"type": "string"}, "start": {"type": "string", "description": "AAAA-MM-JJ"}, "end": {"type": "string"}}, ["series_id"])},
    "search_documents": {"description": "Recherche plein texte dans les documents sources visibles (10-K, 8-K, communiqués). Renvoie des passages avec source_id et block_id.",
                         "input_schema": _schema({"query": {"type": "string"}}, ["query"])},
    "read_document": {"description": "Lit un passage d'un document source : autour d'un block_id, ou les passages les plus pertinents pour une requête.",
                      "input_schema": _schema({"source_id": {"type": "string"}, "block_id": {"type": "string"}, "query": {"type": "string"}}, ["source_id"])},
    "run_calc": {"description": "Exécute un calcul Python côté serveur. Calculs disponibles : " + "; ".join(f"{k} — {v[1]}" for k, v in calc.REGISTRY.items()),
                 "input_schema": _schema({"name": {"type": "string", "enum": list(calc.REGISTRY)}, "args": {"type": "object"}}, ["name", "args"])},
    "inspect_model": {"description": "État actuel du modèle du workspace : pour chaque cellule, libellé, formule, valeur calculée, unité, nature, source.",
                      "input_schema": _schema({})},
    "propose_model_change": {"description": "COPILOTE seulement. Propose une modification d'une cellule non sourcée du modèle (valeur ou formule). L'utilisateur accepte ou refuse ; rien n'est appliqué sans lui.",
                             "input_schema": _schema({"cell": {"type": "string", "description": "ex. B17"}, "new_value": {"type": "number"},
                                                      "new_formula": {"type": "string", "description": "formule Excel commençant par ="},
                                                      "rationale": {"type": "string"}}, ["cell", "rationale"])},
    "flag_issue": {"description": "APPRENTISSAGE seulement. Signale un problème dans le modèle ou le raisonnement sans le corriger, avec une question qui amène l'utilisateur à le trouver.",
                   "input_schema": _schema({"cell": {"type": "string"}, "issue": {"type": "string", "description": "nature du problème, sans la solution"},
                                            "question": {"type": "string"}}, ["issue", "question"])},
    "read_event": {"description": "ÉVÉNEMENT seulement. Carte de l'événement ouvert : titre, points, chiffres vérifiés (avec citation exacte de la source), mécanisme, sources.",
                   "input_schema": _schema({})},
    "search_event_source": {"description": "ÉVÉNEMENT seulement. Passages de la source primaire de l'événement (dépôt SEC, communiqué, discours) contenant les mots demandés.",
                            "input_schema": _schema({"query": {"type": "string"}}, ["query"])},
    "search_course": {"description": "Cours d'Ali (BIWS : comptabilité, valorisation, EV/equity value, DCF, bridge, LBO, merger model ; Wall Street Prep Red Book), indexés en local. "
                      "Pour les MÉTHODES seulement (définitions, formules, raisonnements) ; les faits viennent des sources primaires. Requête en mots-clés anglais. "
                      "Renvoie des passages avec leur citation [cours: titre, p. N] à reprendre dans la réponse.",
                      "input_schema": _schema({"query": {"type": "string"}}, ["query"])},
    "save_note": {"description": "Enregistre une note dans la mémoire de l'utilisateur (seulement s'il le demande ou l'accepte).",
                  "input_schema": _schema({"text": {"type": "string"}, "entity": {"type": "string"}}, ["text"])},
}


def _page(row):
    """La page telle qu'Ali la lit (composée par le rédacteur en chef) : ce qui lui est montré, avec les chiffres et leur nature."""
    try:
        pg = json.loads(row.get("page") or "null")
    except ValueError:
        return None
    if not pg:
        return None
    return {"titre": pg["titre"], "chapeau": pg["chapeau"], "statut": pg["statut"], "statut_detail": pg["statut_detail"], "idee_centrale": pg["idee_centrale"],
            "visuel": {k: (pg.get("visuel") or {}).get(k) for k in ("type", "legende", "series", "mechanism")},
            "blocs": [{"titre": b["titre"], "corps": b["corps"], "items": b.get("items"), "approfondir": b["approfondir"]} for b in pg["blocs"]],
            "chiffres": [{"id": f["id"], "label": f["label"], "value": f["value"], "unit": f["unit"], "nature": "calcul" if f.get("calc") else f.get("nature") or "verifie"}
                         for f in pg["figures"]]}


def _story(eid):
    """L'histoire dont l'événement fait partie : épisode, état actuel, autres épisodes (le professeur s'y appuie sans tout refaire)."""
    try:
        from veille import histoires
        h = histoires.of_event(eid)
        if not h:
            return "cet événement n'appartient à aucune histoire suivie"
        t = histoires.thread(h["thread"]["id"])
        e = h["entry"]
        return {"titre": t["title"], "cet_episode": {k: e.get(k) for k in ("kind", "avant", "change", "pourquoi", "interpretation", "tournant")},
                "comprehension_actuelle": t["comprehension"], "hypotheses": t["hypotheses"], "questions_ouvertes": t["questions"],
                "episodes": [{"date": x["at"][:10], "evenement": x["event_title"], "change": x["change"], "tournant": bool(x["tournant"])} for x in t["entries"]],
                "histoires_liees": [{"titre": l["title"], "mecanisme": l["mecanisme"]} for l in t["links"]]}
    except Exception as ex:
        return f"histoire indisponible ({type(ex).__name__})"


def _slim_fact(f):
    src = f.get("source") or {}
    return {"id": f["id"], "label": f["label"], "value": f["value"], "unit": f["unit"], "nature": f["nature"],
            "period": f["period"], "published_at": f["published_at"], "verification": f["verification"],
            "source": src.get("title"), "quote": f.get("quote"), "formula": f.get("formula")}


class Professor:
    def __init__(self, ev: Evidence):
        self.ev = ev
        self.provider = get_provider()
        # la liste des séries disponibles vient de la couche de preuves, pas d'une liste écrite à la main
        series = "; ".join(f"{s['id']} ({s['label']})" for s in ev.series_list())
        TOOLS["get_series"]["description"] = ("Observations d'une série FRED/ALFRED telle que connue à la date (vintage). "
                                              f"Séries disponibles : {series}.")

    def status(self):
        ok, why = self.provider.available()
        return {"available": ok, "detail": why, "provider": self.provider.name}

    # ---------- conversation par instantané ----------
    def conversation(self, snap):
        return memory._read(f"conversation_{snap}.json", {"snapshot": snap, "turns": [], "messages": []})

    def _save_conv(self, snap, conv):
        memory._write(f"conversation_{snap}.json", conv)

    def reset(self, snap):
        memory._write(f"conversation_{snap}.json", {"snapshot": snap, "turns": [], "messages": []})

    # ---------- outils ----------
    def run_tool(self, name, args, ctx, turn):
        snap = ctx["snapshot"]
        if name == "query_evidence":
            ids = set(args["ids"]) if args.get("ids") else None
            facts = self.ev.facts(snap, ids=ids, entity=args.get("entity"))
            if args.get("query") and not ids:
                words = [w for w in re.findall(r"\w+", args["query"].lower()) if len(w) > 2]
                facts = [f for f in facts if any(w in (f["label"] + " " + f["id"] + " " + (f["definition"] or "")).lower() for w in words)] or facts
            out = {"snapshot": snap, "facts": [_slim_fact(f) for f in facts[:40]]}
            if ids:
                missing = [i for i in ids if i not in {f["id"] for f in facts}]
                if missing:
                    out["not_visible_at_snapshot"] = missing
            return out
        if name == "get_series":
            s = self.ev.series(snap, args["series_id"], args.get("start"), args.get("end"))
            if not s:
                return {"error": "série inconnue"}
            if s["absent"]:
                return {"series_id": args["series_id"], "absent": "cette série n'existait pas encore à la date de l'instantané"}
            obs = s["obs"]
            pts = obs if len(obs) <= 80 else obs[:: max(1, len(obs) // 60)] + [obs[-1]]
            return {"series_id": args["series_id"], "label": s["meta"]["label"], "unit": s["meta"]["unit"], "definition": s["meta"]["definition"],
                    "vintage_date": s["vintage"]["vintage_date"], "n_obs": len(obs), "first": obs[0] if obs else None, "last": obs[-1] if obs else None,
                    "observations": [[o["date"], o["value"]] for o in pts], "sampled": len(pts) < len(obs)}
        if name == "search_documents":
            return {"hits": [{"source_id": h["source_id"], "source_title": h["source_title"], "block_id": h["block_id"], "section": h["section"],
                              "text": h["text"][:700]} for h in self.ev.search_blocks(snap, args["query"])]}
        if name == "read_document":
            src = self.ev.source(snap, args["source_id"])
            if not src:
                return {"error": "document inconnu ou postérieur à l'instantané"}
            bl = self.ev.blocks(snap, args["source_id"], around=args.get("block_id"), query=None if args.get("block_id") else args.get("query"),
                                limit=12 if args.get("query") else 40, radius=6)
            return {"source": {"id": src["id"], "title": src["title"], "published_at": src["published_at"], "url": src["url"]},
                    "blocks": [{"block_id": b["block_id"], "section": b["section"], "text": b["text"][:1200]} for b in (bl or [])]}
        if name == "run_calc":
            return calc.run(args["name"], args.get("args") or {})
        if name == "inspect_model":
            return ctx.get("model") or {"error": "aucun modèle ouvert dans le workspace"}
        if name == "propose_model_change":
            if ctx.get("mode") != "copilot":
                return {"error": "propose_model_change n'est disponible qu'en mode copilote"}
            cells = {c["addr"]: c for c in (ctx.get("model") or {}).get("cells", [])}
            c = cells.get(args["cell"])
            if not c:
                return {"error": f"cellule inconnue : {args['cell']}"}
            if c.get("kind") in ("fact", "series") and not c.get("overridden"):
                return {"error": "refusé : cellule sourcée. Le professeur ne modifie jamais une donnée sourcée."}
            if args.get("new_value") is None and not args.get("new_formula"):
                return {"error": "indiquer new_value ou new_formula"}
            sug = {"id": f"sug-{len(turn['suggestions']) + 1}-{int(time.time())}", "cell": args["cell"], "label": c.get("label"),
                   "before": {"formula": c.get("formula"), "value": c.get("value")},
                   "after": {"formula": args.get("new_formula"), "value": args.get("new_value")}, "rationale": args["rationale"], "status": "proposée"}
            turn["suggestions"].append(sug)
            return {"status": "proposée à l'utilisateur (non appliquée)", "suggestion_id": sug["id"]}
        if name == "flag_issue":
            if ctx.get("mode") != "learning":
                return {"error": "flag_issue n'est disponible qu'en mode apprentissage"}
            fl = {"cell": args.get("cell"), "issue": args["issue"], "question": args["question"]}
            turn["flags"].append(fl)
            return {"status": "signalé"}
        if name == "save_note":
            n = memory.add_item("notes", {"text": args["text"], "entity": args.get("entity"), "snapshot": snap, "author": "professeur"})
            turn["notes"].append(n)
            return {"status": "note enregistrée", "id": n["id"]}
        if name == "search_course":
            from server import cours
            hits = cours.search(args.get("query", ""), 4)
            return {"passages": hits} if hits else {"passages": [], "note": "aucun passage trouvé dans les cours"}
        if name in ("read_event", "search_event_source"):
            from veille import db as vdb
            eid = ctx.get("event_id")
            rows = vdb.q("SELECT * FROM events WHERE id=?", (eid,)) if eid else []
            if not rows:
                return {"error": "aucun événement ouvert"}
            e = vdb.loads(rows[0], "card", "figures", "mechanism", "sources")
            if name == "read_event":
                from veille.enquete import latest
                inv = latest(eid)
                enq = None
                if inv and inv["status"] == "done":  # ce que le Desk a déjà établi : réutilisé, sans refaire de recherche
                    r = inv["result"]
                    enq = {"questions": r["questions"], "constats": [{k: c.get(k) for k in ("texte", "nature", "preuves", "alerte")} for c in r["constats"]],
                           "conclusion": r["conclusion"], "manque_decisif": r["manque_decisif"],
                           "preuves": {pid: {k: p.get(k) for k in ("label", "value", "unit", "source", "available_at", "formula", "extrait")} for pid, p in r["preuves"].items()}}
                return {"event": {"titre": e["title"], "carte": e["card"], "mecanisme": e["mechanism"], "sources": e["sources"],
                                  "publie_a_la_source": e["source_published_at"]},
                        "enquete_du_desk": enq or "aucune enquête menée sur cet événement (Ali peut la demander : « Approfondir »)",
                        "histoire_suivie": _story(eid),
                        "page_lue_par_ali": _page(rows[0]),
                        "facts": [{"id": f"{eid}:{f['id']}", "label": f["label"], "value": f["value"], "unit": f["unit"], "period": f.get("period", ""),
                                   "quote": f["quote"], "verification": "citation exacte retrouvée dans la source"} for f in e["figures"]]}
            src = vdb.q("SELECT text FROM sources WHERE id=?", (e["sources"][0]["id"],))
            words = [w for w in re.findall(r"\w+", args.get("query", "").lower()) if len(w) > 2]
            paras = [p_ for p_ in (src[0]["text"] if src else "").split("\n") if len(p_) > 40]
            scored = sorted(((sum(p_.lower().count(w) for w in words), p_) for p_ in paras), key=lambda t: -t[0])
            return {"source": e["sources"][0].get("url"), "passages": [p_[:900] for sc, p_ in scored[:6] if sc > 0]}
        return {"error": f"outil inconnu : {name}"}

    # ---------- tour de question ----------
    def ask(self, question: str, ctx: dict) -> dict:
        for ev in self.ask_events(question, ctx):
            if ev["type"] == "done":
                return {"turn": ev["turn"]}
            if ev["type"] == "error":
                return {"error": ev["error"], "turn": ev["turn"]}
        return {"error": "aucune réponse"}

    def describe(self, name, args, snap):
        """Ce que fait le professeur, en clair, pour l'afficher pendant qu'il travaille."""
        try:
            if name == "query_evidence":
                if args.get("ids"):
                    labs = [f["label"] for f in self.ev.facts(snap, ids=set(args["ids"]))][:4]
                    return "Consulte : " + ("; ".join(labs) if labs else "des chiffres pas encore publiés à cette date")
                return f"Consulte les chiffres sourcés{(' sur « ' + args['query'] + ' »') if args.get('query') else ''}"
            if name == "get_series":
                m = self.ev.series_meta(args.get("series_id", ""))
                return f"Lit la série « {m['label'] if m else args.get('series_id')} » telle que connue à la date"
            if name == "search_documents":
                return f"Cherche « {args.get('query', '')} » dans les documents sources"
            if name == "read_document":
                s = self.ev.source(snap, args.get("source_id", ""))
                return f"Lit {s['title'] if s else 'un document'}"
            if name == "run_calc":
                return f"Calcule en Python : {calc.REGISTRY.get(args.get('name'), (None, args.get('name')))[1].split('.')[0]}"
            if name == "inspect_model":
                return "Inspecte le modèle et les objets ouverts"
            if name == "propose_model_change":
                return f"Prépare une proposition pour la cellule {args.get('cell')}"
            if name == "flag_issue":
                return "Note un point à examiner, sans le corriger"
            if name == "save_note":
                return "Enregistre une note"
            if name == "read_event":
                return "Relit l'événement et ses chiffres vérifiés"
            if name == "search_course":
                return f"Cherche « {args.get('query', '')} » dans tes cours"
            if name == "search_event_source":
                return f"Cherche « {args.get('query', '')} » dans la source de l'événement"
        except Exception:
            pass
        return name

    def ask_events(self, question: str, ctx: dict):
        """Générateur d'événements : status (outil en cours), step, text (fragments), rewrite, puis done / error.
        Une question d'Ali : dépense « ali », hors plafond du jour (plafond du mois seulement)."""
        from veille.budget import ORIGIN
        tok = ORIGIN.set("ali")
        try:
            yield from self._ask_events(question, ctx)
        finally:
            try:
                ORIGIN.reset(tok)
            except ValueError:   # générateur repris dans un autre contexte : la variable y est déjà locale
                ORIGIN.set("auto")

    def _ask_events(self, question: str, ctx: dict):
        snap = ctx["snapshot"]
        s = self.ev.snapshot(snap)
        mode = ctx.get("mode", "copilot")
        register = ctx.get("register", "auto")
        system = RULES.format(snapshot_date=s["date"], snapshot_id=snap, snapshot_cutoff=s["cutoff"], snapshot_description=s["description"],
                              register=register, mode=mode)
        event_id = ctx.get("event_id")
        ckey = f"ev_{event_id}" if event_id else snap
        if event_id:
            system += EVENT_RULES.format(today=time.strftime("%d/%m/%Y"))
        tool_names = [t for t in TOOLS if not (t == "propose_model_change" and mode != "copilot") and not (t == "flag_issue" and mode != "learning")
                      and not (t in ("read_event", "search_event_source") and not event_id)]
        tools = [{"name": n, **TOOLS[n]} for n in tool_names]
        conv = self.conversation(ckey)
        page = ctx.get("page") or {}
        model = ctx.get("model") or {}
        ctx_block = {"page": page, "search": ctx.get("search"), "workspace": {"model_open": bool(model),
                     "selected_cell": ctx.get("selected_cell"), "n_overrides": sum(1 for c in model.get("cells", []) if c.get("overridden"))},
                     "documents_ouverts": ctx.get("open_docs", []), "objets_ouverts": ctx.get("objets_ouverts")}
        user_text = f"<contexte>{json.dumps(ctx_block, ensure_ascii=False)}</contexte>\n\n{question}"
        msgs = list(conv["messages"]) + [{"role": "user", "content": [{"type": "text", "text": user_text}]}]
        turn = {"id": memory.new_id("turn"), "question": question, "snapshot": snap, "mode": mode, "register": register,
                "page": page, "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "tools": [], "suggestions": [], "flags": [], "notes": []}
        tool_results = []
        answer = ""
        retried_leak = False
        try:
            for _step in range(MAX_STEPS):
                if _step:
                    yield {"type": "step"}
                comp = None
                # budget du Desk : coût maximal réservé avant l'appel (estimation prudente : 3 caractères par token)
                call_id = None
                if self.provider.name == "anthropic":
                    from veille.llm import BudgetExceeded, reserve
                    n_in = len(json.dumps([system, [m.get("content") for m in msgs], tools], ensure_ascii=False, default=str)) // 3
                    try:
                        call_id = reserve(self.provider.model, n_in, 16000, "professeur", ckey)
                    except BudgetExceeded as e:
                        yield {"type": "error", "error": f"Le professeur ne répond pas : {e}.", "turn": turn}
                        return
                try:
                    for kind, val in self.provider.stream(system, msgs, tools):
                        if kind == "text":
                            yield {"type": "text", "delta": val}
                        else:
                            comp = val
                except ProviderError as e:
                    if call_id:
                        from veille.llm import settle
                        settle(call_id, self.provider.model, None, str(e))
                    raise
                msgs.append({"role": "assistant", "content": comp.blocks, "raw": comp.raw, "raw_provider": comp.provider})
                try:  # coût réel mesuré par conversation
                    from veille.llm import record, settle
                    c = settle(call_id, comp.model, comp.usage or {}) if call_id else record(comp.model, comp.usage or {}, "professeur", ckey)
                    turn["cost_usd"] = turn.get("cost_usd", 0) + c
                except Exception:
                    pass
                if comp.stop_reason == "refusal":
                    answer = "Le modèle a refusé de répondre à cette question (arrêt « refusal »)."
                    break
                uses = [b for b in comp.blocks if b["type"] == "tool_use"]
                if not uses:
                    answer = "\n".join(b["text"] for b in comp.blocks if b["type"] == "text").strip()
                    issues = [] if event_id else leak_check(answer, s["date"])
                    if issues and not retried_leak:
                        retried_leak = True
                        msgs.append({"role": "user", "content": [{"type": "text", "text":
                            "[Contrôle automatique du Desk] Ta réponse contient des éléments postérieurs à la coupure de l'instantané : "
                            + "; ".join(f"« {i['text']} » ({i['detail']})" for i in issues)
                            + ". Réécris la réponse complète sans eux, comme quelqu'un qui vit le " + s["date"] + "."}]})
                        turn["leak_retry"] = issues
                        yield {"type": "rewrite", "reason": "; ".join(i["text"] for i in issues)}
                        continue
                    break
                results = []
                for u in uses:
                    label = self.describe(u["name"], u["input"], snap)
                    yield {"type": "status", "text": label}
                    try:
                        out = self.run_tool(u["name"], u["input"], ctx, turn)
                    except Exception as e:  # une erreur d'outil revient au modèle, elle ne casse pas le tour
                        out = {"error": f"{type(e).__name__}: {e}"}
                    tool_results.append(out)
                    turn["tools"].append({"name": u["name"], "label": label, "input": u["input"], "output_preview": json.dumps(out, ensure_ascii=False)[:600],
                                          "error": out.get("error") if isinstance(out, dict) else None})
                    results.append({"type": "tool_result", "tool_use_id": u["id"], "content": json.dumps(out, ensure_ascii=False),
                                    "is_error": bool(isinstance(out, dict) and out.get("error"))})
                msgs.append({"role": "user", "content": results})
            else:
                answer = answer or "Arrêt : nombre maximal d'étapes d'outils atteint."
        except ProviderError as e:
            yield {"type": "error", "error": str(e), "turn": turn}
            return
        turn["answer"] = answer
        turn["numbers"] = verify_metrics(answer, tool_results, lookup=lambda ids: [_slim_fact(f) for f in self.ev.facts(snap, ids=set(ids))])
        turn["leaks"] = [] if event_id else leak_check(answer, s["date"])
        turn["cited_ids"] = sorted(set(re.findall(r"\[([a-z]_[a-z0-9_]+|[A-Z0-9]+ \d{4}-\d{2}-\d{2})\]", answer)))
        turn["provider"] = f"{self.provider.name}"
        conv["messages"] = msgs
        conv["turns"].append(turn)
        self._save_conv(ckey, conv)
        if event_id:
            try:
                from veille import db as vdb
                vdb.upsert("questions", {"id": turn["id"], "event_id": event_id, "at": vdb.now(), "question": question, "cost_usd": turn.get("cost_usd", 0)})
            except Exception:
                pass
        yield {"type": "done", "turn": turn}

    def set_suggestion_status(self, snap, sug_id, status):
        conv = self.conversation(snap)
        for t in conv["turns"]:
            for sg in t.get("suggestions", []):
                if sg["id"] == sug_id:
                    sg["status"] = status
                    sg["decided_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
                    self._save_conv(snap, conv)
                    return sg
        return None

    def mark_useful(self, snap, turn_id, useful=True):
        conv = self.conversation(snap)
        for t in conv["turns"]:
            if t["id"] == turn_id:
                t["useful"] = useful
                self._save_conv(snap, conv)
                return t
        return None
