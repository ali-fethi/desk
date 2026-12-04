"""API locale du Desk (FastAPI). Toute route de données exige `as_of` (instantané)."""
from __future__ import annotations

import os
import re
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

from fastapi import Body, FastAPI, HTTPException, Query  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from server import calc, export_xlsx, memory, model_template  # noqa: E402
from server.evidence import NATURES, VERIFICATION, Evidence  # noqa: E402
from server.professor import Professor  # noqa: E402

app = FastAPI(title="Desk V0")
ev = Evidence()
prof = Professor(ev)

# ---------------- veille (événements détectés, mémoire, qualité) ----------------
from veille.api import live as _veille_live, router as _veille_router  # noqa: E402

app.include_router(_veille_router)
app.include_router(_veille_live)
if os.environ.get("DESK_VEILLE_AUTO", "1") == "1":
    from veille.run import scheduler as _veille_scheduler  # noqa: E402
    _veille_scheduler()


def snap_or_404(as_of):
    if as_of not in ev.snaps:
        raise HTTPException(400, f"instantané inconnu : {as_of}")
    return as_of


# ---------------- méta ----------------
@app.get("/api/meta")
def meta():
    return {"snapshots": ev.snapshots(), "natures": NATURES, "verification": VERIFICATION, "professor": prof.status(),
            "series": ev.series_list(), "limits": limits()}


def limits():
    p = ROOT / "docs" / "LIMITES.md"
    if not p.exists():
        return []
    return [l[2:].strip() for l in p.read_text().splitlines() if l.startswith("- ")]


# ---------------- couche de preuves ----------------
@app.get("/api/feed")
def feed(as_of: str):
    snap_or_404(as_of)
    return {"events": ev.events(as_of)}


@app.get("/api/entities")
def entities(as_of: str):
    snap_or_404(as_of)
    return {"entities": ev.entities(as_of)}


@app.get("/api/entity/{eid}")
def entity(eid: str, as_of: str):
    snap_or_404(as_of)
    e = ev.entity(as_of, eid)
    if not e:
        raise HTTPException(404, "entité inconnue ou pas encore visible à cette date")
    e["hidden_facts_info"] = [{"id": f, "visible_from": ev.fact_exists_later(f)} for f in e["hidden_facts"]]
    return e


@app.get("/api/facts")
def facts(as_of: str, ids: str = "", entity: str = ""):
    snap_or_404(as_of)
    return {"facts": ev.facts(as_of, ids=set(ids.split(",")) if ids else None, entity=entity or None)}


@app.get("/api/fact/{fid}")
def fact(fid: str, as_of: str):
    snap_or_404(as_of)
    if fid.startswith("s:"):
        _, sid, *d = fid.split(":")
        p = ev.series_point(as_of, sid, d[0] if d and d[0] != "last" else None)
        if not p:
            raise HTTPException(404, "série absente à cette date")
        return p
    f = ev.fact(as_of, fid)
    if not f:
        later = ev.fact_exists_later(fid)
        raise HTTPException(404, f"non disponible à cette date" + (f" (publié le {later[:10]})" if later and False else ""))
    return f


@app.get("/api/labels")
def labels(as_of: str):
    """Libellés lisibles pour remplacer tout identifiant technique à l'écran (faits, séries, documents)."""
    snap_or_404(as_of)
    out = {f["id"]: {"label": f["label"], "unit": f["unit"], "nature": f["nature"]} for f in ev.facts(as_of)}
    for s in ev.series_list(as_of):
        out[s["id"]] = {"label": s["label"], "unit": s["unit"], "nature": "original"}
    for s in ev.sources(as_of):
        out[s["id"]] = {"label": s["title"], "nature": "original"}
    return out


@app.get("/api/series/{sid}")
def series(sid: str, as_of: str, start: str = "", end: str = ""):
    snap_or_404(as_of)
    s = ev.series(as_of, sid, start or None, end or None)
    if not s:
        raise HTTPException(404, "série inconnue")
    return s


@app.get("/api/sources")
def sources(as_of: str):
    snap_or_404(as_of)
    return {"sources": ev.sources(as_of)}


@app.get("/api/doc/{sid}")
def doc(sid: str, as_of: str, start: int = 0, limit: int = 400, around: str = ""):
    snap_or_404(as_of)
    s = ev.source(as_of, sid)
    if not s:
        raise HTTPException(404, "document inconnu ou postérieur à l'instantané")
    return {"source": s, "sections": ev.sections(as_of, sid), "blocks": ev.blocks(as_of, sid, start=start, limit=limit, around=around or None, radius=150)}


