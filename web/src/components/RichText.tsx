import { Fragment } from 'react'
import { Num } from './Num'

/** Texte avec références {{f:fait}} et {{s:SERIE:last|date}} rendues en chiffres interactifs (provenance au survol). */
export function RichText({ text }: { text: string }) {
  const paras = (text || '').split(/\n\n+/)
  return (
    <>
      {paras.map((p, i) => {
        const lines = p.split('\n')
        return (
          <p key={i}>
            {lines.map((l, k) => <Fragment key={k}>{k > 0 && <br />}{renderLine(l)}</Fragment>)}
          </p>
        )
      })}
    </>
  )
}

function renderLine(l: string) {
  const parts = l.split(/(\{\{[fs]:[^}]+\}\})/g)
  return parts.map((part, i) => {
    const m = part.match(/^\{\{(f|s):([^}]+)\}\}$/)
    if (!m) return <Fragment key={i}>{part}</Fragment>
    const id = m[1] === 'f' ? m[2] : `s:${m[2]}`
    return <Num key={i} id={id} unit="" />
  })
}
