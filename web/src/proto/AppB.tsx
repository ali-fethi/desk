// Prototype B — « La Conversation » : on part d'une question ; le Desk répond par blocs vivants (chiffres, curseurs,
// démonstrations) qu'on fait apparaître à la demande ; le professeur parle dans le même fil ; les objets ouverts s'épinglent.
import { useEffect, useRef, useState } from 'react'
import { useDesk } from '../store'
import { Explore, Fiche, MyResearch } from './explore'
import { Answer, Composer, Fresh, HoverActions, LiveTurn, N, SelectionActions, Suggestions, useProfessor, type LabState } from './kit'
import { FactSheet, Menu, QuickSearch, useKeep } from './shell'
import { SUBJECT, useSections } from './subject'
import { WorkMode } from './work'

const B = '/b'
type Item = { kind: 'section'; id: string } | { kind: 'turn'; id: string } | { kind: 'user'; text: string }

export default function AppB({ seg, params }: { seg: string[]; params: URLSearchParams }) {
  const { go } = useDesk()
  const [search, setSearch] = useState(false)
  const [pending, setPending] = useState<string | null>(null)
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setSearch(s => !s) } }
    window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k)
  }, [])
  if (seg[1] === 'work') return <WorkMode src={params.get('doc') || '10k-2022'} anchor={params.get('b') || undefined} back={() => history.length > 1 ? history.back() : go(`${B}/s/svb`)} />
  let page: React.ReactNode
  if (seg[1] === 's') page = <Thread firstQuestion={pending} clearFirst={() => setPending(null)} />
  else if (seg[1] === 'e') page = <Fiche id={seg[2]} base={B} />
  else if (seg[1] === 'explore') page = <Explore base={B} />
  else if (seg[1] === 'research') page = <MyResearch base={B} />
  else if (seg[1] === 'fact') page = <FactSheet id={seg[2]} />
  else page = <Home onQuestion={q => { setPending(q); go(`${B}/s/svb`) }} />
  return (
    <div className="p-root" style={{ minHeight: '100vh' }}>
      <header className="p-top">
        <a className="p-brand" href={`#${B}`}>Desk</a>
        <span className="p-spacer" />
        <button className="p-link" onClick={() => setSearch(true)}>Rechercher <kbd style={{ font: '11px var(--mono)', opacity: .6 }}>⌘K</kbd></button>
        <a className="p-link" href={`#${B}/explore`}>Explorer</a>
        <a className="p-link" href={`#${B}/research`}>Mes recherches</a>
        <Menu />
      </header>
      {page}
      {search && <QuickSearch base={B} onClose={() => setSearch(false)} onAsk={q => { setPending(q); go(`${B}/s/svb`) }} />}
    </div>
  )
}

function Home({ onQuestion }: { onQuestion: (q: string) => void }) {
  const { recordPage } = useDesk()
  const [q, setQ] = useState('')
  useEffect(() => { document.title = 'Desk'; recordPage('Accueil') }, [])
  return (
    <div className="p-wrap" style={{ maxWidth: 760, paddingTop: '8vh' }}>
      <a href={`#${B}/s/svb`} style={{ textDecoration: 'none' }}>
        <div className="p-card" style={{ display: 'flex', gap: 22, alignItems: 'center', padding: '20px 24px' }}>
          <div style={{ font: '600 56px/1 var(--sans)', letterSpacing: '-0.03em', whiteSpace: 'nowrap' }}><N id={SUBJECT.headline} unit="" big /><small style={{ fontSize: 24 }}>%</small></div>
          <div><div className="p-small" style={{ color: 'var(--n-hypothesis)', fontWeight: 600 }}>{SUBJECT.kicker}</div><div style={{ font: '500 18px/1.35 var(--serif)' }}>{SUBJECT.question}</div></div>
        </div>
      </a>
      <h1 style={{ textAlign: 'center', margin: '44px 0 16px', fontSize: 30 }}>Que veux-tu comprendre ?</h1>
      <div className="p-composer" style={{ padding: '12px 12px 12px 18px', borderRadius: 18 }}>
        <textarea rows={1} value={q} onChange={e => setQ(e.target.value)} placeholder="Ex. : pourquoi une banque peut-elle être solvable sur le papier et fragile en réalité ?" autoFocus
          onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && q.trim()) { e.preventDefault(); onQuestion(q.trim()) } }} style={{ fontSize: 16 }} aria-label="Ta question" />
        <button className="p-btn primary" disabled={!q.trim()} onClick={() => onQuestion(q.trim())}>Demander</button>
      </div>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', justifyContent: 'center', marginTop: 16 }}>
        <a className="p-chip" style={{ textDecoration: 'none' }} href={`#${B}/s/svb`}>Ouvrir l'énigme SVB</a>
        <a className="p-chip" style={{ textDecoration: 'none' }} href={`#${B}/explore`}>Explorer marchés et entreprises</a>
        <a className="p-chip" style={{ textDecoration: 'none' }} href={`#${B}/research`}>Reprendre mes recherches</a>
        <a className="p-chip" style={{ textDecoration: 'none' }} href={`#${B}/work?doc=10k-2022&b=b02041`}>Ouvrir un modèle</a>
      </div>
    </div>
  )
}

