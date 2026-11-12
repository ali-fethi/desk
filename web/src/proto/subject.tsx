// Contenu de l'analyse « SVB : la perte que les ratios ne voyaient pas », partagé par les deux prototypes.
// Aucun chiffre en dur : tout passe par {{f:…}} / N / les faits de la couche de preuves.
import type { ReactNode } from 'react'
import { useDesk } from '../store'
import { useEffect, useState } from 'react'
import { send } from '../api'
import { Estimate, fr, N, RateLab, Rich, Tex, useFacts, type LabState } from './kit'

/** Résultat d'un calcul exécuté côté serveur (Python), avec sa nature affichée. */
function ImpliedShock() {
  const f = useFacts(['c_htm_unrealized_loss', 'k_htm_fv', 'k_htm_duration'])
  const [r, setR] = useState<any>(null)
  useEffect(() => {
    if (!f.c_htm_unrealized_loss || !f.k_htm_fv || !f.k_htm_duration) return
    send('POST', '/api/calc', { name: 'implied_parallel_shock', args: { unrealized_loss: f.c_htm_unrealized_loss.value, market_value: f.k_htm_fv.value, duration: f.k_htm_duration.value } }).then(setR)
  }, [f.c_htm_unrealized_loss, f.k_htm_fv, f.k_htm_duration])
  if (!r) return <span className="p-muted">…</span>
  return <span className="p-n p-nat-simulation" title={`${r.kind} — exécuté par ${r.engine}`}>{fr(r.implied_shock_bp, 0)} points de base<span className="p-mark" style={{ cursor: 'help' }} /></span>
}

export interface Section { id: string; title: string; kind: 'kpis' | 'estimate' | 'lab' | 'text' | 'deep' | 'docs'; minSnap?: string; body: (p: { onLab?: (s: LabState) => void }) => ReactNode; teaser?: string }

export const SUBJECT = {
  id: 'svb',
  kicker: 'Énigme',
  title: 'Des ratios solides, une perte que le bilan ne montrait pas',
  question: 'Comment une banque au CET1 confortable, investie en titres d\'État, peut-elle porter une perte latente que ni son résultat ni ses ratios ne montrent ?',
  headline: 'k_cet1_ratio',
  headlineLabel: 'ratio CET1 de SVB fin 2022, bien au-dessus des minimums. Et pourtant, une perte latente se cachait dans son bilan.',
}

function DocLink({ src, b, children }: { src: string; b: string; children: ReactNode }) {
  const { openDoc, go } = useDesk()
  const base = location.hash.startsWith('#/b') ? '/b' : '/a'
  return <a href="#" onClick={e => { e.preventDefault(); openDoc(src, b); go(`${base}/work?doc=${src}&b=${b}`) }}>{children}</a>
}

