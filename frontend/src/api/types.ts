/**
 * API types — mirror of backend/app/domain/models.py and the snapshot/report payloads.
 * Keep in sync when the backend models change (see AGENTS.md §5).
 */

export type Speaker = 'EXECUTIVE' | 'CUSTOMER' | 'UNKNOWN'
export type PointStatus = 'NOT_EXPLAINED' | 'EXPLAINED' | 'SAID_WRONGLY'
export type AlertKind = 'WRONG_PROMISE' | 'FORM_MISMATCH'
export type SessionStatus = 'LIVE' | 'PAUSED' | 'SUBMITTED' | 'CALLBACK_OPEN' | 'CONFIRMED'
export type Decision = 'PENDING' | 'ACCEPTED' | 'REQUIREMENT_RAISED'

export interface Party {
  name: string
  city: string
  state: string
  language: string
  speech_style: string
  phone: string
}

export interface Segment {
  id: string
  speaker: Speaker
  original: string
  english: string
  language: string
  offset_ms: number
  clip_id: string | null
  latency_ms: number | null
  source: 'audio' | 'text'
}

export interface Evidence {
  segment_id: string
  quote: string
  english: string
  offset_ms: number
  clip_id: string | null
}

export interface PointState {
  point_id: string
  clause_id: string
  label: string
  status: PointStatus
  corrected: boolean
  acknowledged: boolean
  /** In-sale: the customer said they understood this point right after it was explained. */
  understood: boolean
  understood_evidence: Evidence | null
  evidence: Evidence[]
}

export interface Alert {
  id: string
  kind: AlertKind
  point_id: string | null
  clause_id: string
  message: string
  hint: string
  evidence: Evidence | null
  field: string | null
  form_value: string | null
  spoken_value: string | null
  resolved: boolean
  resolution: string | null
}

export interface CallbackCase {
  id: string
  question: string
  created_at: string
  answer: string | null
  resolved_at: string | null
}

export interface Metrics {
  latencies_ms: number[]
  assistant_latencies_ms: number[]
  cost_inr: number
  background: string
}

/** One turn of the "what are you looking for?" conversation. */
export interface NeedsLine {
  speaker: Speaker
  original: string
  english: string
}

/** The customer's needs, recorded before any policy is chosen (testament for the selection). */
export interface NeedsDiscovery {
  id: string
  consent_at: string
  recorded_at: string
  clip_id: string | null
  clip_sha256: string | null
  seconds: number
  speech_style: string
  transcript: NeedsLine[]
  summary: string
  summary_local: string
  /** Need-type keys (see /api/need-types), never a product. */
  looking_for: string[]
  key_facts: string[]
}

export interface Session {
  id: string
  case_no: string
  created_at: string
  product_id: string
  scenario_id: string | null
  executive: Party
  customer: Party
  proposal_form: Record<string, string>
  consent_at: string | null
  needs: NeedsDiscovery | null
  selection_reason: string
  status: SessionStatus
  points: PointState[]
  alerts: Alert[]
  transcript: Segment[]
  /** Point the Executive tapped the mic on and is explaining now (analyzer hint only). */
  focus_point_id: string | null
  form_history: { at: string; field: string; old: string; new: string; by: string }[]
  metrics: Metrics
  submitted_at: string | null
  callbacks: CallbackCase[]
  decision: Decision
  trust_record: { sha256: string; sealed_at: string } | null
  confirmations: Confirmation[]
  recording_folder: string | null
  recording_ms: number
  recording_sha256: string | null
}

/** Customer acknowledgement; `mode: 'voice'` carries their own recorded voice note. */
export interface Confirmation {
  channel: string
  confirmed: boolean
  at: string
  mode: 'voice' | 'tap'
  voice_clip_id: string | null
  voice_sha256: string | null
  voice_seconds: number | null
  transcript: string | null
  english: string | null
}

export interface LockItem {
  kind: 'POINT' | AlertKind
  ref: string
  clause_id: string
  label: string
}

export interface LockState {
  locked: boolean
  open_items: LockItem[]
  done: number
  total: number
}

export interface LatencySummary {
  last_ms: number | null
  p50_ms: number | null
  p95_ms: number | null
  count: number
  assistant_last_ms: number | null
  assistant_p50_ms: number | null
}

export interface ProductBrief {
  id: string
  name: string
  version: string
  headline: string
  insurer: string
  /** Approved wording per must-explain point (only on the live snapshot). */
  points?: { point_id: string; clause_id: string; title: string; rule: string }[]
}

/** Full state pushed over the live WebSocket after every change. */
export interface Snapshot {
  session: Session
  lock: LockState
  latency: LatencySummary
  product: ProductBrief
  customer_link: string | null
  recording: { folder: string | null; duration_ms: number; has_conversation: boolean }
  provider: { name: string; assistant_mode: 'audio' | 'text' }
}

