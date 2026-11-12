// Deux prototypes d'une seule interaction : les tranches Oracle 2029 et 2046 face à un même choc de taux.
// A « L'effet » : variation du prix théorique en fonction du choc. B « La cause » : les flux dans le temps, à leur vraie échelle.
// Règles : même choc en pb appliqué à chaque tranche depuis SON rendement d'émission ; prix revalorisés exactement
// sur l'échéancier contractuel (bond.ts, parité testée avec server/bonds.py) ; un seul état (le choc) pilote graphique,
// chiffres et conclusion ; la molette ne modifie jamais le choc.
import { useCallback, useEffect, useRef, useState } from 'react'
import { askDesk, Tex } from '../proto/kit'
import { useDesk } from '../store'
import { analytics, bond, d30360, flows, price, SETTLE, type Bond } from './bond'
import { fr, N, useFacts } from './lib'
import './lab.css'

type Y = '2029' | '2046'
type Tr = { y: Y; c: number; y0: number; b: Bond; p0: number }
const YS: Y[] = ['2029', '2046']
const IDS = YS.flatMap(y => [`o_b${y}_coupon`, `o_b${y}_price`, `o_b${y}_ytm`])
const BPMAX = 400
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v))
const sg = (v: number, d = 1) => (Math.abs(v) < 0.5 * 10 ** -d ? fr(0, d) : (v > 0 ? '+' : '') + fr(v, d))
const pct = (p1: number, p0: number) => (p1 / p0 - 1) * 100
const MOIS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.']
const moisFr = (s: string) => { const [y, m] = s.split('-').map(Number); return `${MOIS[m - 1]} ${y}` }
const years = (d: string) => d30360(SETTLE, d) / 360
const verbe = (v: number) => (v < 0 ? 'perd' : 'gagne')
const texN = (v: number, d: number) => fr(v, d).replace(',', '{,}').replace('−', '-')
const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches
/** Variation du prix théorique (en %) d'une tranche pour un choc donné, depuis son rendement d'émission. */
const move = (t: Tr, bp: number) => pct(price(t.b, t.y0 + bp / 100), t.p0)

function useTranches(): Tr[] | null {
  const f = useFacts(IDS)
  const { prefs, setPrefs } = useDesk()
  useEffect(() => { if (!['O2', 'F3'].includes(prefs.snapshot)) setPrefs({ snapshot: 'O2' }) }, [])
  if (!IDS.every(i => f[i])) return null
  return YS.map(y => { const c = f[`o_b${y}_coupon`]!.value, y0 = f[`o_b${y}_ytm`]!.value, b = bond(y, c); return { y, c, y0, b, p0: price(b, y0) } })
}
/** Largeur utile du conteneur ; ref « callback » : l'observation suit l'élément même s'il est remplacé. */
function useWidth() {
  const [w, setW] = useState(0)
  const ro = useRef<ResizeObserver | null>(null)
  const ref = useCallback((el: HTMLElement | null) => {
    ro.current?.disconnect()
    if (!el) return
    const cs = getComputedStyle(el)
    setW(Math.round(el.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)))
    ro.current = new ResizeObserver(e => setW(Math.round(e[0].contentRect.width)))
    ro.current.observe(el)
  }, [])
  useEffect(() => () => ro.current?.disconnect(), [])
  return [ref, w] as const
}
function useVh() { const [h, setH] = useState(innerHeight); useEffect(() => { const r = () => setH(innerHeight); addEventListener('resize', r); return () => removeEventListener('resize', r) }, []); return h }
/** Animation d'une valeur (choc, loupe) : jamais de saut quand c'est un bouton qui la change. */
function useTween(apply: (v: number) => void, read: () => number) {
  const raf = useRef(0)
  useEffect(() => () => cancelAnimationFrame(raf.current), [])
  const stop = () => cancelAnimationFrame(raf.current)
  const to = (target: number, ms = 520) => {
    stop()
    if (reduced()) { apply(target); return }
    const from = read(), t0 = performance.now()
    const step = (t: number) => { const k = Math.min(1, (t - t0) / ms), e = k < .5 ? 4 * k ** 3 : 1 - (-2 * k + 2) ** 3 / 2; apply(from + (target - from) * e); if (k < 1) raf.current = requestAnimationFrame(step) }
    raf.current = requestAnimationFrame(step)
  }
  return { to, stop }
}
/** Écarte verticalement des étiquettes pour qu'elles ne se chevauchent jamais (ordre conservé). */
function spread<T extends { y: number }>(items: T[], gap: number, lo: number, hi: number): T[] {
  const s = [...items].sort((a, b) => a.y - b.y).map(i => ({ ...i }))
  for (let i = 1; i < s.length; i++) if (s[i].y - s[i - 1].y < gap) s[i].y = s[i - 1].y + gap
  if (s.length && s[s.length - 1].y > hi) { s[s.length - 1].y = hi; for (let i = s.length - 2; i >= 0; i--) if (s[i + 1].y - s[i].y < gap) s[i].y = s[i + 1].y - gap }
  if (s.length && s[0].y < lo) { const d = lo - s[0].y; s.forEach(i => (i.y += d)) }
  return s
}
const go = (hash: string) => { const d = document as any; const nav = () => { location.hash = hash; scrollTo(0, 0) }; if (d.startViewTransition && !reduced()) { const vt = d.startViewTransition(nav); vt.ready?.catch(() => {}); vt.finished?.catch(() => {}) } else nav() }

