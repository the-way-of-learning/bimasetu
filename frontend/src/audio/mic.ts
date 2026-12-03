/**
 * Microphone capture -> PCM16 mono 16 kHz chunks (~100 ms each), via an AudioWorklet
 * (public/pcm-recorder-worklet.js). Echo cancellation + noise suppression are requested from
 * the browser — useful in a noisy shop — but the backend VAD does not rely on them.
 */
export interface MicHandle {
  stop: () => void
  /** For drawing the live waveform (frequency/time-domain data of the mic signal). */
  analyser: AnalyserNode
}

export async function startMic(onChunk: (pcm: ArrayBuffer) => void): Promise<MicHandle> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  })
  const ctx = new AudioContext()
  await ctx.audioWorklet.addModule('/pcm-recorder-worklet.js')
  const source = ctx.createMediaStreamSource(stream)
  const node = new AudioWorkletNode(ctx, 'pcm-recorder')
  node.port.onmessage = (e: MessageEvent<ArrayBuffer>) => onChunk(e.data)
  source.connect(node)
  const analyser = ctx.createAnalyser()
  analyser.fftSize = 1024
  analyser.smoothingTimeConstant = 0.6
  source.connect(analyser)
  // The worklet must be connected to the graph to run; route through a muted gain.
  const mute = ctx.createGain()
  mute.gain.value = 0
  node.connect(mute).connect(ctx.destination)

  return {
    analyser,
    stop: () => {
      node.port.onmessage = null
      source.disconnect()
      node.disconnect()
      stream.getTracks().forEach((t) => t.stop())
      void ctx.close()
    },
  }
}
