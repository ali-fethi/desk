// Briques communes aux deux prototypes. Elles s'appuient sur le moteur existant (API, faits, professeur, modèle).
import * as echarts from 'echarts'
import katex from 'katex'
import 'katex/dist/katex.min.css'
import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import type { Fact, Series } from '../api'
import { fmtDate, get, getFact, send } from '../api'
import { useDesk } from '../store'

export const fr = (v: number | null | undefined, d = 0) =>
  v == null || Number.isNaN(v) ? 'n/d' : v.toLocaleString('fr-FR', { minimumFractionDigits: d, maximumFractionDigits: d }).replace(/^-/, '−')  // signe moins typographique

// ---------- estimations : rien n'est montré avant d'avoir été deviné ----------
const revealed = new Set<string>(JSON.parse(sessionStorage.getItem('desk.revealed') || '[]'))
const subs = new Set<() => void>()
export function reveal(id: string) { revealed.add(id); try { sessionStorage.setItem('desk.revealed', JSON.stringify([...revealed])) } catch { /* indisponible */ } subs.forEach(f => f()) }
export function useRevealed(id: string) {
  const [v, setV] = useState(revealed.has(id))
  useEffect(() => { const f = () => setV(revealed.has(id)); subs.add(f); return () => { subs.delete(f) } }, [id])
  return v
}

const NAT: Record<string, string> = { original: 'Donnée originale', calculated: 'Donnée calculée', hypothesis: 'Hypothèse', interpretation: 'Interprétation', simulation: 'Simulation' }

// ---------- faits ----------
export function useFacts(ids: string[]) {
  const { prefs } = useDesk()
  const [m, setM] = useState<Record<string, Fact | null>>({})
  useEffect(() => {
    let live = true
    Promise.all(ids.map(id => getFact(prefs.snapshot, id).then(f => [id, f] as const))).then(r => live && setM(Object.fromEntries(r)))
    return () => { live = false }
  }, [ids.join(','), prefs.snapshot])
  return m
}

let labelsCache: Record<string, Promise<Record<string, any>>> = {}
export function useLabels() {
  const { prefs } = useDesk()
  const [l, setL] = useState<Record<string, any>>({})
  useEffect(() => { (labelsCache[prefs.snapshot] ||= get<Record<string, any>>('/api/labels', { as_of: prefs.snapshot })).then(setL) }, [prefs.snapshot])
  return l
}

// ---------- chiffre + signe de source discret ----------
export function Prov({ f }: { f: Fact }) {
  const { go, openDoc } = useDesk()
  const s = f.source
  return (
    <div>
      <div className="p-tiny" style={{ color: 'var(--c)' }}><span className={`p-dot p-nat-${f.nature}`} />{NAT[f.nature]}</div>
      <div style={{ marginTop: 4 }}>{f.label}</div>
      <div className="v">{fr(f.value, decimalsOf(f.value, f.unit))} {f.unit}</div>
      <dl>
        <dt>Source</dt><dd>{s ? (s.url ? <a href={s.url} target="_blank" rel="noreferrer">{s.title}</a> : s.title) : 'Calcul du Desk'}</dd>
        <dt>Définition</dt><dd>{f.definition}</dd>
        <dt>Période</dt><dd>{f.period}</dd>
        <dt>Publié</dt><dd>{fmtDate(f.published_at, f.published_precision === 'minute' || !f.published_precision)}</dd>
        <dt>Contrôle</dt><dd>{f.verification_label}</dd>
        {f.formula && <><dt>Calcul</dt><dd>{f.formula.replace(/[a-z]_[a-z0-9_]+/g, '…')}</dd></>}
      </dl>
      {f.quote && f.source_id !== 'xbrl-companyfacts' && <q>{f.quote}</q>}
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 10 }}>
        {f.source_id && f.block_id && (inNewUi()
          ? <a className="p-btn" href={`#/f/${f.id}`}>Voir le passage source</a>
          : <button className="p-btn" onClick={() => { openDoc(f.source_id!, f.block_id); go(`${location.hash.startsWith('#/b') ? '/b' : '/a'}/work?doc=${f.source_id}&b=${f.block_id}`) }}>Lire le passage dans le document</button>)}
        {inNewUi() && !f.source_id && f.formula && <a className="p-btn" href={`#/f/${f.id}`}>Voir le calcul</a>}
        {inNewUi() && <button className="p-btn" onClick={() => askDesk(`Que mesure exactement ce chiffre et comment l'interpréter ? « ${f.label} : ${fr(f.value, decimalsOf(f.value, f.unit))} ${f.unit} »`)}>Demander au professeur</button>}
      </div>
    </div>
  )
}

