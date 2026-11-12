import { Fragment, useEffect, useRef, useState } from 'react'
import { get, send } from '../api'
import { compute, modelForServer, withComputed } from '../model'
import { useDesk } from '../store'

interface NumCheck { text: string; start: number; end: number; value: number; verified: boolean; matched: number | null }
interface Turn {
  id: string; question: string; answer: string; snapshot: string; mode: string; register: string; at: string; numbers: NumCheck[]
  leaks: { kind: string; text: string; detail: string }[]; leak_retry?: any[]; tools: { name: string; input: any; output_preview: string; error?: string }[]
  suggestions: { id: string; cell: string; label: string; before: any; after: any; rationale: string; status: string }[]
  flags: { cell?: string; issue: string; question: string }[]; notes: any[]; cited_ids: string[]; useful?: boolean; provider?: string
}
const REGISTERS = [['auto', 'Auto'], ['direct', 'Direct'], ['approfondir', 'Approfondir'], ['cours', 'Cours'], ['débat', 'Débat']]

export function ModeToggle() {
  const { prefs, setPrefs } = useDesk()
  return (
    <div className="seg" role="group" aria-label="Mode du professeur" title="Copilote : propose des modifications. Apprentissage : signale sans corriger. (Alt+M)">
      <button className={prefs.mode === 'copilot' ? 'on' : ''} onClick={() => setPrefs({ mode: 'copilot' })}>Copilote</button>
      <button className={prefs.mode === 'learning' ? 'on' : ''} onClick={() => setPrefs({ mode: 'learning' })}>Apprentissage</button>
    </div>
  )
}

