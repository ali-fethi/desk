// ---- DESK : logique de l'article interactif Nvidia (gabarit Claude Design repris tel quel) ----
// Le design fournissait le gabarit sans la logique. Celle-ci suit son modèle (LISEZ-MOI), avec trois corrections de méthode :
// 1. l'EBITDA est l'EBITDA réel (comptes SEC, douze mois glissants) et l'on passe de la valeur d'entreprise à la capitalisation par la
//    trésorerie nette, au lieu de diviser la capitalisation par VE/EBITDA ;
// 2. la lecture inverse du multiple intègre les flux versés pendant la période (DCF résolu pour la croissance) ;
// 3. les scénarios sont valorisés par le même DCF : la croissance et la marge portent l'exécution, une prime ajoutée au taux porte
//    l'incertitude, le multiple de sortie est commun ; aucun risque n'est compté deux fois.
// La réaction du marché est un rendement anormal sur une fenêtre d'événement (veille.reaction), pas une simple variation du jour.

const AID = "ev_1db6b81174fc882a";
const NB = "\u00a0";   // espace insécable : « 66,2 % » et « 3 925 Md$ » ne se coupent jamais
const nf = (v, d) => (v < 0 ? "−" : "") + Math.abs(v).toFixed(d).replace(".", ",").replace(/\B(?=(\d{3})+(?!\d))/g, NB);
const md = v => nf(v, Math.abs(v) >= 100 ? 0 : 1) + NB + "Md$";
const pc = (v, d = 1) => nf(v * 100, d) + NB + "%";
// texte dans un <text> SVG : un élément React, que le moteur insère sans l'envelopper dans un <span> HTML (invisible en SVG)
const T = v => React.createElement(React.Fragment, null, String(v));
const sgn = (v, d = 1) => (v > 0 ? "+" : "") + nf(v, d);
const dayFr = d => new Date(d + "T12:00:00Z").toLocaleDateString("fr-FR", { day: "numeric", month: "short" });
const plain = t => String(t || "").replace(/\s*\[(?!cours:)[^\]]{1,160}\]/g, "").replace(/\*\*([^*]+)\*\*/g, "$1").replace(/^#+\s*/gm, "");

const DEF = {
  pne: "Président non exécutif : il dirige le conseil d'administration sans diriger l'entreprise au quotidien. Le pouvoir opérationnel reste à la directrice générale par intérim.",
  cap: "Capitalisation boursière : cours de l'action × nombre d'actions. C'est la valeur des fonds propres, pas celle de toute l'entreprise.",
  ebitda: "EBITDA : résultat d'exploitation avant dotations aux amortissements. Il approche ce que l'activité dégage avant investissements, impôts et financement. Ici : comptes déposés à la SEC, non retraités.",
  ttm: "Douze mois glissants : les quatre derniers trimestres publiés, quelle que soit la date de clôture de l'exercice.",
  marge: "Marge opérationnelle : résultat d'exploitation ÷ chiffre d'affaires. La marge d'EBITDA, utilisée plus bas, ajoute les amortissements au numérateur.",
  mult: "Multiple VE/EBITDA : valeur d'entreprise (capitalisation + dette nette) ÷ EBITDA. Il rapporte ce que coûte toute l'entreprise à ce qu'elle dégage, quel que soit son financement.",
  pond: "Pondérer : multiplier chaque valeur par sa probabilité et additionner. Le résultat n'est pas un scénario : c'est une moyenne, qui dépend entièrement des probabilités choisies.",
  react: "Rendement anormal : le rendement de l'action moins celui d'une référence (le marché, le secteur) sur la même fenêtre. Il retire ce qui aurait touché toutes les actions, sans isoler parfaitement la cause.",
  n: "Durée de forte croissance : le nombre d'années pendant lesquelles on projette l'EBITDA avant de supposer un régime de croisière.",
  exit: "Multiple de sortie : le multiple VE/EBITDA auquel l'entreprise serait valorisée à la fin de la période, une fois la croissance ralentie.",
  mN: "Marge d'EBITDA en fin de période : elle relie la croissance de l'EBITDA à celle du chiffre d'affaires. Une marge qui baisse exige plus de ventes pour le même EBITDA.",
  r: "Taux d'actualisation : le rendement annuel exigé pour détenir l'entreprise (coût du capital). Plus il est élevé, moins un dollar futur vaut aujourd'hui.",
  conv: "Conversion en trésorerie : la part de l'EBITDA qui devient flux disponible (flux d'exploitation − investissements). Valeur par défaut : douze derniers mois, comptes SEC."
};
const FACTORS = [
  { key: "g", name: "Croissance", flex: 3 }, { key: "m", name: "Marges", flex: 2.4 }, { key: "r", name: "Risque", flex: 1.6 }, { key: "b", name: "Modèle économique", flex: 1.4 }
];
const SCEN = [
  { name: "Continuité", dot: "#1A1410", desc: "L'équipe en place exécute la feuille de route comme prévu. Le départ ne change rien aux résultats.",
    invalid: "l'enquête révèle des faits touchant les comptes ou la stratégie, ou si d'autres dirigeants partent." },
  { name: "Transition difficile", dot: "#F06A2A", desc: "Un passage à vide sur l'exécution : lancements retardés, décisions plus lentes, clients qui temporisent.",
    invalid: "les prochains résultats confirment la trajectoire de croissance et de marge sans fléchir." },
  { name: "Incertitude prolongée", dot: "#A89A8E", desc: "L'activité tient, mais l'enquête sans date de fin et l'absence de dirigeant permanent pèsent sur le risque perçu.",
    invalid: "le conseil nomme un dirigeant permanent et l'enquête se conclut sans fait nouveau." }
];
const PREC = [
  { k: "Rôle conservé", a: "Resté président du conseil", b: "A quitté tous ses mandats, administrateur compris",
    why: "Schultz revenait d'un siège qu'il occupait encore. Huang devrait être réintégré par un conseil qui mène une enquête sur des faits encore inconnus." },
  { k: "Motif du retour", a: "Répondre à une dégradation opérationnelle", b: "",
    why: "Le retour de Schultz réparait une activité qui se dégradait. Chez Nvidia, rien dans les comptes publiés n'appelle un sauvetage : le motif serait la gouvernance, pas l'exploitation." },
  { k: "Statut", a: "Retour effectif en janvier 2008", b: "Demande d'actionnaires rapportée par CNBC, non confirmée",
    why: "Un fait accompli contre une demande rapportée : le précédent montre qu'un retour est possible, pas qu'il est probable." }
];

class Component extends DCLogic {
  state = { D: null, err: null, open: {}, s1: { n: 5, exit: 12, mN: null, r: 10, conv: null }, a1: null, a2: null, a3: null,
    prec: 0, last: null,
    sc: [{ dg: 0, mN: null, prime: 0, w: 60 }, { dg: -3, mN: null, prime: 0, w: 25 }, { dg: 0, mN: null, prime: 1, w: 15 }],
    chatInput: "", messages: [], chatBusy: false };

  componentDidMount() {
    fetch("/api/veille/article/" + AID).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(D => {
      const m0 = Math.round(D.marge_ebitda * 1000) / 10, conv = Math.round(D.conversion * 100);
      this.setState(s => ({ D, s1: { ...s.s1, mN: m0, conv }, sc: s.sc.map((c, i) => ({ ...c, mN: i === 1 ? Math.round((m0 - 3.2) * 10) / 10 : m0 })) }));
      document.title = "Sans Jensen Huang, que vaut Nvidia ? — Desk";
    }).catch(e => this.setState({ err: String(e) }));
  }

  model() {
    const s = this.state, D = s.D;
    const m0 = Math.round(D.marge_ebitda * 1000) / 1000;   // la marge telle que l'affichent les curseurs (66,4 %) : la continuité tombe exactement sur le prix
    const M = { e0: D.ebitda, ev0: D.ve, n: s.s1.n, r: s.s1.r / 100, exit: s.s1.exit, conv: s.s1.conv / 100, m0 };
    const g = impliedGrowth(M);
    const d = dcf({ ...M, g });
    const gNo = growthWithoutFlows({ mult: D.ve_ebitda, n: M.n, r: M.r, exit: M.exit });
    const gRev = revenueGrowth({ g, n: M.n, m0, mN: s.s1.mN / 100 });
    const B = { ...M, g, netDebt: D.dette_nette };
    const vals = s.sc.map(c => scenarioValue(B, { dg: c.dg / 100, m: c.mN / 100, prime: c.prime / 100 }).equity);
    const wv = weighted(vals, s.sc.map(c => c.w));
    const R = D.reaction;
    const mkt = R && R.valeur_anormale_marche != null ? R.valeur_anormale_marche / 1e9 : null;
    const ibase = { e0: D.ebitda, ev0: D.ve, mult: D.ve_ebitda, m0 };
    const idef = { n: 5, r: 0.10, exit: 12, conv: Math.round(D.conversion * 100) / 100, mN: m0 };
    const scM = s.sc.map((c, i) => ({ nom: SCEN[i].name, dg: c.dg, dm: Math.round((c.mN - m0 * 100) * 10) / 10, prime: c.prime, w: c.w }));
    return { M, g, d, gNo, gRev, vals, wv, exp: vals[0] - wv, mkt, R, m0, B, ibase, idef, scM };
  }
  defaultSc(m0p) { return [{ dg: 0, mN: m0p, prime: 0, w: 60 }, { dg: -3, mN: Math.round((m0p - 3.2) * 10) / 10, prime: 0, w: 25 }, { dg: 0, mN: m0p, prime: 1, w: 15 }]; }

  async ask(q) {
    const s = this.state, D = s.D;
    if (!q || !q.trim() || s.chatBusy) return;
    const convo = [...s.messages, { role: "user", text: q.trim() }];
    this.setState({ messages: convo, chatInput: "", chatBusy: true });
    let answer;
    try {
      const m = D ? this.model() : null;
      const reglages = D ? { lecture_inverse: { ...s.s1, croissance_compatible_pct: +(m.g * 100).toFixed(1), sans_flux_pct: +(m.gNo * 100).toFixed(1) },
        pistes_ouvertes: { multiple: s.a1, comparables: s.a2, scenarios: s.a3 }, scenarios: s.sc.map((c, i) => ({ nom: SCEN[i].name, ...c, valeur_mds: Math.round(m.vals[i]) })),
        ecart_pondere_mds: Math.round(m.exp), reaction_anormale_mds: m.mkt != null ? Math.round(m.mkt) : null, dernier_reglage: s.last } : {};
      const r = await fetch("/api/professor/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question: q.trim(),
        context: { snapshot: "F3", event_id: AID, mode: "copilot", register: "auto", page: { route: location.pathname, title: document.title },
          objets_ouverts: { conversation: convo, ce_que_le_lecteur_manipule: reglages } } }) }).then(r => r.json());
      answer = r.turn && r.turn.answer ? plain(r.turn.answer) : (r.error || "La réponse n'a pas pu être générée. Renvoie ta question.");
    } catch (e) { answer = "La réponse n'a pas pu être générée. Renvoie ta question."; }
    this.setState(st => ({ messages: [...st.messages, { role: "prof", text: String(answer).trim() }], chatBusy: false }));
  }

  renderVals() {
    const s = this.state, D = s.D;
    const tgl = k => () => this.setState(st => ({ open: { ...st.open, [k]: !st.open[k] } }));
    const tg = {}, op = {};
    for (const k of Object.keys(DEF)) { tg[k] = tgl(k); op[k] = !!s.open[k]; }
    const chat = {
      chatInput: s.chatInput, setChatInput: e => this.setState({ chatInput: e.target.value }),
      chatKey: e => { if (e.key === "Enter") this.ask(s.chatInput); }, sendChat: () => this.ask(s.chatInput),
      chatPlaceholder: s.last ? `Une question sur « ${s.last} » ?` : "Une question sur ce cas ? Le professeur voit tes réglages",
      hasMessages: s.messages.length > 0 || s.chatBusy, chatBusy: s.chatBusy, closeChat: () => this.setState({ messages: [] }),
      ctxShort: "les faits, tes curseurs, tes scénarios" + (s.last ? ` (dernier réglage : ${s.last})` : ""),
      messages: s.messages.map(m => m.role === "user"
        ? { text: m.text, align: "flex-end", bg: "#FFEBDD", pad: "8px 12px", ff: "'Geist', sans-serif", fs: "13.5px" }
        : { text: m.text, align: "flex-start", bg: "#FFF8F3", pad: "12px 14px", ff: "'Newsreader', serif", fs: "15.5px" }),
      tg, op, def: DEF
    };
    if (!D) {
      const dash = "…";
      return { ...chat, expTxt: dash, expW: "0%", mktPos: "0%", mktTxt: dash, mktLabel: "Marché", expLabel: "écart selon tes réglages", expSub: s.err ? "Données indisponibles : " + s.err : "Chargement des données du Desk",
        verdict: "", px: dash, chg13: dash, chg12: dash, capTxt: dash, multTxt: dash, growthTxt: dash, ebitdaLine: "", qDate: dash, qRev: dash, qMargin: dash, reactLine: "", reactBody: "",
        legendCalc: dash, s1Sliders: [], gETxt: dash, nTxt: dash, exitTxt: dash, s1Compare: "", s1Rev: "", s1Formula: "", s1Note: "", bars: [], askS1: () => {},
        factorNotes: [], s2Conclusion: "", s2Method: "", comps: [], p1: [], p2: [], p3: [], e1: { on: false }, e2: { on: false }, e3: { on: false }, s3Intro: "", scen: [], ticks: [], dots: [], preX: 0, nowX: 0, wX: 0, wRot: "", wLabX: 0, wTxt: "",
        preLab: "", nowLab: "", askS3: () => {}, prec: [] };
    }
    const m = this.model(), R = m.R;
    const set1 = (k, lab) => e => this.setState(st => ({ s1: { ...st.s1, [k]: +e.target.value }, last: lab, a1: null }));
    // ---- bandeau et bloc sombre : l'écart pondéré DÉCOULE des réglages ; ce n'est pas une valeur attribuable à Huang
    const scale = Math.max(Math.abs(m.exp), Math.abs(m.mkt || 0), 1) * 1.4;
    const ratio = m.mkt ? m.exp / Math.abs(m.mkt) : null;
    const verdict = m.mkt == null ? "Cet écart découle de tes réglages." :
      `C'est ${ratio > 1.25 ? `${nf(ratio, 1)} fois` : ratio < 0.8 ? `moins que` : "à peu près"} ce que le marché a retiré en rendement anormal les ${dayFr(R.jours[0].jour)} et ${dayFr(R.t1)} (${md(m.mkt)}). ` +
      (ratio > 1.25 ? "Soit tes réglages sont plus prudents que le marché, soit il n'a pas encore intégré le risque d'exécution." : ratio < 0.8 ? "Tes réglages sont plus sereins que le marché : soit il surréagit, soit tu sous-estimes le risque." : "Tes réglages rejoignent à peu près la réaction du marché.") +
      " Il dépend des probabilités et hypothèses choisies : il ne mesure pas la valeur de Huang.";
    // ---- section 1 : lecture inverse avec les flux
    const s1Sliders = [
      { k: "n", label: "Durée de forte croissance", min: 2, max: 10, step: 1, disp: `${s.s1.n}${NB}ans` },
      { k: "exit", label: "Multiple de sortie", min: 6, max: 30, step: 0.5, disp: nf(s.s1.exit, 1) + "×" },
      { k: "mN", label: "Marge d'EBITDA en fin de période", min: 40, max: 80, step: 0.1, disp: nf(s.s1.mN, 1) + " %" },
      { k: "r", label: "Taux d'actualisation", min: 6, max: 16, step: 0.5, disp: nf(s.s1.r, 1) + " %" },
      { k: "conv", label: "Conversion en trésorerie", min: 30, max: 90, step: 1, disp: nf(s.s1.conv, 0) + " % de l'EBITDA" }
    ].map(x => ({ ...x, val: s.s1[x.k], on: set1(x.k, x.label), tg: tgl(x.k), open: !!s.open[x.k], def: DEF[x.k] }));
    const path = m.d.path, bw = 560 / path.length, top = Math.max(...path);
    const bars = path.map((v, i) => { const h = 150 * v / top; return { x: i * bw + 6, w: bw - 12, h, y: 176 - h, cx: i * bw + bw / 2, ty: 176 - h - 6,
      lab: T(i === 0 ? "aujourd'hui" : `an ${i}`), val: T(nf(v, 0)), fill: i === 0 ? "#1A1410" : i === path.length - 1 ? "#F06A2A" : "#FFB07A", tfill: i === 0 ? "#1A1410" : "#B4440F" }; });
    // ---- section 2 : comparables chiffrés (multiples du Desk) ; les facteurs restent qualitatifs
    const NOTE = {
      g: `Un multiple paie la croissance future. Avec un EBITDA en hausse de ${pc(D.croissance_ebitda, 0)} sur un an (comptes SEC), Nvidia se paierait plus cher qu'un voisin plus lent, avec ou sans Huang.`,
      m: `À chiffre d'affaires égal, une marge d'EBITDA de ${pc(D.marge_ebitda)} produit beaucoup plus de flux. Le marché paie aussi la solidité de cette marge.`,
      r: "Une entreprise jugée moins risquée se voit appliquer un taux d'actualisation plus bas, donc un multiple plus élevé. Ce risque inclut la dépendance à un client ou à un dirigeant.",
      b: "Logiciel, écosystème de développeurs, puces : un modèle qui verrouille ses clients vaut plus qu'un fabricant interchangeable. Cet avantage tient-il à l'organisation ou à l'homme ?"
    };
    // ---- section 3 : scénarios valorisés par le même DCF
    const scen = s.sc.map((c, i) => {
      const setK = (k, lab) => e => this.setState(st => ({ sc: st.sc.map((x, j) => j === i ? { ...x, [k]: +e.target.value } : x), last: `${SCEN[i].name}, ${lab.toLowerCase()}`, a3: null }));
      const v = m.vals[i], dv = v - D.capitalisation, wsum = s.sc.reduce((a, x) => a + x.w, 0) || 1;
      return { name: SCEN[i].name, desc: SCEN[i].desc, dot: SCEN[i].dot, invalid: SCEN[i].invalid, wTxt: nf(100 * c.w / wsum, 0) + " %",
        line: i === 0 ? "#EADFD4" : "#F3E2D4", bg: "#FFFFFF",
        sliders: [
          { label: "Croissance de l'EBITDA vs continuité, par an", min: -10, max: 5, step: 0.5, val: c.dg, disp: sgn(c.dg, 1) + " pt", on: setK("dg", "croissance") },
          { label: "Marge d'EBITDA en fin de période", min: 50, max: 75, step: 0.1, val: c.mN, disp: nf(c.mN, 1) + " %", on: setK("mN", "marge") },
          { label: "Prime de risque ajoutée au taux", min: 0, max: 5, step: 0.25, val: c.prime, disp: "+" + nf(c.prime, 2) + " pt", on: setK("prime", "prime de risque") },
          { label: "Probabilité", min: 0, max: 100, step: 5, val: c.w, disp: nf(100 * c.w / wsum, 0) + " %", on: setK("w", "probabilité") }],
        formula: `g ${nf((m.g + c.dg / 100) * 100, 1)} %, marge ${nf(c.mN, 1)} %, r ${nf(s.s1.r + c.prime, 1)} %, sortie ${nf(s.s1.exit, 1)}× ; + trésorerie nette ${md(-D.dette_nette)}`,
        hyp: `Croissance ${sgn(c.dg, 1)} pt par an, marge d'EBITDA ${nf(c.mN, 1)}${NB}% en fin de période, prime de taux +${nf(c.prime, 2)} pt.`,
        vTxt: md(v), dTxt: Math.abs(dv) < 1 ? "= prix actuel" : (dv > 0 ? "+" : "−") + md(Math.abs(dv)), dFg: Math.abs(dv) < 1 ? "#8C8077" : dv < 0 ? "#C2361D" : "#1E8A5A" };
    });
    const cap0 = R && R.cap_t0 ? R.cap_t0 / 1e9 : D.capitalisation;
    const lo = Math.min(...m.vals, D.capitalisation, cap0) * 0.95, hi = Math.max(...m.vals, D.capitalisation, cap0) * 1.03;
    const X = v => 20 + (v - lo) / (hi - lo) * 600;
    const step = (hi - lo) > 1200 ? 500 : 250, ticks = [];
    for (let t = Math.ceil(lo / step) * step; t <= hi; t += step) ticks.push({ x: X(t), lab: T(nf(t, 0)) });
    const wsum = s.sc.reduce((a, x) => a + x.w, 0) || 1;
    // ---- réaction du marché
    const day12 = R && R.jours[0], day13 = R && R.jours[R.jours.length - 1];
    const reactLine = R ? `Rendement anormal du ${dayFr(R.jours[0].jour)} au ${dayFr(R.t1)} : ${pc(R.bhar_marche)} contre le S&P 500, soit ${md(m.mkt)} ; ${pc(R.bhar_secteur)} contre ${R.references.secteur}.` : "Réaction du marché indisponible.";
    const reactBody = R ? `Nvidia ${pc(R.cumul.societe)} (${pc(day12.r_societe)} le ${dayFr(day12.jour)}, ${pc(day13.r_societe)} le ${dayFr(day13.jour)}), le S&P 500 ${pc(R.cumul.marche)}, ${R.references.secteur} ${pc(R.cumul.secteur)}, depuis la clôture du ${dayFr(R.t0)} (capitalisation ${md(cap0)}).` : "";
    // ---- pistes guidées (models.js) : une question, le réglage qu'elle applique, une explication calculée
    const pill = (on, q, pick) => ({ q, on: pick, line: on ? "#1A1410" : "#E3D6CA", bg: on ? "#1A1410" : "#FFFFFF", fg: on ? "#FFFFFF" : "#1A1410" });
    const E = e => e ? { on: true, d: e.demontre, i: e.implique, l: e.limite } : { on: false, d: "", i: "", l: "" };
    const P1 = inversePistes(m.ibase, m.idef);
    const cfg1 = { n: s.s1.n, r: s.s1.r / 100, exit: s.s1.exit, conv: s.s1.conv / 100, mN: s.s1.mN / 100 };
    const p1 = P1.map((x, i) => pill(s.a1 === i, x.q, () => this.setState(st => {
      if (st.a1 === i) return { a1: null, s1: { ...st.s1, n: 5, exit: 12, r: 10, conv: Math.round(D.conversion * 100) } };
      const c = { ...m.idef, ...x.set };
      return { a1: i, last: x.q, s1: { ...st.s1, n: c.n, exit: c.exit, r: Math.round(c.r * 1000) / 10, conv: Math.round(c.conv * 100) } };
    })));
    const e1 = E(s.a1 != null ? inverseExplain(m.ibase, m.idef, cfg1) : null);
    const rows = (D.comparables || []).map(x => ({ ...x, nom: x.nom === x.nom.toUpperCase() ? x.nom.toLowerCase().replace(/\b\w/g, c => c.toUpperCase()).replace(/ (Inc|Corp)$/, "") : x.nom.replace(/,?\s+(Inc|Corp)\.?$/, "") }));
    if (rows[0]) rows[0].nom = "Nvidia";
    const P2 = rows.length > 1 ? compPistes(rows) : [];
    const p2 = P2.map((x, i) => pill(s.a2 === i, x.q, () => this.setState(st => ({ a2: st.a2 === i ? null : i, last: x.q }))));
    const e2 = E(s.a2 != null ? compExplain(rows, P2[s.a2].set, { ebitda: D.ebitda, netDebt: D.dette_nette, cap: D.capitalisation }) : null);
    const pairPick = s.a2 != null ? P2[s.a2].set.pair : null;
    const comps = rows.map((x, i) => ({ nom: x.nom, mult: x.ve_ebitda ? nf(x.ve_ebitda, 1) + "×" : "—", g: x.croissance != null ? pc(x.croissance, 0) : "—",
      m: x.marge != null ? pc(x.marge) : "—", c: x.conversion != null ? pc(x.conversion, 0) : "—", fw: i === 0 ? 600 : 400, bg: x.nom === pairPick ? "#FFF1EA" : i === 0 ? "#FFF8F3" : "#FFFFFF" }));
    const cheaper = rows.length > 1 && rows.slice(1).every(x => x.ve_ebitda > rows[0].ve_ebitda);
    const P3 = scenPistes(m.scM);
    const p3 = P3.map((x, i) => pill(s.a3 === i, x.q, () => this.setState(st => {
      const def = this.defaultSc(Math.round(D.marge_ebitda * 1000) / 10);
      if (st.a3 === i) return { a3: null, sc: def };
      const set = x.set, sc = def.map((c, j) => j !== set.idx ? c : { ...c, ...(set.w != null ? { w: set.w } : {}), ...(set.prime != null ? { prime: set.prime } : {}),
        ...(set.dm != null ? { mN: Math.round((Math.round(D.marge_ebitda * 1000) / 10 + set.dm) * 10) / 10 } : {}) });
      return { a3: i, sc, last: x.q };
    })));
    let e3 = E(null);
    if (s.a3 != null) {
      const def = this.defaultSc(Math.round(D.marge_ebitda * 1000) / 10), B0 = { ...m.M, g: m.g, netDebt: D.dette_nette };
      const val = list => { const v = list.map(c => scenarioValue(B0, { dg: c.dg / 100, m: c.mN / 100, prime: c.prime / 100 }).equity); return { vals: v, wv: weighted(v, list.map(c => c.w)), cont: v[0] }; };
      e3 = E(scenExplain(val(def), val(s.sc), SCEN[P3[s.a3].set.idx].name));
    }
    return {
      ...chat, p1, e1, p2, e2, comps, p3, e3,
      s2Conclusion: rows.length > 1 ? (cheaper ? `Nvidia se paie moins cher que ses voisins par dollar d'EBITDA (${comps[0].mult} contre ${comps.slice(1).map(c => c.mult).join(" et ")}) : la comparaison ne fait apparaître aucune « prime Huang » à expliquer. Les multiples plus élevés des voisins reflètent leurs propres perspectives, pas un manque chez Nvidia. C'est pourquoi on passe aux scénarios.`
        : `L'écart de multiple existe, mais la croissance et la marge l'expliquent en partie ; ce qui reste mélange l'effet d'un dirigeant, l'exécution et l'humeur du marché. C'est pourquoi on passe aux scénarios.`) : "",
      s2Method: `Multiples calculés par le Desk au cours de clôture du ${rows[0] ? dayFr(rows[0].seance) : ""} (cours trouvés par recherche et vérifiés par citation) sur les comptes déposés à la SEC, douze mois glissants : valeur d'entreprise = capitalisation + dette nette ; EBITDA publié, non retraité ; croissance de l'EBITDA mesurée sur l'exercice précédent. Valeur implicite = multiple du pair × EBITDA de Nvidia + trésorerie nette. Les facteurs ci-dessous ne sont pas chiffrés séparément : un multiple les mêle tous.`,
      expTxt: md(m.exp), expLabel: "d'écart pondéré, selon tes réglages", expW: Math.min(100, 100 * Math.abs(m.exp) / scale) + "%", mktPos: Math.min(100, 100 * Math.abs(m.mkt || 0) / scale) + "%",
      mktLabel: R ? `Rendement anormal ${dayFr(R.jours[0].jour).replace(/\s.*/, "")}-${dayFr(R.t1)} :` : "Marché :", mktTxt: m.mkt != null ? md(m.mkt) : "n.d.",
      expSub: `soit ${pc(m.exp / D.capitalisation)} de la capitalisation ; écart entre la continuité et la valeur pondérée de tes scénarios. Réglages par défaut : choix de conception, pas une valeur de Huang.`,
      verdict,
      px: nf(D.cours, 2) + " $", chg13: pc(Math.abs(day13 ? day13.r_societe : 0), 2), chg12: pc(Math.abs(day12 ? day12.r_societe : 0), 2), capTxt: md(D.capitalisation),
      multTxt: nf(D.ve_ebitda, 1) + "×", growthTxt: pc(D.croissance_ebitda, 0),
      ebitdaLine: `EBITDA : ${md(D.ebitda)} (comptes SEC). Valeur d'entreprise ${md(D.ve)} = capitalisation ${md(D.capitalisation)} − trésorerie nette ${md(-D.dette_nette)}.`,
      qDate: D.trimestre ? "Trimestre clos le " + dayFr(D.trimestre.fin) : "Dernier trimestre", qRev: D.trimestre ? md(D.trimestre.ca) : "n.d.", qMargin: D.trimestre ? pc(D.trimestre.marge_op) : "n.d.",
      reactLine, reactBody, legendCalc: md(D.ebitda),
      s1Sliders, gETxt: pc(m.g), nTxt: `${s.s1.n}${NB}ans`, exitTxt: nf(s.s1.exit, 1) + "×",
      s1Compare: `Sans compter la trésorerie produite pendant ces ${s.s1.n} ans, le même calcul donnerait ${pc(m.gNo)} : il mettrait toute la valeur dans la sortie et surestimerait la croissance nécessaire. Pour situer : l'EBITDA a progressé de ${pc(D.croissance_ebitda, 0)} sur un an.`,
      s1Rev: `Avec une marge d'EBITDA de ${nf(s.s1.mN, 1)} % en fin de période, contre ${pc(D.marge_ebitda)} aujourd'hui, le chiffre d'affaires devrait croître de ${pc(m.gRev)} par an.`,
      s1Formula: `flux ${nf(m.d.pvFlows, 0)} + sortie ${nf(m.d.pvExit, 0)} = VE ${nf(D.ve, 0)}`,
      s1Note: `Ce que le calcul mesure : la croissance de l'EBITDA qui rend la valeur actuelle des flux disponibles (${nf(s.s1.conv, 0)} % de l'EBITDA) et de la valeur de sortie égale à la valeur d'entreprise. Ce n'est pas la croissance « exigée par le marché » : le marché fixe le prix, pas ces hypothèses. Le calcul ignore les rachats d'actions et suppose que la conversion en trésorerie reste celle des douze derniers mois.`,
      bars, askS1: () => this.ask("Ces hypothèses sont-elles réalistes ?"),
      factorNotes: FACTORS.map(f => ({ name: f.name, text: NOTE[f.key] })),
      s3Intro: `Chaque valeur = flux disponibles actualisés sur ${s.s1.n} ans + valeur de sortie (même méthode qu'en 1), plus la trésorerie nette de ${md(-D.dette_nette)}. La croissance et la marge portent l'exécution ; la prime ajoutée au taux porte l'incertitude ; le multiple de sortie, réglé en 1, est commun aux trois : aucun risque n'est compté deux fois, car le multiple d'aujourd'hui contient déjà la croissance attendue. Continuité = la croissance compatible avec le prix actuel. Probabilités et écarts par défaut : hypothèses de la rédaction. L'écart pondéré qui en découle n'est pas une valeur attribuable à Huang.`,
      scen, ticks, preX: X(cap0), nowX: X(D.capitalisation), preLab: T(R ? `avant le ${dayFr(R.jours[0].jour)}` : ""), nowLab: T(`aujourd'hui ${nf(D.capitalisation, 0)}`),
      dots: m.vals.map((v, i) => ({ x: X(v), r: 5 + 12 * s.sc[i].w / wsum, fill: SCEN[i].dot })),
      wX: X(m.wv) - 6, wRot: `rotate(45 ${X(m.wv)} 61)`, wLabX: X(m.wv), wTxt: T(md(m.wv)),
      askS3: () => this.ask("Que penses-tu de mes scénarios ?"),
      prec: PREC.map((p, i) => ({ k: p.k, a: p.a, b: i === 1 ? `Marge opérationnelle de ${D.trimestre ? pc(D.trimestre.marge_op) : "n.d."}, EBITDA en hausse de ${pc(D.croissance_ebitda, 0)}` : p.b,
        why: p.why, open: s.prec === i, bg: s.prec === i ? "#FFF8F3" : "#FFFFFF", on: () => this.setState({ prec: s.prec === i ? null : i }) }))
    };
  }
}
