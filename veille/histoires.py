"""Mémoire du Desk : les histoires suivies.

Une histoire n'est pas un dossier qui accumule des articles : c'est une compréhension qui évolue. Chaque événement publié est
examiné une fois, dans l'ordre chronologique :
- il prolonge, modifie ou remet en cause une histoire suivie (« suite ») : le Desk écrit ce que l'on savait, ce qui change et
  pourquoi, l'état de chaque hypothèse (confirmée, affaiblie, invalidée, ouverte), les nouvelles questions, les conséquences ;
- il ouvre une histoire qui mérite un suivi prolongé (« nouvelle ») : opération en cours, cycle de politique monétaire, crise,
  introduction en Bourse, saga d'entreprise… ;
- ou il reste indépendant. On ne force ni les histoires ni leurs liens.

Point-in-time : l'état d'une histoire « au moment T » est le dernier instantané enregistré avec une date d'information ≤ T ;
un événement n'est rapproché que de ce qu'on savait à sa date. Les liens entre histoires portent un mécanisme économique
explicite ; un simple voisinage de secteur n'en est pas un.
"""
from __future__ import annotations

import json
import re

from veille import db
from veille.config import ANALYSIS_MODEL
from veille.llm import call

SCHEMA = """
CREATE TABLE IF NOT EXISTS threads (id TEXT PRIMARY KEY, title TEXT, domain TEXT, entities TEXT, opened_at TEXT, updated_at TEXT,
  comprehension TEXT, hypotheses TEXT, questions TEXT, consequences TEXT, n INTEGER);
CREATE TABLE IF NOT EXISTS thread_entries (id TEXT PRIMARY KEY, thread_id TEXT, event_id TEXT, at TEXT, kind TEXT, avant TEXT, change TEXT,
  pourquoi TEXT, hypotheses TEXT, questions TEXT, consequences TEXT, tournant INTEGER, interpretation TEXT, comprehension TEXT,
  alerte TEXT, created_at TEXT);
CREATE INDEX IF NOT EXISTS thread_entries_t ON thread_entries(thread_id, at);
CREATE TABLE IF NOT EXISTS thread_links (id TEXT PRIMARY KEY, a TEXT, b TEXT, pourquoi TEXT, mecanisme TEXT, at TEXT, event_id TEXT);
CREATE TABLE IF NOT EXISTS thread_seen (event_id TEXT PRIMARY KEY, decision TEXT, thread_id TEXT, raison TEXT, at TEXT, cost_usd REAL);
"""
ACTIVE_DAYS = 21
STATUTS = ["ouverte", "confirmée", "affaiblie", "invalidée"]

SYSTEM = """Tu tiens la mémoire d'une intelligence financière. Tu reçois un événement qui vient d'être publié (sa carte, ses chiffres
vérifiés ou rapportés) et les histoires que le Desk suit, chacune dans l'état où elle était connue À LA DATE de l'événement.

Décide, sans forcer :
- « suite » : l'événement prolonge, modifie ou remet en cause UNE histoire suivie (même opération, même cycle de politique monétaire,
  même saga d'entreprise, même dynamique de marché). Écris alors :
  * avant : ce que l'on savait avant, en deux phrases, d'après l'état de l'histoire (rien de postérieur) ;
  * change : ce qui vient de changer ; pourquoi : pourquoi c'est important (conséquence financière ou économique, pas une paraphrase) ;
  * hypotheses : la liste COMPLÈTE mise à jour (garde l'identifiant des hypothèses existantes ; « confirmée », « affaiblie »,
    « invalidée » seulement si l'événement le justifie, sinon « ouverte » ; une phrase « pourquoi » par changement de statut) ;
  * nouvelles_questions, consequences ; tournant = vrai si l'événement change le cours de l'histoire ; interpretation = ce qui change
    dans la LECTURE de l'histoire (vide si rien) ; comprehension = la compréhension à jour, en trois ou quatre phrases.
  * titre : le nom de l'HISTOIRE (pas de l'événement), court et durable (ex. « Fed : le cycle de resserrement de fin 2026 ») ; reprends
    l'actuel s'il convient encore, change-le si l'histoire a changé de nature.
- « nouvelle » : l'événement ouvre une histoire qui mérite un suivi de plusieurs semaines (opération en cours, processus d'introduction
  en Bourse, cycle de taux, crise, restructuration, bataille réglementaire…). Donne un titre d'HISTOIRE court et durable, comprehension, deux ou trois hypotheses
  (statut « ouverte »), les questions à suivre, les consequences possibles.
- « independant » : un fait isolé, sans suite prévisible. C'est souvent la bonne réponse.

Liens entre histoires (« liens ») : seulement si un mécanisme économique réel les relie (ex. choc pétrolier → inflation importée →
politique de la BCE ; resserrement des spreads → fenêtre d'émission) ; décris le mécanisme. Un même secteur ou un même pays ne suffit pas.
Aucun chiffre qui ne figure pas dans les chiffres fournis. Distingue fait, information rapportée (« selon… ») et raisonnement.
Français clair, phrases courtes."""


