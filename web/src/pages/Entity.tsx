import { useEffect, useState } from 'react'
import type { Entity as E, Fact, Series } from '../api'
import { fmtDate, get } from '../api'
import { SeriesChart } from '../components/Chart'
import { NatureTag, Num, Provenance } from '../components/Num'
import { RichText } from '../components/RichText'
import { useDesk } from '../store'

const VER_SHORT: Record<string, string> = { api: 'API', doc_xbrl: 'doc + XBRL', doc_anchored: 'doc ancré', calc: 'calcul', vintage: 'vintage', manual: 'à vérifier' }

export function FactTable({ facts }: { facts: Fact[] }) {
  return (
    <table className="t">
      <thead><tr><th>Chiffre</th><th className="r">Valeur</th><th>Période</th><th>Publié</th><th>Nature</th><th>Vérification</th></tr></thead>
      <tbody>
        {facts.map(f => (
          <tr key={f.id}>
            <td><a href={`#/fact/${f.id}`}>{f.label}</a></td>
            <td className="r"><Num fact={f} /></td>
            <td className="mono">{f.period}</td>
            <td>{fmtDate(f.published_at)}</td>
            <td><NatureTag n={f.nature} /></td>
            <td className="tiny" title={f.verification_detail}>{VER_SHORT[f.verification] || f.verification}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export function Entity({ id }: { id: string }) {
  const { prefs, meta, recordPage, askProfessor } = useDesk()
  const [e, setE] = useState<E | null | undefined>(undefined)
  const [all, setAll] = useState<E[]>([])
  useEffect(() => {
    get<E>(`/api/entity/${id}`, { as_of: prefs.snapshot }).then(setE).catch(() => setE(null))
    get<{ entities: E[] }>('/api/entities', { as_of: prefs.snapshot }).then(r => setAll(r.entities))
  }, [id, prefs.snapshot])
  useEffect(() => { if (e) { document.title = `${e.name} — Desk`; recordPage(e.name) } }, [e?.id, e?.name])
  if (e === undefined) return <div className="page muted">Chargement…</div>
  if (e === null) return <div className="page"><h1>Page non disponible</h1><p className="muted">Cette page n'existe pas à la date de l'instantané {prefs.snapshot}.</p><a className="btn" href="#/feed">Retour au fil</a></div>
  const name = (x: string) => all.find(a => a.id === x)?.name || x
  const series = e.series.filter(s => !meta?.series.find(m => m.id === s)?.absent_in.includes(prefs.snapshot))
  return (
    <div className="page">
      <div className="tiny muted">{e.type}</div>
      <div className="spread"><h1>{e.name}</h1>
        <button className="btn" onClick={() => askProfessor(`Explique-moi « ${e.name} » dans le contexte du dossier, à la date de l'instantané.`)}>Demander au professeur</button></div>
      <div className="grid2" style={{ gridTemplateColumns: 'minmax(0,1.4fr) minmax(0,1fr)', marginTop: 10 }}>
        <div>
          <div className="row" style={{ marginBottom: 4 }}><NatureTag n="interpretation" extra="texte pédagogique rédigé, non sourcé ; ses chiffres sont sourcés" /></div>
          <RichText text={e.explain} />
        </div>
        <div>
          <h3 style={{ marginBottom: 6 }}>Pages liées</h3>
          <div>{e.links.map(l => <a key={l} className="chip" href={`#/e/${l}`}>{name(l)}</a>)}</div>
          {!!e.backlinks?.length && <><div className="tiny muted" style={{ marginTop: 8 }}>Mentionnée par</div><div>{e.backlinks.map(l => <a key={l} className="chip" href={`#/e/${l}`}>{name(l)}</a>)}</div></>}
        </div>
      </div>
      {series.length > 0 && <div className="section"><h3>Séries</h3><SeriesChart ids={series} start={e.id === 'svb-case' ? '2022-01-01' : undefined} /></div>}
      {!!e.fact_objs?.length && <div className="section"><h3>Faits sourcés</h3><FactTable facts={e.fact_objs} /></div>}
      {!!e.events?.length && (
        <div className="section"><h3>Événements du fil</h3>
          <table className="t"><tbody>{e.events.map(ev => (
            <tr key={ev.id}><td className="mono" style={{ width: 110 }}>{ev.date}</td><td><a href={ev.enigma ? `#/enigme/${ev.id}` : `#/feed?ev=${ev.id}`}>{ev.title}</a></td><td className="tiny muted">{ev.kind}</td></tr>
          ))}</tbody></table>
        </div>
      )}
    </div>
  )
}

export function FactPage({ id }: { id: string }) {
  const { prefs, recordPage } = useDesk()
  const [f, setF] = useState<Fact | null | undefined>()
  useEffect(() => { get<Fact>(`/api/fact/${id}`, { as_of: prefs.snapshot }).then(setF).catch(() => setF(null)) }, [id, prefs.snapshot])
  useEffect(() => { if (f) { document.title = `${f.label} — Desk`; recordPage(f.label) } }, [f?.id])
  if (f === undefined) return <div className="page muted">Chargement…</div>
  if (f === null) return <div className="page"><h1>Non disponible à cette date</h1><p className="muted">Ce chiffre n'était pas publié à la date de l'instantané {prefs.snapshot}.</p></div>
  return (
    <div className="page" style={{ maxWidth: 760 }}>
      <div className="tiny muted">Fiche du chiffre</div>
      <h1 style={{ marginBottom: 10 }}>{f.label}</h1>
      <div className="prov" style={{ position: 'static', width: 'auto', boxShadow: 'none' }}><Provenance f={f} /></div>
      {f.entities?.length ? <div className="section"><h3>Pages qui l'utilisent</h3>{f.entities.map(x => <a key={x} className="chip" href={`#/e/${x}`}>{x}</a>)}</div> : null}
      {f.inputs?.length ? <div className="section"><h3>Calculé à partir de</h3>{f.inputs.map(x => <div key={x}><a href={`#/fact/${x}`} className="mono">{x}</a> : <Num id={x} /></div>)}</div> : null}
    </div>
  )
}

export function SeriesPage({ id }: { id: string }) {
  const { prefs, recordPage } = useDesk()
  const [s, setS] = useState<Series | null>(null)
  useEffect(() => { get<Series>(`/api/series/${id}`, { as_of: prefs.snapshot }).then(setS) }, [id, prefs.snapshot])
  useEffect(() => { if (s) { document.title = `${s.meta.label} — Desk`; recordPage(s.meta.label) } }, [s?.meta.id])
  if (!s) return <div className="page muted">Chargement…</div>
  if (s.absent) return <div className="page"><h1>Non disponible à cette date</h1></div>
  const last = s.obs.slice(-25).reverse()
  return (
    <div className="page">
      <div className="tiny muted">Série FRED/ALFRED · {s.meta.id}</div>
      <h1>{s.meta.label}</h1>
      <p className="small">{s.meta.definition}</p>
      <dl className="small" style={{ display: 'grid', gridTemplateColumns: '160px 1fr', gap: '2px 10px' }}>
        <dt className="muted">Titre officiel</dt><dd style={{ margin: 0 }}>{s.meta.title} <span className="tiny muted">(contrôlé par script)</span></dd>
        <dt className="muted">Vintage</dt><dd style={{ margin: 0 }}>{fmtDate(s.vintage.vintage_date)} · <a href={s.vintage.url} target="_blank" rel="noreferrer">téléchargement</a> · sha256 <span className="mono tiny">{s.vintage.sha256?.slice(0, 12)}</span></dd>
        <dt className="muted">Mode d'accès</dt><dd style={{ margin: 0 }}>{s.meta.mode === 'api' ? 'API FRED avec clé (dates de publication exactes)' : 'CSV public ALFRED par vintage (date de publication bornée par le vintage) — ajouter FRED_API_KEY pour les dates exactes'}</dd>
        <dt className="muted">Source</dt><dd style={{ margin: 0 }}><a href={s.meta.source_url} target="_blank" rel="noreferrer">{s.meta.source_url}</a></dd>
      </dl>
      <div className="section"><SeriesChart ids={[id]} /></div>
      <div className="section"><h3>Dernières observations connues</h3>
        <table className="t" style={{ maxWidth: 560 }}><thead><tr><th>Date</th><th className="r">Valeur</th><th>Connue le</th></tr></thead>
          <tbody>{last.map(o => <tr key={o.date}><td className="mono">{o.date}</td><td className="r"><Num id={`s:${id}:${o.date}`} /></td><td className="tiny">{o.known_by} · {o.known_by_precision}</td></tr>)}</tbody></table>
      </div>
    </div>
  )
}
