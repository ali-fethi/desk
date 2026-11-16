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

import hashlib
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
    """Choix éditorial : note pondérée, ajustée par l'angle (lecture de banquier d'affaires : préférence pour les sujets d'entreprise ; une
    actualité macro importante passe toujours, sans quota), puis équilibre des domaines."""
    from veille.lecture import ANGLE, ANGLE_BONUS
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
            angle = ANGLE.get(g.get("category") or "", "neutre")
            g["angle"] = angle
            g["adjusted"] = round(g["score"] + ANGLE_BONUS[angle] - DOMAIN_PENALTY * count.get(g["domaine"], 0), 2)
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
        r = rows[0] if rows else analyse._edgar_recent(cik, t0)
        if r:
            return r
    return _edgar_fts(g["company"], max(i["published_at"] for i in g["items"]))


EDGAR_FORMS = "8-K,6-K,S-1,S-1/A,F-1,F-1/A,424B4,424B1,SC TO-T,SC TO-T/A,SC 14D9,DEFM14A,425,SC 13D"


def _edgar_fts(company: str, when: str, days: int = 21):
    """Dépôt SEC de l'acteur, par la recherche plein texte d'EDGAR : pour toute société qui dépose à la SEC, même hors de la liste suivie
    (ex. un document d'enregistrement d'introduction en Bourse). Renvoie un élément au format de la veille, ou None."""
    from urllib.parse import quote
    from veille.fetch import get
    name = (company or "").strip()
    if len(name) < 3:
        return None
    t0 = datetime.fromisoformat(when.replace("Z", "+00:00"))
    url = (f"https://efts.sec.gov/LATEST/search-index?q=%22{quote(name)}%22&forms={quote(EDGAR_FORMS)}&dateRange=custom"
           f"&startdt={(t0 - timedelta(days=days)).date()}&enddt={(t0 + timedelta(days=1)).date()}")
    try:
        hits = json.loads(get(url, ttl_s=3600, category="veille")[0]).get("hits", {}).get("hits", [])
    except Exception:
        return None
    key = analyse._company_key(name)
    for h in sorted(hits, key=lambda h: h["_source"].get("file_date", ""), reverse=True):
        src = h["_source"]
        names = " ".join(src.get("display_names") or [])
        if key and f" {key} " not in f" {analyse._company_key(names)} ":
            continue
        acc, fname = h["_id"].split(":", 1)
        cik = str(int((src.get("ciks") or ["0"])[0]))
        if fname.lower().startswith(("ex", "exhibit")) and src.get("form") not in ("8-K", "6-K"):
            continue   # le document principal, pas une annexe
        base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}"
        row = {"id": hashlib.sha1(f"edgar|{base}".encode()).hexdigest()[:16], "source": "edgar", "publisher": "SEC EDGAR", "kind": "filing",
               "url": f"{base}/{fname}", "title": f"{names} : {src.get('form')} du {src.get('file_date')}", "summary": "",
               "published_at": f"{src.get('file_date')}T21:00:00Z", "cik": cik.zfill(10), "company": name, "form": src.get("form"), "items": "",
               "status": "filtered", "reason": "source primaire retrouvée par la recherche plein texte d'EDGAR", "fetched_at": db.now()}
        if not db.q("SELECT 1 FROM items WHERE id=?", (row["id"],)):
            db.upsert("items", row)
        return db.q("SELECT * FROM items WHERE id=?", (row["id"],))[0]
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


# institutions souvent nommées en français dans les histoires → libellé de leur domaine
INSTITUTIONS = {"aie": "iea", "iea": "iea", "fmi": "imf", "imf": "imf", "bce": "ecb", "ecb": "ecb", "fed": "federalreserve", "réserve fédérale": "federalreserve",
                "banque d'angleterre": "bankofengland", "boe": "bankofengland", "opep": "opec", "opec": "opec", "banque mondiale": "worldbank",
                "bri": "bis", "ocde": "oecd", "oecd": "oecd", "commission européenne": "europa", "sec": "sec", "amf": "amf-france", "insee": "insee",
                "trésor américain": "treasury", "eurostat": "europa", "banque de france": "banque-france", "bundesbank": "bundesbank"}


