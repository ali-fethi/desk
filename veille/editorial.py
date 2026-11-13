"""Rédaction du Desk : de l'actualité qui compte à l'événement publié.

1. Découverte : presse de référence, agrégateurs, dépôts, communiqués et publications officielles (veille.collect).
2. Sélection éditoriale : chaque élément est noté sur quatre critères (importance économique, implications financières, intérêt
   analytique, potentiel d'apprentissage ; veille.analyse.triage), regroupé par histoire ; les histoires sont choisies par note,
   avec un équilibre des domaines (un domaine déjà très présent dans les dernières 24 h est pénalisé). La fréquence médiatique
   n'est pas un critère.
3. Vérification : remonter à la source primaire (élément officiel déjà collecté, dépôt EDGAR, ou recherche web d'un communiqué,
   d'un dépôt, des conditions définitives) ; à défaut, une information rapportée par un titre de référence est publiée comme
   telle, attribuée ; une histoire connue seulement par des sources secondaires n'est pas publiée.
4. Analyse : veille.analyse.analyse, sur l'ensemble des sources, chaque chiffre gardant la nature de sa source.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

from veille import analyse, db, web
from veille.analyse import KEEP_SCORE
from veille.budget import BudgetExceeded

PRIMARY_KINDS = ("filing", "regulatory", "official", "wire")
DOMAIN_PENALTY = 0.75          # par événement du même domaine publié dans les 24 h ou déjà choisi dans ce passage
STOP = set("le la les de des du un une et en à au aux pour par sur avec sans plus son sa ses the of and to in on for a".split())


def _tok(s):
    return {w for w in re.findall(r"[a-z0-9à-ÿ€$]+", (s or "").lower()) if w not in STOP and len(w) > 1}


def _sim(a, b):
    ta, tb = _tok(a), _tok(b)
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


def stories(days=4) -> list[dict]:
    """Éléments triés regroupés par histoire (libellé proposé par le tri, rapproché par similarité)."""
    rows = db.q("SELECT * FROM items WHERE status IN ('kept','triaged') AND triage IS NOT NULL AND published_at >= datetime('now', ?) "
                "ORDER BY published_at DESC", (f"-{days} days",))
    groups: list[dict] = []
    for r in rows:
        t = json.loads(r["triage"] or "{}")
        h = t.get("histoire") or r["title"]
        g = next((g for g in groups if _sim(g["histoire"], h) >= 0.5 or (t.get("company") and t.get("company") == g["company"]
                                                                       and g["domaine"] == t.get("domaine") and _sim(g["histoire"], h) >= 0.3)), None)
        if not g:
            g = {"histoire": h, "company": t.get("company", ""), "domaine": t.get("domaine", "autre"), "category": t.get("category"),
                 "zone": t.get("zone") or r.get("zone"), "items": [], "score": 0.0, "reason": t.get("reason", "")}
            groups.append(g)
        g["items"].append(r)
        if t.get("importance", 0) > g["score"]:
            g.update(score=t["importance"], reason=t.get("reason", ""), category=t.get("category"), zone=t.get("zone") or g["zone"])
    for g in groups:
        g["sources"] = len({i["publisher"] for i in g["items"]})
    return groups


MERGE_SYSTEM = """Tu reçois des libellés d'histoires d'actualité numérotés. Regroupe ceux qui racontent la MÊME histoire (même acteur et même fait,
même si l'angle ou la langue diffère : « rumeur de fusion Tesla-SpaceX » et « SpaceX absorberait Tesla » sont la même histoire ; deux
opérations différentes d'un même acteur ne le sont pas ; deux acteurs différents sur un même thème non plus : l'alerte d'une banque
centrale et la proposition d'un autre régulateur sont deux histoires). Dans le doute, ne regroupe pas. Renvoie seulement les groupes
d'au moins deux numéros."""
MERGE_SCHEMA = {"type": "object", "properties": {"groupes": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}}},
                "required": ["groupes"], "additionalProperties": False}


def merge(pool: list[dict]) -> list[dict]:
    """Doublons d'histoires (angles, langues, titres différents) fusionnés par un appel léger ; la meilleure note est gardée."""
    if len(pool) < 2:
        return pool
    from veille.config import ANALYSIS_MODEL
    from veille.llm import call
    lst = [{"n": i, "histoire": g["histoire"], "acteur": g["company"]} for i, g in enumerate(pool)]
    r = call(ANALYSIS_MODEL, MERGE_SYSTEM, json.dumps(lst, ensure_ascii=False), max_tokens=3000, purpose="veille-tri", ref="fusion-histoires",
             schema=MERGE_SCHEMA, effort="low")
    gone = set()
    for grp in r["data"]["groupes"]:
        grp = [i for i in grp if 0 <= i < len(pool) and i not in gone]
        if len(grp) < 2:
            continue
        head = max(grp, key=lambda i: pool[i]["score"])
        for i in grp:
            if i != head:
                pool[head]["items"] += pool[i]["items"]
                gone.add(i)
        pool[head]["sources"] = len({it["publisher"] for it in pool[head]["items"]})
    return [g for i, g in enumerate(pool) if i not in gone]


