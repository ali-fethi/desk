// Page d'un événement, composée par le rédacteur en chef (veille/redaction.py → events.page) et rendue avec l'identité du design
// d'origine. Une seule expérience à profondeur variable : en quelques secondes, ce qui s'est passé et pourquoi ça compte (titre,
// chapeau, statut, visuel central) ; puis, si l'on veut, manipuler le visuel, lire les blocs et leur « approfondir », interroger le
// professeur, qui reçoit ce que le lecteur regarde et manipule. Rien d'interne n'est affiché ; sources et calculs restent accessibles.
import { useEffect, useRef, useState } from 'react'
import { get, send } from '../api'
import { MechanismView, ValoContext, figTxt, type Fig } from '../live/mechanisms'
import { Explorer } from './Explorer'
import '../live/live.css'
import './design.css'

type Visual = { type: string; legende: string; a_explorer: string; series?: string[]; avant?: number; apres?: number; annotations?: { date: string; texte: string }[];
  mesure?: string[] | null; mechanism?: any; etapes?: { date: string; texte: string }[]; figs?: number[] }
type Block = { type: string; titre: string; corps: string[]; approfondir: string[]; items: any; visuel?: Visual }
type Page = { idee_centrale: string; profondeur: string; titre: string; chapeau: string; statut: string; statut_detail: string; visuel: Visual | null;
  blocs: Block[]; pistes: string[]; figures: (Fig & { nature?: string; source_publisher?: string; calc?: any })[]; sources: any[] }

const day = (iso?: string) => (iso ? new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' }) : '')
const plain = (s: string) => String(s || '').replace(/\s*\[(?!cours:)[^\]]{1,160}\]/g, '').replace(/\*\*([^*]+)\*\*/g, '$1')
const STATUT: Record<string, string> = { 'confirmé': 'Confirmé', 'partiellement confirmé': 'Partiellement confirmé', 'rapporté': 'Rapporté, non confirmé' }
const LECT: Record<string, string> = { 'établi': 'établi', 'calculé': 'calculé', 'rapporté': 'rapporté', 'hypothèse': 'hypothèse', 'non démontré': 'non démontré' }
const ROLE: Record<string, string> = { primaire: 'Source primaire', presse: 'Presse', donnees: 'Données du Desk', importe: 'Article apporté' }

// deux phrases qui disent la même chose (mots communs) : on n'affiche pas la seconde
function similar(a: string, b: string) {
  const w = (s: string) => new Set(s.toLowerCase().match(/[a-zà-ÿ]{4,}/g) || [])
  const A = w(a), B = w(b)
  const inter = [...A].filter(x => B.has(x)).length
  return inter / Math.max(1, Math.min(A.size, B.size)) > 0.6
}

function natureOf(f: any) {
  if (f.calc) return `Calcul du Desk : ${String(f.calc.formula).replace(/\./g, ',')}`
  if (f.nature === 'rapporte') return `Rapporté par ${f.source_publisher || 'la presse'}`
  return `Vérifié${f.source_publisher ? ` : ${f.source_publisher}` : ''}${f.quote ? ` — « ${String(f.quote).slice(0, 140)} »` : ''}`
}

function VisualView({ v, page, eventDay, onState }: { v: Visual; page: Page; eventDay: string; onState: (s: any) => void }) {
  if (v.type === 'series' && v.series) return <Explorer series={v.series} eventDate={eventDay} before={v.avant} after={v.apres} annotations={v.annotations} measure={v.mesure} onState={onState} />
  if (v.type === 'mecanisme' && v.mechanism) return <MechanismView m={v.mechanism} figs={page.figures as Fig[]} onState={onState} />
  if (v.type === 'chronologie' && v.etapes) return (
    <ol className="ep-chrono">{v.etapes.map((e, i) => <li key={i} className={e.date.slice(0, 10) === eventDay ? 'now' : ''}><time>{day(e.date)}</time><span>{e.texte}</span></li>)}</ol>)
  if (v.type === 'chiffres' && v.figs) return <div className="ep-tiles">{v.figs.map(i => page.figures[i]).filter(Boolean).map(f => <div key={f.id} title={natureOf(f)}><b>{figTxt(f as Fig)}</b><span>{f.label}</span></div>)}</div>
  return null
}

function Depth({ items }: { items: string[] }) {
  const [open, setOpen] = useState(false)
  if (!items?.length) return null
  return <div className={`ep-depth${open ? ' open' : ''}`}>
    <button onClick={() => setOpen(!open)} aria-expanded={open}>{open ? 'Refermer' : 'Approfondir'}</button>
    {open && <div className="ep-depth-body">{items.map((t, i) => <p key={i}>{t}</p>)}</div>}
  </div>
}

