// Sujet macro : la Fed relève ses taux (juillet → octobre 2026). Tout chiffre vient de FRED/ALFRED ou des déclarations du FOMC.
import { useEffect, useMemo, useState } from 'react'
import { get } from '../api'
import { useDesk } from '../store'
import { axisStyle, calcFact, fr, N, useEChart, useFacts, useSeries, yoy } from './lib'
import type { SceneProps, Subject } from './types'

const MEETINGS = [
  { date: '2026-07-29', src: 'fomc-2026-07-29', k: '0729', label: '29 juillet', act: 'maintien' },
  { date: '2026-09-16', src: 'fomc-2026-09-16', k: '0916', label: '16 septembre', act: 'hausse' },
  { date: '2026-10-28', src: 'fomc-2026-10-28', k: '1028', label: '28 octobre', act: 'maintien' },
]

function useMeetingsKnown() {
  const { snap } = useDesk()
  return MEETINGS.filter(m => snap && m.date <= snap.date)
}

// ---------- scène 1 : la décision et les votes ----------
function DecisionScene({ onState }: SceneProps) {
  const s = useSeries(['DFEDTARU', 'DFEDTARL'])
  const known = useMeetingsKnown()
  const votes = useFacts(known.flatMap(m => [`f_vote_for_${m.k}`, `f_vote_against_${m.k}`]))
  const { prefs } = useDesk()
  const [pick, setPick] = useState<string | null>(null)
  const [quote, setQuote] = useState<string>('')
  const sel = known.find(m => m.k === pick) || known[known.length - 1]
  useEffect(() => { if (sel) setPick(sel.k) }, [known.length])
  useEffect(() => {
    if (!sel) return
    onState?.({ reunion: sel.label })
    get<any>(`/api/doc/${sel.src}`, { as_of: prefs.snapshot, around: 'b00042' }).then(d => {
      const b = d.blocks.find((x: any) => /Voting against/.test(x.text)) || d.blocks.find((x: any) => /decided to/.test(x.text))
      setQuote(b ? b.text : '')
    }).catch(() => setQuote(''))
  }, [sel?.k])
  const up = s.DFEDTARU?.obs.filter(o => o.date >= '2025-01-01') || []
  const lo = s.DFEDTARL?.obs.filter(o => o.date >= '2025-01-01') || []
  const ref = useEChart(c => up.length ? ({
    grid: { left: 44, right: 96, top: 18, bottom: 28 },
    xAxis: { type: 'time', ...axisStyle(c), splitLine: { show: false } },
    yAxis: { type: 'value', min: 3, max: 4.75, interval: 0.25, ...axisStyle(c), axisLabel: { ...axisStyle(c).axisLabel, formatter: (v: number) => fr(v, 2) + ' %' } },
    tooltip: { trigger: 'axis', valueFormatter: (v: number) => fr(v, 2) + ' %' },
    series: [
      { name: 'Borne haute', type: 'line', step: 'end', showSymbol: false, data: up.map(o => [o.date, o.value]), lineStyle: { color: c('--ink'), width: 2 },
        endLabel: { show: true, formatter: 'borne haute', color: c('--ink'), fontSize: 12 },
        markLine: { symbol: 'none', silent: true, label: { formatter: (p: any) => p.name, color: c('--muted'), fontSize: 11, position: 'insideEndTop' },
          lineStyle: { color: c('--rule'), type: 'dashed' }, data: known.map(m => ({ xAxis: m.date, name: m.label })) } },
      { name: 'Borne basse', type: 'line', step: 'end', showSymbol: false, data: lo.map(o => [o.date, o.value]), lineStyle: { color: c('--series-2'), width: 1.5 },
        endLabel: { show: true, formatter: 'borne basse', color: c('--muted'), fontSize: 12 } },
    ],
  }) : null, [up.length, known.length])
  return (
    <div>
      <div ref={ref} style={{ height: 250 }} role="img" aria-label="Fourchette cible des Fed funds depuis 2025" />
      <div style={{ display: 'grid', gridTemplateColumns: `repeat(${Math.max(known.length, 1)}, 1fr)`, gap: 12, marginTop: 10 }}>
        {known.map(m => {
          const f = votes[`f_vote_for_${m.k}`]?.value ?? 0, a = votes[`f_vote_against_${m.k}`]?.value ?? 0
          return (
            <button key={m.k} onClick={() => setPick(m.k)} style={{ textAlign: 'left', border: 0, borderTop: `2px solid ${pick === m.k ? 'var(--cobalt)' : 'var(--rule)'}`, background: 'none', padding: '8px 0' }} aria-pressed={pick === m.k}>
              <div className="fig-title">{m.label} · {m.act}</div>
              <div style={{ display: 'flex', gap: 3, margin: '6px 0', flexWrap: 'wrap' }} aria-label={`${f} pour, ${a} contre`}>
                {Array.from({ length: f }).map((_, i) => <i key={'f' + i} style={{ width: 9, height: 9, borderRadius: '50%', background: 'var(--ink)' }} />)}
                {Array.from({ length: a }).map((_, i) => <i key={'a' + i} style={{ width: 9, height: 9, borderRadius: '50%', border: '1.5px solid var(--loss)' }} />)}
              </div>
              <div className="fig-sub"><N id={`f_vote_for_${m.k}`} unit="" /> pour, <N id={`f_vote_against_${m.k}`} unit="" /> contre</div>
            </button>
          )
        })}
      </div>
      {quote && <blockquote style={{ font: 'italic 15px/1.5 var(--serif)', color: 'var(--ink-2)', borderLeft: '2px solid var(--rule)', margin: '10px 0 0', paddingLeft: 12 }} lang="en">« {quote} »</blockquote>}
      <div className="legend-inline" style={{ marginTop: 8 }}><span><i style={{ background: 'var(--ink)', height: 9, width: 9, borderRadius: '50%' }} />vote pour la décision</span><span><i style={{ border: '1.5px solid var(--loss)', height: 9, width: 9, borderRadius: '50%', background: 'none' }} />vote contre (voulait une hausse)</span></div>
    </div>
  )
}

