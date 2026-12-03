/**
 * Under the hood — latency, cost and acoustic setting for the MVP / judges. Not something the
 * Executive or customer needs during a sale, so it is a collapsed one-liner by default.
 */
import type { LatencySummary, LockState, Session } from '../../api/types'
import { TelemetryPills, fmtMs } from '../ui'

export function TelemetryCard({
  session,
  latency,
  lock,
  assistantInterruptions,
}: {
  session: Session
  latency: LatencySummary
  lock: LockState
  assistantInterruptions: number
}) {
  const clips = new Set(session.transcript.map((s) => s.clip_id).filter(Boolean)).size
  return (
    <details className="card telemetry-card">
      <summary>
        <span className="telemetry-title">Under the hood</span>
        <span className="faint small mono">
          ⚡ p50 {fmtMs(latency.p50_ms)} · p95 {fmtMs(latency.p95_ms)} · ₹{session.metrics.cost_inr.toFixed(2)}
        </span>
      </summary>
      <div className="stack" style={{ gap: 10, marginTop: 12 }}>
        <TelemetryPills
          latency={latency}
          cost={session.metrics.cost_inr}
          background={session.metrics.background}
          lockText={lock.locked ? `${lock.done}/${lock.total} points · locked` : `${lock.done}/${lock.total} points · lock released`}
          lockOk={!lock.locked}
        />
        <dl className="kv small">
          <dt>Sentence → tick</dt>
          <dd>
            last {fmtMs(latency.last_ms)} · over {latency.count} utterances
          </dd>
          <dt>Audio clips</dt>
          <dd>{clips} analysed by AI</dd>
          <dt>Assistant</dt>
          <dd>
            first reply {fmtMs(latency.assistant_last_ms)} · {assistantInterruptions} interruption
            {assistantInterruptions === 1 ? '' : 's'}
          </dd>
          <dt>Consent</dt>
          <dd>{session.consent_at ? `✓ ${new Date(session.consent_at).toLocaleTimeString('en-IN')}` : '✕'}</dd>
        </dl>
      </div>
    </details>
  )
}
