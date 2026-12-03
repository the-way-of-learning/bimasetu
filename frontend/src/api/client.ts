/**
 * Typed REST client for the FastAPI backend. All calls go through `request`, which turns
 * non-2xx responses into ApiError (status + parsed body) so pages can react, e.g. to
 * 423 Locked from the server-enforced submission lock.
 */
import type {
  CustomerSummary,
  Party,
  Decision,
  InsightAnswer,
  Meta,
  NeedsDiscovery,
  RecentGroup,
  RecentPage,
  ProductListItem,
  QueueRow,
  Scenario,
  Snapshot,
  Speaker,
  Telemetry,
  UnderwriterReport,
} from './types'

export class ApiError extends Error {
  status: number
  body: unknown
  constructor(status: number, body: unknown) {
    const detail = (body as { detail?: unknown })?.detail
    super(typeof detail === 'string' ? detail : `Request failed (${status})`)
    this.status = status
    this.body = body
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
  })
  const text = await res.text()
  const body = text ? JSON.parse(text) : null
  if (!res.ok) throw new ApiError(res.status, body)
  return body as T
}

const post = <T>(path: string, data?: unknown) =>
  request<T>(path, { method: 'POST', body: data === undefined ? undefined : JSON.stringify(data) })

export const api = {
  meta: () => request<Meta>('/api/meta'),
  products: () => request<ProductListItem[]>('/api/products'),
  scenarios: () => request<Scenario[]>('/api/scenarios'),

  createSession: (data: {
    product_id: string
    consent: boolean
    executive: Partial<Party>
    customer: Partial<Party>
    proposal_form: Record<string, string>
    needs_id?: string
    selection_reason?: string
  }) => post<Snapshot>('/api/sessions', data),
  recent: (p: { group: RecentGroup; q: string; offset: number; limit: number }) =>
    request<RecentPage>(
      `/api/sessions/recent?${new URLSearchParams({
        group: p.group,
        q: p.q,
        offset: String(p.offset),
        limit: String(p.limit),
      })}`,
    ),
  deleteSession: (id: string) => request<null>(`/api/sessions/${id}`, { method: 'DELETE' }),

  needTypes: () => request<Record<string, string>>('/api/need-types'),
  /** "What are you looking for?" recording, before a policy is chosen: raw PCM16 mono 16 kHz. */
  recordNeeds: (
    pcm: ArrayBuffer,
    q: { consent: boolean; customer: string; executive: string; speech_style: string; language: string },
  ) =>
    request<NeedsDiscovery>(
      `/api/needs?${new URLSearchParams({ ...q, consent: String(q.consent) })}`,
      { method: 'POST', body: pcm, headers: { 'Content-Type': 'application/octet-stream' } },
    ),
  discardNeeds: (id: string) => request<null>(`/api/needs/${id}`, { method: 'DELETE' }),
  session: (id: string) => request<Snapshot>(`/api/sessions/${id}`),
  sessions: () => request<Snapshot[]>('/api/sessions'),
  utterance: (id: string, speaker: Speaker, text: string) =>
    post<Snapshot>(`/api/sessions/${id}/utterances`, { speaker, text }),
  updateForm: (id: string, field: string, value: string) =>
    request<Snapshot>(`/api/sessions/${id}/form`, { method: 'PATCH', body: JSON.stringify({ field, value }) }),
  pause: (id: string) => post<Snapshot>(`/api/sessions/${id}/pause`),
  resume: (id: string) => post<Snapshot>(`/api/sessions/${id}/resume`),
  submit: (id: string) => post<Snapshot>(`/api/sessions/${id}/submit`),

  report: (id: string) => request<UnderwriterReport>(`/api/sessions/${id}/report`),
  decide: (id: string, decision: Decision, note?: string) =>
    post<Snapshot>(`/api/sessions/${id}/decision`, { decision, note }),
  resolveCallback: (id: string, cbId: string, answer: string) =>
    post<Snapshot>(`/api/sessions/${id}/callbacks/${cbId}/resolve`, { answer }),
  queue: () => request<{ rows: QueueRow[]; fast_track_count: number }>('/api/underwriter/queue'),
  telemetry: () => request<Telemetry>('/api/telemetry'),

  verify: (id: string, lang?: string) =>
    request<CustomerSummary>(`/api/verify/${id}${lang ? `?lang=${lang}` : ''}`),
  confirm: (id: string) => post<CustomerSummary>(`/api/verify/${id}/confirm`),
  /** Customer's spoken confirmation: raw PCM16 mono 16 kHz. */
  confirmVoice: (id: string, pcm: ArrayBuffer) =>
    request<CustomerSummary>(`/api/verify/${id}/confirm-voice`, {
      method: 'POST',
      body: pcm,
      headers: { 'Content-Type': 'application/octet-stream' },
    }),
  question: (id: string, question: string) => post<CustomerSummary>(`/api/verify/${id}/question`, { question }),
  record: (id: string) =>
    request<{
      record: { sha256: string; sealed_at: string; payload: Record<string, unknown> }
      valid: boolean
      report: UnderwriterReport
    }>(`/api/records/${id}`),

  insights: (question: string) => post<InsightAnswer>('/api/insights/query', { question }),
}

export const clipUrl = (sessionId: string, clipId: string) => `/api/sessions/${sessionId}/clips/${clipId}`
export const needsAudioUrl = (needsId: string) => `/api/needs/${needsId}/audio`
export const conversationUrl = (sessionId: string) => `/api/sessions/${sessionId}/conversation.wav`

/**
 * WebSocket URL. In dev we connect straight to the backend (port 8000, or VITE_WS_ORIGIN):
 * going through Vite's ws proxy logs a noisy "ws proxy socket error: ECONNABORTED" every time a
 * socket closes mid-handshake (page reload, React StrictMode remount). In production the app
 * is served from the backend origin, so the current host is used.
 */
export const wsUrl = (path: string) => {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws'
  const override = import.meta.env.VITE_WS_ORIGIN as string | undefined
  if (override) return `${override.replace(/\/$/, '')}${path}`
  if (import.meta.env.DEV) return `${proto}://${location.hostname}:8000${path}`
  return `${proto}://${location.host}${path}`
}