export const SECTIONS: Section[] = [
  {
    id: 'kpis', title: 'L\'essentiel', kind: 'kpis', teaser: 'Quatre chiffres du rapport annuel 2022',
    body: () => (
      <div className="p-kpis">
        <div className="p-kpi"><div className="v"><N id="c_htm_unrealized_loss" unit="" d={0} big /><small>M$</small></div><div className="l">perte latente sur les titres HTM, invisible au bilan</div></div>
        <div className="p-kpi"><div className="v"><N id="k_cet1_ratio" unit="" big /><small>%</small></div><div className="l">ratio CET1 du groupe, au-dessus des minimums</div></div>
        <div className="p-kpi"><div className="v"><N id="k_htm_duration" unit="" big /><small>ans</small></div><div className="l">duration du portefeuille HTM</div></div>
        <div className="p-kpi"><div className="v"><N id="k_uninsured_us" unit="" big /><small>Md$</small></div><div className="l">dépôts non assurés estimés, bureaux US</div></div>
      </div>
    ),
  },
  {
    id: 'estimate', title: 'Avant de lire : à ton avis ?', kind: 'estimate', teaser: 'Estime, puis compare',
    body: () => <Estimate q="Quelle part des capitaux propres la perte latente des seuls titres HTM représente-t-elle ?" id="c_htm_loss_to_equity" />,
  },
  {
    id: 'lab', title: 'Fais bouger les taux', kind: 'lab', teaser: 'Un curseur, la perte latente réagit',
    body: ({ onLab }) => <RateLab onState={onLab} guessId="c_htm_loss_to_equity" />,
  },
  {
    id: 'mechanism', title: 'Le mécanisme en une minute', kind: 'text',
    body: () => <div className="p-prose"><Rich text={
`SVB a placé l'afflux de dépôts de 2020-2021 dans des titres à taux fixe et à long terme, surtout des Treasuries et des titres d'agences. Leur risque de crédit est faible, leur risque de taux est élevé : avec une duration de {{f:k_htm_duration}} ans, chaque point de hausse des taux enlève au portefeuille, en pourcentage de sa valeur, à peu près autant que sa duration.

Le FOMC a relevé sa fourchette cible de près de zéro à {{s:DFEDTARU:last}} % en moins d'un an. Le portefeuille HTM, inscrit au coût amorti brut de {{f:x_htm_amortized_cost}} M$, ne valait plus que {{f:k_htm_fv}} M$ en juste valeur fin 2022.

La perte existe économiquement, mais la comptabilité ne la montre pas : c'est tout le sujet des deux sections suivantes.`} /></div>,
  },
  {
    id: 'proof', title: 'La démonstration complète', kind: 'deep', teaser: 'De la formule du prix à l\'approximation de Taylor',
    body: () => (
      <div className="p-prose">
        <p>Le prix d'un titre à flux fixes est la valeur actuelle de ses flux, au rendement <Tex src="y" /> :</p>
        <Tex block src="P(y) = \sum_{t=1}^{T} \frac{CF_t}{(1+y)^t}" />
        <p>En dérivant par rapport au rendement, on obtient la sensibilité du prix :</p>
        <Tex block src="\frac{dP}{dy} = -\sum_{t=1}^{T} \frac{t\,CF_t}{(1+y)^{t+1}} = -\frac{D_{\text{Mac}}}{1+y}\,P = -D_{\text{mod}}\,P" />
        <p>où <Tex src="D_{\text{Mac}} = \sum_t t\,\frac{CF_t (1+y)^{-t}}{P}" /> est la maturité moyenne pondérée par les valeurs actuelles. Un développement de Taylor au second ordre donne :</p>
        <Tex block src="\frac{\Delta P}{P} \approx -D_{\text{mod}}\,\Delta y + \tfrac{1}{2}\,C\,(\Delta y)^2, \qquad C = \frac{1}{P}\frac{d^2P}{dy^2}" />
        <p>Pour un zéro-coupon de maturité <Tex src="T" />, <Tex src="D_{\text{mod}} = T/(1+y)" /> et <Tex src="C = T(T+1)/(1+y)^2" />. C'est l'équivalent que le curseur utilise, faute de convexité publiée par SVB.</p>
        <p>Deux limites comptent ici. Un portefeuille de MBS a une convexité négative : quand les taux montent, les remboursements anticipés ralentissent et la duration s'allonge, si bien que l'approximation sous-estime la perte. Et la duration publiée (<N id="k_htm_duration" />) est mesurée fin 2022, après la hausse : elle est plus longue que la duration à l'achat.</p>
        <p>Lecture inverse : la perte relative observée vérifie au premier ordre <Tex src="L/\text{coût} \approx D \cdot \Delta y" />, d'où <Tex src="\Delta y \approx \dfrac{L}{\text{coût} \times D}" />. Avec <N id="c_htm_unrealized_loss" />, <N id="x_htm_amortized_cost" /> et <N id="k_htm_duration" />, le calcul exécuté par le Desk donne un choc implicite d'environ <ImpliedShock />.</p>
      </div>
    ),
  },
  {
    id: 'invisible', title: 'Pourquoi les ratios ne la voient pas', kind: 'text',
    body: () => (
      <div className="p-prose">
        <Rich text={`En US GAAP, un titre HTM (held to maturity) est comptabilisé au coût amorti : ses pertes latentes n'apparaissent ni en résultat ni en capitaux propres, seulement en annexe. Un titre AFS est à la juste valeur, mais ses pertes passent par l'AOCI, hors résultat. Sur les AFS, la perte latente est de {{f:c_afs_unrealized_loss}} M$.

Côté régulateur, les banques de Catégorie III et IV pouvaient exclure l'AOCI de leur CET1. Le 10-K le décrit en creux : les organisations de Catégorie II n'ont pas cette option. SVB, en Catégorie IV, affiche ainsi un CET1 de {{f:k_cet1_ratio}} %, après des ajustements réglementaires de {{f:k_cet1_adjustments}} M$.`} />
        <div className="p-quote">« … including no opt out of excluding AOCI in calculating regulatory capital ratios… »</div>
        <p className="p-small" style={{ fontFamily: 'var(--sans)' }}><DocLink src="10k-2022" b="b00244">Lire ce passage dans le 10-K, surligné</DocLink></p>
      </div>
    ),
  },
  {
    id: 'liabilities', title: 'Le passif : qui peut partir, et à quel prix ?', kind: 'text',
    body: () => (
      <div className="p-prose">
        <Rich text={`Une perte latente ne coûte rien tant qu'on n'est pas forcé de vendre. La vraie question est donc la stabilité des dépôts. SVB estime ses dépôts non assurés à {{f:k_uninsured_us}} Md$ dans ses bureaux américains, pour des dépôts totaux de {{f:k_deposits}} M$. Sa clientèle est concentrée sur des entreprises financées par le capital-risque.

Dans ses simulations, SVB suppose que les dépôts rémunérés suivent environ {{f:k_deposit_beta_assumption}} % des hausses de taux. C'est une hypothèse du management, pas une observation.`} />
        <p className="p-small" style={{ fontFamily: 'var(--sans)' }}><DocLink src="10k-2022" b="b01702">Lire le passage sur les dépôts non assurés</DocLink></p>
      </div>
    ),
  },
  {
    id: 'after', title: 'Ce qui se passe ensuite', kind: 'text', minSnap: 'A2',
    body: () => (
      <div className="p-prose"><Rich text={`Le 8 mars 2023, SVB annonce avoir vendu environ {{f:e_afs_sold}} Md$ de titres AFS. La vente cristallise une perte après impôt d'environ {{f:e_afs_loss}} Md$, et la banque cherche à lever {{f:e_raise_total}} Md$.

La perte latente devient une perte réalisée : c'est exactement le scénario de vente forcée décrit plus haut.`} /></div>
    ),
  },
  {
    id: 'after-b', title: 'La fermeture et la réponse des autorités', kind: 'text', minSnap: 'B',
    body: () => (
      <div className="p-prose"><Rich text={`La banque est fermée le 10 mars 2023. Selon la FDIC, elle comptait {{f:f_bank_deposits}} Md$ de dépôts fin 2022. Le 12 mars, la Fed crée un programme qui prête contre des titres valorisés au pair, soutenu par {{f:b_esf_backstop}} Md$ du Trésor. Il neutralise précisément l'écart entre coût amorti et juste valeur que montre le curseur ci-dessus.`} /></div>
    ),
  },
  {
    id: 'docs', title: 'Lire les documents', kind: 'docs', teaser: 'Les passages sources, surlignés',
    body: () => (
      <ul className="p-prose" style={{ paddingLeft: 18 }}>
        <li><DocLink src="10k-2022" b="b01314">10-K 2022 : durations des portefeuilles</DocLink></li>
        <li><DocLink src="10k-2022" b="b02041">10-K 2022 : bilan, titres HTM au coût amorti et juste valeur</DocLink></li>
        <li><DocLink src="10k-2022" b="b00669">10-K 2022 : ratios de capital</DocLink></li>
        <li><DocLink src="10k-2022" b="b01702">10-K 2022 : dépôts non assurés</DocLink></li>
      </ul>
    ),
  },
]

export function useSections() {
  const { snap } = useDesk()
  const ord = { A: 0, A2: 1, B: 2 } as Record<string, number>
  return SECTIONS.filter(s => !s.minSnap || (snap && ord[snap.id] >= ord[s.minSnap]))
}
