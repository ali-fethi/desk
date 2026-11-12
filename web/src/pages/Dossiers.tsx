import { useEffect, useMemo, useState } from 'react'
import type { Fact } from '../api'
import { fmtDate, fmtNum, get, send } from '../api'
import { NatureTag } from '../components/Num'
import { compute, modelForServer, withComputed } from '../model'
import type { ModelCell } from '../store'
import { useDesk } from '../store'

const snapName = (s: string) => (s === 'A2' ? 'A′' : s)

export function SaveDossier({ onClose }: { onClose: () => void }) {
  const { prefs, snap, sessionPages, model, toast, go } = useDesk()
  const [title, setTitle] = useState(`SVB — recherche du ${snap?.date}`)
  const [summary, setSummary] = useState('')
  const [notes, setNotes] = useState<any[]>([])
  const [positions, setPositions] = useState<any[]>([])
  useEffect(() => {
    get<{ items: any[] }>('/api/notes').then(r => setNotes(r.items.filter(n => n.snapshot === prefs.snapshot)))
    get<{ items: any[] }>('/api/positions').then(r => setPositions(r.items.filter(n => n.snapshot === prefs.snapshot)))
  }, [prefs.snapshot])
  const pages = sessionPages.filter(p => true)
  async function save() {
    const factIds = new Set<string>()
    for (const p of pages) { const m = p.route.match(/^\/fact\/([a-z]_[a-z0-9_]+)/); if (m) factIds.add(m[1]) }
    for (const p of pages) { const m = p.route.match(/^\/e\/([\w-]+)/); if (m) { try { const e = await get<any>(`/api/entity/${m[1]}`, { as_of: prefs.snapshot }); e.facts.forEach((f: string) => factIds.add(f)) } catch { /* page non visible */ } } }
    const d = await send<any>('POST', '/api/dossiers', {
      title, summary, snapshot: prefs.snapshot, pages, notes, positions, fact_ids: [...factIds],
      model: model.length ? modelForServer(withComputed(model)) : null, series_ids: ['DGS2'],
    })
    toast(`Recherche gardée, figée sur l'instantané ${snapName(prefs.snapshot)}`); onClose(); go(`/dossier/${d.id}`)
  }
  return (
    <div className="modal-back" onMouseDown={onClose}>
      <div className="modal" onMouseDown={e => e.stopPropagation()} role="dialog" aria-label="Garder cette recherche">
        <h2>Garder cette recherche</h2>
        <p className="small muted">Le parcours devient un dossier figé sur l'instantané {snapName(prefs.snapshot)} : il ne sera plus jamais modifié. Il contient les pages vues, les notes, les positions, le modèle et les échanges marqués utiles.</p>
        <label className="small">Titre<input className="field" value={title} onChange={e => setTitle(e.target.value)} autoFocus /></label>
        <label className="small" style={{ display: 'block', marginTop: 8 }}>Résumé (facultatif)<textarea className="field" value={summary} onChange={e => setSummary(e.target.value)} /></label>
        <div className="small" style={{ margin: '8px 0' }}>{pages.length} page{pages.length > 1 ? 's' : ''} vue{pages.length > 1 ? 's' : ''} · {notes.length} note{notes.length > 1 ? 's' : ''} · {positions.length} position{positions.length > 1 ? 's' : ''} · modèle {model.length ? 'inclus' : 'non ouvert'}</div>
        <div className="row"><button className="btn primary" onClick={save}>Garder la recherche</button><button className="btn" onClick={onClose}>Annuler</button></div>
      </div>
    </div>
  )
}

export function DossierList() {
  const { recordPage } = useDesk()
  const [items, setItems] = useState<any[]>([])
  useEffect(() => { get<{ items: any[] }>('/api/dossiers').then(r => setItems(r.items)); document.title = 'Recherches gardées — Desk'; recordPage('Recherches gardées') }, [])
  return (
    <div className="page">
      <h1>Recherches gardées</h1>
      <p className="muted small">Chaque dossier est figé sur son instantané. Ouvert sur un autre instantané, il montre ce qui a changé sans être modifié.</p>
      {!items.length && <div className="notice">Aucune recherche gardée. Pour en créer une : « Garder cette recherche » dans la barre du haut (Ctrl+S).</div>}
      <table className="t"><thead><tr><th>Titre</th><th>Instantané</th><th>Créé</th><th className="r">Pages</th><th className="r">Notes</th></tr></thead>
        <tbody>{items.map(d => <tr key={d.id}><td><a href={`#/dossier/${d.id}`}>{d.title}</a></td><td>{snapName(d.snapshot)}</td><td>{new Date(d.created_at.replace(/(\d{2})(\d{2})$/, '$1:$2')).toLocaleString('fr-FR')}</td><td className="r mono">{d.n_pages}</td><td className="r mono">{d.n_notes}</td></tr>)}</tbody></table>
    </div>
  )
}

