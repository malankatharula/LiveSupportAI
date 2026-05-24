import { useEffect, useRef, useState, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import axios from 'axios'
import { API_BASE, WS_BASE } from '../config'
import type { AgentInfo, Conversation, Message, Analytics } from '../types'
import styles from './DashboardPage.module.css'

function generateId() { return Math.random().toString(36).slice(2) }

const STATUS_LABEL: Record<string, string> = {
  open: 'AI', escalated: 'Escalated', active: 'Active', resolved: 'Resolved'
}
const STATUS_CLASS: Record<string, string> = {
  open: 'statusOpen', escalated: 'statusEscalated', active: 'statusActive', resolved: 'statusResolved'
}

export default function DashboardPage() {
  const navigate = useNavigate()
  const token = localStorage.getItem('agent_token') || ''
  const agentInfo: AgentInfo = JSON.parse(localStorage.getItem('agent_info') || '{}')

  const [conversations, setConversations] = useState<Conversation[]>([])
  const [activeSession, setActiveSession] = useState<string | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [analytics, setAnalytics] = useState<Analytics | null>(null)
  const [wsConnected, setWsConnected] = useState(false)
  const [isTyping, setIsTyping] = useState(false)
  const [typingCustomer, setTypingCustomer] = useState('')
  const [filter, setFilter] = useState<string>('all')

  const wsRef = useRef<WebSocket | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)
  const typingTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const isTypingRef = useRef(false)

  const authHeaders = { headers: { Authorization: `Bearer ${token}` } }

  // Scroll to bottom
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isTyping])

  // Load queue + analytics
  const loadQueue = useCallback(async () => {
    try {
      const [qRes, aRes] = await Promise.all([
        axios.get(`${API_BASE}/api/chat/queue`, authHeaders),
        axios.get(`${API_BASE}/api/chat/analytics`, authHeaders),
      ])
      setConversations(qRes.data)
      setAnalytics(aRes.data)
    } catch { logout() }
  }, [])

  useEffect(() => { loadQueue() }, [loadQueue])

  // Load conversation history when switching sessions
  useEffect(() => {
    if (!activeSession) return
    axios.get(`${API_BASE}/api/chat/session/${activeSession}`, authHeaders)
      .then(res => {
        const msgs = res.data.messages.map((m: any) => ({
          id: generateId(),
          sender: m.sender,
          content: m.content,
          timestamp: m.created_at,
        }))
        setMessages(msgs)
      })
  }, [activeSession])

  // WebSocket connection
  useEffect(() => {
    const ws = new WebSocket(`${WS_BASE}/ws/agent?token=${token}`)
    wsRef.current = ws

    ws.onopen = () => setWsConnected(true)

    ws.onmessage = (e) => {
      const data = JSON.parse(e.data)

      if (data.type === 'message') {
        // Update active chat if message belongs to current session
        if (data.session_id === activeSession || data.sender === 'agent') {
          setMessages(prev => {
            // Avoid duplicate if we sent it
            const isDup = prev.some(m => m.content === data.content &&
              Math.abs(new Date(m.timestamp).getTime() - new Date(data.timestamp).getTime()) < 2000)
            if (isDup && data.sender === 'agent') return prev
            return [...prev, {
              id: generateId(),
              sender: data.sender,
              content: data.content,
              timestamp: data.timestamp,
            }]
          })
        }
        // Refresh queue for unread indicator
        loadQueue()
      } else if (data.type === 'escalation') {
        loadQueue()
      } else if (data.type === 'status_change') {
        loadQueue()
        setConversations(prev => prev.map(c =>
          c.session_id === data.session_id ? { ...c, status: data.status } : c
        ))
      } else if (data.type === 'typing') {
        if (data.session_id === activeSession && data.sender === 'customer') {
          setIsTyping(data.is_typing)
          setTypingCustomer(data.session_id)
          if (data.is_typing) {
            if (typingTimer.current) clearTimeout(typingTimer.current)
            typingTimer.current = setTimeout(() => setIsTyping(false), 3000)
          }
        }
      }
    }

    ws.onclose = () => setWsConnected(false)
    ws.onerror = () => setWsConnected(false)

    return () => ws.close()
  }, [token, activeSession])

  async function takeConversation(sessionId: string) {
    try {
      await axios.post(`${API_BASE}/api/chat/session/${sessionId}/take`, {}, authHeaders)
      setActiveSession(sessionId)
      loadQueue()
    } catch (e) {
      console.error(e)
    }
  }

  async function resolveConversation(sessionId: string) {
    try {
      await axios.post(`${API_BASE}/api/chat/session/${sessionId}/resolve`, {}, authHeaders)
      setActiveSession(null)
      setMessages([])
      loadQueue()
    } catch (e) { console.error(e) }
  }
  async function deleteConversation(sessionId: string, e: React.MouseEvent) {
  e.stopPropagation()
  if (!confirm('Delete this conversation?')) return
  try {
    await axios.delete(`${API_BASE}/api/chat/session/${sessionId}`, authHeaders)
    if (activeSession === sessionId) { setActiveSession(null); setMessages([]) }
    loadQueue()
  } catch (e) { console.error(e) }
}

