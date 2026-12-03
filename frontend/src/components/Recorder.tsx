/**
 * Recorder — the compact "listening bar" at the top of the Executive's phone.
 *
 *   idle      mic button · "Start listening" · hint to use a point's mic instead
 *   recording red stop button · "BimaSetu listening…" · which point is being explained ·
 *             REC mm:ss timer · live waveform · speech detected indicator
 *
 * The audio itself streams to the server (useLiveSession.sendAudio); this component only
 * visualises it. "Transcribing…" placeholders live in the transcript, not here, so each
 * utterance is shown once, where its text will appear.
 */
import { useEffect, useState } from 'react'
import { Waveform } from './Waveform'

interface Props {
  recording: boolean
  analyser: AnalyserNode | null
  startedAt: number | null
  savedMs: number
  level: number
  /** Label of the point being explained now, if any. */
  focusLabel: string | null
  disabled?: boolean
  disabledReason?: string
  onStart: () => void
  onStop: () => void
}

export function mmss(ms: number) {
  const s = Math.max(0, Math.floor(ms / 1000))
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
}

export function Recorder({
  recording,
  analyser,
  startedAt,
  savedMs,
  level,
  focusLabel,
  disabled,
  disabledReason,
  onStart,
  onStop,
}: Props) {
  const [now, setNow] = useState(() => Date.now())

  // Timer tick while recording.
  useEffect(() => {
    if (!recording) return
    const t = window.setInterval(() => setNow(Date.now()), 250)
    return () => window.clearInterval(t)
  }, [recording])

  const speaking = recording && level > 0.06
  const elapsed = recording && startedAt ? now - startedAt : 0

  return (
    <div className={`listen-bar ${recording ? 'on' : ''}`}>
      <div className="row">
        <button
          className={`rec-button ${recording ? 'stop' : ''}`}
          onClick={recording ? onStop : onStart}
          disabled={disabled}
          aria-label={recording ? 'Stop listening' : 'Start listening'}
        >
          {recording ? <span className="stop-square" /> : <MicIcon />}
        </button>
        <div className="listen-label">
          <strong>{recording ? 'BimaSetu listening…' : 'Start listening'}</strong>
          <span className="muted small">
            {disabled && disabledReason
              ? disabledReason
              : recording
                ? focusLabel
                  ? <>Explaining: <strong className="focus-name">{focusLabel}</strong></>
                  : 'Free conversation · tap 🎙 on a point to explain it'
                : savedMs > 0
                  ? `${mmss(savedMs)} recorded so far · or tap 🎙 on a point below`
                  : 'Or tap 🎙 on a point below to explain it'}
          </span>
        </div>
        <span className="spacer" />
        {recording && (
          <span className="rec-badge" title="Recording time">
            <span className="dot pulse" /> {mmss(elapsed)}
          </span>
        )}
      </div>
      {recording && (
        <div className="row listen-wave">
          <Waveform analyser={analyser} active={recording} />
          <span className={`small ${speaking ? 'speech-on' : 'faint'}`}>{speaking ? '● Speech' : 'Quiet'}</span>
        </div>
      )}
    </div>
  )
}

export function MicIcon({ size = 26 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
      <rect x="9" y="2" width="6" height="12" rx="3" fill="currentColor" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v4M8 22h8" />
    </svg>
  )
}
