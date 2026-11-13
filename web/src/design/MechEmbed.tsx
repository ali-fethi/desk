// Mécanisme d'un événement (ou représentation de son enquête : /#/embed/mech/:id/inv), seul, pour être intégré dans la page d'événement du design d'origine (cadre /#/embed/mech/:id).
// Les mécanismes du Desk n'ont pas d'équivalent dans le design : ils prennent ses jetons (design.css) et leur hauteur est
// transmise à la page parente pour qu'aucune barre de défilement n'apparaisse.
import { useEffect, useRef, useState } from 'react'
import { get } from '../api'
import { MechanismView, type Fig, type Mechanism } from '../live/mechanisms'
import '../live/live.css'
import './design.css'

export function MechEmbed({ id, inv = false }: { id: string; inv?: boolean }) {
  const [e, setE] = useState<{ mechanism: Mechanism | null; figures: Fig[] } | null>(null)
  const ref = useRef<HTMLDivElement>(null)
  // inv : la représentation choisie par l'enquête (ses chiffres sont ceux de l'enquête, chacun adossé à une preuve)
  useEffect(() => {
    if (inv) get<any>(`/api/veille/event/${id}/enquete`).then(r => setE({ mechanism: r?.result?.mechanism ?? null, figures: r?.result?.figures ?? [] }))
    else get<any>(`/api/veille/event/${id}`).then(setE)
  }, [id, inv])
  useEffect(() => {
    if (!ref.current) return
    const post = () => parent.postMessage({ type: 'desk-mech-height', id: inv ? `${id}:inv` : id, h: Math.ceil(ref.current!.getBoundingClientRect().height) + 8 }, location.origin)
    const ro = new ResizeObserver(post); ro.observe(ref.current); post()
    return () => ro.disconnect()
  }, [e])
  useEffect(() => { document.documentElement.style.background = 'transparent'; document.body.style.background = 'transparent' }, [])
  return <div ref={ref} className="dz-embed">{e?.mechanism ? <MechanismView m={e.mechanism} figs={e.figures} onState={() => {}} /> : null}</div>
}
