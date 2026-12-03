/**
 * Recordings — everything saved for this sale, playable: the full conversation (rebuilt each
 * time listening stops), every utterance clip the AI heard, and the customer's voice
 * confirmation(s). Files live in backend/app/data/recordings/<case>_<session>/.
 *
 * One shared <audio> element plays a clip at a time.
 */
import { useEffect, useMemo, useRef, useState } from 'react'
import { clipUrl, conversationUrl } from '../../api/client'
import type { Session, Snapshot } from '../../api/types'
import { mmss } from '../Recorder'
import { fmtOffset } from '../ui'

interface Row {
  id: string
  url: string
  who: string
  at: string
  text: string
}

export function RecordingsCard({ snap, recording }: { snap: Snapshot; recording: boolean }) {
  const session: Session = snap.session
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const [playing, setPlaying] = useState<string | null>(null)
  const customer = session.customer.name.split(' ')[0] || 'Customer'

  const rows = useMemo<Row[]>(() => {
    const byClip = new Map<string, Row>()
    for (const s of session.transcript) {
      if (!s.clip_id) continue
      const who = s.speaker === 'EXECUTIVE' ? 'You' : s.speaker === 'CUSTOMER' ? customer : '?'
      const row = byClip.get(s.clip_id)
      if (row) {
        if (!row.who.includes(who)) row.who += ` + ${who}`
        row.text += ` ${s.original}`
      } else {
        byClip.set(s.clip_id, { id: s.clip_id, url: clipUrl(session.id, s.clip_id), who, at: fmtOffset(s.offset_ms), text: s.original })
      }
    }
    const out = [...byClip.values()]
    session.confirmations.forEach((c) => {
      if (c.voice_clip_id)
        out.push({
          id: c.voice_clip_id,
          url: clipUrl(session.id, c.voice_clip_id),
          who: `${customer} · confirmation`,
          at: new Date(c.at).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' }),
          text: c.transcript ?? 'Voice confirmation',
        })
    })
    return out
  }, [session.transcript, session.confirmations, session.id, customer])

  useEffect(() => () => audioRef.current?.pause(), [])

  const toggle = (id: string, url: string) => {
    if (playing === id) {
      audioRef.current?.pause()
      setPlaying(null)
      return
    }
    audioRef.current?.pause()
    const a = new Audio(url)
    audioRef.current = a
    a.onended = () => setPlaying(null)
    a.onerror = () => setPlaying(null)
    void a.play()
    setPlaying(id)
  }

  return (
    <section className="card">
      <div className="row card-head">
        <h2>Recordings</h2>
        <span className="spacer" />
        <span className="small muted">
          {rows.length} clip{rows.length === 1 ? '' : 's'} · {mmss(session.recording_ms)}
        </span>
      </div>

      <div className="rec-full">
        <div className="small">
          <strong>Full conversation</strong>{' '}
          <span className="muted">
            {recording ? '· recording now — saved when you stop' : snap.recording.has_conversation ? '' : '· saved when you stop listening'}
          </span>
        </div>
        {snap.recording.has_conversation && !recording && (
          <audio controls preload="none" src={`${conversationUrl(session.id)}?v=${session.recording_ms}`} className="full-audio" />
        )}
      </div>

      {rows.length === 0 ? (
        <div className="faint small">Each sentence the AI hears is saved as its own clip and listed here.</div>
      ) : (
        <ul className="clip-list">
          {rows.map((r) => (
            <li key={r.id}>
              <button
                className={`clip-play ${playing === r.id ? 'on' : ''}`}
                onClick={() => toggle(r.id, r.url)}
                aria-label={playing === r.id ? 'Pause clip' : 'Play clip'}
              >
                {playing === r.id ? '❚❚' : '▶'}
              </button>
              <div className="clip-text">
                <div className="small">
                  <strong>{r.who}</strong> <span className="faint mono">{r.at}</span>
                </div>
                <div className="small muted clip-snippet">{r.text}</div>
              </div>
            </li>
          ))}
        </ul>
      )}

      {snap.recording.folder && <div className="faint small mono rec-folder">{snap.recording.folder}</div>}
    </section>
  )
}
