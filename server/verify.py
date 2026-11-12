"""Contrôles automatiques des réponses du professeur.

1. Chiffres : chaque nombre de la réponse doit se retrouver dans les résultats d'outils du même tour
   (à l'arrondi affiché près, en tolérant les changements d'échelle M$/Md$, % / pb). Sinon : « non vérifié ».
2. Fuite temporelle : dates postérieures à la coupure et termes qui n'existent qu'après elle.
"""
from __future__ import annotations

import json
import re
from datetime import date

MONTHS = {"janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7, "août": 8,
          "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12,
          "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8,
          "september": 9, "october": 10, "november": 11, "december": 12}

# Expressions contenant des chiffres qui ne sont pas des affirmations chiffrées
MASKS = [
    r"\b\d{4}-\d{2}-\d{2}\b",                          # dates ISO
    r"\b\d{1,2}/\d{1,2}/\d{2,4}\b",                     # dates jj/mm/aaaa
    r"\b\d{1,2}(?:er)?\s+(?:%s)(?:\s+\d{4})?\b" % "|".join(MONTHS),
    r"\b(?:%s)\s+\d{1,2},?\s+\d{4}\b" % "|".join(MONTHS),
    r"\b(?:10|8)-[KQ]\b", r"\b424B2\b", r"\bH\.\d(?:\.\d)?\b", r"\bCET\s?1\b", r"\bTier\s?[12]\b", r"\bChapter\s+\d+\b",
    r"\bItem\s+\d+[A-C]?\b", r"\bASC\s+\d+(?:-\d+)*\b", r"\bNote\s+\d+\b", r"\b[A-E]\d{1,3}\b",  # références de cellules
    r"\bCatégorie\s+[IVX]+\b", r"\bCategory\s+[IVX]+\b", r"\b(?:UST|Treasury|taux)\s+(?:à\s+)?\d{1,2}\s+ans\b",
    r"\b\d{1,2}\s+ans\b(?=\s+(?:américain|US|Treasury))", r"\bDGS\d+\b", r"\bDiamond[- ]Dybvig\s*\(?\d{4}\)?",
    r"\b(?:le|du|au|sur le|of the)\s+\d{1,2}\s+ans\b", r"\b\d{1,2}-(?:year|ans)\b", r"\(\d{4}\)", r"\bS&P\s*\d+\b", r"\bdu\s+\d{1,2}\s+(?:au|et)\b", r"\b[12]\d{3}\b(?![.,]\d)(?!\s*(?:M\$|Md\$|%|pb|bps|\$|millions|milliards))",
]
NUM_RE = re.compile(
    r"(?<![\w.,])([-−–+]?\s?(?:\d{1,3}(?:[   ,]\d{3})+(?!\d)|\d+)(?:[.,]\d+)?)\s*"
    r"(Md\s?\$|milliards?(?:\s+de\s+dollars)?|billion|M\s?\$|millions?(?:\s+de\s+dollars)?|million|k\$|\$|%|pb|bps|points? de base|ans|années|years|x)?",
    re.I)
SCALES = [1, 1e3, 1e-3, 1e6, 1e-6, 1e9, 1e-9, 100, 0.01]
BP_SCALES = SCALES + [1e4, 1e-4]


def _parse(tok: str, lang: str = "fr"):
    """fr : virgule décimale, espaces de milliers (« 8,667 » = 8,667 ; « 15 158 » = 15158).
    en : virgule de milliers, point décimal (« 76,169 » = 76169), pour le texte des documents sources."""
    t = tok.replace("−", "-").replace("–", "-").replace(" ", "").replace("\u202f", "").replace("\u00a0", "")
    if lang == "en" or re.fullmatch(r"[-+]?\d{1,3}(,\d{3}){2,}(\.\d+)?", t) or re.fullmatch(r"[-+]?\d{1,3}(,\d{3})+\.\d+", t):
        t = t.replace(",", "")
    else:
        t = t.replace(",", ".")
    try:
        v = float(t)
    except ValueError:
        return None, 0
    dec = len(t.split(".")[1]) if "." in t else 0
    return v, dec


