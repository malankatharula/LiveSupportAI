from typing import TypedDict, Optional, List


class AgentState(TypedDict):
    session_id: str
    customer_message: str
    conversation_history: List[dict]   # [{role, content}, ...]
    intent: Optional[str]              # classified intent
    ai_response: Optional[str]         # response to send
    should_escalate: bool              # escalate to human?
    escalation_reason: Optional[str]
    ai_attempt_count: int