def is_primary_for(url: str, published: str | None, g: dict) -> tuple[bool, str]:
    """Une page officielle n'est la source primaire d'une histoire que si elle émane de son acteur (ou de l'institution qu'elle nomme)
    et qu'elle date de l'histoire. Cause des attributions fausses du 13/11 : tout résultat « officiel » à peine ressemblant était
    accepté (un billet de la Banque mondiale pour l'AIE, un PDF du FMI de 1999 pour la BCE)."""
    host = web._host(url)
    labels = {re.sub(r"[^a-z0-9-]", "", x) for x in host.split(".")}
    text = f"{g.get('company') or ''} {g.get('histoire') or ''}".lower()
    owners = {v for k, v in INSTITUTIONS.items() if re.search(rf"(?<![a-zà-ÿ]){re.escape(k)}(?![a-zà-ÿ])", text)}
    tier, _ = web.tier_of(url, g.get("company") or "")
    mine = (tier == "officiel" and web.tier_of(url, "")[0] != "officiel") or bool(owners & labels) or any(o in host for o in owners if len(o) > 4)
    if not mine:
        return False, f"{host} n'est ni l'acteur de l'histoire ni l'institution qu'elle nomme"
    if not published:
        return False, "date de publication inconnue"
    when = max(i["published_at"] for i in g["items"])
    d = abs((datetime.fromisoformat(published.replace("Z", "+00:00")) - datetime.fromisoformat(when.replace("Z", "+00:00"))).days)
    if d > 4:
        return False, f"publiée à {d} jours de l'histoire"
    return True, "ok"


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
            for r in [x for x in res["resultats"] if x["niveau"] == "officiel"][:3]:
                if "ni l'acteur" in is_primary_for(r["url"], None, g)[1]:
                    continue    # pas l'émetteur : inutile de lire la page
                try:
                    d = web.fetch(r["url"], ref="primaire:" + g["histoire"][:60], entity=g["company"])
                    ok, why = is_primary_for(r["url"], d["published_at"], g)
                    if not ok:
                        out.setdefault("primaires_ecartees", []).append(f"{r['url']} : {why}")
                        continue
                    out["primary_web"] = {"role": "primaire", "niveau": "officiel", "publisher": r["titre_source"], "url": r["url"], "title": d["title"],
                                          "published_at": d["published_at"] or when, "text": d["text"], "lu": "page officielle"}
                    break
                except Exception:
                    continue
            if not out.get("primary_web"):
                off = [x for x in res["extraits"] if x["niveau"] == "officiel" and "ni l'acteur" not in is_primary_for(x["url"], None, g)[1]]
                if off:
                    # extraits officiels de l'acteur, sans date établie : ils ne fondent pas à eux seuls une « source primaire » datée
                    out["press"].append({"role": "presse", "niveau": "reference", "publisher": off[0]["titre_source"] + " (extraits, date non établie)",
                                         "url": off[0]["url"], "title": off[0]["titre"], "published_at": when, "text": "\n".join(off[0]["extraits"]),
                                         "lu": "extraits cités par la recherche web"})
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


def reanalyse(event_id: str) -> dict:
    """Refait vérification et analyse d'un événement publié avec les règles actuelles, sous le même identifiant."""
    e = db.q("SELECT * FROM events WHERE id=?", (event_id,))[0]
    lead = db.q("SELECT * FROM items WHERE id=?", (e["item_id"],))[0]
    items = [lead] + db.q("SELECT * FROM items WHERE event_id=? AND id != ?", (e["item_id"], e["item_id"]))
    tri = json.loads(lead.get("triage") or "{}")
    g = {"histoire": e.get("story") or tri.get("histoire") or e["title"], "company": e.get("company") or tri.get("company") or "",
         "domaine": e.get("domain") or tri.get("domaine") or "autre", "items": items, "score": tri.get("importance", 0),
         "category": e.get("category") or tri.get("category")}
    return publish(g, lead_id=lead["id"])


