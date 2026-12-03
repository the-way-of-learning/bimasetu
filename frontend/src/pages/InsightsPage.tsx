/**
 * Insights (bonus) — compliance, underwriting and training teams ask in plain language,
 * e.g. "Which points did Executives in Tamil Nadu miss most this month?". Aggregation is done
 * in backend code; the AI phrases the answer and picks the chart.
 */
import { useState } from 'react'
import { api } from '../api/client'
import type { InsightAnswer } from '../api/types'
import { BarChart, ClauseTag, ErrorBanner, Pill } from '../components/ui'

const EXAMPLES = [
  'Which points did Executives in Tamil Nadu miss most this month?',
  'Show wrong-promise trends by point',
  'Which points are missed most across all regions?',
  'Which points did Executives in Uttar Pradesh miss most?',
]

export function InsightsPage() {
  const [q, setQ] = useState(EXAMPLES[0])
  const [ans, setAns] = useState<InsightAnswer | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const ask = async (question: string) => {
    setQ(question)
    setBusy(true)
    setError(null)
    try {
      setAns(await api.insights(question))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="page">
      <div className="page-title">
        <h1>Missed-points insights</h1>
        <span className="muted">For underwriting, compliance and training teams</span>
      </div>
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault()
          if (q.trim()) void ask(q.trim())
        }}
      >
        <input style={{ flex: 1 }} value={q} onChange={(e) => setQ(e.target.value)} aria-label="Question" />
        <button className="btn primary" disabled={busy}>
          {busy ? 'Thinking…' : 'Ask'}
        </button>
      </form>
      <div className="chips" style={{ margin: '12px 0 20px' }}>
        {EXAMPLES.map((e) => (
          <button key={e} className="chip" onClick={() => void ask(e)}>
            {e}
          </button>
        ))}
      </div>
      <ErrorBanner message={error} />
      {ans && (
        <div className="grid-2">
          <section className="card">
            <div className="row" style={{ marginBottom: 8 }}>
              <h2 style={{ margin: 0 }}>Answer</h2>
              <Pill tone="ai">{ans.provider}</Pill>
            </div>
            <p>{ans.answer}</p>
            <ul>
              {ans.highlights.map((h) => (
                <li key={h}>{h}</li>
              ))}
            </ul>
            <div className="row wrap">
              {ans.clause_ids.map((c) => (
                <ClauseTag key={c} id={c} />
              ))}
            </div>
            <p className="faint small">Data: one month of synthetic history plus live demo sessions.</p>
          </section>
          <section className="card">
            <h2>{ans.chart_title || 'Chart'}</h2>
            <BarChart data={ans.chart} />
          </section>
        </div>
      )}
    </main>
  )
}
