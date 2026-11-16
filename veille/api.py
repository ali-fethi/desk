"""Routes de la veille : fil, événement, mémoire (consultés, questions, recherches), gestes, qualité, budget, séries FRED en direct."""
from __future__ import annotations

import json
import os
import statistics
import threading
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Body, HTTPException

from veille import budget, db, enquete
from veille import sante as _sante
from veille.config import FRED_ALLOWED
from veille.fetch import get

router = APIRouter(prefix="/api/veille")


def _event(e, full=False):
    db.loads(e, "card", "figures", "mechanism", "sources", "links")
    out = {k: e[k] for k in ("id", "title", "category", "importance", "status", "source_published_at", "detected_at", "published_at", "company")}
    out["dek"] = (e["card"] or {}).get("dek")
    pg = json.loads(e["page"]) if isinstance(e.get("page"), str) and e["page"] else None
    if pg:   # la page composée fait foi pour le fil : même titre, même chapeau, même statut
        out["title"], out["dek"], out["statut_page"] = pg["titre"], pg["chapeau"], pg["statut"]
    # étiquette d'attribution : celle de l'analyse (qui le dit), sinon le premier titre de presse ou la source primaire réelle
    src = [x for x in (e["sources"] or []) if x.get("role") != "donnees"]
    out["publisher"] = (e["card"] or {}).get("attribution") or (src[0].get("publisher") if src else None)
    out["mechanism_type"] = (e["mechanism"] or {}).get("type") if e["mechanism"] else None
    out["feedback"] = None   # plus aucune notation demandée à Ali (PRINCIPES.md) ; les anciennes marques restent en base, inutilisées
    q = json.loads(e["quality"]) if isinstance(e.get("quality"), str) and e["quality"] else (e.get("quality") or {})
    out["judge"] = {"score": q.get("score"), "comment": q.get("commentaire")} if q.get("score") is not None else None
    out["zone"] = e.get("zone")
    out["statut"] = e.get("statut") or "confirmé"
    out["domain"] = e.get("domain")
    out["saved"] = bool(db.q("SELECT 1 FROM saved WHERE event_id=?", (e["id"],)))
    out["viewed"] = bool(db.q("SELECT 1 FROM views WHERE event_id=?", (e["id"],)))
    inv = db.q("SELECT status FROM investigations WHERE event_id=? ORDER BY started_at DESC LIMIT 1", (e["id"],))
    out["enquete"] = inv[0]["status"] if inv else None
    if full:
        out.update({"card": e["card"], "figures": e["figures"], "mechanism": e["mechanism"], "sources": e["sources"], "cost_usd": e["cost_usd"],
                    "links": e.get("links") or []})
    return out


@router.get("/events")
def events(days: int = 7):
    rows = db.q("SELECT * FROM events WHERE status='published' AND published_at >= datetime('now', ?) ", (f"-{days} days",))
    evs = [_event(r) for r in rows]
    # hiérarchie : importance, puis fraîcheur (une demi-journée d'ancienneté vaut un point d'importance)
    def score(e):
        t = datetime.fromisoformat((e["source_published_at"] or e["published_at"]).replace("Z", "+00:00"))
        age_h = (datetime.now(timezone.utc) - t).total_seconds() / 3600
        return (e["importance"] or 0) - age_h / 12
    evs.sort(key=score, reverse=True)
    last = db.q("SELECT started_at, ended_at, error FROM runs ORDER BY started_at DESC LIMIT 1")
    return {"events": [e for e in evs if e["feedback"] not in ("not_interesting", "duplicate", "false_signal")],
            "hidden": sum(1 for e in evs if e["feedback"] in ("not_interesting", "duplicate", "false_signal")),
            "last_run": last[0] if last else None}


@router.get("/tape")
def tape(n: int = 12):
    """Bandeau de l'accueil : un chiffre clé vérifié par événement récent (celui que la page met en avant, avec son libellé court)."""
    out = []
    for e in events(days=7)["events"][: n * 2]:
        full = db.loads(db.q("SELECT figures, company, title, page FROM events WHERE id=?", (e["id"],))[0], "figures", "page")
        pg = full.get("page") if isinstance(full.get("page"), dict) else None
        f = None
        if pg:
            f = next((pg["figures"][i] for i in pg.get("chiffres_cles", []) if i < len(pg["figures"]) and not pg["figures"][i].get("calc")
                      and pg["figures"][i].get("unit") != "autre"), None)   # un chiffre sans unité connue ne se lit pas seul dans le bandeau
        f = f or next((f for f in (full["figures"] or []) if not f.get("calc") and f.get("quote") and f.get("unit") != "autre"), None)
        if not f:
            continue
        titre = (pg or {}).get("titre") or e["title"]
        who = titre.split(" : ")[0] if " : " in titre[:40] else (full.get("company") or "").split(",")[0].title() or titre.split(" ")[0]
        out.append({"event_id": e["id"], "k": f"{who[:28]} · {f.get('court') or f['label']}", "value": f["value"], "unit": f["unit"], "raw": f.get("raw", "")})
        if len(out) >= n:
            break
    return out


