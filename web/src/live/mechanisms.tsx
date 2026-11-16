// Catalogue fermé de mécanismes : le serveur choisit un type et des paramètres validés, ce module les dessine.
// Aucun code n'est généré par le modèle. Les chiffres viennent des chiffres vérifiés de l'événement (index), les séries de FRED.
import { useEffect, useMemo, useRef, useState } from 'react'
import { get } from '../api'
import { Explorer } from '../design/Explorer'
import { fr } from '../proto/kit'
import { createContext, useContext } from 'react'
// modèles partagés avec l'article de Claude Design (JS pur, types dans models.d.ts)
import { impliedGrowth, scenarioValue, weighted, inverseState, inversePistes, inverseExplain, resultatsState, resultatsPistes, resultatsExplain,
  mixState, mixPistes, mixExplain, compPistes, compExplain, scenPistes, scenExplain, ipoPistes, ipoExplain } from './models.js'

// Valorisation calculée par le Desk pour l'événement (veille.cours.valuation), fournie par la page
export const ValoContext = createContext<any>(null)
import { analytics, price, type Bond } from '../desk3/bond'

export type Fig = { id: string; label: string; value: number; unit: string; period?: string; quote: string; raw?: string
  calc?: { op: string; formula: string; inputs: { label: string; value: number; unit: string; quote: string }[] } }
export type Mechanism = { type: string; params: any; why?: string }
const sg = (v: number, d = 1) => (Math.abs(v) < 0.5 * 10 ** -d ? fr(0, d) : (v > 0 ? '+' : '') + fr(v, d))
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v))
const unitTxt = (u: string) => (u === '%' ? ' %' : u ? ` ${u}` : '')
const rawDecimals = (raw?: string) => { const m = (raw || '').replace(/,(?=\d{3})/g, '').match(/[.,](\d+)/); return m ? Math.min(m[1].length, 3) : 0 }
// lisibilité : trois chiffres significatifs pour un montant (96,2 Md$ et non 96,221), un décimal au-delà de 10 % (17,9 %), un pour un multiple ;
// les taux sous 10 % gardent jusqu'à deux décimales (le point de base compte), un prix par action deux
export const readDec = (v: number, u: string, raw?: number) => {
  const a = Math.abs(v)
  if (/^(Md|M|k)[$€£]/.test(u || '')) return a >= 100 ? 0 : a >= 10 ? 1 : 2
  if (u === '%') return a >= 10 ? 1 : Math.min(raw ?? 2, 2)
  if (u === 'pb') return 0
  if (u === 'x') return 1
  if (['$', '€', '£'].includes(u)) return 2
  return Math.min(raw ?? 1, 1)
}
export const figTxt = (f: Fig, d?: number) => {
  // un compte d'actions ou un montant en unités se lit à l'échelle (825 M d'actions, 13,09 Md d'actions), jamais en neuf chiffres
  if (Math.abs(f.value) >= 1e6 && ['actions', '$', '€', ''].includes(f.unit)) {
    const k = Math.abs(f.value) >= 1e9 ? 1e9 : 1e6, sfx = k === 1e9 ? 'Md' : 'M'
    const v = fr(f.value / k, Math.abs(f.value / k) >= 100 ? 0 : 2)
    return f.unit === 'actions' ? `${v} ${sfx} d'actions` : `${v} ${sfx}${f.unit ? ` ${f.unit}` : ''}`
  }
  const mm = /^M(.+)$/.exec(f.unit || '')   // 212 684 M$ se lit 212,7 Md$
  if (mm && ['$', '€', '£', '¥'].includes(mm[1]) && Math.abs(f.value) >= 10000) return `${fr(f.value / 1000, Math.abs(f.value) >= 100000 ? 1 : 2)} Md${mm[1]}`
  return `${fr(f.value, d ?? readDec(f.value, f.unit, f.raw ? rawDecimals(f.raw) : undefined))}${unitTxt(f.unit === 'autre' ? '' : f.unit)}`
}

function useWidth() {
  const ref = useRef<HTMLDivElement>(null)
  const [w, setW] = useState(0)
  useEffect(() => { const el = ref.current!; setW(el.clientWidth); const ro = new ResizeObserver(e => setW(Math.round(e[0].contentRect.width))); ro.observe(el); return () => ro.disconnect() }, [])
  return [ref, w] as const
}

