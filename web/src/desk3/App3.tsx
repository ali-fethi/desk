// Desk — l'atelier éditorial : la Une, l'analyse (récit + scène) et le mode travail (la scène agrandie).
import '@fontsource-variable/newsreader/opsz.css'
import '@fontsource-variable/newsreader/opsz-italic.css'
import { useEffect, useMemo, useRef, useState } from 'react'
import { fmtDate, get } from '../api'
import { Answer, Composer, HoverActions, LiveTurn, SelectionActions, Suggestions, useProfessor } from '../proto/kit'
import { QuickSearch } from '../proto/shell'
import { useDesk } from '../store'
import './d3.css'
import { FED } from './fed'
import { axisStyle, Fresh, fr, N, useEChart, useFacts, useSeries } from './lib'
import { ORACLE } from './oracle'
import Pilot from './pilot'
import { LabCause, LabEffet } from './lab'
import { EventPage, Quality, Saved, SourcePage } from '../live/live'
import { DzHeader, HomeDz } from '../design/Home'
import { EventDz, SourceDz } from '../design/EventDz'
import { Atelier } from '../design/Atelier'
import { StoryPage } from '../design/StoryPage'
import { EventPage as ComposedEventPage } from '../design/EventPage'
import { ExploreEmbed } from '../design/ExploreEmbed'
import { MechEmbed } from '../design/MechEmbed'
import type { Chapter, Subject } from './types'

const SUBJECTS: Record<string, Subject> = { fed: FED, oracle: ORACLE }
const ORD = ['A', 'A2', 'B', 'F1', 'F2', 'O1', 'O2', 'F3']

function go(hash: string, transition = false) {
  const nav = () => { location.hash = hash }
  const d = document as any
  if (transition && d.startViewTransition) d.startViewTransition(nav); else nav()
}