@router.get("/event/{eid}")
def event(eid: str):
    rows = db.q("SELECT * FROM events WHERE id=?", (eid,))
    if not rows:
        raise HTTPException(404, "événement inconnu")
    e = _event(rows[0], full=True)
    e["page"] = json.loads(rows[0]["page"]) if rows[0].get("page") else None   # page composée par le rédacteur en chef
    from veille import histoires
    e["histoire"] = histoires.of_event(eid)
    try:   # valorisation au cours du jour lu par la page : composantes, ajustements, contrôles (aucune nouvelle recherche à la lecture)
        from veille import cours
        dsrc = next((x for x in e["sources"] if x.get("role") == "donnees"), None)
        at = (dsrc or {}).get("published_at") or rows[0]["source_published_at"]
        e["valorisation"] = cours.valuation(rows[0]["company"], at, search=False) if rows[0].get("company") and at else None
    except Exception:
        e["valorisation"] = None
    from veille.article import ARTICLES
    e["article"] = f"/dc/article-{ARTICLES[eid]['page']}.html" if eid in ARTICLES else None
    try:   # page vivante : ce qui a suivi, calculé à la lecture (l'analyse datée n'est jamais réécrite)
        from veille import suite
        e["suite"] = suite.build(eid)
    except Exception:
        e["suite"] = None
    for s in e["sources"]:
        src = db.q("SELECT text FROM sources WHERE id=?", (s.get("id"),)) if s.get("id") else []
        s["has_text"] = bool(src)
    return e


@router.get("/event/{eid}/source")
def event_source(eid: str, around: str = ""):
    """Texte de la source primaire, avec le passage cité mis en évidence côté client."""
    e = db.loads(db.q("SELECT sources FROM events WHERE id=?", (eid,))[0], "sources")
    sid = e["sources"][0]["id"]
    s = db.q("SELECT id, url, title, publisher, published_at, text FROM sources WHERE id=?", (sid,))[0]
    return s


@router.post("/event/{eid}/view")
def view(eid: str):
    db.upsert("views", {"id": db.new_id("view"), "event_id": eid, "at": db.now()})
    return {"ok": True}


# ---------- enquête ----------
@router.post("/event/{eid}/enquete")
def enquete_start(eid: str):
    """Approfondir, à la demande d'Ali : l'enquête part en arrière-plan ; son avancement se lit sur GET."""
    if not db.q("SELECT 1 FROM events WHERE id=?", (eid,)):
        raise HTTPException(404, "événement inconnu")
    s = budget.status()   # demandée par Ali : seul le plafond du mois s'applique
    if s["month_remaining_usd"] < 0.5:
        raise HTTPException(402, f"budget du mois presque épuisé : {s['month_remaining_usd']:.2f} $ restants")
    return enquete.start(eid, "ali")


@router.get("/event/{eid}/enquete")
def enquete_get(eid: str):
    return enquete.latest(eid) or {"status": None}


# ---------- mémoire : histoires suivies ----------
@router.get("/threads")
def threads_list(limit: int = 20):
    from veille import histoires
    return histoires.threads(limit)


@router.get("/thread/{tid}")
def thread_get(tid: str):
    from veille import histoires
    t = histoires.thread(tid)
    if not t:
        raise HTTPException(404, "histoire inconnue")
    return t


# ---------- articles apportés par Ali ----------
@router.post("/import")
def import_article(body: dict = Body(...)):
    from veille import importer
    s = budget.status()
    if s["month_remaining_usd"] < 0.5:
        raise HTTPException(402, f"budget du mois presque épuisé : {s['month_remaining_usd']:.2f} $ restants")
    try:
        return importer.submit(body.get("text", ""), body.get("url", ""))
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/imports")
def imports_list():
    from veille import importer
    return importer.imports()


@router.get("/article/{eid}")
def article_(eid: str):
    """Données d'un article interactif (gabarit Claude Design) : valorisation, réaction du marché, chiffres du trimestre."""
    from veille import article
    d = article.data(eid)
    if not d:
        raise HTTPException(404, "pas d'article interactif pour cet événement")
    return d


@router.get("/sante")
def sante_():
    """État de la veille : dernier passage réussi, dernière tentative, alerte si aucun passage n'a réussi depuis plus de 6 h."""
    from veille import sante
    return sante.health()


