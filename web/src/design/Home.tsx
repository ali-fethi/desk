// Accueil migré sur le design de référence (design/Desk_v11.html), avec les moteurs existants :
// fil de la veille, événements vérifiés, mécanismes, professeur, gestes d'Ali, chapitre pilote.
import { useEffect, useRef, useState } from 'react'
import { get, send } from '../api'
import { askDesk, fr } from '../proto/kit'
import { Missed, when } from '../live/live'
import { figTxt, MechanismView, type Fig, type Mechanism } from '../live/mechanisms'
import '../live/live.css'
import './design.css'

type Ev = { id: string; title: string; dek: string; category: string; zone?: string | null; importance: number; source_published_at: string
  publisher: string; feedback?: string | null; viewed: boolean; mechanism_type?: string | null }
type Full = Ev & { card: { headline: string; dek: string; points: { title: string; text: string }[]; questions: string[] }; figures: Fig[]; mechanism: Mechanism | null }

/** En-tête du design : logo, retour au fil, liens discrets, barre « Demander » (le professeur du Desk). */
export function DzHeader({ home, active }: { home: boolean; active?: string }) {
  const [q, setQ] = useState('')
  const ref = useRef<HTMLInputElement>(null)
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === '/' && !(e.target as HTMLElement).closest('input,textarea')) { e.preventDefault(); e.stopImmediatePropagation(); ref.current?.focus() } }
    window.addEventListener('keydown', k, true); return () => window.removeEventListener('keydown', k, true)
  }, [])
  const ask = () => { if (q.trim()) { askDesk(q.trim()); setQ('') } }
  return (
    <header className="dz-hdr">
      <div className="dz-hdr-in">
        <a className="dz-logo" href="/dc/">Desk</a>
        {!home && <a className="dz-back" href="/dc/">← Le fil</a>}
        <div style={{ flex: 1 }} />
        <nav className="dz-nav" aria-label="Rubriques">
          <a href="#/r" className={active === 'r' ? 'on' : ''}>Mes recherches</a>
          <a href="#/veille" className={active === 'veille' ? 'on' : ''}>Veille</a>
        </nav>
        <div className="dz-ask">
          <input id="dz-ask" ref={ref} value={q} onChange={e => setQ(e.target.value)} onKeyDown={e => e.key === 'Enter' && ask()}
            placeholder="Une question ? Tape / ou sélectionne un passage" aria-label="Question au professeur" />
          <button onClick={ask}>Demander</button>
        </div>
      </div>
    </header>
  )
}

/** Bandeau : un chiffre vérifié par événement récent (citation exacte dans la source). */
function Tape() {
  const [t, setT] = useState<{ event_id: string; k: string; value: number; unit: string; raw: string }[]>([])
  useEffect(() => { get<any[]>('/api/veille/tape', { n: '12' }).then(setT).catch(() => setT([])) }, [])
  if (!t.length) return null
  const items = [...t, ...t]
  return (
    <div className="dz-tape" aria-label="Chiffres vérifiés des événements récents">
      <div className="dz-tape-run">{items.map((x, i) => <a key={i} href={`#/e/${x.event_id}`} tabIndex={i < t.length ? 0 : -1} aria-hidden={i >= t.length}>
        <b>{x.k}</b><i className={x.value < 0 ? 'neg' : ''}>{figTxt({ id: '', label: '', value: x.value, unit: x.unit, quote: '', raw: x.raw })}</i></a>)}</div>
    </div>
  )
}

function Lead({ id }: { id: string }) {
  const [e, setE] = useState<Full | null>(null)
  useEffect(() => { get<Full>(`/api/veille/event/${id}`).then(setE) }, [id])
  if (!e) return <section className="dz-card dz-hero"><div className="dz-hero-top"><p className="dz-empty">Chargement…</p></div></section>
  const big = e.figures.filter(f => !f.calc).slice(0, 2)
  return (
    <section className="dz-card dz-hero">
      <div className="dz-hero-top">
        <div className="dz-hero-text">
          <div className="dz-meta"><span className="dz-chip">À la une</span><span>{e.category}</span>{e.zone && <span>{e.zone}</span>}<span>{when(e.source_published_at)}</span></div>
          <a className="dz-hero-title" href={`#/e/${e.id}`}>{e.card.headline}</a>
          <p className="dz-hero-dek">{e.card.dek}</p>
          <div className="dz-hero-actions">
            <a className="dz-cta" href={`#/e/${e.id}`}>Ouvrir l'analyse ↗</a>
            {e.card.questions[0] && <button className="dz-pill" onClick={() => askDesk(e.card.questions[0])}>{e.card.questions[0]}</button>}
          </div>
        </div>
        <div className="dz-hero-viz">
          {e.mechanism ? <MechanismView m={e.mechanism} figs={e.figures} onState={() => {}} />
            : big.length > 0 && <div className="dz-bignums">{big.map(f => <div key={f.id}><b>{figTxt(f)}</b><span>{f.label}</span></div>)}</div>}
        </div>
      </div>
      <div className="dz-parts">
        {e.card.points.map((p, i) => <a key={p.title} className="dz-part" href={`#/e/${e.id}`}>
          <span className="n">{i + 1}</span><span className="t"><b>{p.title}</b><span>{p.text}</span></span><span className="ar">↗</span>
        </a>)}
      </div>
    </section>
  )
}

