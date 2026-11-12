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
    "save_note": {"description": "Enregistre une note dans la mémoire de l'utilisateur (seulement s'il le demande ou l'accepte).",
                  "input_schema": _schema({"text": {"type": "string"}, "entity": {"type": "string"}}, ["text"])},
}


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
        except Exception:
            pass
        return name

    def ask_events(self, question: str, ctx: dict):
        """Générateur d'événements : status (outil en cours), step, text (fragments), rewrite, puis done / error."""
        snap = ctx["snapshot"]
        s = self.ev.snapshot(snap)
        mode = ctx.get("mode", "copilot")
        register = ctx.get("register", "auto")
        system = RULES.format(snapshot_date=s["date"], snapshot_id=snap, snapshot_cutoff=s["cutoff"], snapshot_description=s["description"],
                              register=register, mode=mode)
        tool_names = [t for t in TOOLS if not (t == "propose_model_change" and mode != "copilot") and not (t == "flag_issue" and mode != "learning")]
        tools = [{"name": n, **TOOLS[n]} for n in tool_names]
        conv = self.conversation(snap)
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
                for kind, val in self.provider.stream(system, msgs, tools):
                    if kind == "text":
                        yield {"type": "text", "delta": val}
                    else:
                        comp = val
                msgs.append({"role": "assistant", "content": comp.blocks, "raw": comp.raw, "raw_provider": comp.provider})
                if comp.stop_reason == "refusal":
                    answer = "Le modèle a refusé de répondre à cette question (arrêt « refusal »)."
                    break
                uses = [b for b in comp.blocks if b["type"] == "tool_use"]
                if not uses:
                    answer = "\n".join(b["text"] for b in comp.blocks if b["type"] == "text").strip()
                    issues = leak_check(answer, s["date"])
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
        turn["numbers"] = verify_metrics(answer, tool_results)
        turn["leaks"] = leak_check(answer, s["date"])
        turn["cited_ids"] = sorted(set(re.findall(r"\[([a-z]_[a-z0-9_]+|[A-Z0-9]+ \d{4}-\d{2}-\d{2})\]", answer)))
        turn["provider"] = f"{self.provider.name}"
        conv["messages"] = msgs
        conv["turns"].append(turn)
        self._save_conv(snap, conv)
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
