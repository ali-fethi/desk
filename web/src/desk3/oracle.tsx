// Sujet tech / finance de l'IA : Oracle lève 20 Md$ pour financer son capex. Chiffres : XBRL SEC, prospectus 424B5/424B2, FWP.
import { useEffect, useMemo, useState } from 'react'
import { axisStyle, calcFact, fr, N, useEChart, useFacts } from './lib'
import type { SceneProps, Subject } from './types'

// ---------- scène 1 : capex contre flux d'exploitation ----------
const Q = [
  { k: 'T1 26', capex: 'o_capex_ytd_q1fy26', cfo: 'o_cfo_ytd_q1fy26', p: 'juin–août 2025' },
  { k: 'T2 26', capex: 'c_o_capex_q2fy26', cfo: 'c_o_cfo_q2fy26', p: 'sept.–nov. 2025' },
  { k: 'T3 26', capex: 'c_o_capex_q3fy26', cfo: 'c_o_cfo_q3fy26', p: 'déc. 2025–fév. 2026' },
  { k: 'T4 26', capex: 'c_o_capex_q4fy26', cfo: 'c_o_cfo_q4fy26', p: 'mars–mai 2026' },
  { k: 'T1 27', capex: 'o_capex_q1fy27', cfo: 'o_cfo_q1fy27', p: 'juin–août 2026' },
]
const Y = [
  { k: 'Exercice 2025', capex: 'o_capex_fy25', cfo: 'o_cfo_fy25' },
  { k: 'Exercice 2026', capex: 'o_capex_fy26', cfo: 'o_cfo_fy26' },
]
function CashScene({ onState, expanded }: SceneProps) {
  const [mode, setMode] = useState<'q' | 'y'>('q')
  const rows = mode === 'q' ? Q : Y
  const f = useFacts([...Q, ...Y].flatMap(r => [r.capex, r.cfo]).concat(['c_o_cfo_cover_fy26']))
  const [guess, setGuess] = useState(80)
  const [shown, setShown] = useState(false)
  const data = rows.map(r => ({ k: r.k, capex: f[r.capex]?.value ?? null, cfo: f[r.cfo]?.value ?? null }))
  useEffect(() => { onState?.({ vue: mode === 'q' ? 'trimestres' : 'exercices', donnees: data }) }, [mode, Object.keys(f).length])
  const ref = useEChart(c => ({
    grid: { left: 48, right: 16, top: 34, bottom: 30 },
    legend: { top: 0, left: 0, itemWidth: 12, itemHeight: 10, textStyle: { color: c('--ink-2'), fontSize: 12.5 } },
    xAxis: { type: 'category', data: data.map(d => d.k), ...axisStyle(c) },
    yAxis: { type: 'value', ...axisStyle(c), axisLabel: { ...axisStyle(c).axisLabel, formatter: (v: number) => fr(v, 0) + ' Md$' } },
    tooltip: { trigger: 'axis', valueFormatter: (v: number) => (v == null ? 'n/d' : fr(v, 1) + ' Md$') },
    series: [
      { name: 'Capex', type: 'bar', barGap: '10%', itemStyle: { color: c('--ink') }, data: data.map(d => d.capex) },
      { name: 'Flux d\'exploitation', type: 'bar', itemStyle: { color: c('--series-2') }, data: data.map(d => d.cfo) },
      { name: 'Flux disponible (calculé)', type: 'line', symbol: 'circle', symbolSize: 7, lineStyle: { color: c('--loss'), width: 2 }, itemStyle: { color: c('--loss') },
        data: data.map(d => (d.capex != null && d.cfo != null ? Math.round((d.cfo - d.capex) * 1000) / 1000 : null)),
        markLine: { symbol: 'none', silent: true, lineStyle: { color: c('--ink'), width: 1 }, label: { show: false }, data: [{ yAxis: 0 }] } },
    ],
  }), [mode, JSON.stringify(data)])
  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10 }}>
        <div className="seg" role="group" aria-label="Période"><button className={mode === 'q' ? 'on' : ''} onClick={() => setMode('q')}>Trimestres</button><button className={mode === 'y' ? 'on' : ''} onClick={() => setMode('y')}>Exercices</button></div>
        <span className="fig-sub">Exercice décalé : il se termine fin mai</span>
      </div>
      <div ref={ref} style={{ height: expanded ? 330 : 270, marginTop: 6 }} role="img" aria-label="Capex et flux d'exploitation d'Oracle" />
      {!shown ? (
        <div className="estimate">
          <div style={{ font: '500 17px/1.4 var(--serif)' }}>Sur l'exercice 2026, quelle part du capex le flux d'exploitation a-t-il couverte ?</div>
          <div style={{ display: 'flex', gap: 14, alignItems: 'center', marginTop: 8 }}>
            <span className="readout" style={{ fontSize: 30 }}>{guess}<small>%</small></span>
            <input className="cob" type="range" min={0} max={150} value={guess} onChange={e => setGuess(+e.target.value)} aria-label="Ton estimation" />
            <button className="d3-btn solid" onClick={() => setShown(true)}>Révéler</button>
          </div>
        </div>
      ) : (
        <div className="d3-fade" style={{ display: 'flex', gap: 26, alignItems: 'baseline' }}>
          <div className="readout"><N id="c_o_cfo_cover_fy26" unit="" d={0} /><small>%</small></div>
          <span className="fig-sub">ton estimation : {guess} % · le reste, soit <N id="c_o_fcf_fy26" /> sur l'exercice, a dû être financé autrement.</span>
        </div>
      )}
      <p className="fig-src">Capex et flux d'exploitation : données XBRL des 10-K et 10-Q. Les trimestres 2 à 4 sont déduits des cumuls publiés (données calculées). Flux disponible = flux d'exploitation − capex.</p>
    </div>
  )
}

