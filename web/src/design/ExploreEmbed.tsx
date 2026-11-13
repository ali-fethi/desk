// Explorateur intégré à la page d'événement du design d'origine (cadre /#/embed/explore/:id) ; sa hauteur est transmise à la page.
import { useCallback, useEffect, useState } from 'react'
import { get } from '../api'
import { Explorer } from './Explorer'
import './design.css'

export function ExploreEmbed({ id }: { id: string }) {
  const [e, setE] = useState<any>(null)
  useEffect(() => { get<any>(`/api/veille/event/${id}`).then(setE) }, [id])
  useEffect(() => { document.documentElement.style.background = 'transparent'; document.body.style.background = 'transparent' }, [])
  const onHeight = useCallback((h: number) => parent.postMessage({ type: 'desk-mech-height', id: `${id}:explore`, h: Math.ceil(h) + 8 }, location.origin), [id])
  if (!e) return null
  return <div className="dz-embed"><Explorer series={e.card?.donnees?.series || []} eventDate={(e.source_published_at || '').slice(0, 10)} onHeight={onHeight} compact /></div>
}
