// Explorer : marchés, entreprises, notions — fiches lisibles (pas d'identifiants), graphiques séparés par unité.
import { useEffect, useState } from 'react'
import type { Entity } from '../api'
import { get } from '../api'
import { useDesk } from '../store'
import { N, Rich, SeriesByUnit } from './kit'

const GROUPS: [string, string[]][] = [
  ['Marchés', ['ust2y', 'fed']],
  ['Entreprises et autorités', ['svb', 'fdic', 'btfp']],
  ['Notions', ['duration', 'convexity', 'htm-afs', 'deposit-beta', 'bank-run']],
]
const TAG: Record<string, string> = { 'ust2y': 'Taux', fed: 'Banque centrale', svb: 'Banque', fdic: 'Régulateur', btfp: 'Programme', duration: 'Notion', convexity: 'Notion', 'htm-afs': 'Comptabilité', 'deposit-beta': 'Notion', 'bank-run': 'Notion' }

export function Explore({ base }: { base: string }) {
  const { prefs } = useDesk()
  const [ents, setEnts] = useState<Entity[]>([])
  useEffect(() => { get<{ entities: Entity[] }>('/api/entities', { as_of: prefs.snapshot }).then(r => setEnts(r.entities)) }, [prefs.snapshot])
  return (
    <div className="p-wrap">
      <h1 style={{ margin: '12px 0 6px' }}>Explorer</h1>
      <p className="p-muted">Marchés, entreprises et notions du dossier en cours. Chaque fiche renvoie vers les autres.</p>
      {GROUPS.map(([g, ids]) => {
        const list = ids.map(i => ents.find(e => e.id === i)).filter(Boolean) as Entity[]
        if (!list.length) return null
        return <div key={g} style={{ marginTop: 22 }}><h3 style={{ marginBottom: 10 }}>{g}</h3>
          <div className="p-entries" style={{ marginTop: 0 }}>{list.map(e => (
            <a key={e.id} className="p-entry" href={`#${base}/e/${e.id}`}><span>{TAG[e.id]}</span><b>{e.name.replace(/ \(.*\)$/, '')}</b><span>{(e.explain || '').replace(/\{\{[^}]+\}\}/g, '…').slice(0, 80)}…</span></a>
          ))}</div></div>
      })}
    </div>
  )
}

export function Fiche({ id, base }: { id: string; base: string }) {
  const { prefs, recordPage } = useDesk()
  const [e, setE] = useState<Entity | null | undefined>()
  const [all, setAll] = useState<Entity[]>([])
  useEffect(() => {
    get<Entity>(`/api/entity/${id}`, { as_of: prefs.snapshot }).then(setE).catch(() => setE(null))
    get<{ entities: Entity[] }>('/api/entities', { as_of: prefs.snapshot }).then(r => setAll(r.entities))
  }, [id, prefs.snapshot])
  useEffect(() => { if (e) { document.title = e.name + ' — Desk'; recordPage(e.name) } }, [e?.id])
  if (e === undefined) return <div className="p-wrap p-muted">Chargement…</div>
  if (e === null) return <div className="p-wrap"><h2>Pas encore d'actualité</h2><p className="p-muted">Cette page n'existe pas à la date des données.</p></div>
  const name = (x: string) => all.find(a => a.id === x)?.name.replace(/ \(.*\)$/, '') || x
  const kfacts = (e.fact_objs || []).slice(0, 4)
  return (
    <div className="p-wrap">
      <div className="p-small p-muted" style={{ marginTop: 12 }}>{TAG[id] || e.type}</div>
      <h1 style={{ marginBottom: 14 }}>{e.name}</h1>
      {kfacts.length > 0 && <div className="p-kpis" style={{ marginBottom: 22 }}>{kfacts.map(f => (
        <div key={f.id} className="p-kpi"><div className="v" style={{ fontSize: 28 }}><N fact={f} unit="" big /><small>{f.unit}</small></div><div className="l">{f.label}</div></div>
      ))}</div>}
      <div className="p-read p-prose"><Rich text={e.explain} /></div>
      {e.series.length > 0 && <div style={{ marginTop: 20 }}><SeriesByUnit ids={e.series} start={id === 'fed' || id === 'ust2y' ? '2022-01-01' : undefined} /></div>}
      {(e.fact_objs || []).length > 4 && <details className="p-deeper"><summary>Tous les chiffres ({(e.fact_objs || []).length})</summary>
        <table className="p-model"><tbody>{(e.fact_objs || []).map(f => <tr key={f.id}><td>{f.label}<div className="p-tiny p-muted">{f.period}</div></td><td className="v"><N fact={f} unit="" /></td><td className="u">{f.unit}</td></tr>)}</tbody></table></details>}
      <div style={{ marginTop: 22 }}><div className="p-small p-muted" style={{ marginBottom: 8 }}>Pour continuer</div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>{e.links.map(l => <a key={l} className="p-chip" style={{ textDecoration: 'none' }} href={`#${base}/e/${l}`}>{name(l)}</a>)}
          <a className="p-chip" style={{ textDecoration: 'none' }} href={`#${base}/s/svb`}>L'analyse SVB</a></div></div>
    </div>
  )
}

export function MyResearch({ base }: { base: string }) {
  const [d, setD] = useState<any[]>([])
  useEffect(() => { get<any>('/api/dossiers').then(r => setD(r.items)) }, [])
  return (
    <div className="p-wrap">
      <h1 style={{ margin: '12px 0 6px' }}>Mes recherches</h1>
      {!d.length && <p className="p-muted">Rien de gardé pour l'instant. Depuis une analyse, « Garder » fige ce que tu as vu, noté et modélisé.</p>}
      <div style={{ display: 'grid', gap: 10, marginTop: 14 }}>{d.map(x => (
        <a key={x.id} className="p-entry" style={{ minHeight: 0 }} href={`#/dossier/${x.id}`}><b>{x.title}</b><span>{x.n_pages} pages · {x.n_notes} notes · données du {x.snapshot === 'A' ? '27 févr. 2023' : x.snapshot === 'A2' ? '9 mars 2023' : '17 mars 2023'}</span></a>
      ))}</div>
      <p className="p-tiny p-muted" style={{ marginTop: 14 }}>Le comparatif « ce qui a changé » s'ouvre encore dans l'interface V0 pendant le prototypage.</p>
    </div>
  )
}
