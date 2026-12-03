/**
 * Live transcript — every utterance in the customer's own language (the true record), with the
 * English translation, chat-style: the Executive ("You") on the right, the customer on the left.
 *
 * Who spoke is decided by the AI from the two voices and what is said; tapping a point's mic
 * tells it which topic the Executive is explaining, which makes that call more reliable.
 * Each bubble shows what the AI linked it to (✓ explained a point, ✓✓ customer understood,
 * ⚠ said wrongly / form mismatch), so the Executive can see *why* a point ticked.
 *
 * Captured utterances that are still with the AI show as a "transcribing…" bubble in place.
 */
import { useEffect, useMemo, useRef, useState } from 'react'
import type { Segment, Session } from '../../api/types'
import type { PendingUtterance } from '../../hooks/useLiveSession'
import { fmtOffset } from '../ui'

type View = 'orig' | 'en' | 'both'
const VIEW_KEY = 'bimasetu_transcript_view'

interface Tag {
  text: string
  tone: 'ok' | 'bad' | 'warn'
}

export function TranscriptCard({
  session,
  pending,
  recording,
}: {
  session: Session
  pending: PendingUtterance[]
  recording: boolean
}) {
  const [view, setView] = useState<View>(() => (localStorage.getItem(VIEW_KEY) as View) || 'both')
  const ref = useRef<HTMLDivElement>(null)
  const style = session.customer.speech_style
  const customerName = session.customer.name.split(' ')[0] || 'Customer'

  useEffect(() => localStorage.setItem(VIEW_KEY, view), [view])
  useEffect(() => {
    ref.current?.scrollTo({ top: ref.current.scrollHeight, behavior: 'smooth' })
  }, [session.transcript.length, pending.length])

  // segment id -> what the AI linked it to
  const tags = useMemo(() => {
    const m = new Map<string, Tag[]>()
    const add = (id: string | undefined, t: Tag) => id && m.set(id, [...(m.get(id) ?? []), t])
    for (const p of session.points) {
      for (const e of p.evidence) if (p.status !== 'SAID_WRONGLY') add(e.segment_id, { text: `✓ ${p.label}`, tone: 'ok' })
      add(p.understood_evidence?.segment_id, { text: `✓✓ understood: ${p.label}`, tone: 'ok' })
    }
    for (const a of session.alerts) {
      add(a.evidence?.segment_id, {
        text: a.kind === 'WRONG_PROMISE' ? `⚠ said wrongly${a.resolved ? ' (corrected)' : ''}` : `⚠ form mismatch${a.resolved ? ' (fixed)' : ''}`,
        tone: a.resolved ? 'ok' : a.kind === 'WRONG_PROMISE' ? 'bad' : 'warn',
      })
    }
    return m
  }, [session.points, session.alerts])

  return (
    <section className="card transcript-card">
      <div className="row card-head">
        <h2>Live transcript</h2>
        <span
          className="info-dot"
          title="AI tells the Executive and customer apart by voice and by what is said. Tap 🎙 on a point before explaining it so it knows the topic."
        >
          ⓘ
        </span>
        <span className="spacer" />
        <div className="seg-toggle" role="group" aria-label="Transcript language">
          {(
            [
              ['orig', style],
              ['en', 'English'],
              ['both', 'Both'],
            ] as [View, string][]
          ).map(([v, label]) => (
            <button key={v} className={view === v ? 'on' : ''} onClick={() => setView(v)} aria-pressed={view === v}>
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="transcript" ref={ref}>
        {session.transcript.length === 0 && pending.length === 0 && (
          <div className="muted small empty-note">
            {recording
              ? `Listening… speak naturally in ${style}. Each sentence appears here a moment after it is spoken.`
              : `The conversation appears here in ${style} with English below. Tap 🎙 on a point to begin.`}
          </div>
        )}
        {session.transcript.map((s) => (
          <Bubble key={s.id} s={s} view={view} customerName={customerName} tags={tags.get(s.id) ?? []} />
        ))}
        {pending.map((p) => (
          <div className="bubble pending" key={p.id}>
            <span className="spinner" /> Heard {(p.durationMs / 1000).toFixed(1)} s · transcribing…
          </div>
        ))}
      </div>
    </section>
  )
}

function Bubble({ s, view, customerName, tags }: { s: Segment; view: View; customerName: string; tags: Tag[] }) {
  const side = s.speaker === 'EXECUTIVE' ? 'exec' : s.speaker === 'CUSTOMER' ? 'cust' : 'unk'
  const who = side === 'exec' ? 'You' : side === 'cust' ? customerName : 'Unclear speaker'
  const same = s.english.trim().toLowerCase() === s.original.trim().toLowerCase()
  return (
    <div className={`bubble ${side}`}>
      <div className="row bubble-meta">
        <span className={`who ${side}`}>{who}</span>
        <span className="spacer" />
        <span className="faint small mono">{fmtOffset(s.offset_ms)}</span>
      </div>
      {view !== 'en' && <div className="orig">{s.original}</div>}
      {view === 'en' && <div className="orig">{s.english}</div>}
      {view === 'both' && !same && <div className="en">{s.english}</div>}
      {tags.length > 0 && (
        <div className="bubble-tags">
          {tags.map((t, i) => (
            <span key={i} className={`mini-tag ${t.tone}`}>
              {t.text}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}