/** Nouvelle interface (atelier éditorial) : tout sauf les prototypes A/B et l'interface V0. */
export const inNewUi = () => { const h = location.hash; return !/^#\/(a|b|feed|e|doc|fact|series|workspace|dossiers?|memory|limits)(\/|\?|$)/.test(h) }
/** Question contextuelle envoyée au professeur depuis n'importe quel élément (chiffre, notion, passage). */
export const askDesk = (q: string, action?: string) => window.dispatchEvent(new CustomEvent('desk:ask', { detail: { q, action } }))

export const decimalsOf = (v: number, unit?: string) => (unit === 'M$' || unit === 'pb' || (unit === '$' && Math.abs(v) >= 10000) ? 0 : unit === '$' ? 2 : String(v).includes('.') ? Math.min(String(v).split('.')[1].length, 2) : 0)

export function N({ id, fact, unit, d, big }: { id?: string; fact?: Fact | null; unit?: string; d?: number; big?: boolean }) {
  const { prefs } = useDesk()
  const [f, setF] = useState<Fact | null | undefined>(fact ?? undefined)
  const [open, setOpen] = useState(false)
  const [pos, setPos] = useState({ x: 0, y: 0 })
  const [scope, setScope] = useState('p-root')
  const ref = useRef<HTMLButtonElement>(null)
  useEffect(() => { if (fact !== undefined) setF(fact); else if (id) getFact(prefs.snapshot, id).then(setF) }, [id, fact, prefs.snapshot])
  useEffect(() => {
    if (!open) return
    const c = () => setOpen(false)
    const k = (e: KeyboardEvent) => e.key === 'Escape' && c()
    setTimeout(() => window.addEventListener('mousedown', c), 0); window.addEventListener('keydown', k)
    return () => { window.removeEventListener('mousedown', c); window.removeEventListener('keydown', k) }
  }, [open])
  if (f === undefined) return <span className="p-muted">…</span>
  if (f === null) return <span className="p-muted" title="Pas encore publié à cette date">pas encore publié</span>
  const u = unit ?? f.unit
  const txt = fr(f.value, d ?? decimalsOf(f.value, f.unit))
  const uTxt = u ? (u === '%' ? '\u202f%' : `\u00a0${u}`) : ''
  return (
    <span className={`p-n p-nat-${f.nature}`} title={`${f.label} · valeur exacte : ${String(f.value).replace('.', ',')} ${f.unit}`}>
      {big ? <>{txt}{u && <small>{u === '%' ? '%' : ` ${u}`}</small>}</> : <>{txt}{uTxt}</>}
      <button ref={ref} className="p-mark" aria-label={`Source et définition : ${f.label}`}
        onMouseDown={e => e.stopPropagation()}
        onClick={() => {
          const r = ref.current!.getBoundingClientRect(), w = Math.min(360, innerWidth - 16)
          const below = innerHeight - r.bottom, above = r.top
          setPos({ x: Math.min(innerWidth - w - 8, Math.max(8, r.left - 20)), y: below >= 320 || below >= above ? r.bottom + 8 : -(innerHeight - r.top + 8), w, h: Math.max(below, above) - 16 } as any)
          setScope(ref.current!.closest('.d3') ? 'd3' : 'p-root')
          setOpen(o => !o)
        }} />
      {open && createPortal(
        <div className={scope} style={{ display: 'contents' }}>
          <div className="p-pop" style={{ left: pos.x, ...((pos as any).y >= 0 ? { top: (pos as any).y } : { bottom: -(pos as any).y }), width: (pos as any).w, maxHeight: (pos as any).h, overflow: 'auto' }} onMouseDown={e => e.stopPropagation()} role="dialog" aria-label={`Provenance : ${f.label}`}><Prov f={f} /></div>
        </div>, document.body)}
    </span>
  )
}

/** Texte riche : {{f:fait}} et {{s:SERIE:last|date}} deviennent des chiffres sourcés. */
export function Rich({ text }: { text: string }) {
  // les unités sont écrites dans le texte après le chiffre (« {{f:x}} M$ ») : le chiffre s'affiche donc sans unité
  return <>{text.split(/\n\n+/).map((p, i) => <p key={i}>{p.split(/(\{\{[fs]:[^}]+\}\})/g).map((x, k) => {
    const m = x.match(/^\{\{(f|s):([^}]+)\}\}$/)
    if (m) return <N key={k} id={m[1] === 'f' ? m[2] : `s:${m[2]}`} unit="" />
    return <Fragment key={k}>{x}</Fragment>
  })}</p>)}</>
}

export function Tex({ src, block }: { src: string; block?: boolean }) {
  const html = useMemo(() => katex.renderToString(src, { throwOnError: false, displayMode: !!block }), [src, block])
  return block ? <div className="eq" dangerouslySetInnerHTML={{ __html: html }} /> : <span dangerouslySetInnerHTML={{ __html: html }} />
}

// ---------- fraîcheur des données (l'instantané, montré comme une date) ----------
export function Fresh() {
  const { snap, meta, setPrefs } = useDesk()
  const [open, setOpen] = useState(false)
  if (!snap || !meta) return null
  return (
    <span className="p-fresh">
      Données connues au {fmtDate(snap.date)}, tout ce qui est postérieur est masqué
      <button onClick={() => setOpen(o => !o)}>changer de date</button>
      {open && <span style={{ display: 'inline-flex', gap: 6 }}>{meta.snapshots.map(s => (
        <button key={s.id} className={`p-chip ${s.id === snap.id ? 'on' : ''}`} style={{ textDecoration: 'none' }} onClick={() => { setPrefs({ snapshot: s.id }); setOpen(false) }}>{fmtDate(s.date)}</button>
      ))}</span>}
    </span>
  )
}

// ---------- laboratoire de taux : un curseur qui fait bouger prix et perte latente ----------
export interface LabState { shock: number; convexity: boolean; loss: number; lossPct: number; priceChgPct: number; equity: number }
const LAB_IDS = ['x_htm_amortized_cost', 'k_htm_fv', 'k_htm_duration', 'k_equity', 'c_htm_unrealized_loss']

