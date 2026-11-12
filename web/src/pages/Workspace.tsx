import { HotTable } from '@handsontable/react-wrapper'
import { registerAllModules } from 'handsontable/registry'
import 'handsontable/styles/handsontable.min.css'
import 'handsontable/styles/ht-theme-main.min.css'
import { HyperFormula } from 'hyperformula'
import { useEffect, useMemo, useRef, useState } from 'react'
import { fmtDate } from '../api'
import { NatureTag } from '../components/Num'
import { buildCells, HF_LICENSE, modelForServer, natureText, toSheet, withComputed } from '../model'
import { useDesk } from '../store'
import { DocPicker } from './Doc'

registerAllModules()

export function useModel() {
  const { prefs, overrides, setModel, model } = useDesk()
  useEffect(() => { buildCells(prefs.snapshot, overrides).then(setModel) }, [prefs.snapshot, overrides])
  return model
}

export function Workspace({ withDoc = true }: { withDoc?: boolean }) {
  const { prefs, snap, overrides, setOverrides, toast, recordPage, setSelectedCell, selectedCell, openDoc, go } = useDesk()
  const cells = useModel()
  const hot = useRef<any>(null)
  const [tick, setTick] = useState(0)
  useEffect(() => { document.title = 'Workspace — Desk'; recordPage('Workspace : modèle SVB') }, [])
  const data = useMemo(() => toSheet(cells), [cells])
  const byRow = useMemo(() => Object.fromEntries(cells.map(c => [c.row - 1, c])), [cells])
  const sel = cells.find(c => c.addr === selectedCell)
  // accès d'inspection pour les tests automatisés (lecture et saisie comme un utilisateur, via l'API Handsontable)
  useEffect(() => { (window as any).__deskHot = () => hot.current?.hotInstance }, [])

  function onChange(changes: any[] | null, source: string) {
    if (!changes || source === 'loadData') return
    const next = { ...overrides }
    let n = 0
    for (const [row, col, oldV, newV] of changes) {
      if (col !== 1 || oldV === newV) continue
      const c = byRow[row]
      if (!c || c.style) continue
      const addr = `B${row + 1}`
      const isF = typeof newV === 'string' && newV.startsWith('=')
      const num = typeof newV === 'number' ? newV : parseFloat(String(newV).replace(/\s/g, '').replace(',', '.'))
      next[addr] = isF ? { formula: newV, at: new Date().toISOString() } : { value: Number.isNaN(num) ? null : num, at: new Date().toISOString() }
      n++
    }
    if (n) { setOverrides(next); toast(`${n} cellule${n > 1 ? 's' : ''} passée${n > 1 ? 's' : ''} en hypothèse`) }
  }
  function restore(addr: string) {
    const next = { ...overrides }; delete next[addr]; setOverrides(next); toast(`${addr} : valeur d'origine rétablie`)
  }
  async function exportXlsx() {
    const body = { snapshot: { id: snap?.id, label: snap?.label, cutoff: snap?.cutoff }, ...modelForServer(withComputed(cells)), cells: withComputed(cells).map(c => ({
      ...c, value: c.formula ? null : c.value, source: c.source ? { ...c.source, verification_label: c.source.verification_label } : null })) }
    const r = await fetch('/api/model/export', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    const blob = await r.blob()
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `desk_modele_SVB_${snap?.id}.xlsx`; a.click()
    toast('Modèle exporté en Excel (formules + onglet Sources)')
  }
  const nOv = Object.keys(overrides).length
  return (
    <div className={`ws ${withDoc ? '' : 'compact'}`}>
      <div className="ws-model">
        <div className="spread">
          <div><h2>Modèle : portefeuille de titres de SVB et choc de taux</h2>
            <div className="small muted">Instantané {snap?.id === 'A2' ? 'A′' : snap?.id} ({snap && fmtDate(snap.date)}). Moteur : HyperFormula. Seule la colonne Valeur est modifiable.</div></div>
          <div className="row">
            {nOv > 0 && <button className="btn" onClick={() => { if (confirm(`Rétablir les ${nOv} cellule(s) modifiée(s) ?`)) setOverrides({}) }}>Tout rétablir ({nOv})</button>}
            <button className="btn primary" onClick={exportXlsx}>Exporter en Excel</button>
          </div>
        </div>
        <div className="legend small" style={{ margin: '8px 0' }}>
          <NatureTag n="original" /><NatureTag n="calculated" /><NatureTag n="hypothesis" /><NatureTag n="simulation" />
          <span className="muted tiny">Une cellule modifiée passe en hypothèse ; les cellules sourcées non modifiées restent liées à leur source.</span>
        </div>
        <div className="ht-theme-main" style={{ width: '100%' }}>
          {cells.length > 0 && (
            <HotTable
              ref={hot}
              data={data}
              key={prefs.snapshot}
              formulas={{ engine: { hyperformula: HyperFormula, licenseKey: HF_LICENSE } as any, sheetName: 'Modele' }}
              colHeaders={['Libellé', 'Valeur', 'Unité', 'Nature']}
              rowHeaders
              colWidths={[268, 104, 40, 190]}
              wordWrap={false}
              width="100%"
              height="auto"
              licenseKey="non-commercial-and-evaluation"
              selectionMode="single"
              afterChange={onChange}
              afterSelectionEnd={(r: number) => { const c = byRow[r]; setSelectedCell(c && !c.style ? c.addr : null); setTick(t => t + 1) }}
              cells={(row: number, col: number) => {
                const c = byRow[row]
                const p: any = { readOnly: col !== 1 || !c || !!c.style }
                if (!c) return p
                if (c.style) { p.className = col === 0 ? `c-${c.style}` : ''; return p }
                if (col === 1) {
                  p.className = `c-num c-${c.unavailable && !c.overridden ? 'na' : c.nature}`
                  p.type = 'numeric'; p.numericFormat = { pattern: c.unit === 'M$' ? '0,0' : c.unit === 'pb' ? '0' : '0,0.00', culture: 'en-US' }
                } else if (col === 3) p.className = 'c-dim'
                else if (col === 2) p.className = 'c-dim'
                return p
              }}
            />
          )}
        </div>
        {sel && (
          <div className="inspector" key={tick}>
            <div className="spread"><b>{sel.addr} · {sel.label}</b><NatureTag n={sel.nature || 'original'} extra={sel.sim_kind} /></div>
            {sel.formula && <div className="mono small">{sel.formula}</div>}
            {sel.source && !sel.overridden && <div className="small">Source : {sel.source.title} · période {sel.source.period} · publié {fmtDate(sel.source.published_at)} · {sel.source.verification_label}
              {sel.source.source_id && sel.source.block_id && <> · <a href="#" onClick={e => { e.preventDefault(); openDoc(sel.source.source_id, sel.source.block_id) }}>afficher le passage à côté</a></>}
              {sel.series && <> · <a href={`#/series/${sel.series}`}>voir la série</a></>}</div>}
            {sel.unavailable && !sel.overridden && <div className="small muted">Non disponible à cette date : {sel.unavailable_reason}.</div>}
            {sel.note && <div className="small muted">{sel.note}</div>}
            {sel.overridden && <button className="btn" style={{ marginTop: 6 }} onClick={() => restore(sel.addr)}>{sel.source ? 'Rétablir la valeur sourcée' : 'Rétablir la valeur du modèle'}</button>}
          </div>
        )}
        <div className="notice limit" style={{ marginTop: 12 }}>
          Simulation : approximation de Taylor (duration, puis duration et convexité) appliquée à un choc parallèle instantané. Ce n'est pas une prévision et elle ne déduit aucune réaction de marché. La convexité n'est pas publiée par SVB : c'est une hypothèse (zéro-coupon équivalent), qui ignore la convexité négative des MBS. Réimporter un fichier Excel : hors périmètre.
        </div>
      </div>
      {withDoc && <aside className="ws-doc" aria-label="Documents sources"><div className="tiny muted" style={{ marginBottom: 4 }}>Document source, à côté du modèle</div><DocPicker /></aside>}
    </div>
  )
}
