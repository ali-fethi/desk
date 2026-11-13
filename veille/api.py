"""Routes de la veille : fil, événement, mémoire (consultés, questions, recherches), gestes, qualité, budget, séries FRED en direct."""
from __future__ import annotations

import json
import os
import statistics
import threading
from datetime import datetime, timezone

from fastapi import APIRouter, Body, HTTPException

from veille import db
from veille.config import FRED_ALLOWED, TOTAL_CREDITS_USD, VEILLE_CAP_USD
from veille.fetch import get
from veille.llm import month, spent

router = APIRouter(prefix="/api/veille")


def _event(e, full=False):
    db.loads(e, "card", "figures", "mechanism", "sources", "links")
    out = {k: e[k] for k in ("id", "title", "category", "importance", "status", "source_published_at", "detected_at", "published_at", "company")}
    out["dek"] = (e["card"] or {}).get("dek")
    out["publisher"] = (e["sources"] or [{}])[0].get("publisher")
    out["mechanism_type"] = (e["mechanism"] or {}).get("type") if e["mechanism"] else None
    fb = db.q("SELECT kind FROM feedback WHERE event_id=? AND kind NOT IN ('shallow','learned') ORDER BY at DESC", (e["id"],))
    out["learned"] = bool(db.q("SELECT 1 FROM feedback WHERE event_id=? AND kind='learned'", (e["id"],)))
    out["feedback"] = fb[0]["kind"] if fb else None
    out["shallow"] = bool(db.q("SELECT 1 FROM feedback WHERE event_id=? AND kind='shallow'", (e["id"],)))
    q = json.loads(e["quality"]) if isinstance(e.get("quality"), str) and e["quality"] else (e.get("quality") or {})
    out["judge"] = {"score": q.get("score"), "comment": q.get("commentaire")} if q.get("score") is not None else None
    out["zone"] = e.get("zone")
    out["saved"] = bool(db.q("SELECT 1 FROM saved WHERE event_id=?", (e["id"],)))
    out["viewed"] = bool(db.q("SELECT 1 FROM views WHERE event_id=?", (e["id"],)))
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
    """Bandeau de l'accueil : un chiffre vérifié par événement récent (citation exacte retrouvée dans la source, jamais un chiffre calculé)."""
    out = []
    for e in events(days=7)["events"][: n * 2]:
        full = db.loads(db.q("SELECT figures, company, title FROM events WHERE id=?", (e["id"],))[0], "figures")
        f = next((f for f in (full["figures"] or []) if not f.get("calc") and f.get("quote")), None)
        if not f:
            continue
        who = (full.get("company") or "").split(",")[0].title()[:24] or (e["title"][:26].rsplit(" ", 1)[0] + "…")
        out.append({"event_id": e["id"], "k": f"{who} · {f['label']}"[:60], "value": f["value"], "unit": f["unit"], "raw": f.get("raw", "")})
        if len(out) >= n:
            break
    return out


@router.get("/event/{eid}")
def event(eid: str):
    rows = db.q("SELECT * FROM events WHERE id=?", (eid,))
    if not rows:
        raise HTTPException(404, "événement inconnu")
    e = _event(rows[0], full=True)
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


