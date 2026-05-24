import logging
from langchain_groq import ChatGroq
from langchain_core.messages import SystemMessage, HumanMessage
from agent.state import AgentState
from core.config import settings

logger = logging.getLogger(__name__)

llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    api_key=settings.GROQ_API_KEY,
    temperature=0.3,
    max_tokens=512,
)


async def classify_intent(state: AgentState) -> AgentState:
    """
    Node 1: Classify the customer's intent.
    Returns one of: greeting, faq_shipping, faq_hours, faq_returns,
                    order_status, complaint, refund, technical, angry, other
    """
    prompt = f"""You are an intent classifier for a customer support system.
Classify the customer message into EXACTLY ONE of these intents:
- greeting: hello, hi, thanks, goodbye
- faq_shipping: delivery, shipping, charges, how long
- faq_hours: working hours, opening times, available
- faq_returns: return policy, how to return
- order_status: where is my order, tracking
- complaint: problem, issue, not working, broken
- refund: refund, money back, cancel order
- technical: technical problem, error, bug
- angry: frustrated, angry, CAPS, multiple exclamation marks, rude
- other: anything else

Customer message: "{state['customer_message']}"

Respond with ONLY the intent word, nothing else."""

    response = await llm.ainvoke([HumanMessage(content=prompt)])
    intent = response.content.strip().lower()

    # Validate — fallback to "other" if unexpected
    valid_intents = {
        "greeting", "faq_shipping", "faq_hours", "faq_returns",
        "order_status", "complaint", "refund", "technical", "angry", "other"
    }
    if intent not in valid_intents:
        intent = "other"

    logger.info(f"[{state['session_id']}] Intent classified: {intent}")
    return {**state, "intent": intent}


async def decide_escalation(state: AgentState) -> AgentState:
    """
    Node 2: Decide whether to escalate to a human agent.
    Escalation triggers:
    - Intent is refund, angry, complaint (after 1 attempt)
    - ai_attempt_count >= 2
    """
    intent = state["intent"]
    attempts = state["ai_attempt_count"]

    immediate_escalate = {"refund", "angry"}
    escalate_after_one = {"complaint"}

    should_escalate = False
    reason = None

    if intent in immediate_escalate:
        should_escalate = True
        reason = f"Intent '{intent}' requires human handling"
    elif intent in escalate_after_one and attempts >= 1:
        should_escalate = True
        reason = "Complaint not resolved after first AI attempt"
    elif attempts >= 2:
        should_escalate = True
        reason = "AI failed to resolve after 2 attempts"

    return {**state, "should_escalate": should_escalate, "escalation_reason": reason}


async def generate_response(state: AgentState) -> AgentState:
    """
    Node 3: Generate a helpful AI response (when not escalating).
    """
    history = state.get("conversation_history", [])

    system_prompt = """You are a friendly, professional customer support AI assistant.
Be concise, helpful, and warm. Keep replies under 3 sentences unless explaining something complex.
If you don't know specific details (like exact order numbers), ask the customer for them.
Never make up specific prices, dates, or order details you don't have.
Always end with an offer to help further if appropriate."""

    messages = [SystemMessage(content=system_prompt)]
    for h in history[-6:]:  # Last 6 messages for context
        if h["role"] == "customer":
            messages.append(HumanMessage(content=h["content"]))
        else:
            from langchain_core.messages import AIMessage
            messages.append(AIMessage(content=h["content"]))

    messages.append(HumanMessage(content=state["customer_message"]))

    response = await llm.ainvoke(messages)
    ai_response = response.content.strip()

    return {**state, "ai_response": ai_response}


async def generate_escalation_message(state: AgentState) -> AgentState:
    """
    Node 4: Generate a polite holding message before escalation.
    """
    intent = state["intent"]

    if intent == "refund":
        msg = "I completely understand your concern about the refund. This requires immediate attention from our team. I'm connecting you with a support agent right now — please hold for just a moment."
    elif intent == "angry":
        msg = "I'm truly sorry you're having this experience. You deserve better, and I want to make sure this gets resolved properly. I'm connecting you with one of our agents immediately."
    elif intent == "complaint":
        msg = "I apologize for the trouble you're experiencing. I want to make sure this gets the attention it deserves, so I'm escalating you to one of our support specialists right now."
    else:
        msg = "I want to make sure you get the best help possible. I'm connecting you with a human support agent who can assist you further. Please hold for a moment."

    return {**state, "ai_response": msg}
