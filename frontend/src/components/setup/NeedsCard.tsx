/**
 * "What is the customer looking for?" — step 2a of a new sale.
 *
 * Before any policy is shown, the Executive asks the customer what they need and records the
 * answer. The recording is sent to the server, transcribed and summarised by the AI, and kept as
 * the testament for the policy selection (the underwriter hears it; the Trust Record seals it).
 *
 *   idle        consent toggle · questions to ask (in the customer's language) · big mic
 *   recording   stop · timer · live waveform
 *   working     "Transcribing and summarising…"
 *   done        what they're looking for (chips) · summary · key facts · audio · transcript
 *
 * The summary records what the CUSTOMER said. It never suggests a product.
 */
import { useEffect, useRef, useState } from 'react'
import { api, needsAudioUrl } from '../../api/client'
import type { NeedsDiscovery } from '../../api/types'
import { startMic, type MicHandle } from '../../audio/mic'
import { concatPcm } from '../../audio/wav'
import { MicIcon, mmss } from '../Recorder'
import { Waveform } from '../Waveform'

/** Questions the Executive can ask, in the language the customer speaks. */
const PROMPTS: Record<string, { consent: string; questions: string[] }> = {
  hi: {
    consent: 'Kya main yeh baat-cheet record kar sakta hoon? Isse aapki zaroorat ka record rahega.',
    questions: [
      'Aap kis cheez ke liye insurance dhoondh rahe hain?',
      'Ghar mein kaun-kaun hai, kis-kis ko cover chahiye?',
      'Pehle se koi policy hai?',
      'Mahine ya saal ka budget kitna hai?',
    ],
  },
  ta: {
    consent: 'Indha pechai record pannalaama? Ungal thevai enna nu oru pathivu irukkum.',
    questions: [
      'Neenga endha maadhiri insurance thedureenga?',
      'Veetla yaar yaar irukaanga, yaarukku cover venum?',
      'Already edhavadhu policy irukka?',
      'Varushathukku evvalavu budget?',
    ],
  },
  en: {
    consent: 'May I record this conversation? It keeps a record of what you need.',
    questions: [
      'What kind of insurance are you looking for?',
      'Who is in your family, and who needs cover?',
      'Do you already have a policy?',
      'What yearly budget do you have in mind?',
    ],
  },
}

const MIN_MS = 2000
const MAX_MS = 5 * 60 * 1000

type Phase = 'idle' | 'recording' | 'working' | 'done'

interface Props {
  customerName: string
  executiveName: string
  speechStyle: string
  language: string
  needTypes: Record<string, string>
  needs: NeedsDiscovery | null
  onNeeds: (n: NeedsDiscovery | null) => void
}

