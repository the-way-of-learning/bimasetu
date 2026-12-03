/**
 * Customer confirmation — wireframe C. This is the page behind the WhatsApp/SMS link.
 *
 * In the customer's own language:
 *   1. "About your policy" — approved overview of what they are buying.
 *   2. What the Executive explained — each line with ▶ to hear the EXECUTIVE'S OWN VOICE
 *      from the conversation (never an AI voice).
 *   3. Acknowledge IN THEIR OWN VOICE — record → preview → send. The voice note is saved,
 *      transcribed, and sealed into the Trust Record for the underwriter and the insurer.
 *      Not a clear "yes" → it becomes a callback question instead.
 *   Or ask a question → Executive callback case; the policy is not issued until answered.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, clipUrl } from '../api/client'
import type { CustomerSummary } from '../api/types'
import { startMic, type MicHandle } from '../audio/mic'
import { concatPcm, pcmToWavBlob } from '../audio/wav'
import { fmtTime } from '../components/ui'

const LANG_NAMES: Record<string, string> = { hi: 'हिंदी', ta: 'தமிழ்', en: 'English', bn: 'বাংলা' }
const MAX_SECONDS = 30

type VoiceState = 'idle' | 'recording' | 'recorded' | 'sending'

export function CustomerVerifyPage() {
  const { id } = useParams()
  const [data, setData] = useState<CustomerSummary | null>(null)
  const [lang, setLang] = useState<string | undefined>()
  const [asking, setAsking] = useState(false)
  const [question, setQuestion] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  // voice confirmation
  const [voice, setVoice] = useState<VoiceState>('idle')
  const [seconds, setSeconds] = useState(0)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const micRef = useRef<MicHandle | null>(null)
  const chunksRef = useRef<ArrayBuffer[]>([])
  const pcmRef = useRef<ArrayBuffer | null>(null)

  const load = useCallback(() => {
    if (!id) return
    api
      .verify(id, lang)
      .then(setData)
      .catch((e: Error) => setError(e.message))
  }, [id, lang])

  useEffect(() => {
    load()
    const t = window.setInterval(load, 5000) // pick up callback answers / re-sends
    return () => window.clearInterval(t)
  }, [load])

  useEffect(() => () => micRef.current?.stop(), [])

  const stopVoice = useCallback(() => {
    micRef.current?.stop()
    micRef.current = null
    const pcm = concatPcm(chunksRef.current)
    pcmRef.current = pcm
    setPreviewUrl(URL.createObjectURL(pcmToWavBlob(pcm)))
    setVoice('recorded')
  }, [])

  // Recording timer + hard stop at MAX_SECONDS.
  useEffect(() => {
    if (voice !== 'recording') return
    const started = Date.now()
    const t = window.setInterval(() => {
      const s = (Date.now() - started) / 1000
      setSeconds(s)
      if (s >= MAX_SECONDS) stopVoice()
    }, 200)
    return () => window.clearInterval(t)
  }, [voice, stopVoice])

  const startVoice = async () => {
    setError(null)
    chunksRef.current = []
    setSeconds(0)
    try {
      micRef.current = await startMic((pcm) => chunksRef.current.push(pcm))
      setVoice('recording')
    } catch (e) {
      setError(`Microphone unavailable: ${(e as Error).message}`)
    }
  }

  const sendVoice = async () => {
    if (!id || !pcmRef.current) return
    setVoice('sending')
    setError(null)
    try {
      await api.confirmVoice(id, pcmRef.current)
      load()
      setVoice('idle')
    } catch (e) {
      setError((e as Error).message)
      setVoice('recorded')
    }
  }

  const act = async (fn: () => Promise<CustomerSummary>) => {
    setBusy(true)
    setError(null)
    try {
      await fn()
      load()
      setAsking(false)
      setQuestion('')
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const play = (clipId: string) => id && void new Audio(clipUrl(id, clipId)).play()

  if (!data) {
    return (
      <main className="page">
        <div className="wa">
          <div className="wa-head">BimaSetu</div>
          <div className="wa-body">
            <div className="wa-msg">{error ?? 'Loading…'}</div>
          </div>
        </div>
      </main>
    )
  }

  const s = data.strings
  const confirmed = data.status === 'CONFIRMED'
  const callbackOpen = data.status === 'CALLBACK_OPEN'
  const lastVoice = [...data.confirmations].reverse().find((c) => c.mode === 'voice')

  return (
    <main className="page" style={{ paddingTop: 20 }}>
      <div className="wa">
        <div className="wa-head">
          <div style={{ fontWeight: 700, fontSize: 17 }}>{data.insurer}</div>
          <div style={{ opacity: 0.8, fontSize: 13 }}>✓ Verified business · {data.case_no}</div>
        </div>
        <div className="wa-body">
          <div className="row" style={{ justifyContent: 'center' }}>
            {data.available_langs.map((l) => (
              <button key={l} className={`btn sm ${data.lang === l ? 'primary' : 'ghost'}`} onClick={() => setLang(l)}>
                {LANG_NAMES[l] ?? l}
              </button>
            ))}
          </div>

          {/* 1 · About your policy */}
          {data.overview.length > 0 && (
            <div className="wa-msg">
              <strong>📄 {s.overview_title}</strong>
              <ul className="overview">
                {data.overview.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </div>
          )}

          {/* 2 · What the Executive explained */}
          <div className="wa-msg">
            <div>{data.greeting}</div>
            <ol>
              {data.items.map((it, i) => (
                <li key={i}>
                  {it.text}
                  {it.clip_id && (
                    <button className="play" onClick={() => play(it.clip_id!)} aria-label="Play the Executive's voice">
                      ▶
                    </button>
                  )}
                </li>
              ))}
            </ol>
            <strong>{s.question}</strong>
          </div>

          {data.callbacks.map((c) => (
            <div key={c.id} className="stack" style={{ gap: 8 }}>
              <div className="wa-msg me">❓ {c.question}</div>
              {c.answer ? <div className="wa-msg">📞 {c.answer}</div> : <div className="center-note">{s.callback}</div>}
            </div>
          ))}

          {/* 3 · Acknowledge in your own voice */}
          {confirmed ? (
            <>
              {lastVoice ? (
                <div className="wa-msg me">
                  🎙 {s.voice_note} · {lastVoice.voice_seconds ?? ''}s ✓✓
                  {lastVoice.transcript && <div className="small quote">“{lastVoice.transcript}”</div>}
                  {lastVoice.voice_clip_id && (
                    <audio controls preload="none" src={clipUrl(id!, lastVoice.voice_clip_id)} className="full-audio" />
                  )}
                </div>
              ) : (
                <div className="wa-msg me">{s.yes} ✓✓</div>
              )}
              <div className="center-note">
                🔏 {s.sealed} · {fmtTime(data.trust_record?.sealed_at)}
              </div>
              <div className="center-note mono" style={{ fontSize: 11 }}>
                {data.trust_record?.sha256.slice(0, 32)}…
              </div>
            </>
          ) : asking ? (
            <form
              className="stack"
              style={{ gap: 8 }}
              onSubmit={(e) => {
                e.preventDefault()
                if (id && question.trim()) void act(() => api.question(id, question.trim()))
              }}
            >
              <textarea rows={3} value={question} onChange={(e) => setQuestion(e.target.value)} autoFocus />
              <div className="row">
                <button type="button" className="btn ghost" onClick={() => setAsking(false)}>
                  ✕
                </button>
                <button className="btn primary" style={{ flex: 1 }} disabled={busy || !question.trim()}>
                  {s.ask} →
                </button>
              </div>
            </form>
          ) : callbackOpen ? (
            <div className="faint small" style={{ textAlign: 'center' }}>
              {s.callback}
            </div>
          ) : (
            <div className="voice-box">
              <div className="small">{s.say_prompt}</div>
              {voice === 'idle' && (
                <button className="btn voice-btn" onClick={startVoice}>
                  🎙 {s.record}
                </button>
              )}
              {voice === 'recording' && (
                <button className="btn voice-btn recording" onClick={stopVoice}>
                  <span className="dot pulse" /> {seconds.toFixed(0)}s · ■ {s.stop}
                </button>
              )}
              {(voice === 'recorded' || voice === 'sending') && previewUrl && (
                <div className="stack" style={{ gap: 8 }}>
                  <audio controls src={previewUrl} className="full-audio" />
                  <div className="row">
                    <button className="btn ghost" onClick={startVoice} disabled={voice === 'sending'}>
                      ↺ {s.rerecord}
                    </button>
                    <button className="btn primary" style={{ flex: 1 }} onClick={sendVoice} disabled={voice === 'sending'}>
                      {voice === 'sending' ? '…' : `✓ ${s.send}`}
                    </button>
                  </div>
                </div>
              )}
              <button className="wa-choice" disabled={busy || voice === 'recording'} onClick={() => setAsking(true)}>
                {s.ask}
              </button>
              <button className="link-btn" disabled={busy} onClick={() => id && act(() => api.confirm(id))}>
                {s.tap_confirm}
              </button>
            </div>
          )}
          {error && <div className="banner err">{error}</div>}
          <div className="faint small" style={{ textAlign: 'center', marginTop: 'auto' }}>
            ▶ plays the Executive's own voice from the conversation, not an AI voice
          </div>
        </div>
      </div>
    </main>
  )
}