export function Professor({ compact = false }: { compact?: boolean }) {
  const { meta, prefs, setPrefs, snap, pendingQuestion, clearPending, model, route, overrides, setOverrides, go, toast, selectedCell, docAnchor } = useDesk()
  const [turns, setTurns] = useState<Turn[]>([])
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const log = useRef<HTMLDivElement>(null)
  const avail = meta?.professor
  useEffect(() => { get<{ turns: Turn[] }>('/api/professor/conversation', { as_of: prefs.snapshot }).then(r => setTurns(r.turns)) }, [prefs.snapshot])
  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight }) }, [turns.length, busy])
  useEffect(() => { if (pendingQuestion) { const p = pendingQuestion; clearPending(); ask(p) } }, [pendingQuestion])

  async function ask(question: string) {
    if (!question.trim() || busy) return
    setBusy(true); setErr('')
    const cells = model.length ? withComputed(model) : []
    const ctx = {
      snapshot: prefs.snapshot, mode: prefs.mode, register: prefs.register,
      page: { route, title: document.title }, search: question, selected_cell: selectedCell,
      model: cells.length ? modelForServer(cells) : null, open_docs: docAnchor ? [docAnchor.source] : [],
    }
    try {
      const r = await send<{ turn: Turn }>('POST', '/api/professor/ask', { question, context: ctx })
      setTurns(t => [...t, r.turn]); setQ('')
    } catch (e: any) { setErr(e.message) } finally { setBusy(false) }
  }
  async function decide(t: Turn, s: Turn['suggestions'][0], status: 'acceptée' | 'refusée') {
    await send('POST', '/api/professor/suggestion', { snapshot: prefs.snapshot, id: s.id, status })
    if (status === 'acceptée') {
      setOverrides({ ...overrides, [s.cell]: { value: s.after.value ?? undefined, formula: s.after.formula ?? undefined, at: new Date().toISOString(), by: 'suggestion du professeur' } })
      toast(`Suggestion acceptée : ${s.cell} passe en hypothèse`)
    } else toast('Suggestion refusée')
    setTurns(ts => ts.map(x => (x.id === t.id ? { ...x, suggestions: x.suggestions.map(y => (y.id === s.id ? { ...y, status } : y)) } : x)))
  }
  async function useful(t: Turn) {
    await send('POST', '/api/professor/useful', { snapshot: prefs.snapshot, turn_id: t.id, useful: !t.useful })
    setTurns(ts => ts.map(x => (x.id === t.id ? { ...x, useful: !t.useful } : x)))
  }
  return (
    <div className="prof" aria-label="Professeur">
      <div className="prof-head">
        <div className="spread">
          <h3>Professeur</h3>
          <span className="tiny muted">{avail?.available ? avail.detail : 'indisponible'} · instantané {snap?.id === 'A2' ? 'A′' : snap?.id}</span>
        </div>
        {!compact && <div className="row">
          <ModeToggle />
          <select className="field" style={{ width: 'auto', padding: '2px 6px' }} value={prefs.register} onChange={e => setPrefs({ register: e.target.value })} aria-label="Registre">
            {REGISTERS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
          {turns.length > 0 && <button className="btn ghost" onClick={async () => { if (confirm('Effacer ce fil d\'échanges pour cet instantané ? Les dossiers déjà gardés ne changent pas.')) { await send('POST', '/api/professor/reset', { snapshot: prefs.snapshot }); setTurns([]) } }}>Nouveau fil</button>}
        </div>}
        <div className={`tiny mode-${prefs.mode}`}>{prefs.mode === 'copilot' ? 'Copilote : propose des modifications du modèle, que tu acceptes ou refuses.' : 'Apprentissage : signale un problème sans le corriger et pose la question qui le fait trouver.'}</div>
      </div>
      <div className="prof-log" ref={log}>
        {avail && !avail.available && <div className="notice warn">{avail.detail} Ajoute la clé dans <span className="mono">.env</span> puis relance <span className="mono">make run</span>.</div>}
        {!turns.length && avail?.available && <div className="muted small">Pose une question sur le cas. Il ne connaît que ce qui était public au {snap?.date}. Chaque chiffre de sa réponse est contrôlé contre les résultats de ses outils.</div>}
        {turns.map(t => (
          <div className="turn" key={t.id}>
            <div className="q">{t.question}</div>
            {t.leaks?.length > 0 && <div className="notice warn">Contrôle temporel : la réponse mentionne {t.leaks.map(l => `« ${l.text} »`).join(', ')}, postérieur à la coupure. À ignorer.</div>}
            <div className="a"><Answer t={t} /></div>
            <NumberSummary t={t} />
            {t.suggestions.map(s => <Suggestion key={s.id} s={s} onDecide={st => decide(t, s, st)} />)}
            {t.flags.map((f, i) => (
              <div className="flag" key={i}>
                <div className="small"><b>Problème signalé{f.cell ? ` en ${f.cell}` : ''}</b> (sans correction) : {f.issue}</div>
                <div className="small" style={{ marginTop: 4 }}>Question : {f.question}</div>
                {f.cell && <button className="btn ghost" style={{ marginTop: 4 }} onClick={() => go('/workspace')}>Voir la cellule</button>}
              </div>
            ))}
            {t.notes.map(n => <div key={n.id} className="tiny muted">Note enregistrée : {n.text}</div>)}
            <details className="trace">
              <summary>{t.tools.length} appel{t.tools.length > 1 ? 's' : ''} d'outils · {t.provider} · registre {t.register} · {t.mode === 'copilot' ? 'copilote' : 'apprentissage'}{t.leak_retry ? ' · réécrite après contrôle temporel' : ''}</summary>
              {t.tools.map((x, i) => <div key={i}><code>{x.name}({JSON.stringify(x.input)})</code>{x.error && <span style={{ color: 'var(--warn)' }}> — {x.error}</span>}</div>)}
            </details>
            <div className="row" style={{ marginTop: 4 }}>
              <button className="btn ghost" onClick={() => useful(t)} aria-pressed={!!t.useful}>{t.useful ? 'Gardé comme utile' : 'Marquer utile'}</button>
              {t.cited_ids.filter(c => !c.includes(' ')).map(c => <a key={c} className="chip mono" href={`#/fact/${c}`}>{c}</a>)}
            </div>
          </div>
        ))}
        {busy && <div className="muted small">Le professeur interroge la couche de preuves…</div>}
        {err && <div className="notice warn">{err}</div>}
      </div>
      <div className="prof-in">
        <textarea className="field" rows={compact ? 2 : 3} value={q} disabled={!avail?.available || busy}
          placeholder={avail?.available ? 'Question au professeur (Entrée pour envoyer, Maj+Entrée pour une ligne)' : 'Professeur indisponible : clé API absente'}
          onChange={e => setQ(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(q) } }} aria-label="Question au professeur" />
      </div>
    </div>
  )
}

function Answer({ t }: { t: Turn }) {
  const a = t.answer || ''
  const nums = [...(t.numbers || [])].sort((x, y) => x.start - y.start)
  const segs: React.ReactNode[] = []
  let pos = 0
  nums.forEach((n, i) => {
    if (n.start < pos) return
    segs.push(<Fragment key={'t' + i}>{inline(a.slice(pos, n.start))}</Fragment>)
    segs.push(<span key={'n' + i} className={`n ${n.verified ? 'verified' : 'unverified'}`}
      title={n.verified ? `Vérifié : retrouvé dans les résultats d'outils (${n.matched})` : 'Non vérifié : absent des résultats d\'outils de ce tour'}>
      {a.slice(n.start, n.end)}{n.verified ? '' : ' ⚠︎'}</span>)
    pos = n.end
  })
  segs.push(<Fragment key="end">{inline(a.slice(pos))}</Fragment>)
  return <>{segs}</>
}

