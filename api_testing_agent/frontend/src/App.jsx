import { useState, useEffect, useRef } from 'react'
import './index.css'

function App() {
  const [view, setView] = useState('chat') // 'chat' or 'runs'
  const [apis, setApis] = useState([])
  const [sessionId, setSessionId] = useState(localStorage.getItem('session_id') || 'default')
  const [messages, setMessages] = useState([])
  const [inputVal, setInputVal] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [isInterrupted, setIsInterrupted] = useState(false)
  const chatEndRef = useRef(null)

  // Runs state
  const [runs, setRuns] = useState([])

  useEffect(() => {
    fetchApis()
    if (view === 'runs') {
      fetchRuns()
    }
  }, [view])

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const fetchApis = async () => {
    try {
      const res = await fetch('/apis')
      const data = await res.json()
      setApis(data)
    } catch (e) {
      console.error('Error fetching APIs', e)
    }
  }

  const fetchRuns = async () => {
    try {
      const res = await fetch('/runs/api')
      const data = await res.json()
      setRuns(data)
    } catch (e) {
      console.error('Error fetching runs', e)
    }
  }

  const handleSend = async () => {
    if (!inputVal.trim()) return

    const newMsg = { text: inputVal, isUser: true }
    setMessages(prev => [...prev, newMsg])
    setInputVal('')
    setIsLoading(true)

    try {
      const res = await fetch('/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: inputVal, session_id: sessionId })
      })
      const data = await res.json()
      const isIntervention = data.response?.includes('INTERVENTION REQUIRED')
      setIsInterrupted(isIntervention)
      setMessages(prev => [...prev, { text: data.response, isUser: false, isIntervention }])
      setSessionId(data.session_id)
      localStorage.setItem('session_id', data.session_id)
    } catch (e) {
      setMessages(prev => [...prev, { text: '❌ Network or server error.', isUser: false }])
    } finally {
      setIsLoading(false)
    }
  }

  const newSession = () => {
    const freshId = 'sess_' + Date.now()
    setSessionId(freshId)
    localStorage.setItem('session_id', freshId)
    setIsInterrupted(false)
    setMessages([{ text: 'New session started. How can I assist you with API testing today?', isUser: false }])
  }

  const formatText = (text) => {
    // Escape HTML first to prevent XSS
    let formatted = text
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");

    // Bold
    formatted = formatted.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');

    // Code blocks
    formatted = formatted.replace(/```(\w+)?\n([\s\S]*?)```/g, (match, lang, code) => {
      return `<pre><code>${code}</code></pre>`;
    });

    const placeholders = [];
    formatted = formatted.replace(/<pre><code>[\s\S]*?<\/code><\/pre>/g, (match) => {
      placeholders.push(match);
      return `__PRE_BLOCK_${placeholders.length - 1}__`;
    });

    formatted = formatted.replace(/\n/g, '<br/>');

    placeholders.forEach((preBlock, i) => {
      formatted = formatted.replace(`__PRE_BLOCK_${i}__`, preBlock);
    });

    return { __html: formatted };
  }

  return (
    <div className="app-container">
      {/* Sidebar */}
      <aside className="sidebar">
        <h2>Discovered APIs</h2>
        <ul className="api-list">
          {apis.map((api, idx) => (
            <li key={idx} className="api-item">
              <span className="api-name">{api.name}</span>
              <span className="api-count">{api.endpoint_count} endpoints</span>
            </li>
          ))}
          {apis.length === 0 && <li className="api-item"><span className="api-count">Loading APIs...</span></li>}
        </ul>
      </aside>

      {/* Main Content */}
      <main className="main-content">
        {/* Topbar */}
        <header className="topbar">
          <div className="session-info">
            <span style={{ color: 'var(--text-secondary)' }}>Session: </span>
            <strong>{sessionId}</strong>
          </div>
          <div className="nav-links">
            <span
              className={`nav-link ${view === 'chat' ? 'active' : ''}`}
              onClick={() => setView('chat')}
            >
              Chat
            </span>
            <span
              className={`nav-link ${view === 'runs' ? 'active' : ''}`}
              onClick={() => setView('runs')}
            >
              Recent Runs
            </span>
            {view === 'chat' && <button className="btn" onClick={newSession}>New Session</button>}
            {view === 'runs' && (
              <>
                <button className="btn" onClick={fetchRuns}>Refresh</button>
                <button
                  className="btn"
                  style={{ background: 'linear-gradient(135deg, #7c3aed, #4f46e5)', marginLeft: '8px' }}
                  onClick={() => window.open(`/report/export?session_id=${sessionId}`, '_blank')}
                >
                  📄 Export PDF
                </button>
              </>
            )}
          </div>
        </header>

        {/* Dynamic View Content */}
        {view === 'chat' ? (
          <div className="chat-container">
            <div className="chat-messages">
              {messages.length === 0 && (
                <div className="message agent">
                  Welcome to LangGraph API Testing Agent. I'm ready to orchestrate your tests!
                </div>
              )}
              {messages.map((m, i) => (
                <div key={i} className={`message ${m.isUser ? 'user' : 'agent'}`}>
                  {m.isUser ? m.text : <div dangerouslySetInnerHTML={formatText(m.text)} />}
                </div>
              ))}
              {isLoading && (
                <div className="message agent">
                  <em>Agent is thinking...</em>
                </div>
              )}
              <div ref={chatEndRef} />
            </div>

            <div className="input-area">
              {isInterrupted && (
                <div style={{
                  padding: '8px 16px',
                  marginBottom: '10px',
                  background: 'rgba(234, 179, 8, 0.1)',
                  border: '1px solid rgba(234, 179, 8, 0.3)',
                  borderRadius: '8px',
                  fontSize: '0.85rem',
                  color: '#fbbf24',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '8px'
                }}>
                  ⚠️ <strong>Payload Review Mode:</strong> Type <code style={{ background: 'rgba(255,255,255,0.1)', padding: '2px 6px', borderRadius: '4px' }}>ok</code> to execute, <code style={{ background: 'rgba(255,255,255,0.1)', padding: '2px 6px', borderRadius: '4px' }}>cancel</code> to abort, paste custom JSON, or ask a question.
                </div>
              )}
              <div className={`input-wrapper ${isInterrupted ? 'intervention-mode' : ''}`}>
                <textarea
                  value={inputVal}
                  onChange={(e) => setInputVal(e.target.value)}
                  placeholder={isInterrupted ? "Type 'ok', 'cancel', paste JSON, or ask a question..." : "Ask me to execute API tests..."}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault();
                      handleSend();
                    }
                  }}
                />
                <button className="send-btn" onClick={handleSend} disabled={isLoading}>
                  <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <line x1="22" y1="2" x2="11" y2="13"></line>
                    <polygon points="22 2 15 22 11 13 2 9 22 2"></polygon>
                  </svg>
                </button>
              </div>
            </div>
          </div>
        ) : (
          <div className="runs-container">
            <table className="runs-table">
              <thead>
                <tr>
                  <th>Session</th>
                  <th>Endpoint</th>
                  <th>Status</th>
                  <th>Verdict</th>
                  <th>Latency</th>
                  <th>Timestamp</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r, i) => (
                  <tr key={i} className="run-row">
                    <td>{r.session}</td>
                    <td style={{ fontFamily: 'monospace' }}>{r.endpoint}</td>
                    <td>{r.status}</td>
                    <td>
                      <span className={`status-badge ${r.verdict === 'PASS' ? 'pass' : (r.verdict === 'FAIL' ? 'fail' : 'unknown')}`}>
                        {r.verdict}
                      </span>
                    </td>
                    <td>{r.latency}ms</td>
                    <td>{r.timestamp}</td>
                  </tr>
                ))}
                {runs.length === 0 && (
                  <tr><td colSpan="6" style={{ textAlign: 'center', opacity: 0.5 }}>No runs found yet.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </main>
    </div>
  )
}

export default App
