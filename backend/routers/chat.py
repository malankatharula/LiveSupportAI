import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc
from sqlalchemy.orm import selectinload
from core.database import get_db
from core.auth import get_current_agent
from core.redis import get_redis
from core.ws_manager import manager
from models.agent import Agent
from models.conversation import Conversation, Message, ConversationStatus, MessageSender
from schemas.conversation import (
    ConversationStart, ConversationOut, ConversationDetail,
    MessageOut, ConversationWithAgent,
)
from typing import List, Optional

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("/start", response_model=ConversationOut, status_code=201)
async def start_conversation(
    data: ConversationStart,
    db: AsyncSession = Depends(get_db),
):
    """Customer starts a new support session."""
    session_id = str(uuid.uuid4())
    conv = Conversation(
        session_id=session_id,
        customer_name=data.customer_name,
        customer_email=data.customer_email,
        status=ConversationStatus.OPEN,
    )
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return conv


@router.get("/session/{session_id}", response_model=ConversationDetail)
async def get_conversation(session_id: str, db: AsyncSession = Depends(get_db)):
    """Get full conversation with message history."""
    result = await db.execute(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.session_id == session_id)
    )
    conv = result.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv


@router.get("/queue", response_model=List[ConversationWithAgent])
async def get_queue(
    status: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    """Agent: get all conversations, optionally filtered by status."""
    query = select(Conversation).order_by(desc(Conversation.created_at))
    if status:
        query = query.where(Conversation.status == status)
    else:
        # Exclude resolved by default
        query = query.where(Conversation.status != ConversationStatus.RESOLVED)

    result = await db.execute(query)
    convs = result.scalars().all()

    out = []
    for c in convs:
        d = ConversationWithAgent.model_validate(c)
        if c.agent_id:
            agent_res = await db.execute(select(Agent).where(Agent.id == c.agent_id))
            a = agent_res.scalar_one_or_none()
            if a:
                d.agent_name = a.full_name
        out.append(d)
    return out


@router.post("/session/{session_id}/take", response_model=ConversationOut)
async def agent_take_conversation(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
    redis=Depends(get_redis),
):
    """Agent claims an escalated conversation."""
    result = await db.execute(
        select(Conversation).where(Conversation.session_id == session_id)
    )
    conv = result.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    conv.agent_id = current_agent.id
    conv.status = ConversationStatus.ACTIVE
    await db.commit()
    await db.refresh(conv)

    # Notify customer that agent has joined
    payload = {
        "type": "agent_join",
        "session_id": session_id,
        "agent_name": current_agent.full_name,
        "content": f"{current_agent.full_name} has joined the chat.",
        "sender": "system",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    await manager.publish_to_session(redis, session_id, payload)
    await manager.publish_to_agents(redis, {
        "type": "status_change",
        "session_id": session_id,
        "status": "active",
        "agent_name": current_agent.full_name,
    })
    return conv


@router.post("/session/{session_id}/resolve", response_model=ConversationOut)
async def resolve_conversation(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
    redis=Depends(get_redis),
):
    """Agent marks conversation as resolved."""
    result = await db.execute(
        select(Conversation).where(Conversation.session_id == session_id)
    )
    conv = result.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    conv.status = ConversationStatus.RESOLVED
    conv.resolved_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(conv)

    payload = {
        "type": "status_change",
        "session_id": session_id,
        "status": "resolved",
        "content": "This conversation has been resolved. Thank you!",
        "sender": "system",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    await manager.publish_to_session(redis, session_id, payload)
    await manager.publish_to_agents(redis, {
        "type": "status_change",
        "session_id": session_id,
        "status": "resolved",
    })
    return conv


@router.get("/analytics", dependencies=[Depends(get_current_agent)])
async def get_analytics(db: AsyncSession = Depends(get_db)):
    """Dashboard analytics summary."""
    total = await db.execute(select(func.count(Conversation.id)))
    open_count = await db.execute(
        select(func.count(Conversation.id)).where(
            Conversation.status == ConversationStatus.OPEN
        )
    )
    escalated = await db.execute(
        select(func.count(Conversation.id)).where(
            Conversation.status == ConversationStatus.ESCALATED
        )
    )
    resolved = await db.execute(
        select(func.count(Conversation.id)).where(
            Conversation.status == ConversationStatus.RESOLVED
        )
    )
    active = await db.execute(
        select(func.count(Conversation.id)).where(
            Conversation.status == ConversationStatus.ACTIVE
        )
    )
    return {
        "total": total.scalar(),
        "open": open_count.scalar(),
        "escalated": escalated.scalar(),
        "active": active.scalar(),
        "resolved": resolved.scalar(),
    }
@router.delete("/session/{session_id}", dependencies=[Depends(get_current_agent)])
async def delete_conversation(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    if not current_agent.is_admin:
        raise HTTPException(status_code=403, detail="Admin only")
    result = await db.execute(
        select(Conversation).where(Conversation.session_id == session_id)
    )
    conv = result.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Not found")
    # Delete messages first
    from sqlalchemy import delete
    await db.execute(delete(Message).where(Message.conversation_id == conv.id))
    await db.delete(conv)
    await db.commit()
    return {"deleted": session_id}


@router.delete("/clear-resolved", dependencies=[Depends(get_current_agent)])
async def clear_resolved(
    db: AsyncSession = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    if not current_agent.is_admin:
        raise HTTPException(status_code=403, detail="Admin only")
    from sqlalchemy import delete
    result = await db.execute(
        select(Conversation).where(Conversation.status == ConversationStatus.RESOLVED)
    )
    resolved = result.scalars().all()
    count = 0
    for conv in resolved:
        await db.execute(delete(Message).where(Message.conversation_id == conv.id))
        await db.delete(conv)
        count += 1
    await db.commit()
    return {"cleared": count}