export function priceChange(D: number, y: number, dyBp: number, withC: boolean) {
  // ΔP/P ≈ −D·Δy + ½·C·Δy², C du zéro-coupon de même duration modifiée (même formule que server/calc.py et le modèle)
  const dy = dyBp / 10000
  const C = (D * (D * (1 + y / 100) + 1)) / (1 + y / 100)
  return -D * dy + (withC ? 0.5 * C * dy * dy : 0)
}

export function RateLab({ onState, compact = false, guessId }: { onState?: (s: LabState) => void; compact?: boolean; guessId?: string }) {
  const known = useRevealed(guessId || '')
  const showRatio = !guessId || known
  const f = useFacts(LAB_IDS)
  const y2 = useFacts(['s:DGS2:last'])['s:DGS2:last']
  const y2a = useFacts(['s:DGS2:2021-12-31'])['s:DGS2:2021-12-31']
  const y2b = useFacts(['s:DGS2:2022-12-30'])['s:DGS2:2022-12-30']
  const [shock, setShock] = useState(0)
  const [withC, setWithC] = useState(true)
  const chart = useRef<HTMLDivElement>(null)
  const ok = LAB_IDS.every(k => f[k]) && y2
  const cost = f.x_htm_amortized_cost?.value ?? 0, fv = f.k_htm_fv?.value ?? 0, D = f.k_htm_duration?.value ?? 0, eq = f.k_equity?.value ?? 1, y = y2?.value ?? 4
  const newFv = fv * (1 + priceChange(D, y, shock, withC))
  const loss = cost - newFv
  const pct = (loss / eq) * 100
  useEffect(() => { if (ok) onState?.({ shock, convexity: withC, loss, lossPct: pct, priceChgPct: priceChange(D, y, shock, withC) * 100, equity: eq }) }, [shock, withC, ok])
  useEffect(() => {
    if (!chart.current || !ok) return
    const c = echarts.init(chart.current, undefined, { renderer: 'svg' })
    const css = (v: string) => getComputedStyle(chart.current!).getPropertyValue(v).trim()
    const xs = Array.from({ length: 71 }, (_, i) => -300 + i * 10)
    c.setOption({
      animation: false, grid: { left: 58, right: 16, top: 16, bottom: 34 },
      textStyle: { fontFamily: 'IBM Plex Sans', color: css('--ink-2') },
      xAxis: { type: 'value', min: -300, max: 400, name: 'choc supplémentaire (pb)', nameLocation: 'middle', nameGap: 24, nameTextStyle: { fontSize: 11 }, axisLabel: { fontSize: 11 }, splitLine: { show: false } },
      yAxis: { type: 'value', name: 'M$', nameTextStyle: { fontSize: 11 }, axisLabel: { fontSize: 11, formatter: (v: number) => (v / 1000).toLocaleString('fr-FR') + ' k' }, splitLine: { lineStyle: { color: css('--line-2') } } },
      tooltip: { trigger: 'axis', valueFormatter: (v: number) => fr(v) + ' M$' },
      series: [
        { name: 'Perte latente HTM', type: 'line', showSymbol: false, lineStyle: { width: 2, color: css('--ink') }, data: xs.map(x => [x, cost - fv * (1 + priceChange(D, y, x, withC))]),
          markLine: showRatio ? { symbol: 'none', silent: true, lineStyle: { color: css('--warn'), type: 'dashed' }, label: { formatter: 'capitaux propres', color: css('--warn'), fontSize: 11, position: 'insideStartTop' }, data: [{ yAxis: eq }] } : undefined,
          markPoint: { symbol: 'circle', symbolSize: 10, itemStyle: { color: showRatio && pct > 100 ? css('--warn') : css('--ink') }, label: { show: false }, data: [{ coord: [shock, loss] }] } },
      ],
    })
    return () => c.dispose()
  }, [shock, withC, ok, showRatio])
  if (!ok) return <div className="p-muted">Chargement…</div>
  const replay = y2a && y2b ? Math.round((y2b.value - y2a.value) * 100) : null
  return (
    <div>
      <div className="p-lab">
        <div>
          <div className="p-small p-muted">Si les taux montent encore de</div>
          <div className="readout">{shock > 0 ? '+' : ''}{shock} <small style={{ fontSize: 20 }}>pb</small></div>
          <input className="p-range" type="range" min={-300} max={400} step={5} value={shock} onChange={e => setShock(+e.target.value)} aria-label="Choc de taux supplémentaire en points de base" />
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 4 }}>
            <button className="p-chip" onClick={() => setShock(0)}>Bilan publié</button>
            {replay != null && <button className="p-chip" onClick={() => setShock(replay)} title="Le bilan publié intègre déjà la hausse de 2022 : ce choc ajoute une seconde année identique (variation du Treasury 2 ans entre fin 2021 et fin 2022)">Encore une année comme 2022 ({replay > 0 ? '+' : ''}{replay}{'\u00a0'}pb)</button>}
            <button className="p-chip" onClick={() => setShock(-200)}>Baisse de 200 pb</button>
          </div>
          <div style={{ marginTop: 18 }}>
            <div className="p-small p-muted">Perte latente sur le portefeuille HTM</div>
            <div className={`readout ${showRatio && pct > 100 ? 'bad' : ''}`}>{fr(loss / 1000, 1)} <small style={{ fontSize: 20 }}>Md$</small></div>
            {showRatio ? <>
              <div className="p-small" style={{ margin: '8px 0 6px' }}>soit <b className="p-num">{fr(pct, 0)}{'\u202f'}%</b> des capitaux propres (<N id="k_equity" />)</div>
              <div className="p-meter" aria-hidden><i className={pct > 100 ? 'over' : ''} style={{ width: `${Math.min(pct, 150) / 1.5}%` }} /><span className="p-meter-mark" style={{ left: `${100 / 1.5}%` }} /></div>
              <div className="p-tiny p-muted" style={{ marginTop: 4 }}>repère : 100 % des capitaux propres</div>
            </> : <div className="p-small p-muted" style={{ marginTop: 8 }}>Le rapport aux capitaux propres s'affiche une fois ton estimation faite.</div>}
          </div>
        </div>
        <div><div ref={chart} style={{ height: compact ? 220 : 280 }} role="img" aria-label="Perte latente HTM selon le choc de taux" /></div>
      </div>
      <div className="p-hyp" style={{ marginTop: 12 }}>
        <span className="p-sim">Simulation</span> · <b>Hypothèses</b> : choc parallèle et instantané appliqué à la juste valeur publiée (<N id="k_htm_fv" />) avec la duration publiée (<N id="k_htm_duration" />)
        {withC ? ' et une convexité de zéro-coupon équivalent, qui ignore la convexité négative des MBS' : ', duration seule'}. Ce n'est pas une prévision de marché.
        <label style={{ marginLeft: 10, whiteSpace: 'nowrap' }}><input type="checkbox" checked={withC} onChange={e => setWithC(e.target.checked)} /> avec convexité</label>
      </div>
    </div>
  )
}

