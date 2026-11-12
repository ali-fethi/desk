import { useEffect, useState } from 'react'
import type { Event } from '../api'
import { fmtDate, get } from '../api'
import { useDesk } from '../store'

// Fenêtre du cas sur la bande (le fil complet remonte au cycle de hausse 2022)
const W0 = new Date('2023-02-15T00:00:00Z').getTime()
const W1 = new Date('2023-03-21T00:00:00Z').getTime()
const pct = (d: string) => Math.max(0, Math.min(100, ((new Date(d + 'T12:00:00Z').getTime() - W0) / (W1 - W0)) * 100))

/** Bande de temps : l'instantané est une coupure. À droite, hachuré : non connu. Aucun repère n'y est dessiné (pas de fuite). */
export function TimeBand() {
  const { meta, prefs, setPrefs, snap } = useDesk()
  const [evs, setEvs] = useState<Event[]>([])
  useEffect(() => { get<{ events: Event[] }>('/api/feed', { as_of: prefs.snapshot }).then(r => setEvs(r.events)) }, [prefs.snapshot])
  if (!meta || !snap) return <div className="timeband" />
  const cut = pct(snap.date) + 1.5
  const marks = ['2023-02-15', '2023-03-01', '2023-03-15']
  return (
    <div className="timeband" aria-label="Instantané actif">
      <div className="track">
        {marks.map(m => <span key={m} className="axis" style={{ left: `${pct(m)}%` }}>{fmtDate(m)}</span>)}
        {evs.filter(e => e.date >= '2023-02-15').map(e => (
          <span key={e.id} className={`tick i${e.importance} ${e.enigma ? 'enigma' : ''}`} style={{ left: `${pct(e.date)}%` }} title={`${fmtDate(e.date)} — ${e.title}`} />
        ))}
        <div className="future" style={{ left: `${cut}%` }}><span>non connu à cette date</span></div>
      </div>
      <div className="snaps">
        {meta.snapshots.map((s, i) => (
          <button key={s.id} className={s.id === prefs.snapshot ? 'on' : ''} onClick={() => setPrefs({ snapshot: s.id })}
            title={`${s.label} — ${s.description} (Alt+Maj+${i + 1})`}>{s.id === 'A2' ? 'A′' : s.id} · {new Date(s.date + 'T12:00:00').toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })}</button>
        ))}
        <span className="label">{snap.label}. Historique : aucune donnée en temps réel.</span>
      </div>
    </div>
  )
}