function inline(s: string) {
  // citations : [k_htm_duration], [a, b], [DGS2 2023-02-24] -> liens vers les fiches et séries
  return s.split(/(\*\*[^*]+\*\*|\[[A-Za-z0-9_ ,.:-]+\])/g).map((p, i) => {
    if (p.startsWith('**')) return <strong key={i}>{p.slice(2, -2)}</strong>
    const m = p.match(/^\[([A-Za-z0-9_ ,.:-]+)\]$/)
    if (m) {
      const parts = m[1].split(/,\s*/)
      const linkable = parts.every(x => /^[a-z]_[a-z0-9_]+$/.test(x) || /^[A-Z0-9]{3,} \d{4}-\d{2}-\d{2}$/.test(x))
      if (!linkable) return <Fragment key={i}>{p}</Fragment>
      return <span key={i} className="mono tiny">[{parts.map((x, k) => {
        const ser = x.match(/^([A-Z0-9]{3,}) (\d{4}-\d{2}-\d{2})$/)
        return <Fragment key={k}>{k > 0 && ', '}<a href={ser ? `#/series/${ser[1]}` : `#/fact/${x}`}>{x}</a></Fragment>
      })}]</span>
    }
    return <Fragment key={i}>{p}</Fragment>
  })
}

function NumberSummary({ t }: { t: Turn }) {
  const n = t.numbers || []
  if (!n.length) return null
  const ko = n.filter(x => !x.verified).length
  return <div className={`tiny ${ko ? '' : 'muted'}`} style={{ marginTop: 4, color: ko ? 'var(--warn)' : undefined }}>
    Contrôle des chiffres : {n.length - ko} vérifié{n.length - ko > 1 ? 's' : ''} sur {n.length}{ko ? `, ${ko} non vérifié${ko > 1 ? 's' : ''} (soulignés en pointillé)` : ''}.
  </div>
}

function Suggestion({ s, onDecide }: { s: Turn['suggestions'][0]; onDecide: (st: 'acceptée' | 'refusée') => void }) {
  const { model } = useDesk()
  const [preview, setPreview] = useState<{ addr: string; label: string; before: any; after: any }[]>([])
  useEffect(() => {
    if (!model.length) return
    const before = compute(model)
    const after = compute(model, { addr: s.cell, value: s.after.value, formula: s.after.formula })
    setPreview(model.filter(c => !c.style && typeof before[c.addr] === 'number' && Math.abs((before[c.addr] as number) - (after[c.addr] as number)) > 1e-9)
      .map(c => ({ addr: c.addr, label: c.label, before: before[c.addr], after: after[c.addr] })))
  }, [model, s])
  const f = (v: any) => (typeof v === 'number' ? v.toLocaleString('fr-FR', { maximumFractionDigits: 2 }) : v ?? '—')
  return (
    <div className="sug">
      <div className="small"><b>Suggestion de modification</b> · cellule <span className="mono">{s.cell}</span> ({s.label})</div>
      <div className="small mono" style={{ margin: '4px 0' }}>avant : {s.before.formula || f(s.before.value)} → après : {s.after.formula || f(s.after.value)}</div>
      <div className="small">{s.rationale}</div>
      {preview.length > 0 && <table className="t" style={{ marginTop: 6 }}><thead><tr><th>Effet sur le modèle (calculé par HyperFormula)</th><th className="r">avant</th><th className="r">après</th></tr></thead>
        <tbody>{preview.slice(0, 8).map(p => <tr key={p.addr}><td>{p.addr} {p.label}</td><td className="r mono">{f(p.before)}</td><td className="r mono">{f(p.after)}</td></tr>)}</tbody></table>}
      {s.status === 'proposée' ? (
        <div className="row" style={{ marginTop: 6 }}>
          <button className="btn primary" onClick={() => onDecide('acceptée')}>Accepter</button>
          <button className="btn" onClick={() => onDecide('refusée')}>Refuser</button>
          <span className="tiny muted">La cellule passera en hypothèse ; aucune donnée sourcée n'est modifiée.</span>
        </div>
      ) : <div className="tiny muted" style={{ marginTop: 4 }}>Suggestion {s.status}.</div>}
    </div>
  )
}