@app.get("/api/search")
def search(as_of: str, q: str = ""):
    snap_or_404(as_of)
    out = {"results": ev.search(as_of, q)}
    if len(q) > 3:
        out["passages"] = [{k: h[k] for k in ("source_id", "source_title", "block_id", "section")} | {"text": h["text"][:300]}
                           for h in ev.search_blocks(as_of, q, limit=6)]
    return out


@app.get("/api/diff")
def diff(from_: str = Query(alias="from"), to: str = ""):
    return ev.diff(snap_or_404(from_), snap_or_404(to))


# ---------------- modèle ----------------
@app.get("/api/model/template")
def template():
    return model_template.template()


@app.post("/api/model/export")
def export(model: dict = Body(...)):
    data = export_xlsx.build(model)
    snap = model.get("snapshot", {}).get("id", "X")
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="desk_modele_SVB_{snap}.xlsx"'})


@app.get("/api/model/export")
def export_get(as_of: str):
    """Export direct depuis l'état enregistré (hypothèses de workspace.json), sans passer par l'interface."""
    snap_or_404(as_of)
    s = ev.snapshot(as_of)
    m = model_template.build(ev, as_of, memory.get_workspace().get("overrides", {}))
    m["snapshot"] = {"id": as_of, "label": s["label"], "cutoff": s["cutoff"]}
    return export(m)


@app.post("/api/calc")
def run_calc(body: dict = Body(...)):
    return calc.run(body.get("name", ""), body.get("args") or {})


@app.get("/api/workspace")
def get_ws():
    return memory.get_workspace()


@app.put("/api/workspace")
def put_ws(ws: dict = Body(...)):
    return memory.save_workspace(ws)


# ---------------- professeur ----------------
@app.get("/api/professor/status")
def prof_status():
    return prof.status()


@app.get("/api/professor/conversation")
def prof_conv(as_of: str, event: str = ""):
    snap_or_404(as_of)
    c = prof.conversation(f"ev_{event}" if event else as_of)
    return {"snapshot": as_of, "event": event or None, "turns": c["turns"]}


@app.post("/api/professor/ask")
def prof_ask(body: dict = Body(...)):
    ctx = body.get("context") or {}
    snap_or_404(ctx.get("snapshot", ""))
    q = (body.get("question") or "").strip()
    if not q:
        raise HTTPException(400, "question vide")
    res = prof.ask(q, ctx)
    if "error" in res:
        return JSONResponse(res, status_code=503)
    return res


@app.post("/api/professor/ask_stream")
def prof_ask_stream(body: dict = Body(...)):
    """Même chose que /ask, en flux (SSE) : ce que fait le professeur, puis son texte au fil de l'eau."""
    import json as _json
    from fastapi.responses import StreamingResponse
    ctx = body.get("context") or {}
    snap_or_404(ctx.get("snapshot", ""))
    q = (body.get("question") or "").strip()
    if not q:
        raise HTTPException(400, "question vide")

    def gen():
        try:
            for ev_ in prof.ask_events(q, ctx):
                yield "data: " + _json.dumps(ev_, ensure_ascii=False) + "\n\n"
        except Exception as e:  # remonter l'erreur au client plutôt que couper le flux en silence
            yield "data: " + _json.dumps({"type": "error", "error": f"{type(e).__name__}: {e}"}, ensure_ascii=False) + "\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/professor/reset")
def prof_reset(body: dict = Body(...)):
    prof.reset(snap_or_404(body.get("snapshot", "")))
    return {"ok": True}


@app.post("/api/professor/suggestion")
def prof_sug(body: dict = Body(...)):
    r = prof.set_suggestion_status(snap_or_404(body["snapshot"]), body["id"], body["status"])
    if not r:
        raise HTTPException(404, "suggestion inconnue")
    return r


@app.post("/api/professor/useful")
def prof_useful(body: dict = Body(...)):
    r = prof.mark_useful(snap_or_404(body["snapshot"]), body["turn_id"], bool(body.get("useful", True)))
    if not r:
        raise HTTPException(404, "échange inconnu")
    return r


# ---------------- mémoire ----------------
@app.post("/api/journal")
def journal_add(item: dict = Body(...)):
    memory.log_view(item)
    return {"ok": True}


@app.get("/api/journal")
def journal_get(limit: int = 300):
    return {"items": memory.journal(limit)}