export function Dossier({ id }: { id: string }) {
  const { prefs, setPrefs, meta, recordPage } = useDesk()
  const [d, setD] = useState<any>(null)
  const [diff, setDiff] = useState<any>(null)
  useEffect(() => { get<any>(`/api/dossiers/${id}`).then(x => { setD(x); document.title = `${x.title} — Desk`; recordPage(`Dossier : ${x.title}`) }) }, [id])
  useEffect(() => { if (d && prefs.snapshot !== d.snapshot) get<any>(`/api/dossiers/${id}/diff`, { as_of: prefs.snapshot }).then(setDiff); else setDiff(null) }, [d, prefs.snapshot])
  if (!d) return <div className="page muted">Chargement…</div>
  const cells: ModelCell[] = d.model?.cells || []
  return (
    <div className="page">
      <div className="tiny muted">Recherche gardée · figée sur l'instantané {snapName(d.snapshot)} · créée le {new Date(d.created_at.replace(/(\d{2})(\d{2})$/, '$1:$2')).toLocaleString('fr-FR')} · fichier en lecture seule</div>
      <h1>{d.title}</h1>
      {d.summary && <p>{d.summary}</p>}
      <div className="row" style={{ margin: '8px 0' }}>
        <span className="small">Ouvrir sur l'instantané :</span>
        {meta?.snapshots.map(s => <button key={s.id} className={`btn ${prefs.snapshot === s.id ? 'primary' : ''}`} onClick={() => setPrefs({ snapshot: s.id })}>{snapName(s.id)}{s.id === d.snapshot ? ' (origine)' : ''}</button>)}
      </div>
      {diff && <WhatChanged diff={diff} cells={cells} />}
      <div className="section"><h3>Version {snapName(d.snapshot)}, intacte</h3>
        <div className="grid2">
          <div>
            <h4 className="small">Pages consultées</h4>
            <ol className="small">{d.pages.map((p: any, i: number) => <li key={i}><a href={`#${p.route}`}>{p.title}</a> <span className="tiny muted">{new Date(p.at).toLocaleTimeString('fr-FR')}</span></li>)}</ol>
            <h4 className="small">Notes</h4>
            {d.notes.length ? d.notes.map((n: any) => <div key={n.id} className="notice">{n.text}</div>) : <div className="tiny muted">Aucune.</div>}
            <h4 className="small">Positions (pensé)</h4>
            {d.positions.length ? d.positions.map((p: any) => <div key={p.id} className="notice"><b className="mono">{p.confidence} %</b> · {p.text} <span className="tiny muted">{p.created_at?.slice(0, 16)}</span></div>) : <div className="tiny muted">Aucune.</div>}
          </div>
          <div>
            <h4 className="small">Faits figés ({d.facts.length})</h4>
            <table className="t"><tbody>{d.facts.slice(0, 40).map((f: Fact) => <tr key={f.id}><td>{f.label}</td><td className="r mono">{fmtNum(f.value, f.unit)}</td><td><NatureTag n={f.nature} /></td></tr>)}</tbody></table>
            {d.series_points.map((p: any) => <div key={p.id} className="small">{p.label} : <span className="mono">{fmtNum(p.value, p.unit)}</span></div>)}
          </div>
        </div>
        {cells.length > 0 && <><h4 className="small">Modèle figé</h4><ModelTable cells={cells} /></>}
        {d.turns?.length > 0 && <><h4 className="small">Échanges marqués utiles</h4>{d.turns.map((t: any) => <div key={t.id} className="turn"><div className="q">{t.question}</div><div className="a small">{t.answer}</div></div>)}</>}
      </div>
    </div>
  )
}

function ModelTable({ cells, after }: { cells: any[]; after?: Record<string, any> }) {
  const f = (v: any, u?: string) => (typeof v === 'number' ? fmtNum(v, '', u === 'M$' ? 0 : 2) : v ?? '—')
  return (
    <table className="t"><thead><tr><th>Cellule</th><th>Libellé</th><th className="r">Valeur</th>{after && <th className="r">Recalculé</th>}<th>Unité</th><th>Nature</th></tr></thead>
      <tbody>{cells.map(c => {
        const changed = after && typeof after[c.addr] === 'number' && typeof c.value === 'number' && Math.abs(after[c.addr] - c.value) > 1e-6
        return <tr key={c.addr} style={changed ? { background: 'var(--n-hypothesis-bg)' } : undefined}><td className="mono">{c.addr}</td><td>{c.label}</td><td className="r mono">{f(c.value, c.unit)}</td>{after && <td className="r mono">{f(after[c.addr], c.unit)}</td>}<td>{c.unit}</td><td><NatureTag n={c.nature} /></td></tr>
      })}</tbody></table>
  )
}

