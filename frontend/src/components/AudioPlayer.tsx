import { useRef, useEffect, useState, useCallback } from 'react'
import './AudioPlayer.css'

interface AudioPlayerProps {
  src: string
}

function fmt(s: number) {
  const m = Math.floor(s / 60)
  const sec = Math.floor(s % 60)
  return `${m}:${sec.toString().padStart(2, '0')}`
}

export default function AudioPlayer({ src }: AudioPlayerProps) {
  const audioRef  = useRef<HTMLAudioElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const rafRef    = useRef<number>(0)
  const ctxRef    = useRef<AudioContext | null>(null)
  const analyserRef = useRef<AnalyserNode | null>(null)

  const [playing,     setPlaying]     = useState(false)
  const [currentTime, setCurrentTime] = useState(0)
  const [duration,    setDuration]    = useState(0)
  const [volume,      setVolume]      = useState(1)
  const [ready,       setReady]       = useState(false)

  // ── Web Audio API setup (lazy, on first play) ────────────────────────────
  const setupAudioCtx = useCallback(() => {
    if (ctxRef.current || !audioRef.current) return
    const ctx = new AudioContext()
    const analyser = ctx.createAnalyser()
    analyser.fftSize = 128
    analyser.smoothingTimeConstant = 0.8
    const src = ctx.createMediaElementSource(audioRef.current)
    src.connect(analyser)
    analyser.connect(ctx.destination)
    ctxRef.current = ctx
    analyserRef.current = analyser
  }, [])

  // ── Canvas draw loop ─────────────────────────────────────────────────────
  const draw = useCallback(() => {
    const canvas   = canvasRef.current
    const analyser = analyserRef.current
    if (!canvas || !analyser) return

    const ctx = canvas.getContext('2d')!
    const W = canvas.width
    const H = canvas.height
    const data = new Uint8Array(analyser.frequencyBinCount)
    analyser.getByteFrequencyData(data)

    ctx.clearRect(0, 0, W, H)

    const barCount = data.length
    const gap = 2
    const barW = Math.max(1, (W - gap * (barCount - 1)) / barCount)

    for (let i = 0; i < barCount; i++) {
      const pct = data[i] / 255
      const barH = Math.max(3, pct * H)
      const x = i * (barW + gap)
      const y = (H - barH) / 2

      const grad = ctx.createLinearGradient(0, y, 0, y + barH)
      grad.addColorStop(0, `rgba(99,102,241,${0.4 + pct * 0.6})`)
      grad.addColorStop(1, `rgba(236,72,153,${0.4 + pct * 0.6})`)
      ctx.fillStyle = grad
      ctx.beginPath()
      ctx.roundRect(x, y, barW, barH, 2)
      ctx.fill()
    }

    rafRef.current = requestAnimationFrame(draw)
  }, [])

  const stopDraw = useCallback(() => {
    cancelAnimationFrame(rafRef.current)
    // Draw flat idle bars
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')!
    ctx.clearRect(0, 0, canvas.width, canvas.height)
    const barCount = 64
    const gap = 2
    const barW = Math.max(1, (canvas.width - gap * (barCount - 1)) / barCount)
    for (let i = 0; i < barCount; i++) {
      const x = i * (barW + gap)
      ctx.fillStyle = 'rgba(99,102,241,0.2)'
      ctx.beginPath()
      ctx.roundRect(x, canvas.height / 2 - 2, barW, 4, 2)
      ctx.fill()
    }
  }, [])

  // Draw idle state on mount
  useEffect(() => { stopDraw() }, [stopDraw])

  // ── Controls ─────────────────────────────────────────────────────────────
  const togglePlay = async () => {
    if (!audioRef.current) return
    setupAudioCtx()
    if (ctxRef.current?.state === 'suspended') await ctxRef.current.resume()
    if (playing) {
      audioRef.current.pause()
      setPlaying(false)
      stopDraw()
    } else {
      await audioRef.current.play()
      setPlaying(true)
      draw()
    }
  }

  const handleSeek = (e: React.ChangeEvent<HTMLInputElement>) => {
    const t = Number(e.target.value)
    if (audioRef.current) audioRef.current.currentTime = t
    setCurrentTime(t)
  }

  const handleVolume = (e: React.ChangeEvent<HTMLInputElement>) => {
    const v = Number(e.target.value)
    if (audioRef.current) audioRef.current.volume = v
    setVolume(v)
  }

  useEffect(() => {
    const el = audioRef.current
    if (!el) return
    const onTime  = () => setCurrentTime(el.currentTime)
    const onMeta  = () => { setDuration(el.duration); setReady(true) }
    const onEnded = () => { setPlaying(false); stopDraw() }
    el.addEventListener('timeupdate', onTime)
    el.addEventListener('loadedmetadata', onMeta)
    el.addEventListener('ended', onEnded)
    return () => {
      el.removeEventListener('timeupdate', onTime)
      el.removeEventListener('loadedmetadata', onMeta)
      el.removeEventListener('ended', onEnded)
      cancelAnimationFrame(rafRef.current)
    }
  }, [stopDraw])

  const progress = duration > 0 ? (currentTime / duration) * 100 : 0

  return (
    <div className="ap-wrap">
      <audio ref={audioRef} src={src} preload="metadata" />

      {/* Waveform canvas */}
      <canvas ref={canvasRef} className="ap-canvas" width={480} height={64} />

      {/* Controls row */}
      <div className="ap-controls">
        <button
          className={`ap-play${playing ? ' ap-playing' : ''}`}
          onClick={togglePlay}
          disabled={!ready}
          aria-label={playing ? 'Pause' : 'Play'}
        >
          {playing ? '⏸' : '▶'}
        </button>

        <div className="ap-seek-wrap">
          <input
            type="range" className="ap-seek"
            min={0} max={duration || 1} step={0.01}
            value={currentTime}
            style={{ '--pct': `${progress}%` } as React.CSSProperties}
            onChange={handleSeek}
          />
          <div className="ap-times">
            <span>{fmt(currentTime)}</span>
            <span>{ready ? fmt(duration) : '--:--'}</span>
          </div>
        </div>

        <div className="ap-vol-wrap">
          <span className="ap-vol-icon">{volume === 0 ? '🔇' : volume < 0.5 ? '🔉' : '🔊'}</span>
          <input
            type="range" className="ap-vol"
            min={0} max={1} step={0.01}
            value={volume}
            style={{ '--pct': `${volume * 100}%` } as React.CSSProperties}
            onChange={handleVolume}
          />
        </div>
      </div>
    </div>
  )
}
