import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import axios from 'axios'
import { API_BASE } from '../config'
import styles from './StartPage.module.css'

export default function StartPage() {
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const navigate = useNavigate()

  async function handleStart(e: React.FormEvent) {
    e.preventDefault()
    if (!name.trim()) { setError('Please enter your name'); return }
    setLoading(true)
    setError('')
    try {
      const res = await axios.post(`${API_BASE}/api/chat/start`, {
        customer_name: name.trim(),
        customer_email: email.trim() || undefined,
      })
      navigate(`/chat/${res.data.session_id}`, {
        state: { customerName: name.trim() }
      })
    } catch {
      setError('Could not connect. Please try again.')
      setLoading(false)
    }
  }

  return (
    <div className={styles.root}>
      <div className={styles.bg} />
      <div className={styles.card}>
        <div className={styles.iconWrap}>
          <svg width="32" height="32" viewBox="0 0 32 32" fill="none">
            <rect width="32" height="32" rx="10" fill="var(--accent)" fillOpacity=".15"/>
            <path d="M8 10C8 8.9 8.9 8 10 8h12c1.1 0 2 .9 2 2v8c0 1.1-.9 2-2 2h-4l-4 4v-4h-4c-1.1 0-2-.9-2-2V10z" stroke="var(--accent)" strokeWidth="1.5" strokeLinejoin="round"/>
            <circle cx="12" cy="14" r="1" fill="var(--accent)"/>
            <circle cx="16" cy="14" r="1" fill="var(--accent)"/>
            <circle cx="20" cy="14" r="1" fill="var(--accent)"/>
          </svg>
        </div>
        <h1 className={styles.title}>How can we help?</h1>
        <p className={styles.sub}>Our AI support team is ready. Complex issues get a real human.</p>

        <form onSubmit={handleStart} className={styles.form}>
          <div className={styles.field}>
            <label className={styles.label}>Your name</label>
            <input
              className={styles.input}
              type="text"
              placeholder="e.g. Kasun Perera"
              value={name}
              onChange={e => setName(e.target.value)}
              autoFocus
            />
          </div>
          <div className={styles.field}>
            <label className={styles.label}>Email <span className={styles.optional}>(optional)</span></label>
            <input
              className={styles.input}
              type="email"
              placeholder="kasun@example.com"
              value={email}
              onChange={e => setEmail(e.target.value)}
            />
          </div>

          {error && <p className={styles.error}>{error}</p>}

          <button className={styles.btn} type="submit" disabled={loading}>
            {loading ? <span className={styles.spinner} /> : 'Start Chat'}
          </button>
        </form>

        <div className={styles.footer}>
          <span className={styles.dot} />
          <span>AI responds instantly · Human agents on standby</span>
        </div>
      </div>
    </div>
  )
}