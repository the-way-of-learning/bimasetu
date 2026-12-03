/**
 * Underwriter — wireframe B ("Underwriter: Disclosure Report").
 *
 * Left: underwriting queue (live via /ws/queue), grouped To review / In sale / Decided, searchable,
 * scrolling inside its own rail. Right, for one case, in English:
 *   · Summary   — plain-English narrative of what happened in the sale
 *   · Why this policy — the customer's needs, recorded before the policy was chosen, and the
 *                 Executive's reason (the match is a deterministic need-type comparison)
 *   · Checks    — hard yes/no facts (consent, all points, corrections, form, voice, seal)
 *   · Customer voice confirmation — their own recorded "yes", transcript + English
 *   · Clause audit — every must-explain point with timestamped spoken proof and audio
 *   · Full conversation recording, callback cases (human hand-off), Trust Record
 * The underwriter decides (Accept / Raise requirement); BimaSetu never does.
 */
import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, clipUrl, conversationUrl, wsUrl } from '../api/client'
import type { QueueRow, Telemetry, UnderwriterReport } from '../api/types'
import { QueueRail } from '../components/underwriter/QueueRail'
import { ClauseTag, ErrorBanner, Pill, TelemetryPills, fmtTime } from '../components/ui'

export function UnderwriterPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [rows, setRows] = useState<QueueRow[]>([])
  const [fastTrack, setFastTrack] = useState(0)
  const [report, setReport] = useState<UnderwriterReport | null>(null)
  const [telemetry, setTelemetry] = useState<Telemetry | null>(null)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(() => {
    api
      .queue()
      .then((q) => {
        setRows(q.rows)
        setFastTrack(q.fast_track_count)
      })
      .catch((e: Error) => setError(e.message))
    api.telemetry().then(setTelemetry).catch(() => {})
    if (id) api.report(id).then(setReport).catch((e: Error) => setError(e.message))
  }, [id])

  useEffect(() => {
    refresh()
    const ws = new WebSocket(wsUrl('/ws/queue'))
    ws.onmessage = () => refresh()
    return () => ws.close()
  }, [refresh])

  // No case in the URL: open the most actionable one (ready to decide, then any to review).
  useEffect(() => {
    if (id || !rows.length) return
    const first =
      rows.find((r) => r.group === 'to_review' && r.status === 'CONFIRMED') ??
      rows.find((r) => r.group === 'to_review') ??
      rows[0]
    navigate(`/underwriter/${first.session_id}`, { replace: true })
  }, [id, rows, navigate])

  const act = async (fn: () => Promise<unknown>) => {
    setError(null)
    try {
      await fn()
      refresh()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <main className="page">
      <div className="page-title">
        <h1>Underwriting queue</h1>
        <Pill tone="ok">Fast-track eligible · {fastTrack}</Pill>
      </div>
      <ErrorBanner message={error} />

      <div className="uw-layout" style={{ marginTop: 12 }}>
        <QueueRail rows={rows} activeId={id} onOpen={(sid) => navigate(`/underwriter/${sid}`)} />

        <section className="stack">
          {!report && <div className="card empty">Select a case.</div>}
          {report && <Report report={report} onAct={act} />}
          {telemetry && (
            <div className="card">
              <div className="row" style={{ marginBottom: 8 }}>
                <h2 style={{ margin: 0 }}>Live metrics</h2>
                <span className="spacer" />
                <span className="muted small">all sales</span>
              </div>
              <TelemetryPills latency={telemetry.latency} cost={telemetry.cost_inr} background={telemetry.background} />
            </div>
          )}
        </section>
      </div>
    </main>
  )
}

