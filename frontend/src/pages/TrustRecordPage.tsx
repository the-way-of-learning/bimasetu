/**
 * Sealed Trust Record — one SHA-256 fingerprint over the canonical record of the sale.
 * The customer and the insurer hold the identical copy; the backend re-verifies the hash on
 * every read ("valid"). Used later for underwriting, complaints, ombudsman cases and claims.
 */
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { ErrorBanner, Pill, fmtMs } from '../components/ui'

type RecordResponse = Awaited<ReturnType<typeof api.record>>

export function TrustRecordPage() {
  const { id } = useParams()
  const [data, setData] = useState<RecordResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [showJson, setShowJson] = useState(false)

  useEffect(() => {
    if (id) api.record(id).then(setData).catch((e: Error) => setError(e.message))
  }, [id])

  if (!data) {
    return (
      <main className="page">
        <ErrorBanner message={error} />
        {!error && <div className="empty">Loading…</div>}
      </main>
    )
  }
  const { record, valid, report: r } = data
  const transcript = (record.payload.transcript as unknown[]) ?? []
  return (
    <main className="page">
      <div className="page-title">
        <h1>🔏 Trust Record</h1>
        <Pill tone={valid ? 'ok' : 'bad'}>{valid ? '✓ Fingerprint verified' : '✕ Fingerprint mismatch'}</Pill>
      </div>
      <div className="grid-2">
        <section className="card">
          <h3>Seal</h3>
          <dl className="kv">
            <dt>SHA-256</dt>
            <dd className="mono hash">{record.sha256}</dd>
            <dt>Sealed at</dt>
            <dd>{new Date(record.sealed_at).toLocaleString('en-IN')}</dd>
            <dt>Case</dt>
            <dd>
              {r.case_no} · {r.product.name} v{r.product.version}
            </dd>
            <dt>Parties</dt>
            <dd>
              {r.executive.name} (Executive) · {r.customer.name} (Customer)
            </dd>
            <dt>Transcript</dt>
            <dd>{transcript.length} utterances, original words + English + audio fingerprints</dd>
          </dl>
        </section>
        <section className="card">
          <h3>Outcome</h3>
          <div className="row wrap" style={{ marginBottom: 10 }}>
            <Pill tone="ok">
              {r.points_done}/{r.points_total} points ✓
            </Pill>
            <Pill tone="info">{r.corrections} corrections</Pill>
            <Pill tone="warn">{r.mismatches_fixed} mismatch fixed</Pill>
            <Pill tone="ok">Customer confirmed</Pill>
          </div>
          <div className="small muted">
            Sentence-to-tick latency p50 {fmtMs(r.latency.p50_ms)} · p95 {fmtMs(r.latency.p95_ms)} · AI cost ₹
            {r.cost_inr.toFixed(2)}
          </div>
          <div className="row wrap" style={{ marginTop: 12 }}>
            <Link className="btn sm" to={`/underwriter/${r.session_id}`}>
              Underwriter copy
            </Link>
            <a className="btn sm" href={`/verify/${r.session_id}`} target="_blank" rel="noreferrer">
              Customer copy ↗
            </a>
            <button className="btn sm ghost" onClick={() => setShowJson((v) => !v)}>
              {showJson ? 'Hide' : 'Show'} canonical JSON
            </button>
          </div>
        </section>
      </div>
      {showJson && (
        <pre className="card mono small" style={{ marginTop: 16, overflow: 'auto', maxHeight: 480 }}>
          {JSON.stringify(record.payload, null, 2)}
        </pre>
      )}
    </main>
  )
}
