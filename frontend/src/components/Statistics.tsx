import './Statistics.css'

interface StatsProps {
  stats: {
    total_requests: number
    total_responses: number
    avg_response_time: number
  }
}

export default function Statistics({ stats }: StatsProps) {
  const successRate = stats.total_requests > 0
    ? ((stats.total_responses / stats.total_requests) * 100).toFixed(1)
    : 0

  return (
    <div className="statistics-container">
      <h2>System Statistics</h2>
      
      <div className="stats-grid">
        <div className="stat-card">
          <div className="stat-icon">📨</div>
          <div className="stat-content">
            <div className="stat-label">Total Requests</div>
            <div className="stat-value">{stats.total_requests}</div>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon">✅</div>
          <div className="stat-content">
            <div className="stat-label">Total Responses</div>
            <div className="stat-value">{stats.total_responses}</div>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon">⏱️</div>
          <div className="stat-content">
            <div className="stat-label">Avg Response Time</div>
            <div className="stat-value">{stats.avg_response_time?.toFixed(2) || '0.00'}ms</div>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon">📊</div>
          <div className="stat-content">
            <div className="stat-label">Success Rate</div>
            <div className="stat-value">{successRate}%</div>
          </div>
        </div>
      </div>

      {/* Progress Bars */}
      <div className="metrics-section">
        <h3>Performance Metrics</h3>
        
        <div className="metric">
          <div className="metric-header">
            <span className="metric-name">Request Processing</span>
            <span className="metric-value">{stats.total_responses} / {stats.total_requests}</span>
          </div>
          <div className="progress-bar">
            <div
              className="progress-fill"
              style={{
                width: `${stats.total_requests > 0 ? (stats.total_responses / stats.total_requests) * 100 : 0}%`,
              }}
            ></div>
          </div>
        </div>

        <div className="metric">
          <div className="metric-header">
            <span className="metric-name">System Load</span>
            <span className="metric-value">{Math.min((stats.total_requests / 1000) * 100, 100).toFixed(0)}%</span>
          </div>
          <div className="progress-bar">
            <div
              className="progress-fill"
              style={{
                width: `${Math.min((stats.total_requests / 1000) * 100, 100)}%`,
              }}
            ></div>
          </div>
        </div>
      </div>

      {/* Info Cards */}
      <div className="info-grid">
        <div className="info-card">
          <h4>💡 Tip</h4>
          <p>Keep an eye on response times to optimize your requests for the best performance.</p>
        </div>
        <div className="info-card">
          <h4>🚀 Performance</h4>
          <p>The system uses Kafka for distributed processing, ensuring reliable content generation.</p>
        </div>
        <div className="info-card">
          <h4>📈 Scaling</h4>
          <p>As request volume increases, the system automatically scales to handle the load.</p>
        </div>
      </div>
    </div>
  )
}
