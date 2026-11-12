// Prototype A — « Le Journal » : on lit une analyse qui se déplie ; on manipule dans le texte ; le professeur est à portée de main.
import { useEffect, useRef, useState } from 'react'
import { useDesk } from '../store'
import { Explore, Fiche, MyResearch } from './explore'
import { Answer, Composer, Fresh, HoverActions, LiveTurn, N, SelectionActions, Suggestions, useProfessor, type LabState } from './kit'
import { FactSheet, Menu, QuickSearch, useKeep } from './shell'
import { SUBJECT, useSections } from './subject'
import { WorkMode } from './work'

const B = '/a'

export default function AppA({ seg, params }: { seg: string[]; params: URLSearchParams }) {
  const { go, overrides, setOverrides } = useDesk()
  const [search, setSearch] = useState(false)
  const [sheet, setSheet] = useState(false)
  const [seed, setSeed] = useState<{ q: string; action?: string } | null>(null)
  const lab = useRef<LabState | null>(null)
  const objects = () => ({ analyse_ouverte: seg[1] === 's' ? SUBJECT.title : null, curseur_de_taux: lab.current, page: location.hash })
  const prof = useProfessor(objects)
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setSearch(s => !s) }
      if (e.key === '/' && !(e.target as HTMLElement).closest('input,textarea')) { e.preventDefault(); setSheet(true) }
      if (e.key === 'Escape') setSheet(false)
    }
    window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k)
  }, [])
  useEffect(() => { if (seed) { setSheet(true); prof.ask(seed.q, seed.action); setSeed(null) } }, [seed])
  const askAbout = (q: string, action?: string) => setSeed({ q, action })

  if (seg[1] === 'work') return <WorkMode src={params.get('doc') || '10k-2022'} anchor={params.get('b') || undefined} back={() => history.length > 1 ? history.back() : go(`${B}/s/svb`)} />

  let page: React.ReactNode
  if (seg[1] === 's') page = <Analysis onLab={s => (lab.current = s)} askAbout={askAbout} />
  else if (seg[1] === 'e') page = <Fiche id={seg[2]} base={B} />
  else if (seg[1] === 'explore') page = <Explore base={B} />
  else if (seg[1] === 'research') page = <MyResearch base={B} />
  else if (seg[1] === 'fact') page = <FactSheet id={seg[2]} />
  else page = <Home onAsk={() => setSheet(true)} />

  return (
    <div className="p-root" style={{ minHeight: '100vh' }}>
      <header className="p-top">
        <a className="p-brand" href={`#${B}`}>Desk</a>
        <button className="p-search" onClick={() => setSearch(true)}>Rechercher une entreprise, un marché, une notion<kbd>⌘K</kbd></button>
        <span className="p-spacer" />
        <a className="p-link" href={`#${B}/explore`}>Explorer</a>
        <a className="p-link" href={`#${B}/research`}>Mes recherches</a>
        <Menu />
      </header>
      {page}
      {!sheet && <button className="p-fab" onClick={() => setSheet(true)}>Demander au professeur <kbd>/</kbd></button>}
      {sheet && (
        <aside className="p-sheet" aria-label="Professeur">
          <header><b>Professeur</b><button className="p-link" onClick={() => setSheet(false)}>Fermer</button></header>
          <div className="log">
            {!prof.turns.length && <p className="p-small p-muted">Pose une question, ou choisis une façon de travailler. Il voit ce que tu as ouvert (l'analyse, la position du curseur, le modèle).</p>}
            {prof.turns.map(t => <div key={t.id} className="p-turn"><div className="q">{t.question}</div><Answer t={t} /><Suggestions t={t} onAccept={s => setOverrides({ ...overrides, [s.cell]: { value: s.after.value ?? undefined, formula: s.after.formula ?? undefined, at: new Date().toISOString() } })} /></div>)}
            {prof.live && <LiveTurn live={prof.live} />}
            {prof.err && <div className="p-warn">{prof.err}</div>}
          </div>
          <div className="in"><Composer onSend={prof.ask} busy={prof.busy} placeholder="Ta question" autoFocus /></div>
        </aside>
      )}
      {search && <QuickSearch base={B} onClose={() => setSearch(false)} onAsk={q => askAbout(q)} />}
    </div>
  )
}

function Home({ onAsk }: { onAsk: () => void }) {
  const { recordPage } = useDesk()
  useEffect(() => { document.title = 'Desk'; recordPage('Accueil') }, [])
  return (
    <div className="p-wrap" style={{ paddingTop: 28 }}>
      <a href={`#${B}/s/svb`} style={{ textDecoration: 'none' }}>
        <div className="p-discovery">
          <div className="big"><N id={SUBJECT.headline} unit="" big /><small>%</small></div>
          <div>
            <div className="kicker">{SUBJECT.kicker}</div>
            <div className="q">{SUBJECT.question}</div>
            <div className="p-small p-muted" style={{ marginTop: 8 }}>{SUBJECT.headlineLabel}</div>
            <div style={{ marginTop: 14 }}><span className="p-btn primary">Ouvrir l'analyse</span></div>
          </div>
        </div>
      </a>
      <div className="p-entries">
        <button className="p-entry" onClick={onAsk}><b>Poser une question</b><span>Le professeur répond à partir des sources</span></button>
        <a className="p-entry" href={`#${B}/explore`}><b>Explorer</b><span>Marchés, entreprises, notions</span></a>
        <a className="p-entry" href={`#${B}/research`}><b>Reprendre mes recherches</b><span>Ce que tu as gardé</span></a>
        <a className="p-entry" href={`#${B}/work?doc=10k-2022&b=b02041`}><b>Ouvrir un modèle</b><span>Choc de taux sur les titres de SVB</span></a>
      </div>
      <div className="p-small p-muted" style={{ marginTop: 26 }}>Si tu veux un parcours (facultatif) :
        <a href={`#${B}/s/svb`} style={{ marginLeft: 8 }}>revivre mars 2023 à trois dates</a> ·
        <a href="#/memory" style={{ marginLeft: 6 }}>t'exercer sur la duration</a>
      </div>
    </div>
  )
}

function Analysis({ onLab, askAbout }: { onLab: (s: LabState) => void; askAbout: (q: string, a?: string) => void }) {
  const { recordPage, go } = useDesk()
  const sections = useSections()
  const keep = useKeep()
  useEffect(() => { document.title = SUBJECT.title + ' — Desk'; recordPage('Analyse SVB') }, [])
  return (
    <div className="p-wrap" style={{ paddingTop: 18 }}>
      <div className="p-read">
        <div className="p-small" style={{ color: 'var(--n-hypothesis)', fontWeight: 600 }}>Analyse · banque</div>
        <h1 style={{ margin: '6px 0 10px' }}>{SUBJECT.title}</h1>
        <p style={{ font: '400 19px/1.5 var(--serif)', color: 'var(--ink-2)', margin: '0 0 10px' }}>{SUBJECT.question}</p>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}><Fresh /></div>
        <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
          <button className="p-btn" onClick={() => go(`${B}/work?doc=10k-2022&b=b02041`)}>Passer en mode travail</button>
          <button className="p-btn ghost" onClick={() => keep(SUBJECT.title)}>Garder</button>
        </div>
      </div>
      {sections.map(s => {
        const deep = s.kind === 'deep' || s.kind === 'docs'
        const act = (a: string) => askAbout(`la partie « ${s.title} » de l'analyse SVB`, a)
        const inner = <>{s.body({ onLab })}
          {s.kind === 'lab' && <div style={{ marginTop: 12 }}><button className="p-link p-small" onClick={() => go(`${B}/work?doc=10k-2022&b=b01314`)}>Ouvrir avec le modèle et le 10-K</button></div>}</>
        return (
          <section key={s.id} className="p-sec" style={{ marginTop: 34, maxWidth: s.kind === 'lab' || s.kind === 'kpis' ? 1000 : 720 }}>
            {s.kind !== 'kpis' && s.kind !== 'estimate' && <HoverActions onAct={act} />}
            {deep ? <details className="p-deeper"><summary>{s.title} <span className="p-muted" style={{ fontWeight: 400, marginLeft: 8 }}>{s.teaser}</span></summary>{inner}</details>
              : <><h2 style={{ marginBottom: 12, paddingRight: 330 }}>{s.title}</h2>{s.kind === 'lab' ? <div className="p-card">{inner}</div> : inner}</>}
          </section>
        )
      })}
      <SelectionActions onAct={(passage, a) => askAbout(`ce passage de l'analyse : « ${passage} »`, a)} />
    </div>
  )
}
