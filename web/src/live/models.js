// Modèles financiers du Desk, partagés par l'article de Claude Design (inclus tel quel dans sa page) et par les mécanismes React.
// Règle : une simulation séduisante qui enseigne une mauvaise méthode est pire qu'une analyse statique. Chaque fonction dit ce qu'elle
// mesure ; les simplifications sont nommées là où elles s'affichent.

// Valeur d'entreprise par actualisation : N années de flux disponibles (EBITDA × conversion en trésorerie), puis une valeur de sortie
// (EBITDA de l'année N × multiple de sortie). La marge déplace l'EBITDA progressivement vers marge finale ÷ marge actuelle.
export function dcf({ e0, g, n, r, exit, conv, mFactor = 1 }) {
  const path = [e0]
  let pvFlows = 0
  for (let t = 1; t <= n; t++) {
    const e = e0 * Math.pow(1 + g, t) * (1 + (mFactor - 1) * t / n)
    path.push(e)
    pvFlows += conv * e / Math.pow(1 + r, t)
  }
  const pvExit = path[n] * exit / Math.pow(1 + r, n)
  return { ev: pvFlows + pvExit, path, pvFlows, pvExit }
}

// Lecture inverse : la croissance annuelle de l'EBITDA qui égalise la valeur actualisée et la valeur d'entreprise observée, sous les
// hypothèses données (durée, taux, multiple de sortie, conversion). Ce n'est pas « la croissance exigée par le marché » : le marché ne
// fixe pas ces hypothèses, il fixe seulement le prix.
export function impliedGrowth({ ev0, e0, n, r, exit, conv, mFactor = 1 }) {
  let lo = -0.9, hi = 3
  for (let i = 0; i < 100; i++) {
    const mid = (lo + hi) / 2
    if (dcf({ e0, g: mid, n, r, exit, conv, mFactor }).ev > ev0) hi = mid; else lo = mid
  }
  return (lo + hi) / 2
}

// La formule d'origine du design, conservée pour comparaison : elle ignore les flux versés pendant les N années (toute la valeur vient
// de la sortie), ce qui surestime la croissance nécessaire.
export function growthWithoutFlows({ mult, n, r, exit }) {
  return Math.pow(mult / exit * Math.pow(1 + r, n), 1 / n) - 1
}

// Croissance du chiffre d'affaires compatible avec une croissance g de l'EBITDA quand la marge d'EBITDA passe de m0 à mN.
export function revenueGrowth({ g, n, m0, mN }) {
  return Math.pow(Math.pow(1 + g, n) * m0 / mN, 1 / n) - 1
}

// Scénarios : chacun modifie UNE fois chaque risque. La croissance et la marge portent l'exécution (les flux) ; la prime de risque
// ajoutée au taux porte l'incertitude ; le multiple de sortie, commun à tous, porte l'après-période. Baisser à la fois la croissance et
// un multiple « courant » compterait deux fois le même risque, car le multiple observé contient déjà la croissance attendue.
export function scenarioValue(base, s) {
  const d = dcf({ e0: base.e0, g: base.g + s.dg, n: base.n, r: base.r + s.prime, exit: base.exit, conv: base.conv, mFactor: s.m / base.m0 })
  return { ev: d.ev, equity: d.ev - base.netDebt }
}

export function weighted(values, weights) {
  const w = weights.reduce((a, b) => a + b, 0) || 1
  return values.reduce((a, v, i) => a + v * weights[i], 0) / w
}

// =====================================================================================================================
// Pistes de raisonnement : une question concrète, le réglage qu'elle applique, et une explication CALCULÉE en trois phrases
// (ce que ça démontre, ce que ça implique, la limite). Les textes ne contiennent que des chiffres calculés par ces fonctions.
// =====================================================================================================================
const N = (v, d = 1) => (v < 0 ? '−' : '') + Math.abs(v).toFixed(d).replace('.', ',').replace(/\B(?=(\d{3})+(?!\d))/g, ' ')
const P = (v, d = 1) => N(v * 100, d) + ' %'
const MD = v => N(v, Math.abs(v) >= 100 ? 0 : 1) + ' Md$'

