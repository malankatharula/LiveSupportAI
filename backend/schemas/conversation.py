from pydantic import BaseModel
from datetime import datetime
from typing import Optional, List
from models.conversation import ConversationStatus, MessageSender


class ConversationStart(BaseModel):
    customer_name: str
    customer_email: Optional[str] = None


class ConversationOut(BaseModel):
    id: int
    session_id: str
    customer_name: str
    customer_email: Optional[str]
    issue_summary: Optional[str]
    status: ConversationStatus
    agent_id: Optional[int]
    ai_attempt_count: int
    created_at: datetime
    updated_at: Optional[datetime]
    resolved_at: Optional[datetime]

    model_config = {"from_attributes": True}


class ConversationWithAgent(ConversationOut):
    agent_name: Optional[str] = None


class MessageOut(BaseModel):
    id: int
    conversation_id: int
    sender: MessageSender
    content: str
    is_read: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationDetail(ConversationOut):
    messages: List[MessageOut] = []

    model_config = {"from_attributes": True}


# WebSocket message payloads
class WSMessage(BaseModel):
    type: str          # "message" | "typing" | "read" | "status_change" | "agent_join" | "system"
    session_id: str
    content: Optional[str] = None
    sender: Optional[str] = None
    timestamp: Optional[str] = None
    agent_name: Optional[str] = None
    status: Optional[str] = None
