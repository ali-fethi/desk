// Mécanisme d'un événement (ou représentation de son enquête : /#/embed/mech/:id/inv), seul, pour être intégré dans la page d'événement du design d'origine (cadre /#/embed/mech/:id).
// Les mécanismes du Desk n'ont pas d'équivalent dans le design : ils prennent ses jetons (design.css) et leur hauteur est
// transmise à la page parente pour qu'aucune barre de défilement n'apparaisse.
import { useEffect, useRef, useState } from 'react'
import { get } from '../api'
import { MechanismView, type Fig, type Mechanism } from '../live/mechanisms'
import '../live/live.css'
import './design.css'

export function MechEmbed({ id, variant = '' }: { id: string; variant?: string }) {
  const [e, setE] = useState<{ mechanism: Mechanism | null; figures: Fig[] } | null>(null)
  const ref = useRef<HTMLDivElement>(null)
  // inv : la représentation choisie par l'enquête (ses chiffres sont ceux de l'enquête, chacun adossé à une preuve)
  // variant « 2 » : second visuel de l'analyse ; « thread » : chronologie d'une histoire suivie (ses épisodes et ses tournants)
  useEffect(() => {
    if (variant === 'inv') get<any>(`/api/veille/event/${id}/enquete`).then(r => setE({ mechanism: r?.result?.mechanism ?? null, figures: r?.result?.figures ?? [] }))
    else if (variant === '2') get<any>(`/api/veille/event/${id}`).then(r => setE({ mechanism: r?.card?.mechanism2 ?? null, figures: r?.figures ?? [] }))
    else if (variant === 'thread') get<any>(`/api/veille/thread/${id}`).then(t => setE({ figures: [], mechanism: t?.entries?.length > 1 ? {
      type: 'timeline', why: '', params: { events: t.entries.map((x: any) => ({ date: x.at.slice(0, 10), label: (x.tournant ? '◆ ' : '') + (x.event_title || '').slice(0, 90) })) } } as Mechanism : null }))
    else get<any>(`/api/veille/event/${id}`).then(setE)
  }, [id, variant])
  useEffect(() => {
    if (!ref.current) return
    const post = () => parent.postMessage({ type: 'desk-mech-height', id: variant ? `${id}:${variant}` : id, h: Math.ceil(ref.current!.getBoundingClientRect().height) + 8 }, location.origin)
    const ro = new ResizeObserver(post); ro.observe(ref.current); post()
    return () => ro.disconnect()
  }, [e])
  useEffect(() => { document.documentElement.style.background = 'transparent'; document.body.style.background = 'transparent' }, [])
  return <div ref={ref} className="dz-embed">{e?.mechanism ? <MechanismView m={e.mechanism} figs={e.figures} onState={() => {}} /> : null}</div>
}
