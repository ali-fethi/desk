// Chapitre pilote : Oracle, « Le coupon n'est pas le rendement ».
// Un fil principal ; graphiques pleine largeur quand ils servent ; une seule zone sticky, là où texte et visuel évoluent ensemble.
// Observé = conditions d'émission du FWP. Simulé = prix théoriques recalculés sur l'échéancier contractuel (bond.ts, parité testée avec le serveur).
import { useEffect, useMemo, useState } from 'react'
import { get } from '../api'
import { askDesk, Tex } from '../proto/kit'
import { useDesk } from '../store'
import { analytics, bond, flows, scenario, TRANCHES, yieldFromPrice } from './bond'
import { axisStyle, calcFact, Fresh, fr, N, useEChart, useFacts } from './lib'

const IDS = TRANCHES.flatMap(t => ['coupon', 'price', 'tsy', 'spread', 'ytm', 'principal'].map(k => `o_b${t.y}_${k}`))
const v = (f: Record<string, any>, y: string, k: string) => f[`o_b${y}_${k}`]?.value as number | undefined

/** Texte des blocs du FWP (Treasury de référence, échéances, clauses) : lu dans le document, pas recopié à la main. */
function useFwp() {
  const { prefs } = useDesk()
  const [b, setB] = useState<Record<string, string>>({})
  useEffect(() => { get<any>('/api/doc/orcl-fwp:primary', { as_of: prefs.snapshot, limit: '140' }).then(d => setB(Object.fromEntries(d.blocks.map((x: any) => [x.block_id, x.text])))).catch(() => setB({})) }, [prefs.snapshot])
  return b
}
const after = (s?: string) => (s || '').split('|').slice(1).join('|').trim()
const MOIS: Record<string, string> = { January: 'janv.', February: 'févr.', March: 'mars', April: 'avr.', May: 'mai', June: 'juin', July: 'juil.', August: 'août', September: 'sept.', October: 'oct.', November: 'nov.', December: 'déc.' }
/** « 4.875% due October 15, 2029 » → « 4,875 %, échéance 15 oct. 2029 » (texte du FWP, simplement mis en forme). */
const tsyFr = (s: string) => s.replace(/(\d+)\.(\d+)%/, '$1,$2 %').replace(/ due ([A-Z][a-z]+) (\d+), (\d{4})/, (_m, mo, d, y) => `, échéance ${d} ${MOIS[mo] || mo} ${y}`)
const SrcLink = ({ block, children }: { block: string; children: React.ReactNode }) => <a className="d3-link" href={`#/d/orcl-fwp:primary?b=${block}`}>{children}</a>

function Lead({ children }: { children: React.ReactNode }) { return <p className="lead">{children}</p> }
function Implication({ children }: { children: React.ReactNode }) { return <div className="implication"><b>Ce que ça implique</b>{children}</div> }
function Trap({ children }: { children: React.ReactNode }) { return <div className="trap"><b>Intuition trompeuse</b>{children}</div> }
function Deeper({ label, children }: { label: string; children: React.ReactNode }) { return <details className="deeper"><summary>{label}</summary><div>{children}</div></details> }

