// ---- DESK : pont de données (inséré avant la classe d'origine par design/build_home.py) ----
// Le Desk fournit les données ; le rendu reste celui de Claude Design. Chaque chiffre garde sa nature.
const DESK_IDS = ["o_capex_ytd_q1fy26", "c_o_capex_q2fy26", "c_o_capex_q3fy26", "c_o_capex_q4fy26", "o_capex_q1fy27",
  "o_cfo_ytd_q1fy26", "c_o_cfo_q2fy26", "c_o_cfo_q3fy26", "c_o_cfo_q4fy26", "o_cfo_q1fy27", "o_capex_fy26", "o_cfo_fy26", "c_o_fcf_fy26",
  "c_o_cfo_cover_fy26", "c_o_bonds_total", "o_eq_gross", "o_eq_price", "o_eq_ref_oct30", "o_eq_ref_nov2", "c_o_disc_oct30", "c_o_disc_nov2"];
const DESK_CH = ["cash", "equity", "bonds", "capital", "fed"];
let DESK_F = {};  // faits du Desk par identifiant : valeur, unité, nature, vérification, source
const deskV = id => (DESK_F[id] ? DESK_F[id].value : NaN);
const deskFr = (v, d) => (v < 0 ? "−" : "") + Math.abs(v).toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d });
// lisibilité : trois chiffres significatifs pour un montant (96,2 Md$), un décimal au-delà de 10 % (17,9 %), un pour un multiple
const deskReadDec = (v, u, d) => { const a = Math.abs(v); if (/^(Md|M|k)[$€£]/.test(u || "")) return a >= 100 ? 0 : a >= 10 ? 1 : 2;
  if (u === "%") return a >= 10 ? 1 : Math.min(d == null ? 2 : d, 2); if (u === "pb") return 0; if (u === "x") return 1;
  if (["$", "€", "£"].includes(u)) return 2; return Math.min(d == null ? 1 : d, 1); };
const deskU = (v, u, d) => deskFr(v, deskReadDec(v, u, d)) + (u === "%" ? " %" : u && u !== "autre" ? " " + u : "");
const deskNature = f => !f ? "" : f.verification === "manual" ? "Saisi à la main, non vérifié"
  : f.nature === "calculated" ? "Calculé par le Desk" + (f.formula ? " : " + f.formula : "")
  : "Vérifié dans la source" + (f.source && f.source.title ? " : " + f.source.title : "");
const deskWhen = iso => { if (!iso) return ""; const d = new Date(iso), h = (Date.now() - d) / 3.6e6;
  if (h < 1) return "il y a " + Math.max(1, Math.round(h * 60)) + " min"; if (h < 24) return "il y a " + Math.round(h) + " h";
  return d.toLocaleDateString("fr-FR", { day: "numeric", month: "long" }); };
const deskDec = raw => { const m = String(raw || "").replace(/,(?=\d{3})/g, "").match(/[.,](\d+)/); return m ? Math.min(m[1].length, 3) : 0; };
const deskFig = f => deskU(f.value, f.unit, f.unit === "pb" ? 0 : f.calc ? (Math.abs(f.value) >= 100 ? 0 : 2) : (f.raw ? deskDec(f.raw) : (Math.abs(f.value) >= 100 ? 0 : 2)));
// deux premières phrases : l'essentiel d'un récit, pour une liste
const deskLead = s => { const m = String(s || "").match(/^(.+?[.!?])\s+(.+?[.!?])(\s|$)/); return m ? m[1] + " " + m[2] : String(s || ""); };
// les renvois aux faits disparaissent ; les citations de cours [cours: …] restent
const deskPlain = s => String(s || "").replace(/\s*\[(?!cours:)[^\]]{1,160}\]/g, "").replace(/\*\*([^*]+)\*\*/g, "$1").replace(/^#+\s*/gm, "").replace(/^\s*[-*]\s+/gm, "• ");
const deskJ = u => fetch(u).then(r => { if (!r.ok) throw new Error(u + " : " + r.status); return r.json(); });
const deskPost = (u, b) => fetch(u, { method: b === null ? "DELETE" : "POST", headers: { "Content-Type": "application/json" }, body: b === null ? undefined : JSON.stringify(b) }).then(r => r.json());
const DESK_PILL = { line: "#1A1410", bg: "#FFFFFF", fg: "#1A1410" }, DESK_PILL_ON = { line: "#1A1410", bg: "#1A1410", fg: "#FFFFFF" };
const deskRow = (i, label, status, go, on) => ({ num: i + 1, label, status, go, fgD: "#1A1410", stFg: on ? "#D9561C" : "#8C8077",
  arBg: on ? "#F06A2A" : "#F3EAE2", arFg: on ? "#FFFFFF" : "#1A1410" });
// libellé court pour la rangée de chiffres d'origine (trois colonnes étroites) : le libellé complet reste au survol
const deskShort = (s, n = 22) => { s = String(s || "").replace(/\s*\([^)]*\)\s*$/, ""); return s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s; };

// État de la veille (/api/veille/sante) : bannière d'alerte de l'accueil et ligne d'état du fil.
function deskSante(H) {
  if (!H) return { homeAlert: false, homeAlertTitle: "", homeAlertText: "", homeAlertMeta: "", filStatus: "" };
  const ok = H.last_ok, A = H.alert;
  const when = iso => new Date(iso).toLocaleString("fr-FR", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" }).replace(":", " h ");
  const pub = n => n === 0 ? "rien de nouveau à publier" : n + (n > 1 ? " événements publiés" : " événement publié");
  return {
    homeAlert: !!A,
    homeAlertTitle: A ? ({ "en échec": "La veille échoue", "en cours": "La veille reprend" }[A.kind] || "La veille ne tourne plus") : "",
    homeAlertText: A ? A.text : "",
    homeAlertMeta: ok ? "Dernier passage réussi le " + when(ok.at) + " : " + pub(ok.published) + "." : "Aucun passage réussi enregistré.",
    filStatus: ok ? "veille " + deskWhen(ok.at) + ", " + pub(ok.published) : "",
  };
}
