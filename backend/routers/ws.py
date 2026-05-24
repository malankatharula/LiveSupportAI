import json
import logging
from datetime import datetime, timezone
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from sqlalchemy import select
from jose import JWTError, jwt
from core.database import AsyncSessionLocal
from core import redis as redis_module
from core.ws_manager import manager
from core.config import settings
from models.conversation import Conversation, Message, ConversationStatus, MessageSender
from models.agent import Agent

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ws", tags=["websocket"])


async def _save_message(session_id: str, sender: MessageSender, content: str):
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Conversation).where(Conversation.session_id == session_id)
        )
        conv = result.scalar_one_or_none()
        if not conv:
            return None
        msg = Message(conversation_id=conv.id, sender=sender, content=content)
        db.add(msg)
        conv.updated_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(msg)
        return msg


@router.websocket("/customer/{session_id}")
async def customer_ws(websocket: WebSocket, session_id: str):
    # Validate session
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Conversation).where(Conversation.session_id == session_id)
        )
        if not result.scalar_one_or_none():
            await websocket.close(code=4004)
            return

    # Accept first, then do everything else
    await websocket.accept()
    manager.customer_connections[session_id] = websocket

    redis = redis_module.redis_client
    await manager.start_session_listener(redis, session_id)

    try:
        await websocket.send_json({
            "type": "system",
            "content": "Connected to support. How can we help you today?",
            "sender": "system",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
    except Exception as e:
        logger.warning(f"Welcome send failed: {e}")

    logger.info(f"Customer connected: {session_id}")

    try:
        while True:
            data = await websocket.receive_text()
            payload = json.loads(data)
            msg_type = payload.get("type")
            content = payload.get("content", "").strip()

            if msg_type == "message" and content:
                logger.info(f"Customer message [{session_id}]: {content[:50]}")
                await _save_message(session_id, MessageSender.CUSTOMER, content)

                await manager.publish_to_agents(redis, {
                    "type": "message",
                    "session_id": session_id,
                    "content": content,
                    "sender": "customer",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })

                # Check status
                async with AsyncSessionLocal() as db:
                    result = await db.execute(
                        select(Conversation).where(Conversation.session_id == session_id)
                    )
                    conv = result.scalar_one_or_none()

                if conv and conv.status == ConversationStatus.OPEN:
                    logger.info(f"Triggering AI agent for [{session_id}]")
                    from agent.graph import run_agent
                    await run_agent(session_id, content)
                else:
                    logger.info(f"Skipping AI — conv status: {conv.status if conv else 'None'}")

            elif msg_type == "typing":
                await manager.publish_to_agents(redis, {
                    "type": "typing",
                    "session_id": session_id,
                    "sender": "customer",
                    "is_typing": payload.get("is_typing", False),
                })

            elif msg_type == "read":
                await manager.publish_to_agents(redis, {
                    "type": "read",
                    "session_id": session_id,
                    "sender": "customer",
                })

    except WebSocketDisconnect:
        manager.disconnect_customer(session_id)
        logger.info(f"Customer disconnected: {session_id}")
    except Exception as e:
        logger.error(f"Customer WS error [{session_id}]: {e}", exc_info=True)
        manager.disconnect_customer(session_id)


@router.websocket("/agent")
async def agent_ws(websocket: WebSocket, token: str = Query(...)):
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        agent_id = int(payload.get("sub"))
    except (JWTError, ValueError):
        await websocket.close(code=4001)
        return

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Agent).where(Agent.id == agent_id))
        agent = result.scalar_one_or_none()
        if not agent or not agent.is_active:
            await websocket.close(code=4001)
            return

    # Accept first
    await websocket.accept()
    manager.agent_connections[agent_id] = websocket

    redis = redis_module.redis_client
    await manager.start_agents_listener(redis)

    try:
        await websocket.send_json({
            "type": "system",
            "content": f"Connected as {agent.full_name}",
            "agent_name": agent.full_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
    except Exception as e:
        logger.warning(f"Agent welcome send failed: {e}")

    logger.info(f"Agent connected: agent_id={agent_id}")

    try:
        while True:
            data = await websocket.receive_text()
            payload = json.loads(data)
            msg_type = payload.get("type")
            session_id = payload.get("session_id")
            content = payload.get("content", "").strip()

            if msg_type == "message" and content and session_id:
                await _save_message(session_id, MessageSender.AGENT, content)

                await manager.publish_to_session(redis, session_id, {
                    "type": "message",
                    "session_id": session_id,
                    "content": content,
                    "sender": "agent",
                    "agent_name": agent.full_name,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })

                await manager.publish_to_agents(redis, {
                    "type": "message",
                    "session_id": session_id,
                    "content": content,
                    "sender": "agent",
                    "agent_name": agent.full_name,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })

            elif msg_type == "typing" and session_id:
                await manager.publish_to_session(redis, session_id, {
                    "type": "typing",
                    "session_id": session_id,
                    "sender": "agent",
                    "agent_name": agent.full_name,
                    "is_typing": payload.get("is_typing", False),
                })

            elif msg_type == "read" and session_id:
                await manager.publish_to_session(redis, session_id, {
                    "type": "read",
                    "session_id": session_id,
                    "sender": "agent",
                })

    except WebSocketDisconnect:
        manager.disconnect_agent(agent_id)
        logger.info(f"Agent disconnected: agent_id={agent_id}")
    except Exception as e:
        logger.error(f"Agent WS error [agent_id={agent_id}]: {e}", exc_info=True)
        manager.disconnect_agent(agent_id)