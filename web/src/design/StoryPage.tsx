// Page d'une histoire suivie : comment une situation évolue. Ce que l'on comprend aujourd'hui, puis les épisodes dans l'ordre, chacun avec
// ce qui a changé et pourquoi, les tournants, l'état des hypothèses et les questions ouvertes. Les révisions internes du Desk ne sont pas
// racontées : seule leur conséquence (la compréhension actuelle) est présentée.
import { useEffect, useState } from 'react'
import { get } from '../api'
import './design.css'

const day = (iso?: string) => (iso ? new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' }) : '')
const ST: Record<string, string> = { 'ouverte': 'ouverte', 'confirmée': 'confirmée', 'affaiblie': 'affaiblie', 'invalidée': 'invalidée' }

export function StoryPage({ id }: { id: string }) {
  const [t, setT] = useState<any>(null)
  const [err, setErr] = useState('')
  useEffect(() => { get<any>(`/api/veille/thread/${id}`).then(r => { setT(r); document.title = `${r.title} — Desk` }).catch(x => setErr(String(x))); window.scrollTo(0, 0) }, [id])
  if (err) return <main className="ep"><p className="ep-p">Histoire introuvable.</p></main>
  if (!t) return <main className="ep"><p className="dx-note">Chargement…</p></main>
  const P = t.page || null                              // récit rédigé (histoires.narrate) ; à défaut, la mémoire brute
  const told: Record<string, string> = Object.fromEntries((P?.episodes || []).map((x: any) => [x.event_id, x.ce_qui_change]))
  const episodes = (t.entries || []).filter((e: any) => e.kind !== 'revision' && e.event_id)
  const hyps = P?.hypotheses || t.hypotheses || []
  const follow = P?.a_suivre || t.questions || []
  return (
    <main className="ep st">
      <header className="ep-head">
        <div className="ep-meta"><span className="ep-chip">Histoire suivie{t.domain ? `, ${t.domain}` : ''}</span><span>depuis le {day(t.opened_at)}</span>
          <span className={`ep-status ${t.active ? 's-confirmé' : ''}`}>{t.active ? 'en cours' : 'en sommeil'}</span>
          <span className="ep-attr">{episodes.length} épisode{episodes.length > 1 ? 's' : ''}</span></div>
        <h1 className="ep-title">{P?.titre || t.title}</h1>
        <p className="ep-lede">{P?.ou_en_est || t.comprehension}</p>
      </header>
      <div className="ep-body">
        <div className="ep-main">
          <section className="ep-block">
            <h2>Comment la situation a évolué</h2>
            <ol className="st-eps">{episodes.map((e: any) => <li key={e.id} className={e.tournant ? 'turn' : ''}>
              <time>{day(e.at)}{e.kind === 'ouverture' ? ', point de départ' : e.tournant ? ', un tournant' : ''}</time>
              <a href={`#/e/${e.event_id}`} className="st-ev">{e.event_title}</a>
              <p className="st-change">{told[e.event_id] || (e.kind === 'ouverture' ? e.pourquoi : e.change)}</p>
              {!P && e.interpretation && <p className="st-interp"><b>La lecture change.</b> {e.interpretation}</p>}
            </li>)}</ol>
          </section>
          {hyps.length > 0 && <section className="ep-block">
            <h2>Les hypothèses en jeu</h2>
            <ul className="ep-read">{hyps.map((h: any, i: number) => <li key={h.id || i}><span className={`ep-st st-${h.statut === 'confirmée' ? 'établi' : h.statut === 'invalidée' ? 'nondémontré' : h.statut === 'affaiblie' ? 'rapporté' : 'hypothèse'}`}>{ST[h.statut] || h.statut}</span>
              <div><p>{h.texte}</p>{h.statut !== 'ouverte' && h.pourquoi && <small>{h.pourquoi}</small>}</div></li>)}</ul>
          </section>}
          {follow.length > 0 && <section className="ep-block"><h2>Ce qu'il faut suivre</h2>
            <ul className="ep-unknown">{follow.map((q: string) => <li key={q}><span>{q}</span></li>)}</ul></section>}
        </div>
        <aside className="ep-rail">
          {(t.links || []).length > 0 && <section className="ep-railbox"><h3>Histoires liées</h3>{t.links.map((l: any) => <a key={l.thread_id} className="ep-thread" href={`#/h/${l.thread_id}`}>
            <b>{l.title}</b><span>{l.mecanisme}</span></a>)}</section>}
          <section className="ep-railbox"><h3>Dernier épisode</h3>{episodes.length > 0 && <a className="ep-thread" href={`#/e/${episodes[episodes.length - 1].event_id}`}>
            <b>{episodes[episodes.length - 1].event_title}</b><span>{day(episodes[episodes.length - 1].at)}</span></a>}</section>
        </aside>
      </div>
    </main>
  )
}
