/**
 * Executive live console — wireframe A ("Executive app, live, silent").
 *
 * Built around the must-explain points (the core of the sale):
 *   Phone (left)   listening bar · alerts that need action now · the points, each with its own
 *                  🎙: tap → explain → ask "clear?" → ✓ Explained → ✓✓ Understood
 *                  · footer: server-enforced submit lock + pause
 *   Side (right)   live transcript in the customer's language (+ English) · live summary
 *                  · private assistant (Executive only) · recordings (playable) · under the hood
 * A rehearsal script panel is available only with `?demo=1` (never shown by default).
 *
 * The lock button mirrors server state; pressing it while locked asks the server, which
 * answers 423 — the lock cannot be bypassed from the client.
 */
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ApiError, api } from '../api/client'
import type { Alert, PointState, Scenario } from '../api/types'
import { startMic, type MicHandle } from '../audio/mic'
import { Recorder } from '../components/Recorder'
import { AssistantCard } from '../components/console/AssistantCard'
import { LiveSummaryCard } from '../components/console/LiveSummaryCard'
import { PointList, type Rules } from '../components/console/PointList'
import { RecordingsCard } from '../components/console/RecordingsCard'
import { TelemetryCard } from '../components/console/TelemetryCard'
import { TranscriptCard } from '../components/console/TranscriptCard'
import { ClauseTag, ErrorBanner, Pill } from '../components/ui'
import { useAssistant } from '../hooks/useAssistant'
import { useLiveSession } from '../hooks/useLiveSession'

const humanize = (k: string) => k.replace(/_/g, ' ')

