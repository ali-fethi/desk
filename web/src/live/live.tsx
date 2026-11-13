// Le Desk vivant : fil d'événements détectés et vérifiés, page d'événement, recherches sauvegardées, qualité de la veille.
// Interface volontairement sobre (le design de référence viendra de Claude Design) ; principes A/B : mécanisme au centre, peu de texte.
import { useEffect, useState } from 'react'
import { get, send } from '../api'
import { askDesk, fr } from '../proto/kit'
import { figTxt, MECH_LABEL, MechanismView, type Fig, type Mechanism } from './mechanisms'
import './live.css'

export type Ev = { id: string; title: string; dek: string; category: string; importance: number; source_published_at: string; published_at: string; publisher: string
  company?: string; mechanism_type?: string | null; feedback?: string | null; saved: boolean; viewed: boolean
  shallow?: boolean; zone?: string | null; judge?: { score: number; comment: string } | null }
export type Full = Ev & { card: { headline: string; dek: string; points: { title: string; text: string }[]; questions: string[]; caveat: string; entities: string[] }
  figures: Fig[]; mechanism: Mechanism | null; sources: { id?: string; url: string; title: string; publisher: string; published_at: string; role: string }[]; cost_usd: number }

const MOIS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.']
export function when(iso?: string | null) {
  if (!iso) return ''
  const d = new Date(iso), h = (Date.now() - d.getTime()) / 3.6e6
  if (h < 1) return `il y a ${Math.max(1, Math.round(h * 60))} min`
  if (h < 24) return `il y a ${Math.round(h)} h`
  return `${d.getDate()} ${MOIS[d.getMonth()]}, ${String(d.getHours()).padStart(2, '0')} h ${String(d.getMinutes()).padStart(2, '0')}`
}

export function Gestures({ ev, onChange }: { ev: Ev; onChange: (k: string | null) => void }) {
  const set = (k: string) => send<any>('POST', `/api/veille/event/${ev.id}/feedback`, { kind: ev.feedback === k ? 'clear' : k }).then(r => onChange(r.kind))
  return (
    <div className="lv-gest" role="group" aria-label="Ton avis sur cet événement">
      <button className={ev.feedback === 'interesting' ? 'on yes' : ''} onClick={() => set('interesting')} aria-pressed={ev.feedback === 'interesting'}>Intéressant</button>
      <button className={ev.feedback === 'not_interesting' ? 'on' : ''} onClick={() => set('not_interesting')} aria-pressed={ev.feedback === 'not_interesting'}>Sans intérêt</button>
      <details className="lv-more-gest"><summary>Autre</summary>
        <button onClick={() => set('duplicate')}>Doublon</button><button onClick={() => set('false_signal')}>Faux signal</button>
      </details>
    </div>
  )
}

export function Missed({ onClose }: { onClose: () => void }) {
  const [text, setText] = useState(''), [url, setUrl] = useState(''), [diag, setDiag] = useState('')
  return (
    <div className="lv-dialog" role="dialog" aria-label="Le Desk a raté ça" onKeyDown={e => e.key === 'Escape' && onClose()}>
      <h3>Le Desk a raté ça</h3>
      {diag ? <><p>Enregistré. Diagnostic : {diag}</p><button className="lv-btn" onClick={onClose}>Fermer</button></> : <>
        <label>Ce qui s'est passé<textarea value={text} onChange={e => setText(e.target.value)} rows={3} autoFocus placeholder="ex. Microsoft lève 10 Md$ en obligations" /></label>
        <label>Lien (facultatif)<input value={url} onChange={e => setUrl(e.target.value)} placeholder="https://…" /></label>
        <div className="lv-row"><button className="lv-btn primary" disabled={!text.trim() && !url.trim()} onClick={() => send<any>('POST', '/api/veille/missed', { text, url }).then(r => setDiag(r.diagnosis))}>Signaler</button><button className="lv-btn" onClick={onClose}>Annuler</button></div>
      </>}
    </div>
  )
}

