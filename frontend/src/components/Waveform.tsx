/**
 * Live waveform: mirrored bars drawn from the mic's time-domain signal.
 * Purely visual — the audio itself is captured elsewhere (audio/mic.ts).
 */
import { useEffect, useRef } from 'react'

export function Waveform({
  analyser,
  active,
  bars = 56,
  className = 'wave',
}: {
  analyser: AnalyserNode | null
  active: boolean
  bars?: number
  className?: string
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    let raf = 0
    const data = new Uint8Array(analyser?.fftSize ?? 1024)
    const draw = () => {
      const dpr = window.devicePixelRatio || 1
      const w = canvas.clientWidth
      const h = canvas.clientHeight
      if (canvas.width !== w * dpr) {
        canvas.width = w * dpr
        canvas.height = h * dpr
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.clearRect(0, 0, w, h)
      ctx.fillStyle = getComputedStyle(canvas).getPropertyValue('--wave').trim() || '#34d399'
      if (analyser && active) analyser.getByteTimeDomainData(data)
      const step = Math.floor(data.length / bars)
      const bw = w / bars
      for (let i = 0; i < bars; i++) {
        let peak = 0
        if (analyser && active) {
          for (let j = 0; j < step; j++) peak = Math.max(peak, Math.abs(data[i * step + j] - 128) / 128)
        }
        const bh = Math.max(2, Math.min(1, peak * 2.2) * (h - 4))
        ctx.globalAlpha = active ? 0.95 : 0.25
        ctx.beginPath()
        ctx.roundRect(i * bw + bw * 0.2, (h - bh) / 2, bw * 0.6, bh, 2)
        ctx.fill()
      }
      raf = requestAnimationFrame(draw)
    }
    draw()
    return () => cancelAnimationFrame(raf)
  }, [analyser, active, bars])

  return <canvas ref={canvasRef} className={className} aria-hidden />
}
