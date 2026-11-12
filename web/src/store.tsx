import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { Meta, Snapshot } from './api'
import { get, send } from './api'

export type Layout = 'side' | 'inline' | 'drawer' | 'triptych'
export type Mode = 'copilot' | 'learning'
export const LAYOUTS: { id: Layout; label: string; hint: string }[] = [
  { id: 'side', label: 'Latéral', hint: 'Professeur en panneau latéral' },
  { id: 'inline', label: 'Intégré', hint: 'Professeur dans la colonne centrale, au fil du travail' },
  { id: 'drawer', label: 'Tiroir', hint: 'Professeur en tiroir bas' },
  { id: 'triptych', label: 'Triptyque', hint: 'Document, page ou modèle, et explication visibles ensemble' },
]

export interface Prefs { layout: Layout; mode: Mode; theme: 'auto' | 'light' | 'dark'; snapshot: string; register: string; lastDoc?: string }
export interface ModelCell {
  addr: string; row: number; label: string; kind?: string; style?: string; fact?: string; series?: string; formula?: string; value?: number | null
  unit?: string; nature?: string; sim_kind?: string; note?: string; source?: any; overridden?: boolean; original_value?: number | null
  unavailable?: boolean; unavailable_reason?: string; computed?: number | string | null
}

interface Ctx {
  meta: Meta | null; snap: Snapshot | null; prefs: Prefs; setPrefs: (p: Partial<Prefs>) => void
  overrides: Record<string, { value?: number | null; formula?: string; at: string }>; setOverrides: (o: Record<string, any>) => void
  route: string; go: (r: string) => void; toast: (s: string) => void; toastMsg: string
  askProfessor: (q: string) => void; pendingQuestion: string | null; clearPending: () => void
  model: ModelCell[]; setModel: (m: ModelCell[]) => void
  sessionPages: { route: string; title: string; at: string }[]; recordPage: (title: string) => void
  docAnchor: { source: string; block?: string } | null; openDoc: (source: string, block?: string) => void
  selectedCell: string | null; setSelectedCell: (c: string | null) => void
  refreshMeta: () => void
}
const C = createContext<Ctx>(null as any)
export const useDesk = () => useContext(C)

const DEFAULT: Prefs = { layout: 'side', mode: 'copilot', theme: 'auto', snapshot: 'A', register: 'auto' }
const LS = 'desk.prefs'

export function DeskProvider({ children }: { children: React.ReactNode }) {
  const [meta, setMeta] = useState<Meta | null>(null)
  const [prefs, setPrefsState] = useState<Prefs>(() => {
    try { return { ...DEFAULT, ...JSON.parse(localStorage.getItem(LS) || '{}') } } catch { return DEFAULT }
  })
  const [overrides, setOverridesState] = useState<Record<string, any>>({})
  const [loaded, setLoaded] = useState(false)
  const [route, setRoute] = useState(() => location.hash.slice(1) || '/')
  const [toastMsg, setToast] = useState('')
  const [pendingQuestion, setPending] = useState<string | null>(null)
  const [model, setModel] = useState<ModelCell[]>([])
  const [sessionPages, setSessionPages] = useState<{ route: string; title: string; at: string }[]>([])
  const [docAnchor, setDocAnchor] = useState<{ source: string; block?: string } | null>(null)
  const [selectedCell, setSelectedCell] = useState<string | null>(null)

  const refreshMeta = useCallback(() => { get<Meta>('/api/meta').then(setMeta) }, [])
  useEffect(() => {
    refreshMeta()
    get<any>('/api/workspace').then(ws => {
      if (ws.prefs) setPrefsState(p => ({ ...p, ...ws.prefs }))
      setOverridesState(ws.overrides || {})
      setLoaded(true)
    }).catch(() => setLoaded(true))
    const onHash = () => setRoute(location.hash.slice(1) || '/')
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [refreshMeta])

  // persistance : préférences et cellules modifiées (serveur, fichier JSON) + localStorage
  useEffect(() => {
    try { localStorage.setItem(LS, JSON.stringify(prefs)) } catch { /* stockage indisponible */ }
    if (loaded) send('PUT', '/api/workspace', { prefs, overrides }).catch(() => {})
    document.documentElement.dataset.theme = prefs.theme === 'auto' ? '' : prefs.theme
    if (prefs.theme === 'auto') delete document.documentElement.dataset.theme
  }, [prefs, overrides, loaded])

  const setPrefs = useCallback((p: Partial<Prefs>) => setPrefsState(s => ({ ...s, ...p })), [])
  const setOverrides = useCallback((o: Record<string, any>) => setOverridesState(o), [])
  const go = useCallback((r: string) => { location.hash = r }, [])
  const toast = useCallback((s: string) => { setToast(s); setTimeout(() => setToast(''), 2600) }, [])
  const snap = meta?.snapshots.find(s => s.id === prefs.snapshot) || null
  const recordPage = useCallback((title: string) => {
    const r = location.hash.slice(1) || '/feed'
    setSessionPages(ps => (ps.length && ps[ps.length - 1].route === r ? ps : [...ps, { route: r, title, at: new Date().toISOString() }]))
    send('POST', '/api/journal', { route: r, title, snapshot: prefs.snapshot }).catch(() => {})
  }, [prefs.snapshot])

  const value = useMemo<Ctx>(() => ({
    meta, snap, prefs, setPrefs, overrides, setOverrides, route, go, toast, toastMsg,
    askProfessor: (q: string) => setPending(q), pendingQuestion, clearPending: () => setPending(null),
    model, setModel, sessionPages, recordPage,
    docAnchor, openDoc: (source, block) => { setDocAnchor({ source, block }); setPrefsState(p => ({ ...p, lastDoc: source })) },
    selectedCell, setSelectedCell, refreshMeta,
  }), [meta, snap, prefs, setPrefs, overrides, setOverrides, route, go, toast, toastMsg, pendingQuestion, model, sessionPages, recordPage, docAnchor, selectedCell, refreshMeta])
  return <C.Provider value={value}>{children}</C.Provider>
}