export default function App3({ seg, params }: { seg: string[]; params: URLSearchParams }) {
  const { prefs, setPrefs, meta } = useDesk()
  const [drawer, setDrawer] = useState(false)
  const [search, setSearch] = useState(false)
  const [seed, setSeed] = useState<{ q: string; a?: string } | null>(null)
  const sceneState = useRef<any>(null)
  const subject = seg[0] === 's' || seg[0] === 'w' ? SUBJECTS[seg[1]] : null
  // un sujet s'ouvre à une date qui lui appartient ; la Une montre la date la plus récente
  useEffect(() => {
    if (!meta) return
    if (subject && !subject.snapshots.includes(prefs.snapshot)) setPrefs({ snapshot: subject.defaultSnap })
    if (!subject && seg.length === 0 && prefs.snapshot !== 'F3') setPrefs({ snapshot: 'F3' })
  }, [subject?.id, seg.join('/'), prefs.snapshot, !!meta])
  const prof = useProfessor(() => ({ sujet: subject?.title || 'la Une', chapitre: seg[0] === 'lab' ? `Prototype ${seg[1] === 'cause' ? 'B (la cause : les flux dans le temps)' : 'A (l\'effet : la courbe prix/rendement)'}, tranches Oracle 2029 et 2046 face à un même choc de taux` : seg[2] === 'coupon' ? 'Le coupon n\'est pas le rendement (chapitre pilote)' : params.get('c'), scene: seg[2] === 'coupon' || seg[0] === 'lab' || seg[0] === 'e' ? (window as any).__deskScene : sceneState.current }), seg[0] === 'e' ? seg[1] : null)
  useEffect(() => { if (seed) { setDrawer(true); prof.ask(seed.q, seed.a); setSeed(null) } }, [seed])
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setSearch(s => !s) }
      else if (e.key === '/' && !(e.target as HTMLElement).closest('input,textarea')) { e.preventDefault(); setDrawer(true) }
      else if (e.key === 'Escape') setDrawer(false)
    }
    window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k)
  }, [])
  const ask = (q: string, a?: string) => setSeed({ q, a })
  useEffect(() => {
    const h = (e: Event) => { const d = (e as CustomEvent).detail; setSeed({ q: d.q, a: d.action }) }
    window.addEventListener('desk:ask', h); return () => window.removeEventListener('desk:ask', h)
  }, [])
  const work = seg[0] === 'w' && subject
  if (seg[0] === 'embed' && seg[1] === 'mech') return <div className="d3 dz dz-embed-root"><MechEmbed id={seg[2]} variant={seg[3] || ''} /></div>
  if (seg[0] === 'embed' && seg[1] === 'explore') return <div className="d3 dz dz-embed-root"><ExploreEmbed id={seg[2]} /></div>
  if (seg[0] === 'e' && seg[1] && !seg[2] && !params.get('m')) return <div className="d3 dz"><DzHeader home={false} active="e" /><ComposedEventPage id={seg[1]} /></div>
  if (seg[0] === 'h' && seg[1]) return <div className="d3 dz"><DzHeader home={false} active="h" /><StoryPage id={seg[1]} /></div>
  if (seg[0] === 'atelier' && seg[1]) return <div className="d3 dz"><DzHeader home={false} active="atelier" /><Atelier id={seg[1]} /></div>
  const dz = !seg.length || ['e', 'r', 'veille', 'lab', 'atelier'].includes(seg[0]) || (seg[0] === 's' && seg[2] === 'coupon')  // écrans migrés sur le design de référence (design/Desk_v11.html)
  return (
    <div className={dz ? 'd3 dz' : 'd3'}>
      {dz ? <DzHeader home={!seg.length} active={seg[0]} /> : <>
      <header className="d3-mast">
        <nav aria-label="Rubriques">
          <a href="#/" className={!seg.length || seg[0] === 'e' ? 'on' : ''}>Le fil</a>
          <a href="#/r" className={seg[0] === 'r' ? 'on' : ''}>Mes recherches</a>
          <a href="#/veille" className={seg[0] === 'veille' ? 'on' : ''}>Veille</a>
        </nav>
        <a className="wordmark" href="#/">Desk</a>
        <div className="right">
          <button className="d3-link" onClick={() => setSearch(true)}>Rechercher <span style={{ font: '11px var(--mono)', color: 'var(--muted)' }}>⌘K</span></button>
          {!work && <button className="d3-prof-btn" onClick={() => setDrawer(d => !d)}>Demander au professeur <kbd>/</kbd></button>}
          <ThemeToggle />
        </div>
      </header>
      {(!seg.length || ['e', 'r', 'veille'].includes(seg[0])) ? <div className="d3-dateline"><span>Veille en continu</span><span>Sources primaires : SEC EDGAR, Réserve fédérale, BCE, BEA ; presse pour la détection seulement. Chaque chiffre est cité dans sa source.</span></div>
      : <div className="d3-dateline"><span>{meta?.snapshots.find(s => s.id === prefs.snapshot) ? `Données connues au ${fmtDate(meta.snapshots.find(s => s.id === prefs.snapshot)!.date)}` : ''}</span><span>Sources primaires : SEC, Réserve fédérale, BLS, BEA, FRED. Aucune donnée en temps réel.</span></div>}
      </>}
      {!seg.length ? <HomeDz />
        : seg[0] === 'e' ? (seg[2] === 'source' ? <SourceDz id={seg[1]} q={params.get('q') || undefined} /> : <EventDz key={seg[1]} id={seg[1]} />)
        : seg[0] === 'r' ? <Saved />
        : seg[0] === 'veille' ? <Quality />
        : seg[0] === 'une' ? <Une ask={ask} />
        : seg[0] === 'f' ? <FactPage id={seg[1]} /> : seg[0] === 'd' ? <DocPage source={seg[1]} block={params.get('b') || undefined} />
        : seg[0] === 'lab' ? (seg[1] === 'cause' ? <LabCause key={params.toString()} initial={Number(params.get('bp')) || 0} fromA={params.get('from') === 'a'} /> : <LabEffet />)
        : seg[0] === 's' && seg[2] === 'coupon' ? <><Pilot /><SelectionActions scope=".pilot" onAct={(p, a) => ask(`ce passage : « ${p} »`, a)} /><ParagraphActions scope=".pilot" ask={ask} /></>
        : work ? <WorkMode subject={subject!} chapterId={params.get('c') || subject!.chapters[0].id} block={params.get('b') || undefined} onScene={s => (sceneState.current = s)} prof={prof} />
        : subject ? <Analysis subject={subject} initial={params.get('c')} onScene={s => (sceneState.current = s)} ask={ask} />
        : <Une ask={ask} />}
      {drawer && !work && (
        <aside className="d3-drawer" aria-label="Professeur">
          <header><b>Professeur</b><button className="d3-link" onClick={() => setDrawer(false)}>Fermer</button></header>
          <DrawerLog prof={prof}>
            {!prof.turns.length && !prof.live && <p className="story" style={{ fontSize: 16, color: 'var(--ink-2)' }}>Il voit le sujet ouvert, le chapitre et la position des curseurs. Chaque chiffre qu'il donne est contrôlé contre les sources du Desk.</p>}
            {prof.turns.slice(-12).map(t => <div key={t.id} className="p-turn" data-turn><div className="q">{t.question}</div><Answer t={t} /><Suggestions t={t} onAccept={() => {}} /></div>)}
            {prof.live && <div data-turn><LiveTurn live={prof.live} onStop={prof.stop} /></div>}
            {prof.err && <div className="note-warn">{prof.err}</div>}
          </DrawerLog>
          <div className="in"><Composer onSend={prof.ask} busy={prof.busy} placeholder="Ta question" autoFocus /></div>
        </aside>
      )}
      {search && <QuickSearch base="/a" onClose={() => setSearch(false)} onAsk={q => ask(q)} />}
    </div>
  )
}

