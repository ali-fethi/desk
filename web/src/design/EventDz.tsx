// Page d'événement sur le design de référence (« page cas » de design/Desk_v11.html) : grand titre, carte en deux colonnes
// (texte à gauche, mécanisme à droite), chiffres vérifiés cliquables, calculs tracés, gestes, sauvegarde, professeur.
import { useEffect, useState } from 'react'
import { get, send } from '../api'
import { askDesk } from '../proto/kit'
import { FigChip, Gestures, when, type Full } from '../live/live'
import { figTxt, MechanismView } from '../live/mechanisms'
import '../live/live.css'
import './design.css'

type FullDz = Full & { zone?: string | null; shallow?: boolean; links?: { event_id: string; title: string; why: string }[] }

export function EventDz({ id }: { id: string }) {
  const [e, setE] = useState<FullDz | null>(null)
  const [err, setErr] = useState('')
  const [state, setState] = useState<any>({})
  const [note, setNote] = useState<string | null>(null)
  useEffect(() => {
    setE(null)
    get<FullDz>(`/api/veille/event/${id}`).then(r => { setE(r); document.title = `${r.title} — Desk` }).catch(x => setErr(String(x)))
    send('POST', `/api/veille/event/${id}/view`, {})
    get<any[]>('/api/veille/saved').then(r => { const s = r.find(x => x.event_id === id); setNote(s ? s.note || '' : null) })
    scrollTo(0, 0)
  }, [id])
  useEffect(() => { if (e) (window as any).__deskScene = { evenement: e.title, mecanisme: e.mechanism?.type, etat: state } }, [e, state])
  if (err) return <main className="dz-case"><p className="dz-empty">Événement introuvable.</p></main>
  if (!e) return <main className="dz-case"><p className="dz-empty">Chargement…</p></main>
  const save = (n: string) => send('POST', '/api/veille/saved', { event_id: id, note: n, state }).then(() => setNote(n))
  const primary = e.sources.find(s => s.role === 'primaire') || e.sources[0]
  const verified = e.figures.filter(f => !f.calc), calcs = e.figures.filter(f => f.calc)
  return (
    <div className="dz-glow">
      <main className="dz-case">
        <div className="dz-meta"><span className="dz-chip plain">{e.category}</span>{e.zone && <span>{e.zone}</span>}<span>{primary?.publisher}, {when(e.source_published_at)}</span></div>
        <h1 className="dz-case-title">{e.card.headline}</h1>
        <p className="dz-case-dek">{e.card.dek}</p>

        <section className="dz-card dz-sec">
          <div className="dz-sec-body">
            <div className="dz-sec-text">
              {e.card.points.map(p => <div key={p.title} className="dz-block"><h3><span />{p.title}</h3><p>{p.text}</p></div>)}
              {verified.length > 0 && <div className="dz-block"><h3><span />Les chiffres, cités dans la source</h3>
                <div className="dz-figs">{verified.map(f => <FigChip key={f.id} f={f} evId={id} />)}</div></div>}
              {calcs.length > 0 && <div className="dz-block"><h3><span />Le calcul</h3>
                {calcs.map(f => <div key={f.id} className="dz-calc"><span className="l">{f.label} = {f.calc!.formula.replace(/\./g, ',')}</span><span className="v">{figTxt(f, Math.abs(f.value) >= 100 ? 0 : 2)}</span></div>)}</div>}
            </div>
            {e.mechanism && <div className="dz-sec-viz"><MechanismView m={e.mechanism} figs={e.figures} onState={setState} /></div>}
          </div>
          {e.card.caveat && <div className="dz-caveat"><b>À savoir</b> {e.card.caveat}</div>}
        </section>

        {e.links && e.links.length > 0 && <section className="dz-card dz-card-pad dz-links"><div className="dz-sec-title">Liens avec le fil</div>
          {e.links.map(l => <a key={l.event_id} href={`#/e/${l.event_id}`} className="dz-linkrow"><span className="t">{l.title}</span><span className="w">{l.why}</span></a>)}</section>}

        <section className="dz-ask-row">
          {e.card.questions.slice(0, 3).map(q => <button key={q} className="dz-pill" onClick={() => askDesk(q)}>{q}</button>)}
        </section>

        <footer className="dz-case-foot">
          <div className="dz-hero-actions">
            <Gestures ev={e} onChange={k => setE({ ...e, feedback: k })} />
            <button className={`dz-pill${e.shallow ? ' on' : ''}`} aria-pressed={!!e.shallow}
              onClick={() => send<any>('POST', `/api/veille/event/${id}/feedback`, { kind: e.shallow ? 'not_shallow' : 'shallow' }).then(r => setE({ ...e, shallow: r.shallow }))}>Analyse trop plate</button>
          </div>
          <div className="dz-hero-actions">
            {note === null ? <button className="dz-pill" onClick={() => save('')}>Sauvegarder la recherche</button>
              : <><input className="dz-note" value={note} onChange={x => setNote(x.target.value)} onBlur={x => save(x.target.value)} placeholder="Note pour reprendre plus tard" aria-label="Note" />
                <button className="dz-link" onClick={() => send('DELETE', `/api/veille/saved/${id}`, {}).then(() => setNote(null))}>Retirer</button></>}
          </div>
          <div className="dz-sources">{e.sources.map(s => <a key={s.url} href={s.role === 'primaire' ? `#/e/${id}/source` : s.url} target={s.role === 'primaire' ? undefined : '_blank'} rel="noreferrer">
            {s.role === 'primaire' ? 'Lire la source' : `Presse : ${s.publisher}`}</a>)}{primary && <a href={primary.url} target="_blank" rel="noreferrer">Document original ↗</a>}</div>
        </footer>
      </main>
    </div>
  )
}

export function SourceDz({ id, q }: { id: string; q?: string }) {
  const [s, setS] = useState<any>(null)
  useEffect(() => { get<any>(`/api/veille/event/${id}/source`).then(setS) }, [id])
  useEffect(() => { if (s && q) setTimeout(() => document.querySelector('.dz-src mark')?.scrollIntoView({ block: 'center' }), 50) }, [s, q])
  if (!s) return <main className="dz-case"><p className="dz-empty">Chargement de la source…</p></main>
  const norm = (t: string) => t.replace(/\s+/g, ' ').toLowerCase()
  const needle = q ? norm(q).slice(0, 60) : ''
  return (
    <main className="dz-case dz-src">
      <a className="dz-back" href={`#/e/${id}`}>← L'analyse</a>
      <div className="dz-meta" style={{ marginTop: 12 }}><span className="dz-chip plain">Source primaire</span><span>{s.publisher}, {when(s.published_at)}</span><a className="dz-link" href={s.url} target="_blank" rel="noreferrer">Document original ↗</a></div>
      <h1 className="dz-case-title" style={{ fontSize: 'clamp(28px, 3vw, 44px)' }}>{s.title}</h1>
      <section className="dz-card dz-card-pad dz-src-text">
        {s.text.split('\n').filter((p: string) => p.trim()).map((p: string, i: number) => needle && norm(p).includes(needle) ? <p key={i}><mark>{p}</mark></p> : <p key={i}>{p}</p>)}
      </section>
    </main>
  )
}