for _kind in ("notes", "positions"):
    def _mk(kind):
        @app.get(f"/api/{kind}", name=f"list_{kind}")
        def _list():
            return {"items": memory.list_items(kind)}

        @app.post(f"/api/{kind}", name=f"add_{kind}")
        def _add(item: dict = Body(...)):
            if kind == "positions":
                if not (0 <= int(item.get("confidence", -1)) <= 100) or not item.get("text"):
                    raise HTTPException(400, "une position demande un texte et une confiance entre 0 et 100")
            return memory.add_item(kind, item)

        @app.patch(f"/api/{kind}/{{iid}}", name=f"patch_{kind}")
        def _patch(iid: str, patch: dict = Body(...)):
            return memory.update_item(kind, iid, patch)

        @app.delete(f"/api/{kind}/{{iid}}", name=f"del_{kind}")
        def _del(iid: str):
            memory.delete_item(kind, iid)
            return {"ok": True}
    _mk(_kind)

EXERCISES = {
    "duration": {"prompt": "Avec la duration HTM publiée par SVB ({k_htm_duration} ans), quelle variation de prix (en %) l'approximation de premier ordre donne-t-elle pour un choc parallèle de +100 pb ?",
                 "facts": ["k_htm_duration"], "answer": lambda f: calc.price_change_duration(f["k_htm_duration"], 100)["result_pct"], "tol": 0.06},
    "htm-afs": {"prompt": "À partir du coût amorti HTM ({x_htm_amortized_cost} M$) et de la juste valeur HTM ({k_htm_fv} M$), quelle est la perte latente HTM en M$ ?",
                "facts": ["x_htm_amortized_cost", "k_htm_fv"], "answer": lambda f: f["x_htm_amortized_cost"] - f["k_htm_fv"], "tol": 1.0},
    "convexity": {"prompt": "Pour un zéro-coupon à 5 ans au rendement de 4 % (hypothèse d'exercice), quelle est sa convexité (formule T(T+1)/(1+y)²) ?",
                  "facts": [], "answer": lambda f: calc.zero_coupon_exact_repricing(5, 4, 100)["convexity"], "tol": 0.05},
}


@app.get("/api/understood")
def und_list():
    return {"items": memory.list_items("understood"), "exercises": {k: {"prompt": v["prompt"], "facts": v["facts"]} for k, v in EXERCISES.items()}}


@app.post("/api/understood")
def und_add(body: dict = Body(...)):
    """« Compris » exige une preuve explicite : une explication écrite (≥ 80 caractères) et, quand un exercice existe
    pour le concept, la bonne réponse, vérifiée par calcul côté serveur."""
    concept = body.get("concept")
    expl = (body.get("explanation") or "").strip()
    snap = snap_or_404(body.get("snapshot", ""))
    if len(expl) < 80:
        raise HTTPException(400, "preuve insuffisante : une explication écrite d'au moins 80 caractères est exigée")
    check = None
    if concept in EXERCISES:
        ex = EXERCISES[concept]
        vals = {}
        for fid in ex["facts"]:
            f = ev.fact(snap, fid)
            if not f:
                raise HTTPException(400, f"exercice indisponible à cette date ({fid})")
            vals[fid] = f["value"]
        expected = ex["answer"](vals)
        try:
            given = float(str(body.get("exercise_answer", "")).replace(",", ".").replace(" ", ""))
        except ValueError:
            raise HTTPException(400, "réponse à l'exercice manquante ou illisible")
        ok = abs(given - expected) <= ex["tol"] or abs(abs(given) - abs(expected)) <= ex["tol"]
        check = {"given": given, "expected": round(expected, 4), "ok": ok, "engine": "server/calc.py"}
        if not ok:
            return JSONResponse({"accepted": False, "check": check, "detail": "réponse à l'exercice incorrecte : l'état « compris » n'est pas accordé"}, status_code=422)
    item = memory.add_item("understood", {"concept": concept, "explanation": expl, "snapshot": snap, "check": check, "accepted": True})
    return {"accepted": True, "item": item}