/** Journal du professeur : à l'ouverture et à chaque nouvel échange, on se place au début de la réponse en cours. */
function DrawerLog({ prof, children }: { prof: ReturnType<typeof useProfessor>; children: React.ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  // on se place au début de l'échange en cours : à l'ouverture, au départ d'une question, à l'arrivée de la réponse
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const t = window.setTimeout(() => {
      const last = [...el.querySelectorAll('[data-turn]')].pop() as HTMLElement | undefined
      if (last) el.scrollTop = last.offsetTop - 8
    }, 0)
    return () => clearTimeout(t)
  }, [prof.turns.length, !!prof.live])
  return <div className="log" ref={ref}>{children}</div>
}

/** Actions du professeur sur le paragraphe ou la puce survolés : la question porte sur ce passage exact. */
export function ParagraphActions({ scope, ask }: { scope: string; ask: (q: string, a?: string) => void }) {
  const [at, setAt] = useState<{ el: HTMLElement; top: number; left: number } | null>(null)
  const hide = useRef<number>()
  useEffect(() => {
    const over = (e: MouseEvent) => {
      const t = e.target as HTMLElement
      if (t.closest('.d3-para-act')) { clearTimeout(hide.current); return }
      const el = t.closest(`${scope} p, ${scope} li`) as HTMLElement | null
      if (el && (el.textContent || '').trim().length > 30) {
        clearTimeout(hide.current)
        const r = el.getBoundingClientRect()
        setAt({ el, top: r.top + window.scrollY, left: r.right + window.scrollX + 8 })
      } else { hide.current = window.setTimeout(() => setAt(null), 350) }
    }
    document.addEventListener('mouseover', over)
    return () => document.removeEventListener('mouseover', over)
  }, [scope])
  if (!at) return null
  const text = (at.el.textContent || '').replace(/\s+/g, ' ').trim()
  return (
    <div className="d3-para-act" style={{ top: at.top, left: Math.min(at.left, window.innerWidth - 150) }} role="toolbar" aria-label="Demander au professeur sur ce passage">
      {['Explique-moi', 'Challenge-moi', 'Fais-le avec moi'].map(a => <button key={a} onClick={() => { ask(`ce passage : « ${text.slice(0, 500)} »`, a); setAt(null) }}>{a}</button>)}
    </div>
  )
}

function ThemeToggle() {
  const { prefs, setPrefs } = useDesk()
  const dark = prefs.theme === 'dark' || (prefs.theme === 'auto' && matchMedia('(prefers-color-scheme: dark)').matches)
  return <button className="d3-link" onClick={() => setPrefs({ theme: dark ? 'light' : 'dark' })} aria-label="Changer de thème">{dark ? 'Papier' : 'Encre'}</button>
}

// ---------------- un document source, passage surligné ----------------
function DocPage({ source, block }: { source: string; block?: string }) {
  return <main className="d3-une" style={{ maxWidth: 860 }}><button className="d3-link" onClick={() => history.back()}>Revenir</button><div style={{ marginTop: 10 }}><DocReader source={source} block={block} /></div></main>
}