// ---------- scène 2 : deux décotes justes ----------
function DiscountScene({ onState }: SceneProps) {
  const f = useFacts(['o_eq_price', 'o_eq_ref_oct30', 'o_eq_ref_nov2', 'c_o_disc_oct30', 'c_o_disc_nov2', 'o_eq_shares', 'c_o_dilution'])
  const [ref_, setRef] = useState<'oct30' | 'nov2'>('oct30')
  const p = f.o_eq_price?.value, a = f.o_eq_ref_oct30?.value, b = f.o_eq_ref_nov2?.value
  useEffect(() => { onState?.({ reference: ref_ === 'oct30' ? 'clôture du 30 octobre' : 'clôture du 2 novembre (saisie manuelle)' }) }, [ref_])
  if (!p || !a) return <p className="story" style={{ fontSize: 16 }}>L'émission n'est pas encore connue à cette date.</p>
  const lo = 110, hi = 134
  const x = (v: number) => `${((v - lo) / (hi - lo)) * 100}%`
  const refv = ref_ === 'oct30' ? a : b!
  return (
    <div>
      <div className="seg" role="group" aria-label="Cours de référence">
        <button className={ref_ === 'oct30' ? 'on' : ''} onClick={() => setRef('oct30')}>Référence : 30 octobre</button>
        <button className={ref_ === 'nov2' ? 'on' : ''} onClick={() => setRef('nov2')} disabled={!b}>Référence : 2 novembre</button>
      </div>
      <div style={{ position: 'relative', height: 150, margin: '26px 8px 6px' }} aria-hidden>
        <div style={{ position: 'absolute', left: 0, right: 0, top: 70, borderTop: '1px solid var(--ink)' }} />
        {[[a, 'Clôture du 30 oct.', 'prospectus'], [b, 'Clôture du 2 nov.', 'saisie manuelle'], [p, 'Prix d\'émission', 'prospectus']].filter(t => t[0]).map(([v, l, s]) => (
          <div key={l as string} style={{ position: 'absolute', left: x(v as number), top: 0, transform: 'translateX(-50%)', textAlign: 'center', width: 120 }}>
            <div className="fig-sub" style={{ color: s === 'saisie manuelle' ? 'var(--ochre)' : undefined }}>{l}</div>
            <div style={{ font: '500 22px var(--serif)', fontVariantNumeric: 'tabular-nums' }}>{fr(v as number, 2)} $</div>
            <div style={{ width: 11, height: 11, borderRadius: '50%', margin: '10px auto 0', background: v === refv || v === p ? 'var(--cobalt)' : 'var(--sheet)', border: '2px solid var(--cobalt)' }} />
          </div>
        ))}
        <div style={{ position: 'absolute', top: 92, left: x(p), width: `calc(${x(refv)} - ${x(p)})`, borderTop: '3px solid var(--cobalt)', transition: 'width .25s' }} />
      </div>
      <div style={{ display: 'flex', gap: 28, alignItems: 'baseline', flexWrap: 'wrap' }}>
        <div><div className="fig-sub">Décote</div><div className="readout">{ref_ === 'oct30' ? <N id="c_o_disc_oct30" unit="" d={1} /> : <N id="c_o_disc_nov2" unit="" d={1} />}<small>%</small></div></div>
        <div><div className="fig-sub">Actions nouvelles</div><div className="readout" style={{ fontSize: 30 }}><N id="o_eq_shares" unit="" d={1} /><small>millions</small></div></div>
        <div><div className="fig-sub">Dilution immédiate</div><div className="readout" style={{ fontSize: 30 }}><N id="c_o_dilution" unit="" d={2} /><small>%</small></div></div>
      </div>
      {ref_ === 'nov2' && <div className="note-warn" style={{ marginTop: 10 }}>La clôture du 2 novembre est une <b>saisie manuelle, à vérifier</b> : elle ne figure dans aucun dépôt SEC. Le prospectus définitif cite seulement la clôture du 30 octobre.</div>}
      <p className="fig-src">Prix d'émission, nombre d'actions et clôture du 30 octobre : prospectus 424B5 du 4 novembre 2026. Décotes et dilution : données calculées.</p>
    </div>
  )
}

