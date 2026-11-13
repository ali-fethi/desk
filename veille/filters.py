"""Filtre déterministe, avant tout modèle : types sans valeur, doublons, regroupement par société et par jour."""
from __future__ import annotations

import re

from veille import db
from veille.config import EDGAR_ITEMS_KEEP, OFFICIAL_SKIP, WIRE_KEEP, WIRE_SKIP

# émetteurs de notes structurées : des centaines de FWP par jour, sans rapport avec leur propre financement
STRUCTURED_NOTE_ISSUERS = {"JPM", "GS", "MS", "C", "BAC", "WFC", "RY", "TD", "BMO", "BNS", "CM", "UBS", "BCS", "HSBC", "DB", "MUFG", "SMFG",
                           "NMR", "SAN", "BBVA", "ING", "CS", "MFG", "SCHW", "NTRS", "STT", "BK", "USB", "PNC", "TFC", "COF", "CFG", "HBAN"}
STOP = set("the a an of to and in on for at by with from as is are be its it this that new says said after over into amid us".split())


def _tokens(s):
    return {w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if w not in STOP and len(w) > 2}


def _ticker(item):
    m = re.search(r"\(([A-Z.\-]+)\) :", item.get("title") or "")
    return m.group(1) if m else ""


def run():
    stats = {"examined": 0, "filtered": 0, "duplicate": 0, "clustered": 0, "candidate": 0}
    new = db.q("SELECT * FROM items WHERE status='new' ORDER BY published_at")
    recent = db.q("SELECT id, title, source, kind, cik, published_at, cluster FROM items WHERE status IN ('candidate','triaged','kept','published','unverified') "
                  "AND published_at >= datetime('now','-3 days')")
    seen_titles = [(r["id"], _tokens(r["title"])) for r in recent if r.get("kind") == "press"]
    clusters = {r["cluster"]: r["id"] for r in recent if r.get("cluster")}
    for it in new:
        stats["examined"] += 1
        status, reason, cluster = "candidate", "", None
        title_l = (it["title"] or "").lower()
        if it["kind"] == "official" and any(k in title_l for k in OFFICIAL_SKIP):
            status, reason = "filtered", "communiqué de routine"
        elif it["kind"] == "wire" and any(k in title_l for k in WIRE_SKIP):
            status, reason = "filtered", "communiqué sans fait financier (litiges, marketing)"
        elif it["kind"] == "wire" and not any(k in (title_l + " " + (it["summary"] or "").lower()) for k in WIRE_KEEP):
            status, reason = "filtered", "communiqué sans vocabulaire financier"
        elif it["source"] == "edgar":
            items = set(filter(None, (it["items"] or "").split(",")))
            if it["form"] == "8-K" and not (items & EDGAR_ITEMS_KEEP):
                status, reason = "filtered", f"rubriques sans fait financier ({it['items'] or 'aucune'})"
            elif it["form"] == "FWP" and _ticker(it) in STRUCTURED_NOTE_ISSUERS:
                status, reason = "filtered", "notes structurées d'une banque émettrice"
            else:
                cluster = f"{it['cik']}:{it['form']}:{it['published_at'][:10]}"
                if cluster in clusters:
                    status, reason = "clustered", f"même société, même jour que {clusters[cluster]}"
                else:
                    clusters[cluster] = it["id"]
        elif it["kind"] == "regulatory":  # même émetteur, même minute : versions française et anglaise d'un même communiqué
            cluster = f"amf:{it['company']}:{it['published_at'][:16]}"
            if cluster in clusters:
                status, reason = "clustered", f"même communiqué (autre langue) que {clusters[cluster]}"
            else:
                clusters[cluster] = it["id"]
        elif it["kind"] == "press":
            tk = _tokens(it["title"])
            if len(tk) < 4:
                status, reason = "filtered", "titre trop court"
            else:
                for oid, otk in seen_titles:
                    if otk and len(tk & otk) / len(tk | otk) >= 0.55:
                        status, reason = "duplicate", f"même titre que {oid}"
                        break
                if status == "candidate":
                    seen_titles.append((it["id"], tk))
        db.x("UPDATE items SET status=?, reason=?, cluster=? WHERE id=?", (status, reason, cluster, it["id"]))
        stats[status if status in stats else "filtered"] += 1
    return stats
