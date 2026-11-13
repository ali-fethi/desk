// Atelier : le travail approfondi sur un événement, sur une seule page. Les données du Desk à explorer (Explorer), les chiffres
// vérifiés et calculés avec leur source, les sources lisibles, l'enquête si elle existe, et le professeur qui connaît le contexte.
// Il confronte le raisonnement d'Ali quand Ali le demande ; il n'impose ni question ni parcours.
import { Fragment, useEffect, useState } from 'react'
import { figTxt } from '../live/mechanisms'
import { get, send } from '../api'
import { Explorer } from './Explorer'

const plain = (s: string) => String(s || '').replace(/\s*\[(?!cours:)[^\]]{1,160}\]/g, '').replace(/\*\*([^*]+)\*\*/g, '$1')

export function Atelier({ id }: { id: string }) {
  const [e, setE] = useState<any>(null)
  const [inv, setInv] = useState<any>(null)
  const [q, setQ] = useState('')
  const [ans, setAns] = useState<{ q: string; a: string }[]>([])
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    get<any>(`/api/veille/event/${id}`).then(r => { setE(r); document.title = `Atelier : ${r.title} — Desk` })
    get<any>(`/api/veille/event/${id}/enquete`).then(setInv).catch(() => {})
  }, [id])
  if (!e) return <main className="at"><p className="dx-note">Chargement…</p></main>
  const day = (e.source_published_at || '').slice(0, 10)
  const dayFr = day ? new Date(day).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' }) : ''
  const series = e.card?.donnees?.series || []
  const ask = async () => {
    if (!q.trim()) return
    setBusy(true)
    try {
      const d = await send<any>('POST', '/api/professor/ask', { question: q, context: { snapshot: 'F3', event_id: id, mode: 'copilot', register: 'auto', page: { route: location.hash, title: document.title } } })
      setAns(a => [...a, { q, a: plain(d.turn?.answer || d.error || 'Pas de réponse.') }]); setQ('')
    } finally { setBusy(false) }
  }
  const figs = (e.figures || []) as any[]
  const r = inv?.status === 'done' ? inv.result : null
  return (
    <main className="at">
      <header className="at-head">
        <span className="at-tag">Atelier</span><span className="dx-note">{e.card?.attribution || e.publisher}{dayFr ? `, ${dayFr}` : ''}</span>
        <h1>{e.title || e.card?.headline}</h1>
        <p>{e.dek || e.card?.dek}</p>
        <p className="dx-note"><a href={`/#/e/${id}`}>← Retour à la lecture</a>{e.histoire ? <> · <a href={`/#/h/${e.histoire.thread.id}`}>Son histoire : {e.histoire.thread.title}</a></> : null}</p>
      </header>
      <div className="at-grid">
        <div>
          <section className="at-card"><h2>Explorer les données</h2>
            {series.length ? <Explorer series={series} eventDate={day} /> : <p className="dx-note">Aucune série du Desk n'est rattachée à cet événement. Ajoute-en une :</p>}
            {!series.length && <Explorer series={[]} eventDate={day} />}
          </section>
          {r && <section className="at-card"><h2>L'enquête du Desk</h2><p className="at-ans">{plain(r.conclusion)}</p>
            {(r.retraits || []).length > 0 && <><h2>Retiré à la contre-lecture</h2><ul>{r.retraits.map((x: any) => <li key={x.affirmation}>{x.affirmation} <small className="dx-note">({x.pourquoi})</small></li>)}</ul></>}
          </section>}
        </div>
        <div>
          <section className="at-card"><h2>Les chiffres et leur nature</h2>
            <div className="at-fig">{figs.map(f => <Fragment key={f.id}><b>{figTxt(f)}</b><span>{f.label}<small>{f.calc ? `calcul du Desk : ${String(f.calc.formula).replace(/ autre\b/g, '')}` : f.nature === 'rapporte' ? `rapporté par ${f.source_publisher}` : `vérifié : ${f.source_publisher || 'source primaire'}`}</small></span></Fragment>)}</div>
            {!figs.length && <p className="dx-note">Aucun chiffre vérifié.</p>}
          </section>
          <section className="at-card at-src"><h2>Sources</h2><ul>{(e.sources || []).map((s: any) => <li key={s.url}>{s.url?.startsWith('desk:') ? s.publisher : <a href={s.role === 'primaire' ? `/#/e/${id}/source` : s.url} target="_blank" rel="noreferrer">{s.publisher}</a>}
            <small>{({ primaire: 'source primaire', presse: 'presse', donnees: 'données du Desk', importe: 'article apporté' } as any)[s.role] || s.role}{s.lu ? `, ${s.lu}` : ''}</small></li>)}</ul></section>
          <section className="at-card at-prof"><h2>Le professeur</h2>
            <textarea value={q} onChange={x => setQ(x.target.value)} placeholder="Pose ta question, ou soumets ton raisonnement : le professeur le confronte aux données et aux sources." />
            <button onClick={ask} disabled={busy}>{busy ? 'Le professeur réfléchit…' : 'Demander'}</button>
            {ans.slice().reverse().map((x, i) => <div key={i} className="at-ans"><b>{x.q}</b>{'\n'}{x.a}</div>)}
          </section>
        </div>
      </div>
    </main>
  )
}
