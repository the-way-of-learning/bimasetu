/**
 * Underwriting queue rail — grouped, searchable and scrollable so it stays usable at any size.
 *
 *   To review   submitted cases with no decision yet, most actionable first:
 *               Ready to decide (customer confirmed) → Question raised → Awaiting customer
 *   In sale     LIVE / PAUSED — the report updates live, nothing to decide yet
 *   Decided     Accepted / Requirement raised, newest first
 *
 * The list scrolls inside the rail (sticky beside the report); the page itself never grows with it.
 */
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import type { QueueGroup, QueueRow } from '../../api/types'
import { ago } from '../setup/RecentSales'
import { Pill, type Tone } from '../ui'

const TABS: { key: QueueGroup; label: string }[] = [
  { key: 'to_review', label: 'To review' },
  { key: 'in_sale', label: 'In sale' },
  { key: 'decided', label: 'Decided' },
]

/** Lower = more urgent within "To review". */
const URGENCY: Record<string, number> = { CONFIRMED: 0, CALLBACK_OPEN: 1, SUBMITTED: 2 }

function chip(r: QueueRow): { tone: Tone; text: string } {
  if (r.decision === 'ACCEPTED') return { tone: 'ok', text: 'Accepted' }
  if (r.decision === 'REQUIREMENT_RAISED') return { tone: 'warn', text: 'Requirement' }
  if (r.status === 'CONFIRMED') return { tone: 'info', text: 'Ready to decide' }
  if (r.status === 'CALLBACK_OPEN') return { tone: 'warn', text: 'Question' }
  if (r.status === 'SUBMITTED') return { tone: 'ai', text: 'Awaiting customer' }
  return { tone: 'neutral', text: r.status === 'PAUSED' ? 'Paused' : 'Live' }
}

export function QueueRail({
  rows,
  activeId,
  onOpen,
}: {
  rows: QueueRow[]
  activeId: string | undefined
  onOpen: (id: string) => void
}) {
  const [tab, setTab] = useState<QueueGroup>('to_review')
  const [query, setQuery] = useState('')

  // Opening a case by URL (e.g. "Report" from New sale) shows the tab it lives in.
  const activeGroup = rows.find((r) => r.session_id === activeId)?.group
  useEffect(() => {
    if (activeGroup) setTab(activeGroup)
  }, [activeGroup])

  const counts = useMemo(() => {
    const c: Record<QueueGroup, number> = { to_review: 0, in_sale: 0, decided: 0 }
    rows.forEach((r) => (c[r.group] += 1))
    return c
  }, [rows])

  const shown = useMemo(() => {
    const needle = query.trim().toLowerCase()
    const list = rows.filter(
      (r) =>
        r.group === tab &&
        (!needle || `${r.case_no} ${r.customer} ${r.product}`.toLowerCase().includes(needle)),
    )
    const t = (r: QueueRow) => new Date(r.updated_at).getTime()
    return list.sort((a, b) =>
      tab === 'to_review'
        ? (URGENCY[a.status] ?? 9) - (URGENCY[b.status] ?? 9) || t(b) - t(a)
        : t(b) - t(a),
    )
  }, [rows, tab, query])

  return (
    <nav className="card queue" aria-label="Cases">
      <div className="queue-tabs" role="tablist">
        {TABS.map((t) => (
          <button key={t.key} role="tab" aria-selected={tab === t.key} className={tab === t.key ? 'on' : ''} onClick={() => setTab(t.key)}>
            {t.label}
            <span className="count">{counts[t.key]}</span>
          </button>
        ))}
      </div>
      <input
        className="queue-search"
        type="search"
        placeholder="Search case, customer, policy"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        aria-label="Search cases"
      />
      <div className="queue-list">
        {rows.length === 0 && (
          <div className="muted small" style={{ padding: 12 }}>
            No cases yet. <Link to="/">Start a sale</Link>.
          </div>
        )}
        {rows.length > 0 && shown.length === 0 && (
          <div className="muted small" style={{ padding: 12 }}>
            {query ? 'No matching cases.' : tab === 'to_review' ? 'All caught up — nothing to review.' : 'Nothing here.'}
          </div>
        )}
        {shown.map((r) => {
          const c = chip(r)
          return (
            <button
              key={r.session_id}
              className={`queue-item ${r.session_id === activeId ? 'active' : ''}`}
              onClick={() => onOpen(r.session_id)}
            >
              <div className="row" style={{ gap: 6 }}>
                <strong className="mono">{r.case_no}</strong>
                {r.fast_track && <span title="Fast-track eligible">⚡</span>}
                <span className="spacer" />
                <Pill tone={c.tone}>{c.text}</Pill>
              </div>
              <div className="small queue-name">{r.customer}</div>
              <div className="muted small">
                {r.product} · {r.language} · {r.points}
              </div>
              <div className="faint small">{ago(r.updated_at)}</div>
            </button>
          )
        })}
      </div>
    </nav>
  )
}