export default function Pilot() {
  const { recordPage } = useDesk()
  const f = useFacts(IDS)
  const fwp = useFwp()
  useEffect(() => { document.title = 'Le coupon n\'est pas le rendement — Desk'; recordPage('Pilote : coupon et rendement') }, [])
  const ok = TRANCHES.every(t => v(f, t.y, 'ytm') != null)
  return (
    <main className="pilot">
      <header className="pilot-head">
        <div className="kicker">Oracle · obligations du 2 novembre 2026</div>
        <h1 className="hed">Le coupon n'est pas le rendement</h1>
        <p className="dek">Oracle a emprunté <N id="c_o_bonds_total" d={1} /> en cinq tranches, de 2029 à 2046, l'autre moitié de sa levée de 20 milliards. Ce que l'emprunt coûte vraiment, de quoi ce coût est fait, et ce qui fait bouger le prix de ces obligations.</p>
        <Fresh snaps={['O2', 'F3']} />
        <Challenge f={f} />
      </header>

      {/* 1 */}
      <section className="q">
        <h2>Combien Oracle paie-t-il vraiment pour emprunter ?</h2>
        <Lead>Le coût de la dette se lit dans le rendement à l'émission, pas dans le coupon : de <N id="o_b2029_ytm" d={3} /> sur la tranche 2029 à <N id="o_b2046_ytm" d={3} /> sur la 2046.</Lead>
        <ul>
          <li>Le coupon est le taux contractuel versé chaque semestre sur le nominal ; il ne change jamais.</li>
          <li>Le rendement est le taux qui égalise le prix payé à l'émission et l'ensemble des flux futurs : c'est le coût effectif pour Oracle, et la rémunération de l'investisseur qui garde l'obligation jusqu'à l'échéance.</li>
          <li>Plus l'échéance est lointaine, plus le rendement est élevé : <YieldGap f={f} /> de plus sur la 2046 que sur la 2029.</li>
        </ul>
      </section>
      <figure className="full">
        <figcaption><span className="fig-title">Les cinq tranches, telles qu'émises</span><span className="tag-obs">Observé · FWP du 2 novembre 2026</span></figcaption>
        <table className="data">
          <thead><tr><th>Échéance</th><th className="r">Montant</th><th className="r">Coupon</th><th className="r">Prix d'émission</th><th className="r">Rendement à l'émission</th><th>Treasury de référence</th><th className="r">Son rendement</th><th className="r">Spread</th></tr></thead>
          <tbody>{TRANCHES.map(t => (
            <tr key={t.y}>
              <td><SrcLink block={t.block}>{t.y}</SrcLink></td><td className="r"><N id={`o_b${t.y}_principal`} /></td><td className="r"><N id={`o_b${t.y}_coupon`} d={3} /></td>
              <td className="r"><N id={`o_b${t.y}_price`} unit="" d={3} /></td><td className="r"><b><N id={`o_b${t.y}_ytm`} d={3} /></b></td>
              <td className="fig-sub">{after(fwp[t.tsyBlock]) ? <SrcLink block={t.tsyBlock}>{tsyFr(after(fwp[t.tsyBlock]))}</SrcLink> : '…'}</td>
              <td className="r"><N id={`o_b${t.y}_tsy`} d={3} /></td><td className="r"><N id={`o_b${t.y}_spread`} /></td>
            </tr>))}</tbody>
        </table>
      </figure>

      {/* 2 */}
      <section className="q">
        <h2>Pourquoi le rendement n'est-il pas égal au coupon ?</h2>
        <Lead>Parce que les obligations ont été vendues un peu sous le pair. L'investisseur paie moins de 100, touche les coupons, puis récupère 100 à l'échéance : ce gain s'ajoute au coupon.</Lead>
        <ul>
          <li>La tranche 2046 : coupon de <N id="o_b2046_coupon" d={3} />, prix de <N id="o_b2046_price" unit="" d={3} /> % du nominal, rendement de <N id="o_b2046_ytm" d={3} />.
            <ul><li>L'écart est minuscule, <GapBp f={f} y="2046" /> : le coupon a été fixé sur un pas rond, et le prix ajuste le rendement exact.</li></ul></li>
          <li>Sur le marché secondaire, l'écart peut devenir grand. Si le prix tombe à 95, le coupon reste le même mais le rendement monte nettement.</li>
        </ul>
        <Trap>« Une obligation à 8,65 % rapporte 8,65 %. » Seulement si on l'achète exactement au pair. Le coupon est un flux fixe ; le rendement dépend du prix payé.</Trap>
        {ok && <PriceYield f={f} />}
        <Deeper label="La démonstration et l'échéancier contractuel">
          <p>Le prix est la somme des flux actualisés au rendement <Tex src="y" />, avec deux paiements par an et des fractions de période comptées en 30/360 :</p>
          <Tex block src="P = \sum_{k} \frac{CF_k}{\left(1 + \tfrac{y}{2}\right)^{t_k}}, \qquad t_k = \frac{\text{jours}_{30/360}(\text{règlement}, d_k)}{180}" />
          <p>Le rendement est la valeur de <Tex src="y" /> qui rend <Tex src="P" /> égal au prix payé. Il n'y a pas de formule fermée : on le trouve par résolution numérique. Appliqué au prix d'émission, ce calcul retrouve les rendements publiés dans le FWP à moins de 0,01 point de base près, pour les cinq tranches.</p>
          {ok && <Schedule f={f} />}
        </Deeper>
      </section>

      {/* 3 */}
      <section className="q">
        <h2>De quoi ce rendement est-il fait ?</h2>
        <Lead>De deux blocs : le rendement d'un Treasury de maturité proche, fixé au moment du pricing, plus un spread exigé pour prêter à Oracle plutôt qu'à l'État américain.</Lead>
        <ul>
          <li>Pour chaque tranche, le FWP nomme le Treasury de référence et le spread ; leur somme donne exactement le rendement à l'émission.</li>
          <li>Le Treasury pèse la plus grande part : <Share f={f} y="2029" /> du rendement sur la 2029, <Share f={f} y="2046" /> sur la 2046.</li>
          <li>Le spread s'élargit avec l'échéance, de <N id="o_b2029_spread" /> à <N id="o_b2046_spread" />.</li>
        </ul>
      </section>
      {ok && <Decomposition f={f} />}
      <section className="q">
        <Implication>
          <ul>
            <li>Deux tranches peuvent coûter plus cher pour des raisons opposées : une hausse des taux sans risque, ou une méfiance accrue envers l'émetteur.</li>
            <li>Comparer les spreads, et non les coupons, permet de comparer Oracle à un autre émetteur au même moment.</li>
          </ul>
        </Implication>
      </section>

      {/* 4 */}
      <section className="q">
        <h2>Le spread, est-ce le prix du risque de défaut ?</h2>
        <Lead>En partie seulement. Le spread rémunère tout ce qui distingue cette obligation d'un Treasury.</Lead>
        <ul>
          <li><b>Le risque de crédit attendu</b> : la probabilité de défaut et la perte en cas de défaut. Les notations attendues indiquées dans le FWP sont <SrcLink block="b00031">{after(fwp.b00031) || '…'}</SrcLink>.</li>
          <li><b>Une prime de risque</b> : les investisseurs demandent plus que la perte attendue pour porter un risque qu'ils ne peuvent pas diversifier.</li>
          <li><b>La liquidité</b> : une obligation d'entreprise se revend moins facilement qu'un Treasury.</li>
          <li><b>Les clauses du contrat</b> : Oracle peut rembourser par anticipation.
            <ul>
              <li>Avant la date dite de « par call », au plus élevé du pair et de la valeur actualisée au Treasury plus <MakeWhole text={fwp.b00026} /> pour la 2029, <MakeWhole text={fwp.b00110} /> pour la 2046 ;</li>
              <li>ensuite, au pair : un mois avant l'échéance pour la 2029, six mois avant pour la 2046. <SrcLink block="b00110">Lire la clause</SrcLink></li>
            </ul>
          </li>
          <li><b>Les conditions de l'émission</b> : sa taille, la demande au moment du placement, et la prime souvent consentie aux nouvelles émissions.</li>
        </ul>
        <Trap>« Un spread de 335 pb, c'est 3,35 % de probabilité de défaut par an. » Non : le spread mélange défaut attendu, prime de risque, liquidité et clauses, et le document ne permet pas de séparer ces parts.</Trap>
      </section>

      {/* 5 — la seule zone sticky : texte et visuel évoluent ensemble */}
      {ok && <Mechanism f={f} />}

      {/* 6 */}
      {ok && <Sensitivity f={f} />}

      {/* 7 */}
      <section className="q">
        <h2>Ce que ces chiffres ne disent pas</h2>
        <ul>
          <li>Les conditions du FWP sont <b>historiques</b> : elles décrivent l'émission du 2 novembre 2026, pas le prix actuel des obligations.</li>
          <li>Tout prix recalculé après manipulation est <b>théorique</b> : il applique une identité financière à l'échéancier contractuel. Ce n'est pas une cotation ni une prévision.</li>
          <li>Le Desk n'a pas les prix du marché secondaire (TRACE) : il ne peut pas dire où ces obligations se traitent aujourd'hui.</li>
          <li>Le rendement est calculé jusqu'à l'échéance ; les options de remboursement anticipé sont ignorées dans le calcul. Leur effet est faible au prix d'émission, mais pas forcément si les taux baissent beaucoup.</li>
        </ul>
        <div className="pilot-end">
          <button className="d3-btn solid" onClick={() => askDesk("Propose-moi un exercice de transfert sur ce chapitre : une autre tranche d'Oracle, ou un autre émetteur. Pose la question, laisse-moi répondre, ne donne pas la solution tout de suite.", 'Fais-le avec moi')}>S'exercer avec le professeur (facultatif)</button>
          <a className="d3-link" href="#/w/oracle?c=bonds">Ouvrir dans le workspace</a>
        </div>
      </section>
    </main>
  )
}

