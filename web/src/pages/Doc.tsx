import { useEffect, useRef, useState } from 'react'
import type { Source } from '../api'
import { fmtDate, get } from '../api'
import { useDesk } from '../store'

interface Block { block_id: string; seq: number; kind: string; section: string; text: string }
interface DocResp { source: Source & { n_blocks: number; sha256?: string; retrieved_at?: string; form?: string; items?: string }; sections: { section: string; first_block: string; n: number }[]; blocks: Block[] }

/** Lecteur de document source, ancré par bloc. `compact` : version panneau (à côté du modèle). */
export function DocView({ id, anchor, compact = false }: { id: string; anchor?: string; compact?: boolean }) {
  const { prefs, recordPage } = useDesk()
  const [d, setD] = useState<DocResp | null | undefined>()
  const [around, setAround] = useState(anchor)
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => { setAround(anchor) }, [anchor, id])
  useEffect(() => {
    get<DocResp>(`/api/doc/${id}`, { as_of: prefs.snapshot, ...(around ? { around } : { limit: '400' }) }).then(setD).catch(() => setD(null))
  }, [id, around, prefs.snapshot])
  useEffect(() => { if (d && !compact) { document.title = `${d.source.title} — Desk`; recordPage(d.source.title) } }, [d?.source.id])
  useEffect(() => { if (d && anchor) setTimeout(() => document.getElementById(`blk-${anchor}`)?.scrollIntoView({ block: 'center' }), 80) }, [d, anchor])
  if (d === undefined) return <div className="muted small">Chargement…</div>
  if (d === null) return <div className="notice">Document non disponible à la date de l'instantané {prefs.snapshot}.</div>
  const s = d.source
  const first = d.blocks[0]?.seq ?? 0
  const last = d.blocks[d.blocks.length - 1]?.seq ?? 0
  return (
    <div className={compact ? '' : 'doc'}>
      {!compact && (
        <nav className="toc" aria-label="Sections">
          <div className="tiny muted" style={{ marginBottom: 4 }}>Sections</div>
          {d.sections.map(x => <a key={x.first_block} href="#" onClick={e => { e.preventDefault(); setAround(x.first_block) }}>{x.section.slice(0, 60)}</a>)}
        </nav>
      )}
      <div ref={box}>
        <div className="tiny muted">{s.issuer}</div>
        <h2 style={{ fontSize: compact ? 'var(--fs-3)' : undefined }}>{s.title}</h2>
        <div className="small muted" style={{ margin: '4px 0 8px' }}>
          Publié {fmtDate(s.published_at, s.published_precision === 'minute')}{s.published_precision === 'day' ? ' (date seule)' : ''}
          {s.accession && <> · accession <span className="mono">{s.accession}</span></>}
          {s.url && <> · <a href={s.url} target="_blank" rel="noreferrer">original</a></>}
          {s.archive_url && <> · <a href={s.archive_url} target="_blank" rel="noreferrer">version archivée lue</a></>}
          {s.sha256 && <> · sha256 <span className="mono tiny">{s.sha256.slice(0, 12)}</span></>}
        </div>
        {s.note && <div className="notice">{s.note}</div>}
        {first > 0 && <button className="btn ghost" onClick={() => setAround(d.blocks[0].block_id)}>Remonter</button>}
        {d.blocks.map(b => (
          <div key={b.block_id} id={`blk-${b.block_id}`} className={`blk ${b.kind === 'row' ? 'row' : ''} ${b.block_id === anchor ? 'hit' : ''}`}>
            {!compact && <span className="bid">{b.block_id}</span>}{b.text}
          </div>
        ))}
        {last < s.n_blocks - 1 && <button className="btn ghost" onClick={() => setAround(d.blocks[d.blocks.length - 1].block_id)}>Suite ({s.n_blocks - last - 1} blocs restants)</button>}
        {s.kind === 'edgar_index' && <div className="notice limit">Seul l'index de ce dépôt est intégré en V0 ; le document n'est pas ingéré.</div>}
      </div>
    </div>
  )
}

export function DocPage({ id, anchor }: { id: string; anchor?: string }) {
  return <div className="page"><DocView id={id} anchor={anchor} /></div>
}

export function DocPicker() {
  const { prefs, docAnchor, openDoc } = useDesk()
  const [srcs, setSrcs] = useState<Source[]>([])
  useEffect(() => { get<{ sources: Source[] }>('/api/sources', { as_of: prefs.snapshot }).then(r => setSrcs(r.sources.filter(s => s.kind !== 'xbrl_api' && s.kind !== 'edgar_index'))) }, [prefs.snapshot])
  const cur = docAnchor?.source || prefs.lastDoc || '10k-2022'
  return (
    <div>
      <select className="field" value={cur} onChange={e => openDoc(e.target.value)} aria-label="Document source">
        {srcs.map(s => <option key={s.id} value={s.id}>{s.title}</option>)}
      </select>
      <div style={{ marginTop: 8 }}><DocView id={cur} anchor={docAnchor?.source === cur ? docAnchor.block : undefined} compact /></div>
    </div>
  )
}