// ================================================================= le fil
export function Fil() {
  const [d, setD] = useState<{ events: Ev[]; hidden: number; last_run: any } | null>(null)
  const [missed, setMissed] = useState(false)
  const [running, setRunning] = useState(false)
  const load = () => get<any>('/api/veille/events', { days: '7' }).then(setD)
  useEffect(() => { document.title = 'Le fil — Desk'; load() }, [])
  const upd = (id: string, k: string | null) => setD(x => x && { ...x, events: x.events.map(e => (e.id === id ? { ...e, feedback: k } : e)) })
  if (!d) return <main className="lv"><p className="lv-empty">Chargement…</p></main>
  const [top, ...rest] = d.events
  return (
    <main className="lv">
      <header className="lv-head">
        <h1>Le fil</h1>
        <div className="lv-head-meta">
          <span>{d.last_run ? `Veille passée ${when(d.last_run.started_at)}${d.last_run.error ? ' (erreur)' : ''}` : 'Aucun passage de veille encore'}</span>
          <button className="lv-link" disabled={running} onClick={() => { setRunning(true); send('POST', '/api/veille/run', {}).then(() => setTimeout(() => { setRunning(false); load() }, 4000)) }}>{running ? 'Veille lancée…' : 'Relancer la veille'}</button>
          <button className="lv-link" onClick={() => setMissed(true)}>Le Desk a raté ça</button>
        </div>
      </header>
      {missed && <Missed onClose={() => setMissed(false)} />}
      {!top && <p className="lv-empty">Aucun événement vérifié sur 7 jours. La veille passe toutes les 3 heures ; tu peux la relancer.</p>}
      {top && <article className="lv-lead">
        <a href={`#/e/${top.id}`} className="lv-lead-link">
          <div className="lv-meta">{top.category} · {top.publisher} · {when(top.source_published_at)}{top.mechanism_type ? <em>{MECH_LABEL[top.mechanism_type]}</em> : null}</div>
          <h2>{top.title}</h2><p>{top.dek}</p>
        </a>
        <Gestures ev={top} onChange={k => upd(top.id, k)} />
      </article>}
      <ol className="lv-list">
        {rest.map(e => <li key={e.id} className={e.viewed ? 'seen' : ''}>
          <a href={`#/e/${e.id}`}>
            <div className="lv-meta">{e.category} · {e.publisher} · {when(e.source_published_at)}{e.mechanism_type ? <em>{MECH_LABEL[e.mechanism_type]}</em> : null}</div>
            <h3>{e.title}</h3><p>{e.dek}</p>
          </a>
          <Gestures ev={e} onChange={k => upd(e.id, k)} />
        </li>)}
      </ol>
      {d.hidden > 0 && <p className="lv-foot">{d.hidden} événement{d.hidden > 1 ? 's' : ''} masqué{d.hidden > 1 ? 's' : ''} par tes gestes. <a className="lv-link" href="#/veille">Qualité de la veille</a></p>}
    </main>
  )
}

// ================================================================= un événement
export function FigChip({ f, evId }: { f: Fig; evId: string }) {
  const [open, setOpen] = useState(false)
  return (
    <span className="lv-fig">
      <button className={f.calc ? 'calc' : ''} onClick={() => setOpen(o => !o)} aria-expanded={open}><b>{figTxt(f, f.calc ? (Math.abs(f.value) >= 100 ? 0 : 2) : undefined)}</b> <span>{f.label}{f.calc ? ' (calcul)' : ''}</span></button>
      {open && (f.calc
        ? <span className="lv-quote calc" role="note"><b>Calculé par le Desk</b> : {f.calc.formula.replace(/\./g, ',')}
            {f.calc.inputs.map((i, k) => <span key={k} className="in">{i.label} : « {i.quote} »</span>)}
            <a href={`#/e/${evId}/source?q=${encodeURIComponent(f.calc.inputs[0].quote.slice(0, 80))}`}>Voir les entrées dans la source</a></span>
        : <span className="lv-quote" role="note">« {f.quote} »<a href={`#/e/${evId}/source?q=${encodeURIComponent(f.quote.slice(0, 80))}`}>Voir dans la source</a></span>)}
    </span>
  )
}