// ---------- briques ----------
function YieldGap({ f }: { f: any }) {
  const a = v(f, '2029', 'ytm'), b = v(f, '2046', 'ytm')
  if (a == null || b == null) return null
  return <N fact={calcFact('ygap', 'Écart de rendement entre les tranches 2046 et 2029', (b - a) * 100, 'pb', 'rendement 2046 − rendement 2029', [`2046 : ${fr(b, 3)} %`, `2029 : ${fr(a, 3)} %`])} d={0} />
}
function GapBp({ f, y }: { f: any; y: string }) {
  const c = v(f, y, 'coupon'), r = v(f, y, 'ytm')
  if (c == null || r == null) return null
  return <N fact={calcFact(`gap${y}`, `Écart entre rendement et coupon, tranche ${y}`, (r - c) * 100, 'pb', 'rendement à l\'émission − coupon', [`rendement ${fr(r, 3)} %`, `coupon ${fr(c, 3)} %`])} d={1} />
}
function Share({ f, y }: { f: any; y: string }) {
  const t = v(f, y, 'tsy'), r = v(f, y, 'ytm')
  if (t == null || r == null) return null
  return <N fact={calcFact(`sh${y}`, `Part du Treasury de référence dans le rendement, tranche ${y}`, (t / r) * 100, '%', 'Treasury de référence / rendement à l\'émission', [`Treasury ${fr(t, 3)} %`, `rendement ${fr(r, 3)} %`])} d={0} />
}
function MakeWhole({ text }: { text?: string }) {
  const m = (text || '').match(/plus (\d+) basis points/)
  return m ? <>{m[1]} pb</> : <>…</>
}