# ---------------- dossiers ----------------
@app.post("/api/dossiers")
def dossier_save(body: dict = Body(...)):
    snap = snap_or_404(body.get("snapshot", ""))
    fids = set(body.get("fact_ids") or [])
    sids = set(body.get("series_ids") or [])
    model = body.get("model") or {}
    for c in model.get("cells", []):
        if c.get("fact"):
            fids.add(c["fact"])
        if c.get("series"):
            sids.add(c["series"])
    frozen_facts = ev.facts(snap, ids=fids) if fids else []
    frozen_series = [p for p in (ev.series_point(snap, s) for s in sorted(sids)) if p]
    conv = prof.conversation(snap)
    useful = [t for t in conv["turns"] if t.get("useful")]
    d = {"title": body.get("title") or f"Recherche du {ev.snapshot(snap)['date']}", "snapshot": snap, "snapshot_info": ev.snapshot(snap),
         "summary": body.get("summary", ""), "pages": body.get("pages", []), "notes": body.get("notes", []),
         "positions": body.get("positions", []), "model": model, "facts": frozen_facts, "series_points": frozen_series,
         "turns": useful, "events_seen": [e["id"] for e in ev.events(snap)], "sources_seen": [s["id"] for s in ev.sources(snap)]}
    return memory.save_dossier(d)


@app.get("/api/dossiers")
def dossier_list():
    return {"items": memory.list_dossiers()}


@app.get("/api/dossiers/{did}")
def dossier_get(did: str):
    d = memory.get_dossier(did)
    if not d:
        raise HTTPException(404, "dossier inconnu")
    return d


@app.get("/api/dossiers/{did}/diff")
def dossier_diff(did: str, as_of: str):
    """Ce qui a changé entre l'instantané du dossier et `as_of`, appliqué au contenu du dossier. Le dossier n'est pas modifié."""
    snap_or_404(as_of)
    d = memory.get_dossier(did)
    if not d:
        raise HTTPException(404, "dossier inconnu")
    base = d["snapshot"]
    fact_changes = []
    for f in d["facts"]:
        now = ev.fact(as_of, f["id"])
        fact_changes.append({"id": f["id"], "label": f["label"], "unit": f["unit"], "before": f["value"],
                             "after": now["value"] if now else None, "status": "inchangé" if now and abs(now["value"] - f["value"]) < 1e-9
                             else ("retiré à cette date" if not now else "révisé")})
    model_inputs = []
    for c in (d.get("model") or {}).get("cells", []):
        if c.get("kind") == "fact":
            now = ev.fact(as_of, c["fact"])
            model_inputs.append({"addr": c["addr"], "label": c["label"], "kind": "fact", "ref": c["fact"],
                                 "before": c.get("original_value") if c.get("overridden") else c.get("value"),
                                 "after": now["value"] if now else None, "overridden": c.get("overridden", False)})
        elif c.get("kind") == "series":
            now = ev.series_point(as_of, c["series"])
            model_inputs.append({"addr": c["addr"], "label": c["label"], "kind": "series", "ref": c["series"],
                                 "before": c.get("original_value") if c.get("overridden") else c.get("value"),
                                 "after": now["value"] if now else None, "after_date": now and now["period"],
                                 "before_date": (c.get("source") or {}).get("period"), "overridden": c.get("overridden", False)})
    gen = ev.diff(base, as_of, series_ids=sorted({p["series_id"] for p in d["series_points"]} | {"DGS2", "DPSACBW027SBOG", "WLCFLPCL", "H41RESPPALDKNWW"}))
    return {"dossier": {"id": d["id"], "title": d["title"], "snapshot": base, "created_at": d["created_at"]}, "to": as_of,
            "direction": "avant" if ev.snaps[as_of]["ord"] > ev.snaps[base]["ord"] else ("identique" if as_of == base else "arrière"),
            "fact_changes": fact_changes, "model_inputs": model_inputs, **gen}


# ---------------- interface ----------------
DIST = ROOT / "web" / "dist"


@app.middleware("http")
async def cache_policy(request, call_next):
    """Toujours la dernière version : la page et l'API ne sont jamais servies depuis le cache du navigateur ;
    seuls les fichiers dont le nom contient une empreinte (assets/*-<hash>.js|css) sont gardés longtemps."""
    resp = await call_next(request)
    path = request.url.path
    if path.startswith("/assets/"):
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    else:
        resp.headers["Cache-Control"] = "no-store, must-revalidate"
        resp.headers["Pragma"] = "no-cache"
    return resp


if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = DIST / path
        if path and f.is_dir() and (f / "index.html").is_file():  # /dc/ : accueil du design d'origine
            return FileResponse(f / "index.html")
        if path.startswith("dc/") and f.is_file() and not f.suffix:  # fichiers du paquet nommés par identifiant
            head = f.read_bytes()[:4]
            return FileResponse(f, media_type="font/woff2" if head == b"wOF2" else "text/javascript")
        if path and f.is_file():
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