// ---------- scène 2 : le taux réel ----------
function RealRateScene({ onState, expanded }: SceneProps) {
  const s = useSeries(['DFEDTARU', 'CPIAUCSL', 'PCEPILFE'])
  const [meas, setMeas] = useState<'PCEPILFE' | 'CPIAUCSL'>('PCEPILFE')
  const [guess, setGuess] = useState(1)
  const [shown, setShown] = useState(false)
  const infl = useMemo(() => (s[meas]?.obs ? yoy(s[meas]!.obs).filter(o => o.date >= '2025-01-01') : []), [s, meas])
  const up = s.DFEDTARU?.obs || []
  const rateAt = (d: string) => { let v: number | null = null; for (const o of up) { if (o.date <= d) v = o.value; else break } return v }
  const monthEnd = (d: string) => { const x = new Date(d + 'T00:00:00Z'); x.setUTCMonth(x.getUTCMonth() + 1); x.setUTCDate(0); return x.toISOString().slice(0, 10) }
  // taux réel du mois : taux directeur en fin de mois (ou au dernier jour connu) moins l'inflation sur un an du mois
  const rows = infl.map(o => ({ date: o.date, infl: o.value, rate: rateAt(monthEnd(o.date)) }))
  const daily = up.filter(o => o.date >= '2025-01-01')
  const last = [...rows].reverse().find(r => r.infl != null && r.rate != null)
  const real = last ? last.rate! - last.infl! : null
  useEffect(() => { if (last) onState?.({ mesure: meas === 'PCEPILFE' ? 'PCE hors alimentation et énergie' : 'CPI', dernier_mois: last.date, taux_reel_approx: real }) }, [meas, last?.date])
  const ref = useEChart(c => rows.length ? ({
    grid: { left: 44, right: 120, top: 16, bottom: 28 },
    xAxis: { type: 'time', ...axisStyle(c), splitLine: { show: false } },
    yAxis: { type: 'value', ...axisStyle(c), axisLabel: { ...axisStyle(c).axisLabel, formatter: (v: number) => fr(v, 1) + ' %' } },
    tooltip: { trigger: 'axis', valueFormatter: (v: number) => (v == null ? 'n/d' : fr(v, 2) + ' %') },
    series: [
      { name: 'Taux directeur (borne haute)', type: 'line', step: 'end', showSymbol: false, data: daily.map(o => [o.date, o.value]), lineStyle: { color: c('--ink'), width: 2 },
        endLabel: { show: true, formatter: 'taux directeur', color: c('--ink'), fontSize: 12 } },
      { name: meas === 'PCEPILFE' ? 'PCE hors alim. et énergie, sur un an' : 'CPI, sur un an', type: 'line', showSymbol: false, connectNulls: false,
        data: rows.map(r => [r.date, r.infl == null ? null : Math.round(r.infl * 100) / 100]), lineStyle: { color: c('--cobalt'), width: 2 },
        endLabel: { show: true, formatter: 'inflation (calculée)', color: c('--cobalt'), fontSize: 12 },
        areaStyle: undefined },
    ],
  }) : null, [rows.length, meas])
  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
        <div className="seg" role="group" aria-label="Mesure d'inflation">
          <button className={meas === 'PCEPILFE' ? 'on' : ''} onClick={() => setMeas('PCEPILFE')}>PCE hors alim. et énergie</button>
          <button className={meas === 'CPIAUCSL' ? 'on' : ''} onClick={() => setMeas('CPIAUCSL')}>CPI</button>
        </div>
        <span className="handle-hint">Change la mesure : l'écart entre les deux courbes est le taux réel.</span>
      </div>
      <div ref={ref} style={{ height: expanded ? 340 : 270, marginTop: 8 }} role="img" aria-label="Taux directeur et inflation sur un an" />
      {!shown ? (
        <div className="estimate">
          <div style={{ font: '500 17px/1.4 var(--serif)' }}>Avant de lire l'écart : le taux réel (taux directeur moins inflation sur un an) est-il positif ou négatif au dernier mois connu, et de combien ?</div>
          <div style={{ display: 'flex', gap: 14, alignItems: 'center', marginTop: 8 }}>
            <span className="readout" style={{ fontSize: 30 }}>{guess > 0 ? '+' : ''}{fr(guess, 1)}<small>pt</small></span>
            <input className="cob" type="range" min={-3} max={3} step={0.1} value={guess} onChange={e => setGuess(+e.target.value)} aria-label="Ton estimation du taux réel" />
            <button className="d3-btn solid" onClick={() => setShown(true)}>Révéler</button>
          </div>
        </div>
      ) : last && real != null && (
        <div className="d3-fade" style={{ display: 'flex', gap: 28, alignItems: 'baseline', flexWrap: 'wrap' }}>
          <div><div className="fig-sub">Taux réel, {new Date(last.date + 'T12:00:00').toLocaleDateString('fr-FR', { month: 'long', year: 'numeric' })}</div>
            <div className="readout"><N fact={calcFact('real', `Taux réel approché (${meas === 'PCEPILFE' ? 'PCE core' : 'CPI'})`, real, 'pt', 'borne haute des Fed funds en fin de mois − inflation sur un an du mois', [`borne haute ${fr(last.rate!, 2)} % (fin de mois)`, `inflation ${fr(last.infl!, 2)} %`], last.date)} d={2} unit="" /><small>point</small></div></div>
          <div className="fig-sub">ton estimation : {fr(guess, 1)} · écart {fr(Math.abs(guess - real), 1)} point</div>
        </div>
      )}
      <div className="note-hyp" style={{ marginTop: 10 }}><b>Donnée calculée</b> : l'inflation sur un an est calculée à partir des indices publiés (BLS, BEA), et le taux réel est approché par la borne haute en fin de mois moins l'inflation du mois, sans tenir compte des anticipations. L'indice CPI d'octobre 2025 manque dans FRED : la courbe est interrompue là où le calcul est impossible.</div>
    </div>
  )
}