// Lecture inverse du multiple. base : { e0, ev0, mult, n, r, exit, conv, m0 } (taux et conversion en fractions)
export function inverseState(base, s) {
  const M = { e0: base.e0, ev0: base.ev0, n: s.n, r: s.r, exit: s.exit, conv: s.conv }
  const g = impliedGrowth(M), d = dcf({ ...M, g })
  return { ...s, g, d, gNo: growthWithoutFlows({ mult: base.mult, n: s.n, r: s.r, exit: s.exit }), gRev: revenueGrowth({ g, n: s.n, m0: base.m0, mN: s.mN }) }
}
export function inversePistes(base, def) {
  const out = [{ q: `Et si le multiple de sortie passait de ${N(def.exit, 0)}× à 20× ?`, set: { exit: 20 } }]
  if (def.conv > 0.55) out.push({ q: `Et si seulement la moitié de l'EBITDA devenait de la trésorerie, au lieu de ${P(def.conv, 0)} ?`, set: { conv: 0.5 } })
  out.push({ q: `Et si le coût du capital passait de ${P(def.r, 0)} à ${P(def.r + 0.02, 0)} ?`, set: { r: def.r + 0.02 } })
  out.push({ q: `Et si la forte croissance ne durait que 3 ans au lieu de ${def.n} ?`, set: { n: 3 } })
  return out
}
export function inverseExplain(base, def, cur) {
  const a = inverseState(base, def), b = inverseState(base, cur), dg = (b.g - a.g) * 100
  const what = Object.keys(cur).filter(k => cur[k] !== def[k])
  const lim = what.includes('exit') ? "Le multiple de sortie pèse plus que tout le reste : c'est une hypothèse sur le marché dans plusieurs années, pas une donnée."
    : what.includes('conv') ? "La conversion en trésorerie dépend des investissements à venir, que les comptes passés ne disent pas."
    : what.includes('r') ? "Le taux d'actualisation n'est pas observé : il traduit le risque perçu, et un point change beaucoup la lecture."
    : "Le calcul suppose une croissance régulière, alors que les cycles de l'industrie ne le sont pas."
  return {
    demontre: `Avec ce réglage, la croissance de l'EBITDA compatible avec le prix passe de ${P(a.g)} à ${P(b.g)} par an (${dg >= 0 ? '+' : '−'}${N(Math.abs(dg))} pt).`,
    implique: Math.abs(dg) < 0.5 ? "Ce paramètre change peu la lecture : le prix ne repose pas sur lui." :
      dg < 0 ? `Le prix devient plus facile à justifier : une partie de la valeur vient de ${what.includes('exit') ? 'la valeur de sortie, donc de ce que le marché paiera plus tard' : 'cette hypothèse plus favorable'}, pas de la croissance.`
      : `Le prix devient plus exigeant : il faudrait une croissance plus forte pour le justifier, ce qui réduit la marge de sécurité.`,
    limite: lim, g: b.g
  }
}

// Résultats : variation du résultat décomposée en effet volume et effet marge ; marge supposée réglable
export function resultatsState(f) {
  const m = f.re / f.ca, m0 = f.re0 / f.ca0
  return { m, m0, vol: (f.ca - f.ca0) * m0, mar: (m - m0) * f.ca, dre: f.re - f.re0 }
}
export function resultatsPistes(f, label) {
  const s = resultatsState(f)
  return [{ q: `Et si la marge (${label}) était restée celle de l'an dernier, ${P(s.m0)} ?`, set: { mh: s.m0 } },
          { q: `Et si les ventes n'avaient pas progressé, avec la marge d'aujourd'hui ?`, set: { caZero: true } },
          { q: `Et si la marge reculait de 2 points au prochain trimestre, à ventes égales ?`, set: { mh: s.m - 0.02 } }]
}
export function resultatsExplain(f, cur, label) {
  const s = resultatsState(f), part = s.dre ? s.mar / s.dre : 0
  if (cur.caZero) {
    const re = f.ca0 * s.m
    return { demontre: `Sans croissance des ventes, le résultat aurait été de ${MD(re)} au lieu de ${MD(f.re)} : l'effet volume vaut ${MD(f.re - re)}.`,
             implique: `La croissance du chiffre d'affaires (${P(f.ca / f.ca0 - 1)}) explique ${P(1 - part, 0)} de la hausse du résultat ; le reste vient de la marge.`,
             limite: "La décomposition est comptable : elle dit d'où vient la hausse, pas si elle se répétera." }
  }
  const re = f.ca * cur.mh
  return { demontre: `À ${P(cur.mh)} de marge (${label}), le résultat serait de ${MD(re)}, soit ${MD(re - f.re)} par rapport au résultat publié.`,
           implique: Math.abs(cur.mh - s.m0) < 1e-6 ? `L'amélioration de la marge (${N((s.m - s.m0) * 100)} pt) apporte donc ${P(part, 0)} de la hausse du résultat : c'est elle, plus que les ventes, qui porte le trimestre.`
             : `Chaque point de marge vaut ${MD(f.ca * 0.01)} de résultat sur un trimestre de ${MD(f.ca)} : la marge est la variable qui fait bouger le résultat.`,
           limite: "Une marge trimestrielle varie avec le mix et des éléments ponctuels ; un trimestre ne fait pas une tendance." }
}

