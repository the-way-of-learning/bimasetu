/**
 * New sale — the Executive's start screen.
 *
 *   1 · Customer details         (who is buying, which language they speak)
 *   2 · Choose the policy
 *         a. Record what the customer is looking for (consent → mic → AI transcript + summary)
 *         b. Recommend a policy from the carousel of every approved policy
 *   3 · Proposal form            (fields declared by the chosen policy)
 *   4 · Consent → [Witness]      (consent is also enforced by the backend)
 *   Recent sales                 (paged, grouped, delete unfinished drafts)
 *
 * The Executive never picks a policy blind: the carousel unlocks only after the customer's needs
 * are recorded, and that recording (with the Executive's reason) goes to the underwriter and into
 * the sealed Trust Record. The AI summarises what the customer said; it never suggests a product.
 */
import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import type { NeedsDiscovery, ProductListItem } from '../api/types'
import { NeedsCard } from '../components/setup/NeedsCard'
import { PolicyCarousel } from '../components/setup/PolicyCarousel'
import { RecentSales } from '../components/setup/RecentSales'
import { mmss } from '../components/Recorder'
import { ClauseTag, ErrorBanner, Pill } from '../components/ui'

/** What the customer speaks -> which language their summary is written in. */
const LANGUAGES = [
  { speech: 'Hinglish', lang: 'hi', label: 'Hinglish (Hindi + English)' },
  { speech: 'Hindi', lang: 'hi', label: 'Hindi' },
  { speech: 'Tanglish', lang: 'ta', label: 'Tanglish (Tamil + English)' },
  { speech: 'Tamil', lang: 'ta', label: 'Tamil' },
  { speech: 'English', lang: 'en', label: 'English' },
]
const SUMMARY_LANG: Record<string, string> = { hi: 'Hindi', ta: 'Tamil', en: 'English' }
const STATES = [
  'Uttar Pradesh', 'Tamil Nadu', 'Maharashtra', 'Karnataka', 'West Bengal', 'Bihar', 'Rajasthan',
  'Madhya Pradesh', 'Gujarat', 'Kerala', 'Telangana', 'Andhra Pradesh', 'Delhi', 'Punjab', 'Odisha',
]
const EXEC_KEY = 'bimasetu_executive_name'

interface CustomerDraft {
  name: string
  phone: string
  city: string
  state: string
  speech: string
}