function WhatChanged({ diff, cells }: { diff: any; cells: any[] }) {
  // recalcul du modèle du dossier avec les entrées sourcées de l'instantané cible (les hypothèses de l'utilisateur sont conservées)
  const recomputed = useMemo(() => {
    if (!cells.length) return null
    const byAddr: Record<string, any> = Object.fromEntries(diff.model_inputs.map((m: any) => [m.addr, m]))
    const mc: ModelCell[] = cells.map((c: any) => ({ ...c, value: byAddr[c.addr] && !c.overridden ? byAddr[c.addr].after : (c.formula ? undefined : c.value) }))
    return compute(mc)
  }, [diff, cells])
  const changedInputs = diff.model_inputs.filter((m: any) => m.before !== m.after)
  const revised = diff.series.filter((s: any) => s.revised.length)
  return (
    <div className="section" style={{ border: '1px solid var(--n-hypothesis)', padding: 12, borderRadius: 3 }}>
      <h3>Ce qui a changé : {snapName(diff.dossier.snapshot)} → {snapName(diff.to)}</h3>
      {diff.direction === 'arrière' && <div className="notice">Instantané antérieur à celui du dossier : on voit ce qui n'était pas encore connu.</div>}
      <div className="grid2">
        <div>
          <h4 className="small">Entrées sourcées du modèle</h4>
          {changedInputs.length ? <table className="t"><thead><tr><th>Cellule</th><th className="r">{snapName(diff.dossier.snapshot)}</th><th className="r">{snapName(diff.to)}</th></tr></thead>
            <tbody>{changedInputs.map((m: any) => <tr key={m.addr}><td>{m.addr} {m.label}{m.overridden ? ' — valeur sourcée ; ton hypothèse reste appliquée au recalcul' : ''}</td><td className="r mono">{m.before ?? 'n/d'}{m.before_date ? ` (${m.before_date})` : ''}</td><td className="r mono">{m.after ?? 'n/d'}{m.after_date ? ` (${m.after_date})` : ''}</td></tr>)}</tbody></table>
            : <div className="tiny muted">Aucune entrée du modèle ne change.</div>}
          {recomputed && <><h4 className="small">Effet sur le modèle (recalculé, la version d'origine reste intacte)</h4>
            <ModelTable cells={cells.filter((c: any) => c.nature !== 'original' || changedInputs.find((m: any) => m.addr === c.addr))} after={recomputed} /></>}
        </div>
        <div>
          <h4 className="small">Données nouvelles ({diff.new_facts.length})</h4>
          <table className="t"><tbody>{diff.new_facts.map((f: Fact) => <tr key={f.id}><td><a href={`#/fact/${f.id}`}>{f.label}</a></td><td className="r mono">{fmtNum(f.value, f.unit)}</td><td className="tiny">{fmtDate(f.published_at)}</td></tr>)}</tbody></table>
          <h4 className="small">Données révisées</h4>
          {revised.length ? revised.map((s: any) => (
            <details key={s.series_id} className="small"><summary>{s.label} : {s.revised.length} observation{s.revised.length > 1 ? 's' : ''} révisée{s.revised.length > 1 ? 's' : ''} (vintage {snapName(diff.dossier.snapshot)} → {snapName(diff.to)})</summary>
              <table className="t"><tbody>{s.revised.map((r: any) => <tr key={r.date}><td className="mono">{r.date}</td><td className="r mono">{r.before}</td><td className="r mono">{r.after}</td><td className="r mono">{(r.after - r.before).toFixed(4)}</td></tr>)}</tbody></table></details>
          )) : <div className="tiny muted">Aucune révision.</div>}
          <h4 className="small">Séries : nouvelles observations</h4>
          {diff.series.filter((s: any) => s.n_new).map((s: any) => <div key={s.series_id} className="small">{s.label} : {s.n_new} obs. ({s.new_from} → {s.new_to}) · dernière {s.last_before ? `${s.last_before.value} (${s.last_before.date})` : 'n/d'} → {s.last_after ? `${s.last_after.value} (${s.last_after.date})` : 'n/d'}</div>)}
          <h4 className="small">Événements nouveaux ({diff.new_events.length})</h4>
          {diff.new_events.map((e: any) => <div key={e.id} className="small"><span className="mono tiny">{e.date}</span> <a href={`#/feed?ev=${e.id}`}>{e.title}</a></div>)}
          <h4 className="small">Documents nouveaux ({diff.new_sources.length})</h4>
          {diff.new_sources.map((s: any) => <div key={s.id} className="small"><a href={`#/doc/${s.id}`}>{s.title}</a></div>)}
        </div>
      </div>
    </div>
  )
}
