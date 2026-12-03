/** Wrap PCM16 mono chunks into a playable WAV Blob (used to let the customer preview their voice note). */
export function concatPcm(chunks: ArrayBuffer[]): ArrayBuffer {
  const total = chunks.reduce((n, c) => n + c.byteLength, 0)
  const out = new Uint8Array(total)
  let off = 0
  for (const c of chunks) {
    out.set(new Uint8Array(c), off)
    off += c.byteLength
  }
  return out.buffer
}

export function pcmToWavBlob(pcm: ArrayBuffer, sampleRate = 16000): Blob {
  const header = new DataView(new ArrayBuffer(44))
  const write = (o: number, s: string) => [...s].forEach((ch, i) => header.setUint8(o + i, ch.charCodeAt(0)))
  write(0, 'RIFF')
  header.setUint32(4, 36 + pcm.byteLength, true)
  write(8, 'WAVE')
  write(12, 'fmt ')
  header.setUint32(16, 16, true)
  header.setUint16(20, 1, true) // PCM
  header.setUint16(22, 1, true) // mono
  header.setUint32(24, sampleRate, true)
  header.setUint32(28, sampleRate * 2, true)
  header.setUint16(32, 2, true)
  header.setUint16(34, 16, true)
  write(36, 'data')
  header.setUint32(40, pcm.byteLength, true)
  return new Blob([header.buffer, pcm], { type: 'audio/wav' })
}