// ---------- scène 3 : coupon, rendement, spread ----------
const T = [
  { y: '2029', n: 3.0 }, { y: '2031', n: 5.0 }, { y: '2033', n: 7.0 }, { y: '2037', n: 10.25 }, { y: '2046', n: 20.0 },
]
function price(ytm: number, cpn: number, n: number) { const y = ytm / 200, c = cpn / 200, k = Math.round(n * 2); return 100 * (c * (1 - (1 + y) ** -k) / y + (1 + y) ** -k) }
function solveYtm(p: number, cpn: number, n: number) { let lo = -0.99, hi = 50; for (let i = 0; i < 100; i++) { const m = (lo + hi) / 2; if (price(m, cpn, n) > p) lo = m; else hi = m } return (lo + hi) / 2 }
function BondScene({ onState, expanded }: SceneProps) {
  const ids = T.flatMap(t => ['coupon', 'price', 'tsy', 'spread', 'ytm', 'principal'].map(k => `o_b${t.y}_${k}`))
  const f = useFacts(ids)
  const [sel, setSel] = useState('2046')
  const t = T.find(x => x.y === sel)!
  const cpn = f[`o_b${sel}_coupon`]?.value, p0 = f[`o_b${sel}_price`]?.value
  const [px, setPx] = useState<number | null>(null)
  useEffect(() => { if (p0) setPx(p0) }, [sel, p0])
  const ytm = cpn && px ? solveYtm(px, cpn, t.n) : null
  useEffect(() => { if (ytm != null) onState?.({ tranche: sel, prix_choisi_pct: px, rendement_calcule_pct: Math.round(ytm * 1000) / 1000 }) }, [sel, px])
  const ok = T.every(x => f[`o_b${x.y}_ytm`])
  const ref = useEChart(c => ok ? ({
    grid: { left: 46, right: 120, top: 16, bottom: 30 },
    xAxis: { type: 'value', min: 0, max: 21, name: 'années jusqu\'à l\'échéance', nameLocation: 'middle', nameGap: 22, nameTextStyle: { fontSize: 11.5, color: c('--muted') }, ...axisStyle(c), splitLine: { show: false } },
    yAxis: { type: 'value', min: 4, max: 9.5, ...axisStyle(c), axisLabel: { ...axisStyle(c).axisLabel, formatter: (v: number) => fr(v, 1) + ' %' } },
    tooltip: { trigger: 'item', formatter: (p: any) => `${p.seriesName}<br/>${fr(p.value[1], 3)} %` },
    series: [
      { name: 'Treasury de référence', type: 'line', symbol: 'circle', symbolSize: 6, data: T.map(x => [x.n, f[`o_b${x.y}_tsy`]!.value]), lineStyle: { color: c('--series-2'), width: 2 }, itemStyle: { color: c('--series-2') },
        endLabel: { show: true, formatter: 'Treasury', color: c('--muted'), fontSize: 12 } },
      { name: 'Rendement Oracle à l\'émission', type: 'line', symbol: 'circle', symbolSize: (v: any, p: any) => (T[p.dataIndex].y === sel ? 13 : 7), data: T.map(x => [x.n, f[`o_b${x.y}_ytm`]!.value]),
        lineStyle: { color: c('--ink'), width: 2 }, itemStyle: { color: c('--ink') }, endLabel: { show: true, formatter: 'Oracle', color: c('--ink'), fontSize: 12 },
        markArea: { silent: true, itemStyle: { color: c('--cobalt-soft') }, data: [] } },
      { name: 'Coupon', type: 'scatter', symbol: 'rect', symbolSize: [10, 2], data: T.map(x => [x.n, f[`o_b${x.y}_coupon`]!.value]), itemStyle: { color: c('--cobalt') } },
    ],
  }) : null, [ok, sel], (p: any) => { if (p.dataIndex != null) setSel(T[p.dataIndex].y) })
  return (
    <div>
      <div ref={ref} style={{ height: expanded ? 290 : 230 }} role="img" aria-label="Courbe de crédit d'Oracle contre Treasuries" />
      <div className="legend-inline"><span><i style={{ background: 'var(--ink)' }} />rendement Oracle</span><span><i style={{ background: 'var(--series-2)' }} />Treasury de référence</span><span><i style={{ background: 'var(--cobalt)' }} />coupon</span><span>l'écart vertical est le spread</span></div>
      <table className="data" style={{ marginTop: 10 }}>
        <thead><tr><th>Échéance</th><th className="r">Montant</th><th className="r">Coupon</th><th className="r">Prix</th><th className="r">Treasury</th><th className="r">Spread</th><th className="r">Rendement</th></tr></thead>
        <tbody>{T.map(x => (
          <tr key={x.y} className={`pick ${sel === x.y ? 'on' : ''}`} onClick={() => setSel(x.y)}>
            <td>{x.y}</td><td className="r"><N id={`o_b${x.y}_principal`} /></td><td className="r"><N id={`o_b${x.y}_coupon`} d={3} /></td><td className="r"><N id={`o_b${x.y}_price`} unit="" d={3} /></td>
            <td className="r"><N id={`o_b${x.y}_tsy`} d={3} /></td><td className="r"><N id={`o_b${x.y}_spread`} /></td><td className="r"><N id={`o_b${x.y}_ytm`} d={3} /></td>
          </tr>))}</tbody>
      </table>
      {cpn && px != null && (
        <div style={{ marginTop: 12, display: 'grid', gridTemplateColumns: '1.2fr 1fr', gap: 18, alignItems: 'center' }}>
          <div>
            <div className="fig-title">Fais varier le prix de l'obligation {sel}</div>
            <input className="cob" type="range" min={90} max={110} step={0.005} value={px} onChange={e => setPx(+e.target.value)} aria-label="Prix en % du nominal" />
            <div className="fig-sub">prix : <b>{fr(px, 3)} %</b> du nominal · <button className="d3-link" onClick={() => setPx(p0!)}>revenir au prix d'émission ({fr(p0!, 3)} %)</button></div>
          </div>
          <div style={{ display: 'flex', gap: 22, alignItems: 'baseline' }}>
            <div><div className="fig-sub">coupon (fixe)</div><div className="readout" style={{ fontSize: 30 }}>{fr(cpn, 3)}<small>%</small></div></div>
            <div><div className="fig-sub">rendement</div><div className="readout" style={{ fontSize: 30, color: 'var(--cobalt)' }}>{fr(ytm!, 3)}<small>%</small></div></div>
          </div>
        </div>
      )}
      <div className="note-hyp" style={{ marginTop: 10 }}><b>Identité financière</b> : rendement calculé dans le navigateur par actualisation semestrielle (sans coupon couru), la même formule qui retrouve, au prix d'émission, les rendements du prospectus à moins d'un tiers de point de base près. Un prix sous 100 % donne un rendement au-dessus du coupon.</div>
    </div>
  )
}

