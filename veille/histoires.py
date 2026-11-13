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
from veille.analyse import LIMITES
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

Liens entre histoires (« liens ») : seulement si un mécanisme économique est À L'ŒUVRE dans les faits fournis — un fait de l'une agit
sur l'autre (ex. le recul du Brent mesuré par le Desk réduit l'inflation importée dont parle la BCE) ; décris le mécanisme et le fait qui
le montre. Un canal générique de manuel (« des taux plus hauts pèsent sur les valorisations ») ne suffit pas, ni un même secteur ou pays.
Un mouvement de marché n'est rattaché à une histoire de politique monétaire que si les sources établissent ce lien, pas sur une
attribution de presse.
Aucun chiffre qui ne figure pas dans les chiffres fournis. Distingue fait, information rapportée (« selon… ») et raisonnement.
Français clair, phrases courtes.
""" + LIMITES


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
    if tid:   # la page de l'histoire suit : un récit, pas un journal
        try:
            narrate(tid)
        except Exception:
            pass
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
    t = db.loads(t[0], "entities", "hypotheses", "questions", "consequences", "page")
    t["entries"] = [db.loads(e, "hypotheses", "questions", "consequences") for e in db.q(
        "SELECT e.*, COALESCE(json_extract(ev.page, '$.titre'), ev.title) AS event_title, ev.statut AS event_statut, ev.status AS event_status FROM thread_entries e "
        "LEFT JOIN events ev ON ev.id=e.event_id WHERE e.thread_id=? ORDER BY e.at", (tid,))]
    t["links"] = [{"thread_id": l["b"] if l["a"] == tid else l["a"], "title": (db.q("SELECT title FROM threads WHERE id=?", (l["b"] if l["a"] == tid else l["a"],)) or [{}])[0].get("title"),
                   "pourquoi": l["pourquoi"], "mecanisme": l["mecanisme"], "at": l["at"]}
                  for l in db.q("SELECT * FROM thread_links WHERE a=? OR b=?", (tid, tid))]
    from datetime import datetime, timedelta
    t["active"] = t["updated_at"] >= (datetime.utcnow() - timedelta(days=ACTIVE_DAYS)).strftime("%Y-%m-%d")
    return t


def threads(limit=20) -> list[dict]:
    init()
    rows = db.q("SELECT id, title, domain, opened_at, updated_at, n, comprehension, page FROM threads ORDER BY updated_at DESC LIMIT ?", (limit * 2,))
    for r in rows:
        pg = json.loads(r.pop("page") or "null")
        if pg:   # le récit rédigé fait foi pour l'accueil : où en est la situation, pas l'état interne de la mémoire
            r["title"], r["comprehension"] = pg.get("titre") or r["title"], pg.get("ou_en_est") or r["comprehension"]
        last = db.q("SELECT e.change, e.tournant, e.event_id, COALESCE(json_extract(ev.page, '$.titre'), ev.title) AS title FROM thread_entries e LEFT JOIN events ev ON ev.id=e.event_id "
                    "WHERE e.thread_id=? AND e.kind != 'revision' ORDER BY e.at DESC LIMIT 1", (r["id"],))   # un épisode, jamais une révision interne
        r["n"] = db.q("SELECT COUNT(*) n FROM thread_entries WHERE thread_id=? AND kind != 'revision'", (r["id"],))[0]["n"]
        r["last"] = last[0] if last else None
    rows.sort(key=lambda r: (r["n"] > 1, r["updated_at"]), reverse=True)
    return rows[:limit]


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


REVISE_SYSTEM = """Tu relis une histoire suivie par une intelligence financière, avec l'œil d'un associé exigeant. Tu reçois sa compréhension
actuelle, ses hypothèses, la lecture de chaque épisode et les cartes des événements telles qu'elles sont aujourd'hui (certaines ont été
corrigées depuis, avec les données du Desk). Révise, n'enrichis pas :
- retire ou requalifie toute affirmation que les sources et les données ne démontrent pas (voir les limites ci-dessous) ;
- remets à « ouverte » une hypothèse marquée confirmée ou affaiblie sans preuve suffisante ;
- dis précisément ce qui est retiré et pourquoi (« change », « pourquoi »), et ce qui reste établi (« comprehension »).
- « titre » : le nom de l'histoire, court et neutre, sans affirmer ce qui n'est pas établi (reprends l'actuel s'il convient).
Si rien n'est à réviser, decision = « rien ». Aucun chiffre hors des cartes fournies.
""" + LIMITES


def _revise_schema():
    s, a = {"type": "string"}, lambda t: {"type": "array", "items": t}
    o = lambda props, req: {"type": "object", "properties": props, "required": req, "additionalProperties": False}
    return o({"decision": {"type": "string", "enum": ["revision", "rien"]}, "titre": s, "change": s, "pourquoi": s, "comprehension": s, "interpretation": s,
              "hypotheses": a(o({"id": s, "texte": s, "statut": {"type": "string", "enum": STATUTS}, "pourquoi": s}, ["id", "texte", "statut", "pourquoi"])),
              "questions": a(s)},
             ["decision", "titre", "change", "pourquoi", "comprehension", "interpretation", "hypotheses", "questions"])


def revise(tid: str) -> dict:
    """Révision d'une histoire (datée d'aujourd'hui : on ne réécrit pas ce qu'on savait hier, on corrige ce qu'on en conclut)."""
    t = thread(tid)
    events = []
    for e in t["entries"]:
        if e.get("event_id"):
            ev = db.q("SELECT card, statut FROM events WHERE id=?", (e["event_id"],))
            if ev:
                c = json.loads(ev[0]["card"] or "{}")
                events.append({"date": e["at"][:10], "statut": ev[0]["statut"], "carte": {k: c.get(k) for k in ("headline", "dek", "points", "caveat")},
                               "lecture_memoire": {k: e.get(k) for k in ("change", "pourquoi", "interpretation")}})
    user = json.dumps({"histoire": {k: t.get(k) for k in ("title", "comprehension", "hypotheses", "questions")}, "episodes": events}, ensure_ascii=False)
    r = call(ANALYSIS_MODEL, REVISE_SYSTEM, user, max_tokens=5000, purpose="veille-analyse", ref=tid + ":revision", schema=_revise_schema(), effort="medium")
    d = r["data"]
    if d["decision"] != "revision":
        return {"thread": tid, "decision": "rien", "cost": r["cost"]}
    now = db.now()
    hyps = _new_hyp_ids(d["hypotheses"], t["hypotheses"])
    db.upsert("thread_entries", {"id": "te_rev_" + db.new_id("r")[2:], "thread_id": tid, "event_id": None, "at": now, "kind": "revision",
                                 "avant": t["comprehension"], "change": d["change"], "pourquoi": d["pourquoi"], "hypotheses": hyps,
                                 "questions": d["questions"], "consequences": t.get("consequences") or [], "tournant": 0,
                                 "interpretation": d["interpretation"], "comprehension": d["comprehension"], "alerte": "", "created_at": now})
    db.x("UPDATE threads SET updated_at=?, comprehension=?, hypotheses=?, questions=?, title=COALESCE(NULLIF(?, ''), title), "
         "n=(SELECT COUNT(*) FROM thread_entries WHERE thread_id=?) WHERE id=?",
         (now, d["comprehension"], json.dumps(hyps, ensure_ascii=False), json.dumps(d["questions"], ensure_ascii=False), d["titre"].strip()[:120], tid, tid))
    return {"thread": tid, "decision": "revision", "change": d["change"], "cost": r["cost"]}



