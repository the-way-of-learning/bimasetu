/**
 * Recent sales — bounded, grouped and searchable, at the bottom of the New-sale screen.
 *
 *   tabs     All · In progress · With customer · Sealed   (counts from the server)
 *   search   name, case number or phone
 *   list     one compact row per sale, 6 per page, ‹ › pager
 *   delete   only for unfinished sales (LIVE / PAUSED), with an inline confirm. Submitted sales
 *            are part of the customer's and the insurer's record, so the server refuses (409)
 *            and the row shows a lock instead of a bin.
 */
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { RecentGroup, RecentPage, RecentRow } from '../../api/types'
import { Pill, type Tone } from '../ui'

const PAGE = 6
const TABS: { key: RecentGroup; label: string }[] = [
  { key: 'all', label: 'All' },
  { key: 'in_progress', label: 'In progress' },
  { key: 'with_customer', label: 'With customer' },
  { key: 'done', label: 'Sealed' },
]
const STATUS: Record<string, { tone: Tone; text: string }> = {
  LIVE: { tone: 'info', text: 'Live' },
  PAUSED: { tone: 'neutral', text: 'Paused' },
  SUBMITTED: { tone: 'ai', text: 'Awaiting customer' },
  CALLBACK_OPEN: { tone: 'warn', text: 'Question raised' },
  CONFIRMED: { tone: 'ok', text: 'Sealed' },
}

export function ago(iso: string) {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000)
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  const d = Math.floor(s / 86400)
  return d === 1 ? 'yesterday' : d < 7 ? `${d} days ago` : new Date(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
}

export function RecentSales() {
  const [group, setGroup] = useState<RecentGroup>('all')
  const [query, setQuery] = useState('')
  const [q, setQ] = useState('')
  const [offset, setOffset] = useState(0)
  const [page, setPage] = useState<RecentPage | null>(null)
  const [confirming, setConfirming] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  // Debounce the search box.
  useEffect(() => {
    const t = window.setTimeout(() => {
      setQ(query.trim())
      setOffset(0)
    }, 250)
    return () => window.clearTimeout(t)
  }, [query])

  const load = useCallback(() => {
    api
      .recent({ group, q, offset, limit: PAGE })
      .then((p) => {
        // Deleting the last row of a page: step back a page.
        if (p.items.length === 0 && offset > 0) setOffset(Math.max(0, offset - PAGE))
        else setPage(p)
      })
      .catch((e: Error) => setError(e.message))
  }, [group, q, offset])

  useEffect(load, [load])

  const remove = async (row: RecentRow) => {
    setError(null)
    try {
      await api.deleteSession(row.session_id)
      setConfirming(null)
      load()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  if (!page || (page.counts.all === 0 && !q)) return null
  const from = page.total ? offset + 1 : 0
  const to = Math.min(offset + PAGE, page.total)

  return (
    <section className="card recent" style={{ marginTop: 28 }}>
      <div className="row wrap recent-head">
        <h3 className="step" style={{ margin: 0 }}>
          Recent sales
        </h3>
        <span className="spacer" />
        <input
          className="recent-search"
          type="search"
          placeholder="Search name, case or phone"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label="Search recent sales"
        />
      </div>
      <div className="recent-tabs" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.key}
            role="tab"
            aria-selected={group === t.key}
            className={group === t.key ? 'on' : ''}
            onClick={() => {
              setGroup(t.key)
              setOffset(0)
              setConfirming(null)
            }}
          >
            {t.label} <span className="count">{page.counts[t.key]}</span>
          </button>
        ))}
      </div>
      {error && <div className="banner err">{error}</div>}

      {page.items.length === 0 ? (
        <div className="muted small recent-empty">{q ? `No sales match “${q}”.` : 'Nothing here.'}</div>
      ) : (
        <ul className="recent-list">
          {page.items.map((r) => {
            const st = STATUS[r.status] ?? { tone: 'neutral' as Tone, text: r.status }
            return (
              <li key={r.session_id} className={`recent-row ${confirming === r.session_id ? 'confirming' : ''}`}>
                {confirming === r.session_id ? (
                  <>
                    <span className="small">
                      Delete <strong className="mono">{r.case_no}</strong> ({r.customer}) and all its recordings? This
                      cannot be undone.
                    </span>
                    <span className="spacer" />
                    <button className="btn sm bad" onClick={() => remove(r)}>
                      Delete
                    </button>
                    <button className="btn sm ghost" onClick={() => setConfirming(null)}>
                      Cancel
                    </button>
                  </>
                ) : (
                  <>
                    <div className="recent-main">
                      <div className="row" style={{ gap: 8 }}>
                        <span className="mono small faint">{r.case_no}</span>
                        <strong className="recent-name">{r.customer}</strong>
                      </div>
                      <div className="muted small">
                        {r.product} · {r.points} points · {ago(r.created_at)}
                      </div>
                    </div>
                    <Pill tone={st.tone}>{st.text}</Pill>
                    <div className="recent-actions">
                      <Link className="btn sm" to={`/session/${r.session_id}`}>
                        Open
                      </Link>
                      {r.submitted && (
                        <Link className="btn sm ghost" to={`/underwriter/${r.session_id}`}>
                          Report
                        </Link>
                      )}
                      {r.deletable ? (
                        <button
                          className="btn ghost icon-btn recent-del"
                          onClick={() => setConfirming(r.session_id)}
                          aria-label={`Delete ${r.case_no}`}
                          title="Delete this unfinished sale and its recordings"
                        >
                          🗑
                        </button>
                      ) : (
                        <span
                          className="icon-btn recent-lock"
                          title="Submitted sales are part of the customer's and the insurer's record and cannot be deleted"
                          aria-label="Cannot be deleted"
                        >
                          🔒
                        </span>
                      )}
                    </div>
                  </>
                )}
              </li>
            )
          })}
        </ul>
      )}

      {page.total > PAGE && (
        <div className="row recent-pager">
          <span className="muted small">
            {from}–{to} of {page.total}
          </span>
          <span className="spacer" />
          <button className="btn icon-btn" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))} aria-label="Newer">
            ‹
          </button>
          <button className="btn icon-btn" disabled={to >= page.total} onClick={() => setOffset(offset + PAGE)} aria-label="Older">
            ›
          </button>
        </div>
      )}
    </section>
  )
}
