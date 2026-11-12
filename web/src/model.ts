// Construction et calcul du modèle. Moteur : HyperFormula (vrai moteur de tableur, formules Excel).
import { HyperFormula } from 'hyperformula'
import type { Fact } from './api'
import { get, getFact } from './api'
import type { ModelCell } from './store'

export interface Template { version: number; sheet: string; rows: any[]; outputs: number[] }
export const HF_LICENSE = 'gpl-v3'
export const NROWS = 40

let tplCache: Promise<Template> | null = null
export const getTemplate = () => (tplCache ||= get<Template>('/api/model/template'))

/** Résout les cellules du modèle pour un instantané : faits et séries tels que connus à la date, puis applique les hypothèses de l'utilisateur. */
export async function buildCells(asOf: string, overrides: Record<string, any>): Promise<ModelCell[]> {
  const tpl = await getTemplate()
  const out: ModelCell[] = []
  for (const r of tpl.rows) {
    const addr = `B${r.row}`
    const c: ModelCell = { addr, row: r.row, label: r.label, style: r.style, kind: r.kind, unit: r.unit, note: r.note, sim_kind: r.sim_kind }
    if (r.style) { out.push(c); continue }
    if (r.kind === 'fact' || r.kind === 'series') {
      const id = r.kind === 'fact' ? r.fact : `s:${r.series}:last`
      const f: Fact | null = await getFact(asOf, id)
      if (r.kind === 'fact') c.fact = r.fact; else c.series = r.series
      c.nature = 'original'
      if (f) {
        c.value = f.value
        c.source = { ...f.source, id: f.id, label: f.label, period: f.period, published_at: f.published_at, verification_label: f.verification_label,
          verification_detail: f.verification_detail, definition: f.definition, quote: f.quote, block_id: f.block_id, source_id: f.source_id, url: f.source?.url,
          archive_url: f.source?.archive_url, title: f.source?.title }
        c.original_value = f.value
      } else {
        c.value = null; c.unavailable = true; c.unavailable_reason = "pas encore publié à la date de l'instantané"
      }
    } else if (r.kind === 'hyp') {
      c.nature = 'hypothesis'
      if (r.formula) c.formula = r.formula; else c.value = r.value
    } else if (r.kind === 'formula') {
      c.nature = r.nature; c.formula = r.formula
    }
    const ov = overrides[addr]
    if (ov) {
      c.overridden = true
      c.nature = 'hypothesis'
      if (ov.formula) { c.formula = ov.formula; c.value = undefined } else { c.formula = undefined; c.value = ov.value }
      c.note = `Modifiée par l'utilisateur le ${new Date(ov.at).toLocaleString('fr-FR')}` + (c.source ? ` — valeur sourcée d'origine : ${c.original_value}` : '')
    }
    out.push(c)
  }
  return out
}

/** Données pour la grille et le moteur : colonnes A (libellé), B (valeur ou formule), C (unité). */
export function toSheet(cells: ModelCell[]): (string | number | null)[][] {
  const rows: (string | number | null)[][] = Array.from({ length: NROWS }, () => [null, null, null, null])
  for (const c of cells) {
    const i = c.row - 1
    rows[i][0] = c.label
    if (c.style) continue
    rows[i][1] = c.formula ? c.formula : (c.value ?? null)
    rows[i][2] = c.unit ?? ''
    rows[i][3] = natureText(c)
  }
  return rows
}

export function natureText(c: ModelCell) {
  if (c.unavailable && !c.overridden) return 'n/d à cette date'
  const n = { original: 'Donnée originale', calculated: 'Calculée', hypothesis: 'Hypothèse', simulation: 'Simulation', interpretation: 'Interprétation' }[c.nature || ''] || ''
  return n + (c.overridden && c.source ? ' (remplace la source)' : '') + (c.nature === 'simulation' && c.sim_kind ? ` · ${c.sim_kind}` : '')
}

/** Calcul sans grille (professeur, dossiers, aperçu de suggestion) : même moteur, mêmes formules. */
export function compute(cells: ModelCell[], patch?: { addr: string; value?: number | null; formula?: string | null }): Record<string, number | string | null> {
  const data = toSheet(cells).map(r => [r[0], r[1]])
  if (patch) {
    const i = parseInt(patch.addr.slice(1)) - 1
    data[i][1] = patch.formula ? patch.formula : (patch.value ?? null)
  }
  const hf = HyperFormula.buildFromArray(data as any, { licenseKey: HF_LICENSE })
  const out: Record<string, number | string | null> = {}
  for (const c of cells) {
    if (c.style) continue
    const v = hf.getCellValue({ sheet: 0, row: c.row - 1, col: 1 })
    out[c.addr] = typeof v === 'number' ? v : v == null ? null : String((v as any).value ?? v)
  }
  hf.destroy()
  return out
}

export function withComputed(cells: ModelCell[]): ModelCell[] {
  const v = compute(cells)
  return cells.map(c => (c.style ? c : { ...c, computed: v[c.addr] }))
}

/** Représentation transmise au professeur (inspect_model) et à l'export. */
export function modelForServer(cells: ModelCell[]) {
  return {
    sheet: 'Modèle', engine: 'HyperFormula (formules Excel)',
    cells: cells.filter(c => !c.style).map(c => ({
      addr: c.addr, row: c.row, label: c.label, kind: c.kind, fact: c.fact, series: c.series, formula: c.formula ?? null,
      value: typeof c.computed === 'number' ? Math.round(c.computed * 1e6) / 1e6 : c.computed ?? c.value ?? null, unit: c.unit, nature: c.nature,
      sim_kind: c.sim_kind, overridden: !!c.overridden, original_value: c.original_value ?? null, unavailable: !!c.unavailable,
      source: c.source ? { id: c.source.id, title: c.source.title, period: c.source.period, published_at: c.source.published_at } : null,
    })),
  }
}