// ---------- estimer avant de révéler ----------
export function Estimate({ q, id, min = 0, max = 150, unit = '%', onDone }: { q: string; id: string; min?: number; max?: number; unit?: string; onDone?: (g: number, v: number) => void }) {
  const fact = useFacts([id])[id]
  const [g, setG] = useState(Math.round((min + max) / 3))
  const known = useRevealed(id)
  const [shown, setShown] = useState(known)
  return (
    <div className="p-estimate">
      <div style={{ font: '500 18px/1.4 var(--serif)', marginBottom: 10 }}>{q}</div>
      {!shown ? (
        <div style={{ display: 'flex', gap: 16, alignItems: 'center', flexWrap: 'wrap' }}>
          <span className="guess">{g} {unit}</span>
          <input className="p-range" style={{ flex: 1, minWidth: 200 }} type="range" min={min} max={max} value={g} onChange={e => setG(+e.target.value)} aria-label="Ton estimation" />
          <button className="p-btn primary" onClick={() => { setShown(true); reveal(id); if (fact) onDone?.(g, fact.value) }}>Révéler</button>
          <button className="p-btn ghost" onClick={() => { setShown(true); reveal(id) }}>Passer</button>
        </div>
      ) : fact ? (
        <div className="p-reveal" style={{ display: 'flex', gap: 24, alignItems: 'baseline', flexWrap: 'wrap' }}>
          <span className="guess"><N fact={fact} d={1} /></span>
          <span className="p-muted">ton estimation : {g} {unit} · écart {fr(Math.abs(g - fact.value), 0)} point{Math.abs(g - fact.value) >= 2 ? 's' : ''}</span>
        </div>
      ) : <div className="p-muted">Pas encore publié à cette date.</div>}
    </div>
  )
}

// ---------- graphiques : une figure par unité (jamais deux unités incompatibles sur le même axe) ----------
export function SeriesByUnit({ ids, start }: { ids: string[]; start?: string }) {
  const { prefs, meta } = useDesk()
  const [data, setData] = useState<Series[]>([])
  const visible = ids.filter(s => !meta?.series.find(m => m.id === s)?.absent_in.includes(prefs.snapshot))
  useEffect(() => { Promise.all(visible.map(id => get<Series>(`/api/series/${id}`, { as_of: prefs.snapshot }))).then(setData) }, [visible.join(','), prefs.snapshot])
  const groups: Record<string, Series[]> = {}
  for (const s of data) (groups[s.meta.unit] ||= []).push(s)
  return <div style={{ display: 'grid', gap: 14 }}>{Object.entries(groups).map(([u, ss]) => <UnitChart key={u} unit={u} series={ss} start={start} />)}</div>
}

const UNIT_NAME: Record<string, string> = { '%': 'Taux, en %', 'M$': 'Montants, en millions de dollars', 'Md$': 'Montants, en milliards de dollars' }
function UnitChart({ unit, series, start }: { unit: string; series: Series[]; start?: string }) {
  const { snap } = useDesk()
  const el = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!el.current || !snap) return
    const c = echarts.init(el.current, undefined, { renderer: 'svg' })
    const css = (v: string) => getComputedStyle(el.current!).getPropertyValue(v).trim()
    const pal = [css('--ink'), css('--n-original'), css('--n-hypothesis'), css('--n-interpretation')]
    c.setOption({
      animation: false, textStyle: { fontFamily: 'IBM Plex Sans', color: css('--ink-2') }, grid: { left: 56, right: 14, top: 30, bottom: 26 },
      legend: { left: 0, top: 0, textStyle: { fontSize: 12, color: css('--ink-2') }, itemWidth: 14, itemHeight: 2 },
      tooltip: { trigger: 'axis', valueFormatter: (v: number) => fr(v, unit === '%' ? 2 : 0) + ' ' + unit },
      xAxis: { type: 'time', min: start, max: snap.date, axisLabel: { fontSize: 11, hideOverlap: true }, splitLine: { show: false } },
      yAxis: { type: 'value', scale: true, axisLabel: { fontSize: 11, formatter: (v: number) => unit === '%' ? v + ' %' : (v / 1000).toLocaleString('fr-FR') + ' k' }, splitLine: { lineStyle: { color: css('--line-2') } } },
      series: series.map((s, i) => ({ name: s.meta.label, type: 'line', showSymbol: false, step: s.meta.id.startsWith('DFEDTAR') ? 'end' : undefined,
        lineStyle: { width: 1.8, color: pal[i % 4] }, itemStyle: { color: pal[i % 4] }, data: s.obs.filter(o => !start || o.date >= start).map(o => [o.date, o.value]) })),
    })
    const ro = new ResizeObserver(() => c.resize()); ro.observe(el.current)
    return () => { ro.disconnect(); c.dispose() }
  }, [series, snap, start])
  return <div><div className="p-tiny p-muted">{UNIT_NAME[unit] || unit} · jusqu'au {snap && fmtDate(snap.date)}</div><div ref={el} style={{ height: 220 }} role="img" aria-label={series.map(s => s.meta.label).join(', ')} /></div>
}