export function ExecutiveConsole() {
  const { id } = useParams()
  const [params] = useSearchParams()
  const demoMode = params.get('demo') === '1'
  const live = useLiveSession(id)
  const { snap, setSnap, connected, level, error, setError, events, pending, sendAudio, notifyRecordingStopped, setFocus } =
    live
  const assistant = useAssistant(id, 'en-IN')
  const [recording, setRecording] = useState(false)
  const [startedAt, setStartedAt] = useState<number | null>(null)
  const [analyser, setAnalyser] = useState<AnalyserNode | null>(null)
  const [busy, setBusy] = useState(false)
  const [flash, setFlash] = useState<string | null>(null)
  const micRef = useRef<MicHandle | null>(null)

  const session = snap?.session
  const isLive = session?.status === 'LIVE'

  const rules: Rules = useMemo(
    () => new Map((snap?.product.points ?? []).map((p) => [p.point_id, { title: p.title, rule: p.rule }])),
    [snap?.product.points],
  )

  // Flash the row that was just ticked / understood.
  useEffect(() => {
    const last = events[events.length - 1]
    if ((last?.kind === 'tick' || last?.kind === 'understood') && typeof last.point_id === 'string') {
      setFlash(last.point_id)
      const t = window.setTimeout(() => setFlash(null), 1200)
      return () => window.clearTimeout(t)
    }
  }, [events])

  const stopRecording = () => {
    micRef.current?.stop()
    micRef.current = null
    setRecording(false)
    setAnalyser(null)
    setStartedAt(null)
    notifyRecordingStopped()
    if (session?.status === 'LIVE') setFocus(null)
  }

  // Stop recording if the sale is paused/submitted, and on leaving the page.
  useEffect(() => {
    if (!isLive && micRef.current) stopRecording()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isLive])
  useEffect(() => () => micRef.current?.stop(), [])

  const startRecording = async (): Promise<boolean> => {
    if (micRef.current) return true
    try {
      const mic = await startMic(sendAudio)
      micRef.current = mic
      setAnalyser(mic.analyser)
      setStartedAt(Date.now())
      setRecording(true)
      setError(null)
      return true
    } catch (e) {
      setError(`Microphone unavailable: ${(e as Error).message}. Allow microphone access in the browser.`)
      return false
    }
  }

  /** Point mic: start listening if needed, and tell the AI which point is being explained. */
  const explainPoint = async (pointId: string) => {
    if (await startRecording()) setFocus(pointId)
  }
  const startFreeListening = async () => {
    if (await startRecording()) setFocus(null)
  }
  const askWhy = (p: PointState) =>
    void assistant.ask(`Why is "${p.label}" (${p.clause_id}) still not complete? What exactly should I say or ask?`)

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    try {
      const res = await fn()
      if (res && typeof res === 'object' && 'session' in res) setSnap(res as never)
    } catch (e) {
      if (e instanceof ApiError && e.status === 423) {
        const n = (e.body as { lock?: { open_items: unknown[] } }).lock?.open_items.length ?? 0
        setError(`🔒 Server refused submission: ${n} item(s) still open. Explain them to the customer first.`)
      } else setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  if (!snap || !session) {
    return (
      <main className="page">
        <ErrorBanner message={error} />
        <div className="empty">Loading sale…</div>
      </main>
    )
  }

  const { lock, latency, product } = snap
  const openAlerts = session.alerts.filter((a) => !a.resolved)
  const focusLabel = session.points.find((p) => p.point_id === session.focus_point_id)?.label ?? null

  return (
    <main className="page console">
      <div className="console-layout">
        {/* =============================== PHONE =============================== */}
        <section className="phone" aria-label="Executive screen">
          <header className="phone-head">
            <span className="title">BimaSetu</span>
            <Pill tone="ai">{session.customer.speech_style} → EN</Pill>
            <span className="spacer" />
            <span className="conn small" title={connected ? 'Connected to the server' : 'Reconnecting…'}>
              <span className="conn-dot" style={{ background: connected ? '#34d399' : '#fb7185' }} />
              {connected ? 'Live' : 'Reconnecting…'}
            </span>
          </header>

          <div className="phone-sub">
            <div>
              <div className="sub-title">
                {product.name} · {product.headline}
              </div>
              <div className="faint small">
                {session.customer.name} · {session.case_no}
              </div>
            </div>
            <span className="spacer" />
            {session.status !== 'LIVE' && <Pill tone="neutral">{session.status.replace('_', ' ')}</Pill>}
          </div>

          <div className="phone-body">
            {isLive && (
              <Recorder
                recording={recording}
                analyser={analyser}
                startedAt={startedAt}
                savedMs={session.recording_ms}
                level={level}
                focusLabel={focusLabel}
                disabled={!connected}
                disabledReason="Connecting to the server…"
                onStart={startFreeListening}
                onStop={stopRecording}
              />
            )}
            {session.status === 'PAUSED' && (
              <div className="banner row">
                <span>Sale paused — the customer had to leave. The lock stays until every point is explained.</span>
                <span className="spacer" />
                <button className="btn sm" onClick={() => id && run(() => api.resume(id))}>
                  Resume
                </button>
              </div>
            )}
            <ErrorBanner message={error ?? assistant.error} />

            {/* Alerts first: they need action now */}
            {openAlerts.map((a) => (
              <AlertCard
                key={a.id}
                alert={a}
                disabled={!isLive || busy}
                onUpdateForm={(value) => id && a.field && run(() => api.updateForm(id, a.field!, value))}
              />
            ))}

            <PointList
              session={session}
              lock={lock}
              rules={rules}
              live={isLive && connected}
              recording={recording}
              flash={flash}
              onExplain={(pid) => void explainPoint(pid)}
              onStop={stopRecording}
              onAskWhy={askWhy}
            />

            {snap.customer_link && (
              <div className="card done-card">
                <strong style={{ color: 'var(--ok)' }}>✓ Submitted to underwriting</strong>
                <div className="small muted" style={{ margin: '4px 0 10px' }}>
                  English report sent to the underwriter. Summary in{' '}
                  {{ hi: 'Hindi', ta: 'Tamil', en: 'English' }[session.customer.language] ?? 'their language'} sent to{' '}
                  {session.customer.phone || 'the customer'} on WhatsApp for voice confirmation.
                </div>
                <div className="row wrap">
                  <a className="btn sm" href={`/verify/${session.id}`} target="_blank" rel="noreferrer">
                    Customer link ↗
                  </a>
                  <Link className="btn sm" to={`/underwriter/${session.id}`}>
                    Underwriter report
                  </Link>
                  {session.trust_record && (
                    <Link className="btn sm ok" to={`/record/${session.id}`}>
                      Trust Record
                    </Link>
                  )}
                </div>
              </div>
            )}
            {session.callbacks.some((c) => !c.resolved_at) && (
              <div className="banner">
                📞 The customer raised a question — callback needed. Answer it from the{' '}
                <Link to={`/underwriter/${session.id}`}>case page</Link>.
              </div>
            )}
          </div>

          <footer className="phone-foot">
            {isLive ? (
              <>
                <button
                  className={`btn lock-btn ${lock.locked ? 'bad' : 'ok'}`}
                  disabled={busy}
                  onClick={() => {
                    if (recording) stopRecording()
                    if (id) void run(() => api.submit(id))
                  }}
                  title={lock.locked ? 'Locked on the server until every point is explained' : 'Ready to submit'}
                >
                  {lock.locked ? `🔒 Submit locked · ${lock.open_items.length} open` : '✓ Submit to underwriting'}
                </button>
                <button
                  className="btn ghost icon-btn"
                  title="Pause the sale (customer has to leave)"
                  aria-label="Pause the sale"
                  onClick={() => id && run(() => api.pause(id))}
                >
                  ⏸
                </button>
              </>
            ) : (
              <span className="btn lock-btn ghost" aria-disabled>
                {session.status === 'CONFIRMED' ? '✓ Confirmed & sealed' : session.status === 'PAUSED' ? 'Paused' : 'Submitted'}
              </span>
            )}
          </footer>
        </section>

        {/* =============================== SIDE PANEL =============================== */}
        <aside className="side">
          <TranscriptCard session={session} pending={pending} recording={recording} />
          <LiveSummaryCard session={session} lock={lock} />
          <AssistantCard assistant={assistant} />
          <RecordingsCard snap={snap} recording={recording} />
          <TelemetryCard session={session} latency={latency} lock={lock} assistantInterruptions={assistant.interruptions} />
          {demoMode && isLive && (
            <RehearsalPanel sessionId={session.id} transcript={session.transcript.map((s) => s.original)} onRun={run} busy={busy} />
          )}
        </aside>
      </div>
    </main>
  )
}

function AlertCard({ alert, disabled, onUpdateForm }: { alert: Alert; disabled: boolean; onUpdateForm: (v: string) => void }) {
  const [value, setValue] = useState(alert.spoken_value ?? '')
  if (alert.kind === 'WRONG_PROMISE') {
    return (
      <div className="alert-card bad" role="alert">
        <div className="head">
          ⚠ {alert.message} <ClauseTag id={alert.clause_id} />
        </div>
        {alert.evidence && <div className="small quote">“{alert.evidence.quote}”</div>}
        <div className="small" style={{ marginTop: 4 }}>
          <strong>Correct it now:</strong> {alert.hint}
        </div>
      </div>
    )
  }
  return (
    <div className="alert-card warn" role="alert">
      <div className="head">
        ⚠ Form mismatch <ClauseTag id={alert.clause_id} />
      </div>
      <div className="small">
        Heard: <strong>“{alert.evidence?.quote}”</strong>
        <br />
        Form says {humanize(alert.field ?? '')}: <strong>{alert.form_value}</strong>
      </div>
      <div className="row" style={{ marginTop: 8 }}>
        <input value={value} onChange={(e) => setValue(e.target.value)} style={{ flex: 1, minHeight: 36 }} aria-label="Corrected value" />
        <button className="btn sm warn" disabled={disabled || !value.trim()} onClick={() => onUpdateForm(value.trim())}>
          Update form
        </button>
      </div>
    </div>
  )
}

/** Rehearsal only (`?demo=1`): sends scripted lines through the same pipeline when no mic is available. */
function RehearsalPanel({
  sessionId,
  transcript,
  onRun,
  busy,
}: {
  sessionId: string
  transcript: string[]
  onRun: (fn: () => Promise<unknown>) => Promise<void>
  busy: boolean
}) {
  const [scenarios, setScenarios] = useState<Scenario[]>([])
  const [pick, setPick] = useState(0)
  useEffect(() => {
    api.scenarios().then(setScenarios).catch(() => {})
  }, [])
  const spoken = useMemo(() => new Set(transcript.map((t) => t.trim())), [transcript])
  const script = scenarios[pick]?.script ?? []
  const next = script.findIndex((l) => !spoken.has(l.original.trim()))
  return (
    <section className="card">
      <div className="row" style={{ marginBottom: 6 }}>
        <h2 style={{ margin: 0 }}>Rehearsal script</h2>
        <Pill tone="warn">demo mode</Pill>
        <span className="spacer" />
        <select value={pick} onChange={(e) => setPick(Number(e.target.value))} aria-label="Script">
          {scenarios.map((s, i) => (
            <option key={s.scenario_id} value={i}>
              {s.title}
            </option>
          ))}
        </select>
      </div>
      <div className="stack" style={{ gap: 2, maxHeight: 240, overflowY: 'auto' }}>
        {script.map((l, i) => (
          <div key={i} className={`script-line ${spoken.has(l.original.trim()) ? 'done' : i === next ? 'next' : ''}`}>
            <Pill tone={l.speaker === 'EXECUTIVE' ? 'info' : 'ok'}>{l.speaker === 'EXECUTIVE' ? 'Exec' : 'Cust'}</Pill>
            <span>{l.original}</span>
          </div>
        ))}
      </div>
      <button
        className="btn"
        style={{ marginTop: 10 }}
        disabled={busy || next < 0}
        onClick={() => void onRun(() => api.utterance(sessionId, script[next].speaker, script[next].original))}
      >
        {next < 0 ? 'Script complete' : '▶ Send next line'}
      </button>
    </section>
  )
}
