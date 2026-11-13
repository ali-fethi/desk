// Explorateur de données du Desk : les séries qui éclairent un événement, cadrées sur lui, manipulables sans changer d'écran.
// Changer la période, ajouter ou retirer une série, lire les valeurs au survol, mesurer une variation entre deux dates (deux clics :
// le calcul s'affiche), calculer un écart entre deux taux. Aucune question imposée : des données et des outils, rien de plus.
// Les données sont celles du Desk (FRED, BCE), point-in-time : à droite du repère, ce qui a été publié après l'événement.
import { useEffect, useMemo, useRef, useState } from 'react'
import { get } from '../api'

type Obs = [string, number]
type S = { id: string; label: string; unit: string; observations: Obs[]; source?: string }
type Cat = { id: string; label: string; unit: string; source: string }

const COLORS = ['#F06A2A', '#1A1410', '#8C8077', '#B4440F', '#5C524A', '#D9561C']
const fr = (v: number, d = 2) => v.toLocaleString('fr-FR', { minimumFractionDigits: d, maximumFractionDigits: d })
const sg = (v: number, d = 2) => (v > 0 ? '+' : v < 0 ? '−' : '') + fr(Math.abs(v), d)
const day = (iso: string) => new Date(iso + 'T00:00:00').toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' })
const addDays = (iso: string, k: number) => { const d = new Date(iso + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + k); return d.toISOString().slice(0, 10) }
const today = () => new Date().toISOString().slice(0, 10)

const WINDOWS: { key: string; label: string; before: number; after: number }[] = [
  { key: 'ev', label: "Autour de l'événement", before: 45, after: 7 },
  { key: '3m', label: '3 mois', before: 92, after: 7 },
  { key: '1a', label: '1 an', before: 365, after: 7 },
  { key: '5a', label: '5 ans', before: 1826, after: 7 },
]

function delta(a: number, b: number, unit: string) {
  // un taux varie en points (et en points de base) ; un prix ou un indice, en pourcentage
  if (unit === '%') return { txt: `${sg((b - a) * 100, 0)} pb`, formula: `(${fr(b)} − ${fr(a)}) × 100 = ${sg((b - a) * 100, 0)} pb` }
  return { txt: `${sg((b / a - 1) * 100, 1)} %`, formula: `(${fr(b)} ÷ ${fr(a)} − 1) × 100 = ${sg((b / a - 1) * 100, 1)} %` }
}

