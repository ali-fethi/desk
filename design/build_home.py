"""Construit l'accueil du Desk à partir des sources d'origine du design (design/src), sans réécrire son rendu.

- Le gabarit, le moteur (support.js), React et les polices sont repris tels quels, sous leurs noms d'origine.
- Seuls changent : les données (bandeau, fil, chiffres Oracle) lues dans le Desk, le professeur branché sur celui du Desk,
  les parties du dossier vers les chapitres du Desk, et les blocs Lexique / Révision masqués (décision d'Ali).
Chaque modification est listée ci-dessous et vérifiée (assert) : si le design change, la construction s'arrête au lieu de deviner.

Usage : python design/build_home.py   (écrit web/public/dc/)
"""
from __future__ import annotations

import base64
import gzip
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src" / "Desk v11.dc.html"
EXPORT = ROOT / "Desk_v11.html"
OUT = ROOT.parent / "web" / "public" / "dc"


def sub(text, old, new, count=1):
    assert text.count(old) >= 1, f"motif introuvable dans le design : {old[:80]!r}"
    return text.replace(old, new, count)


def assets():
    """Fichiers du paquet (moteur, React, polices) écrits sous leur identifiant d'origine."""
    s = EXPORT.read_text(encoding="utf-8")
    man = json.loads(re.search(r'<script type="__bundler/manifest">(.*?)</script>', s, re.S).group(1))
    ext = json.loads(re.search(r'<script type="__bundler/ext_resources">(.*?)</script>', s, re.S).group(1))
    OUT.mkdir(parents=True, exist_ok=True)
    for uid, e in man.items():
        b = base64.b64decode(e["data"])
        if str(e.get("compressed")) == "True":
            b = gzip.decompress(b)
        (OUT / uid).write_bytes(b)
    react = {r["id"].split("/")[3].split("@")[0]: r["uuid"] for r in ext}  # react, react-dom
    return react


