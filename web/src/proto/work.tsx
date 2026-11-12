// Mode travail : document (passage surligné) + modèle lisible + professeur. Atteint depuis une analyse.
import { useEffect, useMemo, useRef, useState } from 'react'
import { fmtDate, get } from '../api'
import { buildCells, compute, modelForServer, withComputed } from '../model'
import { useDesk } from '../store'
import { Answer, Composer, fr, LiveTurn, SelectionActions, Suggestions, useProfessor } from './kit'

function readableSource(c: any) {
  const s = c.source || {}
  const when = s.period ? (/^\d{4}-\d{2}-\d{2}$/.test(s.period) ? fmtDate(s.period) : s.period) : ''
  if (s.kind === 'xbrl_api') return `Rapport annuel 2022 (10-K), données structurées SEC · ${when}`
  if (s.kind === 'fred_series') return `Treasury 2 ans, statistique H.15 de la Fed · au ${when}`
  return `${(s.title || '').replace(/^SVB Financial Group — /, '')} · ${when}`
}

interface Block { block_id: string; seq: number; kind: string; section: string; text: string }

export function DocPane({ src, anchor }: { src: string; anchor?: string }) {
  const { prefs } = useDesk()
  const [d, setD] = useState<any>(null)
  const [around, setAround] = useState(anchor)
  useEffect(() => setAround(anchor), [anchor, src])
  useEffect(() => { get<any>(`/api/doc/${src}`, { as_of: prefs.snapshot, ...(around ? { around } : { limit: '120' }) }).then(setD).catch(() => setD(false)) }, [src, around, prefs.snapshot])
  useEffect(() => { if (d && anchor) setTimeout(() => document.getElementById(`pb-${anchor}`)?.scrollIntoView({ block: 'center', behavior: 'smooth' }), 120) }, [d, anchor])
  if (d === false) return <div style={{ padding: 18 }} className="p-muted">Ce document n'était pas encore publié à cette date.</div>
  if (!d) return <div style={{ padding: 18 }} className="p-muted">Chargement…</div>
  return (
    <div>
      <div style={{ padding: '14px 18px 8px', position: 'sticky', top: 0, background: 'var(--surface)', borderBottom: '1px solid var(--line-2)', zIndex: 2 }}>
        <div className="p-tiny p-muted">{d.source.issuer}</div>
        <div style={{ fontWeight: 600 }}>{d.source.title}</div>
        <div className="p-tiny p-muted">Publié le {fmtDate(d.source.published_at)} · <a href={d.source.url} target="_blank" rel="noreferrer">original</a>{d.source.archive_url && <> · <a href={d.source.archive_url} target="_blank" rel="noreferrer">version lue (archive)</a></>}</div>
      </div>
      {d.blocks.map((b: Block) => (
        <div key={b.block_id} id={`pb-${b.block_id}`} className={`p-blk ${b.kind === 'row' ? 'row' : ''} ${b.block_id === anchor ? 'doc-hit' : ''}`}>{b.text}</div>
      ))}
    </div>
  )
}