function Challenge({ f }: { f: any }) {
  const [open, setOpen] = useState(false)
  const [g, setG] = useState(-2)
  const [shown, setShown] = useState(false)
  const c = v(f, '2046', 'coupon'), y0 = v(f, '2046', 'ytm')
  if (c == null || y0 == null) return null
  const s = scenario(bond('2046', c), y0, 0, 50)
  if (!open) return <button className="challenge-btn" onClick={() => setOpen(true)}>Un défi avant de lire ? (facultatif)</button>
  return (
    <div className="challenge">
      <div className="fig-title">Défi facultatif</div>
      <p>Si le spread de la tranche 2046 s'élargit de 50 points de base, tout le reste inchangé, de combien baisse son prix ?</p>
      {!shown ? (
        <div className="row">
          <span className="readout" style={{ fontSize: 30 }}>{fr(g, 1)}<small>%</small></span>
          <input className="cob" type="range" min={-12} max={0} step={0.1} value={g} onChange={e => setG(+e.target.value)} aria-label="Ton estimation de la variation de prix" />
          <button className="d3-btn solid" onClick={() => setShown(true)}>Voir le calcul</button>
          <button className="d3-link" onClick={() => setOpen(false)}>Plus tard</button>
        </div>
      ) : (
        <div className="d3-fade">
          <p><span className="readout" style={{ fontSize: 30 }}><N fact={calcFact('ch46', 'Variation du prix théorique de la 2046 pour +50 pb de spread', s.dp, '%', 'prix(rendement + 0,50 pt) / prix(rendement) − 1, échéancier contractuel', ['FWP, tranche 2046'])} d={2} unit="" /><small>%</small></span> <span className="fig-sub">prix théorique, ton estimation : {fr(g, 1)} %</span></p>
          <p className="fig-sub">La règle « duration × variation de taux » aurait donné {fr(s.approxD, 2)} % : la convexité amortit un peu la baisse. Le mécanisme est détaillé plus bas.</p>
        </div>
      )}
    </div>
  )
}

