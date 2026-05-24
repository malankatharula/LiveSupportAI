export interface AgentInfo {
  id: number
  username: string
  full_name: string
  email: string
  is_admin: boolean
}

export interface Conversation {
  id: number
  session_id: string
  customer_name: string
  customer_email?: string
  issue_summary?: string
  status: 'open' | 'escalated' | 'active' | 'resolved'
  agent_id?: number
  agent_name?: string
  ai_attempt_count: number
  created_at: string
  updated_at?: string
}

export interface Message {
  id: string
  sender: 'customer' | 'ai' | 'agent' | 'system'
  content: string
  timestamp: string
}

export interface Analytics {
  total: number
  open: number
  escalated: number
  active: number
  resolved: number
}