@router.post("/event/{eid}/feedback")
def feedback(eid: str, body: dict = Body(...)):
    kind = body.get("kind")
    if kind in ("learned", "not_learned"):  # « J'ai appris quelque chose » : un simple signal, indépendant des autres
        db.x("DELETE FROM feedback WHERE event_id=? AND kind='learned'", (eid,))
        if kind == "learned":
            db.upsert("feedback", {"id": db.new_id("fb"), "event_id": eid, "at": db.now(), "kind": "learned", "note": body.get("note", "")})
        return {"ok": True, "learned": kind == "learned"}
    if kind in ("shallow", "not_shallow"):  # « analyse trop plate » : indépendant de l'intérêt de l'événement
        db.x("DELETE FROM feedback WHERE event_id=? AND kind='shallow'", (eid,))
        if kind == "shallow":
            db.upsert("feedback", {"id": db.new_id("fb"), "event_id": eid, "at": db.now(), "kind": "shallow", "note": body.get("note", "")})
        return {"ok": True, "shallow": kind == "shallow"}
    if kind not in ("interesting", "not_interesting", "duplicate", "false_signal", "clear"):
        raise HTTPException(400, "geste inconnu")
    db.x("DELETE FROM feedback WHERE event_id=? AND kind IN ('interesting','not_interesting','duplicate','false_signal')", (eid,))  # un seul avis d'intérêt
    if kind != "clear":
        db.upsert("feedback", {"id": db.new_id("fb"), "event_id": eid, "at": db.now(), "kind": kind, "note": body.get("note", "")})
    return {"ok": True, "kind": None if kind == "clear" else kind}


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
    since = f"-{days} days"
    pub = db.q("SELECT id, source_published_at, detected_at, published_at, cost_usd FROM events WHERE status='published' AND published_at >= datetime('now', ?)", (since,))
    fb = db.q("SELECT kind, COUNT(*) n FROM feedback WHERE at >= datetime('now', ?) GROUP BY kind", (since,))
    k = {r["kind"]: r["n"] for r in fb}
    interesting = k.get("interesting", 0)
    sp = spent()
    funnel = db.q("SELECT status, COUNT(*) n FROM items WHERE fetched_at >= datetime('now', ?) GROUP BY status", (since,))
    by_purpose = db.q("SELECT purpose, ROUND(SUM(cost_usd),4) usd, COUNT(*) calls FROM llm_calls WHERE month=? AND status='done' GROUP BY purpose", (month(),))
    prof = db.q("SELECT ref, ROUND(SUM(cost_usd),4) usd, COUNT(*) calls FROM llm_calls WHERE month=? AND purpose='professeur' GROUP BY ref ORDER BY usd DESC LIMIT 10", (month(),))
    return {
        "days": days, "published": len(pub), "interesting": interesting, "not_interesting": k.get("not_interesting", 0),
        "duplicates": k.get("duplicate", 0), "false_signals": k.get("false_signal", 0), "missed": k.get("missed", 0),
        "share_interesting": round(interesting / len(pub), 2) if pub else None,
        "median_detection_h": _median_h([(e["source_published_at"], e["detected_at"]) for e in pub]),
        "median_publication_h": _median_h([(e["detected_at"], e["published_at"]) for e in pub]),
        "cost_per_interesting_usd": round(sp["done"] / interesting, 3) if interesting else None,
        "cost_per_event_usd": round(sum(e["cost_usd"] or 0 for e in pub) / len(pub), 4) if pub else None,
        "funnel": {r["status"]: r["n"] for r in funnel},
        "missed_list": db.q("SELECT at, note, url, diagnosis FROM feedback WHERE kind='missed' ORDER BY at DESC LIMIT 20"),
        "held": db.q("SELECT id, title, reason FROM events WHERE status='held' ORDER BY detected_at DESC LIMIT 10"),
        "budget": {"month": month(), "veille_cap_usd": VEILLE_CAP_USD, "veille_spent_usd": round(sp["done"], 4), "veille_reserved_usd": round(sp["reserved"], 4),
                   "by_purpose": by_purpose, "total_credits_usd": TOTAL_CREDITS_USD, "professor_by_conversation": prof},
        "runs": [db.loads(r, "stats") for r in db.q("SELECT * FROM runs ORDER BY started_at DESC LIMIT 8")],
        "shallow": k.get("shallow", 0), "learned": k.get("learned", 0),
        "events": [_event(e) for e in db.q("SELECT * FROM events WHERE status='published' AND published_at >= datetime('now', ?) ORDER BY published_at DESC", (since,))],
        "by_zone": db.q("SELECT COALESCE(e.zone, '—') zone, COUNT(*) published, SUM(CASE WHEN f.kind='interesting' THEN 1 ELSE 0 END) interesting "
                        "FROM events e LEFT JOIN feedback f ON f.event_id=e.id AND f.kind='interesting' WHERE e.status='published' "
                        "AND e.published_at >= datetime('now', ?) GROUP BY zone ORDER BY published DESC", (since,)),
        "by_source": db.q("SELECT source, status, COUNT(*) n FROM items WHERE fetched_at >= datetime('now', ?) GROUP BY source, status", (since,)),
    }


@router.post("/run")
def run_now():
    from veille.run import run
    threading.Thread(target=run, daemon=True).start()
    return {"ok": True, "message": "passage de veille lancé"}


# ---------- séries FRED en direct (liste fermée) ----------
live = APIRouter(prefix="/api/live")


@live.get("/series/{sid}")
def series(sid: str, start: str = "2015-01-01", initial: int = 0):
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
