import type { ReactNode } from 'react'

export interface SceneProps { expanded?: boolean; onState?: (s: any) => void }
export interface Chapter {
  id: string
  title: string
  story: () => ReactNode            // récit (serif), chiffres sourcés en ligne
  scene: (p: SceneProps) => ReactNode
  sceneTitle: string
  sceneSub?: string
  docs: { source: string; block?: string; label: string }[]   // passages à ouvrir en mode travail
  minSnap?: string                   // chapitre visible seulement à partir de cette date
}
export interface Subject {
  id: string
  kicker: string
  title: string
  dek: string
  snapshots: string[]
  defaultSnap: string
  chapters: Chapter[]
  teaser: string
}
