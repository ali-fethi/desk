"""Articles apportés par Ali (y compris d'une publication à laquelle il est abonné).

- Le texte reste privé : il est conservé en local (veille.db), son événement a le statut « private » et n'apparaît jamais dans le fil.
- Confidentialité (paramètre DESK_IMPORT_API, défaut 1) : pour l'analyser, le texte est envoyé à l'API Anthropic, comme toute source
  analysée par le Desk ; avec DESK_IMPORT_API=0, il est seulement conservé, sans aucun envoi. Les recherches web de vérification ne
  contiennent qu'un libellé court de l'histoire (acteur et fait), jamais le texte de l'article.
- Un article importé n'est pas une source primaire parce qu'Ali l'a fourni : ses chiffres sont « rapportés par <publication> (article
  importé) ». Le Desk cherche indépendamment la source primaire et une couverture de référence, puis analyse l'ensemble.
- L'événement obtenu est rattaché aux histoires suivies et ouvert au professeur comme n'importe quel événement.
"""
from __future__ import annotations

import calendar
import hashlib
import json
import os
import re
import threading
import time

from veille import db
from veille.budget import ORIGIN, BudgetExceeded
from veille.config import TRIAGE_MODEL
from veille.llm import call

API_ALLOWED = os.environ.get("DESK_IMPORT_API", "1") != "0"
_running: dict[str, threading.Thread] = {}

META_SYSTEM = """Tu reçois le début d'un article de presse collé par un lecteur. Extrais ses métadonnées sans rien inventer (chaîne vide si
absent) : titre, publication (le journal), date de publication (AAAA-MM-JJ), « histoire » (libellé court et neutre en français : acteur
+ fait, ex. « Renault : émission obligataire de 750 M€ à 2032 »), acteur principal, domaine, catégorie, zone."""


def _meta_schema():
    from veille.analyse import CATEGORIES, DOMAINES
    s = {"type": "string"}
    return {"type": "object", "properties": {"titre": s, "publication": s, "date": s, "histoire": s, "company": s,
                                             "domaine": {"type": "string", "enum": DOMAINES}, "category": {"type": "string", "enum": CATEGORIES},
                                             "zone": {"type": "string", "enum": ["États-Unis", "Europe", "Golfe", "Asie", "Monde"]}},
            "required": ["titre", "publication", "date", "histoire", "company", "domaine", "category", "zone"], "additionalProperties": False}


def submit(text: str, url: str = "") -> dict:
    text = (text or "").strip()
    if len(text) < 300:
        raise ValueError("article trop court : colle le texte complet (au moins quelques paragraphes)")
    iid = "imp_" + hashlib.sha1(text[:5000].encode()).hexdigest()[:12]
    if db.q("SELECT 1 FROM items WHERE id=?", (iid,)):
        return {"id": iid, "status": "déjà importé"}
    db.upsert("items", {"id": iid, "source": "import", "publisher": "", "kind": "import", "url": url or f"import:{iid}", "title": text.split("\n", 1)[0][:200],
                        "summary": text, "published_at": db.now(), "fetched_at": db.now(), "status": "import-en-cours", "reason": "",
                        "zone": ""})
    if not API_ALLOWED:
        db.x("UPDATE items SET status='import-conserve', reason=? WHERE id=?", ("conservé sans analyse (DESK_IMPORT_API=0 : aucun envoi à l'API)", iid))
        return {"id": iid, "status": "conservé sans analyse"}
    th = threading.Thread(target=_run, args=(iid,), daemon=True, name=f"import-{iid}")
    _running[iid] = th
    th.start()
    return {"id": iid, "status": "en cours"}


def _run(iid: str):
    tok = ORIGIN.set("ali")   # déclenché par Ali : plafond du mois seulement
    try:
        db.x("UPDATE items SET reason=? WHERE id=?", ("analyse en cours", iid))
        r = analyse_import(iid)
        db.x("UPDATE items SET status='import-fait', event_id=?, reason=? WHERE id=?", (r["event"], json.dumps(r, ensure_ascii=False)[:500], iid))
    except BudgetExceeded as e:
        db.x("UPDATE items SET status='import-echec', reason=? WHERE id=?", (f"budget : {e}", iid))
    except Exception as e:
        db.x("UPDATE items SET status='import-echec', reason=? WHERE id=?", (f"{type(e).__name__}: {str(e)[:300]}", iid))
    finally:
        ORIGIN.reset(tok)