export interface Meta {
  provider: string
  models: Record<string, string>
  assistant_mode: 'audio' | 'text'
  note: string
}

export interface ScriptLine {
  speaker: Speaker
  original: string
  english: string
}

export interface Scenario {
  scenario_id: string
  title: string
  subtitle: string
  product_id: string
  background: string
  executive: Party
  customer: Party
  proposal_form: Record<string, string>
  script: ScriptLine[]
  customer_question_example: string
}

export interface ProposalField {
  key: string
  label: string
  default: string
  options: string[]
}

export interface ProductListItem {
  product_id: string
  product_name: string
  version: string
  headline: string
  insurer_name: string
  category: string
  product_type: string
  /** Need type this product serves (deterministic, from the policy file). */
  need_type: string
  overview: string[]
  points: number
  checklist: { clause_id: string; label: string }[]
  proposal_fields: ProposalField[]
}

export interface ReportRow {
  point_id: string
  label: string
  clause_id: string
  clause_title: string
  status: PointStatus
  corrected: boolean
  acknowledged: boolean
  at: string | null
  quote: string | null
  english: string | null
  clip_id: string | null
  wrong_quote: string | null
  wrong_english: string | null
}

export interface ReportMismatch {
  field: string
  clause_id: string
  form_value: string
  spoken_value: string
  quote: string | null
  english: string | null
  at: string | null
  resolved: boolean
  resolution: string | null
  current_form_value: string
}

export interface UnderwriterReport {
  case_no: string
  session_id: string
  product: { id: string; name: string; version: string; headline: string; insurer: string }
  customer: Party
  executive: Party
  consent_at: string | null
  duration: string
  status: SessionStatus
  decision: Decision
  decision_note: string | null
  points_done: number
  points_total: number
  corrections: number
  mismatches_fixed: number
  locked: boolean
  rows: ReportRow[]
  mismatches: ReportMismatch[]
  proposal_form: Record<string, string>
  confirmation: { channel: string; confirmed: boolean; at: string } | null
  callbacks: CallbackCase[]
  latency: LatencySummary
  cost_inr: number
  background: string
  fast_track: boolean
  trust_record: { sha256: string; sealed_at: string; payload: Record<string, unknown> } | null
  recording: { folder: string | null; duration: string; sha256: string | null }
  customer_voice: Confirmation | null
  needs:
    | (NeedsDiscovery & {
        looking_for_labels: string[]
        product_need: string
        product_need_label: string
        matches: boolean | null
      })
    | null
  selection_reason: string
  english_summary: string
  checks: { label: string; ok: boolean }[]
}

export type QueueGroup = 'to_review' | 'in_sale' | 'decided'

export interface QueueRow {
  session_id: string
  case_no: string
  group: QueueGroup
  created_at: string
  updated_at: string
  decision_note: string | null
  customer: string
  language: string
  points: string
  status: SessionStatus
  decision: Decision
  label: string
  fast_track: boolean
  product: string
}

export interface CustomerSummary {
  lang: string
  available_langs: string[]
  insurer: string
  product_name: string
  case_no: string
  overview: string[]
  greeting: string
  items: { point_id: string | null; clause_id: string; text: string; clip_id: string | null; acknowledged: boolean }[]
  strings: Record<
    | 'greeting'
    | 'question'
    | 'yes'
    | 'ask'
    | 'declared'
    | 'sealed'
    | 'callback'
    | 'overview_title'
    | 'say_prompt'
    | 'record'
    | 'stop'
    | 'send'
    | 'rerecord'
    | 'tap_confirm'
    | 'voice_note',
    string
  >
  status: SessionStatus
  callbacks: CallbackCase[]
  confirmations: Confirmation[]
  trust_record: { sha256: string; sealed_at: string } | null
}

export interface Telemetry {
  latency: LatencySummary
  cost_inr: number
  background: string
}

export interface InsightAnswer {
  question: string
  answer: string
  highlights: string[]
  chart_title: string
  chart: { label: string; value: number }[]
  clause_ids: string[]
  provider: string
}

export type RecentGroup = 'all' | 'in_progress' | 'with_customer' | 'done'

/** One row of the paged recent-sales list on the New-sale screen. */
export interface RecentRow {
  session_id: string
  case_no: string
  created_at: string
  customer: string
  phone: string
  product: string
  status: SessionStatus
  decision: Decision
  points: string
  submitted: boolean
  has_needs: boolean
  /** Only unfinished (LIVE / PAUSED) sales can be deleted; the server enforces it. */
  deletable: boolean
}

export interface RecentPage {
  items: RecentRow[]
  total: number
  counts: Record<RecentGroup, number>
}