function Report({ report: r, onAct }: { report: UnderwriterReport; onAct: (fn: () => Promise<unknown>) => void }) {
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const submitted = !['LIVE', 'PAUSED'].includes(r.status)
  const voice = r.customer_voice

  return (
    <article className="card">
      <div className="row wrap">
        <h2 style={{ margin: 0 }}>
          {r.case_no} · {r.product.name}
        </h2>
        <span className="spacer" />
        {r.fast_track && <Pill tone="ok">⚡ Fast-track eligible</Pill>}
        {r.decision !== 'PENDING' && (
          <Pill tone={r.decision === 'ACCEPTED' ? 'ok' : 'warn'}>{r.decision.replace('_', ' ')}</Pill>
        )}
      </div>
      <div className="muted" style={{ margin: '6px 0 10px' }}>
        {r.customer.name} · {r.customer.phone} · {r.customer.city} · {r.customer.speech_style} · Executive{' '}
        {r.executive.name} · {r.product.headline}
      </div>
      <div className="row wrap" style={{ marginBottom: 12 }}>
        <Pill tone={r.points_done === r.points_total ? 'ok' : 'bad'}>
          {r.points_done}/{r.points_total} points {r.points_done === r.points_total ? '✓' : ''}
        </Pill>
        <Pill tone="info">
          {r.corrections} correction{r.corrections === 1 ? '' : 's'}
        </Pill>
        <Pill tone="warn">
          {r.mismatches_fixed} mismatch{r.mismatches_fixed === 1 ? '' : 'es'} fixed
        </Pill>
        <Pill tone="neutral">{r.status.replace('_', ' ')}</Pill>
      </div>
      {!submitted && <div className="banner">Sale still in progress — this report updates live.</div>}

      {/* English summary + checks */}
      <div className="uw-summary">
        <section>
          <h3>Summary</h3>
          <p className="summary-text">{r.english_summary}</p>
        </section>
        <section>
          <h3>Checks</h3>
          <ul className="checks">
            {r.checks.map((c) => (
              <li key={c.label} className={c.ok ? 'ok' : 'no'}>
                <span className="check-icon">{c.ok ? '✓' : '✕'}</span> {c.label}
              </li>
            ))}
          </ul>
        </section>
      </div>

      {r.needs && <NeedsProof report={r} />}

      {/* Customer's own voice confirmation */}
      <section className="voice-proof">
        <div className="row wrap">
          <h3 style={{ margin: 0 }}>Customer confirmation</h3>
          <span className="spacer" />
          {r.confirmation ? (
            <Pill tone="ok">
              ✓ {r.confirmation.channel} {fmtTime(r.confirmation.at)} · {voice ? 'voice' : 'tap'}
            </Pill>
          ) : (
            <Pill tone="neutral">{submitted ? 'Awaiting customer' : 'Not sent yet'}</Pill>
          )}
          {submitted && (
            <a className="btn sm ghost" href={`/verify/${r.session_id}`} target="_blank" rel="noreferrer">
              Customer view ↗
            </a>
          )}
        </div>
        {voice && (
          <div className="stack" style={{ gap: 6, marginTop: 8 }}>
            <div>
              🎙 <span className="quote">“{voice.transcript}”</span>
            </div>
            <div className="small muted">English: {voice.english}</div>
            {voice.voice_clip_id && <audio controls preload="none" src={clipUrl(r.session_id, voice.voice_clip_id)} className="full-audio" />}
            <div className="faint small mono hash">sha256 {voice.voice_sha256}</div>
          </div>
        )}
      </section>

      {/* Full conversation */}
      {r.recording.sha256 && (
        <section className="voice-proof">
          <div className="row wrap">
            <h3 style={{ margin: 0 }}>Full conversation · {r.recording.duration}</h3>
            <span className="spacer" />
            <span className="faint small mono">recordings/{r.recording.folder}</span>
          </div>
          <audio controls preload="none" src={conversationUrl(r.session_id)} className="full-audio" style={{ marginTop: 8 }} />
        </section>
      )}

      {/* Clause audit */}
      <h3 style={{ marginTop: 16 }}>Clause audit</h3>
      <div>
        {r.rows.map((row) => (
          <div className="audit-row" key={row.point_id}>
            <div className="row wrap">
              <strong>
                {row.label}
                {row.at ? ` · ${row.at}` : ''}
              </strong>
              <ClauseTag id={row.clause_id} />
              <span className="spacer" />
              {row.status === 'EXPLAINED' ? (
                <Pill tone="ok">{row.corrected ? '✓ Corrected' : '✓ Explained'}</Pill>
              ) : row.status === 'SAID_WRONGLY' ? (
                <Pill tone="bad">Said wrongly</Pill>
              ) : (
                <Pill tone="neutral">✕ Not explained</Pill>
              )}
            </div>
            {row.wrong_quote && (
              <div className="small muted" style={{ textDecoration: 'line-through' }}>
                “{row.wrong_quote}” → {row.wrong_english}
              </div>
            )}
            {row.quote && (
              <div className="small">
                <span className="quote">“{row.quote}”</span> → {row.english}
                {row.clip_id && (
                  <audio controls preload="none" src={clipUrl(r.session_id, row.clip_id)} className="inline-audio" />
                )}
              </div>
            )}
          </div>
        ))}
        {r.mismatches.map((m) => (
          <div className="audit-row" key={m.field + m.at}>
            <div className="row wrap">
              <strong>
                Disclosure: {m.field.replace(/_/g, ' ')}
                {m.at ? ` · ${m.at}` : ''}
              </strong>
              <ClauseTag id={m.clause_id} />
              <span className="spacer" />
              <Pill tone={m.resolved ? 'ok' : 'warn'}>{m.resolved ? `✓ ${m.resolution}` : 'Form mismatch'}</Pill>
            </div>
            <div className="small">
              <span className="quote">“{m.quote}”</span> → {m.english}. Form was “{m.form_value}”, now “
              {m.current_form_value}”.
            </div>
          </div>
        ))}
      </div>

      {r.callbacks.length > 0 && (
        <div className="card" style={{ marginTop: 12, background: 'var(--surface-2)' }}>
          <h3>Customer questions (callback)</h3>
          {r.callbacks.map((cb) => (
            <div key={cb.id} className="stack" style={{ gap: 6, marginBottom: 10 }}>
              <div>
                <Pill tone={cb.resolved_at ? 'ok' : 'warn'}>{cb.resolved_at ? 'Answered' : 'Open'}</Pill>{' '}
                <span className="quote">“{cb.question}”</span>
              </div>
              {cb.answer ? (
                <div className="small muted">Answer: {cb.answer}</div>
              ) : (
                <div className="row">
                  <input
                    style={{ flex: 1 }}
                    placeholder="Answer given to the customer on the callback…"
                    value={answers[cb.id] ?? ''}
                    onChange={(e) => setAnswers({ ...answers, [cb.id]: e.target.value })}
                  />
                  <button
                    className="btn sm primary"
                    disabled={!answers[cb.id]?.trim()}
                    onClick={() => onAct(() => api.resolveCallback(r.session_id, cb.id, answers[cb.id]))}
                  >
                    Mark answered
                  </button>
                </div>
              )}
            </div>
          ))}
          <div className="muted small">After answering, the customer gets the summary again and confirms by voice.</div>
        </div>
      )}

      <div className="row wrap" style={{ marginTop: 16 }}>
        <button
          className="btn ok"
          disabled={r.status !== 'CONFIRMED' || r.decision !== 'PENDING'}
          title={r.status !== 'CONFIRMED' ? 'Customer has not confirmed yet' : ''}
          onClick={() => onAct(() => api.decide(r.session_id, 'ACCEPTED'))}
        >
          Accept
        </button>
        <button
          className="btn"
          disabled={!submitted || r.decision !== 'PENDING'}
          onClick={() => {
            const note = prompt('Requirement to raise (e.g. BP report, medical test):')
            if (note) onAct(() => api.decide(r.session_id, 'REQUIREMENT_RAISED', note))
          }}
        >
          Raise requirement
        </button>
        <span className="spacer" />
        {r.trust_record && (
          <Link className="btn sm" to={`/record/${r.session_id}`}>
            🔏 Trust Record <span className="mono">{r.trust_record.sha256.slice(0, 10)}…</span>
          </Link>
        )}
      </div>
      {r.decision_note && (
        <div className="small muted" style={{ marginTop: 6 }}>
          Requirement: {r.decision_note}
        </div>
      )}
    </article>
  )
}

