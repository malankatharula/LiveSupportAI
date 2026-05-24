export interface Message {
  id: string
  sender: 'customer' | 'ai' | 'agent' | 'system'
  content: string
  timestamp: string
}

export interface ConversationSession {
  id: number
  session_id: string
  customer_name: string
  status: 'open' | 'escalated' | 'active' | 'resolved'
}