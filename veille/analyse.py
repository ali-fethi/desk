"""Tri (modèle léger), remontée à la source primaire, analyse (modèle intermédiaire), vérification des chiffres."""
from __future__ import annotations

import hashlib
from pathlib import Path
import json
import re
import time
from datetime import datetime, timedelta, timezone

import warnings

from bs4 import XMLParsedAsHTMLWarning

from ingest.textify import html_to_blocks

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
from veille import db
from veille.catalog import CATALOG, TYPES, validate
from veille.collect import watchlist
from veille.config import ANALYSIS_MODEL, TRIAGE_MODEL
from veille.fetch import get
from veille.llm import call

_M = Path(__file__).resolve().parent.parent / "refs" / "METHODES.md"
# les accolades sont doublées : le texte passe par str.format
METHODES = (_M.read_text(encoding="utf-8") if _M.exists() else "(synthèse des méthodes absente)").replace("{", "{{").replace("}", "}}")

from veille.lecture import CATEGORIES, GRILLES, HIERARCHIE, INFORMER_ENSEIGNER  # noqa: E402  (rubriques sans « autre », hiérarchie des angles)

# =====================================================================================================
# Tri
# =====================================================================================================
# Ce que les données disponibles NE démontrent PAS : à dire, jamais à affirmer (repris par l'analyse, la mémoire et l'enquête)
LIMITES = """- Limites de démonstration (dis-les au lieu d'affirmer) :
  * « le marché anticipe une hausse / une baisse des taux directeurs » exige des anticipations de taux (futures sur fed funds, OIS) :
    le Desk n'en a pas ; une hausse des rendements est compatible avec plusieurs explications, elle ne le démontre pas → « non démontré » ;
  * le 2 ans et le 10 ans seuls n'isolent pas la prime de terme ; l'estimation Kim-Wright (THREEFYTP10) est un modèle, à présenter comme tel ;
  * une conclusion causale tirée de comparables imparfaits (autre maturité, autre format, indice large, résidu de quelques points de base)
    n'est pas établie → « rien ne permet de conclure » ;
  * un mouvement de marché d'une semaine n'est pas une tendance."""

DOMAINES = ["fusions-acquisitions", "marchés", "macro et banques centrales", "actions et résultats", "private equity et capital-risque",
            "tech et IA", "stratégie d'entreprise", "géopolitique économique", "financement et dette", "réglementation",
            "énergie et matières premières", "immobilier", "banque et assurance"]

TRIAGE_SYSTEM = """Tu es le rédacteur en chef d'une intelligence financière, pas un agrégateur. Ton lecteur : un analyste en banque d'affaires
basé à Dubaï, exigeant, qui veut comprendre les entreprises, les transactions et l'économie à travers l'actualité, et construire son propre
jugement. Les sujets d'entreprise (fusions-acquisitions, introductions en Bourse, résultats, mouvements stratégiques, private equity,
direction et gouvernance) sont le cœur de la sélection ; la macro et les marchés restent présents quand ils comptent vraiment.
""" + HIERARCHIE + """

Tu reçois des éléments bruts : titres de presse, dépôts, communiqués, publications officielles. Pour chacun, note quatre critères de 0 à 10 :
- economique : l'importance économique (taille, effet sur un secteur, un marché, une économie, des milliers d'emplois ou des milliards) ;
- financier : les implications financières (valorisation, coût du capital, structure, flux, risque de crédit, politique monétaire) ;
- analytique : l'intérêt pour un analyste (un raisonnement à faire, une question non évidente, un précédent, une rupture) ;
- apprentissage : ce qu'on apprend d'un mécanisme en le suivant (une notion de finance expliquée par un cas réel).
Repères : une transaction structurante (taille, prix, logique contestable), des résultats qui changent la thèse d'un grand groupe, le départ
d'un dirigeant central, une introduction en Bourse majeure, une décision de banque centrale majeure, un tournant réglementaire : 8-10.
Une variation de taux, de spread ou d'indice sans décision ni fait d'entreprise : rarement plus de 6, sauf choc réel.
Une émission obligataire de routine d'une société bien notée, aux conditions de marché : analytique faible (2-4) sauf ce qui la rend singulière.
La fréquence médiatique n'est PAS un critère : un sujet repris partout mais vide reste bas ; un sujet peu couvert mais lourd de sens monte.
Écarte : faits divers, consommation courante, politique sans portée économique, rubriques pratiques, opinions sans fait nouveau, rumeurs vagues.

Pour chaque élément, donne aussi :
- « histoire » : un libellé court et neutre, en français, de l'histoire sous-jacente (acteur + fait), identique pour les éléments qui
  racontent la même histoire (ex. « Renault : émission obligataire de 750 M€ à 2032 ») ;
- « domaine », « category » (la nature de l'événement ; un mouvement d'entreprise qui n'est ni transaction, ni résultats, ni gouvernance
  relève de « stratégie d'entreprise »), « company » (l'acteur principal, vide sinon), « zone » ;
- « reason » : une phrase sur ce qui rend l'histoire importante ou non, en français.
Juge sur le titre, le résumé et l'extrait fournis ; n'invente rien."""

TRIAGE_SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "object", "properties": {
    "id": {"type": "string"}, "economique": {"type": "integer"}, "financier": {"type": "integer"}, "analytique": {"type": "integer"},
    "apprentissage": {"type": "integer"}, "histoire": {"type": "string"}, "domaine": {"type": "string", "enum": DOMAINES},
    "category": {"type": "string", "enum": CATEGORIES}, "company": {"type": "string"}, "zone": {"type": "string", "enum": ["États-Unis", "Europe", "Golfe", "Asie", "Monde"]},
    "reason": {"type": "string"}},
    "required": ["id", "economique", "financier", "analytique", "apprentissage", "histoire", "domaine", "category", "company", "zone", "reason"],
    "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False}
WEIGHTS = {"economique": 0.35, "financier": 0.30, "analytique": 0.20, "apprentissage": 0.15}
KEEP_SCORE = 6.0


def editorial_score(t: dict) -> float:
    return round(sum(WEIGHTS[k] * max(0, min(10, t.get(k, 0))) for k in WEIGHTS), 2)


def triage(batch_size=40):
    cands = db.q("SELECT id, source, publisher, kind, zone, url, title, summary, published_at, company, form, items FROM items WHERE status='candidate' ORDER BY published_at DESC LIMIT 400")
    out = {"triaged": 0, "kept": 0, "cost": 0.0}
    for i in range(0, len(cands), batch_size):
        chunk = cands[i:i + batch_size]
        payload = [{k: v for k, v in c.items() if v and k != "url"} for c in chunk]
        for p, c in zip(payload, chunk):
            p["summary"] = (p.get("summary") or "")[:400]
            if c["kind"] != "press":
                p["extrait"] = peek(c)
        r = call(TRIAGE_MODEL, TRIAGE_SYSTEM, json.dumps(payload, ensure_ascii=False), max_tokens=8000, purpose="veille-tri",
                 ref=f"batch:{chunk[0]['id']}", schema=TRIAGE_SCHEMA, effort="low", thinking={"type": "disabled"})
        out["cost"] += r["cost"]
        got = {x["id"]: x for x in r["data"]["items"]}
        for c in chunk:
            t = got.get(c["id"])
            if not t:
                continue
            t["importance"] = editorial_score(t)        # note éditoriale pondérée, calculée par le Desk
            t["keep"] = t["importance"] >= KEEP_SCORE
            status = "kept" if t["keep"] else "triaged"
            db.x("UPDATE items SET status=?, triage=?, reason=? WHERE id=?", (status, json.dumps(t, ensure_ascii=False), t["reason"], c["id"]))
            out["triaged"] += 1
            out["kept"] += int(t["keep"])
    return out


