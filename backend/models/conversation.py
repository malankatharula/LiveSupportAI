import enum
from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, ForeignKey, Enum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from core.database import Base


class ConversationStatus(str, enum.Enum):
    OPEN = "open"           # AI is handling
    ESCALATED = "escalated" # Waiting for human agent
    ACTIVE = "active"       # Agent is handling
    RESOLVED = "resolved"   # Closed


class MessageSender(str, enum.Enum):
    CUSTOMER = "customer"
    AI = "ai"
    AGENT = "agent"
    SYSTEM = "system"


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(100), unique=True, nullable=False, index=True)
    customer_name = Column(String(100), nullable=False)
    customer_email = Column(String(255), nullable=True)
    issue_summary = Column(String(500), nullable=True)
    status = Column(
        Enum(ConversationStatus),
        default=ConversationStatus.OPEN,
        nullable=False,
        index=True,
    )
    agent_id = Column(Integer, ForeignKey("agents.id"), nullable=True)
    ai_attempt_count = Column(Integer, default=0, nullable=False)
    rating = Column(Integer, nullable=True)  # 1-5 CSAT
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    agent = relationship("Agent", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation", order_by="Message.created_at")


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False, index=True)
    sender = Column(Enum(MessageSender), nullable=False)
    content = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    conversation = relationship("Conversation", back_populates="messages")
