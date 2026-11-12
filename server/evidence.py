"""Couche de preuves en lecture, toujours filtrée par instantané (point-in-time).

Règle : aucune fonction publique ne renvoie une donnée sans `as_of`. Le client et le professeur
passent par les mêmes fonctions ; rien de postérieur à la coupure ne sort d'ici.
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "evidence" / "desk.db"

NATURES = {
    "original": "Donnée originale",
    "calculated": "Donnée calculée",
    "hypothesis": "Hypothèse",
    "interpretation": "Interprétation",
    "simulation": "Simulation",
}
VERIFICATION = {
    "api": "Vérifié par script (API officielle)",
    "doc_xbrl": "Extrait du document et recoupé avec XBRL",
    "doc_anchored": "Extrait automatiquement du document (citation ancrée)",
    "calc": "Calculé par script à partir de faits sourcés",
    "vintage": "Vintage ALFRED téléchargé et contrôlé par script",
    "manual": "Saisie manuelle, à vérifier",
}


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s)


class Evidence:
    def __init__(self, path: Path = DB_PATH):
        if not path.exists():
            raise SystemExit(f"Couche de preuves absente ({path}). Lancer : make ingest")
        self._local = threading.local()
        self.path = path
        self.snaps = {r["id"]: r for r in self.q("SELECT * FROM snapshots ORDER BY ord")}

    @property
    def db(self):
        if not hasattr(self._local, "db"):
            c = sqlite3.connect(self.path, check_same_thread=False)
            c.row_factory = sqlite3.Row
            self._local.db = c
        return self._local.db

    def q(self, sql, args=()):
        return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    # ---------- instantanés ----------
    def snapshot(self, as_of: str) -> dict:
        if as_of not in self.snaps:
            raise KeyError(f"instantané inconnu : {as_of}")
        return self.snaps[as_of]

    def cutoff(self, as_of):
        return self.snapshot(as_of)["cutoff_utc"]

    def snapshots(self):
        return list(self.snaps.values())

    # ---------- sources et documents ----------
    def source(self, as_of, sid) -> dict | None:
        if sid and sid.startswith("fred:"):
            s = self.series_meta(sid[5:])
            return {"id": sid, "kind": "fred_series", "title": f"FRED/ALFRED — {s['title']} ({s['id']})", "issuer": "Federal Reserve Bank of St. Louis",
                    "url": s["source_url"], "published_at": None, "published_precision": "vintage"} if s else None
        rows = self.q("SELECT * FROM sources WHERE id=?", (sid,))
        if not rows:
            return None
        s = rows[0]
        if s["published_at"] and s["published_at"] > self.cutoff(as_of):
            return None
        s["n_blocks"] = self.db.execute("SELECT COUNT(*) FROM doc_blocks WHERE source_id=?", (sid,)).fetchone()[0]
        return s

    def sources(self, as_of):
        rows = self.q("SELECT * FROM sources WHERE published_at IS NULL OR published_at<=? ORDER BY published_at", (self.cutoff(as_of),))
        for r in rows:
            r["n_blocks"] = self.db.execute("SELECT COUNT(*) FROM doc_blocks WHERE source_id=?", (r["id"],)).fetchone()[0]
        return rows

    def blocks(self, as_of, sid, start=0, limit=200, around: str | None = None, radius=8, query: str | None = None):
        if not self.source(as_of, sid):
            return None
        if around:
            seq = self.db.execute("SELECT seq FROM doc_blocks WHERE source_id=? AND block_id=?", (sid, around)).fetchone()
            if seq:
                start = max(0, seq[0] - radius)
                limit = 2 * radius + 1
        if query:
            words = [w for w in fold(query).split() if len(w) > 2]
            rows = self.q("SELECT block_id, seq, kind, section, text FROM doc_blocks WHERE source_id=? ORDER BY seq", (sid,))
            scored = []
            for r in rows:
                t = fold(r["text"])
                sc = sum(t.count(w) for w in words)
                if sc:
                    scored.append((sc, r))
            scored.sort(key=lambda x: -x[0])
            return [r for _, r in scored[:limit]]
        return self.q("SELECT block_id, seq, kind, section, text FROM doc_blocks WHERE source_id=? AND seq>=? ORDER BY seq LIMIT ?",
                      (sid, start, limit))

    def sections(self, as_of, sid):
        if not self.source(as_of, sid):
            return None
        return self.q("SELECT section, MIN(block_id) AS first_block, COUNT(*) AS n FROM doc_blocks WHERE source_id=? GROUP BY section ORDER BY MIN(seq)", (sid,))

    # ---------- faits ----------
    def _fact_out(self, f, as_of):
        f = dict(f)
        f["inputs"] = json.loads(f["inputs"] or "[]")
        f["entities"] = json.loads(f["entities"] or "[]")
        f["nature_label"] = NATURES[f["nature"]]
        f["verification_label"] = VERIFICATION[f["verification"]]
        if f["source_id"]:
            s = self.source(as_of, f["source_id"])
            f["source"] = {k: s.get(k) for k in ("id", "title", "issuer", "url", "archive_url", "published_at", "published_precision", "accession", "kind", "note")} if s else None
        return f

    def facts(self, as_of, ids=None, entity=None):
        rows = self.q("SELECT * FROM facts WHERE published_at<=? ORDER BY id", (self.cutoff(as_of),))
        out = []
        for r in rows:
            if ids is not None and r["id"] not in ids:
                continue
            if entity and entity not in json.loads(r["entities"]):
                continue
            out.append(self._fact_out(r, as_of))
        return out

    def fact(self, as_of, fid):
        r = self.facts(as_of, ids={fid})
        return r[0] if r else None

    def fact_exists_later(self, fid):
        r = self.q("SELECT published_at FROM facts WHERE id=?", (fid,))
        return r[0]["published_at"] if r else None

    # ---------- séries ----------
    def series_meta(self, sid):
        r = self.q("SELECT * FROM series WHERE id=?", (sid,))
        return r[0] if r else None

    def series_list(self, as_of=None):
        rows = self.q("SELECT * FROM series")
        for r in rows:
            r["absent_in"] = [v["snapshot_id"] for v in self.q("SELECT snapshot_id FROM series_vintages WHERE series_id=? AND absent=1", (r["id"],))]
        if as_of:
            rows = [r for r in rows if as_of not in r["absent_in"]]
        return rows

    def series(self, as_of, sid, start=None, end=None):
        meta = self.series_meta(sid)
        if not meta:
            return None
        v = self.q("SELECT * FROM series_vintages WHERE series_id=? AND snapshot_id=?", (sid, as_of))[0]
        sql = "SELECT date, value, known_by, known_by_precision FROM series_obs WHERE series_id=? AND snapshot_id=?"
        args = [sid, as_of]
        if start:
            sql += " AND date>=?"; args.append(start)
        if end:
            sql += " AND date<=?"; args.append(end)
        obs = self.q(sql + " ORDER BY date", args)
        return {"meta": meta, "vintage": v, "obs": obs, "absent": bool(v["absent"]),
                "nature": "original", "verification": "vintage", "verification_label": VERIFICATION["vintage"]}

    def series_point(self, as_of, sid, date=None):
        """Dernière observation connue (ou à une date donnée) avec provenance complète."""
        s = self.series(as_of, sid)
        if not s or not s["obs"]:
            return None
        if date:
            pts = [o for o in s["obs"] if o["date"] <= date]
            if not pts:
                return None
            o = pts[-1]
        else:
            o = s["obs"][-1]
        m = s["meta"]
        return {"id": f"s:{sid}:{o['date']}", "series_id": sid, "label": f"{m['label']} au {o['date']}", "value": o["value"],
                "unit": m["unit"], "nature": "original", "nature_label": NATURES["original"], "period": o["date"],
                "published_at": o["known_by"], "published_precision": o["known_by_precision"], "definition": m["definition"],
                "verification": "vintage", "verification_label": VERIFICATION["vintage"],
                "verification_detail": f"Vintage ALFRED du {s['vintage']['vintage_date']} (mode {m['mode']}), titre de série contrôlé : {m['title']}.",
                "source": {"id": f"fred:{sid}", "title": f"FRED/ALFRED — {m['title']} ({sid})", "issuer": "Federal Reserve Bank of St. Louis",
                           "url": m["source_url"], "vintage_url": s["vintage"]["url"], "kind": "fred_series"}}

    # ---------- événements ----------
    def events(self, as_of):
        rows = self.q("SELECT * FROM events WHERE published_at<=? ORDER BY published_at DESC, importance DESC", (self.cutoff(as_of),))
        for r in rows:
            r["entities"] = json.loads(r["entities"])
            r["series_ref"] = json.loads(r["series_ref"]) if r["series_ref"] else None
            r["enigma"] = bool(r["enigma"])
            s = self.source(as_of, r["source_id"]) if r["source_id"] else None
            r["source"] = {k: s.get(k) for k in ("id", "title", "url", "published_at", "published_precision", "archive_url")} if s else None
        return rows

    # ---------- entités ----------
    def entities(self, as_of):
        snap = self.snapshot(as_of)
        out = []
        for r in self.q("SELECT * FROM entities"):
            if r["visible_from"] and r["visible_from"] > snap["date"]:
                continue
            r = dict(r)
            for k in ("aliases", "links", "series", "facts"):
                r[k] = json.loads(r[k])
            bys = json.loads(r.pop("by_snapshot") or "{}")
            if as_of in bys:
                r["name"] = bys[as_of].get("name", r["name"])
                r["explain"] = bys[as_of].get("explain", r["explain"])
            r["explain_nature"] = "interpretation"
            out.append(r)
        ids = {e["id"] for e in out}
        for e in out:
            e["links"] = [l for l in e["links"] if l in ids]
        return out

    def entity(self, as_of, eid):
        for e in self.entities(as_of):
            if e["id"] == eid:
                e["fact_objs"] = self.facts(as_of, ids=set(e["facts"]))
                e["hidden_facts"] = [f for f in e["facts"] if f not in {x["id"] for x in e["fact_objs"]}]
                e["events"] = [ev for ev in self.events(as_of) if eid in ev["entities"]]
                e["backlinks"] = [x["id"] for x in self.entities(as_of) if eid in x["links"] and x["id"] != eid]
                return e
        return None

    # ---------- recherche ----------
    def search(self, as_of, q, limit=30):
        fq = fold(q)
        words = [w for w in fq.split() if w]
        res = []

        def score(*texts):
            t = fold(" ".join(x or "" for x in texts))
            if not words:
                return 1
            return sum(3 if w in t.split() else (1 if w in t else 0) for w in words) if all(w in t for w in words) else 0

        for e in self.entities(as_of):
            sc = score(e["name"], " ".join(e["aliases"]), e["id"])
            if sc:
                res.append({"kind": "entité", "subkind": e["type"], "id": e["id"], "title": e["name"], "score": sc + 5, "href": f"#/e/{e['id']}"})
        for s in self.series_list(as_of):
            sc = score(s["id"], s["label"], s["title"])
            if sc:
                res.append({"kind": "série", "id": s["id"], "title": f"{s['label']} ({s['id']})", "score": sc + 3, "href": f"#/series/{s['id']}"})
        for d in self.sources(as_of):
            sc = score(d["title"], d["id"], d["form"] or "", d["issuer"])
            if sc:
                res.append({"kind": "document", "id": d["id"], "title": d["title"], "score": sc + 2, "href": f"#/doc/{d['id']}"})
        for f in self.facts(as_of):
            sc = score(f["label"], f["id"])
            if sc:
                res.append({"kind": "fait", "id": f["id"], "title": f["label"], "score": sc + 1, "href": f"#/fact/{f['id']}"})
        for ev in self.events(as_of):
            sc = score(ev["title"])
            if sc:
                res.append({"kind": "événement", "id": ev["id"], "title": ev["title"], "score": sc, "href": f"#/feed?ev={ev['id']}"})
        res.sort(key=lambda r: -r["score"])
        return res[:limit]

    def search_blocks(self, as_of, q, limit=12):
        words = [w for w in fold(q).split() if len(w) > 2]
        if not words:
            return []
        out = []
        for d in self.sources(as_of):
            for r in self.q("SELECT block_id, section, text FROM doc_blocks WHERE source_id=?", (d["id"],)):
                t = fold(r["text"])
                sc = sum(1 for w in words if w in t)
                if sc >= max(1, len(words) - 1):
                    out.append({"source_id": d["id"], "source_title": d["title"], **r, "score": sc})
        out.sort(key=lambda r: (-r["score"], len(r["text"])))
        return out[:limit]

    # ---------- ce qui a changé ----------
    def diff(self, from_snap, to_snap, fact_ids=None, series_ids=None):
        fa = {f["id"]: f for f in self.facts(from_snap)}
        fb = {f["id"]: f for f in self.facts(to_snap)}
        changed_facts, new_facts = [], []
        for fid, f in fb.items():
            if fid not in fa:
                new_facts.append(f)
            elif abs((fa[fid]["value"] or 0) - (f["value"] or 0)) > 1e-9:
                changed_facts.append({"id": fid, "label": f["label"], "before": fa[fid]["value"], "after": f["value"], "unit": f["unit"]})
        removed = [fid for fid in fa if fid not in fb]
        series_changes = []
        for s in (series_ids or [x["id"] for x in self.series_list()]):
            a = {o["date"]: o["value"] for o in self.series(from_snap, s)["obs"]}
            b = {o["date"]: o["value"] for o in self.series(to_snap, s)["obs"]}
            revised = [{"date": d, "before": a[d], "after": b[d]} for d in sorted(a) if d in b and abs(a[d] - b[d]) > 1e-9]
            added = sorted(d for d in b if d not in a)
            la = self.series_point(from_snap, s)
            lb = self.series_point(to_snap, s)
            series_changes.append({"series_id": s, "label": self.series_meta(s)["label"], "unit": self.series_meta(s)["unit"],
                                   "revised": revised, "n_new": len(added), "new_from": added[0] if added else None,
                                   "new_to": added[-1] if added else None,
                                   "last_before": la and {"date": la["period"], "value": la["value"]},
                                   "last_after": lb and {"date": lb["period"], "value": lb["value"]},
                                   "absent_before": self.series(from_snap, s)["absent"], "absent_after": self.series(to_snap, s)["absent"]})
        ea = {e["id"] for e in self.events(from_snap)}
        new_events = [e for e in self.events(to_snap) if e["id"] not in ea]
        sa = {s["id"] for s in self.sources(from_snap)}
        new_sources = [s for s in self.sources(to_snap) if s["id"] not in sa]
        return {"from": from_snap, "to": to_snap, "changed_facts": changed_facts, "new_facts": new_facts,
                "removed_facts": removed, "series": series_changes, "new_events": new_events, "new_sources": new_sources,
                "focus_facts": fact_ids or []}