// ---------- scène 4 : la structure du capital ----------
function CapitalScene({ onState }: SceneProps) {
  const f = useFacts(['o_shares_out', 'o_eq_shares', 'o_pref_shares', 'o_pref_conv_min', 'o_pref_conv_max', 'o_pref_div', 'o_pref_liq', 'c_o_bonds_total'])
  const [rate, setRate] = useState<number | null>(null)
  const mn = f.o_pref_conv_min?.value, mx = f.o_pref_conv_max?.value
  useEffect(() => { if (mx && rate == null) setRate(mx) }, [mx])
  const out = f.o_shares_out?.value, neu = f.o_eq_shares?.value, pref = f.o_pref_shares?.value
  const conv = pref && rate ? (pref * rate) / 1e6 : null
  useEffect(() => { if (conv) onState?.({ taux_de_conversion_hypothese: rate, actions_converties_millions: conv }) }, [rate])
  if (!out || !neu || !pref || !mn || !mx || rate == null) return <p className="story" style={{ fontSize: 16 }}>Données de l'émission pas encore connues à cette date.</p>
  const total = out + neu + conv!
  const w = (v: number) => `${(v / total) * 100}%`
  return (
    <div>
      <div className="fig-title">Actions ordinaires : existantes, nouvelles, et à venir par conversion de la Series D</div>
      <div style={{ display: 'flex', height: 46, margin: '12px 0 6px', border: '1px solid var(--ink)' }} aria-hidden>
        <div style={{ width: w(out), background: 'var(--series-2)' }} title="Existantes" />
        <div style={{ width: w(neu), background: 'var(--ink)', transition: 'width .2s' }} title="Nouvelles" />
        <div style={{ width: w(conv!), background: 'repeating-linear-gradient(135deg, var(--cobalt) 0 4px, transparent 4px 8px)', transition: 'width .2s' }} title="Conversion Series D" />
      </div>
      <div className="fig-sub" style={{ marginTop: 10 }}>Loupe sur les actions qui s'ajoutent (même échelle entre elles)</div>
      <div style={{ display: 'flex', height: 30, margin: '6px 0 8px', maxWidth: `${Math.min(100, ((neu + conv!) / (neu + (pref * mx) / 1e6)) * 100)}%`, transition: 'max-width .2s' }} aria-hidden>
        <div style={{ flex: neu, background: 'var(--ink)', color: 'var(--paper)', fontSize: 12, display: 'flex', alignItems: 'center', paddingLeft: 8, whiteSpace: 'nowrap', overflow: 'hidden' }}>novembre 2026</div>
        <div style={{ flex: conv!, background: 'repeating-linear-gradient(135deg, var(--cobalt) 0 4px, transparent 4px 8px)', border: '1px solid var(--cobalt)', fontSize: 12, display: 'flex', alignItems: 'center', paddingLeft: 8, whiteSpace: 'nowrap', overflow: 'hidden' }}>Series D, janvier 2029</div>
      </div>
      <div className="legend-inline"><span><i style={{ background: 'var(--series-2)', height: 10 }} />existantes : <N id="o_shares_out" unit="" d={1} /> millions</span><span><i style={{ background: 'var(--ink)', height: 10 }} />émission de novembre : <N id="o_eq_shares" unit="" d={1} /> millions</span><span><i style={{ background: 'var(--cobalt)', height: 10 }} />conversion Series D : {fr(conv!, 1)} millions</span></div>
      <div style={{ marginTop: 16 }}>
        <div className="fig-title">Taux de conversion de la Series D (actions ordinaires par action de préférence)</div>
        <input className="cob" type="range" min={mn} max={mx} step={0.0001} value={rate} onChange={e => setRate(+e.target.value)} aria-label="Taux de conversion" />
        <div style={{ display: 'flex', justifyContent: 'space-between' }} className="fig-sub"><span>minimum : <N id="o_pref_conv_min" unit="" d={2} /></span><b style={{ color: 'var(--cobalt)' }}>{fr(rate, 2)}</b><span>maximum : <N id="o_pref_conv_max" unit="" d={2} /></span></div>
      </div>
      <div style={{ display: 'flex', gap: 26, marginTop: 10, flexWrap: 'wrap' }}>
        <div><div className="fig-sub">Dilution de la conversion</div><div className="readout" style={{ fontSize: 30 }}>{fr((conv! / out) * 100, 2)}<small>%</small></div></div>
        <div><div className="fig-sub">Dividende de la Series D</div><div className="readout" style={{ fontSize: 30 }}><N id="o_pref_div" unit="" d={2} /><small>%</small></div></div>
        <div><div className="fig-sub">Obligations émises</div><div className="readout" style={{ fontSize: 30 }}><N id="c_o_bonds_total" unit="" d={1} /><small>Md$</small></div></div>
      </div>
      <div className="note-hyp" style={{ marginTop: 10 }}><b>Hypothèse</b> : le taux de conversion réel dépendra du cours en janvier 2029 ; le prospectus ne donne que les bornes. Le curseur explore l'intervalle, il ne prévoit rien. Dilution rapportée aux actions en circulation au 31 août 2026.</div>
    </div>
  )
}

