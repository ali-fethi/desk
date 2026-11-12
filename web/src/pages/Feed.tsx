import { useEffect, useMemo, useState } from 'react'
import type { Event } from '../api'
import { fmtDate, get, send } from '../api'
import { Num } from '../components/Num'
import { RichText } from '../components/RichText'
import { useDesk } from '../store'

const KINDS = ['énigme', 'publication', 'autorités', 'marché', 'politique monétaire']

export function Feed({ focus }: { focus?: string }) {
  const { prefs, snap, go, recordPage, openDoc } = useDesk()
  const [evs, setEvs] = useState<Event[]>([])
  const [kinds, setKinds] = useState<string[]>([])
  const [minImp, setMinImp] = useState(1)
  useEffect(() => { get<{ events: Event[] }>('/api/feed', { as_of: prefs.snapshot }).then(r => setEvs(r.events)) }, [prefs.snapshot])
  useEffect(() => { document.title = 'Fil — Desk'; recordPage('Fil historique') }, [prefs.snapshot])
  useEffect(() => { if (focus) setTimeout(() => document.getElementById(focus)?.scrollIntoView({ block: 'center' }), 200) }, [focus, evs.length])
  const shown = evs.filter(e => (!kinds.length || kinds.includes(e.kind)) && (e.importance >= minImp || e.enigma))
  const days = useMemo(() => {
    const m: Record<string, Event[]> = {}
    for (const e of shown) (m[e.date] ||= []).push(e)
    return Object.entries(m)
  }, [shown])
  return (
    <div className="page">
      <div className="spread">
        <h1>Fil</h1>
        <span className="badge limit" title="Hors périmètre V0">Historique · pas de flux en temps réel ni de veille automatique</span>
      </div>
      <p className="muted small">Événements réels, datés et sourcés, publiés au plus tard le {snap && fmtDate(snap.date)}. Les plus récents en haut ; la citation est extraite mot pour mot de la source.</p>
      <div className="row" style={{ margin: '8px 0 4px' }}>
        {KINDS.map(k => (
          <button key={k} className={`btn ${kinds.includes(k) ? 'primary' : 'ghost'}`} aria-pressed={kinds.includes(k)}
            onClick={() => setKinds(ks => (ks.includes(k) ? ks.filter(x => x !== k) : [...ks, k]))}>{k}</button>
        ))}
        <span className="muted small" style={{ marginLeft: 8 }}>Importance</span>
        <div className="seg">{[1, 2, 3].map(i => <button key={i} className={minImp === i ? 'on' : ''} onClick={() => setMinImp(i)}>{'≥' + i}</button>)}</div>
      </div>
      {days.map(([d, list]) => (
        <div className="feed-day" key={d}>
          <div className="d">{fmtDate(d)}</div>
          <div>{list.map(e => <EventItem key={e.id} e={e} highlight={e.id === focus} onOpenDoc={(s, b) => { openDoc(s, b); go(`/doc/${s}?b=${b || ''}`) }} />)}</div>
        </div>
      ))}
      {!days.length && <div className="notice">Aucun événement ne correspond à ces filtres.</div>}
    </div>
  )
}