export function EventPage({ id }: { id: string }) {
  const [e, setE] = useState<Full | null>(null)
  const [err, setErr] = useState('')
  const [state, setState] = useState<any>({})
  const [savedNote, setSavedNote] = useState<string | null>(null)
  useEffect(() => {
    get<Full>(`/api/veille/event/${id}`).then(r => { setE(r); document.title = `${r.title} — Desk` }).catch(x => setErr(String(x)))
    send('POST', `/api/veille/event/${id}/view`, {})
    get<any[]>('/api/veille/saved').then(r => { const s = r.find(x => x.event_id === id); if (s) setSavedNote(s.note || '') })
  }, [id])
  useEffect(() => { if (e) (window as any).__deskScene = { evenement: e.title, mecanisme: e.mechanism?.type, etat: state } }, [e, state])
  if (err) return <main className="lv"><p className="lv-empty">Événement introuvable.</p></main>
  if (!e) return <main className="lv"><p className="lv-empty">Chargement…</p></main>
  const save = (note: string) => send('POST', '/api/veille/saved', { event_id: id, note, state }).then(() => setSavedNote(note))
  const primary = e.sources.find(s => s.role === 'primaire') || e.sources[0]
  return (
    <main className="lv lv-event">
      <a className="lv-back" href="#/">← Le fil</a>
      <div className="lv-meta">{e.category} · publié par {primary?.publisher} {when(e.source_published_at)}</div>
      <h1>{e.card.headline}</h1>
      <p className="lv-dek">{e.card.dek}</p>
      {e.mechanism && <section className="lv-stage" aria-label="Mécanisme"><MechanismView m={e.mechanism} figs={e.figures} onState={setState} /></section>}
      <section className="lv-points">{e.card.points.map(p => <div key={p.title}><h3>{p.title}</h3><p>{p.text}</p></div>)}</section>
      {e.figures.length > 0 && <section className="lv-figs" aria-label="Chiffres vérifiés">{e.figures.map(f => <FigChip key={f.id} f={f} evId={id} />)}</section>}
      {e.card.caveat && <p className="lv-caveat"><b>À savoir</b> {e.card.caveat}</p>}
      <section className="lv-ask">
        {e.card.questions.slice(0, 3).map(q => <button key={q} className="lv-chip" onClick={() => askDesk(q)}>{q}</button>)}
        <button className="lv-chip prof" onClick={() => askDesk(`À propos de « ${e.card.headline} » : qu'est-ce qui compte vraiment ici ?`)}>Demander au professeur</button>
      </section>
      <footer className="lv-evfoot">
        <div className="lv-row">
          <Gestures ev={e} onChange={k => setE({ ...e, feedback: k })} />
          <button className={`lv-flat${e.shallow ? ' on' : ''}`} aria-pressed={!!e.shallow}
            onClick={() => send<any>('POST', `/api/veille/event/${id}/feedback`, { kind: e.shallow ? 'not_shallow' : 'shallow' }).then(r => setE({ ...e, shallow: r.shallow }))}>Analyse trop plate</button>
        </div>
        <div className="lv-save">
          {savedNote === null ? <button className="lv-btn" onClick={() => save('')}>Sauvegarder la recherche</button>
            : <><input value={savedNote} onChange={x => setSavedNote(x.target.value)} onBlur={x => save(x.target.value)} placeholder="Note pour reprendre plus tard" aria-label="Note" />
              <button className="lv-link" onClick={() => send('DELETE', `/api/veille/saved/${id}`, {}).then(() => setSavedNote(null))}>Retirer</button></>}
        </div>
        <div className="lv-sources">{e.sources.map(s => <a key={s.url} href={s.role === 'primaire' ? `#/e/${id}/source` : s.url} target={s.role === 'primaire' ? undefined : '_blank'} rel="noreferrer">{s.role === 'primaire' ? 'Source primaire' : 'Presse'} : {s.publisher}</a>)}
          <a href={primary?.url} target="_blank" rel="noreferrer">Original</a></div>
      </footer>
    </main>
  )
}