@router.get("/budget")
def budget_status():
    return budget.status()


@router.post("/missed")
def missed(body: dict = Body(...)):
    """« Le Desk a raté ça » : on cherche tout de suite si l'élément avait été collecté, et où il s'est arrêté."""
    text, url = (body.get("text") or "").strip(), (body.get("url") or "").strip()
    if not text and not url:
        raise HTTPException(400, "décris ce qui a été raté")
    words = [w for w in text.lower().split() if len(w) > 3][:6]
    found = []
    if url:
        found = db.q("SELECT id, title, status, reason, source FROM items WHERE url=?", (url,))
    if not found and words:
        cond = " AND ".join("LOWER(title) LIKE ?" for _ in words[:3])
        found = db.q(f"SELECT id, title, status, reason, source FROM items WHERE {cond} ORDER BY published_at DESC LIMIT 5", tuple(f"%{w}%" for w in words[:3]))
    diag = ("jamais collecté : la source ne fait pas partie de la veille" if not found else
            "; ".join(f"{f['source']} « {f['title'][:70]} » : {f['status']}" + (f" ({f['reason'][:80]})" if f.get("reason") else "") for f in found))
    db.upsert("feedback", {"id": db.new_id("fb"), "event_id": None, "at": db.now(), "kind": "missed", "note": text, "url": url, "diagnosis": diag})
    return {"ok": True, "diagnosis": diag}


# ---------- mémoire ----------
@router.get("/saved")
def saved():
    rows = db.q("SELECT s.*, e.title, e.category, e.published_at AS ev_published FROM saved s LEFT JOIN events e ON e.id=s.event_id ORDER BY s.at DESC")
    return [db.loads(r, "state") for r in rows]


@router.post("/saved")
def save(body: dict = Body(...)):
    eid = body["event_id"]
    old = db.q("SELECT id FROM saved WHERE event_id=?", (eid,))
    db.upsert("saved", {"id": old[0]["id"] if old else db.new_id("sav"), "event_id": eid, "at": db.now(),
                        "note": body.get("note", ""), "state": body.get("state") or {}})
    return {"ok": True}


@router.delete("/saved/{eid}")
def unsave(eid: str):
    db.x("DELETE FROM saved WHERE event_id=?", (eid,))
    return {"ok": True}


@router.get("/memory")
def memory_():
    return {"viewed": db.q("SELECT v.event_id, MAX(v.at) AS at, e.title FROM views v JOIN events e ON e.id=v.event_id GROUP BY v.event_id ORDER BY at DESC LIMIT 50"),
            "questions": db.q("SELECT q.*, e.title FROM questions q LEFT JOIN events e ON e.id=q.event_id ORDER BY q.at DESC LIMIT 50")}


# ---------- qualité, budget ----------
def _median_h(pairs):
    vals = []
    for a, b in pairs:
        if a and b:
            ta, tb = (datetime.fromisoformat(x.replace("Z", "+00:00")) for x in (a, b))
            vals.append((tb - ta).total_seconds() / 3600)
    return round(statistics.median(vals), 1) if vals else None