// ---------------- un chiffre : source, définition, calcul, passage ----------------
function FactPage({ id }: { id: string }) {
  const { prefs } = useDesk()
  const [f, setF] = useState<any>(undefined)
  useEffect(() => { get<any>(`/api/fact/${encodeURIComponent(id)}`, { as_of: prefs.snapshot }).then(setF).catch(() => setF(null)) }, [id, prefs.snapshot])
  useEffect(() => { if (f) document.title = `${f.label} — Desk` }, [f?.id])
  if (f === undefined) return <main className="d3-une"><p className="fig-sub">Chargement…</p></main>
  if (f === null) return <main className="d3-une"><h2 className="hed">Pas encore publié à cette date</h2><a className="d3-link" href="#/" onClick={e => { e.preventDefault(); history.back() }}>Revenir</a></main>
  const nat: Record<string, string> = { original: 'Donnée originale', calculated: 'Donnée calculée', hypothesis: 'Hypothèse', simulation: 'Simulation', interpretation: 'Interprétation' }
  return (
    <main className="d3-une" style={{ maxWidth: 1100 }}>
      <button className="d3-link" onClick={() => history.back()}>Revenir</button>
      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) minmax(0,1.1fr)', gap: 40, marginTop: 14 }}>
        <div>
          <div className="kicker" style={{ color: f.verification === 'manual' ? 'var(--ochre)' : undefined }}>{nat[f.nature]} · {f.verification_label}</div>
          <h1 className="hed" style={{ fontSize: 36 }}>{f.label}</h1>
          <div className="bignum">{fr(f.value, f.unit === 'M$' ? 0 : Math.min((String(f.value).split('.')[1] || '').length, 3))}<small>{f.unit}</small></div>
          <table className="data" style={{ marginTop: 20 }}><tbody>
            <tr><td className="fig-sub">Définition</td><td>{f.definition}</td></tr>
            <tr><td className="fig-sub">Période</td><td>{f.period}</td></tr>
            <tr><td className="fig-sub">Publication</td><td>{fmtDate(f.published_at, true)}</td></tr>
            <tr><td className="fig-sub">Source</td><td>{f.source ? <a className="d3-link" href={f.source.url} target="_blank" rel="noreferrer">{f.source.title}</a> : 'Calcul du Desk'}</td></tr>
            {f.formula && <tr><td className="fig-sub">Calcul</td><td><div style={{ font: '14px var(--mono)' }}>{f.formula}</div>{(f.inputs || []).map((x: string) => <div key={x}><a className="d3-link" href={`#/f/${x}`}>{x}</a> : <N id={x} /></div>)}</td></tr>}
            {f.verification_detail && <tr><td className="fig-sub">Contrôle</td><td className="fig-sub">{f.verification_detail}</td></tr>}
          </tbody></table>
          <button className="d3-btn" style={{ marginTop: 16 }} onClick={() => window.dispatchEvent(new CustomEvent('desk:ask', { detail: { q: `Que mesure exactement ce chiffre et comment l'interpréter ? « ${f.label} »` } }))}>Demander au professeur</button>
        </div>
        <div style={{ borderLeft: '1px solid var(--rule)', minHeight: 300 }}>
          {f.source_id && f.block_id ? <DocReader source={f.source_id} block={f.block_id} /> : <p className="fig-sub" style={{ padding: 16 }}>{f.source_id ? 'Fait lu dans les données structurées : pas de passage de texte.' : 'Chiffre calculé : ses entrées sont listées à gauche, chacune avec sa source.'}</p>}
        </div>
      </div>
    </main>
  )
}

