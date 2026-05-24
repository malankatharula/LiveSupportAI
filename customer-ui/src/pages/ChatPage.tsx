import { useEffect, useRef, useState, useCallback } from 'react'
import { useParams, useLocation, useNavigate } from 'react-router-dom'
import { WS_BASE, API_BASE } from '../config'
import type { Message, ConversationSession } from '../types'
import styles from './ChatPage.module.css'

function generateId() { return Math.random().toString(36).slice(2) }

function Avatar({ sender }: { sender: string }) {
  if (sender === 'ai') return (
    <div className={`${styles.avatar} ${styles.avatarAi}`}>
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <path d="M12 2a4 4 0 0 1 4 4v2h2a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2V6a4 4 0 0 1 4-4z"/>
        <circle cx="9" cy="13" r="1" fill="currentColor" stroke="none"/>
        <circle cx="15" cy="13" r="1" fill="currentColor" stroke="none"/>
      </svg>
    </div>
  )
  if (sender === 'agent') return (
    <div className={`${styles.avatar} ${styles.avatarAgent}`}>
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/>
        <circle cx="12" cy="7" r="4"/>
      </svg>
    </div>
  )
  return null
}

function TypingIndicator({ name }: { name?: string }) {
  return (
    <div className={styles.typingWrap}>
      <Avatar sender="agent" />
      <div className={styles.typingBubble}>
        <span className={styles.typingDot} style={{ animationDelay: '0ms' }} />
        <span className={styles.typingDot} style={{ animationDelay: '150ms' }} />
        <span className={styles.typingDot} style={{ animationDelay: '300ms' }} />
        {name && <span className={styles.typingName}>{name} is typing</span>}
      </div>
    </div>
  )
}