// ---------- scène 3 : la réaction de la courbe ----------
function CurveScene({ onState, expanded }: SceneProps) {
  const s = useSeries(['DGS2', 'DGS10'])
  const two = s.DGS2?.obs.filter(o => o.date >= '2026-06-01') || []
  const ten = s.DGS10?.obs.filter(o => o.date >= '2026-06-01') || []
  const dates = two.map(o => o.date)
  const [win, setWin] = useState<[number, number]>([0, 0])
  useEffect(() => { if (dates.length) { const i = dates.indexOf('2026-09-16'); setWin(i > 0 ? [i - 1, i] : [0, dates.length - 1]) } }, [dates.length])
  const a = dates[win[0]], b = dates[win[1]]
  const v = (arr: typeof two, d: string) => arr.find(o => o.date === d)?.value
  const d2 = a && b ? ((v(two, b) ?? 0) - (v(two, a) ?? 0)) * 100 : 0
  const d10 = a && b ? ((v(ten, b) ?? 0) - (v(ten, a) ?? 0)) * 100 : 0
  useEffect(() => { if (a && b) onState?.({ fenetre: [a, b], variation_2ans_pb: Math.round(d2), variation_10ans_pb: Math.round(d10) }) }, [a, b])
  const ref = useEChart(c => two.length ? ({
    grid: { left: 44, right: 70, top: 16, bottom: 28 },
    xAxis: { type: 'time', ...axisStyle(c), splitLine: { show: false } },
    yAxis: { type: 'value', scale: true, ...axisStyle(c), axisLabel: { ...axisStyle(c).axisLabel, formatter: (x: number) => fr(x, 1) + ' %' } },
    tooltip: { trigger: 'axis', valueFormatter: (x: number) => fr(x, 2) + ' %' },
    series: [
      { name: '2 ans', type: 'line', showSymbol: false, data: two.map(o => [o.date, o.value]), lineStyle: { color: c('--ink'), width: 1.8 }, endLabel: { show: true, formatter: '2 ans', fontSize: 12, color: c('--ink') },
        markArea: a && b ? { silent: true, itemStyle: { color: c('--cobalt-soft') }, data: [[{ xAxis: a }, { xAxis: b }]] } : undefined,
        markLine: { symbol: 'none', silent: true, lineStyle: { color: c('--rule'), type: 'dashed' }, label: { formatter: (p: any) => p.name, fontSize: 11, color: c('--muted') }, data: MEETINGS.filter(m => dates.includes(m.date)).map(m => ({ xAxis: m.date, name: m.label })) } },
      { name: '10 ans', type: 'line', showSymbol: false, data: ten.map(o => [o.date, o.value]), lineStyle: { color: c('--series-2'), width: 1.8 }, endLabel: { show: true, formatter: '10 ans', fontSize: 12, color: c('--muted') } },
    ],
  }) : null, [two.length, a, b])
  const dd = (x: string) => new Date(x + 'T12:00:00').toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })
  return (
    <div>
      <div ref={ref} style={{ height: expanded ? 330 : 260 }} role="img" aria-label="Rendements des Treasuries 2 et 10 ans" />
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14, marginTop: 4 }}>
        <label className="fig-sub">Début : <b>{a && dd(a)}</b><input className="cob" type="range" min={0} max={Math.max(dates.length - 1, 0)} value={win[0]} onChange={e => setWin([Math.min(+e.target.value, win[1] - 1), win[1]])} /></label>
        <label className="fig-sub">Fin : <b>{b && dd(b)}</b><input className="cob" type="range" min={0} max={Math.max(dates.length - 1, 0)} value={win[1]} onChange={e => setWin([win[0], Math.max(+e.target.value, win[0] + 1)])} /></label>
      </div>
      <div style={{ display: 'flex', gap: 30, alignItems: 'baseline', marginTop: 6, flexWrap: 'wrap' }}>
        <div><div className="fig-sub">2 ans</div><div className="readout">{d2 > 0 ? '+' : ''}{fr(d2, 0)}<small>pb</small></div></div>
        <div><div className="fig-sub">10 ans</div><div className="readout">{d10 > 0 ? '+' : ''}{fr(d10, 0)}<small>pb</small></div></div>
        <div><div className="fig-sub">pente 10 ans − 2 ans</div><div className="readout">{d10 - d2 > 0 ? '+' : ''}{fr(d10 - d2, 0)}<small>pb</small></div></div>
        <div style={{ display: 'flex', gap: 6 }}>
          <button className="d3-btn cobalt" onClick={() => { const i = dates.indexOf('2026-09-16'); if (i > 0) setWin([i - 1, i]) }}>Jour de la hausse</button>
          <button className="d3-btn cobalt" onClick={() => { const i = dates.findIndex(d => d >= '2026-07-28'); setWin([Math.max(i, 0), dates.length - 1]) }}>Depuis juillet</button>
        </div>
      </div>
      <p className="fig-src">Rendements de fin de journée (H.15, FRED), tels que connus à la date des données. Les variations sont calculées sur la fenêtre choisie ; elles ne disent pas pourquoi le marché a bougé.</p>
    </div>
  )
}

