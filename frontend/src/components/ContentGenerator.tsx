import { useState, useEffect, useRef, useCallback } from 'react'
import axios from 'axios'
import AudioPlayer from './AudioPlayer'
import VideoPlayer from './VideoPlayer'
import './ContentGenerator.css'

// ── Types ─────────────────────────────────────────────────────────────────────
type MessageStatus = 'submitting' | 'processing' | 'completed' | 'failed'

interface ResponseItem {
  id: string
  response_type: string
  content: string
  metadata?: Record<string, any>
  created_at: string
  rank?: number
  rank_score?: number
  rank_reasoning?: string
}

interface Message {
  localId: string
  requestDbId?: number
  prompt: string
  status: MessageStatus
  statusLabel?: string       // e.g. "planning…", "generating audio…"
  responses?: ResponseItem[]
  plannedTypes?: string[]
  planningReasoning?: string
  enhancedPrompt?: string
  attachedFile?: string      // uploaded file path shown in bubble
  error?: string
  timestamp: string
}

interface ConversationTurn {
  prompt: string
  response_summary: string
}

interface ContentGeneratorProps {
  apiUrl: string
  authToken: string | null
  onSuccess: () => void
}

const TYPE_META: Record<string, { label: string; icon: string }> = {
  text:   { label: 'Text',   icon: '📝' },
  audio:  { label: 'Audio',  icon: '🎵' },
  video:  { label: 'Video',  icon: '🎬' },
  vision: { label: 'Vision', icon: '👁️' },
}

const STORAGE_KEY = 'command-ai-messages'
const MEDIA_TYPES = new Set(['audio', 'audio_path', 'video', 'video_path', 'image', 'image_path', 'vision_path'])

// ── Rank badge ────────────────────────────────────────────────────────────────
function RankBadge({ rank, score }: { rank: number; score?: number }) {
  const label = rank === 1 ? 'Best' : rank === 2 ? '2nd' : rank === 3 ? '3rd' : `#${rank}`
  return (
    <span className={`rank-badge rank-${Math.min(rank, 4)}`}
      title={score !== undefined ? `Score: ${score}/100` : undefined}>
      {rank === 1 ? '★ ' : ''}{label}{score !== undefined ? ` · ${score}` : ''}
    </span>
  )
}

// ── Response renderer ─────────────────────────────────────────────────────────
function ResponseRenderer({ item, apiUrl, isBest }: {
  item: ResponseItem; apiUrl: string; isBest: boolean
}) {
  const { id, response_type, content, rank, rank_score, rank_reasoning } = item
  const blobUrl     = `${apiUrl}/blob/${id}`
  const fallbackUrl = (f: string) => `${apiUrl}/outputs/${f}`
  const filename    = content.split(/[\\/]/).pop() ?? ''
  const hasRank     = rank !== undefined && Number(rank) > 0

  const header = (hasRank || rank_reasoning) ? (
    <div className="resp-header">
      {hasRank && <RankBadge rank={Number(rank)} score={rank_score !== undefined ? Number(rank_score) : undefined} />}
      {rank_reasoning && <span className="resp-reasoning">{rank_reasoning}</span>}
    </div>
  ) : null

  if (response_type === 'audio' || response_type === 'audio_path') {
    return (
      <div className={`response-card${isBest ? ' response-best' : ''}`}>
        {header}
        <AudioPlayer src={response_type === 'audio' ? blobUrl : fallbackUrl(filename)} />
      </div>
    )
  }
  if (response_type === 'video' || response_type === 'video_path') {
    return (
      <div className={`response-card${isBest ? ' response-best' : ''}`}>
        {header}
        <VideoPlayer src={response_type === 'video' ? blobUrl : fallbackUrl(filename)} />
      </div>
    )
  }
  if (response_type === 'image' || response_type === 'image_path' || response_type === 'vision_path') {
    const src = response_type === 'image' ? blobUrl : fallbackUrl(filename)
    return (
      <div className={`response-card${isBest ? ' response-best' : ''}`}>
        {header}
        <img src={src} alt="Generated image" className="response-image"
          onError={e => { (e.target as HTMLImageElement).style.display = 'none' }} />
      </div>
    )
  }
  if (content.startsWith('data:image/')) {
    return (
      <div className={`response-card${isBest ? ' response-best' : ''}`}>
        {header}
        <img src={content} alt="Generated image" className="response-image" />
      </div>
    )
  }
  return (
    <div className={`response-card${isBest ? ' response-best' : ''}`}>
      {header}
      <div className="response-text">
        {content.split('\n').map((line, i) => <p key={i}>{line || '\u00A0'}</p>)}
      </div>
    </div>
  )
}