export function NeedsCard({ customerName, executiveName, speechStyle, language, needTypes, needs, onNeeds }: Props) {
  const [phase, setPhase] = useState<Phase>(needs ? 'done' : 'idle')
  const [consent, setConsent] = useState(false)
  const [analyser, setAnalyser] = useState<AnalyserNode | null>(null)
  const [startedAt, setStartedAt] = useState<number | null>(null)
  const [now, setNow] = useState(Date.now())
  const [error, setError] = useState<string | null>(null)
  const [showLocal, setShowLocal] = useState(false)
  const micRef = useRef<MicHandle | null>(null)
  const chunksRef = useRef<ArrayBuffer[]>([])

  const prompts = PROMPTS[language] ?? PROMPTS.en
  const ready = customerName.trim().length > 0
  const elapsed = phase === 'recording' && startedAt ? now - startedAt : 0

  useEffect(() => {
    if (phase !== 'recording') return
    const t = window.setInterval(() => setNow(Date.now()), 250)
    return () => window.clearInterval(t)
  }, [phase])

  // Auto-stop at the server's limit.
  useEffect(() => {
    if (phase === 'recording' && elapsed >= MAX_MS) void stop()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [elapsed, phase])

  useEffect(() => () => micRef.current?.stop(), [])

  const start = async () => {
    setError(null)
    chunksRef.current = []
    try {
      micRef.current = await startMic((pcm) => chunksRef.current.push(pcm))
      setAnalyser(micRef.current.analyser)
      setStartedAt(Date.now())
      setNow(Date.now())
      setPhase('recording')
    } catch {
      setError('Microphone not available. Allow mic access in the browser and try again.')
    }
  }

  const stop = async () => {
    micRef.current?.stop()
    micRef.current = null
    setAnalyser(null)
    const took = startedAt ? Date.now() - startedAt : 0
    if (took < MIN_MS) {
      setPhase('idle')
      setError('That was too short. Ask the customer what they are looking for, then stop.')
      return
    }
    setPhase('working')
    try {
      const n = await api.recordNeeds(concatPcm(chunksRef.current), {
        consent,
        customer: customerName.trim(),
        executive: executiveName.trim(),
        speech_style: speechStyle,
        language,
      })
      onNeeds(n)
      setPhase('done')
    } catch (e) {
      setError((e as Error).message)
      setPhase('idle')
    }
  }

  const recordAgain = () => {
    if (needs) void api.discardNeeds(needs.id).catch(() => {})
    onNeeds(null)
    setPhase('idle')
    setShowLocal(false)
  }

  if (phase === 'done' && needs) {
    const lookingFor = needs.looking_for.map((k) => needTypes[k] ?? k)
    return (
      <div className="needs needs-done">
        <div className="row wrap needs-head">
          <span className="needs-check" aria-hidden>
            ✓
          </span>
          <div>
            <strong>Customer's needs recorded</strong>
            <div className="muted small">
              {mmss(Math.round(needs.seconds) * 1000)} · {needs.speech_style} · saved as the record behind your policy choice
            </div>
          </div>
          <span className="spacer" />
          <button className="btn sm ghost" onClick={recordAgain}>
            ↻ Record again
          </button>
        </div>

        <div className="needs-looking">
          <span className="needs-label">Looking for</span>
          {lookingFor.length ? (
            lookingFor.map((l) => (
              <span className="need-chip" key={l}>
                {l}
              </span>
            ))
          ) : (
            <span className="muted small">Not stated clearly — listen to the recording</span>
          )}
        </div>

        {(needs.summary || needs.summary_local) && (
          <div className="needs-summary">
            <div className="row">
              <span className="needs-label">Summary</span>
              <span className="spacer" />
              {needs.summary_local && (
                <div className="seg-toggle" role="group" aria-label="Summary language">
                  <button className={!showLocal ? 'on' : ''} onClick={() => setShowLocal(false)}>
                    English
                  </button>
                  <button className={showLocal ? 'on' : ''} onClick={() => setShowLocal(true)}>
                    {speechStyle.replace('Hinglish', 'Hindi').replace('Tanglish', 'Tamil')}
                  </button>
                </div>
              )}
            </div>
            <p>{showLocal ? needs.summary_local : needs.summary}</p>
          </div>
        )}

        {needs.key_facts.length > 0 && (
          <ul className="needs-facts">
            {needs.key_facts.map((f) => (
              <li key={f}>{f}</li>
            ))}
          </ul>
        )}

        <audio controls preload="none" src={needsAudioUrl(needs.id)} className="full-audio" />

        {needs.transcript.length > 0 && (
          <details className="needs-transcript">
            <summary>Transcript · {needs.transcript.length} lines</summary>
            {needs.transcript.map((t, i) => (
              <div key={i} className={`needs-line ${t.speaker === 'EXECUTIVE' ? 'exec' : 'cust'}`}>
                <span className="who">{t.speaker === 'EXECUTIVE' ? 'You' : t.speaker === 'CUSTOMER' ? 'Customer' : '—'}</span>
                <span>
                  {t.original}
                  {t.english && t.english !== t.original && <em className="muted"> · {t.english}</em>}
                </span>
              </div>
            ))}
          </details>
        )}
        <div className="faint small mono hash">sha256 {needs.clip_sha256?.slice(0, 16)}…</div>
      </div>
    )
  }

  return (
    <div className={`needs ${phase === 'recording' ? 'on' : ''}`}>
      {!ready && <div className="needs-locked muted small">Enter the customer's name above first.</div>}

      <div className="needs-grid">
        <div className="needs-ask">
          <span className="needs-label">Ask the customer</span>
          <ol className="needs-questions">
            {prompts.questions.map((q) => (
              <li key={q}>“{q}”</li>
            ))}
          </ol>
        </div>

        <div className="needs-rec">
          {phase === 'working' ? (
            <div className="transcribing needs-working">
              <span className="spinner" /> Transcribing and summarising…
            </div>
          ) : (
            <>
              <button
                className={`rec-button big ${phase === 'recording' ? 'stop' : ''}`}
                onClick={phase === 'recording' ? stop : start}
                disabled={!ready || (phase === 'idle' && !consent)}
                aria-label={phase === 'recording' ? 'Stop recording' : 'Record the customer’s needs'}
              >
                {phase === 'recording' ? <span className="stop-square" /> : <MicIcon size={30} />}
              </button>
              {phase === 'recording' ? (
                <>
                  <span className="rec-badge">
                    <span className="dot pulse" /> {mmss(elapsed)}
                  </span>
                  <Waveform analyser={analyser} active className="wave needs-wave" bars={36} />
                  <span className="muted small">Tap ■ when the customer has said what they need</span>
                </>
              ) : (
                <span className="muted small center">
                  {consent ? 'Tap to record what the customer is looking for' : 'Get consent first ↓'}
                </span>
              )}
            </>
          )}
        </div>
      </div>

      {phase === 'idle' && (
        <label className="toggle needs-consent">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} disabled={!ready} />
          <span>
            <strong>Customer agreed to record this conversation</strong>
            <div className="muted small">Ask: “{prompts.consent}”</div>
          </span>
        </label>
      )}
      {error && <div className="banner err" style={{ marginTop: 10 }}>{error}</div>}
    </div>
  )
}