// ---------- scène 4 : les révisions de l'emploi ----------
function RevisionScene({ onState }: SceneProps) {
  const { snap, meta } = useDesk()
  const vint = (meta?.snapshots || []).filter(x => ['F1', 'F2', 'F3'].includes(x.id) && snap && x.date <= snap.date)
  const [vs, setVs] = useState<Record<string, { date: string; value: number }[]>>({})
  useEffect(() => { Promise.all(vint.map(x => get<any>('/api/series/PAYEMS', { as_of: x.id }).then(r => [x.id, r.obs] as const))).then(r => setVs(Object.fromEntries(r))) }, [vint.map(v => v.id).join(',')])
  const months = ['2026-04-01', '2026-05-01', '2026-06-01', '2026-07-01', '2026-08-01', '2026-09-01', '2026-10-01']
  const chg = (obs: { date: string; value: number }[] | undefined, m: string) => {
    if (!obs) return null
    const i = obs.findIndex(o => o.date === m)
    return i > 0 ? obs[i].value - obs[i - 1].value : null
  }
  const pal = ['--series-2', '--ink-2', '--cobalt']
  const ref = useEChart(c => vint.length ? ({
    grid: { left: 54, right: 16, top: 30, bottom: 28 },
    legend: { top: 0, left: 0, textStyle: { color: c('--ink-2'), fontSize: 12 }, itemWidth: 12, itemHeight: 8 },
    xAxis: { type: 'category', data: months.map(m => new Date(m + 'T12:00:00').toLocaleDateString('fr-FR', { month: 'short' })), ...axisStyle(c) },
    yAxis: { type: 'value', ...axisStyle(c), axisLabel: { ...axisStyle(c).axisLabel, formatter: (v: number) => fr(v, 0) + ' k' } },
    tooltip: { trigger: 'axis', valueFormatter: (v: number) => (v == null ? 'pas encore publié' : fr(v, 0) + ' milliers') },
    series: vint.map((x, i) => ({ name: `connu au ${new Date(x.date + 'T12:00:00').toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })}`, type: 'bar', barGap: '8%',
      itemStyle: { color: c(pal[i % 3]) }, data: months.map(m => chg(vs[x.id], m)) })),
  }) : null, [Object.keys(vs).join(','), vint.length])
  useEffect(() => { onState?.({ millesimes: vint.map(v => v.date) }) }, [vint.length])
  return (
    <div>
      <div ref={ref} style={{ height: 290 }} role="img" aria-label="Créations d'emplois mensuelles selon la date de publication" />
      <p className="fig-src">Variation mensuelle de l'emploi salarié non agricole (BLS), calculée à partir de chaque millésime ALFRED. Une même barre change de hauteur d'une date à l'autre : c'est la révision.</p>
    </div>
  )
}