// ---------------- la Une ----------------
function Une({ ask }: { ask: (q: string) => void }) {
  const { recordPage } = useDesk()
  const [q, setQ] = useState('')
  useEffect(() => { document.title = 'Desk'; recordPage('La Une') }, [])
  return (
    <main className="d3-une">
      <section className="d3-lead">
        <div>
          <div className="kicker">À explorer · Finance de l'IA</div>
          <h1 className="hed">Une décote de 11 % ou de 3 % ? Les deux sont justes.</h1>
          <p className="dek">Pour financer ses centres de données, Oracle lève 20 milliards de dollars : 10 milliards en obligations, et 10 milliards en actions vendues sous le cours. Selon le jour pris pour référence, la remise accordée aux acheteurs d'actions change du simple au quadruple.</p>
          <a className="d3-btn solid" href="#/s/oracle?c=equity" style={{ textDecoration: 'none', display: 'inline-block' }}>Comprendre la différence</a>
        </div>
        <LeadMechanism />
      </section>
      <div className="d3-ask">
        <label htmlFor="ask">Que veux-tu comprendre ?</label>
        <input id="ask" value={q} onChange={e => setQ(e.target.value)} placeholder="par exemple : pourquoi Oracle paie-t-il 8,65 % sur 20 ans ?" onKeyDown={e => { if (e.key === 'Enter' && q.trim()) { ask(q.trim()); setQ('') } }} />
        <button className="d3-btn" disabled={!q.trim()} onClick={() => { ask(q.trim()); setQ('') }}>Demander</button>
      </div>
      <section className="d3-heads" aria-label="Sujets">
        <a className="d3-head" href="#/s/fed"><div className="kicker">{FED.kicker}</div><h3 className="hed">{FED.title}</h3><FedSpark /><p>{FED.teaser}</p></a>
        <a className="d3-head" href="#/s/oracle"><div className="kicker">{ORACLE.kicker}</div><h3 className="hed">{ORACLE.title}</h3><OracleSpark /><p>Capex et flux d'exploitation, trimestre par trimestre : l'écart que les 20 milliards doivent combler.</p></a>
        <a className="d3-head" href="#/a/s/svb"><div className="kicker ochre">Cas d'étude · 2023</div><h3 className="hed">SVB : la perte que le bilan ne montrait pas</h3><SvbSpark /><p>Un CET1 confortable, des titres d'État, et une perte latente presque invisible dans les ratios.</p></a>
      </section>
      <div className="d3-more"><span className="byline">Aussi :</span><a className="d3-link" href="#/a/explore">Explorer marchés, entreprises et notions</a><a className="d3-link" href="#/a/research">Reprendre mes recherches</a><a className="d3-link" href="#/w/oracle?c=bonds">Ouvrir un modèle : les obligations d'Oracle</a><a className="d3-link" href="#/memory">S'exercer (facultatif)</a></div>
    </main>
  )
}

function LeadMechanism() {
  const f = useFacts(['o_eq_price', 'o_eq_ref_oct30', 'o_eq_ref_nov2', 'c_o_disc_oct30', 'c_o_disc_nov2'])
  const [r, setR] = useState<'a' | 'b'>('a')
  if (!f.o_eq_price) return <div />
  return (
    <figure style={{ margin: 0, background: 'var(--sheet)', padding: '22px 24px', borderTop: '3px solid var(--ink)' }}>
      <div className="fig-title">Décote du prix d'émission d'Oracle</div>
      <div className="fig-sub">Choisis le cours de référence</div>
      <div className="seg" style={{ margin: '12px 0 18px' }} role="group">
        <button className={r === 'a' ? 'on' : ''} onClick={() => setR('a')}>Clôture du 30 octobre</button>
        <button className={r === 'b' ? 'on' : ''} onClick={() => setR('b')}>Clôture du 2 novembre</button>
      </div>
      <div className="bignum d3-fade" key={r}>{r === 'a' ? <N id="c_o_disc_oct30" unit="" d={1} big /> : <N id="c_o_disc_nov2" unit="" d={1} big />}<small>%</small></div>
      <div className="fig-sub" style={{ marginTop: 10 }}>prix d'émission <N id="o_eq_price" /> contre {r === 'a' ? <N id="o_eq_ref_oct30" /> : <N id="o_eq_ref_nov2" />}</div>
      {r === 'b' && <div className="note-warn" style={{ marginTop: 10 }}>Clôture du 2 novembre : saisie manuelle, à vérifier (absente des dépôts SEC).</div>}
      <figcaption className="fig-src">Prospectus 424B5 du 4 novembre 2026. Décotes calculées par le Desk.</figcaption>
    </figure>
  )
}

