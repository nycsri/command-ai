import { useState, useEffect } from 'react'
import axios from 'axios'
import ContentGenerator from './components/ContentGenerator'
import Statistics from './components/Statistics'
import LoginPage from './components/LoginPage'
import './App.css'

interface Stats {
  total_requests: number
  total_responses: number
  avg_response_time: number
}

interface AgentHealth {
  ollama: 'up' | 'down' | 'unknown'
  redis:  'up' | 'down' | 'unknown'
}

interface AuthUser {
  email:   string
  name:    string
  picture: string
}

const DOT: Record<string, string> = { up: '🟢', down: '🔴', unknown: '⚪' }
const AUTH_TOKEN_KEY = 'command-ai-token'
const AUTH_USER_KEY  = 'command-ai-user'

function App() {
  const [stats,       setStats]       = useState<Stats | null>(null)
  const [apiHealth,   setApiHealth]   = useState<boolean>(false)
  const [agentHealth, setAgentHealth] = useState<AgentHealth>({ ollama: 'unknown', redis: 'unknown' })
  const [activeTab,   setActiveTab]   = useState<'generate' | 'stats'>('generate')
  const [authToken,   setAuthToken]   = useState<string | null>(() => localStorage.getItem(AUTH_TOKEN_KEY))
  const [authUser,    setAuthUser]    = useState<AuthUser | null>(() => {
    const raw = localStorage.getItem(AUTH_USER_KEY)
    return raw ? JSON.parse(raw) : null
  })

  const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8080'

  const handleLogin = (token: string, user: AuthUser) => {
    localStorage.setItem(AUTH_TOKEN_KEY, token)
    localStorage.setItem(AUTH_USER_KEY, JSON.stringify(user))
    setAuthToken(token)
    setAuthUser(user)
  }

  const handleLogout = () => {
    localStorage.removeItem(AUTH_TOKEN_KEY)
    localStorage.removeItem(AUTH_USER_KEY)
    setAuthToken(null)
    setAuthUser(null)
  }

  useEffect(() => {
    if (!authToken) return

    const authHeader = { headers: { Authorization: `Bearer ${authToken}` } }

    const checkHealth = async () => {
      try {
        await axios.get(`${API_BASE_URL}/health`)
        setApiHealth(true)
      } catch {
        setApiHealth(false)
      }
    }
    const checkAgents = async () => {
      try {
        const { data } = await axios.get(`${API_BASE_URL}/health/agents`, authHeader)
        setAgentHealth(data)
      } catch {
        setAgentHealth({ ollama: 'unknown', redis: 'unknown' })
      }
    }
    checkHealth()
    checkAgents()
    const h1 = setInterval(checkHealth,  30_000)
    const h2 = setInterval(checkAgents, 30_000)
    return () => { clearInterval(h1); clearInterval(h2) }
  }, [API_BASE_URL, authToken])

  const fetchStats = async () => {
    if (!authToken) return
    try {
      const { data } = await axios.get(`${API_BASE_URL}/stats`, {
        headers: { Authorization: `Bearer ${authToken}` },
      })
      setStats(data)
    } catch { /* ignore */ }
  }

  useEffect(() => {
    if (activeTab !== 'stats' || !authToken) return
    fetchStats()
    const id = setInterval(fetchStats, 10_000)
    return () => clearInterval(id)
  }, [activeTab, API_BASE_URL, authToken])

  const authEnabled = import.meta.env.VITE_AUTH_ENABLED !== 'false'

  if (authEnabled && !authToken) {
    return <LoginPage apiUrl={API_BASE_URL} onLogin={handleLogin} />
  }

  return (
    <div className="app">
      <header className="header">
        <div className="header-content">
          <h1>🤖 Command-AI</h1>

          <div className="header-right">
            {/* Agent health pills */}
            <div className="agent-health">
              <span className="ah-pill" title={`Ollama LLM: ${agentHealth.ollama}`}>
                {DOT[agentHealth.ollama]} LLM
              </span>
              <span className="ah-pill" title={`Redis DB: ${agentHealth.redis}`}>
                {DOT[agentHealth.redis]} DB
              </span>
            </div>

            {/* API connection */}
            <span className={`status ${apiHealth ? 'healthy' : 'unhealthy'}`}>
              {apiHealth ? '🟢 Connected' : '🔴 Disconnected'}
            </span>

            {/* User avatar + logout */}
            {authUser && (
              <div className="user-menu">
                <img
                  className="user-avatar"
                  src={authUser.picture}
                  alt={authUser.name}
                  title={`${authUser.name} (${authUser.email})`}
                  referrerPolicy="no-referrer"
                />
                <button className="logout-btn" onClick={handleLogout} title="Sign out">
                  Sign out
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      <nav className="tabs">
        <button className={`tab ${activeTab === 'generate' ? 'active' : ''}`}
          onClick={() => setActiveTab('generate')}>✨ Generate Content</button>
        <button className={`tab ${activeTab === 'stats' ? 'active' : ''}`}
          onClick={() => setActiveTab('stats')}>📊 Statistics</button>
      </nav>

      <main className="main-content">
        {!apiHealth && (
          <div className="warning-banner">
            ⚠️ Unable to connect to API. Make sure the Command-AI backend is running.
          </div>
        )}
        {activeTab === 'generate' && (
          <ContentGenerator apiUrl={API_BASE_URL} authToken={authToken} onSuccess={fetchStats} />
        )}
        {activeTab === 'stats' && stats && (
          <Statistics stats={stats} />
        )}
      </main>

      <footer className="footer">
        <p>Command-AI v1.0.0 | React + FastAPI</p>
      </footer>
    </div>
  )
}

export default App