function PriceYield({ f }: { f: any }) {
  const c = v(f, '2046', 'coupon')!, p0 = v(f, '2046', 'price')!
  const [px, setPx] = useState(p0)
  const b = bond('2046', c)
  const y = yieldFromPrice(b, px)
  return (
    <figure className="inline-fig">
      <figcaption><span className="fig-title">Tranche 2046 : fais varier le prix</span><span className="tag-sim">Simulé · rendement recalculé</span></figcaption>
      <input className="cob" type="range" min={90} max={105} step={0.005} value={px} onChange={e => setPx(+e.target.value)} aria-label="Prix de la tranche 2046 en % du nominal" />
      <div className="readouts">
        <div><span className="fig-sub">prix</span><span className="readout">{fr(px, 3)}<small>% du nominal</small></span></div>
        <div><span className="fig-sub">coupon</span><span className="readout" style={{ color: 'var(--ink-2)' }}>{fr(c, 3)}<small>% fixe</small></span></div>
        <div><span className="fig-sub">rendement</span><span className="readout" style={{ color: 'var(--cobalt)' }}>{fr(y, 3)}<small>%</small></span></div>
        <div><span className="fig-sub">écart</span><span className="readout">{(y - c) * 100 > 0 ? '+' : ''}{fr((y - c) * 100, 1)}<small>pb</small></span></div>
      </div>
      <div className="fig-sub">Au prix d'émission ({fr(p0, 3)}), le calcul retrouve le rendement publié de <N id="o_b2046_ytm" d={3} />. <button className="d3-link" onClick={() => setPx(p0)}>Revenir au prix d'émission</button></div>
    </figure>
  )
}

function Schedule({ f }: { f: any }) {
  const [y, setY] = useState('2037')
  const b = bond(y, v(f, y, 'coupon')!)
  const fl = flows(b)
  const d = (s: string) => new Date(s + 'T12:00:00').toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' })
  return (
    <div style={{ marginTop: 12 }}>
      <div className="seg" role="group" aria-label="Tranche">{TRANCHES.map(t => <button key={t.y} className={t.y === y ? 'on' : ''} onClick={() => setY(t.y)}>{t.y}</button>)}</div>
      <p className="fig-sub" style={{ marginTop: 8 }}>{fl.length} paiements pour 100 de nominal. {y === '2037' ? 'La tranche 2037 paie en février et en août : son premier coupon, au 4 février 2027, ne couvre que trois mois.' : 'Premier coupon au 4 mai 2027, puis tous les six mois.'} <SrcLink block={TRANCHES.find(t => t.y === y)!.block}>Échéance et dates dans le FWP</SrcLink></p>
      <table className="data" style={{ maxWidth: 420 }}>
        <thead><tr><th>Date</th><th className="r">Flux</th></tr></thead>
        <tbody>{[...fl.slice(0, 3), ...(fl.length > 5 ? [['…', NaN] as [string, number]] : []), ...fl.slice(-2)].map(([dt, cf], i) => <tr key={i}><td>{dt === '…' ? '…' : d(dt)}</td><td className="r">{Number.isNaN(cf) ? '' : fr(cf, 4)}</td></tr>)}</tbody>
      </table>
    </div>
  )
}

function Decomposition({ f }: { f: any }) {
  const ref = useEChart(c => ({
    grid: { left: 54, right: 90, top: 10, bottom: 26 },
    xAxis: { type: 'value', max: 9.5, ...axisStyle(c), axisLabel: { ...axisStyle(c).axisLabel, formatter: (x: number) => fr(x, 0) + ' %' } },
    yAxis: { type: 'category', inverse: true, data: TRANCHES.map(t => t.y), ...axisStyle(c), splitLine: { show: false } },
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (x: number) => fr(x, 3) + ' %' },
    series: [
      { name: 'Treasury de référence', type: 'bar', stack: 'y', barWidth: 22, itemStyle: { color: c('--series-2') }, data: TRANCHES.map(t => v(f, t.y, 'tsy')),
        label: { show: true, position: 'insideLeft', color: '#fff', fontSize: 12, formatter: (p: any) => 'Treasury ' + fr(p.value, 3) + ' %' } },
      { name: 'Spread', type: 'bar', stack: 'y', itemStyle: { color: c('--ink') }, data: TRANCHES.map(t => v(f, t.y, 'spread')! / 100),
        label: { show: true, position: 'right', color: c('--ink'), fontSize: 12, formatter: (p: any) => '+ ' + fr(p.value * 100, 0) + ' pb = ' + fr(v(f, TRANCHES[p.dataIndex].y, 'ytm')!, 3) + ' %' } },
    ],
  }), [JSON.stringify(TRANCHES.map(t => v(f, t.y, 'ytm')))])
  return (
    <figure className="full">
      <figcaption><span className="fig-title">Rendement à l'émission = Treasury de référence + spread</span><span className="tag-obs">Observé · FWP</span></figcaption>
      <div ref={ref} style={{ height: 230 }} role="img" aria-label="Décomposition du rendement de chaque tranche" />
    </figure>
  )
}

