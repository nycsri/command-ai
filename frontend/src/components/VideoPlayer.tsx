import { useRef, useState, useEffect, useCallback } from 'react'
import './VideoPlayer.css'

interface VideoPlayerProps {
  src: string
}

function fmt(s: number) {
  const m = Math.floor(s / 60)
  const sec = Math.floor(s % 60)
  return `${m}:${sec.toString().padStart(2, '0')}`
}

export default function VideoPlayer({ src }: VideoPlayerProps) {
  const videoRef       = useRef<HTMLVideoElement>(null)
  const containerRef   = useRef<HTMLDivElement>(null)
  const hideTimer      = useRef<ReturnType<typeof setTimeout> | null>(null)

  const [playing,     setPlaying]     = useState(false)
  const [currentTime, setCurrentTime] = useState(0)
  const [duration,    setDuration]    = useState(0)
  const [volume,      setVolume]      = useState(1)
  const [muted,       setMuted]       = useState(false)
  const [showCtrl,    setShowCtrl]    = useState(true)
  const [fullscreen,  setFullscreen]  = useState(false)
  const [ready,       setReady]       = useState(false)

  // ── Auto-hide controls ────────────────────────────────────────────────────
  const scheduleHide = useCallback(() => {
    if (hideTimer.current) clearTimeout(hideTimer.current)
    hideTimer.current = setTimeout(() => {
      if (playing) setShowCtrl(false)
    }, 2500)
  }, [playing])

  const revealCtrl = useCallback(() => {
    setShowCtrl(true)
    scheduleHide()
  }, [scheduleHide])

  useEffect(() => () => { if (hideTimer.current) clearTimeout(hideTimer.current) }, [])

  // ── Playback ──────────────────────────────────────────────────────────────
  const togglePlay = async () => {
    const v = videoRef.current
    if (!v) return
    if (playing) { v.pause(); setShowCtrl(true) }
    else         { await v.play(); scheduleHide() }
  }

  const handleSeek = (e: React.ChangeEvent<HTMLInputElement>) => {
    const t = Number(e.target.value)
    if (videoRef.current) videoRef.current.currentTime = t
    setCurrentTime(t)
  }

  const handleVolume = (e: React.ChangeEvent<HTMLInputElement>) => {
    const v = Number(e.target.value)
    if (videoRef.current) { videoRef.current.volume = v; videoRef.current.muted = false }
    setVolume(v)
    setMuted(v === 0)
  }

  const toggleMute = () => {
    const v = videoRef.current
    if (!v) return
    v.muted = !muted
    setMuted(!muted)
  }

  const toggleFullscreen = () => {
    const el = containerRef.current
    if (!el) return
    if (!document.fullscreenElement) {
      el.requestFullscreen()
      setFullscreen(true)
    } else {
      document.exitFullscreen()
      setFullscreen(false)
    }
  }

  // ── Video events ──────────────────────────────────────────────────────────
  useEffect(() => {
    const v = videoRef.current
    if (!v) return
    const onPlay    = () => setPlaying(true)
    const onPause   = () => { setPlaying(false); setShowCtrl(true) }
    const onTime    = () => setCurrentTime(v.currentTime)
    const onMeta    = () => { setDuration(v.duration); setReady(true) }
    const onEnded   = () => { setPlaying(false); setShowCtrl(true) }
    const onFsChg   = () => setFullscreen(!!document.fullscreenElement)
    v.addEventListener('play',    onPlay)
    v.addEventListener('pause',   onPause)
    v.addEventListener('timeupdate', onTime)
    v.addEventListener('loadedmetadata', onMeta)
    v.addEventListener('ended',   onEnded)
    document.addEventListener('fullscreenchange', onFsChg)
    return () => {
      v.removeEventListener('play',    onPlay)
      v.removeEventListener('pause',   onPause)
      v.removeEventListener('timeupdate', onTime)
      v.removeEventListener('loadedmetadata', onMeta)
      v.removeEventListener('ended',   onEnded)
      document.removeEventListener('fullscreenchange', onFsChg)
    }
  }, [])

  const progress = duration > 0 ? (currentTime / duration) * 100 : 0
  const volIcon  = muted || volume === 0 ? '🔇' : volume < 0.5 ? '🔉' : '🔊'

  return (
    <div
      ref={containerRef}
      className={`vp-wrap${fullscreen ? ' vp-fullscreen' : ''}`}
      onMouseMove={revealCtrl}
      onMouseLeave={() => playing && setShowCtrl(false)}
    >
      <video
        ref={videoRef}
        src={src}
        className="vp-video"
        preload="metadata"
        onClick={togglePlay}
      />

      {/* Centre play/pause overlay */}
      <div
        className={`vp-centre-btn${showCtrl ? ' vp-visible' : ''}`}
        onClick={togglePlay}
      >
        <span>{playing ? '⏸' : '▶'}</span>
      </div>

      {/* Bottom control bar */}
      <div className={`vp-bar${showCtrl ? ' vp-visible' : ''}`}>
        {/* Progress */}
        <input
          type="range" className="vp-seek"
          min={0} max={duration || 1} step={0.01}
          value={currentTime}
          style={{ '--pct': `${progress}%` } as React.CSSProperties}
          onChange={handleSeek}
          disabled={!ready}
        />

        <div className="vp-row">
          {/* Play/pause */}
          <button className="vp-btn" onClick={togglePlay} disabled={!ready} aria-label="Play/pause">
            {playing ? '⏸' : '▶'}
          </button>

          {/* Time */}
          <span className="vp-time">{fmt(currentTime)} / {ready ? fmt(duration) : '--:--'}</span>

          <div className="vp-spacer" />

          {/* Volume */}
          <button className="vp-btn" onClick={toggleMute} aria-label="Toggle mute">
            {volIcon}
          </button>
          <input
            type="range" className="vp-vol"
            min={0} max={1} step={0.01}
            value={muted ? 0 : volume}
            style={{ '--pct': `${(muted ? 0 : volume) * 100}%` } as React.CSSProperties}
            onChange={handleVolume}
          />

          {/* Fullscreen */}
          <button className="vp-btn" onClick={toggleFullscreen} aria-label="Fullscreen">
            {fullscreen ? '⛶' : '⛶'}
          </button>
        </div>
      </div>
    </div>
  )
}