def extract_numbers(text: str, lang: str = "fr"):
    masked = text
    for m in MASKS:
        masked = re.sub(m, lambda x: " " * len(x.group(0)), masked, flags=re.I)
    out = []
    for m in NUM_RE.finditer(masked):
        raw = m.group(1).strip()
        unit = (m.group(2) or "").strip()
        v, dec = _parse(raw, lang)
        if v is None:
            continue
        if not unit and dec == 0 and abs(v) <= 12:
            continue  # petits entiers sans unité : énumérations, ordinaux — pas des affirmations chiffrées
        out.append({"text": text[m.start():m.end()].strip(), "start": m.start(), "end": m.end(), "value": v, "decimals": dec, "unit": unit})
    return out


def collect_numbers(obj, acc=None):
    acc = acc if acc is not None else []
    if isinstance(obj, bool):
        return acc
    if isinstance(obj, (int, float)):
        acc.append(float(obj))
    elif isinstance(obj, str):
        for n in extract_numbers(obj, "en"):
            acc.append(n["value"])
        for m in re.finditer(r"-?\d+(?:\.\d+)?", obj):
            try:
                acc.append(float(m.group(0)))
            except ValueError:
                pass
    elif isinstance(obj, dict):
        for v in obj.values():
            collect_numbers(v, acc)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            collect_numbers(v, acc)
    return acc


def match(n, pool):
    tol = 0.5 * 10 ** (-n["decimals"]) + 1e-9
    x = abs(n["value"])
    scales = BP_SCALES if n["unit"].lower() in ("pb", "bps", "points de base", "point de base") else SCALES
    for t in pool:
        for s in scales:
            if abs(abs(t * s) - x) <= tol * (1.0001):
                return t, s
    return None


def verify_numbers(answer: str, tool_results: list):
    pool = collect_numbers(tool_results)
    res = []
    for n in extract_numbers(answer):
        m = match(n, pool)
        res.append({**n, "verified": bool(m), "matched": m[0] if m else None, "scale": m[1] if m else None})
    return res


# ---------------- fuite temporelle ----------------
LEAK_TERMS = [  # (date à partir de laquelle le terme est légitime, expression)
    ("2023-03-08", r"vente (?:de (?:ses|son portefeuille de) )?(?:titres )?AFS|perte de 1[,.]8|levée de (?:capital|fonds) de 2[,.]25|General Atlantic"),
    ("2023-03-10", r"\bfaillite\b|\bfaill(?:i|ie)\b|ferm(?:é|ée|eture) (?:de )?(?:la banque|SVB|Silicon Valley Bank)|(?:FDIC|la FDIC)\s+(?:a été |est )?(?:nommée|désignée|appointed)(?: comme| as)? receiver|receivership certificate|mise sous administration|\bDINB\b|Deposit Insurance National Bank|run (?:sur|contre) SVB|bank run on SVB|collapse|effondrement de SVB|chute de SVB"),
    ("2023-03-12", r"\bBTFP\b|Bank Term Funding|risque systémique|systemic risk exception|Signature Bank"),
    ("2023-03-13", r"bridge bank|banque[- ]relais"),
    ("2023-03-17", r"Chapter 11|chapitre 11"),
    ("2023-03-19", r"Credit Suisse|UBS rach|rachat de Credit Suisse"),
    ("2023-04-28", r"Barr Review|rapport Barr|42 (?:milliards|Md\s?\$|billion)"),
    ("2023-05-01", r"First Republic|JPMorgan rach"),
    ("2099-01-01", r"PacWest|Western Alliance"),
]