const SHAPES = [
  { k: 'par', label: 'Parallèle', m: { '2029': 1, '2046': 1 }, note: 'les deux Treasuries bougent d\'autant' },
  { k: 'steep', label: 'Le long bouge plus', m: { '2029': 0.5, '2046': 1 }, note: 'le Treasury court bouge deux fois moins que le long' },
  { k: 'flat', label: 'Le court bouge plus', m: { '2029': 1, '2046': 0.5 }, note: 'le Treasury long bouge deux fois moins que le court' },
] as const

function Mechanism({ f }: { f: any }) {
  const [dT, setDT] = useState(0)
  const [dS, setDS] = useState(0)
  const [shape, setShape] = useState<typeof SHAPES[number]['k']>('par')
  const sh = SHAPES.find(s => s.k === shape)!
  const res = useMemo(() => (['2029', '2046'] as const).map(y => {
    const b = bond(y, v(f, y, 'coupon')!), y0 = v(f, y, 'ytm')!
    const t = dT * sh.m[y]
    return { tranche: y, t, ...scenario(b, y0, t, dS), y0, a: analytics(b, y0) }
  }), [dT, dS, shape, f])
  useEffect(() => { (window as any).__deskScene = { chapitre: 'pilote coupon/rendement', delta_treasury_pb: dT, forme: sh.label, delta_spread_pb: dS } }, [dT, dS, shape])
  const steps = [
    { h: 'Un même choc ne pèse pas pareil sur les deux tranches', p: 'Monte le Treasury de 100 pb, en parallèle. La tranche 2046 perd plusieurs fois plus que la 2029 : ses flux sont plus lointains, donc plus sensibles au taux d\'actualisation. C\'est la duration.', set: () => { setShape('par'); setDT(100); setDS(0) } },
    { h: 'À l\'envers, on gagne plus qu\'on ne perd', p: 'Passe à −100 pb. Sur la 2046, la hausse du prix dépasse la baisse obtenue à +100 pb. La relation prix–rendement est courbée : c\'est la convexité, nettement plus forte sur une obligation longue.', set: () => { setShape('par'); setDT(-100); setDS(0) } },
    { h: 'Treasury ou spread : même effet par point, causes différentes', p: 'Remets le Treasury à zéro et élargis le spread de 100 pb. Pour une tranche donnée, le prix ne voit que le rendement total : 1 pb de spread pèse comme 1 pb de Treasury. La différence est ailleurs : le Treasury suit les anticipations de taux, le spread suit le crédit et l\'appétit des investisseurs.', set: () => { setShape('par'); setDT(0); setDS(100) } },
    { h: 'Les courbes ne bougent pas en bloc', p: 'Rien n\'oblige le Treasury 2029 et le Treasury 2046 à bouger d\'autant. Choisis « le long bouge plus » : l\'écart de performance entre les deux tranches change, même pour un choc affiché identique. Ces formes sont des hypothèses de travail, pas des prévisions.', set: () => { setShape('steep'); setDT(100); setDS(0) } },
  ]
  return (
    <section className="mech">
      <div className="mech-text">
        <h2>Que se passe-t-il si les taux sans risque montent, ou si le spread s'élargit ?</h2>
        <Lead>Le rendement se recompose, Treasury plus spread, et le prix de chaque tranche se recalcule sur son échéancier réel. Les leviers sont à droite.</Lead>
        {steps.map((s, i) => (
          <div key={i} className="step">
            <h3>{s.h}</h3>
            <p>{s.p}</p>
            <button className="d3-btn cobalt" onClick={s.set}>Montrer</button>
          </div>
        ))}
        <Deeper label="L'approximation par la duration et la convexité">
          <Tex block src="\frac{\Delta P}{P} \approx -D_{\text{mod}}\,\Delta y + \tfrac12\,C\,(\Delta y)^2" />
          <p>À droite, le prix est recalculé exactement ; la ligne « règle de la duration » montre ce que donne le premier terme seul. L'écart, positif dans les deux sens, est l'effet de la convexité.</p>
        </Deeper>
      </div>
      <div className="mech-viz">
        <div className="sticky">
          <div className="levers">
            <label><span className="fig-title">Treasury de référence</span><b className="lev">{dT > 0 ? '+' : ''}{dT} pb</b>
              <input className="cob" type="range" min={-150} max={150} step={5} value={dT} onChange={e => setDT(+e.target.value)} aria-label="Variation du Treasury de référence en points de base" /></label>
            <div className="seg" role="group" aria-label="Forme du mouvement de courbe">{SHAPES.map(s => <button key={s.k} className={s.k === shape ? 'on' : ''} onClick={() => setShape(s.k)}>{s.label}</button>)}</div>
            <div className="fig-sub" style={{ margin: '4px 0 10px' }}>Hypothèse de forme : {sh.note}.</div>
            <label><span className="fig-title">Spread d'Oracle</span><b className="lev">{dS > 0 ? '+' : ''}{dS} pb</b>
              <input className="cob" type="range" min={-100} max={200} step={5} value={dS} onChange={e => setDS(+e.target.value)} aria-label="Variation du spread en points de base" /></label>
            <button className="d3-link" onClick={() => { setDT(0); setDS(0); setShape('par') }}>Remettre aux conditions d'émission</button>
          </div>
          <div className="tag-sim" style={{ margin: '10px 0' }}>Simulé · prix théoriques, pas des cotations</div>
          <div className="duo">{res.map(r => (
            <div key={r.tranche} className="card">
              <div className="fig-title">Tranche {r.tranche}</div>
              <div className="fig-sub">rendement {fr(r.y0, 3)} % → <b>{fr(r.y, 3)} %</b></div>
              <div className={`readout ${r.dp < 0 ? 'loss' : ''}`}>{r.dp > 0 ? '+' : ''}{fr(r.dp, 2)}<small>{'\u202f'}% de prix</small></div>
              <div className="fig-sub">prix théorique : {fr(r.p, 3)} (émis à {fr(r.p0, 3)})</div>
              <div className="bars" aria-hidden>
                <Bar label="effet Treasury" val={r.effT} max={20} />
                <Bar label="effet spread" val={r.effS} max={20} />
              </div>
              <div className="fig-sub">règle de la duration : {fr(r.approxD, 2)} % · écart dû à la convexité : {fr(r.dp - r.approxD, 2)} pt</div>
            </div>
          ))}</div>
          <PriceYieldCurves f={f} res={res} />
          <a className="d3-link" href="#/w/oracle?c=bonds">Ouvrir dans le workspace</a>
        </div>
      </div>
    </section>
  )
}

