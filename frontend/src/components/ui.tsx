/**
 * Small presentational building blocks shared by every page.
 * Status semantics live here so the checklist looks the same on every screen.
 */
import type { ReactNode } from 'react'
import type { Alert, LatencySummary, PointState } from '../api/types'

export type Tone = 'ok' | 'bad' | 'warn' | 'info' | 'ai' | 'neutral'

export function Pill({ tone = 'neutral', children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return (
    <span className={`pill ${tone}`} title={title}>
      {children}
    </span>
  )
}

export function ClauseTag({ id }: { id: string }) {
  return <span className="clause">{id.replace('CL-', 'Clause ')}</span>
}

/**
 * Point status as the Executive sees it:
 *   Not yet · Said wrongly · Form mismatch · ✓ Explained / Corrected · ✓✓ Understood (customer said
 *   it is clear, in the sale) · ● Confirmed (customer confirmed on their own phone after submit)
 */
export function pointDisplay(p: PointState, alerts: Alert[]): { tone: Tone; text: string } {
  const mismatch = alerts.find((a) => a.kind === 'FORM_MISMATCH' && a.point_id === p.point_id && !a.resolved)
  if (mismatch) return { tone: 'warn', text: `Form says ${mismatch.form_value ?? '—'}` }
  if (p.status === 'SAID_WRONGLY') return { tone: 'bad', text: 'Said wrongly' }
  if (p.status === 'EXPLAINED') {
    if (p.acknowledged) return { tone: 'info', text: '● Confirmed' }
    if (p.understood) return { tone: 'ok', text: '✓✓ Understood' }
    return { tone: 'ok', text: p.corrected ? '✓ Corrected' : '✓ Explained' }
  }
  return { tone: 'neutral', text: 'Not yet' }
}

export function fmtMs(ms: number | null | undefined) {
  return ms == null ? '—' : `${ms} ms`
}

export function fmtOffset(ms: number) {
  const s = Math.floor(ms / 1000)
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
}

export function fmtTime(iso: string | null | undefined) {
  if (!iso) return '—'
  return new Date(iso).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })
}

/** The judges' strip: sentence-to-tick latency p50/p95, lock, cost, acoustic setting. */
export function TelemetryPills({
  latency,
  cost,
  background,
  lockText,
  lockOk,
}: {
  latency: LatencySummary
  cost: number
  background?: string
  lockText?: string
  lockOk?: boolean
}) {
  return (
    <div className="telemetry">
      <Pill tone="info" title="Utterance end → checklist updated on screen">
        Sentence-to-tick last {fmtMs(latency.last_ms)} · p50 {fmtMs(latency.p50_ms)} · p95 {fmtMs(latency.p95_ms)}
      </Pill>
      {latency.assistant_last_ms != null && (
        <Pill tone="ai" title="Executive stops asking → first assistant response">
          Assistant first reply {fmtMs(latency.assistant_last_ms)}
        </Pill>
      )}
      {lockText && <Pill tone={lockOk ? 'ok' : 'bad'}>{lockText}</Pill>}
      <Pill tone="neutral" title="Estimated model cost for this sale">
        Cost so far ₹{cost.toFixed(2)}
      </Pill>
      {background && background !== 'unknown' && <Pill tone="warn">Background noise: {background}</Pill>}
    </div>
  )
}

export function BarChart({ data, unit = '' }: { data: { label: string; value: number }[]; unit?: string }) {
  const max = Math.max(1, ...data.map((d) => d.value))
  return (
    <div className="bars" role="img" aria-label="Bar chart">
      {data.map((d) => (
        <div className="bar-row" key={d.label}>
          <span>{d.label}</span>
          <div className="bar-track">
            <div className="bar-fill" style={{ width: `${(d.value / max) * 100}%` }} />
          </div>
          <span className="mono">
            {d.value}
            {unit}
          </span>
        </div>
      ))}
    </div>
  )
}

export function ErrorBanner({ message }: { message: string | null }) {
  if (!message) return null
  return <div className="banner err">{message}</div>
}
