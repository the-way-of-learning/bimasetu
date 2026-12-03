/**
 * Private assistant — help for the Executive only (earphone / this screen). It never talks to
 * the customer. Use it when unsure about the policy, or to ask why a point is still open.
 *
 *   hold 🎙 and speak · or type · or tap a quick question
 *   press again (or ■) while it speaks to cut in; it stops at once
 */
import { useEffect, useRef, useState } from 'react'
import type { useAssistant } from '../../hooks/useAssistant'
import { MicIcon } from '../Recorder'
import { Pill } from '../ui'

type Assistant = ReturnType<typeof useAssistant>

const QUICK = ['Kya baaki hai?', 'What should I explain next?', 'What is not covered?']

export function AssistantCard({ assistant }: { assistant: Assistant }) {
  const [text, setText] = useState('')
  const logRef = useRef<HTMLDivElement>(null)
  const { state } = assistant

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight, behavior: 'smooth' })
  }, [assistant.log])

  const send = () => {
    const q = text.trim()
    if (!q) return
    void assistant.ask(q)
    setText('')
  }

  const status =
    state === 'listening'
      ? 'Listening to you…'
      : state === 'thinking' || state === 'connecting'
        ? 'Thinking…'
        : state === 'speaking'
          ? 'Answering in your earphone'
          : null

  return (
    <section className="card assistant-card">
      <div className="row card-head">
        <h2>Private assistant</h2>
        <Pill tone="ai">Only you hear it</Pill>
        <span className="spacer" />
        {status && <span className="small ai-text">{status}</span>}
        {state === 'speaking' && (
          <button className="btn sm bad" onClick={assistant.stop}>
            ■ Stop
          </button>
        )}
      </div>

      <div className="assistant-log" ref={logRef}>
        {assistant.log.length === 0 && (
          <span className="faint small">
            Unsure about the policy, or why a point is still open? Ask here. Answers cite the clause.
          </span>
        )}
        {assistant.log.map((m, i) => (
          <div key={i} className={m.role}>
            {m.text}
          </div>
        ))}
      </div>

      <div className="chips" style={{ margin: '10px 0' }}>
        {QUICK.map((q) => (
          <button key={q} className="chip sm" onClick={() => void assistant.ask(q)}>
            {q}
          </button>
        ))}
      </div>

      <div className="row ask-row">
        <button
          className={`ask-mic ${state}`}
          onPointerDown={(e) => {
            e.currentTarget.setPointerCapture(e.pointerId)
            void assistant.holdStart()
          }}
          onPointerUp={assistant.holdEnd}
          onPointerCancel={assistant.holdEnd}
          onContextMenu={(e) => e.preventDefault()}
          aria-label="Hold to ask privately"
          title="Hold and speak. Press again while it answers to cut in."
        >
          <MicIcon size={20} />
        </button>
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && send()}
          placeholder="Hold 🎙 to speak, or type a question…"
          aria-label="Ask the private assistant"
        />
        <button className="btn sm primary" onClick={send} disabled={!text.trim()}>
          Ask
        </button>
      </div>
    </section>
  )
}