const fmtPrecDate = (d: string) => /^\d{4}-\d{2}-\d{2}$/.test(d || '') ? new Date(d).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })
  : /^\d{4}-\d{2}$/.test(d || '') ? new Date(d + '-01').toLocaleDateString('fr-FR', { month: 'long', year: 'numeric' }) : d

// Page vivante : l'analyse reste datée ; ce bloc dit ce qui a suivi (épisodes, autres événements, séries du Desk depuis la page)
function Suite({ s }: { s: any }) {
  if (!s || s.vide) return null
  const d = (x: string) => new Date(x).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long' })
  return (
    <aside className="ep-suite" aria-label="Ce qui a suivi">
      <b>Depuis cette analyse du {d(s.depuis)}</b>
      <ul>
        {s.donnees.map((x: any) => <li key={x.serie}><span>{x.label}</span> {x.texte} <em>{x.variation}</em></li>)}
        {s.episodes.map((x: any) => <li key={x.event_id}><span>{d(x.date)}</span> <a href={`#/e/${x.event_id}`}>{x.titre}</a>{x.change ? ` : ${x.change}` : ''}</li>)}
        {s.autres.map((x: any) => <li key={x.event_id}><span>{d(x.date)}</span> <a href={`#/e/${x.event_id}`}>{x.titre}</a></li>)}
      </ul>
    </aside>
  )
}

// Valorisation calculée par le Desk : chaque multiple avec ses composantes, ses ajustements et ses contrôles
function Valorisation({ v }: { v: any }) {
  if (!v || !(v.composantes || []).length) return null
  const d = (x: string) => new Date(x).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long' })
  return (
    <section className="ep-railbox ep-valo"><h3>Valorisation au {d(v.quote.session)}</h3>
      {v.multiples.length > 0 && <dl className="m">{v.multiples.map((m: any) => <div key={m.label}><dt>{m.label}</dt><dd>{m.valeur}</dd></div>)}</dl>}
      <details><summary>Comment se calcule-t-elle</summary>
        <dl>{v.composantes.map((c: any) => <div key={c.cle}><dt>{c.label}</dt><dd>{c.valeur}<small>{c.detail}</small></dd></div>)}</dl>
        {v.ajustements.map((a: string) => <p key={a} className="adj">{a}</p>)}
        {v.multiples.map((m: any) => <p key={m.label} className="adj">{m.label} = {m.formule}.</p>)}
      </details>
      {v.controles.map((k: any) => <p key={k.texte} className={`ctl s-${k.statut === 'ok' ? 'ok' : k.statut === 'limite' ? 'lim' : 'chk'}`}><b>{k.statut === 'ok' ? 'Contrôle' : k.statut === 'limite' ? 'Limite' : 'À vérifier'}.</b> {k.texte}</p>)}
      <small className="src">Comptes {v.source}, cours trouvé par recherche web ({v.quote.source}).</small>
    </section>
  )
}