// Modèle économique : mix d'activités et marges par activité ; effet mix et effet taux sur la marge totale
// seg : [{ nom, ca, ca0, m, m0 }] (marges facultatives)
export function mixState(seg, useMix0 = false, useM0 = false) {
  const T = seg.reduce((a, x) => a + x.ca, 0), T0 = seg.reduce((a, x) => a + x.ca0, 0)
  const withM = seg.every(x => x.m != null && x.m0 != null)
  const share = x => (useMix0 ? x.ca0 / T0 : x.ca / T), mar = x => (useM0 ? x.m0 : x.m)
  return { T, T0, withM, marge: withM ? seg.reduce((a, x) => a + share(x) * mar(x), 0) : null,
           marge0: withM ? seg.reduce((a, x) => a + x.ca0 / T0 * x.m0, 0) : null,
           parts: seg.map(x => ({ nom: x.nom, part: x.ca / T, part0: x.ca0 / T0, croissance: x.ca / x.ca0 - 1, m: x.m, m0: x.m0 })) }
}
export function mixPistes(seg) {
  const s = mixState(seg), out = [{ q: "Quelle activité porte la croissance ?", set: { vue: 'croissance' } }]
  if (s.withM) {
    out.push({ q: "Et si le mix des activités était resté celui de l'an dernier ?", set: { vue: 'mix0' } })
    out.push({ q: "Et si chaque activité avait gardé sa marge de l'an dernier ?", set: { vue: 'm0' } })
  }
  return out
}
export function mixExplain(seg, cur) {
  const s = mixState(seg)
  const lead = [...s.parts].sort((a, b) => (b.part * b.croissance) - (a.part * a.croissance))[0]
  if (cur.vue === 'croissance' || !s.withM) {
    const contrib = seg.map(x => ({ nom: x.nom, c: (x.ca - x.ca0) / s.T0 }))
    const top = contrib.sort((a, b) => b.c - a.c)[0]
    return { demontre: `${top.nom} apporte ${N(top.c * 100)} points des ${N((s.T / s.T0 - 1) * 100)} % de croissance du chiffre d'affaires ; son poids passe de ${P(s.parts.find(p => p.nom === top.nom).part0, 0)} à ${P(s.parts.find(p => p.nom === top.nom).part, 0)}.`,
             implique: "Le modèle économique se déplace vers cette activité : la croissance future dépend de sa dynamique, et la marge du groupe de la sienne.",
             limite: "Le découpage est celui que publie la société ; il ne dit pas tout de la rentabilité réelle de chaque activité." }
  }
  if (cur.vue === 'mix0') {
    const m = mixState(seg, true, false).marge
    return { demontre: `Avec le mix de l'an dernier et les marges d'aujourd'hui, la marge serait de ${P(m)} au lieu de ${P(s.marge)} : l'effet mix vaut ${N((s.marge - m) * 100)} pt.`,
             implique: s.marge < m ? `Le déplacement vers ${lead.nom} dilue la marge : la croissance vient d'une activité moins rentable.` : "Le déplacement du mix améliore la marge : la croissance vient d'activités plus rentables.",
             limite: "L'effet mix suppose que chaque activité garde sa marge en changeant de poids, ce qui n'est vrai qu'en première approximation." }
  }
  const m = mixState(seg, false, true).marge
  return { demontre: `Si chaque activité avait gardé sa marge de l'an dernier, la marge serait de ${P(m)} au lieu de ${P(s.marge)} : l'effet taux vaut ${N((s.marge - m) * 100)} pt.`,
           implique: s.marge < m ? "Les marges se dégradent à l'intérieur des activités : prix, coûts des composants ou concurrence, pas seulement le mix." : "Les marges progressent à l'intérieur des activités : pouvoir de prix ou baisse des coûts.",
           limite: "La cause de la variation (prix, coûts, éléments ponctuels) n'est pas dans ces chiffres : il faut la chercher dans le commentaire de la société." }
}