def find_dates(text):
    out = []
    for m in re.finditer(r"\b(\d{4})-(\d{2})-(\d{2})\b", text):
        out.append((m.group(0), date(int(m.group(1)), int(m.group(2)), int(m.group(3)))))
    for m in re.finditer(r"\b(\d{1,2})(?:er)?\s+(%s)\s+(\d{4})\b" % "|".join(MONTHS), text, re.I):
        out.append((m.group(0), date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))))
    for m in re.finditer(r"\b(%s)\s+(\d{1,2}),?\s+(\d{4})\b" % "|".join(MONTHS), text, re.I):
        out.append((m.group(0), date(int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2)))))
    spans = [(m.start(), m.end()) for m in re.finditer(r"\b\d{1,2}(?:er)?\s+(?:%s)\s+\d{4}\b" % "|".join(MONTHS), text, re.I)]
    for m in re.finditer(r"\b(%s)\s+(\d{4})\b" % "|".join(MONTHS), text, re.I):  # « avril 2023 » : premier jour du mois
        if any(a <= m.start() < b for a, b in spans):
            continue
        out.append((m.group(0), date(int(m.group(2)), MONTHS[m.group(1).lower()], 1)))
    return out


def leak_check(answer: str, snapshot_date: str):
    cut = date.fromisoformat(snapshot_date)
    issues = []
    for txt, d in find_dates(answer):
        if d > cut:
            issues.append({"kind": "date", "text": txt, "detail": f"date postérieure à la coupure ({snapshot_date})"})
    for since, pat in LEAK_TERMS:
        if since > snapshot_date:
            for m in re.finditer(pat, answer, re.I):
                issues.append({"kind": "terme", "text": m.group(0), "detail": f"n'existe dans le dossier qu'à partir du {since}"})
    return issues


if __name__ == "__main__":
    pool = [{"value": 15158.0}, {"value": 16004.0}, {"value": 94.713822}, {"obs": [["2023-03-08", 5.05]]}]
    ans = "La perte latente HTM est de 15,2 Md$ (15 158 M$), soit 94,7 % des fonds propres ; le 2 ans était à 5,05 % le 8 mars 2023. Un autre chiffre : 37 %."
    print(json.dumps(verify_numbers(ans, pool), ensure_ascii=False, indent=1))
    print(leak_check("La BTFP créée le 12 mars 2023 a aidé.", "2023-02-27"))


# ---------------- rattachement à une métrique (valeur ET définition) ----------------
# Termes qui distinguent des métriques voisines. Un terme présent dans le contexte d'un chiffre doit se retrouver
# dans le libellé de la métrique à laquelle on le rattache.
STRICT = ["coût amorti", "brut", "net", "provision", "juste valeur", "valeur de marché", "après impôt", "avant impôt", "non assurés", "capitaux propres", "fonds propres", "cet1"]
DISCRIMINANTS_ALL = ["coût amorti", "brut", "net", "nette", "provision", "juste valeur", "valeur de marché", "perte latente", "capitaux propres",
                 "fonds propres", "cet1", "dépôts", "non assurés", "duration", "convexité", "afs", "htm", "après impôt", "avant impôt",
                 "total de l'actif", "actif total", "taux", "rendement", "discount window", "btfp", "levée", "vendus"]
SYNONYMS = {"fonds propres": "capitaux propres", "valeur de marché": "juste valeur", "nette": "net", "actif total": "total de l'actif"}


def _norm_txt(s):
    return re.sub(r"\s+", " ", (s or "").lower().replace("’", "'"))


def _terms(s):
    s = _norm_txt(s)
    out = set()
    for t in STRICT:
        if re.search(r"(?<![\w])" + re.escape(t) + r"(?![\w])", s):
            out.add(SYNONYMS.get(t, t))
    return out


