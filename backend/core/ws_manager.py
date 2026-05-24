import json
import asyncio
import logging
from datetime import datetime, timezone
from typing import Dict, Set
from fastapi import WebSocket
import redis.asyncio as aioredis

logger = logging.getLogger(__name__)


class ConnectionManager:
    """
    Manages WebSocket connections and pub/sub via Redis.

    Two types of connections:
    - Customer: connected to their session_id channel
    - Agent: connected to ALL channels (receives everything in their queue)

    Redis channels:
    - session:{session_id}  → messages for a specific conversation
    - agents:broadcast      → messages to all connected agents (new conv, escalation)
    """

    def __init__(self):
        # session_id -> WebSocket (one customer per session)
        self.customer_connections: Dict[str, WebSocket] = {}
        # agent_id -> WebSocket
        self.agent_connections: Dict[int, WebSocket] = {}
        # active Redis pubsub listeners per session
        self._pubsub_tasks: Dict[str, asyncio.Task] = {}
        self._agent_pubsub_task: asyncio.Task = None

    # ------------------------------------------------------------------ connect

    async def connect_customer(self, websocket: WebSocket, session_id: str):
        await websocket.accept()
        self.customer_connections[session_id] = websocket
        logger.info(f"Customer connected: {session_id}")

    async def connect_agent(self, websocket: WebSocket, agent_id: int):
        await websocket.accept()
        self.agent_connections[agent_id] = websocket
        logger.info(f"Agent connected: agent_id={agent_id}")

    # --------------------------------------------------------------- disconnect

    def disconnect_customer(self, session_id: str):
        self.customer_connections.pop(session_id, None)
        logger.info(f"Customer disconnected: {session_id}")

    def disconnect_agent(self, agent_id: int):
        self.agent_connections.pop(agent_id, None)
        logger.info(f"Agent disconnected: agent_id={agent_id}")

    # -------------------------------------------------------------------- send

    async def send_to_customer(self, session_id: str, payload: dict):
        ws = self.customer_connections.get(session_id)
        if ws:
            try:
                await ws.send_json(payload)
            except Exception as e:
                logger.warning(f"Failed to send to customer {session_id}: {e}")
                self.disconnect_customer(session_id)

    async def send_to_agent(self, agent_id: int, payload: dict):
        ws = self.agent_connections.get(agent_id)
        if ws:
            try:
                await ws.send_json(payload)
            except Exception as e:
                logger.warning(f"Failed to send to agent {agent_id}: {e}")
                self.disconnect_agent(agent_id)

    async def broadcast_to_all_agents(self, payload: dict):
        dead = []
        for agent_id, ws in self.agent_connections.items():
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(agent_id)
        for aid in dead:
            self.disconnect_agent(aid)

    # ------------------------------------------------------------------ Redis pub/sub

    async def publish(self, redis: aioredis.Redis, channel: str, payload: dict):
        """Publish a message to a Redis channel."""
        await redis.publish(channel, json.dumps(payload))

    async def publish_to_session(self, redis: aioredis.Redis, session_id: str, payload: dict):
        await self.publish(redis, f"session:{session_id}", payload)

    async def publish_to_agents(self, redis: aioredis.Redis, payload: dict):
        await self.publish(redis, "agents:broadcast", payload)

    async def start_session_listener(self, redis: aioredis.Redis, session_id: str):
        """Start listening to a session's Redis channel and forward to WS."""
        if session_id in self._pubsub_tasks:
            return
        task = asyncio.create_task(
            self._listen_session(redis, session_id)
        )
        self._pubsub_tasks[session_id] = task

    async def _listen_session(self, redis: aioredis.Redis, session_id: str):
        pubsub = redis.pubsub()
        await pubsub.subscribe(f"session:{session_id}")
        try:
            async for message in pubsub.listen():
                if message["type"] == "message":
                    payload = json.loads(message["data"])
                    # Forward to customer if connected
                    await self.send_to_customer(session_id, payload)
                    # Forward to any agent currently viewing this session
                    await self._forward_to_session_agents(session_id, payload)
        except asyncio.CancelledError:
            pass
        finally:
            await pubsub.unsubscribe(f"session:{session_id}")
            await pubsub.aclose()
            self._pubsub_tasks.pop(session_id, None)

    async def start_agents_listener(self, redis: aioredis.Redis):
        """Start listening to the agents broadcast channel."""
        if self._agent_pubsub_task and not self._agent_pubsub_task.done():
            return
        self._agent_pubsub_task = asyncio.create_task(
            self._listen_agents(redis)
        )

    async def _listen_agents(self, redis: aioredis.Redis):
        pubsub = redis.pubsub()
        await pubsub.subscribe("agents:broadcast")
        try:
            async for message in pubsub.listen():
                if message["type"] == "message":
                    payload = json.loads(message["data"])
                    await self.broadcast_to_all_agents(payload)
        except asyncio.CancelledError:
            pass
        finally:
            await pubsub.unsubscribe("agents:broadcast")
            await pubsub.aclose()

    async def _forward_to_session_agents(self, session_id: str, payload: dict):
        """Forward to agents who have this session open (tracked in Redis)."""
        # Agents receive all messages via broadcast — filtering happens on frontend
        pass

    async def stop_session_listener(self, session_id: str):
        task = self._pubsub_tasks.get(session_id)
        if task:
            task.cancel()

    def get_online_agent_ids(self) -> Set[int]:
        return set(self.agent_connections.keys())

    def is_customer_online(self, session_id: str) -> bool:
        return session_id in self.customer_connections


# Singleton — imported everywhere
manager = ConnectionManager()