function Spark({ build, deps }: { build: (c: (v: string) => string) => any; deps: unknown[] }) {
  const ref = useEChart(build, deps)
  return <div ref={ref} className="spark" aria-hidden />
}
function FedSpark() {
  const s = useSeries(['DFEDTARU'])
  const d = s.DFEDTARU?.obs.filter(o => o.date >= '2025-06-01') || []
  return <Spark deps={[d.length]} build={c => d.length ? ({ animation: false, grid: { left: 0, right: 44, top: 8, bottom: 6 }, xAxis: { type: 'time', show: false }, yAxis: { type: 'value', show: false, scale: true },
    series: [{ type: 'line', step: 'end', showSymbol: false, data: d.map(o => [o.date, o.value]), lineStyle: { color: c('--ink'), width: 1.8 }, endLabel: { show: true, formatter: (p: any) => fr(p.value[1], 2) + ' %', fontSize: 11, color: c('--ink') } }] }) : null} />
}
function OracleSpark() {
  const f = useFacts(['o_capex_ytd_q1fy26', 'c_o_capex_q2fy26', 'c_o_capex_q3fy26', 'c_o_capex_q4fy26', 'o_capex_q1fy27', 'o_cfo_ytd_q1fy26', 'c_o_cfo_q2fy26', 'c_o_cfo_q3fy26', 'c_o_cfo_q4fy26', 'o_cfo_q1fy27'])
  const cap = ['o_capex_ytd_q1fy26', 'c_o_capex_q2fy26', 'c_o_capex_q3fy26', 'c_o_capex_q4fy26', 'o_capex_q1fy27'].map(k => f[k]?.value ?? null)
  const cfo = ['o_cfo_ytd_q1fy26', 'c_o_cfo_q2fy26', 'c_o_cfo_q3fy26', 'c_o_cfo_q4fy26', 'o_cfo_q1fy27'].map(k => f[k]?.value ?? null)
  return <Spark deps={[JSON.stringify(cap)]} build={c => ({ animation: false, grid: { left: 0, right: 0, top: 4, bottom: 4 }, xAxis: { type: 'category', show: false, data: cap.map((_, i) => i) }, yAxis: { type: 'value', show: false },
    series: [{ type: 'bar', data: cap, itemStyle: { color: c('--ink') }, barGap: '6%' }, { type: 'bar', data: cfo, itemStyle: { color: c('--series-2') } }] })} />
}
function SvbSpark() {
  const s = useSeries(['DGS2'], 'B')
  const d = s.DGS2?.obs.filter(o => o.date >= '2022-01-01') || []
  return <Spark deps={[d.length]} build={c => d.length ? ({ animation: false, grid: { left: 0, right: 0, top: 6, bottom: 4 }, xAxis: { type: 'time', show: false }, yAxis: { type: 'value', show: false, scale: true },
    series: [{ type: 'line', showSymbol: false, data: d.map(o => [o.date, o.value]), lineStyle: { color: c('--ochre'), width: 1.6 } }] }) : null} />
}

// ---------------- l'analyse : récit à gauche, scène à droite ----------------
function useChapters(subject: Subject) {
  const { snap } = useDesk()
  return subject.chapters.filter(c => !c.minSnap || (snap && ORD.indexOf(snap.id) >= ORD.indexOf(c.minSnap)))
}

function Analysis({ subject, initial, onScene, ask }: { subject: Subject; initial: string | null; onScene: (s: any) => void; ask: (q: string, a?: string) => void }) {
  const { recordPage } = useDesk()
  const chapters = useChapters(subject)
  const [active, setActive] = useState(initial || chapters[0]?.id)
  const refs = useRef<Record<string, HTMLElement | null>>({})
  const lock = useRef(0)
  useEffect(() => { document.title = `${subject.title} — Desk`; recordPage(subject.title) }, [subject.id])
  useEffect(() => { if (initial) setTimeout(() => refs.current[initial]?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 150) }, [initial])
  useEffect(() => {
    const io = new IntersectionObserver(es => {
      if (Date.now() < lock.current) return
      const vis = es.filter(e => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0]
      if (vis) setActive((vis.target as HTMLElement).dataset.id!)
    }, { rootMargin: '-35% 0px -55% 0px' })
    Object.values(refs.current).forEach(el => el && io.observe(el))
    return () => io.disconnect()
  }, [chapters.length])
  const ch = chapters.find(c => c.id === active) || chapters[0]
  const jump = (id: string) => { lock.current = Date.now() + 900; setActive(id); refs.current[id]?.scrollIntoView({ behavior: 'smooth', block: 'start' }) }
  return (
    <main className="d3-analysis">
      <article className="d3-story">
        <div className="kicker">{subject.kicker}</div>
        <h1 className="hed" style={{ fontSize: 44 }}>{subject.title}</h1>
        <p className="dek">{subject.dek}</p>
        <Fresh snaps={subject.snapshots} />
        <nav className="d3-chapters" aria-label="Chapitres">{chapters.map(c => <button key={c.id} className={c.id === ch?.id ? 'on' : ''} onClick={() => jump(c.id)}>{c.title}</button>)}</nav>
        {chapters.map(c => (
          <section key={c.id} data-id={c.id} ref={el => (refs.current[c.id] = el)} className={`d3-chapter p-sec ${c.id === ch?.id ? 'on' : ''}`} onClick={() => c.id !== ch?.id && jump(c.id)}>
            <h2 className="hed">{c.title}</h2>
            <div className="story">{c.story()}</div>
          </section>
        ))}
        <SelectionActions scope=".d3-story" onAct={(p, a) => ask(`ce passage : « ${p} »`, a)} />
        <ParagraphActions scope=".d3-story .story" ask={ask} />
      </article>
      <div className="d3-scene-wrap">
        {ch && <Scene subject={subject} ch={ch} onScene={onScene} />}
      </div>
    </main>
  )
}