def detach(event_id: str, raison: str) -> dict:
    """Retire un épisode mal rattaché : l'événement redevient indépendant, l'état de l'histoire est recalculé sur ses épisodes restants."""
    e = db.q("SELECT * FROM thread_entries WHERE event_id=?", (event_id,))
    if not e:
        return {"event": event_id, "detache": False}
    tid = e[0]["thread_id"]
    db.x("DELETE FROM thread_entries WHERE event_id=?", (event_id,))
    db.x("DELETE FROM thread_links WHERE event_id=?", (event_id,))
    db.upsert("thread_seen", {"event_id": event_id, "decision": "independant", "thread_id": None, "raison": "rattachement retiré : " + raison,
                              "at": db.now(), "cost_usd": 0}, key="event_id")
    _refresh(tid)
    return {"event": event_id, "detache": True, "thread": tid}


def dissolve(tid: str, raison: str) -> dict:
    """Une histoire qui n'en est pas une (fait isolé, sans suite prévisible) : ses événements redeviennent indépendants."""
    evs = [r["event_id"] for r in db.q("SELECT event_id FROM thread_entries WHERE thread_id=? AND event_id IS NOT NULL", (tid,))]
    for ev in evs:
        db.upsert("thread_seen", {"event_id": ev, "decision": "independant", "thread_id": None, "raison": "histoire dissoute : " + raison,
                                  "at": db.now(), "cost_usd": 0}, key="event_id")
    db.x("DELETE FROM thread_entries WHERE thread_id=?", (tid,))
    db.x("DELETE FROM thread_links WHERE a=? OR b=?", (tid, tid))
    db.x("DELETE FROM threads WHERE id=?", (tid,))
    return {"thread": tid, "evenements": evs}