// ---------- professeur ----------
export interface NumCheck { text: string; start: number; end: number; status: 'verified' | 'mismatch' | 'unattached' | 'unverified'; detail: string; metric?: string }
export interface Turn { id: string; question: string; answer: string; numbers: NumCheck[]; leaks: any[]; tools: any[]; suggestions: any[]; flags: any[]; useful?: boolean }

export const ACTIONS = [
  { k: 'Explique-moi', hint: 'De l\'intuition à la démonstration' },
  { k: 'Challenge-moi', hint: 'Il prend la position adverse' },
  { k: 'Fais-le avec moi', hint: 'Pas à pas, tu calcules d\'abord' },
]

export interface Live { question: string; status: string[]; text: string; rewriting?: boolean }

export function useProfessor(objects: () => any, eventId?: string | null) {
  const { prefs, model } = useDesk()
  const [turns, setTurns] = useState<Turn[]>([])
  const [base, setBase] = useState(-1)  // nombre d'échanges déjà présents au chargement
  const [live, setLive] = useState<Live | null>(null)
  const [err, setErr] = useState('')
  const abort = useRef<AbortController | null>(null)
  const stop = () => { abort.current?.abort(); abort.current = null; setLive(null); setErr('Réponse interrompue.') }
  useEffect(() => { get<{ turns: Turn[] }>('/api/professor/conversation', eventId ? { as_of: prefs.snapshot, event: eventId } : { as_of: prefs.snapshot }).then(r => { setTurns(r.turns); setBase(r.turns.length) }) }, [prefs.snapshot, eventId])
  async function ask(q: string, action?: string) {
    if (!q.trim() || live) return
    setErr('')
    const { modelForServer, withComputed } = await import('../model')
    const learning = action === 'Fais-le avec moi'
    const question = action ? `${action} : ${q}` : q
    const ctx = { snapshot: prefs.snapshot, event_id: eventId || undefined, mode: learning ? 'learning' : 'copilot', register: action === 'Challenge-moi' ? 'débat' : action === 'Explique-moi' ? 'approfondir' : 'auto',
      page: { route: location.hash, title: document.title }, objets_ouverts: objects(), model: model.length ? modelForServer(withComputed(model)) : null }
    let cur: Live = { question, status: ['Lit ta question et ce que tu as ouvert'], text: '' }
    setLive(cur)
    try {
      abort.current = new AbortController()
      const r = await fetch('/api/professor/ask_stream', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question, context: ctx }), signal: abort.current.signal })
      if (!r.ok || !r.body) throw new Error(`${r.status}`)
      const reader = r.body.getReader(); const dec = new TextDecoder(); let buf = ''
      for (;;) {
        const { value, done } = await reader.read()
        if (done) break
        buf += dec.decode(value, { stream: true })
        let i
        while ((i = buf.indexOf('\n\n')) >= 0) {
          const line = buf.slice(0, i).trim(); buf = buf.slice(i + 2)
          if (!line.startsWith('data: ')) continue
          const ev = JSON.parse(line.slice(6))
          if (ev.type === 'status') cur = { ...cur, status: [...cur.status, ev.text], text: '' }
          else if (ev.type === 'step') cur = { ...cur, text: '' }
          else if (ev.type === 'text') cur = { ...cur, text: cur.text + ev.delta }
          else if (ev.type === 'rewrite') cur = { ...cur, text: '', rewriting: true, status: [...cur.status, 'Réécrit sa réponse : un élément postérieur à la date des données a été détecté'] }
          else if (ev.type === 'done') { setTurns(t => [...t, ev.turn]); cur = null as any }
          else if (ev.type === 'error') { setErr(ev.error); cur = null as any }
          setLive(cur)
        }
      }
    } catch (e: any) { if (e.name !== 'AbortError') setErr(e.message) } finally { setLive(null); abort.current = null }
  }
  return { turns, ask, busy: !!live, live, err, setTurns, base, stop }
}