function Scene({ subject, ch, onScene, expanded }: { subject: Subject; ch: Chapter; onScene: (s: any) => void; expanded?: boolean }) {
  return (
    <div className="d3-scene" style={{ viewTransitionName: 'scene' } as any}>
      <div className="bar">
        <div><div className="fig-title" style={{ fontSize: 17 }}>{ch.sceneTitle}</div>{ch.sceneSub && <div className="fig-sub">{ch.sceneSub}</div>}</div>
        {!expanded && <button className="d3-btn" onClick={() => go(`/w/${subject.id}?c=${ch.id}`, true)} title="Agrandir la scène : documents, données et professeur">Agrandir ↗</button>}
      </div>
      <div className="stage d3-fade" key={ch.id}>{ch.scene({ expanded, onState: s => onScene({ chapitre: ch.title, ...s }) })}</div>
    </div>
  )
}

// ---------------- mode travail : la scène agrandie ----------------
function WorkMode({ subject, chapterId, block, onScene, prof }: { subject: Subject; chapterId: string; block?: string; onScene: (s: any) => void; prof: ReturnType<typeof useProfessor> }) {
  const chapters = useChapters(subject)
  const ch = chapters.find(c => c.id === chapterId) || chapters[0]
  const docs = useMemo(() => subject.chapters.flatMap(c => c.docs), [subject.id])
  const [doc, setDoc] = useState(ch.docs[0] || docs[0])
  const [tab, setTab] = useState<'scene' | 'data'>('scene')
  useEffect(() => { setDoc(ch.docs[0] || docs[0]) }, [ch.id])
  useEffect(() => { document.title = `Mode travail — ${subject.title}` }, [subject.id])
  return (
    <main className="d3-work">
      <section aria-label="Documents">
        <div className="pane-h"><span>Documents sources</span></div>
        <div style={{ padding: '8px 16px', borderBottom: '1px solid var(--rule-2)' }}>
          {docs.length ? docs.map((d, i) => <button key={i} className="d3-link" style={{ display: 'block', margin: '4px 0', fontWeight: d === doc ? 600 : 400, color: d === doc ? 'var(--ink)' : undefined, textAlign: 'left' }} onClick={() => setDoc(d)}>{d.label}</button>) : <span className="fig-sub">Ce sujet repose sur des séries statistiques : voir l'onglet Données.</span>}
        </div>
        {doc && <DocReader source={doc.source} block={block || doc.block} />}
      </section>
      <section className="scene-big" aria-label="Scène">
        <div className="pane-h">
          <span>{subject.title}</span>
          <a className="d3-link" href={`#/s/${subject.id}?c=${ch.id}`} onClick={e => { e.preventDefault(); go(`/s/${subject.id}?c=${ch.id}`, true) }}>Revenir à l'analyse</a>
        </div>
        <div className="d3-tabs">
          {chapters.map(c => <button key={c.id} className={c.id === ch.id && tab === 'scene' ? 'on' : ''} onClick={() => { setTab('scene'); location.hash = `/w/${subject.id}?c=${c.id}` }}>{c.title}</button>)}
          <button className={tab === 'data' ? 'on' : ''} onClick={() => setTab('data')} style={{ marginLeft: 'auto' }}>Données</button>
        </div>
        {tab === 'scene' ? <Scene subject={subject} ch={ch} onScene={onScene} expanded /> : <DataTab subject={subject} />}
      </section>
      <section aria-label="Professeur">
        <div className="pane-h"><span>Professeur</span><span className="fig-sub" style={{ fontWeight: 400 }}>il voit le document, la scène et les curseurs</span></div>
        <div className="d3-coach">
          <div className="log">
            {!prof.turns.length && !prof.live && <p className="story" style={{ fontSize: 15.5, color: 'var(--ink-2)' }}>Sélectionne un passage du document ou demande-lui de vérifier un calcul de la scène.</p>}
            {prof.turns.slice(-10).map(t => <div key={t.id} className="p-turn"><div className="q">{t.question}</div><Answer t={t} /></div>)}
            {prof.live && <LiveTurn live={prof.live} onStop={prof.stop} />}
            {prof.err && <div className="note-warn">{prof.err}</div>}
          </div>
          <div className="in"><Composer onSend={prof.ask} busy={prof.busy} placeholder="Question sur le document ou la scène" /></div>
        </div>
        <SelectionActions scope=".d3-work" onAct={(p, a) => prof.ask(`ce passage : « ${p} »`, a)} />
      </section>
    </main>
  )
}

function DocReader({ source, block }: { source: string; block?: string }) {
  const { prefs } = useDesk()
  const [d, setD] = useState<any>(null)
  useEffect(() => { setD(null); get<any>(`/api/doc/${source}`, { as_of: prefs.snapshot, ...(block ? { around: block } : { limit: '120' }) }).then(setD).catch(() => setD(false)) }, [source, block, prefs.snapshot])
  useEffect(() => { if (d && block) setTimeout(() => document.getElementById(`d3b-${block}`)?.scrollIntoView({ block: 'center', behavior: 'smooth' }), 120) }, [d, block])
  if (d === false) return <p className="fig-sub" style={{ padding: 16 }}>Document pas encore publié à cette date.</p>
  if (!d) return <p className="fig-sub" style={{ padding: 16 }}>Chargement…</p>
  return (
    <div>
      <div style={{ padding: '10px 16px 6px' }}><div className="fig-title">{d.source.title}</div><div className="fig-sub">Publié le {fmtDate(d.source.published_at)} · <a className="d3-link" href={d.source.url} target="_blank" rel="noreferrer">original</a></div></div>
      {d.blocks.filter((b: any) => b.text.length > 1).map((b: any) => <div key={b.block_id} id={`d3b-${b.block_id}`} className={`doc-blk ${b.kind === 'row' ? 'row' : ''} ${b.block_id === block ? 'hit' : ''}`}>{b.text}</div>)}
    </div>
  )
}

function DataTab({ subject }: { subject: Subject }) {
  const { prefs } = useDesk()
  const [facts, setFacts] = useState<any[]>([])
  useEffect(() => {
    const ents = subject.id === 'fed' ? ['fomc'] : ['oracle', 'credit', 'equity', 'mandatory-convertible', 'fcf']
    Promise.all(ents.map(e => get<any>('/api/facts', { as_of: prefs.snapshot, entity: e }).then(r => r.facts))).then(rs => {
      const m = new Map(); rs.flat().forEach((f: any) => m.set(f.id, f)); setFacts([...m.values()])
    })
  }, [subject.id, prefs.snapshot])
  const csv = () => {
    const rows = [['libellé', 'valeur', 'unité', 'période', 'publication', 'nature', 'contrôle', 'source'], ...facts.map(f => [f.label, String(f.value).replace('.', ','), f.unit, f.period, f.published_at, f.nature_label, f.verification_label, f.source?.title || 'calcul'])]
    const blob = new Blob(['﻿' + rows.map(r => r.map(x => `"${String(x ?? '').replace(/"/g, '""')}"`).join(';')).join('\n')], { type: 'text/csv;charset=utf-8' })
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `desk_${subject.id}_donnees.csv`; a.click()
  }
  return (
    <div style={{ padding: '14px 18px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}><div className="fig-title">Tous les chiffres du sujet, à la date des données</div><button className="d3-btn" onClick={csv}>Exporter (CSV)</button></div>
      <table className="data" style={{ marginTop: 10 }}>
        <thead><tr><th>Chiffre</th><th className="r">Valeur</th><th>Période</th><th>Contrôle</th></tr></thead>
        <tbody>{facts.map(f => <tr key={f.id}><td>{f.label}</td><td className="r"><N fact={f} /></td><td className="fig-sub">{f.period}</td><td className="fig-sub" style={{ color: f.verification === 'manual' ? 'var(--ochre)' : undefined }}>{f.verification_label}</td></tr>)}</tbody>
      </table>
      {subject.id === 'fed' && <p className="fig-src">Les séries (taux, inflation, emploi) sont dans les scènes ; leurs vintages ALFRED sont consultables au clic sur chaque valeur.</p>}
    </div>
  )
}