def _covered(g) -> bool:
    """Histoire déjà publiée (ou déjà examinée) : on ne la refait pas."""
    ids = [i["id"] for i in g["items"]]
    if db.q(f"SELECT 1 FROM items WHERE id IN ({','.join('?' * len(ids))}) AND status IN ('published','flat','held','unverified','corroborates')", ids):
        return True
    recent = db.q("SELECT story, title FROM events WHERE detected_at >= datetime('now','-5 days')")
    return any(_sim(g["histoire"], e.get("story") or e["title"]) >= 0.5 for e in recent)


def select(n: int) -> list[dict]:
    """Choix éditorial : note pondérée, puis équilibre des domaines (aucun domaine privilégié par défaut)."""
    recent = db.q("SELECT domain FROM events WHERE status='published' AND published_at >= datetime('now','-1 day')")
    count: dict[str, int] = {}
    for e in recent:
        if e.get("domain"):
            count[e["domain"]] = count.get(e["domain"], 0) + 1
    pool = [g for g in stories() if g["score"] >= KEEP_SCORE and not _covered(g)]
    pool = merge(sorted(pool, key=lambda g: g["score"], reverse=True)[:60])
    chosen = []
    while pool and len(chosen) < n:
        for g in pool:
            g["adjusted"] = round(g["score"] - DOMAIN_PENALTY * count.get(g["domaine"], 0), 2)
        pool.sort(key=lambda g: (g["adjusted"], g["score"]), reverse=True)
        g = pool.pop(0)
        if g["adjusted"] < KEEP_SCORE - 1:
            break
        chosen.append(g)
        count[g["domaine"]] = count.get(g["domaine"], 0) + 1
    return chosen