const OFFERS: Record<string, string> = {
  estimate: 'Laisse-moi estimer d\'abord', lab: 'Fais bouger les taux', mechanism: 'Explique le mécanisme', proof: 'Montre la démonstration',
  invisible: 'Pourquoi les ratios ne la voient pas ?', liabilities: 'Et les dépôts ?', after: 'Que se passe-t-il ensuite ?', 'after-b': 'Et la réponse des autorités ?', docs: 'Les documents sources',
}

function Thread({ firstQuestion, clearFirst }: { firstQuestion: string | null; clearFirst: () => void }) {
  const { recordPage, go, overrides, setOverrides } = useDesk()
  const sections = useSections()
  const keep = useKeep()
  const lab = useRef<LabState | null>(null)
  const [items, setItems] = useState<Item[]>([{ kind: 'section', id: 'kpis' }])
  const opened = items.filter(i => i.kind === 'section').map(i => (i as any).id)
  const prof = useProfessor(() => ({ analyse: SUBJECT.title, blocs_ouverts: opened, curseur_de_taux: lab.current }))
  const end = useRef<HTMLDivElement>(null)
  const seen = useRef(-1)
  useEffect(() => { document.title = SUBJECT.title + ' — Desk'; recordPage('Fil SVB') }, [])
  useEffect(() => { if (firstQuestion) { send(firstQuestion); clearFirst() } }, [firstQuestion])
  useEffect(() => { // nouvelles réponses du professeur ajoutées au fil
    if (prof.base < 0) return
    if (seen.current < 0) { seen.current = prof.base; return }
    if (prof.turns.length > seen.current) { const nt = prof.turns.slice(seen.current); seen.current = prof.turns.length; setItems(it => [...it, ...nt.map(t => ({ kind: 'turn' as const, id: t.id }))]) }
  }, [prof.turns.length, prof.base])
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [items.length, prof.busy])
  function send(q: string, action?: string) { setItems(it => [...it, { kind: 'user', text: action ? `${action} : ${q.length > 140 ? q.slice(0, 140) + '…' : q}` : q }]); prof.ask(q, action) }
  const open = (id: string) => setItems(it => [...it, { kind: 'user', text: OFFERS[id] }, { kind: 'section', id }])
  const [more, setMore] = useState(false)
  const nextAll = sections.filter(s => !opened.includes(s.id) && OFFERS[s.id])
  const next = more ? nextAll : nextAll.slice(0, 3)
  return (
    <div className="p-wrap" style={{ maxWidth: 1180 }}>
      <div className="p-thread">
        <div style={{ padding: '18px 0 4px' }}>
          <div className="p-small" style={{ color: 'var(--n-hypothesis)', fontWeight: 600 }}>{SUBJECT.kicker}</div>
          <h1 style={{ margin: '4px 0 8px' }}>{SUBJECT.title}</h1>
          <Fresh />
        </div>
        {items.map((it, k) => {
          if (it.kind === 'user') return <div key={k} className="p-msg user"><div>{it.text}</div></div>
          if (it.kind === 'turn') { const t = prof.turns.find(x => x.id === it.id); return t ? <div key={k} className="p-msg"><div className="who">Professeur</div><div className="p-turn" style={{ padding: 0 }}><Answer t={t} /><Suggestions t={t} onAccept={s => setOverrides({ ...overrides, [s.cell]: { value: s.after.value ?? undefined, formula: s.after.formula ?? undefined, at: new Date().toISOString() } })} /></div></div> : null }
          const s = sections.find(x => x.id === it.id)
          if (!s) return null
          return (
            <div key={k} className="p-msg p-sec">
              {s.kind !== 'kpis' && <HoverActions onAct={a => send(`« ${s.title} »`, a)} />}
              <div className="who">Desk · {s.title}</div>
              <div className={s.kind === 'lab' || s.kind === 'kpis' ? 'p-card' : ''} style={s.kind === 'kpis' ? { padding: 14 } : undefined}>{s.body({ onLab: st => (lab.current = st) })}</div>
            </div>
          )
        })}
        {prof.live && <div className="p-msg"><div className="who">Professeur</div><LiveTurn live={prof.live} /></div>}
        <SelectionActions onAct={(passage, a) => send(`« ${passage} »`, a)} />
        {prof.err && <div className="p-warn">{prof.err}</div>}
        <div ref={end} />
        <div className="p-dock">
          {next.length > 0 && <div className="p-actions" style={{ marginBottom: 10 }}>{next.map(s => <button key={s.id} className="p-chip" onClick={() => { open(s.id); setMore(false) }}>{OFFERS[s.id]}</button>)}
            {!more && nextAll.length > 3 && <button className="p-link p-small" onClick={() => setMore(true)}>autres pistes ({nextAll.length - 3})</button>}</div>}
          <Composer onSend={send} busy={prof.busy} placeholder="Réponds, demande, objecte…" />
        </div>
      </div>
      <aside className="p-pins" aria-label="Objets ouverts">
        <div className="p-tiny p-muted">Ouvert dans ce fil</div>
        {opened.includes('lab') && <div className="p-pin"><b>Curseur de taux</b><span className="p-muted">{lab.current ? `${lab.current.shock > 0 ? '+' : ''}${lab.current.shock} pb` : ''}</span></div>}
        <div className="p-pin"><b>10-K 2022 de SVB</b><span className="p-muted">source principale</span></div>
        <button className="p-btn primary" onClick={() => go(`${B}/work?doc=10k-2022&b=b02041`)}>Passer en mode travail</button>
        <button className="p-btn ghost" onClick={() => keep(SUBJECT.title)}>Garder ce fil</button>
      </aside>
    </div>
  )
}