def _primary_used(primary: dict | None) -> dict | None:
    """Événement publié depuis moins de 30 jours qui a déjà ce document pour source primaire (ou pour élément de tête)."""
    if not primary:
        return None
    for e in db.q("SELECT id, item_id, published_at, sources FROM events WHERE status='published' AND published_at >= datetime('now','-30 days')"):
        if e["item_id"] == primary["id"] or any(x.get("role") == "primaire" and x.get("url") == primary["url"] for x in json.loads(e["sources"] or "[]")):
            return e
    return None


def publish(g, lead_id: str | None = None) -> dict:
    """Vérifie puis analyse une histoire choisie ; marque ses éléments."""
    ids = [i["id"] for i in g["items"]]
    v = verify(g)
    if not v["statut"]:
        db.x(f"UPDATE items SET status='unverified', reason=? WHERE id IN ({','.join('?' * len(ids))})",
             ["connue seulement par des sources secondaires : ni source primaire ni titre de référence"] + ids)
        return {"histoire": g["histoire"], "status": "non vérifiable", "domaine": g["domaine"]}
    score = lambda i: json.loads(i.get("triage") or "{}").get("importance", 0)
    used = None if lead_id else _primary_used(v.get("primary"))
    if used:   # le document primaire sert déjà un événement récent : pas de nouvel événement daté du dépôt (doublon Anthropic du 16 nov.)
        newer = [i for i in g["items"] if i["kind"] == "press" and i["published_at"] > used["published_at"]]
        older = [i["id"] for i in g["items"] if i not in newer]
        if older:
            db.x(f"UPDATE items SET status='corroborates', event_id=? WHERE id IN ({','.join('?' * len(older))})", [used["item_id"]] + older)
        if not newer:
            return {"histoire": g["histoire"], "status": "déjà couvert", "event": used["id"], "domaine": g["domaine"]}
        p = v["primary"]   # la presse postérieure ouvre un épisode à sa propre date ; le dépôt reste une source jointe
        v["primary"] = None
        v["primary_web"] = {"role": "primaire", "niveau": "officiel", "publisher": p["publisher"], "url": p["url"], "title": p["title"],
                            "published_at": p["published_at"], "text": analyse.read_source(p)["text"]}
        g = {**g, "items": newer}
        ids = [i["id"] for i in newer]
    lead = (next(i for i in g["items"] if i["id"] == lead_id) if lead_id else None) or v["primary"] or \
        max((i for i in g["items"] if i["kind"] == "press"), key=lambda i: (web.tier_of_item(i)[0] == "reference", score(i)))
    if lead_id and v.get("primary") and v["primary"]["id"] != lead_id:   # même identifiant d'événement : la source primaire passe en source jointe
        p = v["primary"]
        v["primary_web"] = {"role": "primaire", "niveau": "officiel", "publisher": p["publisher"], "url": p["url"], "title": p["title"],
                            "published_at": p["published_at"], "text": analyse.read_source(p)["text"]}
    extra = ([v["primary_web"]] if v.get("primary_web") else []) + v["press"]
    try:   # données du Desk d'abord : séries choisies pour l'histoire, telles qu'elles étaient disponibles à sa date
        from veille import donnees
        when = max(i["published_at"] for i in g["items"])
        dp = donnees.pack(" ".join([g["histoire"], g.get("domaine") or "", " ".join(i["title"] for i in g["items"][:6])]), when, g.get("company") or "",
                          g.get("category"))
        if dp:
            extra.insert(0, dp)
    except Exception:
        pass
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
    if r.get("status") in ("published", "held"):   # le rédacteur en chef compose la page (ou, à défaut, une page simple)
        from veille import redaction
        pg = redaction.ensure_page(r["event"])
        r["page"] = "simple" if pg.get("simple") else pg.get("profondeur")
    return {"histoire": g["histoire"], "domaine": g["domaine"], "score": g["score"], "statut": v["statut"], **r}