function Bar({ label, val, max }: { label: string; val: number; max: number }) {
  const w = Math.min(Math.abs(val) / max, 1) * 50
  return (
    <div className="bar"><span>{label}</span>
      <div className="track"><i style={{ [val < 0 ? 'right' : 'left']: '50%', width: `${w}%`, background: val < 0 ? 'var(--loss)' : 'var(--gain)' } as any} /></div>
      <b>{val > 0 ? '+' : ''}{fr(val, 2)} %</b></div>
  )
}

function PriceYieldCurves({ f, res }: { f: any; res: any[] }) {
  const ref = useEChart(c => {
    const pts = (y: string) => { const b = bond(y, v(f, y, 'coupon')!), y0 = v(f, y, 'ytm')!; return Array.from({ length: 41 }, (_, i) => { const dy = -2 + i * 0.1; return [Math.round(dy * 100), scenario(b, y0, dy * 100, 0).p] }) }
    return {
      grid: { left: 44, right: 64, top: 12, bottom: 34 },
      xAxis: { type: 'value', min: -200, max: 200, name: 'variation du rendement (pb)', nameLocation: 'middle', nameGap: 22, nameTextStyle: { fontSize: 11, color: c('--muted') }, ...axisStyle(c), splitLine: { show: false } },
      yAxis: { type: 'value', scale: true, ...axisStyle(c) },
      series: res.map((r, i) => ({ type: 'line', showSymbol: false, data: pts(r.tranche), lineStyle: { color: i ? c('--ink') : c('--series-2'), width: 2 },
        endLabel: { show: true, formatter: r.tranche, color: i ? c('--ink') : c('--muted'), fontSize: 12 },
        markPoint: { symbol: 'circle', symbolSize: 10, itemStyle: { color: c('--cobalt') }, label: { show: false }, data: [{ coord: [Math.round((r.y - r.y0) * 100), r.p] }] } })),
    }
  }, [JSON.stringify(res.map(r => [r.tranche, r.y, r.p]))])
  return <figure style={{ margin: '12px 0 6px' }}><div className="fig-sub">Prix théorique selon le rendement : la courbure est la convexité</div><div ref={ref} style={{ height: 200 }} role="img" aria-label="Relation prix-rendement des tranches 2029 et 2046" /></figure>
}