// Comparables : valeur implicite si la société se payait le multiple d'un pair
export function compPistes(rows) {
  const self = rows[0]
  return rows.slice(1).map(x => ({ q: `Et si ${self.nom} se payait le multiple de ${x.nom} (${N(x.ve_ebitda)}×) ?`, set: { pair: x.nom } }))
}
// croissance d'un pair face à la société : « comparable » sous deux points d'écart (les deux s'affichent souvent à l'identique)
function gTxt(x, self) {
  if (x.croissance == null || self.croissance == null) return ''
  const d = x.croissance - self.croissance
  return Math.abs(d) < 0.02 ? ', à croissance comparable' : d > 0 ? `, avec une croissance plus forte (${P(x.croissance, 0)} contre ${P(self.croissance, 0)}), qui peut en expliquer une partie`
    : ` malgré une croissance moins forte (${P(x.croissance, 0)} contre ${P(self.croissance, 0)})`
}
export function compExplain(rows, cur, self0) {
  const self = rows[0], x = rows.find(r => r.nom === cur.pair)
  if (!x || !self0) return null
  const ev = x.ve_ebitda * self0.ebitda, eq = ev - self0.netDebt
  return { demontre: `Au multiple de ${x.nom}, ${self.nom} vaudrait ${MD(eq)} en capitalisation, contre ${MD(self0.cap)} aujourd'hui (${eq > self0.cap ? '+' : '−'}${MD(Math.abs(eq - self0.cap))}).`,
           implique: x.ve_ebitda > self.ve_ebitda ? `Le marché paie ${x.nom} plus cher par dollar d'EBITDA${gTxt(x, self)} : l'écart ne révèle donc pas une prime propre à ${self.nom}.`
             : `${self.nom} se paie plus cher que ${x.nom} : avant d'y voir une prime (dirigeant, position), il faut que la croissance et la marge l'expliquent.`,
           limite: "Un multiple d'un pair n'est pas une valeur : il mélange ses propres perspectives, son risque et l'humeur du marché à une date." }
}

// Scénarios : pistes sur les probabilités et les hypothèses
export function scenPistes(sc) {
  const i = sc.findIndex(x => x.dg < 0 || x.dm < 0), j = sc.findIndex(x => x.prime > 0)
  const out = []
  if (i >= 0) out.push({ q: `Et si « ${sc[i].nom} » était deux fois plus probable ?`, set: { idx: i, w: Math.min(100, sc[i].w * 2) } })
  if (j >= 0) out.push({ q: `Et si l'incertitude n'ajoutait que 0,5 point au taux ?`, set: { idx: j, prime: 0.5 } })
  if (i >= 0) out.push({ q: `Et si « ${sc[i].nom} » coûtait aussi 3 points de marge ?`, set: { idx: i, dm: sc[i].dm - 3 } })
  return out
}
export function scenExplain(before, after, nomChange) {
  const d = after.wv - before.wv
  return { demontre: `La valeur pondérée passe de ${MD(before.wv)} à ${MD(after.wv)} (${d >= 0 ? '+' : '−'}${MD(Math.abs(d))}).`,
           implique: `L'écart avec la continuité devient ${MD(after.cont - after.wv)} : ce chiffre suit tes probabilités et tes hypothèses sur « ${nomChange} », il ne mesure rien par lui-même.`,
           limite: "Les probabilités ne sont pas observables : la pondération sert à voir quelles hypothèses comptent, pas à produire une valeur juste." }
}

// Introduction en Bourse : ce que le prix implique (capitalisation, multiple du revenu publié)
// f : { lo, hi, shares (nombre), rev (montant annuel, même devise, facultatif) }
export function ipoPistes(f) {
  const out = [{ q: `Et si le prix était fixé au haut de la fourchette (${N(f.hi, 0)}) ?`, set: { px: f.hi } },
               { q: `Et si l'action ouvrait 30 % au-dessus du milieu de la fourchette ?`, set: { px: (f.lo + f.hi) / 2 * 1.3 } }]
  if (f.rev) out.push({ q: `Et si le prix était fixé au bas de la fourchette (${N(f.lo, 0)}) ?`, set: { px: f.lo } })
  return out
}
export function ipoExplain(f, cur) {
  const mid = (f.lo + f.hi) / 2, cap = f.shares * cur.px / 1e9, cap0 = f.shares * mid / 1e9
  const mult = f.rev ? (f.shares * cur.px) / f.rev : null
  return { demontre: `À ${N(cur.px, 2)} par action, la capitalisation serait de ${MD(cap)}, contre ${MD(cap0)} au milieu de la fourchette (${cap >= cap0 ? '+' : '−'}${MD(Math.abs(cap - cap0))})${mult ? ` ; soit ${N(mult, 1)} fois le revenu publié` : ''}.`,
           implique: cur.px > f.hi ? "Un premier cours au-dessus du prix d'introduction est un gain pour les acheteurs, et une valeur laissée sur la table par la société et les vendeurs."
             : "Le prix d'introduction répartit la valeur entre vendeurs et nouveaux actionnaires : chaque dollar par action déplace le multiple payé.",
           limite: "Un multiple de capitalisation sur un revenu, pas de valeur d'entreprise : trésorerie levée et dette ne sont pas retranchées, et le revenu publié peut être annualisé." }
}
