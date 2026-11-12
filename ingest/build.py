"""Construit la couche de preuves (data/evidence/desk.db + miroir JSONL) à partir du cache d'ingestion.

Chaque fait porte : valeur, unité, nature, source, ancre (bloc du document), citation, période,
date de publication, définition, statut de vérification. Tout contrôle qui échoue arrête le build.
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
import warnings
from datetime import datetime, timezone, timedelta

from ingest.common import CACHE, ROOT, load_curation
from ingest.textify import html_to_blocks

warnings.filterwarnings("ignore")
EVID = ROOT / "data" / "evidence"
EVID.mkdir(parents=True, exist_ok=True)
DB = EVID / "desk.db"
ET = timezone(timedelta(hours=-5))

SCHEMA = """
CREATE TABLE snapshots(id TEXT PRIMARY KEY, label TEXT, cutoff TEXT, cutoff_utc TEXT, date TEXT, description TEXT, ord INT);
CREATE TABLE sources(id TEXT PRIMARY KEY, kind TEXT, title TEXT, issuer TEXT, url TEXT, archive_url TEXT,
  published_at TEXT, published_precision TEXT, accession TEXT, form TEXT, items TEXT, sha256 TEXT,
  retrieved_at TEXT, cache_key TEXT, note TEXT);
CREATE TABLE doc_blocks(source_id TEXT, block_id TEXT, seq INT, kind TEXT, section TEXT, text TEXT,
  PRIMARY KEY(source_id, block_id));
CREATE TABLE facts(id TEXT PRIMARY KEY, label TEXT, value REAL, unit TEXT, nature TEXT, source_id TEXT,
  block_id TEXT, quote TEXT, period TEXT, published_at TEXT, definition TEXT, verification TEXT,
  verification_detail TEXT, formula TEXT, inputs TEXT, entities TEXT);
CREATE TABLE series(id TEXT PRIMARY KEY, label TEXT, unit TEXT, definition TEXT, title TEXT,
  title_verified INT, entity TEXT, discontinued_today INT, mode TEXT, source_url TEXT);
CREATE TABLE series_obs(series_id TEXT, snapshot_id TEXT, date TEXT, value REAL, known_by TEXT,
  known_by_precision TEXT, PRIMARY KEY(series_id, snapshot_id, date));
CREATE TABLE series_vintages(series_id TEXT, snapshot_id TEXT, vintage_date TEXT, absent INT, url TEXT,
  retrieved_at TEXT, sha256 TEXT, PRIMARY KEY(series_id, snapshot_id));
CREATE TABLE events(id TEXT PRIMARY KEY, published_at TEXT, date TEXT, title TEXT, kind TEXT, importance INT,
  source_id TEXT, block_id TEXT, quote TEXT, body TEXT, entities TEXT, enigma INT, series_ref TEXT);
CREATE TABLE entities(id TEXT PRIMARY KEY, type TEXT, name TEXT, aliases TEXT, explain TEXT, by_snapshot TEXT,
  visible_from TEXT, links TEXT, series TEXT, facts TEXT);
