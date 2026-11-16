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
