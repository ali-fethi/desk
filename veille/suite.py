"""Pages historiques vivantes : ce qui a suivi un événement.

L'analyse d'une page reste datée (elle dit ce qu'on savait à sa date et n'est jamais réécrite). À la lecture, le Desk calcule ce qui a
suivi : les épisodes suivants de l'histoire, les événements ultérieurs sur la même société, et l'évolution des séries du Desk que la page
utilise (ex. Treasuries du 13 novembre, « pas encore un retournement », puis le 2 ans le lendemain).
"""
from __future__ import annotations

import json
from datetime import date

from veille import db


def _series_of(page: dict | None, card: dict) -> list[str]:
    ids: list[str] = []
    vis = [page.get("visuel_central")] if page else []
    vis += [b.get("visuel") for b in (page or {}).get("blocs", []) if b.get("visuel")]
    for v in vis:
        if v and v.get("type") == "series":
            ids += v.get("series", [])
        m = (v or {}).get("mechanism") or {}
        if m.get("type") == "series_chart":
            ids += m.get("params", {}).get("series", [])
    ids += (card.get("donnees") or {}).get("series", [])
    return list(dict.fromkeys(ids))[:4]


def _fmt_day(d: str) -> str:
    return date.fromisoformat(d).strftime("%d/%m").lstrip("0")


def _known(eid: str) -> dict:
    """Dernière valeur de chaque série telle que la page l'a lue (source « Données du Desk » de l'événement)."""
    import re
    e = db.q("SELECT sources FROM events WHERE id=?", (eid,))
    out = {}
    for s in json.loads(e[0]["sources"] or "[]") if e else []:
        if s.get("role") != "donnees" or not s.get("id"):
            continue
        t = (db.q("SELECT text FROM sources WHERE id=?", (s["id"],)) or [{}])[0].get("text") or ""
        for m in re.finditer(r"\((\w[\w:]*), [^)]*\) :\n\s+.*? au (\d{4}-\d{2}-\d{2}) \(la dernière valeur disponible\) : ([-\d.]+)", t):
            out[m.group(1)] = (m.group(2), float(m.group(3)))
    return out


def build(eid: str) -> dict | None:
    e = db.q("SELECT id, company, source_published_at, card, page, sources FROM events WHERE id=?", (eid,))
    if not e:
        return None
    e = e[0]
    # date de l'analyse : la plus récente des informations qu'elle a lues (une page recomposée connaît les épisodes déjà parus)
    lus = [s.get("published_at") for s in json.loads(e["sources"] or "[]") if s.get("published_at")]
    day = max([(e["source_published_at"] or "")[:10]] + [x[:10] for x in lus if x[:4].isdigit()])
    card, page = json.loads(e["card"] or "{}"), json.loads(e["page"] or "null")
    out = {"depuis": day, "episodes": [], "autres": [], "donnees": []}
    # épisodes suivants de l'histoire (récit rédigé quand il existe)
    from veille import histoires
    h = histoires.of_event(eid)
    if h:
        t = histoires.thread(h["thread"]["id"])
        told = {x.get("event_id"): x.get("ce_qui_change") for x in ((t.get("page") or {}).get("episodes") or [])}
        for x in t["entries"]:
            if x["kind"] != "revision" and x["event_id"] and x["event_id"] != eid and x["at"][:10] > day:
                out["episodes"].append({"date": x["at"][:10], "event_id": x["event_id"], "titre": x["event_title"],
                                        "change": told.get(x["event_id"]) or x.get("change") or ""})
    # événements ultérieurs sur la même société, hors histoire
    seen = {x["event_id"] for x in out["episodes"]} | {eid}
    if e["company"]:
        for r in db.q("SELECT id, COALESCE(json_extract(page,'$.titre'), title) t, source_published_at d FROM events WHERE status='published' "
                      "AND company=? AND substr(source_published_at,1,10) > ? ORDER BY source_published_at LIMIT 4", (e["company"], day)):
            if r["id"] not in seen:
                out["autres"].append({"date": r["d"][:10], "event_id": r["id"], "titre": r["t"]})
    # séries du Desk utilisées par la page : niveau à la date de l'événement, puis dernière valeur connue
    from veille.donnees import SERIES, observations
    today = date.today().isoformat()
    for sid in _series_of(page, card):
        if sid not in SERIES or SERIES[sid][1] in ("indice", "milliers"):
            continue
        start = (date.fromisoformat(day).replace(day=1)).isoformat()
        try:   # ce que la page connaissait à sa date (données disponibles alors), puis tout ce qui est publié depuis
            known = observations(sid, start, day, as_of=e["source_published_at"])
            obs = observations(sid, start, today)
        except Exception:
            continue
        seen = _known(eid).get(sid)            # valeur exacte que la page a lue dans ses « Données du Desk »
        before = [seen] if seen else known[-1:]
        after = [o for o in obs if before and o[0] > before[0][0]]
        if not before or not after:
            continue
        (d0, v0), (d1, v1) = before[-1], after[-1]
        label, unit, _ = SERIES[sid]
        if abs(v1 - v0) < 1e-9:   # rien n'a bougé : pas d'indicateur inutile
            continue
        if unit == "%":
            ch = f"{(v1 - v0) * 100:+.0f} pb"
            txt = f"{v0:.2f} % le {_fmt_day(d0)} → {v1:.2f} % le {_fmt_day(d1)}".replace(".", ",")
        else:
            u = "" if unit == "points" else f" {unit}"
            ch = f"{(v1 / v0 - 1) * 100:+.1f} %".replace(".", ",")
            txt = f"{v0:,.2f}{u} le {_fmt_day(d0)} → {v1:,.2f}{u} le {_fmt_day(d1)}".replace(",", " ").replace(".", ",")
        out["donnees"].append({"serie": sid, "label": label, "texte": txt, "variation": ch, "jusqu_au": d1})
    return out if (out["episodes"] or out["autres"] or out["donnees"]) else {"depuis": day, "vide": True}