def _schema():
    s, a = {"type": "string"}, lambda t: {"type": "array", "items": t}
    o = lambda props, req: {"type": "object", "properties": props, "required": req, "additionalProperties": False}
    return o({
        "decision": {"type": "string", "enum": ["suite", "nouvelle", "independant"]}, "thread_id": s, "raison": s,
        "titre": s, "avant": s, "change": s, "pourquoi": s,
        "hypotheses": a(o({"id": s, "texte": s, "statut": {"type": "string", "enum": STATUTS}, "pourquoi": s}, ["id", "texte", "statut", "pourquoi"])),
        "nouvelles_questions": a(s), "consequences": a(s), "tournant": {"type": "boolean"}, "interpretation": s, "comprehension": s,
        "liens": a(o({"thread_id": s, "pourquoi": s, "mecanisme": s}, ["thread_id", "pourquoi", "mecanisme"]))},
        ["decision", "thread_id", "raison", "titre", "avant", "change", "pourquoi", "hypotheses", "nouvelles_questions", "consequences",
         "tournant", "interpretation", "comprehension", "liens"])


def init():
    db.q("SELECT 1 FROM threads LIMIT 1")   # les tables sont créées à l'ouverture de la base (veille.db.conn)


def _tok(s):
    return {w for w in re.findall(r"[a-z0-9à-ÿ]+", (s or "").lower()) if len(w) > 3}


def state_at(thread_id: str, at: str) -> dict | None:
    """L'histoire telle qu'on la connaissait à la date « at » (dernier instantané dont l'information est disponible à cette date)."""
    t = db.q("SELECT * FROM threads WHERE id=?", (thread_id,))
    e = db.q("SELECT * FROM thread_entries WHERE thread_id=? AND at <= ? ORDER BY at DESC, created_at DESC LIMIT 1", (thread_id, at))
    if not t or not e:
        return None
    t, e = t[0], db.loads(e[0], "hypotheses", "questions", "consequences")
    hist = db.q("SELECT e.at, e.change, e.tournant, ev.title FROM thread_entries e LEFT JOIN events ev ON ev.id=e.event_id "
                "WHERE e.thread_id=? AND e.at <= ? ORDER BY e.at DESC LIMIT 4", (thread_id, at))
    return {"id": thread_id, "titre": t["title"], "domaine": t["domain"], "ouverte_le": t["opened_at"][:10], "comprehension": e["comprehension"],
            "hypotheses": e["hypotheses"], "questions": e["questions"], "derniers_episodes": [{"date": h["at"][:10], "evenement": h["title"],
                                                                                              "change": h["change"], "tournant": bool(h["tournant"])} for h in hist]}


def _candidates(ev: dict, at: str, k=6) -> list[dict]:
    ents = {x.lower() for x in (ev["card"].get("entities") or [])} | ({(ev.get("company") or "").lower()} - {""})
    words = _tok(" ".join([ev["title"], ev.get("story") or "", " ".join(ents)]))
    scored = []
    for t in db.q("SELECT * FROM threads WHERE opened_at <= ? AND updated_at >= datetime(?, '-120 days')", (at, at)):
        te = {x.lower() for x in json.loads(t["entities"] or "[]")}
        tw = _tok(t["title"] + " " + " ".join(te))
        sc = 3 * len(ents & te) + len(words & tw) + (1 if t["domain"] == ev.get("domain") else 0)
        if sc > 0:
            scored.append((sc, t["id"]))
    scored.sort(reverse=True)
    out = [state_at(tid, at) for _, tid in scored[:k]]
    return [s for s in out if s]


def _new_hyp_ids(hyps, existing):
    used = {h["id"] for h in existing or []}
    n = len(used)
    for h in hyps:
        if not h["id"] or h["id"] not in used:
            n += 1
            h["id"] = f"h{n}"
            used.add(h["id"])
    return hyps