/** Ligne discrète, toujours visible : ce que sont ces prix, et l'hypothèse qui compte le plus. */
function Note() {
  return <p className="lab-note">Prix théoriques simulés, pas des cotations, recalculés sur l'échéancier du <a href="#/d/orcl-fwp:primary?b=b00101">prospectus du 2 novembre 2026</a>. Remboursement supposé à l'échéance (options de remboursement anticipé ignorées) ; même choc pour les deux tranches.</p>
}
type Panel = null | 'why' | 'calc' | 'whatif'
function Chip({ on, onClick, children, kind }: { on?: boolean; onClick: () => void; children: React.ReactNode; kind?: string }) {
  return <button className={`lab-chip${on ? ' on' : ''}${kind ? ' ' + kind : ''}`} aria-pressed={on} onClick={onClick}>{children}</button>
}
const Start = ({ y }: { y: Y }) => <N id={`o_b${y}_ytm`} d={3} />

// =====================================================================================================
// A. L'effet : variation du prix en fonction du choc
// =====================================================================================================
export function LabEffet() {
  const T = useTranches()
  const [ref, W] = useWidth()
  const vh = useVh()
  const [bp, setBp] = useState(0)
  const cur = useRef(0)
  const svg = useRef<SVGSVGElement>(null)
  const [drag, setDrag] = useState(false)
  const [moved, setMoved] = useState(false)
  const [revealed, setRevealed] = useState(false)
  const [seen, setSeen] = useState({ up: 0, down: 0 })
  const [panel, setPanel] = useState<Panel>(null)
  const [mirror, setMirror] = useState(false)
  useEffect(() => { document.title = 'Même choc, deux obligations — Desk' }, [])
  const set = (v: number) => {
    const b = Math.abs(v) < 8 ? 0 : clamp(Math.round(v / 5) * 5, -BPMAX, BPMAX)
    cur.current = b; setBp(b); setSeen(s => ({ up: Math.max(s.up, b), down: Math.min(s.down, b) }))
  }
  const tween = useTween(v => set(v), () => cur.current)
  const settle = () => { if (Math.abs(cur.current) >= 25) setRevealed(true) }
  useEffect(() => {
    if (!T) return
    ;(window as any).__deskScene = { prototype: 'A, variation du prix en fonction du choc', choc_pb: bp, regle: 'même choc appliqué à chaque tranche depuis son rendement d\'émission', tranches: Object.fromEntries(T.map(t => [t.y, { rendement_initial_pct: t.y0, rendement_choque_pct: +(t.y0 + bp / 100).toFixed(3), prix_initial: +t.p0.toFixed(3), prix_theorique: +price(t.b, t.y0 + bp / 100).toFixed(3), variation_pct: +move(t, bp).toFixed(2) }])) }
  }, [bp, T])
  if (!T || !W) return <main className="lab" ref={ref}><p className="lab-wait">Chargement des conditions d'émission…</p></main>

  const narrow = W < 760
  const H = clamp(vh - 300, 340, 580)
  const m = { l: narrow ? 44 : 60, r: narrow ? 46 : 64, t: 34, b: 58 }
  const pw = Math.max(240, W - m.l - m.r), ph = H - m.t - m.b
  const ext = T.flatMap(t => [move(t, -BPMAX), move(t, BPMAX)])
  const v0 = Math.min(...ext) - 3, v1 = Math.max(...ext) + 3
  const X = (b: number) => m.l + (b + BPMAX) / (2 * BPMAX) * pw
  const Yv = (v: number) => m.t + (1 - (v - v0) / (v1 - v0)) * ph
  const fromX = (cx: number) => ((cx - svg.current!.getBoundingClientRect().left - m.l) / pw) * 2 * BPMAX - BPMAX
  const S = T.map(t => {
    const a = analytics(t.b, t.y0)
    const curve = Array.from({ length: 161 }, (_, i) => { const b = -BPMAX + i * 5; return `${i ? 'L' : 'M'}${X(b).toFixed(1)},${Yv(move(t, b)).toFixed(1)}` }).join('')
    return { ...t, a, curve, d: move(t, bp), dm: move(t, -bp), p1: price(t.b, t.y0 + bp / 100) }
  })
  const [s29, s46] = S
  const xt = Array.from({ length: 9 }, (_, i) => -BPMAX + i * 100)
  const yt = Array.from({ length: 20 }, (_, i) => -50 + i * 10).filter(v => v > v0 && v < v1)
  const cx = X(bp)
  const showCalc = panel === 'calc'
  // lecture fixe, en haut à droite : zone toujours vide (à droite du zéro, les deux courbes sont sous 0 %)
  const rows = [...S].sort((a, b) => b.d - a.d)
  const boxW = 178
  const boxX = m.l + pw - boxW - 10, boxY = m.t + 8
  const gap = Math.abs(s46.d - s29.d)
  const show = revealed && bp !== 0
  const ask = () => askDesk(`J'ai appliqué un choc de ${sg(bp, 0)} pb aux tranches Oracle 2029 et 2046. En trois points courts : qu'est-ce que je dois retenir de ce que je vois ?`)

  return (
    <main className="lab lab-a" ref={ref}>
      <header className="lab-head">
        <h1>Même choc de taux, deux obligations Oracle : laquelle bouge le plus ?</h1>
        <div className="lab-legend-inline">{S.map(s => <span key={s.y} className={`t${s.y}`}><i />{s.y}, depuis <Start y={s.y} /></span>)}</div>
      </header>
      {narrow && <div className="lab-strip" aria-live="polite">{bp !== 0 ? <>
        {rows.map(s => <span key={s.y} className={`t${s.y}`}><i />{s.y} <b className={s.d < 0 ? 'loss' : 'gain'}>{sg(s.d, 1)} %</b></span>)}
        <span className="gap">écart <b>{fr(gap, 1)} pt{gap >= 2 ? 's' : ''}</b></span></> : <span className="hint"> </span>}</div>}
      <div className="lab-stage" style={{ height: H }}>
        <svg ref={svg} width={W} height={H} className={`lab-svg${drag ? ' drag' : ''}`} tabIndex={0} role="slider"
          aria-label="Choc de taux en points de base, appliqué aux deux tranches. Flèches gauche et droite pour le modifier." aria-valuemin={-BPMAX} aria-valuemax={BPMAX} aria-valuenow={bp} aria-valuetext={`${bp} points de base`}
          onKeyDown={e => {
            const st = e.shiftKey ? 25 : 5
            if (e.key === 'ArrowRight' || e.key === 'ArrowUp') { e.preventDefault(); tween.stop(); setMoved(true); set(cur.current + st) }
            else if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') { e.preventDefault(); tween.stop(); setMoved(true); set(cur.current - st) }
            else if (e.key === 'Home' || e.key === '0') { e.preventDefault(); tween.to(0) }
          }}
          onKeyUp={settle}
          onPointerDown={e => { if (e.button !== 0) return; tween.stop(); (e.currentTarget as Element).setPointerCapture(e.pointerId); setDrag(true); setMoved(true); set(fromX(e.clientX)) }}
          onPointerMove={e => { if (!drag) return; if (!(e.buttons & 1)) { setDrag(false); settle(); return } set(fromX(e.clientX)) }}
          onPointerUp={() => { setDrag(false); settle() }}
          onPointerCancel={() => setDrag(false)} onLostPointerCapture={() => setDrag(false)}
          onDoubleClick={() => tween.to(0)}>
          <defs><clipPath id="lab-clip-a"><rect x={m.l} y={m.t} width={pw} height={ph} /></clipPath></defs>
          {yt.map(v => <g key={v}><line x1={m.l} x2={m.l + pw} y1={Yv(v)} y2={Yv(v)} className={v === 0 ? 'zero' : 'grid'} /><text x={m.l - 10} y={Yv(v) + 4} className="tick" textAnchor="end">{sg(v, 0)} %</text></g>)}
          {xt.map(v => <g key={v}><line x1={X(v)} x2={X(v)} y1={m.t} y2={m.t + ph} className={v === 0 ? 'zero' : 'grid'} />
            {Math.abs(X(v) - cx) > 44 && <text x={X(v)} y={m.t + ph + 20} className="tick" textAnchor="middle">{v === 0 ? '0' : sg(v, 0)}</text>}</g>)}
          <text x={m.l} y={m.t - 14} className="axis">variation du prix théorique</text>
          <text x={m.l + pw} y={m.t + ph + 50} className="axis" textAnchor="end">choc de taux, en points de base</text>
          <g clipPath="url(#lab-clip-a)">
            {showCalc && S.map(s => <line key={s.y} x1={X(-BPMAX)} y1={Yv(s.a.dmod * BPMAX / 100)} x2={X(BPMAX)} y2={Yv(-s.a.dmod * BPMAX / 100)} className={`tan t${s.y}`} />)}
            {S.map(s => <path key={s.y} d={s.curve} className={`curve t${s.y}`} />)}
            {showCalc && bp !== 0 && <line x1={cx} x2={cx} y1={Yv(-s46.a.dmod * bp / 100)} y2={Yv(s46.d)} className="convex" />}
          </g>
          {/* le curseur : un seul choc, le même pour les deux tranches */}
          <line x1={cx} x2={cx} y1={m.t} y2={m.t + ph} className="cursor" />
          {bp !== 0 && <line x1={cx} x2={cx} y1={Yv(s29.d)} y2={Yv(s46.d)} className={`spread ${bp > 0 ? 'loss' : 'gain'}`} />}
          {mirror && panel === 'whatif' && bp !== 0 && S.map(s => <circle key={s.y} cx={X(-bp)} cy={Yv(s.dm)} r={5.5} className={`ghost t${s.y}`} />)}
          {S.map(s => <circle key={s.y} cx={cx} cy={Yv(s.d)} r={bp ? 6.5 : 5} className={`dot t${s.y}`} />)}
          {S.map(s => <text key={s.y} x={m.l + pw + 8} y={Yv(move(s, BPMAX)) + 4} className={`endlab t${s.y}`}>{s.y}</text>)}
          <g className={`knob${moved ? '' : ' invite'}`} transform={`translate(${cx},${m.t + ph})`}>
            <circle r={9} />
            {!moved && <><path d="M-17,-4L-22,0L-17,4" /><path d="M17,-4L22,0L17,4" /></>}
          </g>
          <text x={clamp(cx, m.l + 24, m.l + pw - 24)} y={m.t + ph + 26} className={`knoblab${bp ? ' on' : ''}`} textAnchor="middle">{bp === 0 ? '0 pb' : `${sg(bp, 0)} pb`}</text>
        </svg>
        {!narrow && bp !== 0 && <div className="lab-read" style={{ left: boxX, top: boxY, width: boxW }} aria-live="polite">
          {rows.map(s => <div key={s.y} className={`row t${s.y}`}><i /><span>{s.y}</span><b className={s.d < 0 ? 'loss' : 'gain'}>{sg(s.d, 1)} %</b></div>)}
          <div className="row gap"><span>écart</span><b>{fr(gap, 1)} pt{gap >= 2 ? 's' : ''}</b></div>
        </div>}
      </div>
      <Note />

      <section className={`lab-after${show ? ' on' : ''}`} aria-live="polite">
        {show && <>
          <h2>La 2046 {verbe(s46.d)} {fr(Math.abs(s46.d), 1)} %, la 2029 {fr(Math.abs(s29.d), 1)} %</h2>
          <ul>
            <li>Même choc de {sg(bp, 0)} pb pour les deux, chacune depuis son rendement d'émission.</li>
            <li>La 2046 bouge {fr(s46.d / s29.d, 1)} fois plus.</li>
            {seen.up >= 150 && seen.down <= -150
              ? <li>À choc égal, la hausse des prix quand les taux baissent dépasse la baisse quand ils montent.</li>
              : <li>Plus le choc grandit, plus les courbes s'infléchissent.</li>}
          </ul>
          <div className="lab-deeper">
            <Chip kind="primary" onClick={() => go(`#/lab/cause?bp=${bp}&from=a`)}>Pourquoi la 2046 réagit-elle davantage ?</Chip>
            <Chip on={panel === 'calc'} onClick={() => setPanel(panel === 'calc' ? null : 'calc')}>Montre le calcul</Chip>
            <Chip on={panel === 'whatif'} onClick={() => setPanel(panel === 'whatif' ? null : 'whatif')}>Et si… ?</Chip>
            <Chip kind="prof" onClick={ask}>Demander au professeur</Chip>
          </div>
          {panel === 'calc' && <div className="lab-more">
            <div className="calc-grid">
              <span>2046, rendement d'émission</span><Tex src={`${texN(s46.y0, 3)}\\,\\% \\;\\Rightarrow\\; P = ${texN(s46.p0, 2)}`} />
              <span>après {sg(bp, 0)} pb</span><Tex src={`${texN(s46.y0 + bp / 100, 3)}\\,\\% \\;\\Rightarrow\\; P = ${texN(s46.p1, 2)}`} />
              <span>variation exacte</span><b>{sg(s46.d, 2)} %</b>
              <span>pente seule (pointillés)</span><b>{sg(-s46.a.dmod * bp / 100, 2)} %</b>
              <span>pente + courbure</span><b>{sg((-s46.a.dmod * bp / 1e4 + 0.5 * s46.a.convexity * (bp / 1e4) ** 2) * 100, 2)} %</b>
            </div>
            <p className="small">Le prix est la somme des 40 flux actualisés : <Tex src={`P=\\sum_k F_k/(1+y/2)^{t_k}`} />. Les pointillés prolongent la pente au départ (duration modifiée : {fr(s29.a.dmod, 2)} et {fr(s46.a.dmod, 2)}) ; le trait ocre est l'écart à cette pente, la convexité.</p>
          </div>}
          {panel === 'whatif' && <div className="lab-more">
            <div className="whatif">
              <Chip on={mirror} onClick={() => setMirror(x => !x)}>Et si le choc partait dans l'autre sens ?</Chip>
              <Chip onClick={() => { tween.to(BPMAX, 700); setPanel('calc') }}>Et si le choc atteignait +{BPMAX} pb ?</Chip>
            </div>
            {mirror && <p>À {sg(-bp, 0)} pb (cercles vides), la 2046 {verbe(s46.dm)} {fr(Math.abs(s46.dm), 1)} %, contre {fr(Math.abs(s46.d), 1)} % ici : un même écart de taux ne produit pas le même effet dans les deux sens.</p>}
          </div>}
        </>}
      </section>
    </main>
  )
}

// =====================================================================================================
// B. La cause : les flux dans le temps, à leur vraie échelle
// =====================================================================================================
const pv = (cf: number, y: number, t: number) => cf / (1 + y / 200) ** (t * 2)
export function LabCause({ initial = 0, fromA = false }: { initial?: number; fromA?: boolean }) {
  const T = useTranches()
  const [ref, W] = useWidth()
  const vh = useVh()
  const init = clamp(Math.round(initial / 5) * 5, -BPMAX, BPMAX)
  const [bp, setBp] = useState(init)
  const cur = useRef(init)
  const [revealed, setRevealed] = useState(Math.abs(init) >= 25)
  const track = useRef<HTMLDivElement>(null)
  const [slide, setSlide] = useState(false)
  const [panel, setPanel] = useState<Panel>(null)
  const [zero, setZero] = useState(false)
  const [z, setZ] = useState(0)                 // loupe : 0 = vraie échelle, 1 = coupons agrandis
  const zr = useRef(0)
  const [hover, setHover] = useState<{ x: number; y: number; t: Tr; d: string; cf: number; tt: number } | null>(null)
  useEffect(() => { document.title = 'Chaque flux promis, et ce qu\'il vaut — Desk' }, [])
  const setShock = (v: number) => { const b = Math.abs(v) < 8 ? 0 : clamp(Math.round(v / 5) * 5, -BPMAX, BPMAX); cur.current = b; setBp(b) }
  const tween = useTween(setShock, () => cur.current)
  const zoom = useTween(v => { zr.current = v; setZ(v) }, () => zr.current)
  const settle = () => { if (Math.abs(cur.current) >= 25) setRevealed(true) }
  const fromX = (x: number) => { const r = track.current!.getBoundingClientRect(); return ((x - r.left) / r.width * 2 - 1) * BPMAX }
  useEffect(() => {
    if (!T) return
    ;(window as any).__deskScene = { prototype: 'B, flux dans le temps', choc_pb: bp, loupe_coupons: z > .5, regle: 'même choc appliqué à chaque tranche depuis son rendement d\'émission', tranches: Object.fromEntries(T.map(t => [t.y, { rendement_initial_pct: t.y0, rendement_choque_pct: +(t.y0 + bp / 100).toFixed(3), prix_initial: +t.p0.toFixed(3), prix_theorique: +price(t.b, t.y0 + bp / 100).toFixed(3), nombre_de_flux: flows(t.b).length }])) }
  }, [bp, T, z > .5])
  if (!T || !W) return <main className="lab" ref={ref}><p className="lab-wait">Chargement des conditions d'émission…</p></main>

  const narrow = W < 760
  const m = { l: narrow ? 30 : 176, r: narrow ? 8 : 132 }
  const pw = Math.max(240, W - m.l - m.r)
  const head = narrow ? 58 : 0                  // sur mobile, le nom et le prix passent au-dessus du couloir
  const LH = clamp((vh - 520) / 2, 130, 196), cap = 16, laneGap = 34
  const XT = (t: number) => m.l + t / 20 * pw
  const laneTop = (i: number) => 30 + i * (head + LH + laneGap) + head
  const cumTop = laneTop(2) - head + 20 + (narrow ? 44 : 0)
  const CH = clamp(vh * 0.17, 96, 150)
  const H = cumTop + CH + 34
  const spacing = pw / 40, bw = clamp(spacing * 0.58, 3, 18)
  const gh = LH - cap
  // échelle commune aux deux couloirs ; la loupe agrandit tout uniformément (aucun axe coupé)
  const maxCf = Math.max(...T.map(t => 100 + t.c / 2)), maxCoupon = Math.max(...T.map(t => t.c / 2))
  const k1 = gh / maxCf, kz = gh / (maxCoupon * 1.3), k = k1 * (kz / k1) ** z
  const zoomX = kz / k1
  const ticks = (z < .5 ? [25, 50, 75, 100] : [1, 2, 3, 4, 5]).filter(v => v * k <= gh)
  const S = T.map(t => {
    const y1 = t.y0 + bp / 100
    const F = flows(t.b).map(([d, cf]) => { const tt = years(d); return { d, cf, t: tt, v0: pv(cf, t.y0, tt), v1: pv(cf, y1, tt) } })
    const p1 = price(t.b, y1)
    const mac = F.reduce((s, f) => s + f.t * f.v1, 0) / F.reduce((s, f) => s + f.v1, 0)
    return { ...t, y1, F, p1, d: pct(p1, t.p0), mac }
  })
  const [s29, s46] = S
  // perte cumulée : vraie échelle en % du prix de départ, bornée sur l'étendue du curseur (on la voit grandir)
  const ext = bp >= 0 ? Math.max(...T.map(t => -move(t, BPMAX))) : Math.max(...T.map(t => move(t, -BPMAX)))
  const CY = (v: number) => (bp >= 0 ? cumTop + (-v / ext) * CH : cumTop + CH - (v / ext) * CH)
  const cum = (F: { t: number; v0: number; v1: number }[], p0: number) => { let acc = 0, d = `M${XT(0)},${CY(0)}`; for (const f of F) { d += `H${XT(f.t).toFixed(1)}`; acc += (f.v1 - f.v0) / p0 * 100; d += `V${CY(acc).toFixed(1)}` } return { d, end: acc, endT: F[F.length - 1].t } }
  const C = S.map(s => ({ s, ...cum(s.F, s.p0) }))
  const zb = bond('2046', 0), zp0 = price(zb, s46.y0)
  const ZF = flows(zb).map(([d, cf]) => { const tt = years(d); return { t: tt, v0: pv(cf, s46.y0, tt), v1: pv(cf, s46.y0 + bp / 100, tt) } })
  const Z = cum(ZF, zp0)
  const ends = spread([...C.map(c => ({ y: CY(c.end), key: c.s.y, txt: `${c.s.y}  ${sg(c.end, 1)} %`, cls: `t${c.s.y}` })), ...(zero && panel === 'whatif' && bp ? [{ y: CY(Z.end), key: 'z', txt: `sans coupon  ${sg(Z.end, 1)} %`, cls: 'zero' }] : [])], 18, cumTop - 6, cumTop + CH + 6)
  const first46 = s46.F[0], last46 = s46.F[s46.F.length - 1]
  const flowMove = (f: { v0: number; v1: number }) => pct(f.v1, f.v0)
  const after29 = s46.F.filter(f => f.t > s29.F[s29.F.length - 1].t).length
  const pos = (bp + BPMAX) / (2 * BPMAX)
  const show = revealed && bp !== 0
  const loupe = (style?: React.CSSProperties, extra = '') => <button className={`lab-loupe${z > .5 ? ' on' : ''}${extra}`} aria-pressed={z > .5} style={style}
    onClick={() => zoom.to(z > .5 ? 0 : 1, 650)}>{z > .5 ? 'Vraie échelle' : `Loupe ×${fr(zoomX, 0)} sur les coupons`}</button>
  const ask = () => askDesk(`Sur la frise des flux des tranches Oracle 2029 et 2046, j'ai appliqué un choc de ${sg(bp, 0)} pb. En trois points courts : pourquoi la 2046 perd-elle plus ?`)

  return (
    <main className="lab lab-b" ref={ref}>
      {fromA && <a className="lab-back" href="#/lab/effet">← La courbe</a>}
      <header className="lab-head">
        <h1>Ce que vaut aujourd'hui chaque flux promis</h1>
        <div className="lab-key">
          <span><i className="k-promis" />montant promis, fixé par le contrat</span>
          <span><i className="k-vaut" />ce qu'il vaut aujourd'hui</span>
          <span className={bp ? '' : 'off'}><i className={bp >= 0 ? 'k-perdu' : 'k-gagne'} />{bp >= 0 ? 'valeur perdue avec le choc' : 'valeur gagnée avec le choc'}</span>
        </div>
      </header>
      <div className="lab-controls" style={{ marginLeft: m.l, width: pw }}>
        <div className="lab-slider">
          <output className={bp ? 'on' : ''} style={{ left: clamp(pos * pw, 34, pw - 34) }}>{bp === 0 ? '0 pb' : `${sg(bp, 0)} pb`}</output>
          <div ref={track} className={`lab-track${slide ? ' drag' : ''}`} role="slider" tabIndex={0} aria-label="Choc de taux, en points de base, appliqué aux deux tranches. Flèches gauche et droite pour le modifier."
            aria-valuemin={-BPMAX} aria-valuemax={BPMAX} aria-valuenow={bp} aria-valuetext={`${bp} points de base`}
            onKeyDown={e => {
              const st = e.shiftKey ? 25 : 5
              if (e.key === 'ArrowRight' || e.key === 'ArrowUp') { e.preventDefault(); tween.stop(); setShock(cur.current + st) }
              else if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') { e.preventDefault(); tween.stop(); setShock(cur.current - st) }
              else if (e.key === 'Home' || e.key === '0') { e.preventDefault(); tween.to(0) }
            }}
            onKeyUp={settle}
            onPointerDown={e => { if (e.button !== 0) return; tween.stop(); (e.currentTarget as Element).setPointerCapture(e.pointerId); setSlide(true); setShock(fromX(e.clientX)) }}
            onPointerMove={e => { if (!slide) return; if (!(e.buttons & 1)) { setSlide(false); settle(); return } setShock(fromX(e.clientX)) }}
            onPointerUp={() => { setSlide(false); settle() }}
            onPointerCancel={() => setSlide(false)} onLostPointerCapture={() => setSlide(false)}
            onDoubleClick={() => tween.to(0)}>
            <div className="lab-rail" /><div className="lab-fill" style={{ left: `${Math.min(pos, .5) * 100}%`, width: `${Math.abs(pos - .5) * 100}%` }} /><div className="lab-zero" /><div className="lab-knob" style={{ left: `${pos * 100}%` }} />
          </div>
          <span className="lo">taux en baisse</span><span className="hi">taux en hausse</span>
        </div>
      </div>
      {narrow && loupe(undefined, ' inflow')}
      <div className="lab-stage" style={{ height: H }}>
        <svg width={W} height={H} className="lab-svg" onMouseLeave={() => setHover(null)}>
          <defs>{[0, 1].map(i => <clipPath key={i} id={`lab-lane-${i}`}><rect x={m.l - spacing} y={laneTop(i)} width={pw + 2 * spacing} height={LH} /></clipPath>)}</defs>
          {Array.from({ length: 21 }, (_, i) => i).map(i => <g key={i}>
            <line x1={XT(i)} x2={XT(i)} y1={22} y2={laneTop(1) + LH} className="grid" />
            {(narrow ? i % 5 === 0 : i % 2 === 0) && <text x={XT(i)} y={16} className="tick" textAnchor="middle">{2026 + i}</text>}
          </g>)}
          {S.map((s, i) => {
            const top = laneTop(i), base = top + LH
            return <g key={s.y}>
              {ticks.map(v => <g key={v}><line x1={m.l} x2={m.l + pw} y1={base - v * k} y2={base - v * k} className="grid" /><text x={narrow ? m.l - 4 : m.l - 8} y={base - v * k + 4} className="tick" textAnchor="end">{fr(v, 0)}</text></g>)}
              <line x1={m.l} x2={m.l + pw} y1={base} y2={base} className="base" />
              <g clipPath={`url(#lab-lane-${i})`}>
                {s.F.map((f, j) => {
                  const x = XT(f.t), w = j === s.F.length - 1 ? bw * 1.5 : bw
                  const lo = Math.min(f.v0, f.v1), hi = Math.max(f.v0, f.v1)
                  return <g key={f.d}>
                    <rect x={x - w / 2} y={base - f.cf * k} width={w} height={f.cf * k} className={`promis t${s.y}`} />
                    <rect x={x - w / 2} y={base - lo * k} width={w} height={lo * k} className={`vaut t${s.y}`} />
                    {bp !== 0 && <rect x={x - w / 2} y={base - hi * k} width={w} height={(hi - lo) * k} className={bp > 0 ? 'perdu' : 'gagne'} />}
                  </g>
                })}
              </g>
              {/* le remboursement sort du cadre quand la loupe est active : on le dit, sans couper l'axe */}
              {s.F[s.F.length - 1].cf * k > LH && (() => { const f = s.F[s.F.length - 1], x = XT(f.t), hw = bw * 0.75, right = x > m.l + pw - 120; return <g className="over" style={{ opacity: Math.min(1, (f.cf * k - LH) / 40) }}>
                <path d={`M${x - 4},${top + 9}L${x},${top + 4}L${x + 4},${top + 9}`} />
                <text x={right ? x - hw - 6 : x + hw + 6} y={top + 10} textAnchor={right ? 'end' : 'start'}>{fr(f.cf, 2)} ↑</text>
              </g> })()}
              {s.F.map(f => <rect key={f.d} x={XT(f.t) - spacing / 2} y={top} width={spacing} height={LH} fill="transparent"
                onMouseEnter={() => setHover({ x: XT(f.t), y: top, t: s, d: f.d, cf: f.cf, tt: f.t })} />)}
              {panel === 'why' && (() => { const x = XT(s.mac), right = x > m.l + pw - 260; return <g className="fulcrum"><path d={`M${x},${base + 3}l-7,11h14z`} /><text x={right ? x - 12 : x + 12} y={base + 15} textAnchor={right ? 'end' : 'start'}>point d'équilibre de la valeur : {fr(s.mac, 1)} ans</text></g> })()}
            </g>
          })}
          {/* la perte s'accumule flux après flux, en % du prix de départ (vraie échelle) */}
          {Array.from({ length: Math.floor(ext / 10) }, (_, i) => (i + 1) * 10 * (bp >= 0 ? -1 : 1)).map(v => <g key={v}><line x1={m.l} x2={m.l + pw} y1={CY(v)} y2={CY(v)} className="grid" /><text x={narrow ? m.l - 4 : m.l - 8} y={CY(v) + 4} className="tick" textAnchor="end">{narrow ? sg(v, 0) : `${sg(v, 0)} %`}</text></g>)}
          <line x1={m.l} x2={m.l + pw} y1={CY(0)} y2={CY(0)} className="zero" />
          {zero && panel === 'whatif' && bp !== 0 && <path d={Z.d} className="cum zero" />}
          {C.map(c => <g key={c.s.y}>
            <path d={c.d} className={`cum t${c.s.y}`} />
            {c.endT < 20 && <line x1={XT(c.endT)} x2={XT(20)} y1={CY(c.end)} y2={CY(c.end)} className={`cum after t${c.s.y}`} />}
          </g>)}
        </svg>
        {/* colonne de gauche : ce qu'est chaque rangée */}
        {S.map((s, i) => <div key={s.y} className={`lab-lane t${s.y}${narrow ? ' narrow' : ''}`} style={narrow ? { top: laneTop(i) - head, left: 0, right: 0 } : { top: laneTop(i), width: m.l - 44 }}>
          <b>{s.y}</b>
          <span>{s.F.length} flux : {(s.c / 2).toLocaleString('fr-FR', { maximumFractionDigits: 3 })} par semestre, puis 100 en {s.y}</span>
          {narrow && <span className={`lab-price-inline ${s.d < 0 ? 'loss' : 'gain'}`}>prix {fr(s.p1, 2)}{bp !== 0 && <em> {sg(s.d, 1)} %</em>}</span>}
          <span className="rate">{narrow ? 'taux' : 'actualisés à'} <Start y={s.y} />{bp !== 0 && <em> → {fr(s.y1, 3)} %</em>}</span>
        </div>)}
        {narrow && <div className="lab-cumhead" style={{ top: cumTop - 40 }}><b>{bp >= 0 ? 'Perte' : 'Gain'} accumulé{bp >= 0 ? 'e' : ''}, en % du prix</b>{bp !== 0 && C.map(c => <span key={c.s.y} className={`t${c.s.y}`}>{c.s.y} {sg(c.end, 1)} %</span>)}</div>}
        {!narrow && <div className="lab-lane cum" style={{ top: cumTop - 4, width: m.l - 44 }}><b>{bp >= 0 ? 'Perte' : 'Gain'} accumulé{bp >= 0 ? 'e' : ''}</b><span>flux après flux, en % du prix de départ</span></div>}
        {!narrow && S.map((s, i) => <div key={s.y} className={`lab-price ${s.d < 0 ? 'loss' : 'gain'}`} style={{ top: laneTop(i), left: m.l + pw + 18 }}>
          <span>prix</span><b>{fr(s.p1, 2)}</b><em className={bp ? '' : 'off'}>{bp ? `${sg(s.d, 1)} %` : ' '}</em>
        </div>)}
        {!narrow && bp !== 0 && ends.map(e => <div key={e.key} className={`lab-end ${e.cls}`} style={{ left: m.l + pw + 18, top: e.y }}>{e.txt}</div>)}
        {!narrow && loupe({ left: m.l + pw + 18, top: laneTop(0) + LH - 40, maxWidth: m.r - 22 })}
        {hover && (() => { const v0 = pv(hover.cf, hover.t.y0, hover.tt), v1 = pv(hover.cf, hover.t.y0 + bp / 100, hover.tt); return <div className="lab-tip" style={{ left: clamp(hover.x, 130, W - 130), top: hover.y - 6 }}>
          <b>{hover.t.y}, {moisFr(hover.d)}</b> promis {fr(hover.cf, 3)} ; vaut {fr(v1, 2)}{bp !== 0 && <> ({sg(pct(v1, v0), 1)} %)</>}
        </div> })()}
      </div>
      <Note />

      <section className={`lab-after${show ? ' on' : ''}`} aria-live="polite">
        {show && <>
          <h2>Plus un flux est loin, plus il {bp > 0 ? 'perd' : 'gagne'} ; la 2046 en a {after29} après la fin de la 2029</h2>
          <ul>
            <li>Aucun montant promis n'a bougé : seule leur valeur aujourd'hui change.</li>
            <li>À {sg(bp, 0)} pb, le flux de {moisFr(first46.d)} {verbe(flowMove(first46))} {fr(Math.abs(flowMove(first46)), 1)} %, celui de {moisFr(last46.d)} {fr(Math.abs(flowMove(last46)), 1)} %.</li>
            <li>La 2029 s'arrête en 2029 ({sg(s29.d, 1)} %) ; la 2046 continue d'accumuler jusqu'en 2046 ({sg(s46.d, 1)} %).</li>
          </ul>
          <div className="lab-deeper">
            <Chip on={panel === 'why'} onClick={() => setPanel(panel === 'why' ? null : 'why')}>Pourquoi ?</Chip>
            <Chip on={panel === 'calc'} onClick={() => setPanel(panel === 'calc' ? null : 'calc')}>Montre le calcul</Chip>
            <Chip on={panel === 'whatif'} onClick={() => setPanel(panel === 'whatif' ? null : 'whatif')}>Et si… ?</Chip>
            <Chip kind="prof" onClick={ask}>Demander au professeur</Chip>
          </div>
          {panel === 'why' && <div className="lab-more"><ul>
            <li>Les triangles marquent le point d'équilibre de la valeur : {fr(s29.mac, 1)} ans pour la 2029, {fr(s46.mac, 1)} ans pour la 2046. C'est la <b>duration</b> : le prix réagit à peu près en proportion.</li>
            <li>Bouge le curseur : quand les taux montent, les flux lointains pèsent moins et le triangle recule. La sensibilité baisse, c'est la <b>convexité</b>.</li>
          </ul></div>}
          {panel === 'calc' && <div className="lab-more">
            <div className="calc-grid">
              <span>dernier flux, avant</span><Tex src={`\\frac{${texN(last46.cf, 3)}}{(1+${texN(s46.y0, 3)}\\%/2)^{40}} = ${texN(last46.v0, 2)}`} />
              <span>après {sg(bp, 0)} pb</span><Tex src={`\\frac{${texN(last46.cf, 3)}}{(1+${texN(s46.y1, 3)}\\%/2)^{40}} = ${texN(last46.v1, 2)}`} />
              <span>premier flux (1 semestre)</span><b>{sg(flowMove(first46), 2)} %</b>
              <span>dernier flux (40 semestres)</span><b>{sg(flowMove(last46), 2)} %</b>
            </div>
            <p className="small">Le même écart de taux est composé une fois pour le premier flux, 40 fois pour le dernier. Le prix, somme des 40 valeurs, est revalorisé exactement par le moteur obligataire.</p>
          </div>}
          {panel === 'whatif' && <div className="lab-more">
            <div className="whatif"><Chip on={zero} onClick={() => setZero(x => !x)}>Et si la 2046 ne versait aucun coupon ?</Chip></div>
            {zero && <p>Tout serait payé en {moisFr(last46.d)} : le même choc lui ferait {Z.end < 0 ? 'perdre' : 'gagner'} {fr(Math.abs(Z.end), 1)} % (ligne ocre), contre {fr(Math.abs(s46.d), 1)} % avec ses coupons. Les coupons ramènent de la valeur vers aujourd'hui et amortissent le choc. Obligation fictive, même rendement de départ.</p>}
          </div>}
          <p className="lab-cross"><a className="d3-link" href="#/lab/effet">Revoir l'effet sur la courbe</a></p>
        </>}
      </section>
    </main>
  )
}