function EventItem({ e, highlight, onOpenDoc }: { e: Event; highlight: boolean; onOpenDoc: (s: string, b?: string) => void }) {
  if (e.enigma) {
    return (
      <div id={e.id} className="ev enigma">
        <div className="tag">Énigme</div>
        <div className="title"><a href={`#/enigme/${e.id}`}>{e.title}</a></div>
        <div className="meta"><span>Construite à partir du 10-K publié le {fmtDate(e.published_at, true)}</span></div>
        <div style={{ marginTop: 6 }}><a className="btn" href={`#/enigme/${e.id}`}>Ouvrir l'énigme</a></div>
      </div>
    )
  }
  return (
    <div id={e.id} className={`ev i${e.importance}`} style={highlight ? { background: 'var(--n-original-bg)' } : undefined}>
      <div className="title">{e.title}</div>
      {e.series_ref && (
        <div style={{ margin: '4px 0' }}>
          <Num id={`s:${e.series_ref.series}:${e.series_ref.from}`} /> le {fmtDate(e.series_ref.from)} → <Num id={`s:${e.series_ref.series}:${e.series_ref.to}`} /> le {fmtDate(e.series_ref.to)}
          <span className="tiny muted"> (données originales, vintage de l'instantané)</span>
        </div>
      )}
      {e.quote && <blockquote lang="en">« {e.quote} »</blockquote>}
      <div className="meta">
        <span>{e.kind}</span>
        <span>publié {fmtDate(e.published_at, e.source?.published_precision === 'minute')}{e.source?.published_precision === 'day' ? ' (date seule)' : ''}{e.series_ref ? ' (au plus tard, d\'après le vintage)' : ''}</span>
        {e.source && (e.source_id.startsWith('fred:') ? <a href={`#/series/${e.series_ref?.series}`}>{e.source.title}</a>
          : <a href={`#/doc/${e.source_id}?b=${e.block_id || ''}`} onClick={ev => { ev.preventDefault(); onOpenDoc(e.source_id, e.block_id) }}>{e.source.title}</a>)}
      </div>
      <div style={{ marginTop: 4 }}>{e.entities.map(x => <a key={x} className="chip" href={`#/e/${x}`}>{x}</a>)}</div>
    </div>
  )
}

export function Enigma({ id }: { id: string }) {
  const { prefs, askProfessor, recordPage, toast } = useDesk()
  const [e, setE] = useState<Event | null>(null)
  const [pos, setPos] = useState('')
  const [conf, setConf] = useState(40)
  useEffect(() => { get<{ events: Event[] }>('/api/feed', { as_of: prefs.snapshot }).then(r => setE(r.events.find(x => x.id === id) || null)) }, [id, prefs.snapshot])
  useEffect(() => { document.title = 'Énigme — Desk'; recordPage('Énigme') }, [id])
  if (!e) return <div className="page"><p className="muted">Énigme non visible à cette date.</p></div>
  return (
    <div className="page">
      <div className="enigma" style={{ maxWidth: 820 }}>
        <div className="tag">Énigme · présentée sans la réponse</div>
        <h1 style={{ margin: '6px 0 10px' }}>{e.title}</h1>
        <RichText text={e.body || ''} />
        <div className="tiny muted">Chiffres : survole-les pour la source, la définition, la période, la date de publication et la nature.</div>
      </div>
      <div className="section">
        <h3>Pistes pour chercher</h3>
        <div>
          {[['htm-afs', 'HTM contre AFS'], ['duration', 'Duration'], ['svb', 'SVB Financial Group'], ['ust2y', 'UST 2 ans'], ['bank-run', 'Run bancaire']].map(([k, l]) => <a key={k} className="chip" href={`#/e/${k}`}>{l}</a>)}
          <a className="chip" href={`#/doc/10k-2022?b=${e.block_id || ''}`}>10-K : passage du CET1</a>
          <a className="chip" href="#/workspace">Ouvrir le modèle</a>
        </div>
        <div className="row" style={{ marginTop: 8 }}>
          <button className="btn" onClick={() => askProfessor("Aide-moi à attaquer cette énigme sans me donner la réponse : quelles questions dois-je me poser ? " + e.title)}>Demander une piste au professeur</button>
        </div>
      </div>
      <div className="section" style={{ maxWidth: 680 }}>
        <h3>Ma réponse provisoire</h3>
        <p className="small muted">Enregistrée comme position (« pensé »), datée, avec ton niveau de confiance et l'instantané {prefs.snapshot}.</p>
        <textarea className="field" value={pos} onChange={ev => setPos(ev.target.value)} placeholder="Mon hypothèse : …" />
        <div className="row" style={{ marginTop: 6 }}>
          <label className="small">Confiance <input type="range" min={0} max={100} step={5} value={conf} onChange={ev => setConf(+ev.target.value)} /> <span className="mono">{conf} %</span></label>
          <button className="btn primary" disabled={!pos.trim()} onClick={async () => {
            await send('POST', '/api/positions', { text: pos, confidence: conf, entity: 'svb-case', snapshot: prefs.snapshot, about: e.id })
            setPos(''); toast('Position enregistrée')
          }}>Enregistrer la position</button>
        </div>
      </div>
    </div>
  )
}
