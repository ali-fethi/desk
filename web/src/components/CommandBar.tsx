import { Command } from 'cmdk'
import { useEffect, useState } from 'react'
import { get } from '../api'
import { LAYOUTS, useDesk } from '../store'

interface Res { kind: string; subkind?: string; id: string; title: string; href: string }
interface Passage { source_id: string; source_title: string; block_id: string; section: string; text: string }

/** Barre de commande (⌘K / Ctrl+K) : entités, concepts, documents, séries, faits, passages — et question directe au professeur. */
export function CommandBar({ open, setOpen }: { open: boolean; setOpen: (b: boolean) => void }) {
  const { prefs, go, meta, setPrefs, askProfessor, openDoc } = useDesk()
  const [q, setQ] = useState('')
  const [res, setRes] = useState<Res[]>([])
  const [pas, setPas] = useState<Passage[]>([])
  useEffect(() => {
    if (!open) return
    const t = setTimeout(() => get<{ results: Res[]; passages?: Passage[] }>('/api/search', { as_of: prefs.snapshot, q }).then(r => { setRes(r.results); setPas(r.passages || []) }), 90)
    return () => clearTimeout(t)
  }, [q, open, prefs.snapshot])
  useEffect(() => { if (open) setQ('') }, [open])
  if (!open) return null
  const run = (fn: () => void) => { fn(); setOpen(false) }
  const groups: Record<string, Res[]> = {}
  for (const r of res) (groups[r.kind] ||= []).push(r)
  return (
    <div className="cmdk-overlay" onMouseDown={() => setOpen(false)}>
      <div onMouseDown={e => e.stopPropagation()}>
        <Command label="Barre de commande" shouldFilter={false} onKeyDown={e => e.key === 'Escape' && setOpen(false)}>
          <Command.Input autoFocus value={q} onValueChange={setQ} placeholder="Entité, concept, document, série, chiffre… ou une question" />
          <Command.List>
            <Command.Empty>Rien de visible à cette date pour « {q} ».</Command.Empty>
            {q.trim().length > 2 && (
              <Command.Group heading="Professeur">
                <Command.Item value="ask" onSelect={() => run(() => askProfessor(q.trim()))}>
                  <span>Demander au professeur : « {q.trim()} »</span><span className="kbd">↵</span>
                </Command.Item>
              </Command.Group>
            )}
            {Object.entries(groups).map(([k, items]) => (
              <Command.Group key={k} heading={k[0].toUpperCase() + k.slice(1) + (k.endsWith('s') ? '' : 's')}>
                {items.map(r => (
                  <Command.Item key={r.kind + r.id} value={r.kind + r.id} onSelect={() => run(() => go(r.href.slice(1)))}>
                    <span>{r.title}</span><span className="muted tiny">{r.subkind || r.id}</span>
                  </Command.Item>
                ))}
              </Command.Group>
            ))}
            {pas.length > 0 && (
              <Command.Group heading="Passages de documents">
                {pas.map(p => (
                  <Command.Item key={p.source_id + p.block_id} value={'p' + p.source_id + p.block_id}
                    onSelect={() => run(() => { openDoc(p.source_id, p.block_id); go(`/doc/${p.source_id}?b=${p.block_id}`) })}>
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: 480 }}>{p.text}</span>
                    <span className="muted tiny">{p.source_title.slice(0, 28)}</span>
                  </Command.Item>
                ))}
              </Command.Group>
            )}
            {(() => {
              const goto = [['/feed', 'Fil historique'], ['/e/svb-case', 'Page du dossier'], ['/workspace', 'Workspace et modèle'], ['/dossiers', 'Recherches gardées'], ['/memory', 'Mémoire'], ['/limits', 'Limites du prototype']]
                .filter(([, t]) => !q || t.toLowerCase().includes(q.toLowerCase()))
              return goto.length ? <Command.Group heading="Aller à">{goto.map(([h, t]) => <Command.Item key={h} value={'go' + h} onSelect={() => run(() => go(h))}>{t}</Command.Item>)}</Command.Group> : null
            })()}
            {(() => {
              const snaps = (meta?.snapshots || []).filter(s => !q || ('instantané ' + s.label).toLowerCase().includes(q.toLowerCase()))
              const lays = LAYOUTS.map((l, i) => ({ l, i })).filter(({ l }) => !q || ('disposition ' + l.label + l.hint).toLowerCase().includes(q.toLowerCase()))
              return snaps.length || lays.length ? (
                <Command.Group heading="Instantané et disposition">
                  {snaps.map(s => <Command.Item key={s.id} value={'snap' + s.id} onSelect={() => run(() => setPrefs({ snapshot: s.id }))}>Instantané {s.label}</Command.Item>)}
                  {lays.map(({ l, i }) => <Command.Item key={l.id} value={'lay' + l.id} onSelect={() => run(() => setPrefs({ layout: l.id }))}><span>Disposition : {l.hint}</span><span className="kbd">Alt {i + 1}</span></Command.Item>)}
                </Command.Group>) : null
            })()}
          </Command.List>
        </Command>
      </div>
    </div>
  )
}