def attach(event_id: str) -> dict:
    """Examine un événement publié une fois : suite d'une histoire, nouvelle histoire, ou indépendant."""
    init()
    if db.q("SELECT 1 FROM thread_seen WHERE event_id=?", (event_id,)):
        return {"event": event_id, "decision": "déjà examiné"}
    ev = db.loads(db.q("SELECT * FROM events WHERE id=?", (event_id,))[0], "card", "figures")
    at = ev["source_published_at"] or ev["detected_at"]
    cands = _candidates(ev, at)
    figs = [{"libelle": f["label"], "valeur": f["value"], "unite": f["unit"], "nature": f.get("nature") or ("calcul" if f.get("calc") else "verifie"),
             **({"source": f.get("source_publisher")} if f.get("source_publisher") else {})} for f in ev["figures"]]
    user = json.dumps({"evenement": {"id": ev["id"], "date": at, "titre": ev["title"], "statut": ev.get("statut") or "confirmé", "domaine": ev.get("domain"),
                                     "carte": {k: ev["card"].get(k) for k in ("headline", "dek", "points", "caveat", "entities")}, "chiffres": figs},
                       "histoires_suivies": cands}, ensure_ascii=False)
    r = call(ANALYSIS_MODEL, SYSTEM, user, max_tokens=6000, purpose="veille-analyse", ref=event_id + ":histoire", schema=_schema(), effort="medium")
    d = r["data"]
    known = {c["id"]: c for c in cands}
    alerte = _unsourced(d, ev)
    decision, tid = d["decision"], None
    if decision == "suite" and d["thread_id"] not in known:
        decision = "independant"   # histoire inconnue ou postérieure : on ne rattache pas
    if decision == "suite":
        tid = d["thread_id"]
        prev = known[tid]
        hyps = _new_hyp_ids(d["hypotheses"], prev["hypotheses"])
        _entry(tid, ev, at, "suite", d, hyps, alerte)
        if d.get("titre") and d["titre"].strip() and d["titre"] != prev["titre"]:   # le nom de l'histoire suit ce qu'elle est devenue
            db.x("UPDATE threads SET title=? WHERE id=?", (d["titre"].strip()[:160], tid))
    elif decision == "nouvelle":
        tid = "th_" + ev["id"][3:]
        hyps = _new_hyp_ids([{**h, "statut": "ouverte"} for h in d["hypotheses"]], [])
        db.upsert("threads", {"id": tid, "title": d["titre"] or ev["title"], "domain": ev.get("domain"), "entities": sorted(set(ev["card"].get("entities") or [])),
                              "opened_at": at, "updated_at": at, "n": 0})
        _entry(tid, ev, at, "ouverture", {**d, "avant": ""}, hyps, alerte)
    for l in d["liens"] if tid else []:
        if l["thread_id"] in known and l["thread_id"] != tid:
            a, b = sorted([tid, l["thread_id"]])
            db.upsert("thread_links", {"id": f"lk_{a}_{b}", "a": a, "b": b, "pourquoi": l["pourquoi"], "mecanisme": l["mecanisme"], "at": at, "event_id": event_id})
    db.upsert("thread_seen", {"event_id": event_id, "decision": decision, "thread_id": tid, "raison": d["raison"], "at": db.now(), "cost_usd": r["cost"]},
              key="event_id")
    return {"event": event_id, "decision": decision, "thread": tid, "raison": d["raison"], "cost": r["cost"]}


def _unsourced(d, ev) -> str:
    """Chiffres écrits dans la mémoire mais absents des chiffres de l'événement et de l'histoire : signalés, jamais présentés comme vérifiés."""
    from veille.enquete import _numbers
    ok = [float(f["value"]) for f in ev["figures"]]
    tid = d.get("thread_id")
    if tid:
        for r in db.q("SELECT ev.figures FROM thread_entries e JOIN events ev ON ev.id=e.event_id WHERE e.thread_id=?", (tid,)):
            ok += [float(f["value"]) for f in json.loads(r["figures"] or "[]")]
    text = " ".join([d.get("avant", ""), d.get("change", ""), d.get("pourquoi", ""), d.get("comprehension", ""), d.get("interpretation", ""),
                     " ".join(h["texte"] + " " + h["pourquoi"] for h in d.get("hypotheses", [])), " ".join(d.get("consequences", []))])
    bad = [v for v in _numbers(text) if not any(abs(v - o) <= 0.051 * max(1, abs(o)) or abs(v - o * 1e3) <= 0.051 * abs(o * 1e3) or abs(v * 1e3 - o) <= 0.051 * max(1, abs(o)) for o in ok)]
    return ("chiffres non vérifiés : " + ", ".join(f"{b:g}" for b in bad[:5])) if bad else ""