// part du Treasury dans le rendement : donnée calculée
function TsyShare() {
  const f = useFacts(['o_b2029_tsy', 'o_b2029_ytm', 'o_b2046_tsy', 'o_b2046_ytm'])
  if (!f.o_b2029_tsy || !f.o_b2046_tsy) return null
  const a = (f.o_b2029_tsy.value / f.o_b2029_ytm!.value) * 100, b = (f.o_b2046_tsy.value / f.o_b2046_ytm!.value) * 100
  return <p className="fig-sub" style={{ marginTop: 8 }}>Part du Treasury dans le rendement : <N fact={calcFact('share29', 'Part du Treasury de référence dans le rendement, tranche 2029', a, '%', 'Treasury de référence / rendement à l\'émission', ['FWP, tranche 2029'])} d={0} /> pour la 2029, <N fact={calcFact('share46', 'Part du Treasury de référence dans le rendement, tranche 2046', b, '%', 'Treasury de référence / rendement à l\'émission', ['FWP, tranche 2046'])} d={0} /> pour la 2046.</p>
}

// ---------- scène 5 : taux sans risque contre coût d'un emprunteur ----------
function LinkScene({ expanded }: SceneProps) {
  const f = useFacts(['o_b2029_tsy', 'o_b2029_spread', 'o_b2029_ytm', 'o_b2046_tsy', 'o_b2046_spread', 'o_b2046_ytm'])
  const s = useSeries(['DGS2', 'DGS10'])
  const ok = f.o_b2029_tsy && f.o_b2046_tsy
  return ok ? (
    <div>
      <div className="fig-sub">Le 2 novembre, au pricing des obligations d'Oracle</div>
      <table className="data" style={{ marginTop: 8 }}>
        <thead><tr><th>Tranche</th><th className="r">Treasury de référence</th><th className="r">+ spread</th><th className="r">= rendement Oracle</th></tr></thead>
        <tbody>
          <tr><td>2029</td><td className="r"><N id="o_b2029_tsy" d={3} /></td><td className="r"><N id="o_b2029_spread" /></td><td className="r"><N id="o_b2029_ytm" d={3} /></td></tr>
          <tr><td>2046</td><td className="r"><N id="o_b2046_tsy" d={3} /></td><td className="r"><N id="o_b2046_spread" /></td><td className="r"><N id="o_b2046_ytm" d={3} /></td></tr>
        </tbody>
      </table>
      <TsyShare />
      <p className="story" style={{ fontSize: 16, marginTop: 12 }}>La Fed agit sur le taux court. Le Treasury de référence intègre aussi les anticipations et une prime de terme. Le spread, lui, rémunère le crédit d'Oracle, la liquidité et les conditions de l'émission. Ce sont des composantes distinctes, qui bougent pour des raisons distinctes.</p>
      <a className="d3-link" href="#/s/oracle">Ouvrir l'analyse Oracle</a>
    </div>
  ) : <p className="story" style={{ fontSize: 16 }}>À cette date, Oracle n'a pas encore émis : aucune donnée de spread n'est disponible.</p>
}