function FedLinkScene() {
  const f = useFacts(['o_b2029_tsy', 'o_b2029_spread', 'o_b2029_ytm', 'o_b2029_coupon'])
  if (!f.o_b2029_ytm) return null
  return (
    <div>
      <div className="fig-title">Décomposer le coût de la tranche 2029</div>
      <div style={{ display: 'flex', height: 54, marginTop: 12, border: '1px solid var(--ink)' }}>
        <div style={{ flex: f.o_b2029_tsy!.value, background: 'var(--series-2)', display: 'flex', alignItems: 'center', paddingLeft: 10, color: '#fff' }}>Treasury <N id="o_b2029_tsy" d={3} /></div>
        <div style={{ flex: f.o_b2029_spread!.value / 100, background: 'var(--ink)', color: 'var(--paper)', display: 'flex', alignItems: 'center', paddingLeft: 10 }}>spread <N id="o_b2029_spread" /></div>
      </div>
      <div className="fig-sub" style={{ marginTop: 6 }}>= rendement à l'émission <N id="o_b2029_ytm" d={3} /> (coupon <N id="o_b2029_coupon" d={3} />)</div>
      <p className="story" style={{ fontSize: 16, marginTop: 14 }}>La politique de la Fed agit d'abord sur la partie grise, par les anticipations de taux. La partie noire, le spread, se négocie sur le crédit d'Oracle, la taille de l'émission et l'appétit des investisseurs. Une hausse de la Fed ne suffit pas à expliquer un coupon.</p>
      <a className="d3-link" href="#/s/fed">Ouvrir l'analyse sur la Fed</a>
    </div>
  )
}

