  // ---- DESK : méthodes ajoutées à la classe d'origine (données, navigation, professeur, mémoire) ----
  deskBoot() {
    Promise.all([deskJ("/api/facts?as_of=O2&ids=" + DESK_IDS.join(",")), deskJ("/api/veille/tape?n=12"), deskJ("/api/veille/events?days=7")])
      .then(([fa, tape, ev]) => {
        DESK_F = {}; (fa.facts || []).forEach(x => { DESK_F[x.id] = x; });
        const q = (c, o, l) => ({ l, c: deskV(c), o: deskV(o) });
        const Qd = [q("o_capex_ytd_q1fy26", "o_cfo_ytd_q1fy26", "T1 26"), q("c_o_capex_q2fy26", "c_o_cfo_q2fy26", "T2 26"), q("c_o_capex_q3fy26", "c_o_cfo_q3fy26", "T3 26"),
          q("c_o_capex_q4fy26", "c_o_cfo_q4fy26", "T4 26"), q("o_capex_q1fy27", "o_cfo_q1fy27", "T1 27")];
        if (Qd.some(x => !isFinite(x.c) || !isFinite(x.o))) throw new Error("faits Oracle incomplets");
        Q.splice(0, Q.length, ...Qd);                                    // données du graphique trimestriel d'origine
        REFS[0] = { label: "30 oct.", p: deskV("o_eq_ref_oct30") };       // cours de référence du curseur d'origine
        REFS[1] = { label: "2 nov.", p: deskV("o_eq_ref_nov2") };
        const events = ev.events || [];
        this.setState({ desk: { tape, events, lead: null }, refP: REFS[0].p });
        if (events[0]) deskJ("/api/veille/event/" + events[0].id).then(lead => this.setState(s => ({ desk: { ...s.desk, lead } }))).catch(() => {});
        this.deskRoute();
      })
      .catch(e => this.setState({ desk: { error: String(e), tape: [], events: [], lead: null } }));
    window.addEventListener("hashchange", () => this.deskRoute());
    // hauteur du mécanisme intégré (cadre /#/embed/mech/:id), transmise par le cadre lui-même
    window.addEventListener("message", e => {
      if (e.origin !== location.origin || !e.data || e.data.type !== "desk-mech-height") return;
      if (e.data.id === this.state.evId) this.setState({ evMechH: e.data.h + "px" });
      if (e.data.id === this.state.evId + ":inv") this.setState({ invMechH: e.data.h + "px" });
    });
  }
  deskRoute() {
    const h = location.hash.replace(/^#/, ""); let m;
    if ((m = h.match(/^\/e\/(ev_[a-z0-9]+)/))) {
      this.setState({ view: "event", evId: m[1], ev: null, inv: null, invErr: "", evNote: "", evNoteSaved: "", evSaved: false, messages: [], sel: null });
      this.deskLoadEvent(m[1]); window.scrollTo(0, 0);
    } else if (h.startsWith("/r")) {
      this.setState({ view: "research", res: null, messages: [], sel: null }); this.deskLoadResearch(); window.scrollTo(0, 0);
    } else if ((m = h.match(/^\/dossier\/(\w+)/))) {
      if (this.state.view !== "case" || this.state.caseId !== m[1]) this.openCase(m[1]);
      document.title = (CASES[m[1]] ? CASES[m[1]].short + " — " : "") + "Desk";
    } else { if (this.state.view !== "home") { this.setState({ view: "home", messages: [] }); window.scrollTo(0, 0); } document.title = "Desk"; }
  }
  deskLoadEvent(id) {
    deskJ("/api/veille/event/" + id).then(ev => { if (this.state.evId === id) { this.setState({ ev }); document.title = ev.title + " — Desk"; } }).catch(e => this.setState({ ev: { error: String(e) } }));
    deskJ("/api/veille/saved").then(r => { const s = r.find(x => x.event_id === id); if (s && this.state.evId === id) this.setState({ evSaved: true, evNote: s.note || "" }); }).catch(() => {});
    deskPost("/api/veille/event/" + id + "/view", {}).catch(() => {});
    this.deskLoadInv(id);
  }
  deskLoadInv(id) {  // l'enquête déjà menée est relue telle quelle ; une enquête en cours est suivie toutes les 3 s
    clearTimeout(this._invT);
    deskJ("/api/veille/event/" + id + "/enquete").then(inv => {
      if (this.state.evId !== id) return;
      this.setState({ inv });
      if (inv && inv.status === "running") this._invT = setTimeout(() => this.deskLoadInv(id), 3000);
    }).catch(() => {});
  }
  deskDeepen() {  // « Approfondir » : l'enquête complète, à la demande d'Ali
    const id = this.state.evId;
    this.setState({ invErr: "", inv: { status: "running", steps: [] } });
    fetch("/api/veille/event/" + id + "/enquete", { method: "POST" }).then(r => r.json().then(d => ({ ok: r.ok, d })))
      .then(({ ok, d }) => { if (!ok) this.setState({ inv: null, invErr: d.detail || "L'enquête n'a pas pu partir." }); else setTimeout(() => this.deskLoadInv(id), 1500); })
      .catch(() => this.setState({ inv: null, invErr: "L'enquête n'a pas pu partir : serveur injoignable." }));
  }
  deskLoadResearch() {
    Promise.all([deskJ("/api/veille/saved"), deskJ("/api/veille/memory")]).then(([saved, memory]) => this.setState({ res: { saved, memory } })).catch(e => this.setState({ res: { error: String(e), saved: [], memory: { questions: [], viewed: [] } } }));
    document.title = "Mes recherches — Desk";
  }
  deskNote(v) {  // « Ce que je retiens » : la note de l'événement est enregistrée dans « Mes recherches »
    const id = this.state.evId;
    this.setState({ evNote: v, evNoteSaved: "…" });
    clearTimeout(this._nt);
    this._nt = setTimeout(() => deskPost("/api/veille/saved", { event_id: id, note: v, state: {} })
      .then(() => this.setState({ evNoteSaved: "Enregistré dans tes recherches", evSaved: true })).catch(() => this.setState({ evNoteSaved: "Non enregistré : réessaie" })), 600);
  }
  deskSave() {
    const id = this.state.evId, on = this.state.evSaved;
    (on ? deskPost("/api/veille/saved/" + id, null) : deskPost("/api/veille/saved", { event_id: id, note: this.state.evNote || "", state: {} }))
      .then(() => this.setState({ evSaved: !on, evNoteSaved: on ? "" : "Enregistré dans tes recherches" }));
  }
  deskChapter(i) { location.href = i === 2 ? "/#/s/oracle/coupon" : "/#/s/oracle?c=" + DESK_CH[i]; }
  deskBub(k) {
    const f = id => deskU(deskV(id), "Md$", 2);
    if (k === "gap") return "Capex de l'exercice 2026 : " + f("o_capex_fy26") + ". La partie orange visible, c'est le trou que l'exploitation ne couvre pas.";
    if (k === "cfo") return "Flux d'exploitation : " + f("o_cfo_fy26") + ", soit " + deskU(deskV("c_o_cfo_cover_fy26"), "%", 0) + " du capex seulement.";
    if (k === "act") return deskU(deskV("o_eq_gross"), "Md$", 0) + " d'actions vendues à " + deskU(deskV("o_eq_price"), "$", 0) + ", sous le cours : c'est la décote.";
    if (k === "obl") return deskU(deskV("c_o_bonds_total"), "Md$", 0) + " d'obligations en cinq tranches, de 2029 à 2046.";
    return BUB.none;
  }
  async deskAsk(q, convo) {  // le professeur du Desk, dans la fenêtre du design
    const s = this.state, onEvent = s.view === "event" && s.evId;
    try {
      const d = await deskPost("/api/professor/ask", { question: q, context: { snapshot: "F3", event_id: onEvent ? s.evId : undefined, mode: "copilot", register: "auto",
        page: { route: location.hash || "#/", title: document.title }, objets_ouverts: { conversation: convo } } });
      return d.turn && d.turn.answer ? deskPlain(d.turn.answer) : (d.error || "La réponse n'a pas pu être générée. Renvoie ta question.");
    } catch (e) { return "La réponse n'a pas pu être générée. Renvoie ta question."; }
  }
  deskWire() {
    const DK = this.state.desk || { events: [] };
    const oracle = { theme: "Dossier", date: CASES.oracle.theme, title: CASES.oracle.title, dek: CASES.oracle.parts.join(" · "), spark: false,
      go: () => this.openCase("oracle"), status: "5 parties", statusFg: "#A89A8E" };
    const lead = DK.events[0] && DK.events[0].id;
    return [oracle, ...DK.events.filter(e => e.id !== lead).slice(0, 9).map(e => ({ theme: e.category + (e.zone ? ", " + e.zone : ""), date: deskWhen(e.source_published_at),
      title: e.title, dek: e.dek, spark: false, go: () => { location.hash = "#/e/" + e.id; }, status: e.publisher || "", statusFg: "#A89A8E" }))];
  }
  deskVals() {
    const s = this.state, DK = s.desk || { tape: [], events: [] }, L = DK.lead, Le = DK.events[0];
    const figs = L ? L.figures.filter(f => !f.calc) : [];
    const worst = Q.reduce((a, q) => (q.o - q.c < a.o - a.c ? q : a), Q[0]);
    return {
      tape: (DK.tape.length ? [...DK.tape, ...DK.tape] : []).map(x => ({ k: x.k, v: deskU(x.value, x.unit, deskDec(x.raw)), c: x.value < 0 ? "#C2361D" : "#D9561C" })),
      showLearning: false, showBack: s.view !== "home",
      leadChip: Le ? "À la une" : "Dossier en cours", leadTheme: Le ? Le.category + (Le.zone ? ", " + Le.zone : "") : CASES.oracle.theme,
      leadDate: Le ? deskWhen(Le.source_published_at) : CASES.oracle.date, leadTitle: Le ? Le.title : CASES.oracle.title,
      leadDek: Le ? Le.dek : "", openLead: () => { if (Le) location.hash = "#/e/" + Le.id; else this.openCase("oracle"); },
      resumeLabel: Le ? "Ouvrir l'analyse ↗" : "Ouvrir le dossier ↗",
      leadIsOracle: !Le, leadNotOracle: !!Le,
      leadFigs: figs.slice(0, 3).map(f => ({ label: f.label, value: deskFig(f), title: "« " + f.quote + " »", color: f.value < 0 ? "#C2361D" : "#D9561C" })),
      leadParts: L ? L.card.points.map((p, i) => deskRow(i, p.text, p.title, () => { location.hash = "#/e/" + L.id; }, false)) : this.renderPartsOracle(),
      // textes des dessins SVG d'origine : passés en liste pour être rendus en texte nu (pas de <span> dans un SVG)
      gapText: ["Trou : " + deskU(-deskV("c_o_fcf_fy26"), "Md$", 2)], worstText: ["Pire trimestre : " + deskFr(worst.o - worst.c, 2)],
      cfoBubble: [deskFr(deskV("o_cfo_fy26"), 2)], capexBubble: ["Capex " + deskU(deskV("o_capex_fy26"), "Md$", 2) + " dépensés"],
      capexQText: [deskU(deskV("o_capex_q1fy27"), "Md$", 2) + " en 3 mois"],
    };
  }
  renderPartsOracle() { return CASES.oracle.parts.map((label, i) => deskRow(i, label, "à lire", () => (i >= 2 ? this.deskChapter(i) : this.openCase("oracle", i)), false)); }
  deskCaseVals() {
    const s = this.state, k = (id, d, u) => DESK_F[id] ? deskU(deskV(id), u || DESK_F[id].unit, d) : "";
    const T = id => deskNature(DESK_F[id]);
    const K = {
      capex: k("o_capex_fy26", 2), capexT: T("o_capex_fy26"), cfo: k("o_cfo_fy26", 2), cfoT: T("o_cfo_fy26"),
      capexQ: k("o_capex_q1fy27", 2), capexQT: T("o_capex_q1fy27"), fcf: k("c_o_fcf_fy26", 2), fcfT: T("c_o_fcf_fy26"),
      cfoN: deskFr(deskV("o_cfo_fy26"), 2), capexN: deskFr(deskV("o_capex_fy26"), 2), gapRound: deskU(Math.round(-deskV("c_o_fcf_fy26")), "Md$", 0),
      cover: k("c_o_cfo_cover_fy26", 0), total: deskU(deskV("c_o_bonds_total") + deskV("o_eq_gross"), "Md$", 0),
      totalT: "Calculé par le Desk : obligations " + k("c_o_bonds_total", 0) + " + actions " + k("o_eq_gross", 0),
      bonds: k("c_o_bonds_total", 0), bondsT: T("c_o_bonds_total"), equity: k("o_eq_gross", 0), equityT: T("o_eq_gross"),
      price: k("o_eq_price", 0), priceT: T("o_eq_price"), price2: k("o_eq_price", 2), priceN: deskFr(deskV("o_eq_price"), 0),
      r1: k("o_eq_ref_oct30", 2), r1T: T("o_eq_ref_oct30"), r1N: deskFr(deskV("o_eq_ref_oct30"), 2),
      r2: k("o_eq_ref_nov2", 2), r2T: T("o_eq_ref_nov2"),
      d1: k("c_o_disc_oct30", 1), d1T: T("c_o_disc_oct30"), d2: k("c_o_disc_nov2", 1),
      d2T: T("c_o_disc_nov2") + (DESK_F.o_eq_ref_nov2 && DESK_F.o_eq_ref_nov2.verification === "manual" ? ". Entrée saisie à la main, non vérifiée" : ""),
      r2Warn: DESK_F.o_eq_ref_nov2 && DESK_F.o_eq_ref_nov2.verification === "manual" ? "cours saisi à la main, non vérifié" : "",
    };
    const out = { K, isEvent: s.view === "event", isResearch: s.view === "research", hasParts: s.view === "case", showNotes: s.view === "case" || (s.view === "event" && !!s.ev && !s.ev.error) };
    if (s.view === "event") Object.assign(out, this.deskEventVals(), this.deskInvVals());
    if (s.view === "research") Object.assign(out, this.deskResearchVals());
    return out;
  }
  deskEventVals() {
    const e = this.state.ev;
    if (!e || e.error) return { caseTheme: "Événement", caseDate: "", caseTitle: e && e.error ? "Événement introuvable" : "Chargement…", caseDek: "",
      evBlocks: [], evFigs: [], evCalcs: [], evTop: [], evActions: [], evGestures: [], evLinks: [], evHasFigs: false, evHasCalcs: false, evHasCaveat: false, evHasLinks: false,
      evLabel: "", evMark: "", evH2: "", evLede: "", evCaveat: "", isEvent: !!e && !e.error };
    const src = (e.sources || []).find(x => x.role === "primaire") || (e.sources || [])[0] || {};
    const verified = e.figures.filter(f => !f.calc), calcs = e.figures.filter(f => f.calc);
    const pill = (label, go, on) => ({ label, go, ...(on ? DESK_PILL_ON : DESK_PILL) });
    const [p0, ...rest] = e.card.points;
    return {
      caseTheme: e.category + (e.zone ? ", " + e.zone : ""), caseDate: (src.publisher || "") + ", " + deskWhen(e.source_published_at),
      caseTitle: e.card.headline, caseDek: e.card.dek,
      evLabel: e.statut === "rapporté" ? "Information rapportée par " + [...new Set((e.sources || []).filter(x => x.role === "presse").map(x => x.publisher))].slice(0, 3).join(", ") + ", non confirmée officiellement"
        : "Analyse du Desk, chiffres vérifiés à la source", evMark: this.state.evSaved ? "sauvegardé" : "",
      evFigsTitle: verified.some(f => f.nature === "rapporte") ? "Les chiffres et leur source" : "Les chiffres, cités dans la source",
      evH2: p0 ? p0.title : "", evLede: p0 ? p0.text : "",
      evBlocks: rest.map(p => ({ title: p.title, text: p.text })),
      evFigs: verified.map(f => ({ label: f.label, value: deskFig(f), title: "« " + f.quote + " »", nature: f.nature === "rapporte" ? "rapporté par " + f.source_publisher : "" })),
      evCalcs: calcs.map(f => ({ label: f.label, formula: String(f.calc.formula).replace(/\./g, ","), value: deskFig(f) })),
      evTop: verified.slice(0, 3).map(f => ({ label: deskShort(f.label), value: deskFig(f), title: f.label + " : « " + f.quote + " »", color: f.value < 0 ? "#C2361D" : "#D9561C" })),
      evHasFigs: verified.length > 0, evHasCalcs: calcs.length > 0,
      evActions: (e.card.questions || []).slice(0, 3).map(q => pill(q, () => this.ask(q), false)),
      evGestures: [pill(this.state.evSaved ? "Sauvegardé" : "Sauvegarder", () => this.deskSave(), !!this.state.evSaved),
        pill("Lire la source", () => { location.href = "/#/e/" + e.id + "/source"; }, false),
        ],
      evHasMech: !!e.mechanism, evMechSrc: e.mechanism ? "/?embed=1#/embed/mech/" + e.id : "", evMechH: this.state.evMechH || "320px",
      evHasCaveat: !!e.card.caveat, evCaveat: e.card.caveat || "",
      evLinks: (e.links || []).map(l => { const o = ((this.state.desk || {}).events || []).find(x => x.id === l.event_id) || {};
        return { theme: o.category || "Lien avec le fil", date: o.source_published_at ? deskWhen(o.source_published_at) : "dans le fil", title: l.title, dek: l.why, spark: false, go: () => { location.hash = "#/e/" + l.event_id; }, status: o.publisher || "", statusFg: "#A89A8E" }; }),
      evHasLinks: (e.links || []).length > 0,
    };
  }
  deskInvVals() {
    const s = this.state, e = s.ev, inv = s.inv;
    const empty = { invShow: false, invQs: [], invSteps: [], invSources: [], invTop: [], invActions: [], invHasSteps: false, invHasSources: false, invHasTop: false,
      invHasMech: false, invMechSrc: "", invMechH: "320px", invHasMissing: false, invMissing: "", invLabel: "", invMark: "", invH2: "", invLede: "", invStepsTitle: "" };
    if (!e || e.error) return empty;
    const pill = (label, go, on) => ({ label, go, ...(on ? DESK_PILL_ON : DESK_PILL) });
    const keyQs = ((e.card.raisonnement || {}).questions_cles || []);
    const NAT = { fait: "fait vérifié", calcul: "calcul du Desk", hypothese: "hypothèse", rapporte: "rapporté", non_verifie: "non vérifié" };
    const day = iso => iso ? new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" }) : "";
    const steps = (inv && inv.steps || []).map((x, i) => ({ text: x.label, nature: x.error ? "sans résultat" : "" }));
    if (inv && inv.status === "done" && inv.result) {
      const r = inv.result, P = r.preuves || {};
      const proofTitle = ids => (ids || []).map(id => { const p = P[id] || {}; return p.formula ? "Calcul du Desk : " + p.formula : (p.source || "") + (p.available_at ? ", disponible le " + day(p.available_at) : ""); }).filter(Boolean).join(" · ");
      const [first, ...more] = String(r.conclusion || "").split(/\n\s*\n/);
      const TIER = { officiel: "source officielle", reference: "presse de référence" };
      const srcs = {}; Object.values(P).forEach(p => { if (p.source && !p.formula) { const k = p.source + (p.label && p.kind === "extrait" ? " : " + p.label : ""); srcs[k] = srcs[k] || [p.available_at, TIER[p.niveau] || ""]; } });
      return { ...empty, invShow: true,
        invLabel: "Enquête du Desk, avec ce qui était disponible le " + day(inv.as_of), invMark: (inv.trigger === "ali" ? "demandée" : "lancée par le Desk") + ", " + deskWhen(inv.ended_at),
        invH2: "Ce que l'enquête établit", invLede: deskPlain(first),
        invQs: r.questions.map((q, i) => ({ title: q.question.replace(/\s*\(question posée par Ali\)/, ""), items: [
            { text: q.reponse, nature: q.statut === "répondue" ? "réponse" : q.statut === "partielle" ? "réponse partielle" : "sans réponse", title: q.pourquoi },
            ...r.constats.filter(c => c.question === i).map(c => ({ text: c.texte, nature: (c.nature === "rapporte" && c.attribution ? "rapporté par " + c.attribution : NAT[c.nature] || c.nature) + (c.alerte ? " (" + c.alerte + ")" : ""), title: proofTitle(c.preuves) }))] }))
          .concat(more.length ? [{ title: "En résumé", items: more.map(t => ({ text: deskPlain(t), nature: "", title: "" })) }] : []),
        invHasSources: Object.keys(srcs).length > 0, invSources: Object.entries(srcs).map(([k, [at, tier]]) => ({ text: k, nature: [tier, at ? "disponible le " + day(at) : ""].filter(Boolean).join(", ") })),
        invHasTop: (r.figures || []).length > 0,
        invTop: (r.figures || []).slice(0, 3).map(f => ({ label: deskShort(f.label), value: deskFig(f), title: f.label + " : " + (f.calc ? "calcul du Desk, " + f.calc.formula : f.quote || ""), color: f.value < 0 ? "#C2361D" : "#D9561C" })),
        invHasMech: !!r.mechanism, invMechSrc: r.mechanism ? "/?embed=1#/embed/mech/" + e.id + "/inv" : "", invMechH: s.invMechH || "320px",
        invHasMissing: (r.manque_decisif || []).length > 0, invMissing: (r.manque_decisif || []).join(" ; ") + ".",
        invActions: [pill("Relancer l'enquête", () => this.deskDeepen(), false)] };
    }
    const running = inv && inv.status === "running";
    const failed = inv && (inv.status === "error" || inv.status === "budget");
    return { ...empty, invShow: true,
      invLabel: "Les bonnes questions", invMark: running ? "enquête en cours" : "",
      invH2: keyQs[0] ? keyQs[0].question : "Ce qu'il faudrait établir", invLede: keyQs[0] ? keyQs[0].pourquoi : "La lecture de premier niveau n'a pas encore formulé de question clé pour cet événement ; l'enquête la posera.",
      invQs: keyQs.slice(1).map(q => ({ title: q.question, items: [{ text: q.pourquoi, nature: "à chercher : " + (q.ou_chercher || []).join(", "), title: "" }] })),
      invHasSteps: running || failed || !!s.invErr, invStepsTitle: running ? "L'enquête avance" : "L'enquête n'a pas abouti",
      invSteps: s.invErr ? [{ text: s.invErr, nature: "" }] : failed ? [...steps, { text: inv.error || "", nature: "" }] : (steps.length ? steps : [{ text: "Le Desk relit ce qu'il sait déjà…", nature: "" }]),
      invActions: running ? [] : [pill(failed ? "Relancer l'enquête" : "Approfondir : mener l'enquête", () => this.deskDeepen(), false)] };
  }
  deskResearchVals() {
    const r = this.state.res || { saved: [], memory: { questions: [], viewed: [] } };
    return {
      caseTheme: "Mémoire", caseDate: "", caseTitle: "Mes recherches",
      caseDek: r.saved.length ? "Les événements que tu as sauvegardés, tes notes, et ce que tu as demandé au professeur." : "Rien de sauvegardé pour l'instant. Sur un événement : « Sauvegarder », ou écris dans « Ce que je retiens ».",
      resCount: r.saved.length + " sauvegardée" + (r.saved.length > 1 ? "s" : ""),
      resSaved: r.saved.map(x => ({ theme: x.category || "", date: "sauvegardé " + deskWhen(x.at), title: x.title || "", dek: x.note || "", spark: false,
        go: () => { location.hash = "#/e/" + x.event_id; }, status: "", statusFg: "#A89A8E" })),
      resQuestions: (r.memory.questions || []).slice(0, 12).map((q, i) => deskRow(i, q.question, deskWhen(q.at), () => { if (q.event_id) location.hash = "#/e/" + q.event_id; }, false)),
      resViewed: (r.memory.viewed || []).slice(0, 12).map((v, i) => deskRow(i, v.title, deskWhen(v.at), () => { location.hash = "#/e/" + v.event_id; }, false)),
    };
  }