@router.get("/quality")
def quality(days: int = 7):
    """Pertinence mesurée à ce qu'Ali fait (ouvre, sauvegarde, demande, approfondit), jamais à une note qu'on lui demanderait."""
    since = f"-{days} days"
    pub = db.q("SELECT id, source_published_at, detected_at, published_at, cost_usd FROM events WHERE status='published' AND published_at >= datetime('now', ?)", (since,))
    ids = {e["id"] for e in pub}
    act = lambda sql: {r["event_id"] for r in db.q(sql, (since,)) if r["event_id"] in ids}
    opened, saved = act("SELECT DISTINCT event_id FROM views WHERE at >= datetime('now', ?)"), act("SELECT DISTINCT event_id FROM saved WHERE at >= datetime('now', ?)")
    asked = act("SELECT DISTINCT event_id FROM questions WHERE at >= datetime('now', ?)")
    deep = act("SELECT DISTINCT event_id FROM investigations WHERE trigger='ali' AND started_at >= datetime('now', ?)")
    used = opened | saved | asked | deep
    b = budget.status()
    funnel = db.q("SELECT status, COUNT(*) n FROM items WHERE fetched_at >= datetime('now', ?) GROUP BY status", (since,))
    by_purpose = db.q("SELECT purpose, ROUND(SUM(cost_usd),4) usd, COUNT(*) calls FROM llm_calls WHERE month=? AND status='done' GROUP BY purpose", (b["month"],))
    per = []
    for e in db.q("SELECT * FROM events WHERE status='published' AND published_at >= datetime('now', ?) ORDER BY published_at DESC", (since,)):
        x = _event(e)
        x.update(opened=db.q("SELECT COUNT(*) n FROM views WHERE event_id=?", (e["id"],))[0]["n"],
                 questions=db.q("SELECT COUNT(*) n FROM questions WHERE event_id=?", (e["id"],))[0]["n"])
        per.append(x)
    spent_total = b["month_spent_usd"]
    return {
        "days": days, "published": len(pub), "opened": len(opened), "saved": len(saved), "asked": len(asked), "deepened": len(deep),
        "share_used": round(len(used) / len(pub), 2) if pub else None,
        "cost_per_used_usd": round(spent_total / len(used), 3) if used else None,
        "missed": db.q("SELECT COUNT(*) n FROM feedback WHERE kind='missed' AND at >= datetime('now', ?)", (since,))[0]["n"],
        "median_detection_h": _median_h([(e["source_published_at"], e["detected_at"]) for e in pub]),
        "median_publication_h": _median_h([(e["detected_at"], e["published_at"]) for e in pub]),
        "cost_per_event_usd": round(sum(e["cost_usd"] or 0 for e in pub) / len(pub), 4) if pub else None,
        "funnel": {r["status"]: r["n"] for r in funnel},
        "missed_list": db.q("SELECT at, note, url, diagnosis FROM feedback WHERE kind='missed' ORDER BY at DESC LIMIT 20"),
        "held": db.q("SELECT id, title, reason FROM events WHERE status IN ('held','flat') ORDER BY detected_at DESC LIMIT 10"),
        "budget": {**b, "by_purpose": by_purpose},
        "investigations": db.q("SELECT i.id, i.event_id, i.trigger, i.status, i.started_at, ROUND(i.cost_usd,3) cost_usd, e.title FROM investigations i "
                               "LEFT JOIN events e ON e.id=i.event_id ORDER BY i.started_at DESC LIMIT 12"),
        "runs": [{**db.loads(dict(r), "stats"), "kind": _sante.kind(r), "published": _sante.published(r)} for r in db.q("SELECT * FROM runs ORDER BY started_at DESC LIMIT 10")],
        "sante": _sante.health(),
        "events": per,
        "by_zone": db.q("SELECT COALESCE(zone, '—') zone, COUNT(*) published FROM events WHERE status='published' AND published_at >= datetime('now', ?) "
                        "GROUP BY zone ORDER BY published DESC", (since,)),
        "by_source": db.q("SELECT source, status, COUNT(*) n FROM items WHERE fetched_at >= datetime('now', ?) GROUP BY source, status", (since,)),
    }


@router.post("/run")
def run_now():
    from veille.run import run
    threading.Thread(target=run, daemon=True).start()
    return {"ok": True, "message": "passage de veille lancé"}


# ---------- séries FRED en direct (liste fermée) ----------
live = APIRouter(prefix="/api/live")


@live.get("/catalog")
def series_catalog():
    """Séries explorables du Desk (FRED, BCE) : identifiant, libellé, unité, source."""
    from veille.donnees import SERIES
    return [{"id": k, "label": v[0], "unit": v[1], "source": v[2]} for k, v in SERIES.items()]


@live.get("/series/{sid}")
def series(sid: str, start: str = "2015-01-01", initial: int = 0, end: str = ""):
    from veille.donnees import SERIES, observations
    if sid in SERIES and not initial:   # séries du Desk (FRED, BCE), conservées dans la base de connaissances
        lab, unit, src = SERIES[sid]
        obs = observations(sid, start, end or time.strftime("%Y-%m-%d"))
        return {"id": sid, "label": lab, "unit": unit, "observations": [[d, v] for d, v in obs], "initial_release": False,
                "source": ("FRED, St. Louis Fed" if src == "FRED" else "BCE") + f" ({sid})"}
    if sid not in FRED_ALLOWED:
        raise HTTPException(404, "série non autorisée")
    key = os.environ.get("FRED_API_KEY", "").strip()
    if not key:
        raise HTTPException(503, "FRED_API_KEY absente")
    url = (f"https://api.stlouisfed.org/fred/series/observations?series_id={sid}&api_key={key}&file_type=json&observation_start={start}"
           + ("&output_type=4&realtime_start=1776-07-04&realtime_end=9999-12-31" if initial else ""))
    txt, meta = get(url, ttl_s=6 * 3600)
    obs = [[o["date"], float(o["value"])] for o in json.loads(txt)["observations"] if o["value"] not in (".", "")]
    return {"id": sid, "label": FRED_ALLOWED[sid], "observations": obs, "initial_release": bool(initial),
            "source": f"FRED, St. Louis Fed ({sid})", "retrieved_at": meta.get("retrieved_at")}
