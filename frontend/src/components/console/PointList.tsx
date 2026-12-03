/**
 * Must-explain points — the core of the Executive console.
 *
 * Flow per point:  tap 🎙  →  explain it  →  ask the customer "Yeh baat clear hai?"
 *                  →  AI ticks ✓ Explained (Executive's words match the approved clause)
 *                  →  AI ticks ✓✓ Understood (the customer said it is clear)
 *
 * Tapping a point's mic starts listening (if needed) and tells the server which point is being
 * explained. That focus is only a hint for the AI (who is speaking, which point a "haan, clear
 * hai" refers to). Statuses are still decided by the server guard from what was actually said.
 */
import { useState } from 'react'
import type { Alert, LockState, PointState, Session } from '../../api/types'
import { MicIcon } from '../Recorder'
import { ClauseTag, Pill, fmtOffset, pointDisplay } from '../ui'

/** "Is this clear?" in the customer's summary language (said by the Executive). */
const CLEAR_QUESTION: Record<string, string> = {
  hi: 'Yeh baat clear hai?',
  ta: 'Idhu puriyudhaa?',
  bn: 'Eta bujhte perechen?',
  en: 'Is this clear to you?',
}
export const clearQuestion = (lang: string) => CLEAR_QUESTION[lang] ?? CLEAR_QUESTION.en

export type Rules = Map<string, { title: string; rule: string }>

interface Props {
  session: Session
  lock: LockState
  rules: Rules
  live: boolean
  recording: boolean
  flash: string | null
  onExplain: (pointId: string) => void
  onStop: () => void
  onAskWhy: (p: PointState) => void
}

const isComplete = (p: PointState) => p.status === 'EXPLAINED' && p.understood

export function PointList({ session, lock, rules, live, recording, flash, onExplain, onStop, onAskWhy }: Props) {
  const [expanded, setExpanded] = useState<string | null>(null)
  const focusId = recording ? session.focus_point_id : null
  const understood = session.points.filter((p) => p.understood).length
  const nextOpen = (after?: string) => {
    const start = after ? session.points.findIndex((p) => p.point_id === after) + 1 : 0
    const order = [...session.points.slice(start), ...session.points.slice(0, start)]
    return order.find((p) => p.point_id !== after && !isComplete(p)) ?? null
  }
  const suggested = focusId ? null : nextOpen()

  return (
    <section aria-label="Must-explain points">
      <div className="section-head">
        Must-explain points
        <span className="spacer" />
        <span className="small muted">
          <strong className="ok-text">{lock.done}</strong>/{lock.total} explained · <strong className="ok-text">{understood}</strong>{' '}
          understood
        </span>
      </div>
      <div className="progress dual" aria-hidden>
        <div style={{ width: `${(lock.done / Math.max(lock.total, 1)) * 100}%` }} />
        <div className="strong" style={{ width: `${(understood / Math.max(lock.total, 1)) * 100}%` }} />
      </div>

      <ol className="points">
        {session.points.map((p, i) => {
          const active = focusId === p.point_id
          const open = active || expanded === p.point_id
          const d = pointDisplay(p, session.alerts)
          const done = isComplete(p)
          const next = active && done ? nextOpen(p.point_id) : null
          return (
            <li
              key={p.point_id}
              className={`pt ${active ? 'active' : ''} ${done ? 'done' : ''} ${p.status === 'SAID_WRONGLY' ? 'wrong' : ''} ${
                flash === p.point_id ? 'flash' : ''
              } ${suggested?.point_id === p.point_id ? 'suggested' : ''}`}
            >
              <div className="pt-row">
                <span className="pt-num" aria-hidden>
                  {done ? '✓' : i + 1}
                </span>
                <button
                  className="pt-main"
                  onClick={() => setExpanded(expanded === p.point_id ? null : p.point_id)}
                  aria-expanded={open}
                >
                  <span className="pt-label">{p.label}</span>
                  <span className="pt-sub">{subLine(p, active, session.customer.language, suggested?.point_id === p.point_id)}</span>
                </button>
                <Pill tone={d.tone}>{d.text}</Pill>
                {live && (
                  <button
                    className={`pt-mic ${active ? 'on' : ''}`}
                    onClick={() => (active ? onStop() : onExplain(p.point_id))}
                    aria-label={active ? `Stop explaining ${p.label}` : `Explain ${p.label}`}
                    title={active ? 'Stop listening' : 'Tap, then explain this point'}
                  >
                    {active ? <span className="stop-square sm" /> : <MicIcon size={20} />}
                  </button>
                )}
              </div>

              {open && (
                <PointBody
                  point={p}
                  rule={rules.get(p.point_id)}
                  alerts={session.alerts}
                  lang={session.customer.language}
                  live={live}
                  next={next}
                  onNext={() => next && onExplain(next.point_id)}
                  onAskWhy={() => onAskWhy(p)}
                />
              )}
            </li>
          )
        })}
      </ol>
    </section>
  )
}

function subLine(p: PointState, active: boolean, lang: string, suggested: boolean): string {
  if (p.status === 'SAID_WRONGLY') return 'Said wrongly — correct it now'
  if (p.status === 'EXPLAINED' && p.understood) return 'Customer said it is clear'
  if (p.status === 'EXPLAINED') return `Now ask: “${clearQuestion(lang)}”`
  if (active) return 'Listening — explain this point now'
  if (suggested) return 'Next up · tap 🎙 to explain'
  return ''
}

function PointBody({
  point,
  rule,
  alerts,
  lang,
  live,
  next,
  onNext,
  onAskWhy,
}: {
  point: PointState
  rule?: { title: string; rule: string }
  alerts: Alert[]
  lang: string
  live: boolean
  next: PointState | null
  onNext: () => void
  onAskWhy: () => void
}) {
  const ev = point.evidence[point.evidence.length - 1]
  const wrong = alerts.find((a) => a.kind === 'WRONG_PROMISE' && a.point_id === point.point_id && !a.resolved)
  return (
    <div className="pt-body">
      <div className="pt-rule">
        <span className="faint small">What to explain</span> <ClauseTag id={point.clause_id} />
        <p>{rule?.rule ?? rule?.title ?? point.label}</p>
      </div>
      {wrong?.evidence && (
        <div className="pt-quote bad-text">
          You said: “{wrong.evidence.quote}” — this goes against the clause. Explain it again correctly.
        </div>
      )}
      {ev && point.status === 'EXPLAINED' && (
        <div className="pt-quote">
          <span className="faint small">Heard @{fmtOffset(ev.offset_ms)}</span> “{ev.quote}”
          {ev.english !== ev.quote && <span className="muted"> — {ev.english}</span>}
        </div>
      )}
      {point.understood_evidence && (
        <div className="pt-quote ok-text">
          <span className="faint small">Customer</span> “{point.understood_evidence.quote}”
        </div>
      )}
      {point.status === 'NOT_EXPLAINED' && (
        <div className="small muted">
          Then ask the customer: <strong>“{clearQuestion(lang)}”</strong>
        </div>
      )}
      {live && (
        <div className="row wrap">
          {next && (
            <button className="btn sm primary" onClick={onNext}>
              Next: {next.label} →
            </button>
          )}
          {!(point.status === 'EXPLAINED' && point.understood) && (
            <button className="btn sm ghost" onClick={onAskWhy}>
              🎧 Why isn’t this done?
            </button>
          )}
        </div>
      )}
    </div>
  )
}