// ── Completed content block ───────────────────────────────────────────────────
function CompletedContent({ msg, apiUrl, onRetry }: {
  msg: Message; apiUrl: string; onRetry: (msg: Message) => void
}) {
  const [showAlt, setShowAlt] = useState(false)
  const { responses = [], plannedTypes = [], planningReasoning, enhancedPrompt, prompt } = msg
  const typeTags = plannedTypes.map(t => TYPE_META[t] ?? { icon: '🔧', label: t })

  if (responses.length === 0) {
    return (
      <div>
        <p className="muted">No response content returned.</p>
        <button className="retry-btn" onClick={() => onRetry(msg)}>↺ Retry</button>
      </div>
    )
  }

  const sorted = [...responses].sort((a, b) => (Number(a.rank) || 9999) - (Number(b.rank) || 9999))
  const [best, ...rest] = sorted

  return (
    <>
      {(typeTags.length > 0 || planningReasoning) && (
        <div className="plan-summary">
          {typeTags.length > 0 && (
            <span className="plan-types">{typeTags.map(t => `${t.icon} ${t.label}`).join(' · ')}</span>
          )}
          {planningReasoning && <span className="plan-reasoning">{planningReasoning}</span>}
          {enhancedPrompt && enhancedPrompt !== prompt && (
            <span className="plan-enhanced" title="Rewritten prompt">&ldquo;{enhancedPrompt}&rdquo;</span>
          )}
        </div>
      )}
      <ResponseRenderer item={best} apiUrl={apiUrl} isBest={true} />
      {rest.length > 0 && (
        <div className="alternatives">
          <button className="alt-toggle" onClick={() => setShowAlt(v => !v)}>
            {showAlt ? '▾ Hide' : '▸ Show'} {rest.length} alternative{rest.length > 1 ? 's' : ''}
          </button>
          {showAlt && (
            <div className="alt-list">
              {rest.map((r, i) => <ResponseRenderer key={i} item={r} apiUrl={apiUrl} isBest={false} />)}
            </div>
          )}
        </div>
      )}
    </>
  )
}

// ── Helpers ───────────────────────────────────────────────────────────────────
function loadMessages(): Message[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return []
    return (JSON.parse(raw) as Message[]).map(m =>
      m.status === 'submitting' || m.status === 'processing'
        ? { ...m, status: 'failed', error: 'Interrupted — page was closed' }
        : m
    )
  } catch { return [] }
}

function saveMessages(msgs: Message[]) {
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(msgs)) } catch { /* ignore */ }
}

function buildHistory(messages: Message[]): ConversationTurn[] {
  return messages
    .filter(m => m.status === 'completed')
    .slice(-5)
    .map(m => ({
      prompt: m.prompt,
      response_summary: (m.responses ?? []).map(r => {
        if (MEDIA_TYPES.has(r.response_type)) return `[${r.response_type} generated]`
        return r.content.slice(0, 200)
      }).join(' | '),
    }))
}

