/**
 * Live summary — where the sale stands, in one glance. Built in code from the server state
 * (no model call), so it is instant, free and never disagrees with the checklist or the lock.
 */
import type { LockState, Session } from '../../api/types'

const humanize = (k: string) => k.replace(/_/g, ' ')

export function LiveSummaryCard({ session, lock }: { session: Session; lock: LockState }) {
  const pts = session.points
  const understood = pts.filter((p) => p.understood)
  const waitingAck = pts.filter((p) => p.status === 'EXPLAINED' && !p.understood)
  const notYet = pts.filter((p) => p.status === 'NOT_EXPLAINED')
  const openAlerts = session.alerts.filter((a) => !a.resolved)
  const focus = pts.find((p) => p.point_id === session.focus_point_id)
  const questions = session.transcript
    .filter((s) => s.speaker === 'CUSTOMER' && /\?\s*$/.test(s.english.trim()))
    .slice(-3)
  const formChanges = session.form_history.slice(-3)

  if (session.transcript.length === 0) {
    return (
      <section className="card">
        <h2>Live summary</h2>
        <p className="muted small" style={{ margin: 0 }}>
          A running summary of the sale appears here once the conversation starts.
        </p>
      </section>
    )
  }

  return (
    <section className="card">
      <h2>Live summary</h2>
      <p className="summary-lead">
        <strong>{lock.done}</strong> of {lock.total} points explained, <strong>{understood.length}</strong> confirmed clear
        by the customer.{' '}
        {lock.locked ? (
          <span className="bad-text">Submission locked · {lock.open_items.length} open.</span>
        ) : (
          <span className="ok-text">Ready to submit.</span>
        )}
      </p>
      <ul className="summary-list">
        {focus && (
          <li>
            <span className="sl-k">Explaining now</span> {focus.label}
          </li>
        )}
        {openAlerts.length > 0 && (
          <li className="bad-text">
            <span className="sl-k">Fix first</span> {openAlerts.map((a) => a.message).join(' · ')}
          </li>
        )}
        {waitingAck.length > 0 && (
          <li>
            <span className="sl-k">Ask “clear?”</span> {waitingAck.map((p) => p.label).join(' · ')}
          </li>
        )}
        {notYet.length > 0 && (
          <li>
            <span className="sl-k">Still to explain</span> {notYet.map((p) => p.label).join(' · ')}
          </li>
        )}
        {questions.length > 0 && (
          <li>
            <span className="sl-k">Customer asked</span> {questions.map((q) => `“${q.english}”`).join(' ')}
          </li>
        )}
        {formChanges.length > 0 && (
          <li>
            <span className="sl-k">Form updated</span>{' '}
            {formChanges.map((f) => `${humanize(String(f.field))}: ${String(f.old) || '—'} → ${String(f.new)}`).join(' · ')}
          </li>
        )}
      </ul>
    </section>
  )
}