type Ann = { date: string; texte: string }
export function Explorer({ series: initial, eventDate, onHeight, compact = false, before, after, annotations = [], measure, onState }: {
  series: string[]; eventDate: string; onHeight?: (h: number) => void; compact?: boolean
  before?: number; after?: number; annotations?: Ann[]; measure?: string[] | null; onState?: (s: any) => void
}) {
  // la période choisie par le rédacteur (« avant », « après ») devient la fenêtre « autour de l'événement »
  const custom = before ? { key: 'ev', label: "Autour de l'événement", before, after: after ?? 7 } : null
  const [win, setWin] = useState('ev')
  const [ids, setIds] = useState<string[]>(initial)
  const [data, setData] = useState<Record<string, S>>({})
  const [cat, setCat] = useState<Cat[]>([])
  const [err, setErr] = useState('')
  const [hx, setHx] = useState<number | null>(null)
  const [marks, setMarks] = useState<string[]>(measure && measure.length === 2 ? [...measure].sort() : [])
  const [spread, setSpread] = useState(false)
  const [overlay, setOverlay] = useState(false)   // par défaut, un panneau par série : chaque échelle rend lisible la période
  const rootRef = useRef<HTMLDivElement>(null)
  const [W, setW] = useState(0)
  const W_ = custom ? [custom, ...WINDOWS.slice(1)] : WINDOWS
  const w = W_.find(x => x.key === win)!
  const start = addDays(eventDate, -w.before), end = [addDays(eventDate, w.after), today()].sort()[0]

  useEffect(() => { get<Cat[]>('/api/live/catalog').then(setCat).catch(() => {}) }, [])
  useEffect(() => { onState?.({ periode: w.label, du: start, au: end, series: ids, mesure: marks.length === 2 ? { du: marks[0], au: marks[1] } : null, ecart_10a_2a: spread }) }, [win, ids.join(), marks.join(), spread])
  useEffect(() => {
    setErr('')
    Promise.all(ids.map(id => get<S>(`/api/live/series/${encodeURIComponent(id)}`, { start, end }).then(r => [id, r] as [string, S])))
      .then(r => setData(Object.fromEntries(r))).catch(e => setErr(String(e)))
  }, [ids.join(','), start, end])
  useEffect(() => {
    if (!rootRef.current) return
    const ro = new ResizeObserver(() => { setW(rootRef.current!.clientWidth); onHeight?.(rootRef.current!.getBoundingClientRect().height) })
    ro.observe(rootRef.current)
    return () => ro.disconnect()
  }, [onHeight])

  const shown = ids.map(id => data[id]).filter(Boolean)
  const canSpread = ids.includes('DGS10') && ids.includes('DGS2')
  const derived: S | null = useMemo(() => {
    if (!spread || !data.DGS10 || !data.DGS2) return null
    const m = new Map(data.DGS2.observations)
    return { id: 'calc', label: 'Écart 10 ans − 2 ans (calculé par le Desk)', unit: '%', observations: data.DGS10.observations.filter(o => m.has(o[0])).map(o => [o[0], +(o[1] - (m.get(o[0]) as number)).toFixed(4)] as Obs) }
  }, [spread, data])
  const all = derived ? [...shown, derived] : shown
  // un panneau par série (échelle propre) ; « superposer » regroupe les séries de même unité (jamais deux unités sur un axe)
  const groups = useMemo(() => {
    if (!overlay) return all.map(s => [s.unit, [s]] as [string, S[]])
    const g: Record<string, S[]> = {}
    all.forEach(s => { (g[s.unit] ||= []).push(s) })
    return Object.entries(g)
  }, [all.map(s => s.id + s.observations.length).join(), overlay])

  const annIn = annotations.filter(a => a.date >= start && a.date <= end && a.date !== eventDate.slice(0, 10))
  const top = 18 + annIn.length * 13          // une ligne d'étiquette par annotation, au-dessus du premier panneau
  const H = (overlay ? (compact ? 200 : 260) : (compact ? 132 : 170)) + top - 18, m = { l: 52, r: 16, t: top, b: 22 }
  const pw = Math.max(120, W - m.l - m.r), ph = H - m.t - m.b
  const t0 = Date.parse(start), t1 = Date.parse(end)
  const X = (d: string) => m.l + ((Date.parse(d) - t0) / Math.max(1, t1 - t0)) * pw
  const dateAt = (x: number) => new Date(t0 + ((x - m.l) / pw) * (t1 - t0)).toISOString().slice(0, 10)
  const nearest = (s: S, d: string) => s.observations.reduce<Obs | null>((a, o) => (o[0] <= d ? o : a), null)
  const hd = hx == null ? null : dateAt(hx)
  const ev = eventDate.slice(0, 10)

  const onClick = (e: React.MouseEvent<SVGSVGElement>) => {
    const d = dateAt(e.clientX - e.currentTarget.getBoundingClientRect().left)
    setMarks(mk => (mk.length >= 2 ? [d] : [...mk, d].sort()))
  }

  return (
    <div ref={rootRef} className="dx">
      <div className="dx-bar">
        <div className="dx-seg" role="group" aria-label="Période">{W_.map(x => <button key={x.key} className={win === x.key ? 'on' : ''} aria-pressed={win === x.key} onClick={() => { setWin(x.key); setMarks([]) }}>{x.label}</button>)}</div>
        <div className="dx-chips">
          {ids.map((id, i) => <button key={id} className="dx-chip" onClick={() => setIds(ids.filter(x => x !== id))} title="Retirer cette série"><i style={{ background: COLORS[i % COLORS.length] }} />{data[id]?.label || id} <span aria-hidden>×</span></button>)}
          <select className="dx-add" value="" onChange={e => { if (e.target.value) setIds([...ids, e.target.value]) }} aria-label="Ajouter une série">
            <option value="">Ajouter une série…</option>
            {cat.filter(c => !ids.includes(c.id)).map(c => <option key={c.id} value={c.id}>{c.label} ({c.source})</option>)}
          </select>
          {all.length > 1 && <button className={`dx-chip${overlay ? ' on' : ''}`} onClick={() => setOverlay(!overlay)} aria-pressed={overlay}>Superposer</button>}
          {canSpread && <button className={`dx-chip${spread ? ' on' : ''}`} onClick={() => setSpread(!spread)} aria-pressed={spread}>Calculer l'écart 10 ans − 2 ans</button>}
        </div>
      </div>
      {err && <p className="dx-note">Séries indisponibles : {err}</p>}
      {!err && ids.length > 0 && !shown.length && <p className="dx-note">Chargement des données du Desk…</p>}
      {W > 0 && groups.map(([unit, ss]) => {
        const pts = ss.flatMap(s => s.observations.filter(o => o[0] >= start && o[0] <= end))
        if (!pts.length) return null
        let lo = Math.min(...pts.map(p => p[1])), hi = Math.max(...pts.map(p => p[1])); const pad = (hi - lo) * 0.1 || Math.abs(hi) * 0.02 || 1; lo -= pad; hi += pad
        const Y = (v: number) => m.t + (1 - (v - lo) / (hi - lo)) * ph
        const ticks = Array.from({ length: 4 }, (_, i) => lo + ((hi - lo) * (i + 0.5)) / 4)
        const dec = Math.abs(hi - lo) < 3 ? 2 : Math.abs(hi - lo) < 30 ? 1 : 0
        const xt = Array.from({ length: 5 }, (_, i) => new Date(t0 + ((t1 - t0) * i) / 4).toISOString().slice(0, 10))
        return (
          <div key={unit + ss.map(s => s.id).join()} className="dx-panel">
            {!overlay && <div className="dx-ptitle">{ss[0].label}</div>}
            <svg width={W} height={H} onMouseMove={e => setHx(e.clientX - e.currentTarget.getBoundingClientRect().left)} onMouseLeave={() => setHx(null)} onClick={onClick}
              role="img" aria-label={`Séries en ${unit} du ${day(start)} au ${day(end)}`}>
              {ticks.map(v => <g key={v}><line x1={m.l} x2={m.l + pw} y1={Y(v)} y2={Y(v)} className="dx-grid" /><text x={m.l - 6} y={Y(v) + 4} textAnchor="end" className="dx-tick">{fr(v, dec)}{unit === '%' ? ' %' : ''}</text></g>)}
              {xt.map((d, i) => <text key={d} x={X(d)} y={H - 6} textAnchor={i === 0 && X(d) < m.l + 30 ? 'start' : i === xt.length - 1 && X(d) > m.l + pw - 30 ? 'end' : 'middle'} className="dx-tick">{day(d)}</text>)}
              {ev >= start && ev <= end && <g><rect x={X(ev)} y={m.t} width={Math.max(0, m.l + pw - X(ev))} height={ph} className="dx-after" />
                <line x1={X(ev)} x2={X(ev)} y1={m.t} y2={m.t + ph} className="dx-event" /><text x={X(ev) > m.l + pw * 0.75 ? X(ev) - 5 : X(ev) + 5} y={m.t - 4} textAnchor={X(ev) > m.l + pw * 0.75 ? 'end' : 'start'} className="dx-evlab">l'événement, {day(ev)}</text></g>}
              {annIn.map((a, i) => <g key={a.date + i}>
                <line x1={X(a.date)} x2={X(a.date)} y1={ss === groups[0][1] ? 6 + i * 13 : m.t} y2={m.t + ph} className="dx-ann" />
                {ss === groups[0][1] && <text x={X(a.date) > m.l + pw * 0.6 ? X(a.date) - 4 : X(a.date) + 4} y={14 + i * 13} textAnchor={X(a.date) > m.l + pw * 0.6 ? 'end' : 'start'} className="dx-annlab">{a.texte}</text>}
              </g>)}
              {marks.map(d => <line key={d} x1={X(d)} x2={X(d)} y1={m.t} y2={m.t + ph} className="dx-mark" />)}
              {ss.map(s => { const i = s.id === 'calc' ? 5 : ids.indexOf(s.id); const o = s.observations.filter(o => o[0] >= start && o[0] <= end)
                return <path key={s.id} d={o.map((p, j) => `${j ? 'L' : 'M'}${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join('')} className="dx-line" style={{ stroke: COLORS[i % COLORS.length] }} strokeDasharray={s.id === 'calc' ? '4 3' : undefined} /> })}
              {hd && <line x1={X(hd)} x2={X(hd)} y1={m.t} y2={m.t + ph} className="dx-cursor" />}
              {hd && ss.map(s => { const o = nearest(s, hd); const i = s.id === 'calc' ? 5 : ids.indexOf(s.id); return o ? <circle key={s.id} cx={X(o[0])} cy={Y(o[1])} r={3.5} style={{ fill: COLORS[i % COLORS.length] }} /> : null })}
            </svg>
            {hd && <div className="dx-read" style={{ left: Math.min(Math.max(0, X(hd) + 12), W - 230) }}>{ss.map(s => { const o = nearest(s, hd); return o ? <div key={s.id}><b>{fr(o[1])}{unit === '%' ? ' %' : ''}</b> {s.label} <span>{day(o[0])}</span></div> : null })}</div>}
          </div>
        )
      })}
      {marks.length === 2 && <div className="dx-measure">
        <div className="dx-mhead">Du {day(marks[0])} au {day(marks[1])} <button className="dx-link" onClick={() => setMarks([])}>Effacer</button></div>
        {all.map(s => { const a = nearest(s, marks[0]), b = nearest(s, marks[1]); if (!a || !b) return null; const d = delta(a[1], b[1], s.unit)
          return <div key={s.id} className="dx-mrow"><span>{s.label}</span><b>{d.txt}</b><small>{fr(a[1])} le {day(a[0])} → {fr(b[1])} le {day(b[0])} ; calcul : {d.formula}</small></div> })}
      </div>}
      {shown.length > 0 && <p className="dx-note">{marks.length === 1 ? 'Clique un second point pour mesurer la variation.' : 'Deux clics sur la courbe mesurent une variation ; le calcul s’affiche.'} Données du Desk : {[...new Set(shown.map(s => s.source))].join(', ')}. À droite du repère : publié après l'événement.</p>}
    </div>
  )
}