export function SourcePage({ id, q }: { id: string; q?: string }) {
  const [s, setS] = useState<any>(null)
  useEffect(() => { get<any>(`/api/veille/event/${id}/source`).then(setS) }, [id])
  useEffect(() => { if (s && q) setTimeout(() => document.querySelector('.lv-src mark')?.scrollIntoView({ block: 'center' }), 50) }, [s, q])
  if (!s) return <main className="lv"><p className="lv-empty">Chargement de la source…</p></main>
  const norm = (t: string) => t.replace(/\s+/g, ' ').toLowerCase()
  const needle = q ? norm(q) : ''
  return (
    <main className="lv lv-src">
      <a className="lv-back" href={`#/e/${id}`}>← L'événement</a>
      <div className="lv-meta">{s.publisher} · {when(s.published_at)} · <a href={s.url} target="_blank" rel="noreferrer">original</a></div>
      <h1>{s.title}</h1>
      {s.text.split('\n').filter((p: string) => p.trim()).map((p: string, i: number) => {
        const hit = needle && norm(p).includes(needle.slice(0, 60))
        return hit ? <p key={i}><mark>{p}</mark></p> : <p key={i}>{p}</p>
      })}
    </main>
  )
}

// ================================================================= mes recherches
export function Saved() {
  const [s, setS] = useState<any[] | null>(null), [m, setM] = useState<any>(null)
  useEffect(() => { document.title = 'Mes recherches — Desk'; get<any[]>('/api/veille/saved').then(setS); get<any>('/api/veille/memory').then(setM) }, [])
  return (
    <main className="lv">
      <header className="lv-head"><h1>Mes recherches</h1></header>
      {!s ? <p className="lv-empty">Chargement…</p> : !s.length ? <p className="lv-empty">Rien de sauvegardé. Sur un événement : « Sauvegarder la recherche ».</p> :
        <ol className="lv-list">{s.map(r => <li key={r.id}><a href={`#/e/${r.event_id}`}><div className="lv-meta">{r.category} · sauvegardé {when(r.at)}</div><h3>{r.title}</h3>{r.note && <p>{r.note}</p>}</a></li>)}</ol>}
      {m && m.questions.length > 0 && <section className="lv-memory"><h2>Questions posées</h2><ul>{m.questions.slice(0, 12).map((q: any) => <li key={q.id}><a href={`#/e/${q.event_id}`}>{q.question}</a> <span>{q.title} · {when(q.at)}</span></li>)}</ul></section>}
      {m && m.viewed.length > 0 && <section className="lv-memory"><h2>Consultés récemment</h2><ul>{m.viewed.slice(0, 12).map((v: any) => <li key={v.event_id}><a href={`#/e/${v.event_id}`}>{v.title}</a> <span>{when(v.at)}</span></li>)}</ul></section>}
    </main>
  )
}