/** Le professeur au travail : ce qu'il consulte, puis son texte en direct (non encore contrôlé). */
export function LiveTurn({ live, onStop }: { live: Live; onStop?: () => void }) {
  return (
    <div className="p-turn p-live">
      <div className="q" style={{ display: 'flex', justifyContent: 'space-between', gap: 10 }}><span>{live.question}</span>{onStop && <button className="p-btn" onClick={onStop} style={{ flex: 'none' }}>Arrêter</button>}</div>
      <ol className="p-steps">{live.status.map((s, i) => <li key={i} className={i === live.status.length - 1 && !live.text ? 'now' : ''}>{s}</li>)}</ol>
      {live.text && <div className="a" style={{ whiteSpace: 'pre-wrap' }}>{live.text.replace(/\[[^\]]{1,160}\]/g, '')}<span className="p-caret" /></div>}
      {live.text && <div className="p-check">Contrôle des chiffres à la fin de la réponse…</div>}
    </div>
  )
}

/** Format français d'un nombre écrit par le professeur : virgule décimale, espaces des milliers, 2 décimales au plus. */
export function frNumberText(raw: string, value: number, decimals: number) {
  const m = raw.match(/^([-−–+]?\s?)([\d\s\u202f\u00a0,.]+)(.*)$/)
  if (!m || value == null) return raw
  const sign = /[-−–]/.test(m[1]) ? '−' : m[1].trim() === '+' ? '+' : ''
  const d = Math.min(decimals ?? 0, 2)
  const unit = m[3].trim()
  const u = !unit ? '' : unit === '%' ? '\u202f%' : `\u00a0${unit}`
  const trail = raw.match(/\s*$/)?.[0] || ''  // garder l'espace qui suivait le nombre dans le texte
  return sign + fr(Math.abs(value), d) + u + trail
}

