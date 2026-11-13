// Mécanisme d'un événement, seul, pour être intégré dans la page d'événement du design d'origine (cadre /#/embed/mech/:id).
// Les mécanismes du Desk n'ont pas d'équivalent dans le design : ils prennent ses jetons (design.css) et leur hauteur est
// transmise à la page parente pour qu'aucune barre de défilement n'apparaisse.
import { useEffect, useRef, useState } from 'react'
import { get } from '../api'
import { MechanismView, type Fig, type Mechanism } from '../live/mechanisms'
import '../live/live.css'
import './design.css'

export function MechEmbed({ id }: { id: string }) {
  const [e, setE] = useState<{ mechanism: Mechanism | null; figures: Fig[] } | null>(null)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => { get<any>(`/api/veille/event/${id}`).then(setE) }, [id])
  useEffect(() => {
    if (!ref.current) return
    const post = () => parent.postMessage({ type: 'desk-mech-height', id, h: Math.ceil(ref.current!.getBoundingClientRect().height) + 8 }, location.origin)
    const ro = new ResizeObserver(post); ro.observe(ref.current); post()
    return () => ro.disconnect()
  }, [e])
  useEffect(() => { document.documentElement.style.background = 'transparent'; document.body.style.background = 'transparent' }, [])
  return <div ref={ref} className="dz-embed">{e?.mechanism ? <MechanismView m={e.mechanism} figs={e.figures} onState={() => {}} /> : null}</div>
}