export function ModelPane() {
  const { prefs, overrides, setOverrides, setModel, snap } = useDesk()
  const [cells, setCells] = useState<any[]>([])
  useEffect(() => { buildCells(prefs.snapshot, overrides).then(c => { setCells(c); setModel(c) }) }, [prefs.snapshot, overrides])
  const vals = useMemo(() => (cells.length ? compute(cells) : {}), [cells])
  const edit = (addr: string, raw: string) => {
    const v = parseFloat(raw.replace(/\s/g, '').replace('−', '-').replace(',', '.'))
    if (Number.isNaN(v)) return
    setOverrides({ ...overrides, [addr]: { value: v, at: new Date().toISOString() } })
  }
  const restore = (addr: string) => { const o = { ...overrides }; delete o[addr]; setOverrides(o) }
  async function exportXlsx() {
    const body = { snapshot: { id: snap?.id, label: snap?.label, cutoff: snap?.cutoff }, cells: withComputed(cells).map(c => ({ ...c, value: c.formula ? null : c.value })) }
    const r = await fetch('/api/model/export', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    const a = document.createElement('a'); a.href = URL.createObjectURL(await r.blob()); a.download = `desk_modele_SVB_${snap?.id}.xlsx`; a.click()
  }
  const dec = (u?: string) => (u === 'M$' ? 0 : u === 'pb' ? 0 : 2)
  return (
    <div style={{ padding: '14px 18px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 10 }}>
        <div><div style={{ fontWeight: 600, fontSize: 17 }}>Modèle : choc de taux sur les titres de SVB</div>
          <div className="p-tiny p-muted">Calculé par HyperFormula. Une valeur modifiée devient une hypothèse, la source reste consultable.</div></div>
        <button className="p-btn" onClick={exportXlsx}>Exporter en Excel</button>
      </div>
      <table className="p-model" style={{ marginTop: 10 }}>
        <tbody>
          {cells.filter(c => c.style !== 'title' && c.style !== 'note').map(c => c.style === 'section' ? (
            <tr key={c.addr} className="sec"><td colSpan={3}>{c.label}</td></tr>
          ) : (
            <tr key={c.addr} className={c.nature === 'hypothesis' ? 'hyp' : ''}>
              <td><span className={`p-dot p-nat-${c.unavailable && !c.overridden ? 'calculated' : c.nature}`} style={{ background: 'var(--c)' }} title={c.nature} />{c.label}
                {c.overridden && <button className="p-link p-tiny" onClick={() => restore(c.addr)}>{c.source ? 'rétablir la source' : 'rétablir'}</button>}
                {c.source && !c.overridden && <div className="p-tiny p-muted" style={{ marginLeft: 16 }}>{readableSource(c)}</div>}
                {c.unavailable && !c.overridden && <div className="p-tiny p-muted" style={{ marginLeft: 16 }}>pas encore publié à cette date</div>}</td>
              <td className="v">{c.kind === 'fact' || c.kind === 'series' || (c.kind === 'hyp' && !c.formula) || c.overridden
                ? <input key={prefs.snapshot + c.addr + (vals[c.addr] ?? '')} defaultValue={vals[c.addr] == null ? '' : fr(vals[c.addr] as number, dec(c.unit))} onBlur={e => edit(c.addr, e.target.value)} onKeyDown={e => e.key === 'Enter' && (e.target as HTMLInputElement).blur()} aria-label={c.label} />
                : typeof vals[c.addr] === 'number' ? fr(vals[c.addr] as number, dec(c.unit)) : '—'}</td>
              <td className="u">{c.unit}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="p-hyp" style={{ marginTop: 12 }}><b>Hypothèses du modèle</b> : choc parallèle instantané ; convexité de zéro-coupon équivalent (non publiée par SVB) ; durations publiées traitées comme modifiées. Simulation, pas une prévision.</div>
      <p className="p-tiny p-muted"><a href="#/workspace">Ouvrir la grille complète (tableur)</a></p>
    </div>
  )
}

export function CoachPane({ objects }: { objects: () => any }) {
  const { turns, ask, busy, err, live } = useProfessor(objects)
  const { overrides, setOverrides } = useDesk()
  const log = useRef<HTMLDivElement>(null)
  useEffect(() => { log.current?.scrollTo({ top: 1e9 }) }, [turns.length, busy])
  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      <div style={{ padding: '14px 18px 8px', fontWeight: 600 }}>Professeur</div>
      <div ref={log} style={{ flex: 1, overflow: 'auto', padding: '0 18px' }}>
        {!turns.length && <p className="p-small p-muted">Il voit le document et le modèle ouverts. Demande-lui de vérifier une hypothèse, d'expliquer une ligne ou de te challenger.</p>}
        {turns.map(t => <div key={t.id} className="p-turn"><div className="q">{t.question}</div><Answer t={t} /><Suggestions t={t} onAccept={s => setOverrides({ ...overrides, [s.cell]: { value: s.after.value ?? undefined, formula: s.after.formula ?? undefined, at: new Date().toISOString() } })} /></div>)}
        {live && <LiveTurn live={live} />}
        {err && <div className="p-warn">{err}</div>}
      </div>
      <div style={{ padding: 12 }}><Composer onSend={ask} busy={busy} placeholder="Question sur le document ou le modèle" /></div>
      <SelectionActions scope=".p-work" onAct={(passage, a) => ask(`ce passage du document : « ${passage} »`, a)} />
    </div>
  )
}

export function WorkMode({ src, anchor, back }: { src: string; anchor?: string; back: () => void }) {
  const { model, docAnchor } = useDesk()
  const s = docAnchor?.source || src
  const b = docAnchor?.source === s ? docAnchor?.block : anchor
  return (
    <div>
      <div className="p-top" style={{ position: 'static' }}>
        <button className="p-btn" onClick={back}>Revenir à l'analyse</button>
        <b>Mode travail</b><span className="p-muted p-small">document, modèle et professeur côte à côte</span>
      </div>
      <div className="p-work">
        <section aria-label="Document"><DocPane src={s} anchor={b} /></section>
        <section aria-label="Modèle"><ModelPane /></section>
        <section aria-label="Professeur" style={{ background: 'var(--surface-2)' }}><CoachPane objects={() => ({ mode_travail: true, document_ouvert: { id: s, passage: b }, modele: model.length ? modelForServer(withComputed(model)).cells.length + ' cellules' : null })} /></section>
      </div>
    </div>
  )
}