def analyse_import(iid: str) -> dict:
    from veille import analyse, editorial, histoires
    it = db.q("SELECT * FROM items WHERE id=?", (iid,))[0]
    text = it["summary"]
    m = call(TRIAGE_MODEL, META_SYSTEM, text[:6000], max_tokens=800, purpose="import", ref=iid, schema=_meta_schema(), effort="low",
             thinking={"type": "disabled"})["data"]
    pub = m["publication"] or "publication non précisée"
    when = (m["date"] + "T00:00:00Z") if len(m["date"]) == 10 else it["published_at"]
    tri = {"importance": 10, "keep": True, "histoire": m["histoire"], "domaine": m["domaine"], "category": m["category"], "company": m["company"],
           "zone": m["zone"], "reason": "article apporté par Ali"}
    db.x("UPDATE items SET title=?, publisher=?, published_at=?, company=?, zone=?, triage=? WHERE id=?",
         (m["titre"] or it["title"], f"{pub} (article importé)", when, m["company"], m["zone"], json.dumps(tri, ensure_ascii=False), iid))
    it = db.q("SELECT * FROM items WHERE id=?", (iid,))[0]
    # vérification indépendante : source primaire et couverture de référence, par un libellé court seulement
    g = {"histoire": m["histoire"], "company": m["company"], "domaine": m["domaine"], "items": [{**it, "kind": "import"}]}
    v = editorial.verify(g)
    extra = [{"role": "importe", "niveau": "importe", "publisher": f"{pub} (article importé)", "url": it["url"], "title": it["title"],
              "published_at": when, "text": text, "lu": "article collé par Ali"}]
    extra += ([v["primary_web"]] if v.get("primary_web") else [])
    norm = lambda x: re.sub(r"[^a-z0-9]", "", (x or "").lower())
    extra += [x for x in v["press"] if norm(x.get("publisher")) != norm(pub) and norm(pub) not in norm(x.get("url"))]   # l'article ne se vérifie pas par lui-même
    if v.get("primary"):
        p = v["primary"]
        src = analyse.read_source(p)
        extra.insert(1, {"role": "primaire", "niveau": "officiel", "publisher": p["publisher"], "url": p["url"], "title": p["title"],
                         "published_at": p["published_at"], "text": src["text"]})
    try:   # données du Desk d'abord
        from veille import donnees
        dp = donnees.pack(" ".join([m["histoire"], m["domaine"], m["titre"]]), when, m["company"])
        if dp:
            extra.insert(1, dp)
    except Exception:
        pass
    statut = "confirmé" if any(x["role"] == "primaire" for x in extra) else "rapporté"
    r = analyse.analyse(it, extra=extra, statut=statut, story={"histoire": m["histoire"], "domaine": m["domaine"]})
    from veille import redaction
    redaction.ensure_page(r["event"])
    db.x("UPDATE events SET status='private', published_at=? WHERE id=?", (db.now(), r["event"]))   # jamais dans le fil
    try:
        r["memoire"] = histoires.attach(r["event"])
    except Exception as e:
        r["memoire"] = {"error": str(e)[:160]}
    return {**r, "statut": statut, "sources_trouvees": [x["publisher"] for x in extra[1:]]}


def imports(limit=20) -> list[dict]:
    rows = db.q("SELECT id, title, publisher, published_at, fetched_at, status, event_id, reason FROM items WHERE kind='import' ORDER BY fetched_at DESC LIMIT ?", (limit,))
    for r in rows:
        if r["status"] == "import-en-cours" and not (_running.get(r["id"]) and _running[r["id"]].is_alive()) and \
                time.time() - calendar.timegm(time.strptime(r["fetched_at"], "%Y-%m-%dT%H:%M:%SZ")) > 1200:
            r["status"] = "import-echec"
            r["reason"] = "analyse interrompue (serveur redémarré)"
    return rows