def collect_metrics(tool_results):
    """Index des métriques présentes dans les résultats d'outils : faits, observations de séries, sorties de calcul, cellules."""
    metrics = []

    def walk(o, ctx=None):
        if isinstance(o, dict):
            if "id" in o and "value" in o and isinstance(o.get("value"), (int, float)) and "label" in o:
                metrics.append({"key": o["id"], "label": o["label"], "value": float(o["value"]), "unit": o.get("unit", ""), "canon": o.get("series_id") or o["id"], "period": str(o.get("period") or "")})
            if "addr" in o and isinstance(o.get("value"), (int, float)):
                canon = o.get("fact") or (f"{o['series']}" if o.get("series") else o["addr"])
                for key in {o["addr"], canon}:
                    metrics.append({"key": key, "label": o.get("label", o["addr"]), "value": float(o["value"]), "unit": o.get("unit", ""), "canon": canon,
                                    "period": str((o.get("source") or {}).get("period") or "")})
            if "series_id" in o and "observations" in o:
                for d, v in o["observations"]:
                    metrics.append({"key": f"{o['series_id']} {d}", "label": f"{o.get('label', o['series_id'])} au {d}", "value": float(v), "unit": o.get("unit", ""), "period": d})
                for k in ("first", "last"):
                    if isinstance(o.get(k), dict):
                        metrics.append({"key": f"{o['series_id']} {o[k]['date']}", "label": f"{o.get('label')} au {o[k]['date']}", "value": float(o[k]["value"]), "unit": o.get("unit", ""), "period": o[k]["date"]})
            if "calc" in o:
                for k, v in o.items():
                    if isinstance(v, (int, float)) and not isinstance(v, bool) and k not in ("inputs",):
                        metrics.append({"key": f"calc:{o['calc']}", "label": f"calcul {o['calc']} ({k})", "value": float(v), "unit": "", "calc": True})
                for k, v in (o.get("inputs") or {}).items():
                    if isinstance(v, (int, float)):
                        metrics.append({"key": f"calc:{o['calc']}", "label": f"entrée du calcul {o['calc']} ({k})", "value": float(v), "unit": "", "calc": True})
            for v in o.values():
                walk(v, ctx)
        elif isinstance(o, list):
            for v in o:
                walk(v, ctx)
    walk(tool_results)
    return metrics


UNITS = {"$": ("money", 1), "k$": ("money", 1e3), "m$": ("money", 1e6), "million": ("money", 1e6), "millions": ("money", 1e6),
         "millions de dollars": ("money", 1e6), "md$": ("money", 1e9), "milliard": ("money", 1e9), "milliards": ("money", 1e9),
         "milliards de dollars": ("money", 1e9), "billion": ("money", 1e9), "%": ("pct", 1), "pb": ("pct", 0.01), "bps": ("pct", 0.01),
         "points de base": ("pct", 0.01), "point de base": ("pct", 0.01), "ans": ("years", 1), "années": ("years", 1), "years": ("years", 1)}


def _unit(u):
    return UNITS.get(re.sub(r"\s+", " ", (u or "").strip().lower()).replace(" $", "$"))


def _value_match(n, m, strict=True):
    """strict : si les deux unités sont connues, on compare dans la même unité (15 158 Md$ ≠ 15 158 M$)."""
    tol = 0.5 * 10 ** (-n["decimals"]) + 1e-9
    un, um = _unit(n["unit"]), _unit(m.get("unit"))
    if strict and un and um:
        if un[0] != um[0]:
            return False
        return abs(abs(n["value"]) - abs(m["value"]) * um[1] / un[1]) <= tol * 1.0001
    scales = BP_SCALES if n["unit"].lower() in ("pb", "bps", "points de base", "point de base") else SCALES
    return any(abs(abs(m["value"] * s) - abs(n["value"])) <= tol * 1.0001 for s in scales)


CITE_RE = re.compile(r"\[([^\[\]]{1,160})\]")
YEAR_RE = re.compile(r"(?<!\d)(19\d{2}|20\d{2})(?!\d)")


def _period_conflict(context: str, m) -> str | None:
    """Une année citée autour du chiffre doit correspondre à la période de la métrique."""
    name_years = set(YEAR_RE.findall(m.get("label") or "")) | set(YEAR_RE.findall(str(m.get("key") or "")))  # « obligation 2046 », o_b2046_* : l'année nomme l'instrument
    years = set(YEAR_RE.findall(context)) - name_years
    my = set(YEAR_RE.findall(m.get("period") or ""))
    if years and my and not (years & my):
        return f"période : le texte parle de {', '.join(sorted(years))}, la métrique porte sur {m.get('period')}"
    return None