// ── Main component ────────────────────────────────────────────────────────────
export default function ContentGenerator({ apiUrl, authToken, onSuccess }: ContentGeneratorProps) {
  const authHeaders = authToken ? { Authorization: `Bearer ${authToken}` } : {}
  const [messages,    setMessages]    = useState<Message[]>(() => loadMessages())
  const [input,       setInput]       = useState('')
  const [isSubmitting,setIsSubmitting]= useState(false)
  const [attachedFile,setAttachedFile]= useState<{ path: string; name: string } | null>(null)
  const [uploading,   setUploading]   = useState(false)

  const messagesEndRef  = useRef<HTMLDivElement>(null)
  const textareaRef     = useRef<HTMLTextAreaElement>(null)
  const fileInputRef    = useRef<HTMLInputElement>(null)
  const eventSourcesRef = useRef<Map<string, EventSource>>(new Map())

  useEffect(() => { saveMessages(messages) }, [messages])
  useEffect(() => { messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages])
  useEffect(() => {
    const map = eventSourcesRef.current
    return () => map.forEach(es => es.close())
  }, [])

  // ── SSE listener ───────────────────────────────────────────────────────────
  const startListening = useCallback((localId: string, requestDbId: number) => {
    const streamUrl = authToken
      ? `${apiUrl}/stream/${requestDbId}?token=${encodeURIComponent(authToken)}`
      : `${apiUrl}/stream/${requestDbId}`
    const es = new EventSource(streamUrl)
    eventSourcesRef.current.set(localId, es)

    es.onmessage = (e) => {
      const event = JSON.parse(e.data)

      setMessages(prev => {
        const next = prev.map(m => {
          if (m.localId !== localId) return m

          if (event.type === 'status') {
            const labels: Record<string, string> = {
              planning:   'Analysing query…',
              processing: 'Processing…',
            }
            return { ...m, statusLabel: labels[event.status] ?? event.status }
          }
          if (event.type === 'plan') {
            return {
              ...m,
              statusLabel: `Generating ${(event.planned_output_types as string[]).join(' + ')}…`,
              plannedTypes: event.planned_output_types,
              planningReasoning: event.reasoning,
              enhancedPrompt: event.enhanced_prompt,
            }
          }
          if (event.type === 'response_added') {
            return { ...m, responses: [...(m.responses ?? []), event.response] }
          }
          if (event.type === 'responses_ranked') {
            return { ...m, responses: event.responses }
          }
          if (event.type === 'snapshot') {
            return {
              ...m,
              responses: event.responses ?? m.responses,
              plannedTypes: event.planned_output_types ?? m.plannedTypes,
              planningReasoning: event.planning_reasoning ?? m.planningReasoning,
              enhancedPrompt: event.enhanced_prompt ?? m.enhancedPrompt,
            }
          }
          if (event.type === 'done') {
            return {
              ...m,
              status: (event.status === 'completed' ? 'completed' : 'failed') as MessageStatus,
              statusLabel: undefined,
              error: event.error ?? undefined,
            }
          }
          return m
        })
        saveMessages(next)
        return next
      })

      if (event.type === 'done') {
        es.close()
        eventSourcesRef.current.delete(localId)
        if (event.status === 'completed') onSuccess()
      }
    }

    es.onerror = () => {
      // SSE failed — fall back to a single poll after 2s
      es.close()
      eventSourcesRef.current.delete(localId)
      setTimeout(async () => {
        try {
          const { data } = await axios.get(`${apiUrl}/request/${requestDbId}`, { headers: authHeaders })
          setMessages(prev => {
            const next = prev.map(m =>
              m.localId === localId
                ? {
                    ...m,
                    status: data.status as MessageStatus,
                    responses: data.responses ?? [],
                    plannedTypes: data.planned_output_types ?? [],
                    planningReasoning: data.planning_reasoning,
                    enhancedPrompt: data.enhanced_prompt,
                    error: data.error_message || undefined,
                    statusLabel: undefined,
                  }
                : m
            )
            saveMessages(next)
            return next
          })
          if (data.status === 'completed') onSuccess()
        } catch { /* ignore */ }
      }, 2000)
    }
  }, [apiUrl, authToken, onSuccess])

  // ── File upload ─────────────────────────────────────────────────────────────
  const handleFileSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setUploading(true)
    try {
      const form = new FormData()
      form.append('file', file)
      const { data } = await axios.post(`${apiUrl}/upload`, form, { headers: authHeaders })
      setAttachedFile({ path: data.path, name: file.name })
    } catch {
      alert('File upload failed')
    } finally {
      setUploading(false)
      if (fileInputRef.current) fileInputRef.current.value = ''
    }
  }

  // ── Submit ──────────────────────────────────────────────────────────────────
  const doSubmit = useCallback(async (prompt: string, file?: { path: string; name: string } | null) => {
    const localId = crypto.randomUUID()
    const newMsg: Message = {
      localId, prompt, status: 'submitting',
      timestamp: new Date().toISOString(),
      attachedFile: file?.name,
    }
    setMessages(prev => {
      const next = [...prev, newMsg]
      saveMessages(next)
      return next
    })
    setIsSubmitting(true)

    try {
      const history = buildHistory(messages)
      const { data } = await axios.post(`${apiUrl}/generate`, {
        output_type: 'auto',
        prompt,
        mode: 'local',
        conversation_history: history,
        attached_file: file?.path ?? null,
      }, { headers: authHeaders })
      setMessages(prev => {
        const next = prev.map(m =>
          m.localId === localId
            ? { ...m, requestDbId: data.request_id, status: 'processing' as MessageStatus }
            : m
        )
        saveMessages(next)
        return next
      })
      startListening(localId, data.request_id)
    } catch (err: any) {
      setMessages(prev => {
        const next = prev.map(m =>
          m.localId === localId
            ? { ...m, status: 'failed' as MessageStatus, error: err.response?.data?.detail || err.message }
            : m
        )
        saveMessages(next)
        return next
      })
    } finally {
      setIsSubmitting(false)
      textareaRef.current?.focus()
    }
  }, [apiUrl, authToken, messages, startListening])

  const handleSubmit = async () => {
    const trimmed = input.trim()
    if (!trimmed || isSubmitting) return
    setInput('')
    if (textareaRef.current) textareaRef.current.style.height = 'auto'
    const file = attachedFile
    setAttachedFile(null)
    await doSubmit(trimmed, file)
  }

  const handleRetry = useCallback((msg: Message) => {
    setMessages(prev => prev.filter(m => m.localId !== msg.localId))
    doSubmit(msg.prompt)
  }, [doSubmit])

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleSubmit() }
  }

  const handleChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setInput(e.target.value)
    e.target.style.height = 'auto'
    e.target.style.height = `${Math.min(e.target.scrollHeight, 160)}px`
  }

  // ── Render ──────────────────────────────────────────────────────────────────
  return (
    <div className="chat-wrap">
      <div className="chat-history">
        {messages.length === 0 ? (
          <div className="empty-state">
            <div className="empty-icon">🤖</div>
            <h3>Start a conversation</h3>
            <p>Type a question — output type is auto-detected.<br />Attach image, audio, video, or document files.</p>
          </div>
        ) : (
          messages.map(msg => {
            const time = new Date(msg.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
            return (
              <div key={msg.localId} className="message-group">
                {/* User bubble */}
                <div className="message-row user-row">
                  <div className="bubble user-bubble">
                    <div className="bubble-meta">
                      <span className="output-tag">✨ Auto</span>
                      <span className="bubble-time">{time}</span>
                    </div>
                    <p className="bubble-prompt">{msg.prompt}</p>
                    {msg.attachedFile && (
                      <p className="bubble-attachment">📎 {msg.attachedFile}</p>
                    )}
                  </div>
                </div>

                {/* AI bubble */}
                <div className="message-row ai-row">
                  <div className="ai-avatar">AI</div>
                  <div className="bubble ai-bubble">
                    {(msg.status === 'submitting' || msg.status === 'processing') && (
                      <div className="generating">
                        <span className="dot" /><span className="dot" /><span className="dot" />
                        <span className="generating-label">
                          {msg.statusLabel ?? (msg.status === 'submitting' ? 'Submitting…' : 'Processing…')}
                        </span>
                      </div>
                    )}

                    {/* Partial responses stream in while still processing */}
                    {msg.status === 'processing' && (msg.responses?.length ?? 0) > 0 && (
                      <div className="partial-responses">
                        {(msg.responses ?? []).map((r, i) => (
                          <ResponseRenderer key={i} item={r} apiUrl={apiUrl} isBest={i === 0} />
                        ))}
                      </div>
                    )}

                    {msg.status === 'completed' && (
                      <CompletedContent msg={msg} apiUrl={apiUrl} onRetry={handleRetry} />
                    )}

                    {msg.status === 'failed' && (
                      <div className="error-block">
                        <p className="error-text">❌ {msg.error || 'Generation failed'}</p>
                        <button className="retry-btn" onClick={() => handleRetry(msg)}>↺ Retry</button>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )
          })
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Input area */}
      <div className="input-area">
        {/* Attached file chip */}
        {attachedFile && (
          <div className="attach-chip">
            <span>📎 {attachedFile.name}</span>
            <button onClick={() => setAttachedFile(null)} aria-label="Remove attachment">✕</button>
          </div>
        )}

        <div className="input-row">
          {/* File upload button */}
          <input ref={fileInputRef} type="file" className="file-input-hidden"
            accept="image/*,audio/*,video/*,.pdf,.txt,.doc,.docx" onChange={handleFileSelect} />
          <button type="button" className="attach-btn"
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading}
            title="Attach image, audio, video, or document"
            aria-label="Attach file">
            {uploading ? '...' : '+'}
          </button>

          <textarea
            ref={textareaRef}
            className="query-input"
            rows={1}
            placeholder="Ask anything — output type is auto-detected…"
            value={input}
            onChange={handleChange}
            onKeyDown={handleKeyDown}
          />
          <button type="button"
            className={`send-btn${!input.trim() || isSubmitting ? ' disabled' : ''}`}
            onClick={handleSubmit}
            disabled={!input.trim() || isSubmitting}
            aria-label="Send">↑</button>
        </div>

        <div className="input-footer">         
          {messages.length > 0 && (
            <button type="button" className="clear-btn"
              onClick={() => { setMessages([]); localStorage.removeItem(STORAGE_KEY) }}>
              Clear history
            </button>
          )}
        </div>
      </div>
    </div>
  )
}