/** Why this policy: what the customer asked for (recorded before the choice) + the Executive's reason. */
function NeedsProof({ report: r }: { report: UnderwriterReport }) {
  const n = r.needs!
  return (
    <section className="voice-proof needs-proof">
      <div className="row wrap">
        <h3 style={{ margin: 0 }}>Why this policy</h3>
        <span className="spacer" />
        {n.matches === true && <Pill tone="ok">✓ Matches what the customer asked for</Pill>}
        {n.matches === false && <Pill tone="warn">⚠ Customer asked for something else</Pill>}
        <span className="faint small">recorded {fmtTime(n.recorded_at)}, before the policy was chosen</span>
      </div>
      <div className="needs-looking" style={{ marginTop: 8 }}>
        <span className="needs-label">Customer asked for</span>
        {n.looking_for_labels.length ? (
          n.looking_for_labels.map((l) => (
            <span className="need-chip" key={l}>
              {l}
            </span>
          ))
        ) : (
          <span className="muted small">not stated — listen to the recording</span>
        )}
        <span className="needs-label" style={{ marginLeft: 8 }}>
          Chosen
        </span>
        <span className="need-chip chosen">{n.product_need_label}</span>
      </div>
      {n.summary && <p className="summary-text" style={{ margin: '8px 0' }}>{n.summary}</p>}
      {n.key_facts.length > 0 && (
        <ul className="needs-facts">
          {n.key_facts.map((f) => (
            <li key={f}>{f}</li>
          ))}
        </ul>
      )}
      {r.selection_reason && (
        <div className="small">
          <span className="muted">Executive's reason:</span> <span className="quote">“{r.selection_reason}”</span>
        </div>
      )}
      {n.clip_id && <audio controls preload="none" src={clipUrl(r.session_id, n.clip_id)} className="full-audio" style={{ marginTop: 8 }} />}
      {n.transcript.length > 0 && (
        <details className="needs-transcript">
          <summary>Transcript · {n.transcript.length} lines</summary>
          {n.transcript.map((t, i) => (
            <div key={i} className={`needs-line ${t.speaker === 'EXECUTIVE' ? 'exec' : 'cust'}`}>
              <span className="who">{t.speaker === 'EXECUTIVE' ? 'Executive' : t.speaker === 'CUSTOMER' ? 'Customer' : '—'}</span>
              <span>
                {t.original}
                {t.english && t.english !== t.original && <em className="muted"> · {t.english}</em>}
              </span>
            </div>
          ))}
        </details>
      )}
      <div className="faint small mono hash">sha256 {n.clip_sha256}</div>
    </section>
  )
}