/** Réponse du professeur : citations en appels discrets (libellés lisibles), chiffres contrôlés, alertes visibles seulement si besoin. */
export function Answer({ t }: { t: Turn }) {
  const labels = useLabels()
  const a = t.answer || ''
  const nums = [...(t.numbers || [])].sort((x, y) => x.start - y.start)
  const bad = nums.filter(n => n.status === 'mismatch' || n.status === 'unverified')
  const loose = nums.filter(n => n.status === 'unattached')
  let fn = 0
  const label = (k: string) => {
    const s = k.trim()
    if (labels[s]) return labels[s].label
    if (/^ev_[a-z0-9]+:fig\d+$/.test(s)) return 'Chiffre vérifié : citation exacte retrouvée dans la source de l\'événement'
    const ser = s.match(/^([A-Z0-9]{3,}) (\d{4}-\d{2}-\d{2})$/)
    if (ser) return `${labels[ser[1]]?.label || 'Série'} au ${fmtDate(ser[2])}`
    if (/calc/i.test(s)) return 'Calcul exécuté par le Desk (Python)'
    if (/^B\d+$/.test(s)) return `Cellule ${s} du modèle`
    return s
  }
  const inline = (raw: string, key: string) => raw.split(/(\*\*[^*]+\*\*|(?<![*\w])\*[^*\n]+\*(?!\*)|\[[^\[\]]{1,160}\])/g).map((p, i) => {
    if (!p) return null
    if (p.startsWith('**')) return <strong key={key + i}>{p.slice(2, -2)}</strong>
    if (/^\*[^*]/.test(p) && p.endsWith('*')) return <em key={key + i}>{p.slice(1, -1)}</em>
    const m = p.match(/^\[([^\[\]]+)\]$/)
    if (m && /[a-z]_[a-z0-9_]+|calc|[A-Z0-9]{3,} \d{4}|^B\d+$/.test(m[1])) {
      const parts = m[1].split(/[,;]\s*/)
      return <Fragment key={key + i}>{parts.map((x, k) => { fn++; return <button key={k} className="p-cite" title={label(x)} aria-label={`Source : ${label(x)}`} onClick={() => { const id = x.trim(); const ev = id.match(/^(ev_[a-z0-9]+):fig\d+$/); if (ev) { location.hash = `/e/${ev[1]}/source`; return } if (/^[a-z]_/.test(id)) location.hash = inNewUi() ? `/f/${id}` : `${location.hash.startsWith('#/b') ? '/b' : '/a'}/fact/${id}` }}>{fn}</button> })}</Fragment>
    }
    return <Fragment key={key + i}>{p}</Fragment>
  })
  // gras d'abord (il peut contenir des chiffres contrôlés), puis chiffres et appels de source
  const range = (s: number, e: number, key: string) => {
    const out: React.ReactNode[] = []
    const re = /\*\*([^*\n]+?)\*\*/g
    const seg = a.slice(s, e)
    let pos = 0, m: RegExpExecArray | null, k = 0
    while ((m = re.exec(seg))) {
      if (m.index > pos) out.push(<Fragment key={key + 'p' + k}>{rangeNums(s + pos, s + m.index, key + 'p' + k)}</Fragment>)
      out.push(<strong key={key + 'b' + k}>{rangeNums(s + m.index + 2, s + m.index + m[0].length - 2, key + 'b' + k)}</strong>)
      pos = m.index + m[0].length; k++
    }
    out.push(<Fragment key={key + 'p' + k}>{rangeNums(s + pos, e, key + 'p' + k)}</Fragment>)
    return out
  }
  // texte d'un intervalle [s, e) de la réponse, chiffres contrôlés compris (offsets du serveur)
  const rangeNums = (s: number, e: number, key: string) => {
    const out: React.ReactNode[] = []
    let pos = s
    nums.forEach((n, i) => {
      if (n.start < pos || n.end > e) return
      out.push(<Fragment key={key + 't' + i}>{inline(a.slice(pos, n.start), key + 't' + i)}</Fragment>)
      const raw = a.slice(n.start, n.end)
      const shown = frNumberText(raw, (n as any).value, (n as any).decimals)
      out.push(n.status === 'verified'
        ? <span key={key + 'n' + i} className="p-num" title={`${n.detail}${shown.trim() !== raw.trim() ? ` · valeur écrite : ${raw.trim()}` : ''}`}>{shown}</span>
        : <span key={key + 'n' + i} className={`p-numck ${n.status}`} title={n.detail}>{shown}</span>)
      pos = n.end
    })
    out.push(<Fragment key={key + 'end'}>{inline(a.slice(pos, e), key + 'end')}</Fragment>)
    return out
  }
  // blocs Markdown : titres, listes (imbriquées), tableaux, paragraphes
  type L = { s: number; e: number; text: string }
  const lines: L[] = []
  { let s = 0; for (const ln of a.split('\n')) { lines.push({ s, e: s + ln.length, text: ln }); s += ln.length + 1 } }
  const blocks: React.ReactNode[] = []
  let para: L[] = []
  const flush = () => {
    if (!para.length) return
    const p = para; para = []
    blocks.push(<p key={'p' + p[0].s}>{p.map((l, i) => <Fragment key={i}>{i > 0 && ' '}{range(l.s, l.e, 'p' + l.s)}</Fragment>)}</p>)
  }
  for (let i = 0; i < lines.length; i++) {
    const l = lines[i]
    const h = l.text.match(/^(#{1,4})\s+/)
    const b = l.text.match(/^(\s*)([-*•]|\d+[.)])\s+/)
    if (!l.text.trim()) { flush(); continue }
    if (h) { flush(); blocks.push(<h4 key={'h' + l.s}>{range(l.s + h[0].length, l.e, 'h' + l.s)}</h4>); continue }
    if (/^\s*\|/.test(l.text)) {
      flush()
      const rows: L[] = []
      while (i < lines.length && /^\s*\|/.test(lines[i].text)) { rows.push(lines[i]); i++ }
      i--
      const cells = (r: L) => { const out: [number, number][] = []; let st = r.s + r.text.indexOf('|') + 1; for (let j = st; j <= r.e; j++) { if (j === r.e || a[j] === '|') { if (j > st) out.push([st, j]); st = j + 1 } } return out }
      const body = rows.filter(r => !/^\s*\|?\s*:?-{2,}/.test(r.text.replace(/\|/g, '|')) || !/-{3}/.test(r.text))
      blocks.push(<table key={'t' + l.s} className="p-mdtable"><tbody>{body.map((r, ri) => <tr key={ri}>{cells(r).map(([cs, ce], ci) => ri === 0 ? <th key={ci}>{range(cs, ce, 'c' + cs)}</th> : <td key={ci}>{range(cs, ce, 'c' + cs)}</td>)}</tr>)}</tbody></table>)
      continue
    }
    if (b) {
      flush()
      const items: { lvl: number; s: number; e: number; ord: boolean }[] = []
      while (i < lines.length) {
        const m2 = lines[i].text.match(/^(\s*)([-*•]|\d+[.)])\s+/)
        if (!m2) break
        items.push({ lvl: Math.min(Math.floor(m2[1].length / 2), 3), s: lines[i].s + m2[0].length, e: lines[i].e, ord: /\d/.test(m2[2]) })
        i++
      }
      i--
      blocks.push(<ul key={'u' + l.s} className="p-mdlist">{items.map((it, ii) => <li key={ii} style={{ marginLeft: it.lvl * 18 }} className={it.lvl ? 'sub' : ''}>{range(it.s, it.e, 'li' + it.s)}</li>)}</ul>)
      continue
    }
    para.push(l)
  }
  flush()
  const tools = (t.tools || []) as any[]
  return (
    <>
      <div className="a">{blocks}</div>
      {tools.length > 0 && <details className="p-tools"><summary>Sources et calculs consultés ({tools.length})</summary><ul>{tools.map((x, i) => <li key={i}>{x.label || x.name}{x.error ? ' — erreur' : ''}</li>)}</ul></details>}
      {(bad.length > 0 || loose.length > 0) && (
        <div className={`p-check ${bad.length ? 'bad' : ''}`}>
          {bad.length > 0 && <>{bad.length} chiffre{bad.length > 1 ? 's' : ''} refusé{bad.length > 1 ? 's' : ''} par le contrôle : {bad.map(b => `« ${b.text} » (${b.detail})`).join(' ; ')}. </>}
          {loose.length > 0 && <>{loose.length} chiffre{loose.length > 1 ? 's' : ''} retrouvé{loose.length > 1 ? 's' : ''} mais non rattaché{loose.length > 1 ? 's' : ''} à une métrique (souligné{loose.length > 1 ? 's' : ''} en pointillé).</>}
        </div>
      )}
      {t.leaks?.length > 0 && <div className="p-warn" style={{ marginTop: 6 }}>La réponse mentionne {t.leaks.map((l: any) => `« ${l.text} »`).join(', ')}, postérieur à la date des données. À ignorer.</div>}
    </>
  )
}

