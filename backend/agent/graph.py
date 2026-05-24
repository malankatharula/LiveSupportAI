import logging
from datetime import datetime, timezone
from langgraph.graph import StateGraph, END
from agent.state import AgentState
from agent.nodes import classify_intent, decide_escalation, generate_response, generate_escalation_message
from core.database import AsyncSessionLocal
from core.redis import redis_client
from core.ws_manager import manager
from models.conversation import Conversation, Message, ConversationStatus, MessageSender
from sqlalchemy import select

logger = logging.getLogger(__name__)


def route_after_decision(state: AgentState) -> str:
    """Conditional edge: escalate or respond."""
    return "escalate" if state["should_escalate"] else "respond"


def build_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    graph.add_node("classify", classify_intent)
    graph.add_node("decide", decide_escalation)
    graph.add_node("respond", generate_response)
    graph.add_node("escalate", generate_escalation_message)

    graph.set_entry_point("classify")
    graph.add_edge("classify", "decide")
    graph.add_conditional_edges(
        "decide",
        route_after_decision,
        {"escalate": "escalate", "respond": "respond"},
    )
    graph.add_edge("respond", END)
    graph.add_edge("escalate", END)

    return graph.compile()


# Compiled graph — built once at import
_graph = build_graph()


async def run_agent(session_id: str, customer_message: str):
    """
    Entry point called from the WebSocket router.
    Loads conversation context, runs LangGraph, persists result, notifies via WS.
    """
    # Load conversation + recent history
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Conversation).where(Conversation.session_id == session_id)
        )
        conv = result.scalar_one_or_none()
        if not conv:
            logger.error(f"run_agent: session not found {session_id}")
            return

        # Get last 10 messages for context
        msg_result = await db.execute(
            select(Message)
            .where(Message.conversation_id == conv.id)
            .order_by(Message.created_at.desc())
            .limit(10)
        )
        recent_msgs = list(reversed(msg_result.scalars().all()))

        history = [
            {"role": m.sender.value, "content": m.content}
            for m in recent_msgs
        ]
        attempt_count = conv.ai_attempt_count

    # Build initial state
    initial_state: AgentState = {
        "session_id": session_id,
        "customer_message": customer_message,
        "conversation_history": history,
        "intent": None,
        "ai_response": None,
        "should_escalate": False,
        "escalation_reason": None,
        "ai_attempt_count": attempt_count,
    }

    try:
        final_state = await _graph.ainvoke(initial_state)
    except Exception as e:
        logger.error(f"LangGraph error for {session_id}: {e}")
        final_state = {
            **initial_state,
            "ai_response": "I'm having a bit of trouble right now. Let me connect you with a support agent.",
            "should_escalate": True,
            "escalation_reason": "AI error",
        }

    ai_response = final_state["ai_response"]
    should_escalate = final_state["should_escalate"]

    # Persist AI response + update conversation
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Conversation).where(Conversation.session_id == session_id)
        )
        conv = result.scalar_one_or_none()

        # Save AI message
        msg = Message(
            conversation_id=conv.id,
            sender=MessageSender.AI,
            content=ai_response,
        )
        db.add(msg)

        # Update attempt count
        conv.ai_attempt_count += 1
        conv.updated_at = datetime.now(timezone.utc)

        if should_escalate:
            conv.status = ConversationStatus.ESCALATED
            # Update issue summary from first meaningful message
            if not conv.issue_summary:
                conv.issue_summary = customer_message[:200]

        await db.commit()

    # Send AI response to customer
    await manager.publish_to_session(redis_client, session_id, {
        "type": "message",
        "session_id": session_id,
        "content": ai_response,
        "sender": "ai",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })

    # Notify agents
# Notify agents
    if should_escalate:
        await manager.publish_to_agents(redis_client, {
            "type": "escalation",
            "session_id": session_id,
            "reason": final_state.get("escalation_reason", ""),
            "intent": final_state.get("intent", ""),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        # Also notify the customer's session so their UI updates status
        await manager.publish_to_session(redis_client, session_id, {
            "type": "escalation",
            "session_id": session_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        logger.info(f"[{session_id}] Escalated: {final_state.get('escalation_reason')}")
    else:
        await manager.publish_to_agents(redis_client, {
            "type": "message",
            "session_id": session_id,
            "content": ai_response,
            "sender": "ai",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    logger.info(f"[{session_id}] Agent run complete. Escalated={should_escalate}")
