import { useEffect, useState } from 'react'
import { CommandBar } from './components/CommandBar'
import { ModeToggle, Professor } from './components/Professor'
import { TimeBand } from './components/TimeBand'
import { DocPage, DocPicker } from './pages/Doc'
import { Dossier, DossierList, SaveDossier } from './pages/Dossiers'
import { Entity, FactPage, SeriesPage } from './pages/Entity'
import { Enigma, Feed } from './pages/Feed'
import { Limits, Memory } from './pages/Memory'
import { useModel, Workspace } from './pages/Workspace'
import AppA from './proto/AppA'
import AppB from './proto/AppB'
import App3 from './desk3/App3'
import { LAYOUTS, useDesk } from './store'

function parse(route: string) {
  const [path, qs] = route.split('?')
  const params = new URLSearchParams(qs || '')
  const seg = path.split('/').filter(Boolean)
  return { seg, params }
}

export default function App() {
  const { route, prefs, setPrefs, meta, toastMsg } = useDesk()
  const [cmd, setCmd] = useState(false)
  const [saving, setSaving] = useState(false)
  const [drawerOpen, setDrawerOpen] = useState(true)
  useModel() // le modèle est tenu à jour pour le professeur, quelle que soit la page
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const mod = e.metaKey || e.ctrlKey
      if (mod && e.key.toLowerCase() === 'k') { e.preventDefault(); setCmd(c => !c) }
      else if (mod && e.key.toLowerCase() === 's') { e.preventDefault(); setSaving(true) }
      else if (mod && e.key.toLowerCase() === 'j') { e.preventDefault(); setDrawerOpen(o => !o) }
      else if (e.altKey && !e.shiftKey && /^Digit[1-4]$/.test(e.code)) { e.preventDefault(); setPrefs({ layout: LAYOUTS[+e.code.slice(5) - 1].id }) }
      else if (e.altKey && e.shiftKey && /^Digit[1-3]$/.test(e.code) && meta) { e.preventDefault(); setPrefs({ snapshot: meta.snapshots[+e.code.slice(5) - 1].id }) }
      else if (e.altKey && e.code === 'KeyM') { e.preventDefault(); setPrefs({ mode: prefs.mode === 'copilot' ? 'learning' : 'copilot' }) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [meta, prefs.mode, setPrefs])

  const { seg, params } = parse(route)
  if (seg[0] === 'a') return <AppA seg={seg} params={params} />
  if (seg[0] === 'b') return <AppB seg={seg} params={params} />
  // écrans servis par le design d'origine (design/build_home.py) : accueil, événement, mes recherches
  if (!seg.length && !params.get('ancien')) { location.replace('/dc/'); return null }
  // la page d'un événement est désormais composée par le rédacteur en chef (EventPage), plus redirigée vers /dc/
  if (seg[0] === 'r') { location.replace('/dc/#/r'); return null }
  if (!seg.length || seg[0] === 's' || seg[0] === 'w' || seg[0] === 'f' || seg[0] === 'd' || seg[0] === 'lab' || seg[0] === 'e' || seg[0] === 'r' || seg[0] === 'veille' || seg[0] === 'une' || seg[0] === 'embed' || seg[0] === 'atelier' || seg[0] === 'h') return <App3 seg={seg} params={params} />
  const triptych = prefs.layout === 'triptych'
  let page: React.ReactNode
  switch (seg[0]) {
    case 'e': page = <Entity id={seg[1]} />; break
    case 'enigme': page = <Enigma id={seg[1]} />; break
    case 'doc': page = <DocPage id={seg[1]} anchor={params.get('b') || undefined} />; break
    case 'fact': page = <FactPage id={decodeURIComponent(seg[1])} />; break
    case 'series': page = <SeriesPage id={seg[1]} />; break
    case 'workspace': page = <Workspace withDoc={!triptych} />; break
    case 'dossiers': page = <DossierList />; break
    case 'dossier': page = <Dossier id={seg[1]} />; break
    case 'memory': page = <Memory />; break
    case 'limits': page = <Limits />; break
    default: page = <Feed focus={params.get('ev') || undefined} />
  }
  const on = (p: string) => (route.startsWith(p) ? 'on' : '')
  return (
    <div className="app">
      <header className="top">
        <div className="brand"><b>Desk</b><span>usage personnel · prototype V0</span></div>
        <TimeBand />
        <div className="top-actions">
          <button className="btn" onClick={() => setCmd(true)} title="Barre de commande">Rechercher <span className="kbd">⌘K</span></button>
          <ModeToggle />
          <div className="seg" role="group" aria-label="Disposition du workspace">
            {LAYOUTS.map((l, i) => <button key={l.id} className={prefs.layout === l.id ? 'on' : ''} onClick={() => setPrefs({ layout: l.id })} title={`${l.hint} (Alt+${i + 1})`}>{l.label}</button>)}
          </div>
          <button className="btn" onClick={() => setSaving(true)} title="Garder cette recherche (Ctrl+S)">Garder la recherche</button>
          <select className="field" style={{ width: 'auto', padding: '2px 4px' }} value={prefs.theme} onChange={e => setPrefs({ theme: e.target.value as any })} aria-label="Thème">
            <option value="auto">Système</option><option value="light">Clair</option><option value="dark">Sombre</option>
          </select>
        </div>
      </header>
      <div className="body">
        <nav className="rail" aria-label="Navigation">
          <a className={on('/feed') || (route === '' ? 'on' : '')} href="#/feed">Fil</a>
          <a className={on('/workspace')} href="#/workspace">Workspace</a>
          <a className={on('/dossier')} href="#/dossiers">Recherches gardées</a>
          <a className={on('/memory')} href="#/memory">Mémoire</a>
          <h4>Dossier SVB</h4>
          <a className={on('/e/svb-case')} href="#/e/svb-case">Le dossier</a>
          <a className={on('/e/svb')} href="#/e/svb">SVB Financial Group</a>
          <a className={on('/e/fed')} href="#/e/fed">Fed</a>
          <a className={on('/e/fdic')} href="#/e/fdic">FDIC</a>
          <a className={on('/e/ust2y')} href="#/e/ust2y">UST 2 ans</a>
          {prefs.snapshot === 'B' && <a className={on('/e/btfp')} href="#/e/btfp">BTFP</a>}
          <h4>Concepts</h4>
          <a className={on('/e/duration')} href="#/e/duration">Duration</a>
          <a className={on('/e/convexity')} href="#/e/convexity">Convexité</a>
          <a className={on('/e/htm-afs')} href="#/e/htm-afs">HTM contre AFS</a>
          <a className={on('/e/deposit-beta')} href="#/e/deposit-beta">Deposit beta</a>
          <a className={on('/e/bank-run')} href="#/e/bank-run">Run bancaire</a>
          <h4>Prototype</h4>
          <a className={on('/limits')} href="#/limits">Limites</a>
          <div className="tiny muted" style={{ padding: '10px 14px', lineHeight: 1.7 }}>
            <span className="kbd">⌘K</span> commande<br /><span className="kbd">Alt 1–4</span> disposition<br /><span className="kbd">Alt ⇧ 1–3</span> instantané<br />
            <span className="kbd">Alt M</span> mode<br /><span className="kbd">⌘S</span> garder<br /><span className="kbd">⌘J</span> tiroir
          </div>
        </nav>
        <div className={`stage ${prefs.layout}`}>
          {triptych && <aside className="pane" style={{ borderLeft: 0, borderRight: '1px solid var(--rule)', overflow: 'auto', padding: '12px 14px' }} aria-label="Document source">
            <div className="tiny muted" style={{ marginBottom: 4 }}>Document</div><DocPicker /></aside>}
          <main className="main">
            {page}
            {prefs.layout === 'inline' && <div className="inline-prof page" style={{ paddingTop: 0 }}><div style={{ height: 520 }}><Professor /></div></div>}
          </main>
          {(prefs.layout === 'side' || triptych) && <aside className="pane"><Professor /></aside>}
          {prefs.layout === 'drawer' && (
            <section className={`drawer-pane ${drawerOpen ? '' : 'closed'}`}>
              <button className="btn ghost" style={{ alignSelf: 'flex-start', margin: '4px 8px' }} onClick={() => setDrawerOpen(o => !o)}>{drawerOpen ? 'Réduire le professeur' : 'Ouvrir le professeur'} <span className="kbd">⌘J</span></button>
              {drawerOpen && <div style={{ flex: 1, minHeight: 0 }}><Professor /></div>}
            </section>
          )}
        </div>
      </div>
      <CommandBar open={cmd} setOpen={setCmd} />
      {saving && <SaveDossier onClose={() => setSaving(false)} />}
      {toastMsg && <div className="toast" role="status">{toastMsg}</div>}
    </div>
  )
}
