/**
 * useLiveSession — subscribes to /ws/sessions/{id}/live.
 *
 * The server pushes a full Snapshot after every change (simple + consistent). The same socket
 * carries the conversation audio upstream (binary PCM16 16 kHz). Each utterance the server's
 * VAD captures shows up as a "transcribing…" placeholder until its analysis lands.
 * Auto-reconnects with backoff so flaky shop Wi-Fi does not kill the console.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { api, wsUrl } from '../api/client'
import type { Snapshot } from '../api/types'

export interface LiveEvent {
  kind: string
  [k: string]: unknown
}

export interface PendingUtterance {
  id: number
  durationMs: number
}

export function useLiveSession(sessionId: string | undefined) {
  const [snap, setSnap] = useState<Snapshot | null>(null)
  const [connected, setConnected] = useState(false)
  const [level, setLevel] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [events, setEvents] = useState<LiveEvent[]>([])
  const [pending, setPending] = useState<PendingUtterance[]>([])
  const wsRef = useRef<WebSocket | null>(null)
  const analysedRef = useRef<number | null>(null) // utterances analysed so far (latency samples)
  const pendingId = useRef(0)

  useEffect(() => {
    if (!sessionId) return
    let closed = false
    let retry = 0
    let timer: number | undefined

    api.session(sessionId).then(setSnap).catch((e: Error) => setError(e.message))

    const connect = () => {
      const ws = new WebSocket(wsUrl(`/ws/sessions/${sessionId}/live`))
      ws.binaryType = 'arraybuffer'
      wsRef.current = ws
      ws.onopen = () => {
        retry = 0
        setConnected(true)
      }
      ws.onmessage = (e) => {
        const msg = JSON.parse(e.data as string)
        switch (msg.type) {
          case 'snapshot': {
            const { type: _t, ...rest } = msg
            void _t
            const next = rest as Snapshot
            // Each newly analysed utterance clears one "transcribing…" placeholder.
            const analysed = next.session.metrics.latencies_ms.length
            if (analysedRef.current !== null && analysed > analysedRef.current) {
              const done = analysed - analysedRef.current
              setPending((p) => p.slice(done))
            }
            analysedRef.current = analysed
            setSnap(next)
            break
          }
          case 'event':
            setEvents((prev) => [...prev.slice(-30), msg as LiveEvent])
            break
          case 'level':
            setLevel(msg.level)
            break
          case 'utterance_captured':
            setPending((p) => [...p, { id: ++pendingId.current, durationMs: msg.duration_ms }])
            break
          case 'error':
            setError(msg.message)
            setPending((p) => p.slice(1))
            break
        }
      }
      ws.onclose = () => {
        setConnected(false)
        if (!closed) timer = window.setTimeout(connect, Math.min(1000 * 2 ** retry++, 8000))
      }
    }
    connect()
    return () => {
      closed = true
      window.clearTimeout(timer)
      wsRef.current?.close()
    }
  }, [sessionId])

  const sendAudio = useCallback((pcm: ArrayBuffer) => {
    const ws = wsRef.current
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(pcm)
  }, [])

  /** Tell the server recording stopped: it analyses the last utterance and saves conversation.wav. */
  const notifyRecordingStopped = useCallback(() => {
    const ws = wsRef.current
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'recording_stopped' }))
  }, [])

  /** "I am explaining this point now" (null = free conversation). Server validates + broadcasts. */
  const setFocus = useCallback((pointId: string | null) => {
    const ws = wsRef.current
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'focus', point_id: pointId }))
  }, [])

  return { snap, setSnap, connected, level, error, setError, events, pending, sendAudio, notifyRecordingStopped, setFocus }
}