function Wire({ events, onMark }: { events: Ev[]; onMark: (id: string, k: string | null) => void }) {
  const mark = (e: Ev, k: string) => send<any>('POST', `/api/veille/event/${e.id}/feedback`, { kind: e.feedback === k ? 'clear' : k }).then(r => onMark(e.id, r.kind))
  return (
    <section className="dz-card dz-wire">
      <div className="dz-wire-head"><span className="dz-sec-title">Le fil</span><span>{events.length} événement{events.length > 1 ? 's' : ''} vérifié{events.length > 1 ? 's' : ''}</span></div>
      {events.map(e => <div key={e.id} className={`dz-wire-item${e.viewed ? ' seen' : ''}`}>
        <a href={`#/e/${e.id}`} style={{ textDecoration: 'none', color: 'inherit', display: 'flex', flexDirection: 'column', gap: 6 }}>
          <span className="m"><span>{e.category}{e.zone ? `, ${e.zone}` : ''}</span><span>{when(e.source_published_at)}</span></span>
          <span className="t">{e.title}</span>
          <span className="d">{e.dek}</span>
        </a>
        <span className="dz-wire-gest" role="group" aria-label="Ton avis">
          <button className={e.feedback === 'interesting' ? 'on' : ''} aria-pressed={e.feedback === 'interesting'} onClick={() => mark(e, 'interesting')}>Intéressant</button>
          <button className={`off${e.feedback === 'not_interesting' ? ' on' : ''}`} aria-pressed={e.feedback === 'not_interesting'} onClick={() => mark(e, 'not_interesting')}>Sans intérêt</button>
        </span>
      </div>)}
      {!events.length && <p className="dz-empty">Aucun autre événement vérifié sur 7 jours.</p>}
    </section>
  )
}

export function HomeDz() {
  const [d, setD] = useState<{ events: Ev[]; hidden: number; last_run: any } | null>(null)
  const [missed, setMissed] = useState(false)
  const [running, setRunning] = useState(false)
  const load = () => get<any>('/api/veille/events', { days: '7' }).then(setD)
  useEffect(() => { document.title = 'Desk'; load() }, [])
  const upd = (id: string, k: string | null) => setD(x => x && { ...x, events: x.events.map(e => (e.id === id ? { ...e, feedback: k } : e)) })
  const [lead, ...rest] = d?.events || []
  return (
    <>
      <Tape />
      <div className="dz-glow">
        <main className="dz-main">
          <div className="dz-col-main">
            {!d ? <p className="dz-empty">Chargement…</p> : lead ? <Lead id={lead.id} /> : <section className="dz-card dz-card-pad"><p className="dz-empty">Aucun événement vérifié sur 7 jours. La veille passe toutes les 3 heures.</p></section>}
            <section className="dz-card dz-card-pad">
              <div className="dz-meta"><span className="dz-chip plain">Dossier en cours</span><span>Finance de l'IA</span></div>
              <a className="dz-hero-title" style={{ fontSize: 'clamp(24px, 2.2vw, 32px)', marginTop: 12 }} href="#/s/oracle/coupon">Oracle : le coupon n'est pas le rendement</a>
              <p className="dz-hero-dek">Cinq tranches, un même choc de taux : ce que coûte vraiment la dette d'Oracle, et pourquoi la 2046 bouge trois fois plus que la 2029.</p>
              <div className="dz-hero-actions"><a className="dz-cta" href="#/s/oracle/coupon">Reprendre le dossier ↗</a><a className="dz-link" href="#/lab/effet">La courbe du choc</a><a className="dz-link" href="#/lab/cause">Les flux dans le temps</a></div>
            </section>
            <section className="dz-card dz-card-pad">
              <div className="dz-sec-title">Ta veille</div>
              <div className="dz-stat">
                <span>Dernier passage</span><span>{d?.last_run ? when(d.last_run.started_at) : '—'}</span>
                <span>Marqués intéressants</span><span>{d ? d.events.filter(e => e.feedback === 'interesting').length : '—'}</span>
                <span>Masqués par tes gestes</span><span>{d ? fr(d.hidden, 0) : '—'}</span>
              </div>
              <div className="dz-hero-actions" style={{ marginTop: 14 }}>
                <button className="dz-pill" onClick={() => setMissed(m => !m)}>Le Desk a raté ça</button>
                <button className="dz-pill" disabled={running} onClick={() => { setRunning(true); send('POST', '/api/veille/run', {}).then(() => setTimeout(() => { setRunning(false); load() }, 4000)) }}>{running ? 'Veille lancée…' : 'Relancer la veille'}</button>
                <a className="dz-link" href="#/veille">Qualité</a>
              </div>
              {missed && <div style={{ marginTop: 14 }}><Missed onClose={() => setMissed(false)} /></div>}
            </section>
          </div>
          <div className="dz-col-side">
            <Wire events={rest.slice(0, 12)} onMark={upd} />
          </div>
        </main>
      </div>
    </>
  )
}
