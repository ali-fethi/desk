import { useEffect, useRef, useState } from 'react'
import type { Fact } from '../api'
import { fmtDate, fmtNum, getFact } from '../api'
import { useDesk } from '../store'

const NATURE_LABEL: Record<string, string> = {
  original: 'Donnée originale', calculated: 'Donnée calculée', hypothesis: 'Hypothèse', interpretation: 'Interprétation', simulation: 'Simulation',
}

export function NatureTag({ n, extra }: { n: string; extra?: string }) {
  return <span className={`nat nat-${n}`}>{NATURE_LABEL[n] || n}{extra ? ` · ${extra}` : ''}</span>
}

export function Provenance({ f, onClose }: { f: Fact; onClose?: () => void }) {
  const { go, openDoc } = useDesk()
  const src = f.source
  const docLink = f.source_id && f.block_id
  return (
    <div onMouseDown={e => e.stopPropagation()}>
      <div className="spread"><NatureTag n={f.nature} />{onClose && <button className="btn ghost" onClick={onClose} aria-label="Fermer">Fermer</button>}</div>
      <div style={{ marginTop: 6 }}>{f.label}</div>
      <div className="v">{fmtNum(f.value, f.unit)}</div>
      <dl>
        <dt>Source</dt><dd>{src ? (src.url ? <a href={src.url} target="_blank" rel="noreferrer">{src.title}</a> : src.title) : (f.formula ? 'Calcul du Desk' : '—')}</dd>
        {src?.archive_url && <><dt>Version lue</dt><dd><a href={src.archive_url} target="_blank" rel="noreferrer">archive au moment de la publication</a></dd></>}
        <dt>Définition</dt><dd>{f.definition}</dd>
        <dt>Période</dt><dd className="mono">{f.period}</dd>
        <dt>Publication</dt><dd>{fmtDate(f.published_at, true)}{f.published_precision && f.published_precision !== 'minute' ? ` (${f.published_precision})` : ''}</dd>
        <dt>Nature</dt><dd>{NATURE_LABEL[f.nature]}</dd>
        <dt>Vérification</dt><dd>{f.verification_label}{f.verification_detail ? <div className="muted tiny">{f.verification_detail}</div> : null}</dd>
        {f.formula && <><dt>Formule</dt><dd className="mono">{f.formula}</dd></>}
        {f.id && <><dt>Identifiant</dt><dd className="mono">{f.id}</dd></>}
      </dl>
      {f.quote && <q>{f.quote}</q>}
      <div className="row" style={{ marginTop: 8 }}>
        {docLink && <button className="btn" onClick={() => { openDoc(f.source_id!, f.block_id); go(`/doc/${f.source_id}?b=${f.block_id}`); onClose?.() }}>Ouvrir le passage source</button>}
        {f.series_id && <button className="btn" onClick={() => { go(`/series/${f.series_id}`); onClose?.() }}>Voir la série</button>}
        {!f.id.startsWith('s:') && <button className="btn ghost" onClick={() => { go(`/fact/${f.id}`); onClose?.() }}>Fiche du chiffre</button>}
      </div>
    </div>
  )
}

/** Chiffre interactif : survol = provenance, clic = épingler. id = identifiant de fait, ou « s:SERIE:last » / « s:SERIE:AAAA-MM-JJ ». */
export function Num({ id, fact, unit, decimals, className = '' }: { id?: string; fact?: Fact; unit?: string; decimals?: number; className?: string }) {
  const { prefs } = useDesk()
  const [f, setF] = useState<Fact | null | undefined>(fact)
  const [open, setOpen] = useState<null | 'hover' | 'pin'>(null)
  const [pos, setPos] = useState({ x: 0, y: 0 })
  const ref = useRef<HTMLSpanElement>(null)
  const timer = useRef<number>()
  useEffect(() => { if (fact) { setF(fact); return } if (id) { setF(undefined); getFact(prefs.snapshot, id).then(setF) } }, [id, fact, prefs.snapshot])
  useEffect(() => {
    if (open !== 'pin') return
    const close = () => setOpen(null)
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && close()
    window.addEventListener('mousedown', close); window.addEventListener('keydown', esc)
    return () => { window.removeEventListener('mousedown', close); window.removeEventListener('keydown', esc) }
  }, [open])
  const place = () => {
    const r = ref.current!.getBoundingClientRect()
    const x = Math.min(window.innerWidth - 372, Math.max(8, r.left))
    const y = r.bottom + 6 + 380 > window.innerHeight ? Math.max(8, r.top - 386) : r.bottom + 6
    setPos({ x, y })
  }
  if (f === undefined) return <span className="n na">…</span>
  if (f === null) return <span className="n na" title="Non disponible à la date de cet instantané">n/d à cette date</span>
  const u = unit ?? f.unit
  return (
    <>
      <span ref={ref} tabIndex={0} role="button" aria-label={`${f.label} : ${fmtNum(f.value, u, decimals)} — provenance`}
        className={`n nat-${f.nature} ${open === 'pin' ? 'pinned' : ''} ${className}`}
        onMouseEnter={() => { timer.current = window.setTimeout(() => { place(); setOpen(o => o || 'hover') }, 220) }}
        onMouseLeave={() => { clearTimeout(timer.current); setOpen(o => (o === 'hover' ? null : o)) }}
        onMouseDown={e => e.stopPropagation()}
        onClick={() => { place(); setOpen(o => (o === 'pin' ? null : 'pin')) }}
        onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); place(); setOpen(o => (o === 'pin' ? null : 'pin')) } }}>
        {fmtNum(f.value, u, decimals)}
      </span>
      {open && <div className="prov" style={{ left: pos.x, top: pos.y }} onMouseDown={e => e.stopPropagation()}><Provenance f={f} onClose={open === 'pin' ? () => setOpen(null) : undefined} /></div>}
    </>
  )
}
