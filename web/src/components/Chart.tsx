import * as echarts from 'echarts'
import { useEffect, useRef, useState } from 'react'
import type { Event, Series } from '../api'
import { fmtDate, get } from '../api'
import { useDesk } from '../store'

const css = (v: string) => getComputedStyle(document.documentElement).getPropertyValue(v).trim()

/** Graphique de séries coupé à la date de l'instantané (données du vintage), avec les événements visibles marqués sur l'axe. */
export function SeriesChart({ ids, height = 260, start, events = true }: { ids: string[]; height?: number; start?: string; events?: boolean }) {
  const { prefs, snap, go } = useDesk()
  const el = useRef<HTMLDivElement>(null)
  const [data, setData] = useState<Series[]>([])
  const [evs, setEvs] = useState<Event[]>([])
  useEffect(() => {
    Promise.all(ids.map(id => get<Series>(`/api/series/${id}`, { as_of: prefs.snapshot }))).then(setData)
    if (events) get<{ events: Event[] }>('/api/feed', { as_of: prefs.snapshot }).then(r => setEvs(r.events.filter(e => e.importance >= 2)))
  }, [ids.join(','), prefs.snapshot, events])
  useEffect(() => {
    if (!el.current || !data.length || !snap) return
    const chart = echarts.init(el.current, undefined, { renderer: 'svg' })
    const ink = css('--ink'), muted = css('--muted'), rule = css('--rule-2')
    const palette = [css('--n-original'), css('--n-calculated'), css('--n-hypothesis'), css('--n-interpretation')]
    const present = data.filter(s => !s.absent)
    const units = [...new Set(present.map(s => s.meta.unit))]
    const from = start || present.map(s => s.obs[0]?.date).filter(Boolean).sort()[0]
    chart.setOption({
      animation: false,
      textStyle: { fontFamily: 'IBM Plex Sans', color: ink },
      grid: { left: 54, right: units.length > 1 ? 58 : 18, top: 28, bottom: 52 },
      legend: { top: 0, left: 0, textStyle: { color: muted, fontSize: 11 }, itemWidth: 14, itemHeight: 2 },
      tooltip: { trigger: 'axis', valueFormatter: (v: number) => (v == null ? '—' : v.toLocaleString('fr-FR', { maximumFractionDigits: 2 })),
        textStyle: { fontFamily: 'IBM Plex Mono', fontSize: 11 } },
      xAxis: { type: 'time', min: from, max: snap.date, axisLine: { lineStyle: { color: muted } }, axisLabel: { color: muted, fontSize: 10, hideOverlap: true }, splitLine: { show: false } },
      yAxis: units.map((u, i) => ({ type: 'value', name: u, position: i ? 'right' : 'left', scale: true, nameTextStyle: { color: muted, fontSize: 10 },
        axisLabel: { color: muted, fontSize: 10, fontFamily: 'IBM Plex Mono' }, splitLine: { show: i === 0, lineStyle: { color: rule } } })),
      dataZoom: [{ type: 'inside' }, { type: 'slider', height: 16, bottom: 6, borderColor: rule, textStyle: { color: muted, fontSize: 10 } }],
      series: present.map((s, i) => ({
        name: `${s.meta.label} (${s.meta.id})`, type: 'line', showSymbol: false, step: s.meta.id.startsWith('DFEDTAR') ? 'end' : undefined,
        yAxisIndex: units.indexOf(s.meta.unit), lineStyle: { width: 1.6, color: palette[i % 4] }, itemStyle: { color: palette[i % 4] },
        data: s.obs.filter(o => !from || o.date >= from).map(o => [o.date, o.value]),
        markLine: i === 0 && evs.length ? {
          symbol: 'none', silent: false, label: { show: false }, lineStyle: { color: muted, type: 'dashed', width: 1 },
          emphasis: { label: { show: true, formatter: (p: any) => p.data.name, color: ink, fontSize: 11, backgroundColor: css('--surface-2'), padding: 4 } },
          data: evs.filter(e => !from || e.date >= from).map(e => ({ xAxis: e.date, name: `${fmtDate(e.date)} — ${e.title}`, evId: e.id })),
        } : undefined,
      })),
    })
    chart.on('click', (p: any) => { if (p.componentType === 'markLine' && p.data?.evId) go(`/feed?ev=${p.data.evId}`) })
    const ro = new ResizeObserver(() => chart.resize())
    ro.observe(el.current)
    return () => { ro.disconnect(); chart.dispose() }
  }, [data, evs, snap, start, prefs.theme])
  return (
    <div>
      <div ref={el} style={{ height }} role="img" aria-label={`Graphique : ${data.map(s => s.meta.label).join(', ')}`} />
      <div className="tiny muted">
        Données du vintage ALFRED du {snap && fmtDate(snap.date)} (instantané {snap?.id}) : l'axe s'arrête à la coupure, rien de postérieur n'est tracé. Tirets : événements du fil visibles à cette date (cliquables).
      </div>
    </div>
  )
}