export default function ChatPage() {
  const { sessionId } = useParams<{ sessionId: string }>()
  const location = useLocation()
  const navigate = useNavigate()
  const customerName = location.state?.customerName || 'You'

  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [connected, setConnected] = useState(false)
  const [status, setStatus] = useState<'open' | 'escalated' | 'active' | 'resolved'>('open')
  const [agentName, setAgentName] = useState<string | null>(null)
  const [isTyping, setIsTyping] = useState(false)
  const [typingAgent, setTypingAgent] = useState<string | undefined>()

  const wsRef = useRef<WebSocket | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)
  const typingTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const isTypingRef = useRef(false)

  // Scroll to bottom on new messages
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isTyping])

  // Connect WebSocket
  useEffect(() => {
    if (!sessionId) { navigate('/'); return }

    const ws = new WebSocket(`${WS_BASE}/ws/customer/${sessionId}`)
    wsRef.current = ws

    ws.onopen = () => setConnected(true)

    ws.onmessage = (e) => {
      const data = JSON.parse(e.data)

      if (data.type === 'message') {
        setMessages(prev => [...prev, {
          id: generateId(),
          sender: data.sender,
          content: data.content,
          timestamp: data.timestamp,
        }])
        // Clear typing when AI/agent sends message
        if (data.sender === 'ai' || data.sender === 'agent') {
          setIsTyping(false)
        }
      } else if (data.type === 'system' || data.type === 'agent_join') {
        setMessages(prev => [...prev, {
          id: generateId(),
          sender: 'system',
          content: data.content,
          timestamp: data.timestamp || new Date().toISOString(),
        }])
        if (data.type === 'agent_join') {
          setAgentName(data.agent_name)
          setStatus('active')
        }
      } else if (data.type === 'typing') {
        if (data.sender === 'agent') {
          setIsTyping(data.is_typing)
          setTypingAgent(data.agent_name)
        }
      } else if (data.type === 'status_change') {
        setStatus(data.status)
        if (data.status === 'resolved') {
          setMessages(prev => [...prev, {
            id: generateId(),
            sender: 'system',
            content: data.content || 'This conversation has been resolved. Thank you!',
            timestamp: new Date().toISOString(),
          }])
        }
      } else if (data.type === 'escalation') {
        setStatus('escalated')
      }
    }

    ws.onclose = () => setConnected(false)
    ws.onerror = () => setConnected(false)

    return () => ws.close()
  }, [sessionId, navigate])

  const sendTyping = useCallback((typing: boolean) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'typing', is_typing: typing }))
    }
  }, [])

  function handleInputChange(e: React.ChangeEvent<HTMLTextAreaElement>) {
    setInput(e.target.value)
    if (!isTypingRef.current) {
      isTypingRef.current = true
      sendTyping(true)
    }
    if (typingTimer.current) clearTimeout(typingTimer.current)
    typingTimer.current = setTimeout(() => {
      isTypingRef.current = false
      sendTyping(false)
    }, 1500)
  }

  function sendMessage() {
    const content = input.trim()
    if (!content || !connected || status === 'resolved') return

    // Optimistically add customer message
    setMessages(prev => [...prev, {
      id: generateId(),
      sender: 'customer',
      content,
      timestamp: new Date().toISOString(),
    }])
    setInput('')
    isTypingRef.current = false
    sendTyping(false)

    // Show AI thinking indicator briefly
    setIsTyping(true)

    wsRef.current!.send(JSON.stringify({ type: 'message', content }))
  }

  function handleKeyDown(e: React.KeyboardEvent) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      sendMessage()
    }
  }

  function formatTime(ts: string) {
    return new Date(ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  }

  const statusLabel = {
    open: 'AI Support',
    escalated: 'Connecting to agent...',
    active: agentName ? `${agentName} · Agent` : 'Agent',
    resolved: 'Resolved',
  }[status]

  const statusColor = {
    open: styles.statusAi,
    escalated: styles.statusEscalated,
    active: styles.statusActive,
    resolved: styles.statusResolved,
  }[status]

  return (
    <div className={styles.root}>
      <div className={styles.bg} />

      <div className={styles.window}>
        {/* Header */}
        <div className={styles.header}>
          <div className={styles.headerLeft}>
            <div className={styles.brandIcon}>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" strokeWidth="2">
                <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
              </svg>
            </div>
            <div>
              <div className={styles.brandName}>Support</div>
              <div className={`${styles.statusBadge} ${statusColor}`}>
                <span className={styles.statusDot} />
                {statusLabel}
              </div>
            </div>
          </div>
          <div className={styles.headerRight}>
            <span className={`${styles.connDot} ${connected ? styles.connOnline : styles.connOffline}`} />
          </div>
        </div>

        {/* Messages */}
        <div className={styles.messages}>
          {messages.length === 0 && connected && (
            <div className={styles.emptyState}>
              <p>Connected! Describe your issue and we'll help right away.</p>
            </div>
          )}

          {messages.map((msg, i) => {
            if (msg.sender === 'system') return (
              <div key={msg.id} className={styles.systemMsg}
                style={{ animationDelay: `${i * 0.03}s` }}>
                {msg.content}
              </div>
            )

            const isCustomer = msg.sender === 'customer'
            return (
              <div key={msg.id}
                className={`${styles.msgRow} ${isCustomer ? styles.msgRowRight : styles.msgRowLeft}`}
                style={{ animationDelay: `${i * 0.03}s` }}>
                {!isCustomer && <Avatar sender={msg.sender} />}
                <div className={styles.msgGroup}>
                  <div className={`${styles.bubble} ${
                    isCustomer ? styles.bubbleCustomer :
                    msg.sender === 'ai' ? styles.bubbleAi : styles.bubbleAgent
                  }`}>
                    {msg.content}
                  </div>
                  <div className={`${styles.meta} ${isCustomer ? styles.metaRight : ''}`}>
                    {!isCustomer && (
                      <span className={styles.senderLabel}>
                        {msg.sender === 'ai' ? 'AI' : agentName || 'Agent'}
                      </span>
                    )}
                    <span>{formatTime(msg.timestamp)}</span>
                  </div>
                </div>
              </div>
            )
          })}

          {isTyping && <TypingIndicator name={typingAgent} />}
          <div ref={bottomRef} />
        </div>

        {/* Input */}
        <div className={styles.inputArea}>
          {status === 'resolved' ? (
            <div className={styles.resolvedBanner}>
              ✓ Conversation resolved — <button onClick={() => navigate('/')}>Start new chat</button>
            </div>
          ) : (
            <div className={styles.inputWrap}>
              <textarea
                className={styles.textarea}
                placeholder={connected ? 'Type your message...' : 'Connecting...'}
                value={input}
                onChange={handleInputChange}
                onKeyDown={handleKeyDown}
                disabled={!connected}
                rows={1}
              />
              <button
                className={styles.sendBtn}
                onClick={sendMessage}
                disabled={!input.trim() || !connected}>
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <line x1="22" y1="2" x2="11" y2="13"/>
                  <polygon points="22 2 15 22 11 13 2 9 22 2"/>
                </svg>
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}