function Sensitivity({ f }: { f: any }) {
  const rows = (['2029', '2046'] as const).map(y => {
    const a = analytics(bond(y, v(f, y, 'coupon')!), v(f, y, 'ytm')!)
    const amt = v(f, y, 'principal')!
    return { y, a, perTranche: a.dv01 / 100 * amt * 1000 }   // M$ par point de base sur le montant émis
  })
  const cf = (id: string, label: string, val: number, unit: string, formula: string) => <N fact={calcFact(id, label, val, unit, formula, ['échéancier contractuel du FWP', 'rendement à l\'émission'])} d={unit === 'ans' ? 2 : unit === 'M$' ? 2 : 1} unit={unit === 'x' ? '' : undefined} />
  return (
    <section className="q">
      <h2>Pourquoi la 2046 est-elle tellement plus sensible ?</h2>
      <Lead>Parce que l'essentiel de sa valeur vient de flux lointains : sa duration est environ {cf('dratio', 'Rapport des durations modifiées 2046 / 2029', rows[1].a.dmod / rows[0].a.dmod, 'x', 'duration 2046 / duration 2029')} fois celle de la 2029, et sa convexité bien plus forte encore.</Lead>
      <table className="data" style={{ maxWidth: 720 }}>
        <thead><tr><th></th><th className="r">Duration modifiée</th><th className="r">Convexité</th><th className="r">Prix pour 1 pb (pour 100)</th><th className="r">Pour 1 pb, sur la tranche</th></tr></thead>
        <tbody>{rows.map(r => (
          <tr key={r.y}><td>Tranche {r.y}</td>
            <td className="r">{cf(`dmod${r.y}`, `Duration modifiée, tranche ${r.y}`, r.a.dmod, 'ans', 'Σ t·VA(flux) / prix / (1 + y/2)')}</td>
            <td className="r">{cf(`conv${r.y}`, `Convexité, tranche ${r.y}`, r.a.convexity, '', 'Σ flux·t(t+1)/(1+y/2)^(t+2) / prix / 4')}</td>
            <td className="r">{fr(r.a.dv01 * 100, 2)} centimes</td>
            <td className="r">{cf(`dv${r.y}`, `Variation de valeur pour 1 pb, tranche ${r.y} entière`, r.perTranche, 'M$', 'duration × prix × 0,0001 × montant émis')}</td></tr>
        ))}</tbody>
      </table>
      <ul>
        <li>Pour la 2046, un point de base de rendement en plus fait perdre environ {cf('dvb46', 'Variation de valeur pour 1 pb, tranche 2046 entière', rows[1].perTranche, 'M$', 'duration × prix × 0,0001 × montant émis')} à la tranche entière, contre {cf('dvb29', 'Variation de valeur pour 1 pb, tranche 2029 entière', rows[0].perTranche, 'M$', 'duration × prix × 0,0001 × montant émis')} pour la 2029, pourtant plus grosse.</li>
        <li>Ce sont des sensibilités au prix d'émission : elles changent quand le rendement change.</li>
      </ul>
      <Implication><ul><li>Un investisseur qui craint une hausse des taux ou un élargissement du spread préférera les tranches courtes ; celui qui veut capter une baisse prendra la 2046, en acceptant une volatilité bien plus forte.</li></ul></Implication>
    </section>
  )
}