/** Curseur maison : glisser, clic, flèches ; molette sans effet ; Début ou double-clic = valeur neutre. */
function Slider({ value, min, max, step, neutral = 0, onChange, label, fmt }: { value: number; min: number; max: number; step: number; neutral?: number; onChange: (v: number) => void; label: string; fmt: (v: number) => string }) {
  const ref = useRef<HTMLDivElement>(null)
  const [drag, setDrag] = useState(false)
  const pos = (value - min) / (max - min), zero = (neutral - min) / (max - min)
  const from = (x: number) => { const r = ref.current!.getBoundingClientRect(); const v = min + clamp((x - r.left) / r.width, 0, 1) * (max - min); onChange(Math.round(v / step) * step) }
  return (
    <div className="lv-slider">
      <span className="lv-slider-label">{label}</span>
      <div ref={ref} className="lv-track" role="slider" tabIndex={0} aria-label={label} aria-valuemin={min} aria-valuemax={max} aria-valuenow={value} aria-valuetext={fmt(value)}
        onKeyDown={e => { const s = e.shiftKey ? step * 5 : step; if (e.key === 'ArrowRight' || e.key === 'ArrowUp') { e.preventDefault(); onChange(clamp(value + s, min, max)) } else if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') { e.preventDefault(); onChange(clamp(value - s, min, max)) } else if (e.key === 'Home') { e.preventDefault(); onChange(neutral) } }}
        onPointerDown={e => { if (e.button) return; (e.currentTarget as Element).setPointerCapture(e.pointerId); setDrag(true); from(e.clientX) }}
        onPointerMove={e => { if (drag && e.buttons & 1) from(e.clientX); else if (drag) setDrag(false) }}
        onPointerUp={() => setDrag(false)} onLostPointerCapture={() => setDrag(false)} onDoubleClick={() => onChange(neutral)}>
        <i className="rail" /><i className="fill" style={{ left: `${Math.min(pos, zero) * 100}%`, width: `${Math.abs(pos - zero) * 100}%` }} /><i className="zero" style={{ left: `${zero * 100}%` }} /><i className="knob" style={{ left: `${pos * 100}%` }} />
      </div>
      <output className={value !== neutral ? 'on' : ''}>{fmt(value)}</output>
    </div>
  )
}

/** Courbes simples (une ou plusieurs séries), lecture au survol. */
function Lines({ series, height = 300, unit = '', yFmt }: { series: { name: string; pts: [string, number][]; cls?: string }[]; height?: number; unit?: string; yFmt?: (v: number) => string }) {
  const [ref, W] = useWidth()
  const [hx, setHx] = useState<number | null>(null)
  const all = series.flatMap(s => s.pts)
  if (!all.length) return <div ref={ref} className="lv-empty">Pas de données.</div>
  const m = { l: 48, r: 14, t: 12, b: 26 }, pw = Math.max(100, W - m.l - m.r), ph = height - m.t - m.b
  const t0 = Date.parse(all.reduce((a, b) => (a[0] < b[0] ? a : b))[0]), t1 = Date.parse(all.reduce((a, b) => (a[0] > b[0] ? a : b))[0])
  let lo = Math.min(...all.map(p => p[1])), hi = Math.max(...all.map(p => p[1])); const pad = (hi - lo) * 0.08 || 1; lo -= pad; hi += pad
  const X = (d: string) => m.l + ((Date.parse(d) - t0) / Math.max(1, t1 - t0)) * pw, Y = (v: number) => m.t + (1 - (v - lo) / (hi - lo)) * ph
  const ticks = Array.from({ length: 5 }, (_, i) => lo + ((hi - lo) * i) / 4)
  const years = [...new Set(all.map(p => p[0].slice(0, 4)))]; const every = Math.ceil(years.length / 6)
  const f = yFmt || ((v: number) => `${fr(v, Math.abs(hi - lo) < 10 ? 1 : 0)}${unitTxt(unit)}`)
  const near = hx == null ? null : series.map(s => s.pts.reduce((a, b) => (Math.abs(X(b[0]) - hx) < Math.abs(X(a[0]) - hx) ? b : a)))
  return (
    <div ref={ref} className="lv-lines">
      {W > 0 && <svg width={W} height={height} onMouseMove={e => setHx(e.clientX - (e.currentTarget as SVGElement).getBoundingClientRect().left)} onMouseLeave={() => setHx(null)}>
        {ticks.map(v => <g key={v}><line x1={m.l} x2={m.l + pw} y1={Y(v)} y2={Y(v)} className="grid" /><text x={m.l - 6} y={Y(v) + 4} textAnchor="end" className="tick">{f(v)}</text></g>)}
        {years.filter((_, i) => i % every === 0).map(y => <text key={y} x={X(`${y}-01-01`)} y={height - 6} textAnchor="middle" className="tick">{y}</text>)}
        {series.map((s, i) => <path key={s.name} className={`ln ${s.cls || `s${i}`}`} d={s.pts.map((p, j) => `${j ? 'L' : 'M'}${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join('')} />)}
        {near && <line x1={X(near[0][0])} x2={X(near[0][0])} y1={m.t} y2={m.t + ph} className="cursor" />}
        {near && near.map((p, i) => <circle key={i} cx={X(p[0])} cy={Y(p[1])} r={3.5} className={`pt ${series[i].cls || `s${i}`}`} />)}
      </svg>}
      {near && <div className="lv-read" style={{ left: clamp(X(near[0][0]) + 10, 0, W - 190) }}>{near.map((p, i) => <div key={i} className={series[i].cls || `s${i}`}><i />{series[i].name} <b>{f(p[1])}</b> <span>{p[0]}</span></div>)}</div>}
      {series.length > 1 && <div className="lv-legend">{series.map((s, i) => <span key={s.name} className={s.cls || `s${i}`}><i />{s.name}</span>)}</div>}
    </div>
  )
}

function useSeries(ids: string[], start = '2018-01-01', initial = false) {
  const [d, setD] = useState<Record<string, { label: string; observations: [string, number][] }>>({})
  const [err, setErr] = useState('')
  useEffect(() => { Promise.all(ids.map(id => get<any>(`/api/live/series/${id}`, { start, ...(initial ? { initial: '1' } : {}) }).then(r => [id, r]))).then(r => setD(Object.fromEntries(r))).catch(e => setErr(String(e))) }, [ids.join(','), start, initial])
  return { d, err }
}

// ---------------------------------------------------------------- mécanismes spécialisés
function addMonths(s: string, k: number) { const [y, m, d] = s.split('-').map(Number); const t = m - 1 + k; return `${y + Math.floor(t / 12)}-${String((((t % 12) + 12) % 12) + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}` }

function BondSensitivity({ figs, p, onState }: { figs: Fig[]; p: any; onState: (s: any) => void }) {
  const coupon = figs[p.coupon_fig].value, y0 = figs[p.yield_fig].value, maturity = p.maturity
  const settle = new Date().toISOString().slice(0, 10)
  let first = maturity; while (addMonths(first, -6) > settle) first = addMonths(first, -6)
  const b: Bond = { coupon, maturity, first, issue: settle, freq: 2 }
  const p0 = price(b, y0), a = analytics(b, y0)
  const [bp, setBp] = useState(0)
  useEffect(() => onState({ choc_pb: bp }), [bp])
  const pts: [string, number][] = []
  const curve = Array.from({ length: 121 }, (_, i) => { const s = -300 + i * 5; return [s, (price(b, y0 + s / 100) / p0 - 1) * 100] as [number, number] })
  const d = (price(b, y0 + bp / 100) / p0 - 1) * 100
  const [ref, W] = useWidth(); const H = 260, m = { l: 50, r: 16, t: 14, b: 28 }, pw = Math.max(100, W - m.l - m.r), ph = H - m.t - m.b
  const lo = Math.min(...curve.map(c => c[1])) - 2, hi = Math.max(...curve.map(c => c[1])) + 2
  const X = (s: number) => m.l + ((s + 300) / 600) * pw, Y = (v: number) => m.t + (1 - (v - lo) / (hi - lo)) * ph
  void pts
  return (
    <div className="lv-mech">
      {bp === 0
        ? <div className="lv-big"><span>Sensibilité : un choc de +100 pb ferait varier le prix de</span><b className="loss">{sg((price(b, y0 + 1) / p0 - 1) * 100, 1)} %</b>
            <small>duration modifiée {fr(a.dmod, 2)} ; déplace le curseur pour tester un autre choc</small></div>
        : <div className="lv-big"><span>Prix théorique pour un choc de {sg(bp, 0)} pb</span><b className={d < 0 ? 'loss' : d > 0 ? 'gain' : ''}>{sg(d, 1)} %</b>
            <small>duration modifiée {fr(a.dmod, 2)} : la pente seule annonce {sg(-a.dmod * bp / 100, 1)} %</small></div>}
      <div ref={ref}>{W > 0 && <svg width={W} height={H}>
        {[-300, -200, -100, 0, 100, 200, 300].map(s => <g key={s}><line x1={X(s)} x2={X(s)} y1={m.t} y2={m.t + ph} className={s ? 'grid' : 'zero'} /><text x={X(s)} y={H - 8} className="tick" textAnchor="middle">{s ? sg(s, 0) : '0'}</text></g>)}
        {[Math.ceil(lo / 10) * 10, 0, Math.floor(hi / 10) * 10].map(v => <g key={v}><line x1={m.l} x2={m.l + pw} y1={Y(v)} y2={Y(v)} className={v ? 'grid' : 'zero'} /><text x={m.l - 6} y={Y(v) + 4} textAnchor="end" className="tick">{sg(v, 0)} %</text></g>)}
        <line x1={X(-300)} y1={Y(a.dmod * 3)} x2={X(300)} y2={Y(-a.dmod * 3)} className="tan" />
        <path className="ln s0" d={curve.map((c, i) => `${i ? 'L' : 'M'}${X(c[0]).toFixed(1)},${Y(c[1]).toFixed(1)}`).join('')} />
        <line x1={X(bp)} x2={X(bp)} y1={m.t} y2={m.t + ph} className="cursor" />
        <circle cx={X(bp)} cy={Y(d)} r={6} className="pt s0" />
      </svg>}</div>
      <Slider label="Choc de taux" value={bp} min={-300} max={300} step={5} onChange={setBp} fmt={v => `${sg(v, 0)} pb`} />
      <p className="lv-note">Coupon {figTxt(figs[p.coupon_fig])}, rendement de départ {figTxt(figs[p.yield_fig])}, échéance {/^\d{4}-\d{2}-\d{2}$/.test(String(maturity)) ? new Date(String(maturity)).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' }) : maturity}. Prix recalculé sur l'échéancier semestriel 30/360 ; règlement supposé aujourd'hui ; options de remboursement ignorées. Pointillés : la pente seule.</p>
    </div>
  )
}

function TreasurySpread({ figs, p, onState }: { figs: Fig[]; p: any; onState: (s: any) => void }) {
  const tsy = figs[p.tsy_fig].value, sf = figs[p.spread_fig], spread = sf.unit === 'pb' ? sf.value / 100 : sf.value
  const [dT, setDT] = useState(0), [dS, setDS] = useState(0)
  useEffect(() => onState({ delta_treasury_pb: dT, delta_spread_pb: dS }), [dT, dS])
  const t1 = tsy + dT / 100, s1 = Math.max(0, spread + dS / 100), y = t1 + s1, max = Math.max(tsy + spread, 0.1) * 1.6
  const R: string = p.ref || 'Treasury'   // référence sans risque : Treasury pour le dollar, taux AAA de la zone euro pour l'euro…
  return (
    <div className="lv-mech">
      <div className="lv-big"><span>Rendement de l'émission</span><b>{fr(y, 2)} %</b><small>{dT || dS ? `contre ${fr(tsy + spread, 2)} % au départ` : `${R} + spread`}</small></div>
      <div className="lv-stack">
        <div className="seg tsy" style={{ width: `${(t1 / max) * 100}%` }}><span>{R} {fr(t1, 2)} %</span></div>
        <div className="seg spr" style={{ width: `${(s1 / max) * 100}%` }}><span>spread {fr(s1 * 100, 0)} pb</span></div>
      </div>
      <p className="lv-note">Part de la référence ({R}) : {fr((t1 / y) * 100, 0)} %. La référence bouge avec les anticipations de taux ; le spread, avec le risque de crédit, la liquidité et l'appétit des investisseurs.</p>
      <Slider label={R} value={dT} min={-150} max={150} step={5} onChange={setDT} fmt={v => `${sg(v, 0)} pb`} />
      <Slider label="Spread" value={dS} min={-100} max={200} step={5} onChange={setDS} fmt={v => `${sg(v, 0)} pb`} />
    </div>
  )
}

function CapexCfo({ figs, p, onState }: { figs: Fig[]; p: any; onState: (s: any) => void }) {
  const cx = figs[p.capex_fig], cf = figs[p.cfo_fig]
  const [g, setG] = useState(0)
  useEffect(() => onState({ hausse_capex_pct: g }), [g])
  const capex = Math.abs(cx.value) * (1 + g / 100), cfo = cf.value, max = Math.max(capex, cfo) * 1.1
  const cover = (cfo / capex) * 100
  return (
    <div className="lv-mech">
      <div className="lv-big"><span>Flux d'exploitation / investissements</span><b className={cover < 100 ? 'loss' : ''}>{fr(cover, 0)} %</b><small>{cover < 100 ? `il manque ${fr(capex - cfo, 1)}${unitTxt(cx.unit)} à financer` : `reste ${fr(cfo - capex, 1)}${unitTxt(cx.unit)} après investissements`}</small></div>
      <div className="lv-bars">
        <div><span>{cf.label}</span><i style={{ width: `${(cfo / max) * 100}%` }} className="b0" /><b>{figTxt(cf)}</b></div>
        <div><span>{cx.label}{g ? ` ${sg(g, 0)} %` : ''}</span><i style={{ width: `${(capex / max) * 100}%` }} className="b1" /><b>{fr(capex, 1)}{unitTxt(cx.unit)}</b></div>
      </div>
      <Slider label="Investissements" value={g} min={-50} max={100} step={5} onChange={setG} fmt={v => `${sg(v, 0)} %`} />
    </div>
  )
}

function Dilution({ figs, p, onState }: { figs: Fig[]; p: any; onState: (s: any) => void }) {
  const nf = figs[p.new_shares_fig], of = figs[p.shares_out_fig]
  const scale = (u: string) => (u === 'Md actions' ? 1e9 : u === 'M actions' ? 1e6 : 1)
  const n0 = nf.value * scale(nf.unit), o = of.value * scale(of.unit)
  const [k, setK] = useState(100)
  useEffect(() => onState({ emission_pct_de_l_annonce: k }), [k])
  const n = (n0 * k) / 100, keep = (o / (o + n)) * 100
  return (
    <div className="lv-mech">
      <div className="lv-big"><span>Part des actionnaires existants après émission</span><b className="loss">{fr(keep, 1)} %</b><small>dilution de {fr(100 - keep, 1)} point{100 - keep >= 2 ? 's' : ''}</small></div>
      <div className="lv-stack"><div className="seg tsy" style={{ width: `${keep}%` }}><span>existants</span></div><div className="seg spr" style={{ width: `${100 - keep}%` }}><span>nouvelles</span></div></div>
      <Slider label="Taille de l'émission (% de l'annonce)" value={k} min={0} max={200} step={5} neutral={100} onChange={setK} fmt={v => `${fr(v, 0)} %`} />
      <p className="lv-note">{nf.label} : {figTxt(nf)} ; {of.label} : {figTxt(of)}.</p>
    </div>
  )
}

function yoy(obs: [string, number][]) { const m = new Map(obs.map(o => [o[0], o[1]])); return obs.map(([d, v]) => { const p = m.get(`${Number(d.slice(0, 4)) - 1}${d.slice(4)}`); return p ? [d, (v / p - 1) * 100] as [string, number] : null }).filter(Boolean) as [string, number][] }

function RealRate() {
  const { d, err } = useSeries(['DFEDTARU', 'PCEPILFE'], '2016-01-01')
  if (err) return <div className="lv-empty">Séries indisponibles : {err}</div>
  if (!d.DFEDTARU || !d.PCEPILFE) return <div className="lv-empty">Chargement des séries FRED…</div>
  const infl = yoy(d.PCEPILFE.observations)
  const fed = new Map<string, number>(); d.DFEDTARU.observations.forEach(([dt, v]) => fed.set(dt.slice(0, 7), v))  // dernière valeur du mois
  const real = infl.map(([dt, v]) => (fed.has(dt.slice(0, 7)) ? [dt, fed.get(dt.slice(0, 7))! - v] as [string, number] : null)).filter(Boolean) as [string, number][]
  const last = real[real.length - 1]
  return (
    <div className="lv-mech">
      <div className="lv-big"><span>Taux réel (borne haute des fed funds − inflation PCE sous-jacente sur un an)</span><b>{fr(last[1], 2)} %</b><small>au {last[0]}</small></div>
      <Lines series={[{ name: 'Taux réel', pts: real, cls: 's0' }, { name: 'Inflation PCE sous-jacente', pts: infl, cls: 's1' }]} unit="%" />
      <p className="lv-note">Convention : borne haute en fin de mois moins inflation sur un an du mois ; ce n'est pas une mesure des anticipations. Source : FRED.</p>
    </div>
  )
}

function Revision({ p }: { p: any }) {
  const id = p.series[0]
  const { d: last } = useSeries([id], '2023-01-01')
  const { d: init } = useSeries([id], '2023-01-01', true)
  if (!last[id] || !init[id]) return <div className="lv-empty">Chargement des publications FRED / ALFRED…</div>
  return (
    <div className="lv-mech">
      <Lines series={[{ name: 'Première publication', pts: init[id].observations, cls: 's1' }, { name: 'Valeur actuelle', pts: last[id].observations, cls: 's0' }]} />
      <p className="lv-note">{last[id].label} : chaque point tel que publié la première fois, contre la valeur révisée connue aujourd'hui. Source : FRED/ALFRED.</p>
    </div>
  )
}

function SeriesChart({ p }: { p: any }) {
  // cadré sur l'événement (repère daté, quelques semaines), et manipulable : l'explorateur du Desk
  const ev = p.reperes?.[0]?.date || p.fin || new Date().toISOString().slice(0, 10)
  return <div className="lv-mech"><Explorer series={p.series} eventDate={ev} compact /></div>
}

function Comparison({ figs, p }: { figs: Fig[]; p: any }) {
  const items = p.items.map((i: any) => ({ label: i.label, f: figs[i.fig] }))
  const max = Math.max(...items.map((i: any) => Math.abs(i.f.value))) || 1
  return <div className="lv-mech"><div className="lv-bars">{items.map((i: any) => <div key={i.label}><span>{i.label}</span><i style={{ width: `${(Math.abs(i.f.value) / max) * 100}%` }} className={i.f.value < 0 ? 'b1' : 'b0'} /><b>{figTxt(i.f)}</b></div>)}</div></div>
}

function Timeline({ p }: { p: any }) {
  const ev = p.events as { date: string; label: string }[]
  return <div className="lv-mech"><ol className="lv-timeline">{ev.map(e => <li key={e.date + e.label}><time>{e.date}</time><span>{e.label}</span></li>)}</ol></div>
}

function Scenario({ figs, p, onState }: { figs: Fig[]; p: any; onState: (s: any) => void }) {
  const base = figs[p.base_fig]
  const [i, setI] = useState(0)
  useEffect(() => onState({ scenario: p.scenarios[i]?.label }), [i])
  const vals = [{ label: 'Valeur publiée', v: base.value }, ...p.scenarios.map((s: any) => ({ label: s.label, v: base.value * (1 + s.pct / 100), pct: s.pct }))]
  const max = Math.max(...vals.map(v => Math.abs(v.v))) || 1
  return (
    <div className="lv-mech">
      <div className="lv-bars">{vals.map((v, j) => <div key={v.label} className={j - 1 === i ? 'on' : ''} onMouseEnter={() => j && setI(j - 1)}><span>{v.label}{v.pct != null ? ` (${sg(v.pct, 0)} %)` : ''}</span><i style={{ width: `${(Math.abs(v.v) / max) * 100}%` }} className={j ? 'b2' : 'b0'} /><b>{fr(v.v, 1)}{unitTxt(base.unit)}</b></div>)}</div>
      <p className="lv-note">Hypothèses, pas des prévisions : variantes appliquées à {base.label.toLowerCase()}.</p>
    </div>
  )
}

// ---------------------------------------------------------------- contrôle : participation et seuils du droit français
const SEUILS = [
  { v: 50, nom: 'Majorité', effet: "décide seul en assemblée générale ordinaire (comptes, dividende, administrateurs)" },
  { v: 100 * 2 / 3, nom: 'Deux tiers', effet: "décide seul en assemblée extraordinaire (statuts, augmentations de capital, fusions)" },
  { v: 90, nom: '90 %', effet: "retrait obligatoire possible : à l'issue de l'offre, si les minoritaires ne détiennent pas plus de 10 % du capital et des droits de vote, l'initiateur peut le demander dans les trois mois suivant la clôture, à un prix au moins égal à celui de l'offre (C. mon. fin., art. L. 433-4 ; RG AMF, art. 237-1)" },
]
function Controle({ figs, p, onState }: { figs: Fig[]; p: any; onState: (s: any) => void }) {
  const d0 = figs[p.detention_fig].value
  const [t, setT] = useState(0)                         // part des titres restants apportés
  const stake = d0 + ((100 - d0) * t) / 100, rest = 100 - stake   // part non détenue par l'acquéreur (ce n'est pas le flottant)
  const need90 = d0 < 90 ? ((90 - d0) / (100 - d0)) * 100 : 0
  useEffect(() => onState({ part_des_titres_non_detenus_apportes_pct: t, participation_resultante_pct: +stake.toFixed(2), part_non_detenue_pct: +rest.toFixed(2) }), [t])
  const crossed = SEUILS.filter(x => stake >= x.v - 1e-9)
  return (
    <div className="lv-mech">
      <div className="lv-big"><span>Participation de l'acquéreur</span><b>{fr(stake, 1)} %</b>
        <small>{t ? `si ${fr(t, 0)} % des titres non détenus sont apportés ; resteraient ${fr(rest, 1)} % hors de ses mains` : `aujourd'hui ; ${fr(rest, 1)} % du capital ne lui appartient pas`}</small></div>
      <div className="mk-ctrl">
        <div className="mk-ctrl-bar"><i className="now" style={{ width: `${d0}%` }} /><i className="add" style={{ left: `${d0}%`, width: `${stake - d0}%` }} />
          {SEUILS.map(x => <span key={x.nom} className={`mk-tick${stake >= x.v - 1e-9 ? ' on' : ''}`} style={{ left: `${x.v}%` }}><em>{x.nom}</em></span>)}</div>
      </div>
      <Slider label="Part des titres non détenus qui serait apportée à l'offre" value={t} min={0} max={100} step={1} onChange={setT} fmt={v => `${fr(v, 0)} %`} />
      <ul className="mk-list">{SEUILS.map(x => <li key={x.nom} className={stake >= x.v - 1e-9 ? 'on' : ''}><b>{x.nom}</b> {x.effet}{stake >= x.v - 1e-9 ? ' : franchi.' : '.'}</li>)}</ul>
      {d0 < 90 && <p className="lv-note">Pour atteindre 90 %, il faudrait que {fr(need90, 0)} % des titres qu'il ne détient pas encore soient apportés (calcul : (90 − {fr(d0, 1)}) ÷ (100 − {fr(d0, 1)})). Ces titres ne sont pas tous du flottant : d'autres actionnaires de référence, l'autodétention ou les dirigeants peuvent en détenir une partie. Hypothèses : mêmes proportions en capital et en droits de vote ; titres donnant accès au capital (convertibles) non pris en compte.</p>}
      {crossed.length === 0 && null}
    </div>
  )
}

// ---------------------------------------------------------------- introduction en Bourse : ce que le prix implique
const scaleOf = (u: string) => (u.startsWith('Md') ? 1e9 : u.startsWith('M') ? 1e6 : u.startsWith('k') ? 1e3 : 1)
const big = (v: number) => (Math.abs(v) >= 1e9 ? `${fr(v / 1e9, Math.abs(v) >= 1e11 ? 0 : 1)} Md` : `${fr(v / 1e6, 0)} M`)   // 3 925 Md plutôt que « 3,92 billion »
function Ipo({ figs, p, onState }: { figs: Fig[]; p: any; onState: (s: any) => void }) {
  const lo = figs[p.prix_bas_fig].value, hi = figs[p.prix_haut_fig].value, cur = figs[p.prix_bas_fig].unit.replace(/^[kM]d?/, '') || '$'
  const S = figs[p.actions_apres_fig].value * scaleOf(figs[p.actions_apres_fig].unit)
  const O = p.actions_offertes_fig != null ? figs[p.actions_offertes_fig].value * scaleOf(figs[p.actions_offertes_fig].unit) : null
  const R = p.revenu_fig != null ? figs[p.revenu_fig] : null
  const Rv = R ? R.value * scaleOf(R.unit) : null
  const mid = (lo + hi) / 2
  const [own, setPx] = useState(mid)
  const F = { lo, hi, shares: S, rev: Rv }
  const pistes = ipoPistes(F)
  const [act, setAct] = useState<number | null>(null)
  const px = act != null ? pistes[act].set.px : own
  const cap = S * px
  useEffect(() => onState({ prix_par_action: px, capitalisation: cap }), [px])
  const pos = (v: number) => ((v - lo * 0.8) / (hi * 1.3 - lo * 0.8)) * 100
  return (
    <div className="lv-mech">
      <div className="lv-big"><span>Capitalisation implicite à {fr(px, 2)} {cur} par action</span><b>{big(cap)} {cur}</b>
        <small>{fr(S / 1e6, 0)} M actions en circulation après l'opération × prix{px < lo ? ' — sous la fourchette' : px > hi ? ' — au-dessus de la fourchette' : ' — dans la fourchette'}</small></div>
      <div className="mk-range"><i style={{ left: `${pos(lo)}%`, width: `${pos(hi) - pos(lo)}%` }} /><b style={{ left: `${pos(px)}%` }} />
        <span style={{ left: `${pos(lo)}%` }}>{fr(lo, 0)}</span><span style={{ left: `${pos(hi)}%` }}>{fr(hi, 0)}</span></div>
      <Pistes items={pistes} active={act} onPick={setAct} onReset={() => { setAct(null); setPx(mid) }} />
      <Explication e={act != null ? ipoExplain(F, { px }) : null} />
      <Regler><Slider label="Prix d'introduction" value={own} min={+(lo * 0.8).toFixed(2)} max={+(hi * 1.3).toFixed(2)} step={0.5} neutral={mid} onChange={v => { setAct(null); setPx(v) }} fmt={v => `${fr(v, 2)} ${cur}`} /></Regler>
      <div className="mk-grid">
        {O != null && <div><span>Valeur des actions offertes</span><b>{big(O * px)} {cur}</b><small>{fr(O / 1e6, 0)} M actions × prix</small></div>}
        {Rv != null && <div><span>Capitalisation ÷ {R!.label.toLowerCase()}</span><b>{fr(cap / Rv, 1)} x</b><small>multiple de capitalisation, pas de valeur d'entreprise (trésorerie et dette non retranchées)</small></div>}
        {Math.abs(px - mid) > 1e-9 && <div><span>Écart au milieu de la fourchette</span><b>{sg(((px / mid) - 1) * 100, 1)} %</b><small>{big(cap - S * mid)} {cur} de capitalisation</small></div>}
      </div>
    </div>
  )
}

const cur = (u: string) => u.replace(/^(Md|M|k)/, '') || '$'

// Transaction : le multiple payé selon le prix, et ce que les synergies changent (un banquier ajuste le prix ou les synergies, et lit le multiple)
function Transaction({ figs, p, onState }: { figs: Fig[]; p: any; onState: (s: any) => void }) {
  const P = figs[p.prix_fig], A = figs[p.agregat_fig], Sy = p.synergies_fig != null ? figs[p.synergies_fig] : null
  const ND = p.dette_nette_fig != null ? figs[p.dette_nette_fig] : null
  const c = cur(P.unit), p0 = P.value * scaleOf(P.unit), a = A.value * scaleOf(A.unit)
  const s0 = Sy ? Sy.value * scaleOf(Sy.unit) : 0, nd = ND ? ND.value * scaleOf(ND.unit) : 0
  const [k, setK] = useState(100)        // prix en % du prix annoncé
  const [r, setR] = useState(100)        // synergies réalisées en % de l'annonce
  const price = p0 * k / 100
  const ev = p.base === 'titres' ? price + nd : price
  const evKnown = p.base !== 'titres' || ND != null
  const mult = ev / a, multS = ev / (a + s0 * r / 100)
  useEffect(() => onState({ prix_pct_annonce: k, synergies_pct: r, multiple: mult, multiple_synergies: Sy ? multS : null }), [k, r])
  const agr = A.label.charAt(0).toLowerCase() + A.label.slice(1)
  return (
    <div className="lv-mech">
      <div className="lv-big"><span>{evKnown ? 'Valeur d\'entreprise' : 'Valeur des titres'} ÷ {agr}{k !== 100 ? `, au prix ajusté (${sg(k - 100, 0)} %)` : ', au prix annoncé'}</span>
        <b>{fr(mult, 1)} x</b><small>{big(ev)}{c} payés{p.base === 'titres' && ND ? ` (titres ${big(price)}${c} + dette nette ${big(nd)}${c})` : ''} pour {big(a)}{c} de {agr}{!evKnown ? ' ; dette nette de la cible inconnue : multiple sur la valeur des titres' : ''}</small></div>
      <Slider label="Prix payé, en % du prix annoncé" value={k} min={70} max={130} step={1} neutral={100} onChange={setK} fmt={v => `${fr(v, 0)} %`} />
      {Sy && <Slider label="Synergies réalisées, en % de l'annonce" value={r} min={0} max={150} step={5} neutral={100} onChange={setR} fmt={v => `${fr(v, 0)} %`} />}
      <div className="mk-grid">
        {Sy && <div><span>Multiple synergies comprises</span><b>{fr(multS, 1)} x</b><small>{agr} + {big(s0 * r / 100)}{c} de synergies annuelles</small></div>}
        {Sy && <div><span>Synergies pour revenir à {fr(mult * 0.8, 1)} x</span><b>{big(Math.max(0, ev / (mult * 0.8) - a))}{c}</b><small>montant annuel qui ramènerait le multiple 20 % plus bas</small></div>}
        {k !== 100 && <div><span>Écart de prix</span><b>{sg((k - 100) * p0 / 100 / 1e9, 1)} Md{c}</b><small>par rapport au prix annoncé</small></div>}
      </div>
      <p className="lv-note">Multiple calculé sur les chiffres vérifiés de la page ; il ne dit pas si le prix est juste : il se compare aux transactions et sociétés comparables, et aux synergies qu'il faut croire pour le justifier.</p>
    </div>
  )
}

// ---------------------------------------------------------------- parcours guidé commun : une piste, une manipulation, une explication
// Les pistes et les explications sont calculées (models.js) : aucun chiffre n'est écrit par un modèle de langage.
type Expl = { demontre: string; implique: string; limite: string } | null
function Pistes({ items, active, onPick, onReset }: { items: { q: string }[]; active: number | null; onPick: (i: number) => void; onReset: () => void }) {
  return (
    <div className="mk-pistes" role="group" aria-label="Pistes de raisonnement">
      {items.map((p, i) => <button key={p.q} className={active === i ? 'on' : ''} aria-pressed={active === i} onClick={() => onPick(i)}>{p.q}</button>)}
      {active != null && <button className="reset" onClick={onReset}>Revenir au cas publié</button>}
    </div>
  )
}
function Explication({ e }: { e: Expl }) {
  if (!e) return null
  return (
    <div className="mk-explain" aria-live="polite">
      <p><b>Ce que ça démontre.</b> {e.demontre}</p>
      <p><b>Ce que ça implique.</b> {e.implique}</p>
      <p><b>Limite.</b> {e.limite}</p>
    </div>
  )
}
function Regler({ children }: { children: any }) {
  return <details className="mk-fold"><summary>Régler toi-même</summary>{children}</details>
}
function Methode({ children }: { children: any }) {
  return <details className="mk-fold"><summary>Méthode et limites</summary><div className="lv-note">{children}</div></details>
}

// Résultats : effet volume et effet marge sur la variation du résultat
function Resultats({ figs, p, onState }: { figs: Fig[]; p: any; onState: (s: any) => void }) {
  const v = (i: number) => figs[i].value * scaleOf(figs[i].unit) / 1e9
  const c = cur(figs[p.ca_fig].unit)
  const F = { ca: v(p.ca_fig), ca0: v(p.ca_prec_fig), re: v(p.res_fig), re0: v(p.res_prec_fig) }
  const S = resultatsState(F)
  const res = figs[p.res_fig].label.replace(/,?\s*(du |de l'|de la |au )?\s*(T\d|trimestre|exercice|semestre|premier|deuxième|troisième|quatrième|FY\d).*$/i, '').trim()
  const lab = res.charAt(0).toLowerCase() + res.slice(1)
  const pistes = resultatsPistes(F, lab)
  const [act, setAct] = useState<number | null>(null)
  const [mh, setMh] = useState(+(S.m * 100).toFixed(1))
  const cfg = act != null ? pistes[act].set : null
  const e = cfg ? resultatsExplain(F, cfg, lab) : null
  const shown = cfg && cfg.mh != null ? cfg.mh * 100 : mh
  const reH = F.ca * shown / 100
  useEffect(() => onState({ piste: act != null ? pistes[act].q : null, marge_supposee_pct: shown, resultat_suppose: reH }), [act, mh])
  const max = Math.max(Math.abs(F.re0), Math.abs(F.re), Math.abs(S.vol), Math.abs(S.mar))
  const bar = (x: number) => `${Math.max(2, Math.abs(x) / max * 100)}%`
  const rows: [string, number, string][] = [[figs[p.res_prec_fig].label, F.re0, 'b0'], ['Effet volume (ventes, marge inchangée)', S.vol, S.vol >= 0 ? 'up' : 'dn'],
    ['Effet marge', S.mar, S.mar >= 0 ? 'up' : 'dn'], [figs[p.res_fig].label, F.re, 'b1']]
  return (
    <div className="lv-mech">
      <div className="mk-grid" style={{ marginTop: 0 }}>
        <div><span>Croissance du chiffre d'affaires</span><b>{sg((F.ca / F.ca0 - 1) * 100, 1)} %</b><small>{fr(F.ca0, 1)} → {fr(F.ca, 1)} Md{c}</small></div>
        <div><span>Marge ({lab})</span><b>{fr(S.m * 100, 1)} %</b><small>contre {fr(S.m0 * 100, 1)} % ({sg((S.m - S.m0) * 100, 1)} pt)</small></div>
        {cfg && !cfg.caZero && <div><span>Résultat à {fr(shown, 1)} % de marge</span><b>{fr(reH, 1)} Md{c}</b><small>{sg(reH - F.re, 1)} Md{c} par rapport au publié</small></div>}
      </div>
      <div className="mk-bridge">{rows.map(([l, x, k]) => <div key={l}><span>{l}</span><i className={k} style={{ width: bar(x) }} /><b>{k === 'up' ? '+' : x < 0 ? '−' : ''}{fr(Math.abs(x), 1)} Md{c}</b></div>)}</div>
      <Pistes items={pistes} active={act} onPick={setAct} onReset={() => setAct(null)} />
      <Explication e={e} />
      <Regler><Slider label="Marge supposée" value={mh} min={+Math.max(0, S.m0 * 100 - 10).toFixed(1)} max={+(S.m * 100 + 10).toFixed(1)} step={0.5} neutral={+(S.m * 100).toFixed(1)} onChange={x => { setAct(null); setMh(x) }} fmt={x => `${fr(x, 1)} %`} />
        {act == null && Math.abs(mh - S.m * 100) > 0.05 && <p className="lv-note">À {fr(mh, 1)} % de marge, le résultat serait de {fr(F.ca * mh / 100, 1)} Md{c} ({sg(F.ca * mh / 100 - F.re, 1)} Md{c}).</p>}</Regler>
      <Methode>Effet volume : variation du chiffre d'affaires × marge de la période comparable. Effet marge : variation de la marge × chiffre d'affaires de la période. Leur somme est la variation du résultat. Chiffres publiés par la société ; une marge trimestrielle intègre des éléments ponctuels.</Methode>
    </div>
  )
}

// Modèle économique : d'où vient la croissance, où se fait la marge (effet mix et effet taux)
function ModeleEconomique({ figs, p, onState }: { figs: Fig[]; p: any; onState: (s: any) => void }) {
  const v = (i: number) => figs[i].value * scaleOf(figs[i].unit) / 1e9
  const c = cur(figs[p.segments[0].ca_fig].unit)
  const seg = p.segments.map((x: any) => ({ nom: x.nom, ca: v(x.ca_fig), ca0: v(x.ca_prec_fig), m: x.marge_fig != null ? figs[x.marge_fig].value / 100 : null, m0: x.marge_prec_fig != null ? figs[x.marge_prec_fig].value / 100 : null }))
  const S = mixState(seg), pistes = mixPistes(seg)
  const [act, setAct] = useState<number | null>(null)
  const e = act != null ? mixExplain(seg, pistes[act].set) : null
  useEffect(() => onState({ piste: act != null ? pistes[act].q : null }), [act])
  return (
    <div className="lv-mech">
      <table className="mk-comp"><thead><tr><th>Activité</th><th>Chiffre d'affaires</th><th>Croissance</th><th>Poids</th>{S.withM && <th>Marge</th>}</tr></thead>
        <tbody>{S.parts.map((x: any, i: number) => <tr key={x.nom}><td>{x.nom}</td><td>{fr(seg[i].ca0, 1)} → {fr(seg[i].ca, 1)} Md{c}</td><td>{sg(x.croissance * 100, 1)} %</td>
          <td>{fr(x.part0 * 100, 0)} → {fr(x.part * 100, 0)} %</td>{S.withM && <td>{fr(x.m0 * 100, 1)} → {fr(x.m * 100, 1)} %</td>}</tr>)}</tbody></table>
      <Pistes items={pistes} active={act} onPick={setAct} onReset={() => setAct(null)} />
      <Explication e={e} />
      <Methode>Contribution d'une activité à la croissance : sa variation de chiffre d'affaires ÷ chiffre d'affaires total de la période comparable. Effet mix : marge recalculée avec les poids de l'an dernier et les marges d'aujourd'hui ; effet taux : poids d'aujourd'hui, marges de l'an dernier. Montants et marges publiés par la société, dans son propre découpage.</Methode>
    </div>
  )
}

const md = (v: number) => `${fr(v, Math.abs(v) >= 100 ? 0 : 1)} Md$`
const pct = (v: number, d = 1) => `${fr(v * 100, d)} %`
function base(v: any) {
  const m0 = Math.round(v.ebitda / v.revenue * 1000) / 1000
  return { e0: v.ebitda / 1e9, ev0: v.ev / 1e9, netDebt: (v.ev - v.mcap) / 1e9, conv: v.conversion, m0, mult: v.ev / v.ebitda, cap: v.mcap / 1e9, ebitda: v.ebitda / 1e9 }
}

// Lecture inverse du multiple, flux intermédiaires compris
function LectureInverse({ onState }: { onState: (s: any) => void }) {
  const v = useContext(ValoContext)
  if (!(v && v.ev && v.ebitda && v.revenue && v.conversion)) return <p className="lv-note">Valorisation du Desk indisponible pour cette société.</p>
  return <LectureInverseBody B={base(v)} onState={onState} />
}
function LectureInverseBody({ B, onState }: { B: any; onState: (s: any) => void }) {
  const def = { n: 5, r: 0.10, exit: 12, conv: Math.round(B.conv * 100) / 100, mN: B.m0 }
  const pistes = inversePistes(B, def)
  const [act, setAct] = useState<number | null>(null)
  const [own, setOwn] = useState(def)
  const cfg = act != null ? { ...def, ...pistes[act].set } : own
  const st = inverseState(B, cfg)
  const e = act != null ? inverseExplain(B, def, cfg) : null
  const set = (k: string) => (x: number) => { setAct(null); setOwn({ ...own, [k]: x }) }
  useEffect(() => onState({ piste: act != null ? pistes[act].q : null, ...cfg, croissance_compatible: st.g }), [act, own])
  return (
    <div className="lv-mech">
      <div className="lv-big"><span>Croissance annuelle de l'EBITDA compatible avec la valeur d'entreprise ({md(B.ev0)})</span><b>{pct(st.g)}</b>
        <small>pendant {cfg.n} ans, sortie à {fr(cfg.exit, 1)}×, taux {fr(cfg.r * 100, 1)} %, conversion {fr(cfg.conv * 100, 0)} % : flux {fr(st.d.pvFlows, 0)} + sortie {fr(st.d.pvExit, 0)} Md$</small></div>
      <Pistes items={pistes} active={act} onPick={setAct} onReset={() => { setAct(null); setOwn(def) }} />
      <Explication e={e} />
      <Regler>
        <Slider label="Durée de forte croissance" value={cfg.n} min={2} max={10} step={1} neutral={def.n} onChange={set('n')} fmt={x => `${x} ans`} />
        <Slider label="Multiple de sortie" value={cfg.exit} min={6} max={30} step={0.5} neutral={def.exit} onChange={set('exit')} fmt={x => `${fr(x, 1)}×`} />
        <Slider label="Taux d'actualisation" value={cfg.r * 100} min={6} max={16} step={0.5} neutral={def.r * 100} onChange={x => set('r')(x / 100)} fmt={x => `${fr(x, 1)} %`} />
        <Slider label="Conversion en trésorerie" value={cfg.conv * 100} min={30} max={90} step={1} neutral={def.conv * 100} onChange={x => set('conv')(x / 100)} fmt={x => `${fr(x, 0)} % de l'EBITDA`} />
      </Regler>
      <Methode>La croissance qui égalise la valeur actuelle des flux disponibles (EBITDA × conversion en trésorerie, douze derniers mois) et de la valeur de sortie avec la valeur d'entreprise. Sans les flux intermédiaires, le même calcul donnerait {pct(st.gNo)} : il surestimerait la croissance nécessaire. Ce n'est pas la croissance « exigée par le marché » : le marché fixe le prix, pas ces hypothèses. Rachats d'actions et dilution ignorés.</Methode>
    </div>
  )
}

// Scénarios pondérés : même DCF, chaque risque compté une fois ; l'écart découle des réglages
function Scenarios({ p, onState }: { p: any; onState: (s: any) => void }) {
  const v = useContext(ValoContext)
  if (!(v && v.ev && v.ebitda && v.revenue && v.conversion)) return <p className="lv-note">Valorisation du Desk indisponible pour cette société.</p>
  return <ScenariosBody B={base(v)} p={p} onState={onState} />
}
function ScenariosBody({ B, p, onState }: { B: any; p: any; onState: (s: any) => void }) {
  const M = { e0: B.e0, ev0: B.ev0, n: 5, r: 0.10, exit: 12, conv: B.conv, m0: B.m0 }
  const g = impliedGrowth(M), base2 = { ...M, g, netDebt: B.netDebt }
  const pistes = scenPistes(p.scenarios)
  const [act, setAct] = useState<number | null>(null)
  const [own, setOwn] = useState<any[]>(p.scenarios)
  const apply = (sc: any[], set: any) => sc.map((x, i) => i === set.idx ? { ...x, ...Object.fromEntries(Object.entries(set).filter(([k]) => k !== 'idx')) } : x)
  const sc = act != null ? apply(p.scenarios, pistes[act].set) : own
  const calc = (list: any[]) => { const vals = list.map(x => scenarioValue(base2, { dg: x.dg / 100, m: B.m0 + x.dm / 100, prime: x.prime / 100 }).equity)
    const ci = list.findIndex(x => x.dg === 0 && x.dm === 0 && x.prime === 0); return { vals, wv: weighted(vals, list.map(x => x.w)), cont: vals[ci >= 0 ? ci : 0] } }
  const A = calc(p.scenarios), Z = calc(sc)
  const e = act != null ? scenExplain(A, Z, p.scenarios[pistes[act].set.idx].nom) : null
  const wsum = sc.reduce((a, x) => a + x.w, 0) || 1
  const set = (i: number, k: string) => (val: number) => { setAct(null); setOwn(own.map((x, j) => j === i ? { ...x, [k]: val } : x)) }
  useEffect(() => onState({ piste: act != null ? pistes[act].q : null, scenarios: sc.map((x, i) => ({ ...x, valeur: Z.vals[i] })), valeur_ponderee: Z.wv }), [act, own])
  return (
    <div className="lv-mech">
      <div className="mk-scen">{sc.map((x, i) => <div key={x.nom}><b>{x.nom}</b><p>{x.description}</p>
        <small>Croissance {sg(x.dg, 1)} pt par an, marge {sg(x.dm, 1)} pt, prime de taux +{fr(x.prime, 2)} pt ; probabilité {fr(100 * x.w / wsum, 0)} %</small>
        <div className="val"><b>{md(Z.vals[i])}</b><span>{Math.abs(Z.vals[i] - B.cap) < 1 ? '= capitalisation actuelle' : `${Z.vals[i] > B.cap ? '+' : '−'}${md(Math.abs(Z.vals[i] - B.cap))}`}</span></div>
        {x.invalide_si && <small><b>Invalidé si</b> {x.invalide_si}</small>}</div>)}</div>
      <div className="mk-grid"><div><span>Valeur pondérée, selon ces hypothèses</span><b>{md(Z.wv)}</b><small>écart avec la continuité : {md(Z.cont - Z.wv)}, qui découle des probabilités choisies, pas d'une valeur mesurée</small></div></div>
      <Pistes items={pistes} active={act} onPick={setAct} onReset={() => { setAct(null); setOwn(p.scenarios) }} />
      <Explication e={e} />
      <Regler>{own.map((x, i) => <div key={x.nom} className="mk-reg"><b>{x.nom}</b>
        <Slider label="Croissance vs continuité, par an" value={x.dg} min={-15} max={10} step={0.5} neutral={p.scenarios[i].dg} onChange={set(i, 'dg')} fmt={y => `${sg(y, 1)} pt`} />
        <Slider label="Marge d'EBITDA finale vs aujourd'hui" value={x.dm} min={-20} max={10} step={0.5} neutral={p.scenarios[i].dm} onChange={set(i, 'dm')} fmt={y => `${sg(y, 1)} pt`} />
        <Slider label="Prime ajoutée au taux" value={x.prime} min={0} max={6} step={0.25} neutral={p.scenarios[i].prime} onChange={set(i, 'prime')} fmt={y => `+${fr(y, 2)} pt`} />
        <Slider label="Probabilité" value={x.w} min={0} max={100} step={5} neutral={p.scenarios[i].w} onChange={set(i, 'w')} fmt={y => `${fr(y, 0)}`} /></div>)}</Regler>
      <Methode>Chaque valeur = flux disponibles actualisés sur 5 ans + sortie à 12× (taux 10 %), plus la trésorerie nette ; la continuité retient la croissance compatible avec le prix ({pct(g)} par an). La croissance et la marge portent l'exécution, la prime ajoutée au taux l'incertitude ; le multiple de sortie est commun, pour ne pas compter deux fois le même risque. Probabilités et écarts par défaut : hypothèses de la rédaction.</Methode>
    </div>
  )
}

// Comparables chiffrés : le multiple face aux pairs, et la valeur implicite à leur multiple
const nomLisible = (n: string) => (n === n.toUpperCase() ? n.toLowerCase().replace(/\b\w/g, c => c.toUpperCase()) : n).replace(/,?\s+(Inc|Corp|Corporation|Ltd|Plc)\.?$/i, '')
function Comparables({ p }: { p: any }) {
  const v = useContext(ValoContext)
  const D = (p.donnees || []).map((x: any) => ({ ...x, nom: nomLisible(x.nom) }))
  const self0 = v && v.ev && v.ebitda ? base(v) : null
  const pistes = compPistes(D)
  const [act, setAct] = useState<number | null>(null)
  const e = act != null ? compExplain(D, pistes[act].set, self0) : null
  return (
    <div className="lv-mech">
      <table className="mk-comp"><thead><tr><th>Société</th><th>VE/EBITDA</th><th>Croissance de l'EBITDA sur un an</th><th>Marge d'EBITDA</th><th>Conversion en trésorerie</th></tr></thead>
        <tbody>{D.map((x: any, i: number) => <tr key={x.nom} className={i === 0 ? 'self' : act != null && pistes[act].set.pair === x.nom ? 'pick' : ''}><td>{x.nom}</td><td>{x.ve_ebitda ? `${fr(x.ve_ebitda, 1)}×` : '—'}</td>
          <td>{x.croissance != null ? pct(x.croissance, 0) : '—'}</td><td>{x.marge != null ? pct(x.marge) : '—'}</td><td>{x.conversion != null ? pct(x.conversion, 0) : '—'}</td></tr>)}</tbody></table>
      <Pistes items={pistes} active={act} onPick={setAct} onReset={() => setAct(null)} />
      <Explication e={e} />
      <Methode>Multiples calculés par le Desk au cours de clôture du {D[0]?.seance} sur les comptes déposés (douze mois glissants quand ils existent) : VE = capitalisation + dette nette, EBITDA publié non retraité. Valeur implicite = multiple du pair × EBITDA de la société − dette nette. Une comparaison n'isole jamais un facteur seul : croissance, marge, risque et modèle économique se mêlent dans chaque multiple.</Methode>
    </div>
  )
}

// Précédent comparé : critère par critère, un précédent vérifié face au cas
function PrecedentCompare({ p }: { p: any }) {
  const [open, setOpen] = useState<number | null>(0)
  const V = p.verifie || {}
  return (
    <div className="lv-mech">
      <p className="lv-note">Précédent vérifié ({V.date}, source : {V.source}) : {V.fait}</p>
      <div className="mk-prec">{p.lignes.map((l: any, i: number) => <button key={l.critere} onClick={() => setOpen(open === i ? null : i)} className={open === i ? 'on' : ''}>
        <span>{l.critere}</span><span>{l.precedent}</span><span>{l.cas}</span>{open === i && <small>{l.pourquoi}</small>}</button>)}</div>
      {V.differences && <p className="lv-note"><b>Ce qui limite l'analogie.</b> {V.differences}</p>}
    </div>
  )
}

export function MechanismView({ m, figs, onState }: { m: Mechanism; figs: Fig[]; onState: (s: any) => void }) {
  const p = m.params
  switch (m.type) {
    case 'bond_sensitivity': return <BondSensitivity figs={figs} p={p} onState={onState} />
    case 'treasury_spread': return <TreasurySpread figs={figs} p={p} onState={onState} />
    case 'capex_vs_cfo': return <CapexCfo figs={figs} p={p} onState={onState} />
    case 'dilution': return <Dilution figs={figs} p={p} onState={onState} />
    case 'real_rate': return <RealRate />
    case 'data_revision': return <Revision p={p} />
    case 'series_chart': return <SeriesChart p={p} />
    case 'comparison': return <Comparison figs={figs} p={p} />
    case 'timeline': return <Timeline p={p} />
    case 'scenario': return <Scenario figs={figs} p={p} onState={onState} />
    case 'controle': return <Controle figs={figs} p={p} onState={onState} />
    case 'ipo': return <Ipo figs={figs} p={p} onState={onState} />
    case 'transaction': return <Transaction figs={figs} p={p} onState={onState} />
    case 'lecture_inverse': return <LectureInverse onState={onState} />
    case 'modele_economique': return <ModeleEconomique figs={figs} p={p} onState={onState} />
    case 'scenarios': return <Scenarios p={p} onState={onState} />
    case 'comparables': return <Comparables p={p} />
    case 'precedent_compare': return <PrecedentCompare p={p} />
    case 'resultats': return <Resultats figs={figs} p={p} onState={onState} />
  }
  return null
}

export const MECH_LABEL: Record<string, string> = {
  bond_sensitivity: 'sensibilité obligataire', treasury_spread: 'Treasury + spread', capex_vs_cfo: 'capex contre flux', dilution: 'dilution',
  real_rate: 'taux réel', data_revision: 'révisions', series_chart: 'courbes', comparison: 'comparaison', timeline: 'chronologie', scenario: 'scénarios', controle: 'contrôle', ipo: 'introduction en Bourse',
}
export { useMemo }