# ------------------------------------------------------------------ vérification
def _primary_in_db(g):
    for i in g["items"]:
        if i["kind"] in PRIMARY_KINDS:
            return i
    key = analyse._company_key(g["company"])
    if len(key) < 4:
        return None
    t0 = max(datetime.fromisoformat(i["published_at"].replace("Z", "+00:00")) for i in g["items"])
    lo, hi = (t0 - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ"), (t0 + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    for p in db.q("SELECT * FROM items WHERE kind IN ('wire','official','filing','regulatory') AND published_at BETWEEN ? AND ? ORDER BY published_at DESC", (lo, hi)):
        if f" {key} " in f" {analyse._company_key(p['title'])} " or f" {key} " in f" {analyse._company_key(p.get('company') or '')} ":
            if _sim(g["histoire"], p["title"]) >= 0.1 or p["kind"] in ("filing", "regulatory"):
                return p
    cik = analyse._match_company(g["company"])
    if cik:
        rows = db.q("SELECT * FROM items WHERE source='edgar' AND cik=? AND published_at BETWEEN ? AND ? ORDER BY published_at DESC", (cik, lo, hi))
        return rows[0] if rows else analyse._edgar_recent(cik, t0)
    return None


def _press_text(item) -> dict:
    """Article de presse : texte lisible si le site le permet, sinon titre et chapeau du flux (murs payants respectés)."""
    tier, pub = web.tier_of_item(item)
    name = re.sub(r"\s*\(via .*\)$", "", item["publisher"] or "") or pub
    base = {"role": "presse", "niveau": tier, "publisher": name, "url": item["url"], "title": item["title"], "published_at": item["published_at"]}
    try:
        if tier == "reference" and "news.google.com" not in item["url"]:
            d = web.fetch(item["url"], purpose="web-lecture", ref=item["id"])
            if len(d["text"]) > 800:
                return {**base, "text": d["text"], "lu": "article"}
    except Exception as e:
        base["lecture"] = str(e)[:160]
    if "news.google.com" in item["url"]:  # agrégateur : seul le titre de l'éditeur est lisible
        return {**base, "text": re.sub(r"\s+-\s+[^-]+$", "", item["title"]), "lu": "titre seulement (via un agrégateur)"}
    return {**base, "text": f"{item['title']}\n{item.get('summary') or ''}", "lu": "titre et chapeau du flux"}


def verify(g) -> dict:
    """Sources d'une histoire : primaire si possible, presse de référence sinon ; statut confirmé / rapporté / non vérifiable.
    Une recherche web (une seule, deux requêtes au plus) complète ce que la collecte n'a pas : la source primaire, et une couverture
    de référence lisible (article accessible, ou extraits cités mot pour mot par la recherche)."""
    out = {"primary": None, "press": [], "statut": None, "web": []}
    p = _primary_in_db(g)
    out["primary"] = p
    refs = sorted((i for i in g["items"] if i["kind"] == "press" and web.tier_of_item(i)[0] == "reference"),
                  key=lambda i: ("news.google.com" in i["url"], i["published_at"]))
    out["press"] = [_press_text(i) for i in refs[:2]]
    if not p or not any(x.get("lu") == "article" for x in out["press"]):
        when = max(i["published_at"] for i in g["items"])
        try:
            res = web.search(f"{g['company']} {g['histoire']}".strip(), ref="verif:" + g["histoire"][:60], max_uses=2, entity=g["company"], recent_days=4,
                             question=f"Quels sont les faits et chiffres établis sur : {g['histoire']} ? Qui l'annonce officiellement, qui le rapporte ?")
        except BudgetExceeded:
            raise
        except Exception as e:
            res = {"resultats": [], "extraits": []}
            out["web_error"] = str(e)[:200]
        out["web"] = res["resultats"]
        if not p:  # source primaire : page officielle lisible, sinon ses extraits cités
            for r in [x for x in res["resultats"] if x["niveau"] == "officiel"][:2]:
                try:
                    d = web.fetch(r["url"], ref="primaire:" + g["histoire"][:60], entity=g["company"])
                    out["primary_web"] = {"role": "primaire", "niveau": "officiel", "publisher": r["titre_source"], "url": r["url"], "title": d["title"],
                                          "published_at": d["published_at"] or when, "text": d["text"], "lu": "page officielle"}
                    break
                except Exception:
                    continue
            if not out.get("primary_web"):
                off = [x for x in res["extraits"] if x["niveau"] == "officiel"]
                if off:
                    out["primary_web"] = {"role": "primaire", "niveau": "officiel", "publisher": off[0]["titre_source"], "url": off[0]["url"], "title": off[0]["titre"],
                                          "published_at": when, "text": "\n".join(off[0]["extraits"]), "lu": "extraits cités par la recherche web"}
        have = {x["url"] for x in out["press"]}
        for r in [x for x in res["resultats"] if x["niveau"] == "reference" and x["url"] not in have][:2]:
            try:
                d = web.fetch(r["url"], ref="presse:" + g["histoire"][:60])
                if len(d["text"]) > 800:
                    out["press"].append({"role": "presse", "niveau": "reference", "publisher": r["titre_source"], "url": r["url"], "title": d["title"],
                                         "published_at": d["published_at"] or when, "text": d["text"], "lu": "article"})
                    have.add(r["url"])
                    break
            except Exception:
                continue
        for x in res["extraits"]:
            if x["niveau"] == "reference" and x["url"] not in have:
                out["press"].append({"role": "presse", "niveau": "reference", "publisher": x["titre_source"], "url": x["url"], "title": x["titre"],
                                     "published_at": when, "text": "\n".join(x["extraits"]), "lu": "extraits cités par la recherche web"})
                have.add(x["url"])
    out["press"] = out["press"][:4]
    if out["primary"] or out.get("primary_web"):
        out["statut"] = "confirmé"
    elif any(x["niveau"] == "reference" for x in out["press"]):
        out["statut"] = "rapporté"
    return out


def publish(g) -> dict:
    """Vérifie puis analyse une histoire choisie ; marque ses éléments."""
    ids = [i["id"] for i in g["items"]]
    v = verify(g)
    if not v["statut"]:
        db.x(f"UPDATE items SET status='unverified', reason=? WHERE id IN ({','.join('?' * len(ids))})",
             ["connue seulement par des sources secondaires : ni source primaire ni titre de référence"] + ids)
        return {"histoire": g["histoire"], "status": "non vérifiable", "domaine": g["domaine"]}
    score = lambda i: json.loads(i.get("triage") or "{}").get("importance", 0)
    lead = v["primary"] or max((i for i in g["items"] if i["kind"] == "press"), key=lambda i: (web.tier_of_item(i)[0] == "reference", score(i)))
    extra = ([v["primary_web"]] if v.get("primary_web") else []) + v["press"]
    tri = json.loads(lead.get("triage") or "{}") or {}
    if not tri:  # la source primaire retrouvée n'a pas été triée : elle hérite du tri de l'histoire
        best = max((json.loads(i["triage"] or "{}") for i in g["items"]), key=lambda t: t.get("importance", 0))
        db.x("UPDATE items SET triage=? WHERE id=?", (json.dumps(best, ensure_ascii=False), lead["id"]))
        lead = db.q("SELECT * FROM items WHERE id=?", (lead["id"],))[0]
    r = analyse.analyse(lead, extra=extra, statut=v["statut"], story={"histoire": g["histoire"], "domaine": g["domaine"]})
    others = [i for i in ids if i != lead["id"]]
    if others:
        db.x(f"UPDATE items SET status='corroborates', event_id=? WHERE id IN ({','.join('?' * len(others))})", [lead["id"]] + others)
    if r.get("status") == "published":   # mémoire : suite d'une histoire suivie, nouvelle histoire, ou fait indépendant
        try:
            from veille import histoires
            r["memoire"] = histoires.attach(r["event"])
        except BudgetExceeded:
            raise
        except Exception as e:
            r["memoire"] = {"error": f"{type(e).__name__}: {str(e)[:160]}"}
    return {"histoire": g["histoire"], "domaine": g["domaine"], "score": g["score"], "statut": v["statut"], **r}