export function SetupPage() {
  const navigate = useNavigate()
  const [products, setProducts] = useState<ProductListItem[]>([])
  const [needTypes, setNeedTypes] = useState<Record<string, string>>({})
  const [productId, setProductId] = useState('')
  const [executive, setExecutive] = useState(() => localStorage.getItem(EXEC_KEY) ?? '')
  const [customer, setCustomer] = useState<CustomerDraft>({ name: '', phone: '', city: '', state: '', speech: 'Hinglish' })
  const [needs, setNeeds] = useState<NeedsDiscovery | null>(null)
  const [reason, setReason] = useState('')
  const [form, setForm] = useState<Record<string, string>>({})
  const [consent, setConsent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([api.products(), api.needTypes()])
      .then(([p, n]) => {
        setProducts(p)
        setNeedTypes(n)
      })
      .catch((e: Error) => setError(`Cannot reach the server: ${e.message}`))
  }, [])

  const product = useMemo(() => products.find((p) => p.product_id === productId), [products, productId])
  const language = LANGUAGES.find((l) => l.speech === customer.speech) ?? LANGUAGES[0]
  const lookingFor = needs?.looking_for ?? []
  // The customer named a need type and this policy serves a different one: the Executive must say why.
  const offNeed = !!product && lookingFor.length > 0 && !lookingFor.includes(product.need_type)

  const choosePolicy = (p: ProductListItem) => {
    setProductId(p.product_id)
    // Keep values the Executive already typed for fields both policies share.
    setForm((prev) => Object.fromEntries(p.proposal_fields.map((f) => [f.key, prev[f.key] ?? f.default])))
  }

  const onNeeds = (n: NeedsDiscovery | null) => {
    setNeeds(n)
    if (!n) setProductId('') // re-recording the needs re-opens the policy choice
  }

  const missing = [
    !executive.trim() && 'your name',
    !customer.name.trim() && 'customer name',
    !customer.phone.trim() && 'mobile number',
    !needs && "record the customer's needs",
    !product && 'recommend a policy',
    offNeed && !reason.trim() && 'reason for this policy',
  ].filter(Boolean) as string[]
  const ready = missing.length === 0 && consent

  const witness = async () => {
    if (!product || !needs || !ready) return
    setBusy(true)
    setError(null)
    localStorage.setItem(EXEC_KEY, executive.trim())
    try {
      const snap = await api.createSession({
        product_id: product.product_id,
        consent,
        executive: { name: executive.trim(), city: customer.city, state: customer.state },
        customer: {
          name: customer.name.trim(),
          phone: customer.phone.trim(),
          city: customer.city.trim(),
          state: customer.state.trim(),
          language: language.lang,
          speech_style: language.speech,
        },
        proposal_form: form,
        needs_id: needs.id,
        selection_reason: reason.trim() || undefined,
      })
      navigate(`/session/${snap.session.id}`)
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }

  const set = (k: keyof CustomerDraft) => (e: { target: { value: string } }) =>
    setCustomer((c) => ({ ...c, [k]: e.target.value }))

  return (
    <main className="page">
      <div className="page-title">
        <h1>New sale</h1>
      </div>
      <ErrorBanner message={error} />

      <div className="setup-layout">
        <div className="stack" style={{ gap: 20 }}>
          {/* 1 · Customer */}
          <section className="card">
            <h3 className="step">1 · Customer details</h3>
            <div className="form-grid">
              <label className="field">
                Your name (Executive) *
                <input value={executive} onChange={(e) => setExecutive(e.target.value)} placeholder="e.g. Amit Sharma" />
              </label>
              <label className="field">
                Customer full name *
                <input value={customer.name} onChange={set('name')} placeholder="e.g. Sunita Verma" autoComplete="off" />
              </label>
              <label className="field">
                Mobile (WhatsApp) *
                <input value={customer.phone} onChange={set('phone')} placeholder="+91 98xxx xxxxx" inputMode="tel" />
              </label>
              <label className="field">
                Language the customer speaks
                <select value={customer.speech} onChange={set('speech')}>
                  {LANGUAGES.map((l) => (
                    <option key={l.speech} value={l.speech}>
                      {l.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                City / town
                <input value={customer.city} onChange={set('city')} placeholder="e.g. Kanpur" />
              </label>
              <label className="field">
                State
                <input value={customer.state} onChange={set('state')} list="states" placeholder="e.g. Uttar Pradesh" />
                <datalist id="states">
                  {STATES.map((s) => (
                    <option key={s} value={s} />
                  ))}
                </datalist>
              </label>
            </div>
          </section>

          {/* 2 · Policy, chosen from what the customer asked for */}
          <section className="card">
            <h3 className="step">2 · Choose the policy</h3>
            <p className="muted small" style={{ marginTop: -4 }}>
              First record what the customer is looking for. That recording is the proof behind the policy you
              recommend — the underwriter hears it and it is sealed in the Trust Record.
            </p>

            <div className="substep">
              <div className={`substep-num ${needs ? 'done' : ''}`}>{needs ? '✓' : 'a'}</div>
              <div className="substep-body">
                <h4>What is the customer looking for?</h4>
                <NeedsCard
                  customerName={customer.name}
                  executiveName={executive}
                  speechStyle={language.speech}
                  language={language.lang}
                  needTypes={needTypes}
                  needs={needs}
                  onNeeds={onNeeds}
                />
              </div>
            </div>

            <div className="substep">
              <div className={`substep-num ${product ? 'done' : ''}`}>{product ? '✓' : 'b'}</div>
              <div className="substep-body">
                <h4>Recommend a policy</h4>
                {!needs && (
                  <p className="muted small" style={{ marginTop: 0 }}>
                    Unlocks after the customer's needs are recorded.
                  </p>
                )}
                <PolicyCarousel
                  products={products}
                  needTypes={needTypes}
                  lookingFor={lookingFor}
                  selectedId={productId}
                  disabled={!needs}
                  onSelect={choosePolicy}
                />
                {product && (
                  <div className={`reason-box ${offNeed ? 'warn' : ''}`}>
                    {offNeed && (
                      <div className="small reason-warn">
                        ⚠ The customer asked for{' '}
                        <strong>{lookingFor.map((k) => needTypes[k] ?? k).join(', ').toLowerCase()}</strong>; this is{' '}
                        <strong>{(needTypes[product.need_type] ?? product.need_type).toLowerCase()}</strong>. Say why —
                        the underwriter will see it.
                      </div>
                    )}
                    <label className="field">
                      Why this policy? {offNeed ? '*' : '(optional)'}
                      <input
                        value={reason}
                        maxLength={500}
                        onChange={(e) => setReason(e.target.value)}
                        placeholder="e.g. Wants ₹5 lakh cover for wife and two children within ₹15k a year"
                      />
                    </label>
                  </div>
                )}
              </div>
            </div>
          </section>

          {/* 3 · Proposal form */}
          <section className="card">
            <h3 className="step">3 · Proposal form</h3>
            {!product ? (
              <p className="muted small">Recommend a policy to see its proposal form.</p>
            ) : (
              <>
                <p className="muted small" style={{ marginTop: 0 }}>
                  {product.product_name}: BimaSetu compares what it hears with this form and flags any mismatch before
                  submission.
                </p>
                <div className="form-grid">
                  {product.proposal_fields.map((f) => (
                    <label className="field" key={f.key}>
                      {f.label}
                      {f.options.length ? (
                        <select value={form[f.key] ?? ''} onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}>
                          {f.options.map((o) => (
                            <option key={o}>{o}</option>
                          ))}
                        </select>
                      ) : (
                        <input value={form[f.key] ?? ''} onChange={(e) => setForm({ ...form, [f.key]: e.target.value })} />
                      )}
                    </label>
                  ))}
                </div>
              </>
            )}
          </section>

          {/* 4 · Consent */}
          <section className="card">
            <h3 className="step">4 · Consent</h3>
            <label className="toggle">
              <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
              <span>
                <strong>The customer agrees to this sale conversation being recorded</strong>
                <div className="muted small">
                  The recording is used only to check that every policy point is explained, and to create one sealed
                  record that the customer also receives.
                </div>
              </span>
            </label>
            <div className="row wrap" style={{ marginTop: 14 }}>
              {missing.length > 0 && <span className="muted small">Still needed: {missing.join(', ')}</span>}
              <div className="spacer" />
              <button className="btn primary witness-btn" disabled={!ready || busy} onClick={witness}>
                {busy ? 'Starting…' : '● Witness'}
              </button>
            </div>
          </section>
        </div>

        {/* Live summary */}
        <aside className="card summary-card" aria-live="polite">
          <h3>Customer & policy</h3>
          <dl className="kv">
            <dt>Executive</dt>
            <dd>{executive.trim() || '—'}</dd>
            <dt>Customer</dt>
            <dd>{customer.name.trim() || '—'}</dd>
            <dt>Mobile</dt>
            <dd>{customer.phone.trim() || '—'}</dd>
            <dt>Location</dt>
            <dd>{[customer.city, customer.state].filter((x) => x.trim()).join(', ') || '—'}</dd>
            <dt>Speaks</dt>
            <dd>
              <Pill tone="ai">{language.speech} → EN</Pill>
            </dd>
            <dt>Summary in</dt>
            <dd>{SUMMARY_LANG[language.lang]}</dd>
            <dt>Needs</dt>
            <dd>
              {needs ? (
                <>
                  ✓ Recorded {mmss(Math.round(needs.seconds) * 1000)}
                  {lookingFor.length > 0 && (
                    <div className="muted small">{lookingFor.map((k) => needTypes[k] ?? k).join(', ')}</div>
                  )}
                </>
              ) : (
                <span className="faint">Not recorded</span>
              )}
            </dd>
            <dt>Policy</dt>
            <dd>{product ? product.product_name : <span className="faint">Not chosen</span>}</dd>
            <dt>Cover</dt>
            <dd>{product?.headline ?? '—'}</dd>
            <dt>Insurer</dt>
            <dd>{product?.insurer_name ?? '—'}</dd>
          </dl>
          {product && (
            <>
              <h3 style={{ marginTop: 16 }}>Must-explain points ({product.points})</h3>
              <ul className="plain-list">
                {product.checklist.map((c) => (
                  <li key={c.clause_id}>
                    <ClauseTag id={c.clause_id} /> {c.label}
                  </li>
                ))}
              </ul>
            </>
          )}
        </aside>
      </div>

      <RecentSales />
    </main>
  )
}
