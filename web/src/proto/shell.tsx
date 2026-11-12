// Éléments de coque partagés : recherche rapide, fiche d'un chiffre, garder la recherche, petit menu.
import { useEffect, useState } from 'react'
import type { Fact } from '../api'
import { get, send } from '../api'
import { modelForServer, withComputed } from '../model'
import { useDesk } from '../store'
import { Prov } from './kit'

export function QuickSearch({ base, onClose, onAsk }: { base: string; onClose: () => void; onAsk: (q: string) => void }) {
  const { prefs, meta, go } = useDesk()
  const [q, setQ] = useState('')
  const [res, setRes] = useState<any[]>([])
  const [i, setI] = useState(0)
  useEffect(() => { const t = setTimeout(() => get<any>('/api/search', { as_of: prefs.snapshot, q }).then(r => setRes(r.results.slice(0, 8))), 80); return () => clearTimeout(t) }, [q, prefs.snapshot])
  const route = (r: any) => {
    if (r.kind === 'entité') return `${base}/e/${r.id}`
    if (r.kind === 'fait') return `${base}/fact/${r.id}`
    if (r.kind === 'document') return `${base}/work?doc=${r.id}`
    if (r.kind === 'série') return `${base}/e/${meta?.series.find(s => s.id === r.id)?.entity || 'ust2y'}`
    return `${base}/s/svb`
  }
  const items = [...(q.trim().length > 2 ? [{ ask: true, title: `Demander au professeur : « ${q.trim()} »` }] : []), ...res.map(r => ({ ...r, title: r.title.replace(/\s*\([A-Z0-9]{4,}\)$/, '') }))]
  const pick = (it: any) => { onClose(); if (it.ask) onAsk(q.trim()); else go(route(it)) }
  return (
    <div className="p-overlay" onMouseDown={onClose}>
      <div className="p-card" style={{ width: 'min(640px, 92vw)', padding: 0 }} onMouseDown={e => e.stopPropagation()}>
        <input autoFocus value={q} onChange={e => { setQ(e.target.value); setI(0) }} placeholder="Une entreprise, un marché, une notion, un chiffre… ou une question"
          onKeyDown={e => { if (e.key === 'Escape') onClose(); if (e.key === 'ArrowDown') setI(x => Math.min(x + 1, items.length - 1)); if (e.key === 'ArrowUp') setI(x => Math.max(x - 1, 0)); if (e.key === 'Enter' && items[i]) pick(items[i]) }}
          style={{ width: '100%', border: 0, borderBottom: '1px solid var(--line)', padding: '16px 18px', font: '400 17px var(--sans)', background: 'transparent', outline: 'none' }} aria-label="Rechercher" />
        <div style={{ padding: 6, maxHeight: '50vh', overflow: 'auto' }}>
          {items.map((it, k) => (
            <button key={k} onMouseEnter={() => setI(k)} onClick={() => pick(it)} style={{ display: 'flex', justifyContent: 'space-between', width: '100%', textAlign: 'left', border: 0, borderRadius: 8, padding: '9px 12px', background: k === i ? 'var(--bg)' : 'transparent' }}>
              <span>{it.title}</span><span className="p-tiny p-muted">{it.ask ? 'professeur' : it.kind === 'fait' ? 'chiffre' : it.subkind || it.kind}</span>
            </button>
          ))}
          {!items.length && <div className="p-muted p-small" style={{ padding: 12 }}>Tape un nom, une notion ou une question.</div>}
        </div>
      </div>
    </div>
  )
}

export function FactSheet({ id }: { id: string }) {
  const { prefs } = useDesk()
  const [f, setF] = useState<Fact | null | undefined>()
  useEffect(() => { get<Fact>(`/api/fact/${id}`, { as_of: prefs.snapshot }).then(setF).catch(() => setF(null)) }, [id, prefs.snapshot])
  if (f === undefined) return <div className="p-wrap p-muted">Chargement…</div>
  if (f === null) return <div className="p-wrap"><h2>Pas encore publié</h2><p className="p-muted">Ce chiffre n'existait pas à la date des données.</p></div>
  return <div className="p-wrap"><div className="p-card p-pop" style={{ position: 'static', width: 'min(620px, 100%)', marginTop: 16 }}><Prov f={f} /></div></div>
}

export function useKeep() {
  const { prefs, sessionPages, model, toast } = useDesk()
  return async (title: string) => {
    const d = await send<any>('POST', '/api/dossiers', { title, snapshot: prefs.snapshot, pages: sessionPages, fact_ids: ['c_htm_unrealized_loss', 'k_cet1_ratio', 'k_htm_duration', 'k_uninsured_us', 'e_afs_loss'], model: model.length ? modelForServer(withComputed(model)) : null, series_ids: ['DGS2'] })
    toast('Recherche gardée, figée à la date des données')
    return d
  }
}

export function Menu() {
  const { prefs, setPrefs } = useDesk()
  const [open, setOpen] = useState(false)
  return (
    <span style={{ position: 'relative' }}>
      <button className="p-link" onClick={() => setOpen(o => !o)} aria-expanded={open}>Réglages</button>
      {open && <div className="p-card" style={{ position: 'absolute', right: 0, top: 34, width: 260, zIndex: 30, padding: 12 }}>
        <div className="p-tiny p-muted" style={{ marginBottom: 6 }}>Thème</div>
        <div style={{ display: 'flex', gap: 6 }}>{[['auto', 'Système'], ['light', 'Clair'], ['dark', 'Sombre']].map(([v, l]) => <button key={v} className={`p-chip ${prefs.theme === v ? 'on' : ''}`} onClick={() => setPrefs({ theme: v as any })}>{l}</button>)}</div>
        <div className="p-tiny p-muted" style={{ margin: '12px 0 6px' }}>Autres expériences</div>
        <div style={{ display: 'grid', gap: 4 }}>
          <a href="#/a">Prototype A · Le Journal</a><a href="#/b">Prototype B · La Conversation</a><a href="#/feed">Interface V0</a><a href="#/limits">Limites du prototype</a>
        </div>
      </div>}
    </span>
  )
}
