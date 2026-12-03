/**
 * useAssistant — the Executive's PRIVATE voice assistant ("Kya baaki hai?").
 *
 * Push-to-talk: hold the Ask button -> mic streams to /ws/sessions/{id}/assistant -> release.
 * The reply plays only on this device (earphone):
 *   - audio mode (Gemini Live): PCM16 24 kHz chunks into PcmPlayer
 *   - text mode (mock): browser speechSynthesis, sentence by sentence
 * Barge-in: pressing Ask (or Stop) while it speaks flushes playback instantly and tells the
 * server to drop the rest of the answer; Gemini Live's own VAD also sends `interrupted`.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { wsUrl } from '../api/client'
import { startMic, type MicHandle } from '../audio/mic'
import { PcmPlayer, speakPrivately, stopSpeaking } from '../audio/player'

export type AssistantState = 'idle' | 'connecting' | 'listening' | 'thinking' | 'speaking'

export interface AssistantLogItem {
  role: 'you' | 'assistant' | 'system'
  text: string
}

export function useAssistant(sessionId: string | undefined, speechLang = 'hi-IN') {
  const [state, setState] = useState<AssistantState>('idle')
  const [log, setLog] = useState<AssistantLogItem[]>([])
  const [latency, setLatency] = useState<number | null>(null)
  const [interruptions, setInterruptions] = useState(0)
  const [error, setError] = useState<string | null>(null)

  const wsRef = useRef<WebSocket | null>(null)
  const modeRef = useRef<'audio' | 'text'>('audio')
  const playerRef = useRef<PcmPlayer | null>(null)
  const micRef = useRef<MicHandle | null>(null)
  const sentenceBuf = useRef('')
  const speakingRef = useRef(false)

  const appendAssistantText = (t: string) =>
    setLog((prev) => {
      const last = prev[prev.length - 1]
      if (last && last.role === 'assistant') return [...prev.slice(0, -1), { ...last, text: last.text + t }]
      return [...prev, { role: 'assistant', text: t }]
    })

  const connect = useCallback((): Promise<WebSocket> => {
    if (!sessionId) return Promise.reject(new Error('no session'))
    const existing = wsRef.current
    if (existing && existing.readyState === WebSocket.OPEN) return Promise.resolve(existing)
    setState('connecting')
    return new Promise((resolve, reject) => {
      const ws = new WebSocket(wsUrl(`/ws/sessions/${sessionId}/assistant`))
      ws.binaryType = 'arraybuffer'
      wsRef.current = ws
      ws.onmessage = (e) => {
        if (e.data instanceof ArrayBuffer) {
          // Assistant voice chunk -> Executive earphone
          playerRef.current ??= new PcmPlayer(24000)
          playerRef.current.enqueue(e.data)
          speakingRef.current = true
          setState('speaking')
          return
        }
        const msg = JSON.parse(e.data as string)
        switch (msg.type) {
          case 'ready':
            modeRef.current = msg.mode
            setState('idle')
            resolve(ws)
            break
          case 'input_transcript':
            setLog((p) => [...p, { role: 'you', text: msg.text }])
            break
          case 'text':
            appendAssistantText(msg.text)
            if (modeRef.current === 'text') {
              sentenceBuf.current += msg.text
              if (/[.?!।]\s*$/.test(sentenceBuf.current)) {
                speakPrivately(sentenceBuf.current, speechLang)
                sentenceBuf.current = ''
              }
              speakingRef.current = true
              setState('speaking')
            }
            break
          case 'tool':
            setLog((p) => [...p, { role: 'system', text: `🔎 checked ${msg.text} (grounded in live checklist)` }])
            break
          case 'latency':
            setLatency(msg.ms)
            break
          case 'interrupted':
            playerRef.current?.flush()
            stopSpeaking()
            sentenceBuf.current = ''
            speakingRef.current = false
            setInterruptions((n) => n + 1)
            setLog((p) => [...p, { role: 'system', text: '✋ interrupted — stopped at once' }])
            setState((s) => (s === 'listening' ? s : 'idle'))
            break
          case 'turn_complete':
            if (modeRef.current === 'text' && sentenceBuf.current.trim()) {
              speakPrivately(sentenceBuf.current, speechLang)
              sentenceBuf.current = ''
            }
            speakingRef.current = false
            setState((s) => (s === 'listening' ? s : 'idle'))
            break
          case 'error':
            setError(msg.message ?? msg.text)
            setState('idle')
            break
        }
      }
      ws.onerror = () => reject(new Error('Assistant connection failed'))
      ws.onclose = () => {
        wsRef.current = null
        setState('idle')
      }
    })
  }, [sessionId, speechLang])

  /** Instant local barge-in + tell the server to drop the rest of the answer. */
  const stop = useCallback(() => {
    playerRef.current?.flush()
    stopSpeaking()
    sentenceBuf.current = ''
    if (speakingRef.current) {
      speakingRef.current = false
      wsRef.current?.send(JSON.stringify({ type: 'stop' }))
    }
    setState('idle')
  }, [])

  const holdStart = useCallback(async () => {
    setError(null)
    try {
      const ws = await connect()
      if (speakingRef.current) stop() // Executive cuts in mid-answer
      micRef.current = await startMic((pcm) => ws.readyState === WebSocket.OPEN && ws.send(pcm))
      setState('listening')
    } catch (e) {
      setError((e as Error).message)
      setState('idle')
    }
  }, [connect, stop])

  const holdEnd = useCallback(() => {
    if (!micRef.current) return
    micRef.current.stop()
    micRef.current = null
    wsRef.current?.send(JSON.stringify({ type: 'end_turn' }))
    setState('thinking')
  }, [])

  const ask = useCallback(
    async (text: string) => {
      setError(null)
      try {
        const ws = await connect()
        if (speakingRef.current) stop()
        setLog((p) => [...p, { role: 'you', text }])
        ws.send(JSON.stringify({ type: 'text', text }))
        setState('thinking')
      } catch (e) {
        setError((e as Error).message)
      }
    },
    [connect, stop],
  )

  useEffect(
    () => () => {
      micRef.current?.stop()
      playerRef.current?.close()
      stopSpeaking()
      wsRef.current?.close()
    },
    [],
  )

  return { state, log, latency, interruptions, error, holdStart, holdEnd, ask, stop, mode: modeRef }
}