export function Suggestions({ t, onAccept }: { t: Turn; onAccept: (s: any) => void }) {
  const { prefs } = useDesk()
  const [st, setSt] = useState<Record<string, string>>({})
  return <>{t.suggestions.map(s => {
    const status = st[s.id] || s.status
    return (
      <div key={s.id} className="p-card flat" style={{ marginTop: 10, borderColor: 'var(--n-hypothesis)' }}>
        <div className="p-small"><b>Proposition</b> · {s.label}</div>
        <div style={{ font: '600 20px var(--sans)', margin: '4px 0' }} className="p-num">{s.before.formula || fr(s.before.value, 2)} → {s.after.formula || fr(s.after.value, 2)}</div>
        <div className="p-small" style={{ color: 'var(--ink-2)' }}>{s.rationale}</div>
        {status === 'proposée' ? <div style={{ display: 'flex', gap: 8, marginTop: 8 }}>
          <button className="p-btn primary" onClick={async () => { await send('POST', '/api/professor/suggestion', { snapshot: prefs.snapshot, id: s.id, status: 'acceptée' }); setSt({ ...st, [s.id]: 'acceptée' }); onAccept(s) }}>Appliquer</button>
          <button className="p-btn" onClick={async () => { await send('POST', '/api/professor/suggestion', { snapshot: prefs.snapshot, id: s.id, status: 'refusée' }); setSt({ ...st, [s.id]: 'refusée' }) }}>Non merci</button>
        </div> : <div className="p-tiny p-muted" style={{ marginTop: 6 }}>{status === 'acceptée' ? 'Appliquée : la cellule devient une hypothèse.' : 'Écartée.'}</div>}
      </div>
    )
  })}{t.flags.map((f, i) => (
    <div key={i} className="p-card flat" style={{ marginTop: 10, borderStyle: 'dashed', borderColor: 'var(--n-interpretation)' }}>
      <div className="p-small"><b>À regarder</b>{f.cell ? ` · ligne ${f.cell.slice(1)} du modèle` : ''}</div>
      <div className="p-small" style={{ marginTop: 4 }}>{f.issue}</div>
      <div style={{ font: '500 15px/1.5 var(--serif)', marginTop: 6 }}>{f.question}</div>
    </div>
  ))}</>
}

export function Composer({ onSend, busy, placeholder, autoFocus }: { onSend: (q: string, action?: string) => void; busy: boolean; placeholder: string; autoFocus?: boolean }) {
  const [q, setQ] = useState('')
  const [action, setAction] = useState<string | undefined>()
  const [focus, setFocus] = useState(false)
  const { meta } = useDesk()
  const off = meta && !meta.professor.available
  // la façon de répondre ne s'affiche que quand on écrit : pas de rangée de boutons permanente
  return (
    <div onFocus={() => setFocus(true)} onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setFocus(false) }}>
      {(focus || action) && <div className="p-actions" style={{ marginBottom: 8 }}>
        <span className="p-tiny p-muted" style={{ alignSelf: 'center' }}>Façon de répondre :</span>
        {ACTIONS.map(a => <button key={a.k} className={`p-chip ${action === a.k ? 'on' : ''}`} title={a.hint} onClick={() => setAction(x => (x === a.k ? undefined : a.k))}>{a.k}</button>)}
      </div>}
      <div className="p-composer">
        <textarea rows={1} value={q} autoFocus={autoFocus} disabled={busy || !!off} placeholder={off ? 'Professeur indisponible : clé API absente' : placeholder}
          onChange={e => setQ(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); if (q.trim()) { onSend(q, action); setQ('') } } }} aria-label="Question au professeur" />
        <button className="p-btn primary" disabled={busy || !q.trim()} onClick={() => { onSend(q, action); setQ('') }}>Envoyer</button>
      </div>
    </div>
  )
}

/** Barre d'actions qui apparaît à la sélection d'un passage : on interroge le professeur sur ce passage précis. */
export function SelectionActions({ onAct, scope = '.p-sec' }: { onAct: (passage: string, action: string) => void; scope?: string }) {
  const [sel, setSel] = useState<{ text: string; x: number; y: number } | null>(null)
  useEffect(() => {
    const up = () => setTimeout(() => {
      const s = window.getSelection()
      const text = s?.toString().trim() || ''
      if (!s || text.length < 12 || !s.rangeCount) { setSel(null); return }
      const node = s.anchorNode?.parentElement
      if (!node?.closest(scope) || node.closest('input,textarea,.p-sheet')) { setSel(null); return }
      const r = s.getRangeAt(0).getBoundingClientRect()
      setSel({ text: text.slice(0, 600), x: Math.min(innerWidth - 330, Math.max(8, r.left + r.width / 2 - 160)), y: Math.max(8, r.top - 46) })
    }, 10)
    const down = (e: MouseEvent) => { if (!(e.target as HTMLElement).closest('.p-seltool')) setSel(null) }
    document.addEventListener('mouseup', up); document.addEventListener('keyup', up); document.addEventListener('mousedown', down)
    return () => { document.removeEventListener('mouseup', up); document.removeEventListener('keyup', up); document.removeEventListener('mousedown', down) }
  }, [scope])
  if (!sel) return null
  return (
    <div className="p-seltool" style={{ left: sel.x, top: sel.y }} role="toolbar" aria-label="Demander au professeur sur ce passage">
      {ACTIONS.map(a => <button key={a.k} title={a.hint} onClick={() => { onAct(sel.text, a.k); setSel(null); window.getSelection()?.removeAllRanges() }}>{a.k}</button>)}
    </div>
  )
}

export function HoverActions({ onAct }: { onAct: (action: string) => void }) {
  return <div className="p-hover-actions">{ACTIONS.map(a => <button key={a.k} className="p-chip" title={a.hint} onClick={() => onAct(a.k)}>{a.k}</button>)}</div>
}