function BlockView({ b, page, eventDay, onState }: { b: Block; page: Page; eventDay: string; onState: (k: string, s: any) => void }) {
  const it = b.items
  return (
    <section className={`ep-block ep-${b.type}`}>
      {!(b.type === 'concept' && it?.terme && b.titre.toLowerCase().includes(String(it.terme).toLowerCase().slice(0, 12))) && <h2>{b.titre}</h2>}
      {b.type === 'concept' && it?.terme && <h2>Notion</h2>}
      {b.type === 'concept' && it && <div className="ep-concept"><div className="term">{it.terme}</div><p className="def">{it.definition}</p>{it.ici && <p className="ici"><b>Ici.</b> {it.ici}</p>}</div>}
      {b.corps.filter(t => !(b.type === 'concept' && it?.definition && similar(t, it.definition))).map((t, i) => <p key={i} className="ep-p">{t}</p>)}
      {b.type === 'lecture' && Array.isArray(it) && <ul className="ep-read">{it.map((x: any, i: number) => <li key={i}>
        <span className={`ep-st st-${(x.statut || '').replace(/[^a-zé]/g, '')}`}>{LECT[x.statut] || x.statut}</span>
        <div><p>{x.affirmation}</p>{x.appui && <small>{x.appui}</small>}</div></li>)}</ul>}
      {b.type === 'acteurs' && Array.isArray(it) && <div className="ep-actors">{it.map((x: any, i: number) => <div key={i}><b>{x.acteur}</b><span>{x.position}</span><p>{x.enjeu}</p></div>)}</div>}
      {b.type === 'precedent' && Array.isArray(it) && <ul className="ep-prec">{it.map((x: any, i: number) => <li key={i}>
        <time>{fmtPrecDate(x.date)}</time><div><p className="fait">{x.fait}</p>{x.ce_qui_eclaire && <p>{x.ce_qui_eclaire}</p>}
        <p className="diff"><b>Ce qui limite l'analogie.</b> {x.differences}</p>{x.source && <small>Source : {x.source}</small>}</div></li>)}</ul>}
      {b.type === 'inconnues' && Array.isArray(it) && <ul className="ep-unknown">{it.map((x: any, i: number) => <li key={i}><b>{x.manque}</b><span>{x.ce_que_ca_changerait}</span></li>)}</ul>}
      {b.type === 'visuel' && b.visuel && <figure className="ep-fig"><VisualView v={b.visuel} page={page} eventDay={eventDay} onState={s => onState(b.titre, s)} />
        {b.visuel.legende && <figcaption>{b.visuel.legende}</figcaption>}{b.visuel.a_explorer && <p className="ep-try">{b.visuel.a_explorer}</p>}</figure>}
      <Depth items={b.approfondir} />
    </section>
  )
}

function ProfPanel({ eventId, page, state }: { eventId: string; page: Page; state: React.MutableRefObject<Record<string, any>> }) {
  // une seule barre de question : celle du bandeau d'origine (événement « desk:ask ») ; la réponse s'ouvre dessous, comme dans le design
  const [turns, setTurns] = useState<{ q: string; a: string }[]>([])
  const [busy, setBusy] = useState(false)
  const [open, setOpen] = useState(false)
  const turnsRef = useRef(turns); turnsRef.current = turns
  useEffect(() => {
    const h = async (ev: Event) => {
      const question = String((ev as CustomEvent).detail?.q || '').trim()
      if (!question) return
      setBusy(true); setOpen(true)
      try {
        const d = await send<any>('POST', '/api/professor/ask', { question, context: { snapshot: 'F3', event_id: eventId, mode: 'copilot', register: 'auto',
          page: { route: location.hash, title: page.titre, idee_centrale: page.idee_centrale },
          objets_ouverts: { ce_que_le_lecteur_manipule: state.current, echanges_precedents: turnsRef.current.slice(-3) } } })
        setTurns(t => [...t, { q: question, a: plain(d.turn?.answer || d.error || 'Pas de réponse.') }])
      } catch { setTurns(t => [...t, { q: question, a: 'La réponse n’a pas pu être générée. Renvoie ta question.' }]) } finally { setBusy(false) }
    }
    window.addEventListener('desk:ask', h)
    return () => window.removeEventListener('desk:ask', h)
  }, [eventId])
  if (!open) return null
  return (
    <div className="ep-prof-panel" role="dialog" aria-label="Professeur">
      <button className="ep-prof-close" onClick={() => setOpen(false)} aria-label="Refermer">×</button>
      {turns.map((t, i) => <div key={i} className="ep-turn"><div className="q">{t.q}</div><div className="a">{t.a}</div></div>)}
      {busy && <div className="ep-turn"><div className="a muted">Le professeur lit la page, les données et ce que tu as manipulé…</div></div>}
    </div>
  )
}

export function EventPage({ id }: { id: string }) {
  const [e, setE] = useState<any>(null)
  const [err, setErr] = useState('')
  const state = useRef<Record<string, any>>({})
  useEffect(() => {
    get<any>(`/api/veille/event/${id}`).then(r => {
      if (r.article && !location.search.includes('page=1')) { location.replace(r.article); return }   // article interactif conçu dans Claude Design
      setE(r); document.title = `${r.page?.titre || r.title} — Desk`
    }).catch(x => setErr(String(x)))
    send('POST', `/api/veille/event/${id}/view`, {}).catch(() => {})
    window.scrollTo(0, 0)
  }, [id])
  if (err) return <main className="ep"><p className="ep-p">Événement introuvable.</p></main>
  if (!e) return <main className="ep"><p className="dx-note">Chargement…</p></main>
  const page: Page | null = e.page
  const eventDay = (e.source_published_at || '').slice(0, 10)
  if (!page) return <main className="ep"><header className="ep-head"><h1 className="ep-title">{e.card?.headline || e.title}</h1><p className="ep-lede">{e.card?.dek}</p></header></main>
  const keyFigs = ((page as any).chiffres_cles?.length ? (page as any).chiffres_cles.map((i: number) => page.figures[i]).filter(Boolean) : page.figures.filter(f => !f.calc).slice(0, 4)) as Page['figures']
  const th = e.histoire
  const onState = (k: string) => (s: any) => { state.current = { ...state.current, [k]: s } }
  const simple = page.profondeur === 'simple'
  return (
    <ValoContext.Provider value={e.valorisation}>
    <main className="ep">
      <header className="ep-head">
        <div className="ep-meta"><span className="ep-chip">{(page as any).rubrique || e.category}{((page as any).zone || e.zone) ? `, ${(page as any).zone || e.zone}` : ''}</span><span>{day(e.source_published_at)}</span>
          <span className={`ep-status s-${page.statut.replace(/\s/g, '-')}`} title={page.statut_detail}>{STATUT[page.statut] || page.statut}</span>
          {e.card?.attribution && <span className="ep-attr">{e.card.attribution}</span>}</div>
        <h1 className="ep-title">{page.titre}</h1>
        <p className="ep-lede">{page.chapeau}</p>
        {page.statut !== 'confirmé' && page.statut_detail && <p className="ep-statusline">{page.statut_detail}</p>}
        <Suite s={e.suite} />
      </header>
      {page.visuel && <section className={`ep-hero${keyFigs.length && page.visuel.type !== 'chiffres' ? '' : ' solo'}`}>
        <figure className="ep-fig ep-fig-hero"><VisualView v={page.visuel} page={page} eventDay={eventDay} onState={onState('visuel_central')} />
          {page.visuel.legende && <figcaption>{page.visuel.legende}</figcaption>}
          {page.visuel.a_explorer && <p className="ep-try">{page.visuel.a_explorer}</p>}</figure>
        {keyFigs.length > 0 && page.visuel.type !== 'chiffres' && <aside className="ep-keys" aria-label="Chiffres clés">{keyFigs.map(f => <div key={f.id} title={natureOf(f)}>
          <b>{figTxt(f as Fig)}</b><span>{(f as any).court || f.label}</span><small>{f.calc ? 'calcul du Desk' : f.nature === 'rapporte' ? `rapporté par ${f.source_publisher}` : f.source_publisher ? `vérifié, ${f.source_publisher}` : 'vérifié'}</small></div>)}</aside>}
      </section>}
      <div className={`ep-body${simple ? ' simple' : ''}`}>
        <div className="ep-main">{page.blocs.map((b, i) => <BlockView key={i} b={b} page={page} eventDay={eventDay} onState={(k, s) => onState(k)(s)} />)}</div>
        <aside className="ep-rail">
          <Valorisation v={e.valorisation} />
          {th && <section className="ep-railbox"><h3>Son histoire</h3><a className="ep-thread" href={`#/h/${th.thread.id}`}><b>{th.thread.title}</b>
            <span>{th.entry.kind === 'ouverture' ? 'Cet événement ouvre l’histoire' : `Épisode${th.entry.tournant ? ', un tournant' : ''}`}{th.episodes_apres ? `, ${th.episodes_apres} épisode${th.episodes_apres > 1 ? 's' : ''} depuis` : ''}</span></a></section>}
          <section className="ep-railbox"><h3>Sources</h3><ul className="ep-src">{page.sources.map((s, i) => <li key={i}>
            {s.url?.startsWith('desk:') ? <span>{s.publisher}</span> : <a href={s.role === 'primaire' ? `#/e/${id}/source` : s.url} target={s.role === 'primaire' ? undefined : '_blank'} rel="noreferrer">{s.publisher}</a>}
            <small>{ROLE[s.role] || s.role}{s.published_at ? `, ${day(s.published_at)}` : ''}</small></li>)}</ul></section>
          {page.pistes?.length > 0 && <section className="ep-railbox"><h3>Pistes pour le professeur</h3><div className="ep-pistes">{page.pistes.map(p =>
            <button key={p} onClick={() => window.dispatchEvent(new CustomEvent('desk:ask', { detail: { q: p } }))}>{p}</button>)}</div></section>}
          <section className="ep-railbox"><h3>Aller plus loin</h3><a className="ep-go" href={`#/atelier/${id}`}>Ouvrir l’atelier</a>
            <p className="dx-note">Données à explorer, chiffres et calculs, sources, enquête et professeur, sur une seule page.</p></section>
        </aside>
      </div>
      <ProfPanel eventId={id} page={page} state={state} />
    </main>
    </ValoContext.Provider>
  )
}