export const FED: Subject = {
  id: 'fed',
  kicker: 'Banque centrale',
  title: '28 octobre 2026 : la Fed maintient ses taux, deux membres voulaient monter',
  dek: 'Après une hausse de 25 points de base le 16 septembre, le FOMC laisse sa fourchette inchangée. Trois réunions, trois votes : ce que la Fed voyait, ce que le marché a fait, et ce que les chiffres de l\'emploi sont devenus après coup.',
  snapshots: ['F1', 'F2', 'F3'],
  defaultSnap: 'F3',
  teaser: 'Hausse le 16 septembre, maintien le 28 octobre. Trois membres voulaient monter dès juillet, deux le voulaient encore en octobre.',
  chapters: [
    { id: 'decision', title: 'La décision', sceneTitle: 'Fourchette cible des Fed funds et votes du FOMC', sceneSub: 'Choisis une réunion pour lire la dissidence',
      story: () => <><p>Le 29 juillet, le FOMC maintient sa fourchette, mais <N id="f_vote_against_0729" unit="" /> membres votent contre. Ils voulaient déjà relever de 25 points de base. Le communiqué cite des chocs d'offre, notamment l'énergie.</p><p>Le 16 septembre, la hausse est votée par <N id="f_vote_for_0916" unit="" /> voix contre <N id="f_vote_against_0916" unit="" />. Le 28 octobre, nouveau maintien, et de nouveau <N id="f_vote_against_1028" unit="" /> voix pour monter encore.</p></>,
      scene: p => <DecisionScene {...p} />, docs: [{ source: 'fomc-2026-07-29', block: 'b00042', label: 'Déclaration du 29 juillet : la dissidence' }, { source: 'fomc-2026-09-16', block: 'b00039', label: 'Déclaration du 16 septembre : la hausse' }, { source: 'fomc-2026-10-28', block: 'b00042', label: 'Déclaration du 28 octobre' }] },
    { id: 'inflation', title: 'Ce que la Fed voyait', sceneTitle: 'Taux directeur et inflation sur un an', sceneSub: 'Le taux réel, selon la mesure choisie',
      story: () => <><p>Une banque centrale ne regarde pas son taux nominal, mais son écart à l'inflation. Avec une fourchette cible de <N id="s:DFEDTARL:last" unit="" d={2} /> à <N id="s:DFEDTARU:last" d={2} /> et une inflation qui reste au-dessus de l'objectif de 2 %, la question était de savoir si la politique monétaire restait assez restrictive.</p><p>La réponse dépend de la mesure. Le CPI et le PCE hors alimentation et énergie ne donnent pas le même taux réel. Les communiqués de juillet et d'octobre parlent d'une inflation « élevée ».</p></>,
      scene: p => <RealRateScene {...p} />, docs: [{ source: 'fomc-2026-07-29', block: 'b00041', label: 'Juillet : l\'inflation et l\'énergie' }, { source: 'fomc-2026-10-28', block: 'b00041', label: 'Octobre : « Inflation remains elevated »' }], minSnap: 'F1' },
    { id: 'curve', title: 'Ce que le marché a fait', sceneTitle: 'Treasuries 2 et 10 ans', sceneSub: 'Fais glisser la fenêtre pour mesurer les variations',
      story: () => <><p>Le 2 ans réagit aux décisions attendues de la Fed, le 10 ans davantage à l'inflation et aux primes de long terme. Mesure la variation le jour de la hausse, puis depuis juillet. Une hausse largement anticipée bouge peu le jour même : l'essentiel s'est souvent fait avant.</p></>,
      scene: p => <CurveScene {...p} />, docs: [], minSnap: 'F1' },
    { id: 'revisions', title: 'Les chiffres changent après coup', sceneTitle: 'Créations d\'emplois, selon la date de publication', sceneSub: 'Chaque couleur est un millésime',
      story: () => <><p>Les décisions se prennent sur des données provisoires. L'emploi salarié est révisé deux fois, puis une fois par an. Le Desk garde chaque millésime : on voit ce que le FOMC savait le jour de sa réunion, et ce que l'on sait aujourd'hui.</p></>,
      scene: p => <RevisionScene {...p} />, docs: [], minSnap: 'F1' },
    { id: 'link', title: 'Ce que la hausse ne dit pas', sceneTitle: 'Taux sans risque contre coût d\'un emprunteur', minSnap: 'O2',
      story: () => <><p>Il serait tentant de relier la hausse de la Fed au coût de financement des entreprises. Le lien n'est pas mécanique. Un emprunteur paie un Treasury de maturité comparable, qui reflète les anticipations de taux et une prime de terme, plus un spread qui reflète son propre crédit.</p><p>Pour Oracle en novembre, le Treasury de référence pèse la plus grande part du rendement, environ les deux tiers sur la tranche 2029 et 60 % sur la 2046. Le spread pèse le reste. Les deux comptent, mais ils ne réagissent pas aux mêmes nouvelles.</p></>,
      scene: p => <LinkScene {...p} />, docs: [{ source: 'orcl-fwp:primary', block: 'b00022', label: 'Oracle 2029 : Treasury de référence et spread' }] },
  ],
}