CREATE TABLE build_log(check_name TEXT, status TEXT, detail TEXT);
"""


def to_utc(s: str) -> str:
    if len(s) == 10:  # précision « jour » : réputé publié dans la journée (midi, heure de New York)
        d = datetime.fromisoformat(s + "T12:00:00").replace(tzinfo=ET)
    else:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_num(s: str) -> float:
    s = s.strip()
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()").replace(",", "").replace("$", "").strip()
    v = float(s)
    return -v if neg else v


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("—", "—")).strip()


class Build:
    def __init__(self):
        if DB.exists():
            DB.unlink()
        self.db = sqlite3.connect(DB)
        self.db.executescript(SCHEMA)
        self.blocks: dict[str, list[dict]] = {}
        self.checks: list[tuple] = []
        self.facts: dict[str, dict] = {}

    def check(self, name, ok, detail=""):
        self.checks.append((name, "OK" if ok else "ÉCHEC", detail))
        if not ok:
            print(f"  ✗ {name} — {detail}")

    # ---------- sources ----------
    def add_source(self, **kw):
        cols = ["id", "kind", "title", "issuer", "url", "archive_url", "published_at", "published_precision", "accession",
                "form", "items", "sha256", "retrieved_at", "cache_key", "note"]
        self.db.execute(f"INSERT INTO sources({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                        [kw.get(c) for c in cols])

    def add_blocks(self, sid, html: bytes):
        blocks = html_to_blocks(html)
        self.blocks[sid] = blocks
        self.db.executemany("INSERT INTO doc_blocks VALUES(?,?,?,?,?,?)",
                            [(sid, b["id"], i, b["kind"], b["section"], b["text"]) for i, b in enumerate(blocks)])

    def sources(self):
        snaps = load_curation("snapshots.json")
        for i, s in enumerate(snaps):
            self.db.execute("INSERT INTO snapshots VALUES(?,?,?,?,?,?,?)",
                            (s["id"], s["label"], s["cutoff"], to_utc(s["cutoff"]), s["date"], s["description"], i))
        self.snaps = snaps
        ed = json.loads((CACHE / "edgar_normalized.json").read_text())
        self.edgar = ed
        names = {c: v["name"] for c, v in ed.get("companies", {}).items()}
        for f in ed["filings"]:
            for d in f["documents"]:
                sid = f["id"] if d["role"] == "primary" and f["form"] == "10-K" else f"{f['id']}:{d['role']}"
                if f["form"] == "10-K":
                    sid = f["id"]
                title = f["title"] + ("" if d["role"] == "primary" else f" — {d['role']}")
                self.add_source(id=sid, kind="edgar_document", title=title, issuer=f"{names.get(f.get('cik'), 'SVB Financial Group')} (SEC EDGAR)",
                                url=d["provenance"]["url"], published_at=to_utc(f["acceptanceDateTime"]),
                                published_precision="minute", accession=f["accession"], form=f["form"], items=f["items"],
                                sha256=d["provenance"]["sha256"], retrieved_at=d["provenance"]["retrieved_at"],
                                cache_key=d["cache_key"], note=f"Index du dépôt : {f['index_url']}")
                self.add_blocks(sid, (CACHE / "edgar" / d["cache_key"]).read_bytes())
        # dépôts présents seulement dans l'index (ex. 424B2) : source de type index
        self.subs = {}
        for cik, comp in ed["companies"].items():
            self.subs[cik] = json.loads((CACHE / "edgar" / comp["submissions_key"]).read_text())["filings"]["recent"]
        sub = self.subs["0000719739"]
        self.sub = sub
        for i, form in enumerate(sub["form"]):
            if form == "424B2" and sub["filingDate"][i] == "2023-03-09":
                acc = sub["accessionNumber"][i]
                self.add_source(id=f"edgar-424b2-{acc}", kind="edgar_index", title=f"SVB — Prospectus 424B2 ({acc})",
                                issuer="SVB Financial Group (SEC EDGAR)",
                                url=f"https://www.sec.gov/Archives/edgar/data/719739/{acc.replace('-', '')}/{acc}-index.htm",
                                published_at=to_utc(sub["acceptanceDateTime"][i]), published_precision="minute",
                                accession=acc, form=form, note="Présent dans l'index EDGAR ; document non ingéré en V0.")
        for cik, comp in ed["companies"].items():
            fp_ = comp["companyfacts_provenance"]
            self.add_source(id="xbrl-companyfacts" if cik == "0000719739" else f"xbrl-{cik}", kind="xbrl_api",
                            title=f"Données structurées XBRL déposées à la SEC — {comp['name']}", issuer="SEC EDGAR", url=fp_["url"],
                            published_precision="par fait", sha256=fp_["sha256"], retrieved_at=fp_["retrieved_at"],
                            note="Chaque fait XBRL porte la date de dépôt de son formulaire (champ 'filed').")
        self.add_source(id="manual", kind="manual", title="Saisie manuelle", issuer="Utilisateur du Desk", published_precision="par fait",
                        note="Valeurs saisies à la main, avec la source indiquée par l'utilisateur. Non vérifiées par script : à vérifier.")
        for r in json.loads((CACHE / "releases_normalized.json").read_text()):
            prec = r.get("published_at_precision", "minute")
            body = (CACHE / "releases" / r["cache_key"]).read_bytes()
            text = body.decode("utf-8", "replace")
            pub = r["published_at"]
            # contrôle : l'heure de publication déclarée figure dans la page (« For release at … »)
            m = re.search(r"For release at ([0-9:]+ [ap]\.m\. E[DS]T)", text)
            if prec == "minute":
                self.check(f"heure de publication {r['id']}", bool(m), m.group(1) if m else "mention « For release at » absente")
            arch = r["provenance"].get("archived_at")
            self.add_source(id=r["id"], kind="release", title=r["title"], issuer=r["issuer"], url=r["url"],
                            archive_url=(f"https://web.archive.org/web/{arch}/{r['url']}" if arch else None),
                            published_at=to_utc(pub), published_precision=prec, sha256=r["provenance"]["sha256"],
                            retrieved_at=r["provenance"]["retrieved_at"], cache_key=r["cache_key"],
                            note=(f"Version archivée le {arch[:4]}-{arch[4:6]}-{arch[6:8]} {arch[8:10]}:{arch[10:12]} UTC (Internet Archive), "
                                  "pour lire le texte tel que publié." if arch else None))
            self.add_blocks(r["id"], body)

    def source_pub(self, sid):
        return self.db.execute("SELECT published_at FROM sources WHERE id=?", (sid,)).fetchone()[0]

    # ---------- faits ----------
    def put_fact(self, f):
        cols = ["id", "label", "value", "unit", "nature", "source_id", "block_id", "quote", "period", "published_at",
                "definition", "verification", "verification_detail", "formula", "inputs", "entities"]
        self.db.execute(f"INSERT INTO facts VALUES({','.join('?' * len(cols))})",
                        [json.dumps(f[c], ensure_ascii=False) if c in ("inputs", "entities") else f.get(c) for c in cols])
        self.facts[f["id"]] = f

    def xbrl_value(self, concept, end, form, cik="0000719739", start=None, fy=None, fp=None):
        key = "companyfacts.json" if cik == "0000719739" else f"companyfacts_{cik}.json"
        cf = json.loads((CACHE / "edgar" / key).read_text())
        units = cf["facts"]["us-gaap"][concept]["units"]["USD"]
        if cik == "0000719739" and fy is None:
            fy, fp = 2022, "FY"
        hits = [u for u in units if u["end"] == end and u["form"] == form and (fy is None or u.get("fy") == fy)
                and (fp is None or u.get("fp") == fp) and (start is None or u.get("start") == start)]
        assert hits, (concept, end, form, start)
        vals = {u["val"] for u in hits}
        assert len(vals) == 1, (concept, vals)
        return min(hits, key=lambda u: u["filed"])  # première publication de la valeur (point-in-time)

    def facts_build(self):
        spec = load_curation("facts.json")
        acc_pub = {}
        for s_ in self.subs.values():
            acc_pub.update({s_["accessionNumber"][i]: to_utc(s_["acceptanceDateTime"][i]) for i in range(len(s_["form"]))})
        for x in spec["xbrl_facts"]:
            cik = x.get("cik", "0000719739")
            u = self.xbrl_value(x["concept"], x["end"], x["form"], cik=cik, start=x.get("start"), fy=x.get("fy"), fp=x.get("fp"))
            scale = {"M$": 1e6, "Md$": 1e9, "$": 1}[x["unit"]]
            self.put_fact(dict(id=x["id"], label=x["label"], value=round(u["val"] / scale, 6), unit=x["unit"], nature="original",
                               source_id="xbrl-companyfacts" if cik == "0000719739" else f"xbrl-{cik}", block_id=None,
                               quote=f"us-gaap:{x['concept']} = {u['val']} USD (fin de période {u['end']}, {u['form']} {u['accn']})",
                               period=(f"{u['start']} → {u['end']}" if u.get("start") else x["end"]), published_at=acc_pub.get(u["accn"], to_utc(u["filed"])), definition=x["definition"],
                               verification="api", verification_detail=f"Téléchargé par l'API XBRL de la SEC ; valeur unique pour ce concept et cette période (accession {u['accn']}).",
                               formula=None, inputs=[], entities=x["entities"]))
        for f in spec["doc_facts"]:
            sid = f["source"]
            blocks = self.blocks[sid]
            if "row_regex" in f:
                cands = [b for b in blocks if b["kind"] == "row" and re.search(f["row_regex"], b["text"])]
            else:
                cands = [b for b in blocks if re.search(f["block_regex"], b["text"])]
            self.check(f"localisation {f['id']}", bool(cands), f"{sid}: aucun bloc ne correspond")
            if not cands:
                continue
            occ = f.get("occurrence", 0)
            self.check(f"occurrence {f['id']}", len(cands) > occ, f"{len(cands)} bloc(s) pour l'occurrence {occ}")
            if len(cands) <= occ:
                continue
            b = cands[occ]
            if "value_regex" in f:
                m = re.search(f["value_regex"], b["text"])
                self.check(f"extraction {f['id']}", bool(m), b["text"][:120])
                if not m:
                    continue
                raw = m.group(1)
                quote = m.group(0)
            else:
                cells = [c.strip() for c in b["text"].split("|")]
                raw = cells[f["col"]]
                quote = b["text"]
            val = parse_num(raw) * f.get("scale", 1)
            if f.get("scale"):
                val = round(val, 9)
            ver, detail = "doc_anchored", "Extrait automatiquement du document ; la valeur figure mot pour mot dans la citation ancrée."
            if f.get("xbrl"):
                x = self.xbrl_value(f["xbrl"], "2022-12-31", "10-K")
                ok = abs(x["val"] / 1e6 - val) < 0.5
                self.check(f"recoupement XBRL {f['id']}", ok, f"document {val} vs XBRL {x['val'] / 1e6}")
                ver = "doc_xbrl" if ok else "manual"
                detail = (f"Extrait du document et concordant avec us-gaap:{f['xbrl']} = {x['val'] / 1e6:,.0f} M$ (XBRL)." if ok
                          else f"DISCORDANCE avec XBRL ({x['val'] / 1e6}) : à vérifier.")
            self.put_fact(dict(id=f["id"], label=f["label"], value=val, unit=f["unit"], nature="original", source_id=sid,
                               block_id=b["id"], quote=quote, period=f["period"], published_at=self.source_pub(sid),
                               definition=f["definition"], verification=ver, verification_detail=detail, formula=None,
                               inputs=[], entities=f["entities"]))
        for m_ in spec.get("manual_facts", []):
            self.put_fact(dict(id=m_["id"], label=m_["label"], value=m_["value"], unit=m_["unit"], nature="original", source_id="manual",
                               block_id=None, quote=m_.get("source_note"), period=m_["period"], published_at=to_utc(m_["published_at"]),
                               definition=m_["definition"], verification="manual",
                               verification_detail="Saisie manuelle, à vérifier. Source indiquée : " + m_.get("source_note", "—"),
                               formula=None, inputs=[], entities=m_["entities"]))
        for c in spec["calc_facts"]:
            names = re.findall(r"[a-z]_[a-z0-9_]+", c["formula"])
            env = {n: self.facts[n]["value"] for n in names}
            val = eval(c["formula"], {"__builtins__": {}}, env)  # formules de la curation seulement
            pub = max(self.facts[n]["published_at"] for n in names)
            self.put_fact(dict(id=c["id"], label=c["label"], value=round(val, 6), unit=c["unit"], nature="calculated",
                               source_id=None, block_id=None, quote=None, period=c["period"], published_at=pub,
                               definition=c["definition"], verification="calc",
                               verification_detail="Calculé par script à partir de faits sourcés : " + c["formula"],
                               formula=c["formula"], inputs=names, entities=c["entities"]))
        # contrôles de cohérence comptable
        f = self.facts
        if "o_b2029_ytm" in f:
            import sys
            sys.path.insert(0, str(ROOT))
            from server.calc import bond_ytm
            years = {"2029": 3.0, "2031": 5.0, "2033": 7.0, "2037": 10.25, "2046": 20.0}  # du règlement (4 nov. 2026) à l'échéance
            for y, n in years.items():
                tsy, spr, ytm = f[f"o_b{y}_tsy"]["value"], f[f"o_b{y}_spread"]["value"], f[f"o_b{y}_ytm"]["value"]
                self.check(f"obligation {y} : Treasury + spread = rendement", abs(tsy + spr / 100 - ytm) < 0.0015, f"{tsy} + {spr} pb vs {ytm}")
                r = bond_ytm(f[f"o_b{y}_price"]["value"], f[f"o_b{y}_coupon"]["value"], n)["ytm_pct"]
                self.check(f"obligation {y} : rendement recalculé depuis le prix", abs(r - ytm) < 0.01, f"recalculé {r} vs publié {ytm}")
            self.check("Oracle : produit brut = prix × actions", abs(f["o_eq_price"]["value"] * f["o_eq_shares"]["value"] / 1000 - f["o_eq_gross"]["value"]) < 0.001,
                       f"{f['o_eq_price']['value']} × {f['o_eq_shares']['value']} M vs {f['o_eq_gross']['value']} Md$")
            self.check("Series D : actions max = actions de préférence × taux max", abs(f["o_pref_shares"]["value"] * f["o_pref_conv_max"]["value"] / 1e6 - f["o_pref_max_shares"]["value"]) < 0.001,
                       "50 000 × 624,7657")
        self.check("HTM : coût amorti brut − provision = valeur nette au bilan",
                   abs(f["x_htm_amortized_cost"]["value"] - f["k_htm_allowance"]["value"] - f["k_htm_carrying"]["value"]) < 0.5,
                   f"{f['x_htm_amortized_cost']['value']} − {f['k_htm_allowance']['value']} vs {f['k_htm_carrying']['value']}")

    # ---------- séries ----------
    def series_build(self):
        fred = json.loads((CACHE / "fred_normalized.json").read_text())
        self.fred = fred
        order = [s["id"] for s in self.snaps]
        for sid, e in fred["series"].items():
            m = e["meta"]
            self.check(f"titre série {sid}", e["title_verified"], e["title"])
            self.db.execute("INSERT INTO series VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (sid, m["label"], m["unit"], m["definition"], e["title"], int(e["title_verified"]), m["entity"],
                             int(e.get("discontinued_today", False)), fred["mode"], f"https://fred.stlouisfed.org/series/{sid}"))
            first_seen: dict[str, str] = {}
            for snap in order:
                v = e["vintages"][snap]
                pv = v["provenance"]
                self.db.execute("INSERT INTO series_vintages VALUES(?,?,?,?,?,?,?)",
                                (sid, snap, v["vintage_date"], int(bool(v.get("absent"))), pv.get("url"), pv.get("retrieved_at"), pv.get("sha256")))
                for d, val in v["obs"]:
                    first_seen.setdefault(d, v["vintage_date"])
            fr = e.get("first_release") or {}
            for snap in order:
                v = e["vintages"][snap]
                for d, val in v["obs"]:
                    if d in fr:
                        kb, prec = fr[d], "exact (ALFRED)"
                    else:
                        kb, prec = first_seen[d], "au plus tard (vintage)"
                    self.db.execute("INSERT INTO series_obs VALUES(?,?,?,?,?,?)", (sid, snap, d, val, kb, prec))
            # contrôle point-in-time : un vintage ne contient aucune observation postérieure à sa date
            for snap in order:
                v = e["vintages"][snap]
                bad = [d for d, _ in v["obs"] if d > v["vintage_date"]]
                self.check(f"PIT {sid}@{snap}", not bad, str(bad[:3]))

    # ---------- événements ----------
    def events_build(self):
        ev = load_curation("events.json")
        fa = ev["fomc_auto"]
        for sid in fa["sources"]:
            hit = None
            for b in self.blocks[sid]:
                m = re.search(fa["quote_regex"], b["text"])
                if m:
                    hit = (b, m.group(0))
                    break
            self.check(f"décision FOMC {sid}", bool(hit), "phrase de décision introuvable")
            if not hit:
                continue
            act = re.search(r"decided to (raise|maintain|lower)", hit[1]).group(1)
            rng = re.search(r"(?:rate (?:by [^.]*? )?to|rate at) (.*) percent", hit[1]).group(1).replace("\u2011", "-").replace(" to ", " – ")
            verb = {"raise": "relevée à", "maintain": "maintenue à", "lower": "abaissée à"}[act]

            def _frac(s):  # « 3-3/4 » -> « 3,75 », « 1/4 » -> « 0,25 »
                def one(m):
                    whole = int(m.group(1) or 0)
                    v = whole + int(m.group(2)) / int(m.group(3))
                    return f"{v:.2f}".replace(".", ",")
                s = re.sub(r"(?:(\d+)-)?(\d+)/(\d+)", one, s)
                return re.sub(r"(?<![\d,])(\d+)(?![\d,])", lambda m: f"{int(m.group(1))},00", s)
            rng = _frac(rng)
            pub = self.source_pub(sid)
            self.db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (f"ev-{sid}", pub, pub[:10], f"FOMC : fourchette cible {verb} {rng} %", fa["kind"], fa["importance"],
                             sid, hit[0]["id"], hit[1], None, json.dumps(fa["entities"]), 0, None))
        for e in ev["events"]:
            if "series" in e:
                sid = e["series"]
                rows = self.db.execute("SELECT snapshot_id, date, value, known_by FROM series_obs WHERE series_id=? AND date IN (?,?) ORDER BY known_by",
                                       (sid, e["from"], e["to"])).fetchall()
                to_rows = [r for r in rows if r[1] == e["to"]]
                fr_rows = [r for r in rows if r[1] == e["from"]]
                self.check(f"événement de série {e['id']}", bool(to_rows and fr_rows), f"{sid} {e['from']}→{e['to']}")
                if not (to_rows and fr_rows):
                    continue
                known = min(r[3] for r in to_rows)
                ref = {"series": sid, "from": e["from"], "to": e["to"], "v_from": fr_rows[0][2], "v_to": to_rows[0][2]}
                self.db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                (e["id"], to_utc(known), e["to"], e["title"], e["kind"], e["importance"], f"fred:{sid}", None,
                                 None, None, json.dumps(e["entities"]), 0, json.dumps(ref)))
                continue
            if e["source"] == "edgar-submissions":
                row = self.db.execute("SELECT id, published_at FROM sources WHERE form=? AND kind='edgar_index' ORDER BY published_at",
                                      (e["edgar_form"],)).fetchone()
                self.db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                (e["id"], row[1], row[1][:10], e["title"], e["kind"], e["importance"], row[0], None, None, None,
                                 json.dumps(e["entities"]), 0, None))
                continue
            sid = e["source"]
            q = norm(e["quote"])
            hit = next((b for b in self.blocks[sid] if q in norm(b["text"])), None)
            self.check(f"citation {e['id']}", bool(hit), q[:80])
            pub = self.source_pub(sid)
            self.db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (e["id"], pub, pub[:10], e["title"], e["kind"], e["importance"], sid, hit["id"] if hit else None,
                             e["quote"], e.get("body"), json.dumps(e["entities"]), int(e.get("enigma", False)), None))

    def entities_build(self):
        ents = load_curation("entities.json")["entities"]
        ids = {e["id"] for e in ents}
        for e in ents:
            for l in e["links"]:
                self.check(f"lien {e['id']}→{l}", l in ids, "entité inconnue")
            texts = [e.get("explain", "")] + [v.get("explain", "") for v in e.get("by_snapshot", {}).values()]
            for t in texts:
                for kind, ref in re.findall(r"\{\{(f|s):([^}]+)\}\}", t):
                    ok = (ref in self.facts) if kind == "f" else (ref.split(":")[0] in self.fred["series"])
                    self.check(f"référence {e['id']} {{{{{kind}:{ref}}}}}", ok, "fait ou série inconnu")
            for fid in e.get("facts", []):
                self.check(f"fait {e['id']}/{fid}", fid in self.facts, "fait inconnu")
            self.db.execute("INSERT INTO entities VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (e["id"], e["type"], e["name"], json.dumps(e.get("aliases", []), ensure_ascii=False), e.get("explain"),
                             json.dumps(e.get("by_snapshot", {}), ensure_ascii=False), e.get("visible_from"),
                             json.dumps(e["links"]), json.dumps(e.get("series", [])), json.dumps(e.get("facts", []))))
        # énigme : références de faits
        for (body,) in self.db.execute("SELECT body FROM events WHERE body IS NOT NULL").fetchall():
            for ref in re.findall(r"\{\{f:([^}]+)\}\}", body):
                self.check(f"référence énigme {ref}", ref in self.facts, "fait inconnu")

    def export_jsonl(self):
        for table in ["snapshots", "sources", "facts", "series", "series_vintages", "events", "entities"]:
            cur = self.db.execute(f"SELECT * FROM {table}")
            cols = [c[0] for c in cur.description]
            with open(EVID / f"{table}.jsonl", "w") as fh:
                for row in cur.fetchall():
                    fh.write(json.dumps(dict(zip(cols, row)), ensure_ascii=False) + "\n")

    def run(self):
        print("Construction de la couche de preuves")
        self.sources()
        self.series_build()
        self.facts_build()
        self.events_build()
        self.entities_build()
        self.db.executemany("INSERT INTO build_log VALUES(?,?,?)", self.checks)
        self.db.commit()
        self.export_jsonl()
        n_ok = sum(1 for c in self.checks if c[1] == "OK")
        n_ko = len(self.checks) - n_ok
        counts = {t: self.db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                  for t in ["sources", "doc_blocks", "facts", "series_obs", "events", "entities"]}
        print(f"  {counts}")
        print(f"  contrôles : {n_ok} OK, {n_ko} en échec")
        if n_ko:
            sys.exit(1)


if __name__ == "__main__":
    Build().run()
