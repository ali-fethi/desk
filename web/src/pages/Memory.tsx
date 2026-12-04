import { useEffect, useState } from 'react'
import { get, send } from '../api'
import { RichText } from '../components/RichText'
import { useDesk } from '../store'

const CONCEPTS = [['duration', 'Duration'], ['convexity', 'Convexité'], ['htm-afs', 'HTM contre AFS'], ['deposit-beta', 'Deposit beta'], ['bank-run', 'Run bancaire']]

export function Memory() {
  const { prefs, recordPage, toast } = useDesk()
  const [journal, setJournal] = useState<any[]>([])
  const [notes, setNotes] = useState<any[]>([])
  const [positions, setPositions] = useState<any[]>([])
  const [und, setUnd] = useState<any>({ items: [], exercises: {} })
  const [note, setNote] = useState('')
  const [pos, setPos] = useState({ text: '', confidence: 50, entity: '' })
  const [proof, setProof] = useState({ concept: 'duration', explanation: '', exercise_answer: '' })
  const [proofErr, setProofErr] = useState('')
  const load = () => {
    get<any>('/api/journal').then(r => setJournal(r.items.reverse()))
    get<any>('/api/notes').then(r => setNotes(r.items.reverse()))
    get<any>('/api/positions').then(r => setPositions(r.items.reverse()))
    get<any>('/api/understood').then(setUnd)
  }
  useEffect(() => { load(); document.title = 'Mémoire — Desk'; recordPage('Mémoire') }, [])
  const ex = und.exercises[proof.concept]
  return (
    <div className="page">
      <h1>Mémoire</h1>
      <p className="muted small">Trois états distincts. Consulté : automatique. Pensé : tes positions datées, avec un niveau de confiance. Compris : accordé seulement sur preuve explicite (version minimale). Tout est stocké en JSON dans <span className="mono">data/memory/</span>.</p>
      <div className="grid3" style={{ marginTop: 12 }}>
        <section>
          <h3>Consulté</h3>
          <div className="tiny muted">Pages vues, enregistrées automatiquement.</div>
          <table className="t"><tbody>{journal.slice(0, 40).map((j, i) => <tr key={i}><td className="tiny mono">{j.at?.slice(5, 16).replace('T', ' ')}</td><td><a href={`#${j.route}`}>{j.title}</a></td><td className="tiny">{j.snapshot === 'A2' ? 'A′' : j.snapshot}</td></tr>)}</tbody></table>
        </section>
        <section>
          <h3>Pensé</h3>
          <textarea className="field" placeholder="Position ou hypothèse…" value={pos.text} onChange={e => setPos({ ...pos, text: e.target.value })} />
          <div className="row" style={{ marginTop: 4 }}>
            <label className="small">Confiance <input type="range" min={0} max={100} step={5} value={pos.confidence} onChange={e => setPos({ ...pos, confidence: +e.target.value })} /> <span className="mono">{pos.confidence} %</span></label>
            <button className="btn primary" disabled={!pos.text.trim()} onClick={async () => { await send('POST', '/api/positions', { ...pos, snapshot: prefs.snapshot }); setPos({ text: '', confidence: 50, entity: '' }); load(); toast('Position enregistrée') }}>Enregistrer</button>
          </div>
          {positions.map(p => (
            <div key={p.id} className="notice">
              <div className="spread"><b className="mono">{p.confidence} %</b><span className="tiny muted">{p.created_at?.slice(0, 16).replace('T', ' ')} · instantané {p.snapshot === 'A2' ? 'A′' : p.snapshot}</span></div>
              {p.text}
            </div>
          ))}
          <h3 style={{ marginTop: 14 }}>Notes</h3>
          <textarea className="field" placeholder="Note libre…" value={note} onChange={e => setNote(e.target.value)} />
          <button className="btn" style={{ marginTop: 4 }} disabled={!note.trim()} onClick={async () => { await send('POST', '/api/notes', { text: note, snapshot: prefs.snapshot, author: 'utilisateur' }); setNote(''); load() }}>Ajouter la note</button>
          {notes.map(n => <div key={n.id} className="notice"><span className="tiny muted">{n.author} · {n.created_at?.slice(0, 16).replace('T', ' ')} · {n.snapshot === 'A2' ? 'A′' : n.snapshot}</span><br />{n.text}</div>)}
        </section>
        <section>
          <h3>Compris</h3>
          <div className="tiny muted">Preuve exigée : une explication écrite (80 caractères au moins) et, si le concept en a un, l'exercice résolu. La réponse est vérifiée par calcul côté serveur.</div>
          <select className="field" style={{ marginTop: 6 }} value={proof.concept} onChange={e => setProof({ ...proof, concept: e.target.value })}>{CONCEPTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          <textarea className="field" style={{ marginTop: 4 }} placeholder="Explique le concept avec tes mots…" value={proof.explanation} onChange={e => setProof({ ...proof, explanation: e.target.value })} />
          {ex && <div className="small" style={{ marginTop: 4 }}><RichText text={ex.prompt.replace(/\{(\w+)\}/g, '{{f:$1}}')} />
            <input className="field" placeholder="Ta réponse (nombre)" value={proof.exercise_answer} onChange={e => setProof({ ...proof, exercise_answer: e.target.value })} /></div>}
          <button className="btn primary" style={{ marginTop: 4 }} onClick={async () => {
            setProofErr('')
            try { await send('POST', '/api/understood', { ...proof, snapshot: prefs.snapshot }); toast('État « compris » accordé'); setProof({ ...proof, explanation: '', exercise_answer: '' }); load() }
            catch (e: any) { setProofErr(e.message === '422' ? 'Réponse à l\'exercice incorrecte : « compris » non accordé.' : e.message) }
          }}>Soumettre la preuve</button>
          {proofErr && <div className="notice warn">{proofErr}</div>}
          {und.items.map((u: any) => (
            <div key={u.id} className="notice"><b>{CONCEPTS.find(c => c[0] === u.concept)?.[1]}</b> <span className="tiny muted">{u.created_at?.slice(0, 10)}{u.check ? ` · exercice vérifié (${u.check.given} ≈ ${u.check.expected})` : ' · sans exercice'}</span><br /><span className="small">{u.explanation}</span></div>
          ))}
        </section>
      </div>
    </div>
  )
}

export function Limits() {
  const { meta, recordPage } = useDesk()
  useEffect(() => { document.title = 'Limites — Desk'; recordPage('Limites') }, [])
  return (
    <div className="page" style={{ maxWidth: 860 }}>
      <h1>Limites du prototype</h1>
      <p className="muted small">Ce qui n'est pas fait, ce qui est approximé, ce qui reste à valider (copie de docs/LIMITES.md).</p>
      <ul>{meta?.limits.map((l, i) => <li key={i} className="small" style={{ marginBottom: 4 }}>{l}</li>)}</ul>
    </div>
  )
}
