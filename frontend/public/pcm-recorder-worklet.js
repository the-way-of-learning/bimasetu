/**
 * AudioWorklet: converts the mic's Float32 stream (usually 48 kHz) to PCM16 mono 16 kHz
 * and posts ~100 ms chunks to the main thread, which forwards them over the WebSocket.
 * Runs on the audio rendering thread, so it must stay allocation-light.
 */
class PcmRecorder extends AudioWorkletProcessor {
  constructor() {
    super()
    this.ratio = sampleRate / 16000
    this.pos = 0
    this.out = new Int16Array(1600) // 100 ms at 16 kHz
    this.n = 0
  }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0]
    if (!ch) return true
    // Simple decimation with averaging (good enough for speech recognition input).
    while (this.pos < ch.length) {
      const start = Math.floor(this.pos)
      const end = Math.min(Math.floor(this.pos + this.ratio), ch.length)
      let sum = 0
      for (let i = start; i < end; i++) sum += ch[i]
      const v = end > start ? sum / (end - start) : ch[start]
      this.out[this.n++] = Math.max(-1, Math.min(1, v)) * 0x7fff
      if (this.n === this.out.length) {
        this.port.postMessage(this.out.slice().buffer, [])
        this.n = 0
      }
      this.pos += this.ratio
    }
    this.pos -= ch.length
    return true
  }
}
registerProcessor('pcm-recorder', PcmRecorder)
