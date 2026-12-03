/**
 * Gapless PCM16 player for the private assistant's voice (Gemini Live outputs 24 kHz mono).
 * `flush()` stops everything instantly — that is what makes barge-in feel immediate.
 *
 * This audio is for the Executive's earphone only. BimaSetu never plays AI audio to customers.
 */
export class PcmPlayer {
  private ctx: AudioContext
  private nextTime = 0
  private sources = new Set<AudioBufferSourceNode>()
  private sampleRate: number

  constructor(sampleRate = 24000) {
    this.sampleRate = sampleRate
    this.ctx = new AudioContext({ sampleRate })
  }

  get playing() {
    return this.sources.size > 0
  }

  enqueue(pcm16: ArrayBuffer) {
    if (this.ctx.state === 'suspended') void this.ctx.resume()
    const int16 = new Int16Array(pcm16)
    const buf = this.ctx.createBuffer(1, int16.length, this.sampleRate)
    const ch = buf.getChannelData(0)
    for (let i = 0; i < int16.length; i++) ch[i] = int16[i] / 0x8000
    const src = this.ctx.createBufferSource()
    src.buffer = buf
    src.connect(this.ctx.destination)
    const start = Math.max(this.ctx.currentTime + 0.02, this.nextTime)
    src.start(start)
    this.nextTime = start + buf.duration
    this.sources.add(src)
    src.onended = () => this.sources.delete(src)
  }

  flush() {
    for (const s of this.sources) {
      try {
        s.stop()
      } catch {
        /* already stopped */
      }
    }
    this.sources.clear()
    this.nextTime = 0
  }

  close() {
    this.flush()
    void this.ctx.close()
  }
}

/** Text-mode fallback (mock provider): the browser speaks the reply into the earphone. */
export function speakPrivately(text: string, lang = 'hi-IN') {
  if (!('speechSynthesis' in window)) return
  const u = new SpeechSynthesisUtterance(text)
  u.lang = lang
  u.rate = 1.05
  window.speechSynthesis.speak(u)
}

export function stopSpeaking() {
  if ('speechSynthesis' in window) window.speechSynthesis.cancel()
}