def _entry(tid, ev, at, kind, d, hyps, alerte):
    db.upsert("thread_entries", {"id": f"te_{ev['id'][3:]}", "thread_id": tid, "event_id": ev["id"], "at": at, "kind": kind, "avant": d.get("avant", ""),
                                 "change": d.get("change", ""), "pourquoi": d.get("pourquoi", ""), "hypotheses": hyps, "questions": d.get("nouvelles_questions", []),
                                 "consequences": d.get("consequences", []), "tournant": 1 if d.get("tournant") else 0, "interpretation": d.get("interpretation", ""),
                                 "comprehension": d.get("comprehension", ""), "alerte": alerte, "created_at": db.now()})
    last = db.q("SELECT * FROM thread_entries WHERE thread_id=? ORDER BY at DESC, created_at DESC LIMIT 1", (tid,))[0]
    n = db.q("SELECT COUNT(*) n FROM thread_entries WHERE thread_id=?", (tid,))[0]["n"]
    t = db.q("SELECT entities FROM threads WHERE id=?", (tid,))[0]
    ents = sorted(set(json.loads(t["entities"] or "[]")) | set(ev["card"].get("entities") or []))[:12]
    db.x("UPDATE threads SET updated_at=?, comprehension=?, hypotheses=?, questions=?, consequences=?, n=?, entities=? WHERE id=?",
         (last["at"], last["comprehension"], last["hypotheses"], last["questions"], last["consequences"], n, json.dumps(ents, ensure_ascii=False), tid))


# ------------------------------------------------------------------ lecture
def thread(tid: str) -> dict | None:
    init()
    t = db.q("SELECT * FROM threads WHERE id=?", (tid,))
    if not t:
        return None
    t = db.loads(t[0], "entities", "hypotheses", "questions", "consequences")
    t["entries"] = [db.loads(e, "hypotheses", "questions", "consequences") for e in db.q(
        "SELECT e.*, ev.title AS event_title, ev.statut AS event_statut, ev.status AS event_status FROM thread_entries e "
        "LEFT JOIN events ev ON ev.id=e.event_id WHERE e.thread_id=? ORDER BY e.at", (tid,))]
    t["links"] = [{"thread_id": l["b"] if l["a"] == tid else l["a"], "title": (db.q("SELECT title FROM threads WHERE id=?", (l["b"] if l["a"] == tid else l["a"],)) or [{}])[0].get("title"),
                   "pourquoi": l["pourquoi"], "mecanisme": l["mecanisme"], "at": l["at"]}
                  for l in db.q("SELECT * FROM thread_links WHERE a=? OR b=?", (tid, tid))]
    from datetime import datetime, timedelta
    t["active"] = t["updated_at"] >= (datetime.utcnow() - timedelta(days=ACTIVE_DAYS)).strftime("%Y-%m-%d")
    return t


def threads(limit=20) -> list[dict]:
    init()
    rows = db.q("SELECT id, title, domain, opened_at, updated_at, n, comprehension FROM threads ORDER BY (n > 1) DESC, updated_at DESC LIMIT ?", (limit,))
    for r in rows:
        last = db.q("SELECT e.change, e.tournant, e.event_id, ev.title FROM thread_entries e LEFT JOIN events ev ON ev.id=e.event_id "
                    "WHERE e.thread_id=? ORDER BY e.at DESC LIMIT 1", (r["id"],))
        r["last"] = last[0] if last else None
    return rows


def of_event(event_id: str) -> dict | None:
    """L'histoire d'un événement, et l'épisode qu'il y constitue."""
    init()
    e = db.q("SELECT * FROM thread_entries WHERE event_id=?", (event_id,))
    if not e:
        return None
    e = db.loads(e[0], "hypotheses", "questions", "consequences")
    t = db.q("SELECT id, title, n, opened_at, updated_at FROM threads WHERE id=?", (e["thread_id"],))[0]
    prev = db.q("SELECT hypotheses FROM thread_entries WHERE thread_id=? AND at < ? ORDER BY at DESC LIMIT 1", (e["thread_id"], e["at"]))
    before = {h["id"]: h["statut"] for h in (json.loads(prev[0]["hypotheses"]) if prev else [])}
    for h in e["hypotheses"]:
        h["avant"] = before.get(h["id"])
    later = db.q("SELECT COUNT(*) n FROM thread_entries WHERE thread_id=? AND at > ?", (e["thread_id"], e["at"]))[0]["n"]
    return {"thread": t, "entry": e, "episodes_apres": later}