export const ORACLE: Subject = {
  id: 'oracle',
  kicker: 'Finance de l\'IA',
  title: 'Oracle lève 20 milliards pour financer ses centres de données',
  dek: '20 milliards : 10 milliards d\'actions (86,2 millions d\'actions à 116 $) et 10 milliards d\'obligations en cinq tranches, de 2029 à 2046. Le capex de l\'IA dépasse ce que l\'exploitation rapporte ; voici comment lire la décote, le coupon, le spread et la dilution qui vient.',
  snapshots: ['O1', 'O2', 'F3'],
  defaultSnap: 'O2',
  teaser: 'Une décote de 11 % ou de 3 % ? Les deux sont justes : tout dépend du cours de référence.',
  chapters: [
    { id: 'cash', title: 'Le trou de trésorerie', sceneTitle: 'Capex contre flux d\'exploitation', sceneSub: 'Le flux disponible devient négatif',
      story: () => <><p>Sur l'exercice clos fin mai 2026, Oracle a dépensé <N id="o_capex_fy26" /> en investissements, pour <N id="o_cfo_fy26" /> de flux d'exploitation. Le premier trimestre de l'exercice suivant accélère encore : <N id="o_capex_q1fy27" /> de capex en trois mois.</p><p>Le flux de trésorerie disponible, simplement défini comme flux d'exploitation moins capex, passe à <N id="c_o_fcf_fy26" /> sur l'exercice. Il faut le financer.</p><p>La levée de novembre se compose de deux blocs de taille égale :</p><ul><li><N id="o_eq_gross" d={1} /> d'actions nouvelles : <N id="o_eq_shares" unit="" d={1} /> millions d'actions à <N id="o_eq_price" /> ;</li><li><N id="c_o_bonds_total" d={1} /> d'obligations, en cinq tranches de 2029 à 2046.</li></ul></>,
      scene: p => <CashScene {...p} />, docs: [] },
    { id: 'equity', title: 'Deux décotes, toutes deux justes', sceneTitle: 'Le prix d\'émission face au cours', sceneSub: 'Choisis le cours de référence', minSnap: 'O2',
      story: () => <><p>Oracle place <N id="o_eq_shares" unit="" d={1} /> millions d'actions à <N id="o_eq_price" />. Rapportée à la clôture du 30 octobre que cite le prospectus, la décote est de <N id="c_o_disc_oct30" d={1} />.</p><p>Mais le cours a chuté à l'annonce : rapportée à la clôture du 2 novembre, la décote n'est plus que de <N id="c_o_disc_nov2" d={1} />. La différence mesure la réaction du marché à l'annonce elle-même. Ce n'est pas une contradiction.</p></>,
      scene: p => <DiscountScene {...p} />, docs: [{ source: 'orcl-424b5:primary', block: 'b00005', label: 'Prospectus des actions : la clôture du 30 octobre' }] },
    { id: 'bonds', title: 'Le coupon n\'est pas le rendement', sceneTitle: 'La courbe de crédit d\'Oracle', sceneSub: 'Clique une tranche, puis fais varier son prix', minSnap: 'O2',
      story: () => <><p>Cinq tranches, de 2029 à 2046, pour <N id="c_o_bonds_total" />. Le coupon de la tranche 2046 est de <N id="o_b2046_coupon" d={3} />, mais elle a été vendue à <N id="o_b2046_price" unit="" d={3} /> % du nominal : son rendement à l'émission est de <N id="o_b2046_ytm" d={3} />.</p><p>Ce rendement se décompose en un Treasury de référence (<N id="o_b2046_tsy" d={3} />) et un spread de <N id="o_b2046_spread" />. Plus l'échéance est lointaine, plus le spread s'élargit.</p></>,
      scene: p => <><BondScene {...p} /><a className="d3-btn solid" href="#/s/oracle/coupon" style={{ display: 'inline-block', marginTop: 12, textDecoration: 'none' }}>Lire le chapitre complet</a></>, docs: [{ source: 'orcl-fwp:primary', block: 'b00098', label: 'FWP : conditions de la tranche 2046' }, { source: 'orcl-424b2:primary', block: 'b00019', label: 'Prospectus des obligations : prix d\'émission' }] },
    { id: 'capital', title: 'La dilution qui vient', sceneTitle: 'Structure du capital', sceneSub: 'Actions existantes, nouvelles et à venir', minSnap: 'O2',
      story: () => <><p>L'émission de novembre n'est pas la seule. En février 2026, Oracle avait émis <N id="o_pref_shares" unit="" /> actions de préférence Series D, obligatoirement convertibles. Elles versent <N id="o_pref_div" d={2} /> par an et se convertiront en actions ordinaires, attendues le 15 janvier 2029.</p><p>Le nombre d'actions livrées n'est pas fixé : entre <N id="o_pref_conv_min" unit="" d={2} /> et <N id="o_pref_conv_max" unit="" d={2} /> par action, selon le cours. C'est une dilution différée, dont l'ampleur dépend du marché.</p></>,
      scene: p => <CapitalScene {...p} />, docs: [{ source: 'orcl-424b5:primary', block: 'b00439', label: 'Prospectus : la Series D' }] },
    { id: 'fed', title: 'Et la Fed dans tout ça', sceneTitle: 'Taux sans risque et spread', minSnap: 'O2',
      story: () => <><p>Oracle emprunte quelques semaines après une hausse de la Fed. Le lien est réel mais indirect. Le Treasury de référence de chaque tranche porte les anticipations de taux ; le spread porte le crédit d'Oracle, dont les notations attendues sont Baa2 (perspective négative), BBB- et BBB selon le FWP, ainsi que la liquidité et les conditions de l'émission.</p><p>Séparer les deux évite d'attribuer à la Fed ce qui relève de l'émetteur.</p></>,
      scene: () => <FedLinkScene />, docs: [{ source: 'orcl-fwp:primary', block: 'b00031', label: 'FWP : notations attendues' }] },
  ],
}