BOILER = re.compile(r"(check the appropriate box|securities registered pursuant|emerging growth company|commission file number|"
                    r"i\.r\.s\. employer|former name or former address|written communications pursuant|soliciting material|"
                    r"pre-commencement communications|indicate by check mark|exact name of registrant)", re.I)


def peek(item, n=2200) -> str:
    """Début utile de la source primaire, pour trier sur le fond et pas seulement sur le titre (aucun modèle)."""
    try:
        parts = read_source(item)["parts"]
    except Exception as e:
        return f"(source illisible : {type(e).__name__})"
    out = []
    for name, txt in parts:
        lines = [ln for ln in txt.split("\n") if len(ln) > 25 and not BOILER.search(ln)]
        body = " ".join(lines)
        m = re.search(r"\bItem\s+[1-8]\.\d\d\b", body)  # 8-K : sauter la page de garde
        if m and not re.search(r"ex[-_]?99", name, re.I):
            body = body[m.start():]
        out.append(body[: n // len(parts) + 200])
    return " … ".join(out)[:n]


# =====================================================================================================
# Remontée à une source primaire (presse → EDGAR)
# =====================================================================================================
SUFFIX = re.compile(r"\b(inc|corp|corporation|co|company|ltd|plc|holdings?|group|the|class [a-z]|n\.?v|s\.?a|ag|se|lp|llc)\b\.?", re.I)


def _name_index():
    idx = {}
    for cik, w in watchlist().items():
        n = SUFFIX.sub("", w["name"].lower()).replace(",", " ").replace(".", " ")
        n = re.sub(r"\s+", " ", n).strip()
        if len(n) >= 4:
            idx[n] = cik
    return idx


def _match_company(text):
    t = " " + re.sub(r"[^a-z0-9& ]", " ", (text or "").lower()) + " "
    best = None
    for n, cik in _name_index().items():
        if f" {n} " in t and (best is None or len(n) > len(best[0])):
            best = (n, cik)
    return best[1] if best else None


def _company_key(name):
    n = SUFFIX.sub("", (name or "").lower()).replace(",", " ").replace(".", " ")
    return re.sub(r"\s+", " ", n).strip()


def link_press():
    """Règle de confirmation : une détection presse retenue doit remonter à une source primaire de la même société (± 3 jours) :
    dépôt SEC, communiqué de l'entreprise (fil de communiqués) ou communiqué d'une institution. Sinon elle reste non vérifiée."""
    stats = {"linked": 0, "unverified": 0}
    for it in db.q("SELECT * FROM items WHERE status='kept' AND kind='press'"):
        tri = json.loads(it["triage"] or "{}")
        t0 = datetime.fromisoformat(it["published_at"].replace("Z", "+00:00"))
        lo, hi = (t0 - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ"), (t0 + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        primary = None
        key = _company_key(tri.get("company", ""))
        if len(key) >= 4:  # communiqué de l'entreprise ou d'une institution qui la nomme
            for p in db.q("SELECT * FROM items WHERE kind IN ('wire','official','filing','regulatory') AND published_at BETWEEN ? AND ? ORDER BY published_at DESC", (lo, hi)):
                if f" {key} " in f" {_company_key(p['title'])} " or f" {key} " in f" {_company_key(p.get('company') or '')} ":
                    primary = p
                    break
        cik = None if primary else (_match_company(tri.get("company", "")) or _match_company(it["title"]))
        if cik:
            rows = db.q("SELECT * FROM items WHERE source='edgar' AND cik=? AND published_at BETWEEN ? AND ? ORDER BY published_at DESC", (cik, lo, hi))
            primary = rows[0] if rows else _edgar_recent(cik, t0)
        if primary:
            db.x("UPDATE items SET status='corroborates', event_id=?, reason=? WHERE id=?", (primary["id"], f"remonte à {primary['url']}", it["id"]))
            if primary["status"] in ("filtered", "triaged", "candidate", "clustered"):
                tri2 = {**tri, "importance": max(tri.get("importance", 6), 6), "reason": f"signalé par la presse ({it['publisher']}) : {it['title'][:120]}"}
                db.x("UPDATE items SET status='kept', triage=? WHERE id=?", (json.dumps(tri2, ensure_ascii=False), primary["id"]))
            stats["linked"] += 1
        else:
            db.x("UPDATE items SET status='unverified', reason=? WHERE id=?", ("aucune source primaire trouvée (dépôt, communiqué de l'entreprise ou d'une institution, ± 3 jours)", it["id"]))
            stats["unverified"] += 1
    return stats


def _edgar_recent(cik, t0):
    """Dernier 8-K/FWP de la société autour de la date, depuis l'index officiel de la SEC (pas encore dans notre flux)."""
    try:
        txt, _ = get(f"https://data.sec.gov/submissions/CIK{cik}.json", ttl_s=3600)
        rec = json.loads(txt)["filings"]["recent"]
    except Exception:
        return None
    for i in range(min(40, len(rec["form"]))):
        if rec["form"][i] not in ("8-K", "FWP", "424B2", "424B5"):
            continue
        d = datetime.fromisoformat(rec["acceptanceDateTime"][i].replace("Z", "+00:00"))
        if not (t0 - timedelta(days=3) <= d <= t0 + timedelta(days=1)):
            continue
        acc = rec["accessionNumber"][i]
        url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{acc}-index.htm"
        w = watchlist()[cik]
        row = {"id": hashlib.sha1(f"edgar|{url}".encode()).hexdigest()[:16], "source": "edgar", "publisher": "SEC EDGAR", "kind": "filing",
               "url": url, "title": f"{w['name']} ({w['ticker']}) : {rec['form'][i]}" + (f", rubriques {rec['items'][i]}" if rec["items"][i] else ""),
               "summary": "", "published_at": d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "cik": cik, "company": w["name"],
               "form": rec["form"][i], "items": rec["items"][i], "status": "candidate", "fetched_at": db.now()}
        if not db.q("SELECT 1 FROM items WHERE id=?", (row["id"],)):
            db.upsert("items", row)
        return db.q("SELECT * FROM items WHERE id=?", (row["id"],))[0]
    return None


# =====================================================================================================
# Lecture de la source primaire
# =====================================================================================================
def _text_of(html: str) -> str:
    return "\n".join(b["text"] for b in html_to_blocks(html.encode("utf-8", "replace")))


def read_source(item) -> dict:
    """Texte intégral de la source primaire (dépôt EDGAR : document principal + communiqué en annexe 99)."""
    parts = []
    if item["source"] == "edgar":
        base = item["url"].rsplit("/", 1)[0]
        listing = json.loads(get(base + "/index.json", ttl_s=None)[0])
        names = [x["name"] for x in listing["directory"]["item"] if x["name"].lower().endswith((".htm", ".html"))
                 and "index" not in x["name"].lower() and not re.fullmatch(r"R\d+\.htm", x["name"])]
        ex99 = [n for n in names if re.search(r"ex[-_]?99|exhibit99|dex99", n, re.I)]
        doc = item["url"].rsplit("/", 1)[1]
        if doc.lower().endswith((".htm", ".html")) and "index" not in doc.lower():
            main = [doc]   # l'élément désigne déjà son document principal (ex. un S-1 retrouvé par la recherche plein texte)
        else:
            main = [n for n in names if n not in ex99 and not re.search(r"ex[-_]?\d|exhibit|exfiling", n, re.I)]
            main.sort(key=lambda n: 0 if re.search(r"8k|8-k|fwp|424b|s-?1|f-?1|sc ?to", n, re.I) else 1)
        for n in (ex99[:2] + main[:1]) or names[:1]:
            html, _ = get(f"{base}/{n}", ttl_s=None)
            parts.append((n, _text_of(html)))
    elif item["url"].lower().endswith(".pdf"):
        import subprocess
        import tempfile
        pdf, _ = get(item["url"], ttl_s=None, binary=True)
        with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
            f.write(pdf)
            f.flush()
            out = subprocess.run(["pdftotext", "-q", "-enc", "UTF-8", f.name, "-"], capture_output=True, timeout=60)
        txt = re.sub(r"[ \t]+", " ", out.stdout.decode("utf-8", "replace"))
        parts.append((item["url"].rsplit("/", 1)[-1], "\n".join(ln.strip() for ln in txt.split("\n") if ln.strip())))
    else:
        html, _ = get(item["url"], ttl_s=None)
        parts.append((item["url"], _text_of(html)))
    text = "\n\n".join(f"[Document : {n}]\n{t}" for n, t in parts)
    sid = "src_" + hashlib.sha1(item["url"].encode()).hexdigest()[:12]
    db.upsert("sources", {"id": sid, "url": item["url"], "title": item["title"], "publisher": item["publisher"], "published_at": item["published_at"],
                          "fetched_at": db.now(), "text": text[:400_000], "sha": hashlib.sha256(text.encode()).hexdigest()})
    return {"id": sid, "text": text, "parts": parts}


# =====================================================================================================
# Analyse
# =====================================================================================================
ANALYSIS_SYSTEM = """Tu es l'analyste du Desk, un environnement financier personnel. Ton lecteur est un analyste en banque d'affaires exigeant.
Tu reçois un développement financier et le texte intégral de sa source primaire. Produis une carte d'événement EN FRANÇAIS.

""" + HIERARCHIE.replace("{", "{{").replace("}", "}}") + """

""" + INFORMER_ENSEIGNER.replace("{", "{{").replace("}", "}}") + """

""" + GRILLES.replace("{", "{{").replace("}", "}}") + """

Ce qui compte :
- Une interprétation, pas un résumé. Dis ce que ça change, pour qui (émetteur, porteurs, concurrents, prêteurs, épargnants, la Fed…),
  et pourquoi maintenant (ce qui rend l'événement significatif aujourd'hui). Une idée par point, deux phrases au plus, concrètes.
- Le titre est court, comme dans une publication financière de référence : 70 caractères au plus, le fait et son sens, sans « selon »,
  sans deux-points en cascade, sans nom de journal. Le chapeau (« dek ») dit en une phrase pourquoi ça compte.
- L'attribution (« attribution ») est une étiquette, pas un titre : qui le dit, en quelques mots (« Communiqué de Renault », « Rapporté par le
  FT et Bloomberg », « Données FRED et discours de la Fed »).
- Données du Desk d'abord : une source role="donnees" donne les séries du Desk (FRED, BCE : taux, inflation, emploi, croissance…), le
  cours de clôture du jour et les multiples calculés par le Desk, et l'historique financier déposé des sociétés, tels qu'ils étaient
  disponibles à la date. Pour tout chiffre qu'elles couvrent (une inflation, un taux de chômage, un niveau de taux, une variation, un
  cours, un multiple), cite CES valeurs et utilise « calculs », plutôt que d'attribuer le chiffre à la presse (« l'inflation d'octobre,
  selon CNBC » est une faute quand l'indice est dans les données du Desk). Une variation « non disponible » alors que les données sont là
  est une faute.
{limites}
- Sources : elles sont numérotées (<source n="…">). « role="importe" » = un article apporté par le lecteur : information rapportée par sa
  publication, à attribuer, jamais une source primaire ; confronte-le aux autres sources (confirme, nuance ou contredit). « role="primaire" » = l'émetteur, un dépôt, une institution : ce qu'elle dit est un fait
  vérifié. « role="presse" » = un titre de référence : ce qu'il dit est une information RAPPORTÉE, à attribuer dans le texte (« selon le
  Financial Times… »), jamais présentée comme confirmée. Si « statut » vaut « rapporté » (aucune source primaire), le titre reste court et
  au conditionnel quand il le faut (« Anthropic viserait… »), l'attribution porte la source, le texte attribue chaque fait (« selon… ») ; la mise en garde rappelle que l'information n'est pas confirmée officiellement. Une presse lue
  seulement par son titre et son chapeau (lecture="titre et chapeau du flux") ne donne que ce qu'elle écrit là.
- Exactitude absolue :
  * Tout chiffre que tu donnes figure dans « figures », avec « source » = le numéro de la source citée et la citation EXACTE (copiée
    caractère pour caractère) d'un passage de CETTE source qui le contient, et « raw » = le nombre tel qu'il est écrit dans la citation (ex. « 2.5 », « 4.75 », « 1,250 »). « value » = ce nombre
    sans séparateur de milliers. « unit » parmi : %, pb, $, M$, Md$, €, M€, Md€, £, M£, Md£, actions, M actions, Md actions, x, jours, ans, points, pts (points de pourcentage : l'écart entre deux
    parts ou deux marges, ex. une marge qui passe de 70 % à 67,5 % recule de 2,5 pts), emplois, personnes.
    Jamais d'unité vague : un « trillion » (en français « billion ») de dollars s'écrit en Md$ (value 4200 pour « $4.2 trillion », raw
    « 4.2 ») ; un nombre sans unité claire ne se met pas dans « figures ».
    Exemple : citation « aggregate principal amount of $2.5 billion », raw « 2.5 », value 2.5, unit « Md$ ».
  * Un total, un écart, un ratio ou une variation que la source n'écrit pas (ex. somme de cinq tranches) : déclare-le dans « calculs »
    (opération + indices des chiffres d'entrée) ; le Desk le calcule lui-même à partir des chiffres vérifiés. Un calcul peut reprendre
    le résultat d'un calcul précédent : son indice est (nombre de chiffres dans « figures ») + (rang du calcul, à partir de 0).
    Vérifie que les entrées correspondent exactement au libellé (« part dans le total » = chiffre ÷ total). Tu peux alors l'écrire,
    arrondi, dans la carte (« près de 4 Md$ » si le calcul donne 3,996). Opérations : {ops}.
  * N'écris dans la carte AUCUN chiffre absent de « figures » ou de « calculs ». Pas de chiffre de mémoire, pas de contexte chiffré extérieur à la source.
  * Le raisonnement financier général est permis (mécanismes, conséquences probables), présenté comme tel, jamais comme un fait sourcé.
  * Si la source ne permet pas de conclure, dis-le dans « caveat ».
- Mécanisme : choisis dans le catalogue celui qui aide le plus à comprendre. « params_json » est un objet JSON écrit en texte avec ses
  paramètres ; un paramètre « …_fig » est l'indice (à partir de 0) d'un chiffre de « figures ». Exemple :
  {{"coupon_fig": 0, "yield_fig": 1, "maturity": "2031-11-15"}}. Le mécanisme doit éclairer la thèse centrale de la carte, pas illustrer des chiffres au hasard :
  transaction → transaction (prix, agrégat de la cible, synergies : le multiple payé) ; résultats → resultats (croissance et marge
  décomposées) ; introduction en Bourse → ipo ; offre publique → controle ; émission obligataire → bond_sensitivity ou treasury_spread ;
  discours ou décision de banque centrale → real_rate ou series_chart ; statistique publiée → data_revision ou series_chart ; rachat,
  dividende, émission d'actions → dilution, scenario ou comparison. Une comparaison n'a de sens qu'entre grandeurs comparables. Pas de
  courbe de taux ou d'indice pour un sujet d'entreprise, sauf si elle change la décision ou la valeur.
  Choisis « none » (params_json « {{}} ») si rien n'est adapté. Catalogue :
{catalog}
- Raisonner avant de représenter (« raisonnement », à remplir AVANT le reste) : le type d'événement ; ce qui mérite vraiment d'être
  compris ici (l'implication non triviale) ; la représentation qui aide le plus à le comprendre (simulation seulement si elle apporte une
  compréhension en plus, sinon comparaison, chronologie ou analyse) ; et les données nécessaires que les sources primaires ne donnent pas
  (consensus, prix de marché, estimations futures…) : elles se signalent, elles ne se simulent jamais.
- Les bonnes questions (« questions_cles », une ou deux, pas plus) : les questions les plus importantes pour CET événement précis,
  celles qui décident de sa portée et qu'un excellent analyste chercherait à trancher (ex. pour une émission obligataire : pourquoi
  emprunter maintenant, ces conditions sont-elles chères face à des titres comparables, que change-t-elle au profil de crédit). Jamais
  une liste générique. Pour chacune : pourquoi elle compte, et où le Desk devrait chercher pour y répondre. La carte peut les poser sans
  y répondre : une enquête du Desk les traitera.
- Un calcul trivial (coupon × nominal, somme de tranches) n'est pas une analyse : ne le mets en avant que s'il éclaire une question clé.
- Applique la méthode du type d'événement ci-dessous (questions de l'analyste, calculs à partir de chiffres [P] ou dérivés [D] ; tout
  ce qui est [M] est signalé dans « donnees_manquantes », jamais estimé). Pas de recommandation d'achat ou de vente.
- Liens (« liens ») : parmi « evenements_recents », ceux qui ont un lien financier réel avec celui-ci (même secteur ou concurrent,
  même canal de financement, effet d'une décision de banque centrale sur des émissions, même acheteur ou vendeur…). Une phrase qui dit
  le mécanisme du lien. Aucun lien forcé : liste vide si rien de solide.
- Trois questions qu'un analyste curieux poserait ensuite (« questions »), courtes.
- L'angle (« angle ») : en une phrase, ce que CET événement permet réellement de comprendre (un mécanisme, une tension, un précédent),
  choisi selon l'événement et non selon un modèle. Il guide la carte et les visuels.
- Comprendre (« comprendre ») : deux ou trois temps, de l'essentiel au plus technique, pour qu'un lecteur exigeant saisisse le mécanisme
  en jeu à travers ce cas (ex. « Ce que paie vraiment l'émetteur », « Pourquoi le spread compte plus que le coupon », « Ce que le marché
  anticipe »). Titre court, deux ou trois phrases chacun, aucun chiffre hors « figures » et « calculs ». Pas de leçon plaquée.
- Second visuel (« mechanism2 ») : seulement s'il éclaire un AUTRE aspect que le premier (ex. une chronologie après une décomposition,
  une comparaison après une simulation) ; sinon « none ». Jamais décoratif.
La date du jour est le {today}.

# Méthodes par type d'événement (synthèse de anthropics/financial-services, adaptée aux sources du Desk)
{methodes}"""


REPAIR_SYSTEM = """Tu corriges une carte d'événement financier écrite en français. Certains nombres du texte ne figurent pas parmi les chiffres
vérifiés (citation exacte retrouvée dans la source, ou calcul du Desk marqué « calcule »). Réécris le titre, le chapeau, les trois points et la mise en garde pour que CHAQUE
nombre écrit soit l'un des chiffres vérifiés (même valeur, éventuellement arrondie) ; sinon remplace-le par une formulation sans nombre
(« plusieurs tranches », « environ un dixième », « près de quatre milliards » est INTERDIT : pas de nombre en lettres non plus).
Ne fais aucun calcul, n'ajoute aucune information. Garde le sens, la précision et le ton ; mêmes titres de points."""
REPAIR_SCHEMA = {"type": "object", "properties": {
    "headline": {"type": "string"}, "dek": {"type": "string"}, "caveat": {"type": "string"},
    "points": {"type": "array", "items": {"type": "object", "properties": {"title": {"type": "string", "enum": ["Ce qui change", "Pour qui", "Pourquoi maintenant"]},
                                                                          "text": {"type": "string"}}, "required": ["title", "text"], "additionalProperties": False}}},
    "required": ["headline", "dek", "points", "caveat"], "additionalProperties": False}


OPS = {"somme": "somme des chiffres (même unité)", "difference": "premier moins second (même unité)", "ratio": "premier divisé par second (même unité) → x",
       "part_pct": "premier en % du second (même unité)", "variation_pct": "variation en % du second (ancien) au premier (nouveau)",
       "applique_pct": "un taux en % appliqué à un montant (ex. coupon × nominal)"}


def compute(calcs, figs):
    """Chiffres calculés par le Desk à partir de chiffres vérifiés uniquement ; le calcul est tracé (opération, entrées, formule)."""
    out, refused = [], []
    for c in calcs or []:
        try:
            pool = figs + out  # un calcul peut reprendre le résultat d'un calcul précédent (ex. part d'une tranche dans le total calculé)
            ins = [pool[i] for i in c["inputs"]]
            lab = c["label"].lower()
            if c["op"] in ("part_pct", "ratio") and any(w in lab for w in ("total", "ensemble", "somme")) and not (
                    ins[1].get("calc", {}).get("op") == "somme" or any(w in ins[1]["label"].lower() for w in ("total", "ensemble", "somme", "aggregate"))):
                raise ValueError("le libellé parle d'un total mais le dénominateur n'en est pas un")
            if not ins or not all(f["verified"] for f in ins):
                raise ValueError("entrée non vérifiée")
            us = {f["unit"] for f in ins}
            op = c["op"]
            fmt = lambda f: f"{f['value']:g} {f['unit']}"
            if op == "somme":
                if len(us) != 1 or len(ins) < 2: raise ValueError("unités différentes")
                v, unit, formula = sum(f["value"] for f in ins), ins[0]["unit"], " + ".join(fmt(f) for f in ins)
            elif op in ("difference", "ratio", "part_pct", "variation_pct"):
                if len(ins) != 2 or len(us) != 1: raise ValueError("deux chiffres de même unité")
                a, b = ins[0]["value"], ins[1]["value"]
                RATE = re.compile(r"taux|rendement|yield|spread|coupon|inflation|oat|bund|treasury|obligat|swap|sofr|euribor|fed funds|directeur|marge de crédit", re.I)
                if op == "difference" and us == {"%"} and all(RATE.search(f["label"]) for f in ins):
                    # l'écart entre deux TAUX se lit en points de base ; entre deux parts (capital, marché, marge) il reste en points de %
                    out.append({"label": c["label"], "value": round((a - b) * 100, 4), "unit": "pb", "period": "", "quote": "", "raw": "", "verified": True,
                                "calc": {"op": op, "formula": f"({fmt(ins[0])} − {fmt(ins[1])}) × 100", "inputs": [{"label": f["label"], "value": f["value"], "unit": f["unit"], "quote": f["quote"]} for f in ins]}})
                    continue
                if op != "difference" and b == 0: raise ValueError("division par zéro")
                v, unit, formula = {"difference": (a - b, "pts" if us == {"%"} else ins[0]["unit"], f"{fmt(ins[0])} − {fmt(ins[1])}"),
                                    "ratio": (a / b if b else 0, "x", f"{fmt(ins[0])} ÷ {fmt(ins[1])}"),
                                    "part_pct": (a / b * 100 if b else 0, "%", f"{fmt(ins[0])} ÷ {fmt(ins[1])} × 100"),
                                    "variation_pct": ((a / b - 1) * 100 if b else 0, "%", f"({fmt(ins[0])} ÷ {fmt(ins[1])} − 1) × 100")}[op]
            elif op == "applique_pct":
                pct = [f for f in ins if f["unit"] == "%"]
                amt = [f for f in ins if f["unit"] != "%"]
                if len(ins) != 2 or len(pct) != 1: raise ValueError("un taux et un montant")
                v, unit, formula = pct[0]["value"] / 100 * amt[0]["value"], amt[0]["unit"], f"{fmt(pct[0])} × {fmt(amt[0])}"
            else:
                raise ValueError("opération inconnue")
            out.append({"label": c["label"], "value": round(v, 6), "unit": unit, "period": "", "quote": "", "raw": "", "verified": True,
                        "calc": {"op": op, "formula": formula, "inputs": [{"label": f["label"], "value": f["value"], "unit": f["unit"], "quote": f["quote"]} for f in ins]}})
        except (ValueError, KeyError, IndexError, TypeError) as e:
            refused.append(f"{c.get('label')} : {e}")
    return out, refused


JUDGE_SYSTEM = """Tu évalues la qualité d'une carte d'analyse financière écrite pour un analyste en banque d'affaires exigeant.
Juge l'intelligence financière, pas le style. Barème 0, 1 ou 2 pour chaque critère :
- implications : dit ce que l'événement change concrètement (prix, coût du capital, structure, concurrence, politique), au-delà du fait ;
- pour_qui : nomme des acteurs précis et ce que chacun y gagne ou y perd ;
- pourquoi_maintenant : explique le moment (contexte, calendrier, cycle), pas une généralité ;
- liens : relie l'événement à un mécanisme ou à d'autres faits de façon pertinente (0 si aucun lien ou lien forcé) ;
- pas_un_resume : 2 si la carte interprète, 0 si elle paraphrase la source.
Un commentaire d'une phrase sur le point le plus faible."""
JUDGE_SCHEMA = {"type": "object", "properties": {k: {"type": "integer"} for k in ("implications", "pour_qui", "pourquoi_maintenant", "liens", "pas_un_resume")}
                | {"commentaire": {"type": "string"}},
                "required": ["implications", "pour_qui", "pourquoi_maintenant", "liens", "pas_un_resume", "commentaire"], "additionalProperties": False}
JUDGE_MODEL = TRIAGE_MODEL
FLAT_SCORE = 6  # sur 10


def _flat(q) -> bool:
    return isinstance(q.get("score"), int) and (q["score"] < FLAT_SCORE or q.get("pas_un_resume") == 0)


DEEPEN_SYSTEM = """Tu réécris une carte d'analyse financière jugée trop plate (critique fournie). Le lecteur est un analyste en banque d'affaires.
Approfondis l'interprétation à partir de la source : ce que l'événement change concrètement (coût du capital, structure financière,
concurrence, politique), pour qui précisément, les conséquences moins évidentes, le moment, et les incertitudes que la source laisse.
N'ajoute AUCUN nombre absent de « chiffres_autorises » (pas de nombre en lettres non plus). Garde les titres des trois points.
Les liens avec « evenements_recents » ne sont permis que s'ils sont réels."""


def judge(card, item) -> dict:
    """Note de qualité de l'analyse (modèle léger, quelques dixièmes de centime) : sert à mesurer, jamais à bloquer."""
    payload = {"source": {k: item.get(k) for k in ("title", "publisher", "zone")},
               "carte": {k: card.get(k) for k in ("headline", "dek", "points", "liens", "caveat")}}
    r = call(JUDGE_MODEL, JUDGE_SYSTEM, json.dumps(payload, ensure_ascii=False), max_tokens=1500, purpose="veille-tri", ref=item["id"] + ":juge",
             schema=JUDGE_SCHEMA, effort="low", thinking={"type": "disabled"})
    q = {k: max(0, min(2, int(v))) if isinstance(v, (int, float)) else v for k, v in r["data"].items()}
    q["score"] = sum(q[k] for k in ("implications", "pour_qui", "pourquoi_maintenant", "liens", "pas_un_resume"))  # sur 10
    q["_cost"] = r["cost"]
    return q


QUESTION_SOURCES = ["dépôts précédents", "historique financier", "découpage par activité", "commentaires du management", "concurrents",
                    "données de marché", "événements liés", "recherches d'Ali"]


def analysis_schema():
    return {"type": "object", "properties": {
        "headline": {"type": "string"}, "dek": {"type": "string"},
        "points": {"type": "array", "items": {"type": "object", "properties": {"title": {"type": "string", "enum": ["Ce qui change", "Pour qui", "Pourquoi maintenant"]},
                                                                                  "text": {"type": "string"}}, "required": ["title", "text"], "additionalProperties": False}},
        "category": {"type": "string", "enum": CATEGORIES}, "importance": {"type": "integer"},
        "figures": {"type": "array", "items": {"type": "object", "properties": {
            "label": {"type": "string"}, "raw": {"type": "string"}, "value": {"type": "number"}, "unit": {"type": "string"},
            "period": {"type": "string"}, "quote": {"type": "string"}, "source": {"type": "integer"}},
            "required": ["label", "raw", "value", "unit", "period", "quote", "source"], "additionalProperties": False}},
        "calculs": {"type": "array", "items": {"type": "object", "properties": {
            "label": {"type": "string"}, "op": {"type": "string", "enum": list(OPS)}, "inputs": {"type": "array", "items": {"type": "integer"}}},
            "required": ["label", "op", "inputs"], "additionalProperties": False}},
        "mechanism": {"type": "object", "properties": {"type": {"type": "string", "enum": TYPES + ["none"]}, "why": {"type": "string"},
                                                       "params_json": {"type": "string"}},
                      "required": ["type", "why", "params_json"], "additionalProperties": False},
        "mechanism2": {"type": "object", "properties": {"type": {"type": "string", "enum": TYPES + ["none"]}, "why": {"type": "string"},
                                                        "params_json": {"type": "string"}},
                       "required": ["type", "why", "params_json"], "additionalProperties": False},
        "angle": {"type": "string"}, "attribution": {"type": "string"},
        "comprendre": {"type": "array", "items": {"type": "object", "properties": {"titre": {"type": "string"}, "texte": {"type": "string"}},
                                                  "required": ["titre", "texte"], "additionalProperties": False}},
        "questions": {"type": "array", "items": {"type": "string"}},
        "entities": {"type": "array", "items": {"type": "string"}},
        "raisonnement": {"type": "object", "properties": {
            "type_evenement": {"type": "string", "enum": ["résultats", "fusion-acquisition", "introduction en Bourse", "capital", "private equity", "stratégie", "gouvernance",
                                                           "dette", "banque centrale", "statistique", "marchés", "réglementation", "géopolitique"]},
            "a_comprendre": {"type": "string"}, "representation": {"type": "string"},
            "donnees_manquantes": {"type": "array", "items": {"type": "string"}},
            "questions_cles": {"type": "array", "items": {"type": "object", "properties": {
                "question": {"type": "string"}, "pourquoi": {"type": "string"},
                "ou_chercher": {"type": "array", "items": {"type": "string", "enum": QUESTION_SOURCES}}},
                "required": ["question", "pourquoi", "ou_chercher"], "additionalProperties": False}}},
            "required": ["type_evenement", "a_comprendre", "representation", "donnees_manquantes", "questions_cles"], "additionalProperties": False},
        "liens": {"type": "array", "items": {"type": "object", "properties": {"event_id": {"type": "string"}, "pourquoi": {"type": "string"}},
                                             "required": ["event_id", "pourquoi"], "additionalProperties": False}},
        "caveat": {"type": "string"}},
        "required": ["headline", "dek", "points", "category", "importance", "figures", "calculs", "raisonnement", "mechanism", "mechanism2", "angle", "attribution",
                     "comprendre", "questions", "entities", "liens", "caveat"],
        "additionalProperties": False}


def _norm(s):
    s = (s or "").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("–", "-").replace("—", "-").replace("\xa0", " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def _num(raw):
    r0 = raw.strip()
    neg = bool(re.fullmatch(r"\$?\s*\(.*\)\s*\S*", r0)) or r0.startswith("-") or r0.startswith("−")   # (104,039) : convention comptable d'un montant négatif
    r = re.sub(r"[^\d,.]", "", r0.replace("\u202f", "").replace("\xa0", ""))                      # « 13,086,672,593 shares », « $ 70.00 »
    if not r:
        return None
    v = _num_core(r)
    return -v if (v is not None and neg) else v


def _num_core(r):
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", r):
        r = r.replace(",", "")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3}){2,}(,\d+)?|-?\d{1,3}(\.\d{3})+,\d+", r):   # 1.250,5 ou 7.427.991 (mais 5.200 reste 5,2)
        r = r.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d+,\d{1,2}|-?\d+,\d{4,}", r):          # virgule décimale : 69,3 ; 81,16 (trois chiffres après la virgule : séparateur de milliers)
        r = r.replace(",", ".")
    try:
        return float(r)
    except ValueError:
        return None


SCALE = {"k$": 1e3, "M$": 1e6, "Md$": 1e9, "M€": 1e6, "Md€": 1e9, "M actions": 1e6, "Md actions": 1e9}


def verify_figures(figs, text):
    """Un chiffre est vérifié si sa citation figure telle quelle dans la source et contient le nombre annoncé."""
    nt = _norm(text)
    out = []
    for i, f in enumerate(figs):
        q, raw = _norm(f["quote"]), f["raw"].strip()
        n = _num(raw)
        v = float(f["value"])
        # la valeur peut être exprimée dans l'échelle de l'unité : « $3,995,715,000 » noté 3 995,715 M$ ou 3,995715 Md$
        # même nombre, signe compris ou non (une « perte nette » s'écrit (104,039) dans les comptes et 104 039 M$ dans le libellé)
        same = n is not None and any(abs(abs(n) - abs(v) * k) <= 1e-9 * max(1, abs(n)) for k in (1, SCALE.get(f["unit"], 1)))
        ok = bool(q) and len(q) >= 12 and q in nt and raw.lower() in q and same
        out.append({**f, "id": f"fig{i}", "verified": ok})
    return out


DIGITS = re.compile(r"\d[\d,.   ]*\d|\d")


def _unsourced_numbers(card, figs):
    """Chiffres présents dans le texte de la carte mais absents des chiffres vérifiés (hors années et petits ordinaux)."""
    ok = set()
    for f in figs:
        if f["verified"]:  # un montant peut s'écrire en M$ ou en Md$ dans le texte
            ok |= {round(f["value"] * k, 6) for k in ((1, 1e-3, 1e3) if f.get("unit") in SCALE else (1,))}
            ok |= {abs(o) for o in list(ok)}      # une baisse calculée (−29,1 %) s'écrit « un recul d'environ 29 % »
            if f.get("unit") == "%" and abs(f["value"]) < 10:      # un écart de taux de 0,12 point s'écrit aussi « 12 pb »
                ok |= {round(abs(f["value"]) * 100, 6)}
            if f.get("unit") == "pb":
                ok |= {round(abs(f["value"]) / 100, 6)}
    text = " ".join([card["headline"], card["dek"], *[p["text"] for p in card["points"]], card.get("caveat", "")])
    bad = []
    for m in DIGITS.finditer(text):
        before, after = text[max(0, m.start() - 12):m.start()].lower(), text[m.end():m.end() + 3]
        if re.match(r"-[A-Z]", after) or re.search(r"(exhibit|annexe|item|rubrique|form|formulaire)\s*$", before):
            continue  # identifiants (8-K, Exhibit 99.1, rubrique 5.02), pas des chiffres
        if re.match(r"^\d{1,2}$", m.group()) and re.match(r"\s*(er\s+)?(ans?|mois|semaines?|jours?|tranches?|fois|trimestres?|membres?|sociétés?|banques?|pays|étapes?|"
                                                           r"janv|févr|fevr|mars|avr|mai|juin|juil|août|aout|sept|oct|nov|déc|dec)",
                                                           text[m.end():m.end() + 14].lower()):
            continue  # petits dénombrements (4 tranches, 12 ans) : contexte, pas des chiffres financiers
        s = m.group().replace(" ", "").replace(" ", "").replace(" ", "")
        v = _num(s.replace(",", ".")) if s.count(",") == 1 and "." not in s else _num(s)
        if v is None or (1900 <= v <= 2100 and float(v).is_integer()) or v in (1, 2, 3):
            continue
        if round(v, 6) not in ok and not any(abs(v - o) <= 0.051 * max(1, abs(o)) for o in ok):
            bad.append(m.group())
    return bad


def _sources(item, extra) -> list[dict]:
    """Sources d'un événement, numérotées : la primaire d'abord (texte intégral), puis la presse (attribuée)."""
    srcs = []
    if item["kind"] not in ("press", "import"):
        p = read_source(item)
        srcs.append({"id": p["id"], "role": "primaire", "niveau": "officiel", "publisher": item["publisher"], "url": item["url"], "title": item["title"],
                     "published_at": item["published_at"], "text": p["text"]})
    for x in extra or []:
        sid = "src_" + hashlib.sha1(x["url"].encode()).hexdigest()[:12]
        db.upsert("sources", {"id": sid, "url": x["url"], "title": x.get("title"), "publisher": x.get("publisher"), "published_at": x.get("published_at"),
                              "fetched_at": db.now(), "text": (x.get("text") or "")[:400_000], "sha": hashlib.sha256((x.get("text") or "").encode()).hexdigest()})
        srcs.append({**x, "id": sid})
    if not srcs:
        raise ValueError("aucune source lisible")
    return srcs


LONG_KEYS = ["the offering", "price range", "initial public offering price", "concurrent private placement", "use of proceeds", "net proceeds",
             "summary consolidated financial", "selected financial", "total revenue", "net loss", "net income", "operating loss", "free cash flow",
             "capitalization", "dilution", "shares outstanding", "outstanding after this offering", "consideration", "per share in cash",
             "purchase price", "merger agreement", "termination fee", "financing", "guidance", "outlook", "run-rate revenue was", "revenue was",
             "to be outstanding after this offering", "backlog", "voting power", "detient", "détient", "seuil"]


def long_excerpt(text: str, budget: int) -> str:
    """Extrait d'un document long : son début (page de garde, résumé), puis les passages les plus denses en notions financières
    clés et en chiffres, dans l'ordre du document."""
    head_n = budget // 4
    low = text.lower()
    cands = {}
    for k in LONG_KEYS:
        for m in re.finditer(re.escape(k), low):
            a = max(head_n, (m.start() - 500) // 500 * 500)
            cands.setdefault(a, set()).add(k)
    scored = []
    for a, ks in cands.items():
        seg = text[a:a + 2200]
        digits = len(re.findall(r"\d[\d,.]*", seg))
        scored.append((len(ks) * 3 + min(digits, 40) / 10, a))
    scored.sort(reverse=True)
    picked, used = [], head_n
    for _, a in scored:
        if used + 2200 > budget:
            break
        if any(abs(a - b) < 2200 for b in picked):
            continue
        picked.append(a)
        used += 2200
    return "\n".join([text[:head_n]] + ["[…] " + text[a:a + 2200] for a in sorted(picked)])


def verify_figures_multi(figs, srcs):
    """Chaque chiffre est vérifié dans la source qu'il cite ; sa nature suit celle de la source (vérifié, ou rapporté par un titre de référence).
    Une source secondaire ne fonde jamais un chiffre."""
    out = []
    for i, f in enumerate(figs):
        k = f.get("source", 0)
        s = srcs[k] if isinstance(k, int) and 0 <= k < len(srcs) else None
        v = verify_figures([f], s["text"])[0] if s else {**f, "verified": False}
        v["id"] = f"fig{i}"
        if s and s.get("niveau") == "secondaire":
            v["verified"] = False
        if s:
            v["nature"] = "verifie" if s["role"] in ("primaire", "donnees") else "rapporte"   # presse ou article importé : rapporté, attribué
            v["source_publisher"] = s.get("publisher")
        out.append(v)
    return out


def analyse(item, extra=None, statut=None, story=None) -> dict:
    tri = json.loads(item["triage"] or "{}")
    srcs = _sources(item, extra)
    statut = statut or ("confirmé" if any(x["role"] == "primaire" for x in srcs) else "rapporté")
    room = {"primaire": 50_000, "presse": 10_000, "importe": 40_000, "donnees": 8_000}
    for x in srcs:   # document très long (prospectus, rapport annuel) : début et passages financiers clés, pas une troncature aveugle
        if x["role"] == "primaire" and len(x.get("text") or "") > room["primaire"]:
            x["text_extrait"] = long_excerpt(x["text"], room["primaire"])
    excerpt = "\n\n".join(f'<source n="{i}" role="{x["role"]}" niveau="{x.get("niveau")}" titre_source="{x.get("publisher")}" date="{x.get("published_at")}"'
                           f'{(" lecture=" + chr(34) + x["lu"] + chr(34)) if x.get("lu") else ""}>\n{(x.get("text_extrait") or x.get("text") or "")[:room[x["role"]]]}\n</source>'
                           for i, x in enumerate(srcs))
    src = {"id": srcs[0]["id"], "text": "\n\n".join(x.get("text") or "" for x in srcs)}
    recent = db.q("SELECT id, title, category, zone FROM events WHERE status='published' AND id != ? AND published_at >= datetime('now','-10 days') "
                  "ORDER BY published_at DESC LIMIT 25", ("ev_" + item["id"],))
    user = json.dumps({"element": {k: item[k] for k in ("title", "publisher", "kind", "zone", "published_at", "url", "company", "form", "items") if item.get(k)},
                       "tri": tri, "statut": statut, "evenements_recents": recent}, ensure_ascii=False) + "\n\n" + excerpt
    system = ANALYSIS_SYSTEM.format(catalog="\n".join(f"  * {k} : {v}" for k, v in CATALOG.items()), today=time.strftime("%d/%m/%Y"),
                                    ops="; ".join(f"{k} ({v})" for k, v in OPS.items()), methodes=METHODES, limites=LIMITES)
    r = call(ANALYSIS_MODEL, system, user, max_tokens=12000, purpose="veille-analyse", ref=item["id"], schema=analysis_schema(), effort="medium")
    card = r["data"]
    card["donnees"] = next(({"series": x["series"], "jour": (x["published_at"] or "")[:10]} for x in srcs if x["role"] == "donnees"), None)
    miss = [m for m in (card.get("raisonnement") or {}).get("donnees_manquantes", []) if m.strip()]
    if miss:
        card["caveat"] = (card.get("caveat", "").rstrip(". ") + ". " if card.get("caveat") else "") + "Non disponible dans les sources primaires, donc non estimé : " + "; ".join(miss[:4]) + "."
    figs = verify_figures_multi(card["figures"], srcs)
    calcs, refused_calcs = compute(card.get("calculs"), figs)
    figs = figs + calcs
    try:
        params = json.loads(card["mechanism"].get("params_json") or "{}")
    except ValueError:
        params = {}
    mech, why = validate({**(params if isinstance(params, dict) else {}), "type": card["mechanism"]["type"], "why": card["mechanism"]["why"]}, figs)
    m2 = card.get("mechanism2") or {"type": "none"}
    try:
        p2 = json.loads(m2.get("params_json") or "{}")
    except ValueError:
        p2 = {}
    mech2, _ = validate({**(p2 if isinstance(p2, dict) else {}), "type": m2.get("type"), "why": m2.get("why", "")}, figs)
    if mech2 and mech and mech2["type"] == mech["type"] and mech2["params"] == mech["params"]:
        mech2 = None
    # « comprendre » : un temps qui contient un chiffre non sourcé est écarté (jamais présenté comme vérifié)
    card["comprendre"] = [c for c in (card.get("comprendre") or [])[:3] if len(c.get("texte", "").strip()) >= 40
                          and not _unsourced_numbers({"headline": c["titre"], "dek": c["texte"], "points": [], "caveat": ""}, figs)]
    bad = _unsourced_numbers(card, figs)
    if bad:  # une passe de réécriture : retirer ou remplacer les nombres non sourcés, sans rien ajouter
        fix = call(ANALYSIS_MODEL, REPAIR_SYSTEM, json.dumps({"carte": {k: card[k] for k in ("headline", "dek", "points", "caveat")},
                                                              "chiffres_verifies": [{"label": f["label"], "value": f["value"], "unit": f["unit"], **({"calcule": True} if f.get("calc") else {})} for f in figs if f["verified"]],
                                                              "nombres_non_sources": bad}, ensure_ascii=False),
                   max_tokens=3000, purpose="veille-analyse", ref=item["id"] + ":repair", schema=REPAIR_SCHEMA, effort="low")
        r["cost"] += fix["cost"]
        card.update(fix["data"])
        bad = _unsourced_numbers(card, figs)
    kept = [f for f in figs if f["verified"]]
    # réindexation : le mécanisme renvoie aux chiffres vérifiés seulement
    remap = {figs.index(f): j for j, f in enumerate(kept)}
    for m_ in (mech, mech2):
        if not m_:
            continue
        for k, v in list(m_["params"].items()):
            if k.endswith("_fig"):
                m_["params"][k] = remap[v]
            if k == "items":
                m_["params"][k] = [{**i, "fig": remap[i["fig"]]} for i in v]
    card["mechanism2"] = mech2
    # graphiques cadrés sur l'événement : fenêtre de quelques semaines et repère daté, pas des années de courbe
    day = (item.get("published_at") or db.now())[:10]
    for m_ in (mech, mech2):
        if m_ and m_["type"] in ("series_chart", "data_revision"):
            d0 = datetime.fromisoformat(day)
            m_["params"].update(debut=(d0 - timedelta(days=60)).strftime("%Y-%m-%d"), fin=(d0 + timedelta(days=5)).strftime("%Y-%m-%d"),
                                reperes=[{"date": day, "label": "l'événement"}])
    for j, f in enumerate(kept):
        f["id"] = f"calc{j}" if f.get("calc") else f"fig{j}"
    status = "published" if not bad else "held"
    ev_id = "ev_" + item["id"]
    known = {e["id"]: e["title"] for e in recent}
    links = [{"event_id": l["event_id"], "title": known[l["event_id"]], "why": l["pourquoi"][:240]} for l in card.get("liens", []) if l["event_id"] in known][:4]
    try:
        quality = judge(card, item)
        r["cost"] += quality.pop("_cost", 0)
        if status == "published" and _flat(quality):  # « une analyse plate n'est pas publiée » : une réécriture, puis verdict
            fix = call(ANALYSIS_MODEL, DEEPEN_SYSTEM, json.dumps({"carte": {k: card[k] for k in ("headline", "dek", "points", "caveat")},
                       "critique": quality.get("commentaire"), "chiffres_autorises": [{"label": f["label"], "value": f["value"], "unit": f["unit"]} for f in figs if f["verified"]],
                       "evenements_recents": recent}, ensure_ascii=False) + "\n\n<source>\n" + excerpt[:30000] + "\n</source>",
                       max_tokens=6000, purpose="veille-analyse", ref=item["id"] + ":approfondir", schema=REPAIR_SCHEMA, effort="medium")
            r["cost"] += fix["cost"]
            card.update(fix["data"])
            bad = _unsourced_numbers(card, figs)
            quality = {**judge(card, item), "reecrite": True}
            r["cost"] += quality.pop("_cost", 0)
            if bad:
                status = "held"
            elif _flat(quality):
                status = "flat"
    except Exception as e:  # le juge ne bloque jamais une publication
        quality = {"error": f"{type(e).__name__}: {str(e)[:120]}"}
    db.upsert("events", {"id": ev_id, "item_id": item["id"], "title": card["headline"], "category": card["category"],
                         "importance": max(card["importance"], tri.get("importance", 0)) if status == "published" else card["importance"],
                         "card": {k: card.get(k) for k in ("headline", "dek", "points", "questions", "entities", "caveat", "raisonnement", "angle", "comprendre",
                                                           "mechanism2", "attribution", "donnees")},
                         "figures": kept, "mechanism": mech,
                         "sources": [{k: x.get(k) for k in ("id", "url", "title", "publisher", "published_at", "role", "niveau", "lu")} for x in srcs],
                         "statut": statut, "story": (story or {}).get("histoire") or tri.get("histoire"), "domain": (story or {}).get("domaine") or tri.get("domaine"),
                         "status": status, "reason": (f"chiffres sans citation vérifiée dans le texte : {', '.join(bad[:6])}" if bad
                                                       else f"analyse jugée plate après réécriture : {quality.get('commentaire', '')}" if status == "flat" else why),
                         "zone": tri.get("zone") or item.get("zone"), "links": links, "quality": quality,
                         "source_published_at": item["published_at"], "detected_at": item["fetched_at"],
                         "published_at": db.now() if status == "published" else None, "cost_usd": r["cost"], "company": item.get("company"),
                         "rejected_figures": len(figs) - len(kept) + len(refused_calcs)})
    db.x("UPDATE items SET status=?, event_id=? WHERE id=?", (status if status in ("published", "flat") else "held", ev_id, item["id"]))
    # les détections presse rattachées deviennent des sources secondaires
    from veille import web as _web
    for p in db.q("SELECT url, title, publisher, published_at FROM items WHERE status='corroborates' AND event_id=?", (item["id"],)):
        tier, name = _web.tier_of_item(p)
        if tier == "secondaire":   # blogs et agrégateurs : détection seulement, jamais une source affichée
            continue
        ev = db.loads(db.q("SELECT sources FROM events WHERE id=?", (ev_id,))[0], "sources")
        if any(x.get("url") == p["url"] for x in ev["sources"]):
            continue
        ev["sources"].append({**p, "publisher": name if "news.google.com" in p["url"] else p["publisher"], "role": "presse", "niveau": tier,
                              "lu": "titre seulement (via un agrégateur)" if "news.google.com" in p["url"] else None})
        db.x("UPDATE events SET sources=? WHERE id=?", (json.dumps(ev["sources"], ensure_ascii=False), ev_id))
    return {"event": ev_id, "status": status, "cost": r["cost"], "figures": f"{len(kept)}/{len(figs)}", "mechanism": mech["type"] if mech else why}


KEY_Q_SYSTEM = """Tu es l'analyste du Desk. Pour l'événement financier ci-dessous (sa carte et un extrait de sa source primaire), formule
les une ou deux questions les plus importantes pour CET événement précis : celles qui décident de sa portée et qu'un excellent analyste
en banque d'affaires chercherait à trancher. Jamais une liste générique ; pas de question à laquelle la source répond déjà. Pour chacune :
pourquoi elle compte (une phrase), et où le Desk devrait chercher. En français."""


def key_questions(event_id: str) -> dict:
    """Premier niveau, pour un événement déjà publié : pose les questions clés sans refaire l'analyse."""
    e = db.loads(db.q("SELECT * FROM events WHERE id=?", (event_id,))[0], "card", "sources")
    src = db.q("SELECT text FROM sources WHERE id=?", ((e["sources"] or [{}])[0].get("id"),))
    schema = {"type": "object", "properties": {"questions_cles": analysis_schema()["properties"]["raisonnement"]["properties"]["questions_cles"]},
              "required": ["questions_cles"], "additionalProperties": False}
    user = json.dumps({"carte": {k: e["card"].get(k) for k in ("headline", "dek", "points", "caveat", "raisonnement")}, "date": e["source_published_at"]},
                      ensure_ascii=False) + "\n\n<source>\n" + (src[0]["text"][:12000] if src else "") + "\n</source>"
    r = call(ANALYSIS_MODEL, KEY_Q_SYSTEM, user, max_tokens=2500, purpose="veille-analyse", ref=event_id + ":questions", schema=schema, effort="medium")
    qs = r["data"]["questions_cles"][:2]
    card = e["card"]
    card["raisonnement"] = {**(card.get("raisonnement") or {}), "questions_cles": qs}
    db.x("UPDATE events SET card=? WHERE id=?", (json.dumps(card, ensure_ascii=False), event_id))
    return {"event": event_id, "questions": [q["question"] for q in qs], "cost": r["cost"]}


TITLE_SYSTEM = """Tu es secrétaire de rédaction d'une publication financière de référence. Réécris le titre d'une carte d'événement :
70 caractères au plus, le fait et son sens, sans « selon », sans nom de journal, sans deux-points en cascade. Si l'information n'est que
rapportée (statut « rapporté ») ou non vérifiable, le titre est au conditionnel ou dit « rapporté » sans l'affirmer comme un fait.
Donne aussi l'attribution : une étiquette de quelques mots qui dit qui le dit (« Communiqué de Renault », « Rapporté par le FT et Bloomberg ;
données FRED »). N'ajoute aucune information."""
TITLE_SCHEMA = {"type": "object", "properties": {"headline": {"type": "string"}, "attribution": {"type": "string"}},
                "required": ["headline", "attribution"], "additionalProperties": False}


def retitle(event_id: str) -> dict:
    """Titre court et attribution en étiquette, pour un événement déjà publié."""
    e = db.loads(db.q("SELECT * FROM events WHERE id=?", (event_id,))[0], "card", "sources", "figures")
    c = e["card"]
    payload = {"titre": c["headline"], "chapeau": c["dek"], "statut": e.get("statut") or "confirmé",
               "sources": [{"role": x.get("role"), "titre_source": x.get("publisher")} for x in e["sources"] or []],
               "chiffres": [{"libelle": f["label"], "nature": f.get("nature")} for f in e["figures"]][:8]}
    r = call(ANALYSIS_MODEL, TITLE_SYSTEM, json.dumps(payload, ensure_ascii=False), max_tokens=800, purpose="veille-analyse", ref=event_id + ":titre",
             schema=TITLE_SCHEMA, effort="low")
    d = r["data"]
    cost = r["cost"]
    for _ in range(2):   # un titre trop long est repris, avec sa longueur
        if len(d["headline"].strip()) <= 72:
            break
        r = call(ANALYSIS_MODEL, TITLE_SYSTEM, json.dumps({**payload, "titre": d["headline"], "trop_long": f"{len(d['headline'])} caractères : 65 au plus, garde l'essentiel"},
                                                          ensure_ascii=False), max_tokens=800, purpose="veille-analyse", ref=event_id + ":titre-court",
                 schema=TITLE_SCHEMA, effort="low")
        cost += r["cost"]
        d = {**r["data"], "attribution": d["attribution"]}
    r = {"cost": cost}
    c["headline"], c["attribution"] = d["headline"].strip()[:90], d["attribution"].strip()[:120]
    db.x("UPDATE events SET card=?, title=? WHERE id=?", (json.dumps(c, ensure_ascii=False), c["headline"], event_id))
    return {"event": event_id, **d, "cost": r["cost"]}