def build():
    react = assets()
    t = SRC.read_text(encoding="utf-8")

    # 1. React en local, avant le moteur (le moteur ne va au CDN que si window.React manque)
    t = sub(t, '<script src="b3c53632-78dd-4d64-aa39-40d46eaff2a4"></script>',
            f'<script src="{react["react"]}"></script>\n<script src="{react["react-dom"]}"></script>\n'
            '<script src="b3c53632-78dd-4d64-aa39-40d46eaff2a4"></script>\n<title>Desk</title>')

    # 2. Gabarit : trois textes écrits en dur deviennent des variables (valeurs du Desk) ; Lexique et Révision masqués
    # (les textes SVG « Trou » et « Pire trimestre » restent écrits en dur dans le gabarit : le moteur entoure toute variable
    #  d'un <span>, que SVG n'affiche pas. Ils sont remplacés après le rendu par les valeurs du Desk, voir componentDidUpdate.)
    lex_start = t.index('      <button sc-camel-on-click="{{ goLexique }}"')
    lex_end = t.index("      </button>", lex_start) + len("      </button>")
    t = t[:lex_start] + '<sc-if value="{{ showLearning }}" hint-placeholder-val="{{ false }}">\n' + t[lex_start:lex_end] + "\n      </sc-if>" + t[lex_end:]
    side = t.index('<div style="flex:1 1 340px;min-width:0;display:flex;flex-direction:column;gap:20px">')
    first = t.index("<section", side)
    wire = t.index('<span style="font-size:13.5px;font-weight:500">Le fil</span>', side)
    wire_sec = t.rindex("<section", side, wire)
    t = t[:first] + '<sc-if value="{{ showLearning }}" hint-placeholder-val="{{ false }}">\n          ' + t[first:wire_sec] + "</sc-if>\n\n          " + t[wire_sec:]

    # 3. Script : données du Desk
    t = sub(t, "class Component extends DCLogic {", r'''// ---- DESK : pont vers les données, la veille et le professeur du Desk (le rendu du design n'est pas modifié) ----
const DESK_FACTS = ["o_capex_ytd_q1fy26", "c_o_capex_q2fy26", "c_o_capex_q3fy26", "c_o_capex_q4fy26", "o_capex_q1fy27",
  "o_cfo_ytd_q1fy26", "c_o_cfo_q2fy26", "c_o_cfo_q3fy26", "c_o_cfo_q4fy26", "o_cfo_q1fy27", "o_capex_fy26", "o_cfo_fy26", "c_o_fcf_fy26"];
const DESK_CH = ["cash", "equity", "bonds", "capital", "fed"];
const deskWhen = iso => { if (!iso) return ""; const d = new Date(iso), h = (Date.now() - d) / 3.6e6;
  if (h < 1) return "il y a " + Math.max(1, Math.round(h * 60)) + " min"; if (h < 24) return "il y a " + Math.round(h) + " h";
  return d.toLocaleDateString("fr-FR", { day: "numeric", month: "long" }); };
const deskNum = (v, unit, raw) => { const m = String(raw || "").replace(/,(?=\d{3})/g, "").match(/[.,](\d+)/);
  const dec = m ? Math.min(m[1].length, 3) : (Math.abs(v) >= 100 ? 0 : 2);
  return (v < 0 ? "−" : "") + Math.abs(v).toLocaleString("fr-FR", { minimumFractionDigits: dec, maximumFractionDigits: dec }) + (unit === "%" ? " %" : unit ? " " + unit : ""); };
const deskPlain = s => String(s || "").replace(/\s*\[[^\]]{1,160}\]/g, "").replace(/\*\*([^*]+)\*\*/g, "$1").replace(/^#+\s*/gm, "").replace(/^\s*[-*]\s+/gm, "• ");

class Component extends DCLogic {''')
    t = sub(t, """  componentDidUpdate() {
    const s = this.state, p = this._prev || {};""", """  componentDidUpdate() {
    const s = this.state, p = this._prev || {};
    // DESK : textes SVG fixes du gabarit, remplacés par les valeurs vérifiées du Desk
    if (s.desk && s.desk.f && s.desk.f.c_o_fcf_fy26 != null) {
      const v = this.renderVals();
      document.querySelectorAll("svg text").forEach(el => {
        if (/^Trou : /.test(el.textContent) && el.textContent !== v.gapText) el.textContent = v.gapText;
        if (/^Pire trimestre : /.test(el.textContent) && el.textContent !== v.worstText) el.textContent = v.worstText;
      });
    }""")
    t = sub(t, "  componentDidMount() {\n", '''  componentDidMount() {
    // DESK : faits vérifiés (Oracle), veille (bandeau, fil)
    const j = u => fetch(u).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); });
    Promise.all([j("/api/facts?as_of=O2&ids=" + DESK_FACTS.join(",")), j("/api/veille/tape?n=12"), j("/api/veille/events?days=7")])
      .then(([facts, tape, ev]) => {
        const f = {}; (facts.facts || facts).forEach(x => { f[x.id] = x.value; });
        const q = (c, o, l) => ({ l, c: f[c], o: f[o] });
        const Qd = [q("o_capex_ytd_q1fy26", "o_cfo_ytd_q1fy26", "T1 26"), q("c_o_capex_q2fy26", "c_o_cfo_q2fy26", "T2 26"), q("c_o_capex_q3fy26", "c_o_cfo_q3fy26", "T3 26"),
          q("c_o_capex_q4fy26", "c_o_cfo_q4fy26", "T4 26"), q("o_capex_q1fy27", "o_cfo_q1fy27", "T1 27")];
        if (Qd.some(x => x.c == null || x.o == null)) throw new Error("faits Oracle incomplets");
        Q.splice(0, Q.length, ...Qd);
        this.setState({ desk: { f, tape, events: ev.events || [] } });
      })
      .catch(e => this.setState({ desk: { error: String(e), f: {}, tape: [], events: [] } }));
''')
    # graphique, bulles, bandeau, fil : valeurs du Desk
    t = sub(t, "    const s = this.state;\n    const isHome = s.view === \"home\";", '''    const s = this.state;
    const DK = s.desk || { f: {}, tape: [], events: [] }, F = DK.f;
    const isHome = s.view === "home" && !!s.desk;''')
    t = sub(t, '''    const wire = ["fed", "svb"].map(id => {
      const c = CASES[id];
      return { theme: c.theme, date: c.date, title: c.title, dek: c.dek, spark: !!c.spark, go: () => this.openCase(id), status: "en préparation", statusFg: "#A89A8E" };
    });''', '''    const wire = DK.events.slice(0, 10).map(e => ({ theme: e.category + (e.zone ? ", " + e.zone : ""), date: deskWhen(e.source_published_at),
      title: e.title, dek: e.dek, spark: false, go: () => { location.href = "/#/e/" + e.id; }, status: e.publisher || "", statusFg: "#A89A8E" }));''')
    t = sub(t, "      tape: [...TAPE, ...TAPE],", '''      tape: (DK.tape.length ? [...DK.tape, ...DK.tape] : []).map(x => ({ k: x.k, v: deskNum(x.value, x.unit, x.raw), c: x.value < 0 ? "#C2361D" : "#D9561C" })),
      showLearning: false,
      gapText: F.c_o_fcf_fy26 != null ? "Trou : " + fmt(-F.c_o_fcf_fy26).replace("−", "") : "",
      worstText: (() => { const w = Q.reduce((a, q) => (q.o - q.c < a.o - a.c ? q : a), Q[0]); return "Pire trimestre : " + fmt(w.o - w.c).replace(" Md$", ""); })(),''')
    t = sub(t, "isHome, isCase: !isHome,", "isHome, isCase: s.view === \"case\",")  # pendant le chargement des données, ni accueil ni cas
    t = sub(t, "readF: fmt(h ? h.o - h.c : -23.68)", "readF: fmt(h ? h.o - h.c : (F.c_o_fcf_fy26 ?? 0))")
    t = sub(t, "readC: fmt(h ? h.c : 55.66), readO: fmt(h ? h.o : 31.98)", "readC: fmt(h ? h.c : (F.o_capex_fy26 ?? 0)), readO: fmt(h ? h.o : (F.o_cfo_fy26 ?? 0))")
    # parties du dossier et ouverture : chapitres du Desk
    t = sub(t, "      return { label, go: () => written ? this.openCase(id, i) : this.openCase(id),",
            "      return { label, go: () => { location.href = id === \"oracle\" ? (i === 2 ? \"/#/s/oracle/coupon\" : \"/#/s/oracle?c=\" + DESK_CH[i]) : \"/#/\"; },")
    t = sub(t, "const partsOf = (id) => CASES[id].parts.map((label, i) => {\n      const written = i < CASES[id].written,",
            "const partsOf = (id) => CASES[id].parts.map((label, i) => {\n      const written = id === \"oracle\" || i < CASES[id].written,")
    t = sub(t, 'openP0: () => this.openCase("oracle", 0), openP1: () => this.openCase("oracle", 1),',
            'openP0: () => { location.href = "/#/s/oracle?c=cash"; }, openP1: () => { location.href = "/#/s/oracle?c=equity"; },')
    t = sub(t, "      openOracle: () => this.openCase(\"oracle\"),", "      openOracle: () => { location.href = \"/#/s/oracle?c=cash\"; },")
    # professeur : celui du Desk, dans la fenêtre du design
    ask_start = t.index("    let answer;\n    try {\n      answer = await window.claude.complete(")
    ask_end = t.index("    this.setState(s => ({ messages: [...s.messages, { role: \"prof\"", ask_start)
    t = t[:ask_start] + '''    let answer;
    try {  // DESK : professeur du Desk (outils, chiffres vérifiés, coût mesuré)
      const r = await fetch("/api/professor/ask", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: q, context: { snapshot: "F3", mode: "copilot", register: "auto", page: { route: "accueil", title: "Desk, accueil" },
          objets_ouverts: { accueil: "fil de la veille et dossier Oracle", conversation: convo } } }) });
      const d = await r.json();
      answer = d.turn && d.turn.answer ? deskPlain(d.turn.answer) : (d.error || "La réponse n'a pas pu être générée. Renvoie ta question.");
    } catch (e) { answer = "La réponse n'a pas pu être générée. Renvoie ta question."; }
''' + t[ask_end:]
    (OUT / "index.html").write_text(t, encoding="utf-8")
    print(f"écrit {OUT / 'index.html'} ({len(t)} caractères) et {len(list(OUT.iterdir())) - 1} fichiers d'origine")


if __name__ == "__main__":
    build()
