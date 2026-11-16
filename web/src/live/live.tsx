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
      </article>}
      <ol className="lv-list">
        {rest.map(e => <li key={e.id} className={e.viewed ? 'seen' : ''}>
          <a href={`#/e/${e.id}`}>
            <div className="lv-meta">{e.category} · {e.publisher} · {when(e.source_published_at)}{e.mechanism_type ? <em>{MECH_LABEL[e.mechanism_type]}</em> : null}</div>
            <h3>{e.title}</h3><p>{e.dek}</p>
          </a>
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
        <div><b>{q.opened}</b><span>ouverts par toi</span></div>
        <div><b>{q.saved}</b><span>sauvegardés</span></div>
        <div><b>{q.asked}</b><span>avec une question au professeur</span></div>
        <div><b>{q.deepened}</b><span>approfondis à ta demande</span></div>
        <div><b>{pct(q.share_used)}</b><span>part des événements dont tu t'es servi</span></div>
        <div><b>{q.missed}</b><span>manqués signalés</span></div>
        <div><b>{q.median_detection_h == null ? '—' : `${fr(q.median_detection_h, 1)} h`}</b><span>publication → détection (médiane)</span></div>
        <div><b>{q.cost_per_used_usd == null ? '—' : `${fr(q.cost_per_used_usd, 2)} $`}</b><span>dépense du mois par événement utilisé</span></div>
        <div><b>{q.cost_per_event_usd == null ? '—' : `${fr(q.cost_per_event_usd, 3)} $`}</b><span>coût d'analyse par événement</span></div>
      </section>
      <section>
        <h2>Événements et ce que tu en as fait</h2>
        <p className="lv-hint">Aucune note ne t'est demandée : la pertinence se lit dans ce que tu ouvres, sauvegardes, demandes et approfondis. La note du juge automatique (sur 10) n'est qu'un indice interne.</p>
        <table className="lv-qtable"><thead><tr><th>Événement</th><th>Zone</th><th>Ouvert</th><th>Sauvegardé</th><th>Questions</th><th>Enquête</th><th>Indice du juge</th></tr></thead>
          <tbody>{q.events.map((e: any) => <tr key={e.id}>
            <td><a href={`/#/e/${e.id}`}>{e.title}</a></td><td>{e.zone || '—'}</td>
            <td>{e.opened || ''}</td><td>{e.saved ? 'oui' : ''}</td><td>{e.questions || ''}</td>
            <td>{({ done: 'faite', running: 'en cours', error: 'échouée', budget: 'arrêtée (budget)' } as any)[e.enquete] || ''}</td>
            <td className="judge" title={e.judge?.comment || ''}>{e.judge ? `${e.judge.score}/10` : '—'}</td>
          </tr>)}</tbody></table>
      </section>
      <section><h2>Par zone</h2><ul>{q.by_zone.map((z: any) => <li key={z.zone}>{z.zone} : {z.published} publié{z.published > 1 ? 's' : ''}</li>)}</ul></section>
      <section className="lv-budget">
        <h2>Budget de {b.month} : {fr(b.month_spent_usd, 2)} $ sur {fr(b.month_cap_usd, 0)} $</h2>
        <div className="lv-meter"><i style={{ width: `${Math.min(100, (b.month_spent_usd / b.month_cap_usd) * 100)}%` }} /></div>
        <p>Plafond mensuel strict, tout compris (veille, enquêtes, professeur), appliqué par le Desk avant chaque appel. Aujourd'hui : {fr(b.day_spent_usd, 2)} $ sur {fr(b.day_cap_usd, 2)} $ permis (6 % de ce qui restait ce matin ; rythme indicatif {fr(b.daily_pace_usd, 2)} $ par jour).</p>
        <ul>
          <li>Veille : {fr(b.by_category.veille || 0, 2)} $ (sous-plafond {fr(b.veille_cap_usd, 0)} $)</li>
          <li>Enquêtes : {fr(b.by_category.enquete || 0, 2)} $</li>
          <li>Professeur : {fr(b.by_category.professeur || 0, 2)} $</li>
          <li>Recherche et lecture web : {fr(b.by_category.web || 0, 2)} $ ({b.web?.calls ?? 0} appels, frais de recherche compris)</li>
          <li>Récupération des données : {b.data.requests} requêtes, {fr(b.data.bytes / 1e6, 1)} Mo, dont {b.data.cache_hits} servies par le cache ; {fr(b.data.cost_usd, 2)} $ (sources publiques gratuites)</li>
        </ul>
      </section>
      {q.investigations.length > 0 && <section><h2>Enquêtes</h2><ul>{q.investigations.map((i: any) => <li key={i.id}><a href={`/dc/#/e/${i.event_id}`}>{i.title}</a> <span>{i.trigger === 'auto' ? 'lancée par le Desk' : 'demandée'}, {when(i.started_at)}, {i.status}, {fr(i.cost_usd || 0, 2)} $</span></li>)}</ul></section>}
      <section className="lv-funnel"><h2>Entonnoir</h2><p>{Object.entries(q.funnel).map(([k, v]) => `${k} ${v}`).join(' · ')}</p></section>
      {q.missed_list.length > 0 && <section><h2>Signalés comme manqués</h2><ul>{q.missed_list.map((m: any) => <li key={m.at}>{m.note || m.url} <span>{m.diagnosis}</span></li>)}</ul></section>}
      {q.held.length > 0 && <section><h2>Retenus mais non publiés</h2><ul>{q.held.map((h: any) => <li key={h.id}>{h.title} <span>{h.reason}</span></li>)}</ul></section>}
      <section><h2>Derniers passages</h2>
        {q.sante && <p className="lv-hint">{q.sante.alert ? q.sante.alert.text : q.sante.last_ok ? `Dernier passage réussi ${when(q.sante.last_ok.at)}${q.sante.note ? ' ; ' + q.sante.note.charAt(0).toLowerCase() + q.sante.note.slice(1) : '.'}` : ''} Un passage est lancé quand le dernier passage réussi date de plus de {fr(q.sante.every_hours, 0)} h, avec un nouvel essai 15 min après un échec ; l'alerte apparaît au-delà de {q.sante.alert_hours} h sans passage réussi.</p>}
        <ul>{q.runs.map((r: any) => <li key={r.id}><b className={`lv-run k-${(r.kind || '').replace(' ', '-')}`}>{r.kind}</b> {when(r.started_at)}
          {r.kind === 'réussi' ? ` : ${r.published === 0 ? 'rien de nouveau à publier' : `${r.published} publié${r.published > 1 ? 's' : ''}`}${r.stats?.collect ? ` (${Object.entries(r.stats.collect).filter(([k]) => k !== 'seconds').map(([k, v]) => `${k} ${v}`).join(', ')})` : ''}${r.stats?.budget_stop ? ' ; arrêt sur le plafond du jour' : ''}`
            : r.error ? ` : ${r.error.split('\n')[0].slice(0, 140)}` : ''}</li>)}</ul></section>
    </main>
  )
}
