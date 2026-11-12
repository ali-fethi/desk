// Outils partagés de l'atelier éditorial : données point-in-time, graphiques thémés, faits calculés côté client.
import * as echarts from 'echarts'
import { useEffect, useRef, useState } from 'react'
import type { Fact, Series } from '../api'
import { get } from '../api'
import { useDesk } from '../store'

export { fr, N, useFacts } from '../proto/kit'

/** Séries telles que connues à la date des données (vintage de l'instantané). */
export function useSeries(ids: string[], asOf?: string) {
  const { prefs } = useDesk()
  const snap = asOf || prefs.snapshot
  const [d, setD] = useState<Record<string, Series | null>>({})
  useEffect(() => {
    let live = true
    Promise.all(ids.map(id => get<Series>(`/api/series/${id}`, { as_of: snap }).then(s => [id, s] as const).catch(() => [id, null] as const)))
      .then(r => live && setD(Object.fromEntries(r)))
    return () => { live = false }
  }, [ids.join(','), snap])
  return d
}

/** Variation sur un an d'un indice mensuel (donnée calculée) ; mois manquants laissés vides. */
export function yoy(obs: { date: string; value: number }[]) {
  const m = new Map(obs.map(o => [o.date, o.value]))
  return obs.map(o => {
    const d = new Date(o.date + 'T00:00:00Z'); d.setUTCFullYear(d.getUTCFullYear() - 1)
    const prev = m.get(d.toISOString().slice(0, 10))
    return { date: o.date, value: prev ? (o.value / prev - 1) * 100 : null as number | null }
  })
}

/** Fait calculé côté client, avec sa formule et ses entrées : même fiche de provenance que les faits sourcés. */
export function calcFact(id: string, label: string, value: number, unit: string, formula: string, inputs: string[], period = ''): Fact {
  return { id, label, value: Math.round(value * 1e6) / 1e6, unit, nature: 'calculated', period, published_at: '', definition: `Calcul du Desk : ${formula}`,
    verification: 'calc', verification_label: 'Calculé dans le navigateur à partir de données sourcées', verification_detail: `Entrées : ${inputs.join(' ; ')}`,
    formula, inputs: [], source: null } as Fact
}

export const css = (el: Element, v: string) => getComputedStyle(el).getPropertyValue(v).trim()

/** Graphique ECharts aux couleurs du journal ; `build` reçoit une fonction de lecture des jetons CSS. */
export function useEChart(build: (c: (v: string) => string) => any, deps: unknown[], onClick?: (p: any) => void) {
  const ref = useRef<HTMLDivElement>(null)
  const inst = useRef<echarts.ECharts | null>(null)
  const { prefs } = useDesk()
  useEffect(() => {
    if (!ref.current) return
    const chart = echarts.init(ref.current, undefined, { renderer: 'svg' })
    inst.current = chart
    const ro = new ResizeObserver(() => chart.resize()); ro.observe(ref.current)
    if (onClick) chart.on('click', onClick)
    return () => { ro.disconnect(); chart.dispose(); inst.current = null }
  }, [prefs.theme])
  useEffect(() => {
    if (!inst.current || !ref.current) return
    const c = (v: string) => css(ref.current!, v)
    const opt = build(c)
    if (opt) inst.current.setOption({ animationDuration: 220, animationDurationUpdate: 180, textStyle: { fontFamily: 'IBM Plex Sans Condensed', color: c('--ink-2') }, ...opt }, true)
  }, [...deps, prefs.theme])
  return ref
}

export const axisStyle = (c: (v: string) => string) => ({
  axisLine: { lineStyle: { color: c('--ink') } }, axisTick: { show: false },
  axisLabel: { color: c('--muted'), fontSize: 11.5, fontFamily: 'IBM Plex Sans Condensed' }, splitLine: { lineStyle: { color: c('--rule-2') } },
})

export function Fresh({ snaps }: { snaps: string[] }) {
  const { snap, meta, setPrefs } = useDesk()
  const [open, setOpen] = useState(false)
  if (!snap || !meta) return null
  const list = meta.snapshots.filter(s => snaps.includes(s.id))
  const d = (x: string) => new Date(x + 'T12:00:00').toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })
  return (
    <span className="note-fresh">
      Données connues au {d(snap.date)} : rien de postérieur n'est visible.{' '}
      <button onClick={() => setOpen(o => !o)}>Revoir à une autre date</button>
      {open && <span style={{ display: 'inline-flex', gap: 6, marginLeft: 8 }}>{list.map(s => (
        <button key={s.id} className={`d3-link`} style={{ fontWeight: s.id === snap.id ? 600 : 400, color: s.id === snap.id ? 'var(--ink)' : undefined }} onClick={() => { setPrefs({ snapshot: s.id }); setOpen(false) }} title={s.description}>{d(s.date)}</button>
      ))}</span>}
    </span>
  )
}