// ================================================================= qualité de la veille
export function Quality() {
  const [q, setQ] = useState<any>(null)
  useEffect(() => { document.title = 'Veille — Desk'; get<any>('/api/veille/quality', { days: '7' }).then(setQ) }, [])
  if (!q) return <main className="lv"><p className="lv-empty">Chargement…</p></main>
  const pct = (v: number | null) => (v == null ? '—' : `${fr(v * 100, 0)} %`)
  const b = q.budget
  return (
    <main className="lv lv-quality">
      <header className="lv-head"><h1>Qualité de la veille</h1><div className="lv-head-meta"><span>7 derniers jours</span></div></header>
      <section className="lv-kpis">
        <div><b>{q.published}</b><span>événements publiés</span></div>
        <div><b>{pct(q.share_interesting)}</b><span>jugés intéressants ({q.interesting})</span></div>
        <div><b>{q.missed}</b><span>manqués signalés</span></div>
        <div><b>{q.duplicates + q.false_signals}</b><span>doublons et faux signaux</span></div>
        <div><b>{q.shallow}</b><span>analyses trop plates</span></div>
        <div><b>{q.learned}</b><span>« j'ai appris quelque chose »</span></div>
        <div><b>{q.median_detection_h == null ? '—' : `${fr(q.median_detection_h, 1)} h`}</b><span>publication → détection (médiane)</span></div>
        <div><b>{q.median_publication_h == null ? '—' : `${fr(q.median_publication_h, 1)} h`}</b><span>détection → mise en ligne</span></div>
        <div><b>{q.cost_per_interesting_usd == null ? '—' : `${fr(q.cost_per_interesting_usd, 2)} $`}</b><span>coût par événement utile</span></div>
        <div><b>{q.cost_per_event_usd == null ? '—' : `${fr(q.cost_per_event_usd, 3)} $`}</b><span>coût d'analyse par événement</span></div>
      </section>
      <section>
        <h2>Événements et ton avis</h2>
        <p className="lv-hint">Ton marquage est le signal principal. La note du juge automatique (sur 10) n'est qu'un indice pour repérer les cartes à relire.</p>
        <table className="lv-qtable"><thead><tr><th>Événement</th><th>Zone</th><th>Ton avis</th><th>Analyse</th><th>Indice du juge</th></tr></thead>
          <tbody>{q.events.map((e: any) => <tr key={e.id}>
            <td><a href={`#/e/${e.id}`}>{e.title}</a></td><td>{e.zone || '—'}</td>
            <td className={e.feedback === 'interesting' ? 'yes' : e.feedback ? 'no' : 'none'}>{({ interesting: 'intéressant', not_interesting: 'sans intérêt', duplicate: 'doublon', false_signal: 'faux signal' } as any)[e.feedback] || 'pas encore marqué'}</td>
            <td>{e.shallow ? 'trop plate' : ''}</td>
            <td className="judge" title={e.judge?.comment || ''}>{e.judge ? `${e.judge.score}/10` : '—'}{e.judge?.comment ? <span> {e.judge.comment}</span> : null}</td>
          </tr>)}</tbody></table>
      </section>
      <section><h2>Par zone</h2><ul>{q.by_zone.map((z: any) => <li key={z.zone}>{z.zone} : {z.published} publié{z.published > 1 ? 's' : ''}, {z.interesting} jugé{z.interesting > 1 ? 's' : ''} intéressant{z.interesting > 1 ? 's' : ''}</li>)}</ul></section>
      <section className="lv-budget">
        <h2>Budget de {b.month}</h2>
        <div className="lv-meter"><i style={{ width: `${Math.min(100, ((b.veille_spent_usd + b.veille_reserved_usd) / b.veille_cap_usd) * 100)}%` }} /></div>
        <p>Veille : {fr(b.veille_spent_usd, 2)} $ dépensés{b.veille_reserved_usd ? `, ${fr(b.veille_reserved_usd, 2)} $ réservés` : ''} sur un plafond de {fr(b.veille_cap_usd, 0)} $, appliqué par le Desk.</p>
        <ul>{b.by_purpose.map((p: any) => <li key={p.purpose}>{p.purpose} : {fr(p.usd, 3)} $ ({p.calls} appels)</li>)}</ul>
      </section>
      <section className="lv-funnel"><h2>Entonnoir</h2><p>{Object.entries(q.funnel).map(([k, v]) => `${k} ${v}`).join(' · ')}</p></section>
      {q.missed_list.length > 0 && <section><h2>Signalés comme manqués</h2><ul>{q.missed_list.map((m: any) => <li key={m.at}>{m.note || m.url} <span>{m.diagnosis}</span></li>)}</ul></section>}
      {q.held.length > 0 && <section><h2>Retenus mais non publiés</h2><ul>{q.held.map((h: any) => <li key={h.id}>{h.title} <span>{h.reason}</span></li>)}</ul></section>}
      <section><h2>Derniers passages</h2><ul>{q.runs.map((r: any) => <li key={r.id}>{when(r.started_at)} : {r.error ? `erreur ${r.error.slice(0, 120)}` : `${r.stats?.collect ? Object.entries(r.stats.collect).filter(([k]) => k !== 'seconds').map(([k, v]) => `${k} ${v}`).join(', ') : ''} ; analysés ${r.stats?.analyse?.length ?? 0}${r.stats?.budget_stop ? ` ; arrêt budget` : ''}`}</li>)}</ul></section>
    </main>
  )
}