def _refresh(tid: str):
    last = db.q("SELECT * FROM thread_entries WHERE thread_id=? ORDER BY at DESC, created_at DESC LIMIT 1", (tid,))
    if not last:
        db.x("DELETE FROM threads WHERE id=?", (tid,))
        return
    l = last[0]
    n = db.q("SELECT COUNT(*) n FROM thread_entries WHERE thread_id=?", (tid,))[0]["n"]
    db.x("UPDATE threads SET updated_at=?, comprehension=?, hypotheses=?, questions=?, consequences=?, n=? WHERE id=?",
         (l["at"], l["comprehension"], l["hypotheses"], l["questions"], l["consequences"], n, tid))


NARRATE_SYSTEM = """Tu es le rédacteur en chef d'une publication financière. Tu rédiges la page d'une histoire suivie : comment une situation
évolue. Tu reçois sa compréhension actuelle (déjà révisée : elle fait foi), ses hypothèses, et ses épisodes dans l'ordre (chaque événement,
tel que sa page le présente). Rédige :
- « titre » : le nom de l'histoire, court, neutre ;
- « ou_en_est » : deux à quatre phrases de récit, claires, qui disent où en est la situation et ce qui la rend importante. Pas de liste,
  pas de « établi / non établi », pas de numérotation : un texte de journal, qui distingue sobrement ce qui est sûr de ce qui reste ouvert ;
- « episodes » : pour chaque épisode (même identifiant d'événement), une ou deux phrases sur ce qui a changé ce jour-là, dans les faits
  connus à cette date, sans reprendre une lecture que la compréhension actuelle ne soutient plus ;
- « hypotheses » : reformulées clairement, avec leur statut (ouverte, confirmée, affaiblie, invalidée) et, si elle a bougé, pourquoi ;
- « a_suivre » : deux à quatre éléments concrets à surveiller (une publication, une décision, une donnée).
Ne mentionne jamais « la page », « la carte », « le Desk » ni « l'événement » comme source : cite la source réelle (le communiqué,
le dépôt, le journal). Les pages des épisodes (titre, chapeau) font foi sur les faits : là où la compréhension actuelle dit moins qu'elles, suis les pages.
« regles_applicables » : règles de droit exactes, à ne jamais présenter comme inconnues. Jamais d'allusion aux corrections ou révisions du Desk, ni à la façon dont une source a été lue (titre, chapeau, extrait, flux) :
dis seulement qui affirme quoi. Aucun chiffre absent des éléments fournis. Français, phrases courtes.
""" + LIMITES


def narrate(tid: str) -> dict:
    """Page d'une histoire, rédigée comme un récit de son évolution, stockée dans threads.page."""
    t = thread(tid)
    eps = []
    for e in t["entries"]:
        if e["kind"] == "revision" or not e.get("event_id"):
            continue
        ev = db.q("SELECT page, card FROM events WHERE id=?", (e["event_id"],))
        pg = json.loads(ev[0]["page"]) if ev and ev[0]["page"] else None
        c = json.loads(ev[0]["card"]) if ev else {}
        eps.append({"event_id": e["event_id"], "date": e["at"][:10], "titre": (pg or {}).get("titre") or c.get("headline"),
                    "chapeau": (pg or {}).get("chapeau") or c.get("dek"), "statut": (pg or {}).get("statut"), "lecture_d_alors": e["change"]})
    s_, a_ = {"type": "string"}, lambda x: {"type": "array", "items": x}
    o = lambda props, req: {"type": "object", "properties": props, "required": req, "additionalProperties": False}
    schema = o({"titre": s_, "ou_en_est": s_, "episodes": a_(o({"event_id": s_, "ce_qui_change": s_}, ["event_id", "ce_qui_change"])),
                "hypotheses": a_(o({"texte": s_, "statut": {"type": "string", "enum": STATUTS}, "pourquoi": s_}, ["texte", "statut", "pourquoi"])),
                "a_suivre": a_(s_)}, ["titre", "ou_en_est", "episodes", "hypotheses", "a_suivre"])
    from veille.catalog import REGLES
    regles = [REGLES["controle"]] if any((json.loads(db.q("SELECT page FROM events WHERE id=?", (e["event_id"],))[0]["page"] or "{}").get("visuel") or {}).get("mechanism", {}).get("type") == "controle" for e in eps) else []
    user = json.dumps({"comprehension_actuelle": t["comprehension"], "hypotheses": t["hypotheses"], "questions": t["questions"], "episodes": eps,
                       "regles_applicables": regles}, ensure_ascii=False)
    r = call(ANALYSIS_MODEL, NARRATE_SYSTEM, user, max_tokens=8000, purpose="veille-analyse", ref=tid + ":recit", schema=schema, effort="medium")
    d = r["data"]
    known = {e["event_id"] for e in eps}
    d["episodes"] = [x for x in d["episodes"] if x["event_id"] in known]
    d["at"] = db.now()
    db.x("UPDATE threads SET page=?, title=COALESCE(NULLIF(?, ''), title) WHERE id=?", (json.dumps(d, ensure_ascii=False), d["titre"].strip()[:140], tid))
    return {**d, "cost": r["cost"]}
