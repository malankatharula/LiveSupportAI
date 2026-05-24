import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import axios from 'axios'
import { API_BASE } from '../config'
import styles from './LoginPage.module.css'

export default function LoginPage() {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError]       = useState('')
  const [loading, setLoading]   = useState(false)
  const navigate = useNavigate()

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault()
    if (!username || !password) { setError('Fill in all fields'); return }
    setLoading(true); setError('')
    try {
      const form = new FormData()
      form.append('username', username)
      form.append('password', password)
      const res = await axios.post(`${API_BASE}/api/auth/login`, form)
      localStorage.setItem('agent_token', res.data.access_token)
      localStorage.setItem('agent_info', JSON.stringify(res.data.agent))
      navigate('/dashboard')
    } catch {
      setError('Invalid username or password')
      setLoading(false)
    }
  }

  return (
    <div className={styles.root}>
      <div className={styles.bg} />
      <div className={styles.card}>
        <div className={styles.logo}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" strokeWidth="2">
            <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
          </svg>
        </div>
        <h1 className={styles.title}>Agent Dashboard</h1>
        <p className={styles.sub}>LiveSupportAI · Sign in to your account</p>
        <form onSubmit={handleLogin} className={styles.form}>
          <div className={styles.field}>
            <label className={styles.label}>Username</label>
            <input className={styles.input} type="text" placeholder="admin"
              value={username} onChange={e => setUsername(e.target.value)} autoFocus />
          </div>
          <div className={styles.field}>
            <label className={styles.label}>Password</label>
            <input className={styles.input} type="password" placeholder="••••••••"
              value={password} onChange={e => setPassword(e.target.value)} />
          </div>
          {error && <p className={styles.error}>{error}</p>}
          <button className={styles.btn} type="submit" disabled={loading}>
            {loading ? <span className={styles.spinner} /> : 'Sign In'}
          </button>
        </form>
        <p className={styles.hint}>Demo: admin / admin123</p>
      </div>
    </div>
  )
}