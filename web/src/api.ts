// Accès à l'API locale. Toute lecture de données passe l'instantané (as_of).
export type Nature = 'original' | 'calculated' | 'hypothesis' | 'interpretation' | 'simulation'

export interface Source { id: string; title: string; issuer?: string; url?: string; archive_url?: string; published_at?: string; published_precision?: string; accession?: string; kind?: string; note?: string; vintage_url?: string }
export interface Fact {
  id: string; label: string; value: number; unit: string; nature: Nature; nature_label?: string; source_id?: string; block_id?: string; quote?: string
  period: string; published_at: string; published_precision?: string; definition: string; verification: string; verification_label: string; verification_detail?: string
  formula?: string; inputs?: string[]; entities?: string[]; source?: Source | null; series_id?: string
}
export interface Snapshot { id: string; label: string; cutoff: string; cutoff_utc: string; date: string; description: string; ord: number }
export interface Event {
  id: string; published_at: string; date: string; title: string; kind: string; importance: number; source_id: string; block_id?: string
  quote?: string; body?: string; entities: string[]; enigma: boolean; series_ref?: { series: string; from: string; to: string; v_from: number; v_to: number } | null; source?: Source | null
}
export interface Entity { id: string; type: string; name: string; aliases: string[]; explain: string; links: string[]; series: string[]; facts: string[]; fact_objs?: Fact[]; events?: Event[]; backlinks?: string[] }
export interface SeriesMeta { id: string; label: string; unit: string; definition: string; title: string; entity: string; mode: string; source_url: string; absent_in: string[] }
export interface Series { meta: SeriesMeta; vintage: { vintage_date: string; url: string; retrieved_at: string; sha256: string }; obs: { date: string; value: number; known_by: string; known_by_precision: string }[]; absent: boolean }
export interface Meta { snapshots: Snapshot[]; natures: Record<Nature, string>; verification: Record<string, string>; professor: { available: boolean; detail: string; provider: string }; series: SeriesMeta[]; limits: string[] }

async function j<T>(r: Response): Promise<T> {
  if (!r.ok) {
    let msg = `${r.status}`
    try { const b = await r.json(); msg = b.detail || b.error || msg } catch { /* corps non JSON */ }
    throw new Error(msg)
  }
  return r.json()
}
export const get = <T,>(path: string, params: Record<string, string> = {}) =>
  fetch(path + (Object.keys(params).length ? '?' + new URLSearchParams(params) : '')).then(r => j<T>(r))
export const send = <T,>(method: string, path: string, body: unknown) =>
  fetch(path, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then(r => j<T>(r))

// petit cache par instantané pour les faits (les chiffres apparaissent partout)
const factCache = new Map<string, Promise<Fact | null>>()
export function getFact(asOf: string, id: string): Promise<Fact | null> {
  const k = asOf + '|' + id
  if (!factCache.has(k)) factCache.set(k, get<Fact>(`/api/fact/${encodeURIComponent(id)}`, { as_of: asOf }).catch(() => null))
  return factCache.get(k)!
}

export const fmtDate = (s?: string | null, withTime = false) => {
  if (!s) return '—'
  if (s.length === 10) return new Date(s + 'T12:00:00').toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' })
  const d = new Date(s)
  return withTime
    ? d.toLocaleString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'America/New_York' }) + ' (NY)'
    : d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'America/New_York' })
}

export function fmtNum(v: number | null | undefined, unit = '', decimals?: number): string {
  if (v === null || v === undefined || Number.isNaN(v)) return 'n/d'
  let d = decimals
  if (d === undefined) {
    const s = String(v)
    d = unit === 'M$' || unit === '$' || unit === 'pb' ? 0 : s.includes('.') ? Math.min(s.split('.')[1].length, 2) : 0
  }
  const out = v.toLocaleString('fr-FR', { minimumFractionDigits: d, maximumFractionDigits: d })
  return unit ? `${out} ${unit}` : out
}