async function clearResolved() {
  if (!confirm('Clear all resolved conversations?')) return
  try {
    await axios.delete(`${API_BASE}/api/chat/clear-resolved`, authHeaders)
    loadQueue()
  } catch (e) { console.error(e) }
}

  function sendMessage() {
    const content = input.trim()
    if (!content || !activeSession || !wsConnected) return

    setMessages(prev => [...prev, {
      id: generateId(),
      sender: 'agent',
      content,
      timestamp: new Date().toISOString(),
    }])
    setInput('')
    isTypingRef.current = false
    wsRef.current?.send(JSON.stringify({
      type: 'message',
      session_id: activeSession,
      content,
    }))
  }

  function handleKeyDown(e: React.KeyboardEvent) {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage() }
  }

  function handleInputChange(e: React.ChangeEvent<HTMLTextAreaElement>) {
    setInput(e.target.value)
    if (!isTypingRef.current) {
      isTypingRef.current = true
      wsRef.current?.send(JSON.stringify({ type: 'typing', session_id: activeSession, is_typing: true }))
    }
    if (typingTimer.current) clearTimeout(typingTimer.current)
    typingTimer.current = setTimeout(() => {
      isTypingRef.current = false
      wsRef.current?.send(JSON.stringify({ type: 'typing', session_id: activeSession, is_typing: false }))
    }, 1500)
  }

  function logout() {
    localStorage.removeItem('agent_token')
    localStorage.removeItem('agent_info')
    navigate('/login')
  }

  function formatTime(ts: string) {
    return new Date(ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  }

  function timeAgo(ts: string) {
    const diff = Math.floor((Date.now() - new Date(ts).getTime()) / 1000)
    if (diff < 60) return `${diff}s ago`
    if (diff < 3600) return `${Math.floor(diff/60)}m ago`
    return `${Math.floor(diff/3600)}h ago`
  }

  const activeConv = conversations.find(c => c.session_id === activeSession)

  const filtered = conversations.filter(c => {
    if (filter === 'all') return true
    return c.status === filter
  })

  return (
    <div className={styles.root}>
      {/* Sidebar */}
      <div className={styles.sidebar}>
        {/* Sidebar header */}
       <div className={styles.sidebarHeader}>
  <div className={styles.brand}>
    <div className={styles.brandIcon}>
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" strokeWidth="2">
        <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
      </svg>
    </div>
    <span className={styles.brandName}>LiveSupport</span>
  </div>
  <div style={{display:'flex', alignItems:'center', gap:'8px'}}>
    {agentInfo.is_admin && (
      <button className={styles.clearBtn} onClick={clearResolved} title="Clear all resolved">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <polyline points="3 6 5 6 21 6"/>
          <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>
          <path d="M10 11v6M14 11v6"/>
          <path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>
        </svg>
      </button>
    )}
    <div className={`${styles.wsDot} ${wsConnected ? styles.wsOn : styles.wsOff}`} title={wsConnected ? 'Connected' : 'Disconnected'} />
  </div>
</div>

        {/* Agent info */}
        <div className={styles.agentInfo}>
          <div className={styles.agentAvatar}>{agentInfo.full_name?.[0] || 'A'}</div>
          <div>
            <div className={styles.agentName}>{agentInfo.full_name}</div>
            <div className={styles.agentRole}>{agentInfo.is_admin ? 'Admin' : 'Agent'}</div>
          </div>
          <button className={styles.logoutBtn} onClick={logout} title="Logout">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/>
              <polyline points="16 17 21 12 16 7"/>
              <line x1="21" y1="12" x2="9" y2="12"/>
            </svg>
          </button>
        </div>

        {/* Analytics */}
        {analytics && (
          <div className={styles.stats}>
            <div className={styles.stat}>
              <span className={styles.statVal}>{analytics.open}</span>
              <span className={styles.statLabel}>AI</span>
            </div>
            <div className={styles.stat}>
              <span className={`${styles.statVal} ${styles.statEsc}`}>{analytics.escalated}</span>
              <span className={styles.statLabel}>Escalated</span>
            </div>
            <div className={styles.stat}>
              <span className={`${styles.statVal} ${styles.statActive}`}>{analytics.active}</span>
              <span className={styles.statLabel}>Active</span>
            </div>
            <div className={styles.stat}>
              <span className={styles.statVal}>{analytics.resolved}</span>
              <span className={styles.statLabel}>Resolved</span>
            </div>
          </div>
        )}

        {/* Filter */}
        <div className={styles.filters}>
          {['all','escalated','active','open'].map(f => (
            <button key={f}
              className={`${styles.filterBtn} ${filter === f ? styles.filterActive : ''}`}
              onClick={() => setFilter(f)}>
              {f.charAt(0).toUpperCase() + f.slice(1)}
            </button>
          ))}
        </div>

        {/* Queue */}
        <div className={styles.queue}>
          {filtered.length === 0 && (
            <div className={styles.emptyQueue}>No conversations</div>
          )}
          {filtered.map(conv => (
<div key={conv.session_id}
  className={`${styles.convItem} ${activeSession === conv.session_id ? styles.convActive : ''}`}
  onClick={() => setActiveSession(conv.session_id)}>
  <div className={styles.convTop}>
    <span className={styles.convName}>{conv.customer_name}</span>
    <div style={{display:'flex', alignItems:'center', gap:'6px'}}>
      <span className={`${styles.convStatus} ${styles[STATUS_CLASS[conv.status]]}`}>
        {STATUS_LABEL[conv.status]}
      </span>
      {agentInfo.is_admin && (
        <button className={styles.deleteBtn}
          onClick={(e) => deleteConversation(conv.session_id, e)}
          title="Delete">
          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <polyline points="3 6 5 6 21 6"/>
            <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>
          </svg>
        </button>
      )}
    </div>
  </div>
  <div className={styles.convBottom}>
    <span className={styles.convSummary}>{conv.issue_summary || 'No summary yet'}</span>
    <span className={styles.convTime}>{timeAgo(conv.created_at)}</span>
  </div>
</div>
          ))}
        </div>
      </div>

      {/* Main chat area */}
      <div className={styles.main}>
        {!activeSession ? (
          <div className={styles.noChat}>
            <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="var(--text3)" strokeWidth="1.5">
              <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
            </svg>
            <p>Select a conversation to start</p>
          </div>
        ) : (
          <>
            {/* Chat header */}
            <div className={styles.chatHeader}>
              <div className={styles.chatHeaderLeft}>
                <div className={styles.chatAvatar}>
                  {activeConv?.customer_name?.[0] || '?'}
                </div>
                <div>
                  <div className={styles.chatName}>{activeConv?.customer_name}</div>
                  <div className={styles.chatMeta}>
                    {activeConv?.customer_email && <span>{activeConv.customer_email} · </span>}
                    <span className={`${styles.chatStatus} ${styles[STATUS_CLASS[activeConv?.status || 'open']]}`}>
                      {STATUS_LABEL[activeConv?.status || 'open']}
                    </span>
                  </div>
                </div>
              </div>
              <div className={styles.chatHeaderRight}>
                {activeConv?.status === 'escalated' && (
                  <button className={styles.takeBtn}
                    onClick={() => takeConversation(activeSession)}>
                    Take Over
                  </button>
                )}
                {activeConv?.status === 'active' && activeConv.agent_id === agentInfo.id && (
                  <button className={styles.resolveBtn}
                    onClick={() => resolveConversation(activeSession)}>
                    Resolve
                  </button>
                )}
              </div>
            </div>

            {/* Messages */}
            <div className={styles.messages}>
              {messages.map((msg) => {
                if (msg.sender === 'system') return (
                  <div key={msg.id} className={styles.systemMsg}>{msg.content}</div>
                )
                const isAgent = msg.sender === 'agent'
                return (
                  <div key={msg.id}
                    className={`${styles.msgRow} ${isAgent ? styles.msgRight : styles.msgLeft}`}>
                    <div className={styles.msgGroup}>
                      <div className={`${styles.bubble} ${
                        msg.sender === 'customer' ? styles.bubbleCustomer :
                        msg.sender === 'ai' ? styles.bubbleAi : styles.bubbleAgent
                      }`}>
                        {msg.content}
                      </div>
                      <div className={`${styles.msgMeta} ${isAgent ? styles.msgMetaRight : ''}`}>
                        <span className={styles.msgSender}>
                          {msg.sender === 'ai' ? 'AI' :
                           msg.sender === 'agent' ? 'You' :
                           activeConv?.customer_name}
                        </span>
                        <span>{formatTime(msg.timestamp)}</span>
                      </div>
                    </div>
                  </div>
                )
              })}
              {isTyping && (
                <div className={styles.typingRow}>
                  <div className={styles.typingBubble}>
                    <span className={styles.dot} style={{animationDelay:'0ms'}}/>
                    <span className={styles.dot} style={{animationDelay:'150ms'}}/>
                    <span className={styles.dot} style={{animationDelay:'300ms'}}/>
                    <span className={styles.typingLabel}>customer typing</span>
                  </div>
                </div>
              )}
              <div ref={bottomRef} />
            </div>

            {/* Input */}
            <div className={styles.inputArea}>
              {activeConv?.status !== 'active' ? (
                <div className={styles.inputLocked}>
                  {activeConv?.status === 'escalated'
                    ? 'Click "Take Over" to join this conversation'
                    : activeConv?.status === 'open'
                    ? 'AI is handling this conversation'
                    : 'Conversation resolved'}
                </div>
              ) : (
                <div className={styles.inputWrap}>
                  <textarea
                    className={styles.textarea}
                    placeholder="Reply to customer..."
                    value={input}
                    onChange={handleInputChange}
                    onKeyDown={handleKeyDown}
                    rows={1}
                  />
                  <button className={styles.sendBtn} onClick={sendMessage} disabled={!input.trim()}>
                    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                      <line x1="22" y1="2" x2="11" y2="13"/>
                      <polygon points="22 2 15 22 11 13 2 9 22 2"/>
                    </svg>
                  </button>
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  )
}