def _context_after(text, n, next_start):
    seg = text[n["end"]: next_start if next_start else len(text)]
    seg = CITE_RE.sub(" ", seg)
    stop = re.search(r"[.;\n,]", seg)
    return seg[: stop.start()] if stop else seg[:40]




def _citation_after(text, n, next_start):
    """Citation entre crochets placée juste après le chiffre (même proposition, avant le chiffre suivant)."""
    seg = text[n["end"]: next_start if next_start else len(text)]
    stop = re.search(r"[.;\n]", seg)
    m = CITE_RE.search(seg[: stop.start() + 1] if stop else seg)
    return m.group(1) if m else None


def _context_before(text, n, prev_end):
    start = max(prev_end, n["start"] - 70)
    seg = text[start: n["start"]]
    cut = max(seg.rfind(c) for c in (".", "\n", ";", ",", "]", "(", ")"))
    return seg[cut + 1:] if cut >= 0 else seg


def verify_metrics(answer: str, tool_results: list, lookup=None):
    """Pour chaque chiffre : statut verified | mismatch | unattached | unverified, avec la métrique rattachée.

    - verified    : la valeur correspond à une métrique citée (ou rattachée sans ambiguïté par le contexte) et la définition concorde
    - mismatch    : la valeur existe, mais pour une autre métrique que celle citée ou décrite ; validation refusée
    - unattached  : la valeur existe dans les résultats d'outils, mais aucune métrique n'est citée ni déductible du contexte
    - unverified  : la valeur n'apparaît dans aucun résultat d'outil
    """
    nums = extract_numbers(answer)
    if lookup:  # un fait cité par son identifiant mais pas relu dans ce tour : on le relit dans la base, à la même date
        cited_ids = {k.strip() for c in CITE_RE.findall(answer) for k in re.split(r",|;", c)}
        known = {m["key"] for m in collect_metrics(tool_results)}
        extra = [i for i in cited_ids if re.fullmatch(r"[a-z]_[a-z0-9_]+", i) and i not in known]
        if extra:
            try:
                tool_results = list(tool_results) + [{"facts": lookup(extra), "relu": "base de faits, même instantané"}]
            except Exception:
                pass
    metrics = collect_metrics(tool_results)
    pool = collect_numbers(tool_results)
    out = []
    for i, n in enumerate(nums):
        nxt = nums[i + 1]["start"] if i + 1 < len(nums) else None
        prev_end = nums[i - 1]["end"] if i else 0
        cite = _citation_after(answer, n, nxt)
        before = _context_before(answer, n, prev_end)
        ctx_terms = _terms(before)
        if i:  # le contexte d'un chiffre commence après la citation qui suit le chiffre précédent
            pc = CITE_RE.search(answer, nums[i - 1]["end"], n["start"])
            if pc:
                prev_end = max(prev_end, pc.end())
        sent = answer[max(prev_end, n["start"] - 120): n["start"]]
        cut = max(sent.rfind("."), sent.rfind("\n"), sent.rfind(";"))
        around = CITE_RE.sub(" ", sent[cut + 1:] if cut >= 0 else sent) + " " + _context_after(answer, n, nxt)
        cands = [m for m in metrics if _value_match(n, m)]
        loose = [m for m in metrics if not _value_match(n, m) and _value_match(n, m, strict=False)]
        res = {**n, "status": "unverified", "metric": None, "detail": "valeur absente des résultats d'outils de ce tour", "citation": cite}
        if cite:
            keys = [k.strip() for k in re.split(r",|;", cite)]
            is_calc = any("calc" in k.lower() for k in keys)
            cited = [m for m in metrics if m["key"] in keys or (is_calc and m.get("calc"))]
            hit = [m for m in cited if _value_match(n, m)]
            loose_cited = [m for m in cited if m in loose]
            if not hit and loose_cited:
                m = loose_cited[0]
                res.update(status="mismatch", metric=m["label"], detail=f"unité : « {n['text']} » ne correspond pas à {m['label']} ({m['value']:g} {m.get('unit', '')})")
            elif hit and _period_conflict(around, hit[0]):
                res.update(status="mismatch", metric=hit[0]["label"], detail=_period_conflict(around, hit[0]))
            elif hit:
                m = hit[0]
                missing = ctx_terms - _terms(m["label"]) if not m.get("calc") else set()
                if missing and not m.get("calc"):
                    res.update(status="mismatch", metric=m["label"], detail=f"le texte parle de « {', '.join(sorted(missing))} », absent de la définition de la métrique citée")
                else:
                    res.update(status="verified", metric=m["label"], detail=f"rattaché à : {m['label']}")
            elif cited and cands:
                res.update(status="mismatch", metric=cands[0]["label"],
                           detail=f"la métrique citée ({cited[0]['label']}) ne vaut pas ce chiffre ; il correspond à : {cands[0]['label']}")
            elif cands:
                res.update(status="unattached", metric=cands[0]["label"], detail=f"citation non retrouvée dans les outils ; valeur de : {cands[0]['label']}")
            elif match(n, pool):
                res.update(status="unattached", detail="valeur retrouvée dans les outils, mais la citation ne correspond à aucune métrique")
        else:
            per_ok = [m for m in cands if not _period_conflict(around, m)]
            if cands and not per_ok:
                res.update(status="mismatch", metric=cands[0]["label"], detail=_period_conflict(around, cands[0]))
                res["verified"] = False
                out.append(res)
                continue
            cands = per_ok
            if not cands and loose:
                res.update(status="mismatch", metric=loose[0]["label"], detail=f"unité : « {n['text']} » ne correspond pas à {loose[0]['label']} ({loose[0]['value']:g} {loose[0].get('unit', '')})")
            elif cands:
                compatible = [m for m in cands if ctx_terms and ctx_terms <= _terms(m["label"])]
                labels = {m["label"] for m in cands}
                described = [m for m in metrics if ctx_terms and ctx_terms <= _terms(m["label"]) and not m.get("calc")]
                if compatible:
                    res.update(status="verified", metric=compatible[0]["label"], detail=f"rattaché par le contexte à : {compatible[0]['label']}")
                elif described:  # le texte décrit une autre métrique, qui ne vaut pas ce chiffre
                    res.update(status="mismatch", metric=cands[0]["label"],
                               detail=f"le texte décrit « {described[0]['label']} » ({described[0]['value']:g}), mais ce chiffre est : {cands[0]['label']}")
                elif all(m.get("calc") and m["label"].startswith("entrée") for m in cands):
                    res.update(status="verified", metric=cands[0]["label"], detail=f"paramètre posé dans un calcul exécuté ({cands[0]['label']}) : hypothèse, pas une donnée")
                elif ctx_terms and not any(ctx_terms & _terms(m["label"]) for m in cands):
                    others = [m for m in metrics if ctx_terms <= _terms(m["label"])]
                    res.update(status="mismatch", metric=cands[0]["label"],
                               detail=f"le texte parle de « {', '.join(sorted(ctx_terms))} », mais ce chiffre est : {cands[0]['label']}"
                                      + (f" (la métrique décrite vaut {others[0]['value']:g})" if others else ""))
                elif len({m.get("canon", m["key"]) for m in cands if not m.get("calc")} | {m["key"] for m in cands if m.get("calc")}) == 1:
                    res.update(status="verified", metric=cands[0]["label"], detail=f"rattaché par la valeur (une seule métrique possible) : {cands[0]['label']}")
                else:
                    res.update(status="unattached", metric=cands[0]["label"], detail="valeur retrouvée, métrique non citée")
            elif match(n, pool):
                res.update(status="unattached", detail="valeur retrouvée dans les outils, métrique non identifiable")
        res["verified"] = res["status"] == "verified"
        out.append(res)
    return out
