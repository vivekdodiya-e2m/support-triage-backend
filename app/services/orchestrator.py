
from datetime import datetime, timedelta, timezone
import re
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    Customer,
    Conversation,
    Message,
    Handoff,
    Ticket
)

from app.agents.router import route_conversation
from app.agents.billing import billing_agent
from app.agents.technical import technical_agent
from app.agents.sales import sales_agent


GREETING_PATTERN = re.compile(
    r"^\s*(?:h+i+|h+e+y+|h+e+l+l+o+|yo+|sup|good\s+(?:morning|afternoon|evening)|thanks?(?:\s+you)?|thank\s+you|ok+a*y*|bye+)[\s!.?]*$",
    re.IGNORECASE,
)

TICKET_NEGATION_PATTERN = re.compile(
    r"\b(?:don'?t|do\s+not|did\s+not|didn'?t|never|no\s+need\s+to|without)\s+"
    r"(?:\w+\s+){0,2}(?:create|open|raise|file|log|submit|make|generate|want|need|register)?\s*"
    r"(?:a\s+|an\s+|any\s+|support\s+)?(?:ticke?t+s?|tikets?|tkt)\b"
    r"|\bno\s+(?:support\s+)?(?:ticke?t+s?|tikets?|tkt)\b",
    re.IGNORECASE,
)

TICKET_REQUEST_PATTERN = re.compile(
    r"\b(?:create|open|raise|file|log|submit|make|generate|start|register)\b"
    r"(?:\s+\w+){0,3}\s+(?:ticke?t+s?|tikets?|tkt)\b"
    r"|\b(?:want|need|give\s+me|send\s+me)\s+(?:a\s+|an\s+|me\s+a\s+)?(?:support\s+)?(?:ticke?t+s?|tikets?|tkt)\b",
    re.IGNORECASE,
)

TEAM_BY_AGENT = {
    "billing": "billing_team",
    "technical": "tech_ops",
    "sales": "sales_team",
}


INVOICE_NUMBER_PATTERN = re.compile(r"\b(INV-\d+)\b", re.IGNORECASE)
DOMAIN_PATTERN = re.compile(
    r"\b([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9-]+)*\.[a-z]{2,})\b",
    re.IGNORECASE,
)
ISO_DATETIME_PATTERN = re.compile(
    r"\b(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2})?)\b"
)
TOMORROW_TIME_PATTERN = re.compile(
    r"\btomorrow(?:\s+at)?\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b",
    re.IGNORECASE,
)


def _extract_invoice_number(text: str) -> str | None:
    match = INVOICE_NUMBER_PATTERN.search(text)
    return match.group(1).upper() if match else None


def _extract_domain(text: str) -> str | None:
    match = DOMAIN_PATTERN.search(text)
    return match.group(1).lower() if match else None


def _extract_scheduled_at(text: str) -> datetime | None:
    iso_match = ISO_DATETIME_PATTERN.search(text)
    if iso_match:
        raw = iso_match.group(1).replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            pass

    tm_match = TOMORROW_TIME_PATTERN.search(text)
    if tm_match:
        hour = int(tm_match.group(1))
        minute = int(tm_match.group(2) or 0)
        ampm = (tm_match.group(3) or "").lower()
        if ampm == "pm" and hour < 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            now = datetime.now(timezone.utc)
            target = (now + timedelta(days=1)).replace(
                hour=hour, minute=minute, second=0, microsecond=0
            )
            return target

    return None


def _is_greeting(text: str) -> bool:
    return bool(GREETING_PATTERN.match(text.strip()))


def _is_ticket_request(text: str) -> bool:
    cleaned = text.strip()
    if TICKET_NEGATION_PATTERN.search(cleaned):
        return False
    return bool(TICKET_REQUEST_PATTERN.search(cleaned))


def process_message(
    db: Session,
    customer_id: int,
    message: str,
    conversation_id: int | None = None
) -> dict:

    # 1. Validate customer
    customer = db.query(Customer).filter_by(
        id=customer_id
    ).first()

    if not customer:
        raise ValueError("Customer not found.")

    # 2. Find or create conversation
    if conversation_id is not None:
        conversation = db.query(Conversation).filter_by(
            id=conversation_id,
            customer_id=customer_id
        ).first()

        if not conversation:
            raise ValueError("Conversation not found.")
    else:
        conversation = Conversation(
            customer_id=customer_id,
            current_agent="router",
            status="open",
            priority="normal"
        )

        db.add(conversation)
        db.flush()

    # 3. Load previous conversation history
    previous_messages = (
        db.query(Message)
        .filter_by(conversation_id=conversation.id)
        .order_by(Message.id.asc())
        .all()
    )

    history = [
        {
            "sender": msg.sender_type,
            "content": msg.content
        }
        for msg in previous_messages
        if msg.sender_type != "system"
    ]

    # 4. Save incoming customer message
    db.add(Message(
        conversation_id=conversation.id,
        sender_type="customer",
        sender_name=customer.name,
        content=message
    ))

    # Fast-path for pure greetings so they never create bogus human tickets
    # or waste LLM rate-limit quota.
    if _is_greeting(message):
        lower = message.strip().lower()
        if lower.startswith(("thank", "ok", "bye")):
            answer = (
                "You're welcome! Let me know if you need any help with "
                "billing, technical issues, or hosting plans."
            )
            intent = "acknowledgement"
        else:
            answer = (
                f"Hi {customer.name}! How can I help you today? "
                "I can assist with billing/invoices, website technical issues, "
                "or hosting plans & upgrades."
            )
            intent = "greeting"

        db.add(Message(
            conversation_id=conversation.id,
            sender_type="agent",
            sender_name="assistant",
            content=answer
        ))
        db.commit()
        db.refresh(conversation)

        return {
            "conversation_id": conversation.id,
            "customer": customer.name,
            "agent": "assistant",
            "intent": intent,
            "confidence": 1.0,
            "priority": conversation.priority,
            "response": answer
        }

    try:
        # Fast-path for explicit ticket-creation requests so they immediately
        # create a real persisted ticket and return its TKT-* ID without
        # risking router misclassification or specialist hallucination.
        if _is_ticket_request(message):
            previous_agent = conversation.current_agent
            assigned_team = TEAM_BY_AGENT.get(previous_agent, "human_support")
            ticket_priority = (
                "urgent" if conversation.priority == "urgent" else "high"
            )
            reason = "Customer explicitly requested a support ticket."

            conversation.priority = ticket_priority

            if previous_agent != "human":
                db.add(Handoff(
                    conversation_id=conversation.id,
                    from_agent=previous_agent,
                    to_agent="human",
                    reason=reason,
                    summary=(
                        f"Customer: {customer.name}. "
                        f"Previous agent: {previous_agent}. "
                        f"New intent: ticket_request. "
                        f"Reason: {reason} "
                        f"Latest message: {message}"
                    )
                ))

            conversation.current_agent = "human"

            existing_ticket = (
                db.query(Ticket)
                .filter_by(conversation_id=conversation.id, status="open")
                .first()
            )

            if existing_ticket:
                answer = (
                    f"Your request is already escalated to our human "
                    f"support team under ticket {existing_ticket.ticket_number} "
                    f"(assigned to {existing_ticket.assigned_team}). "
                    f"Our team has your updated conversation history."
                )
            else:
                ticket = Ticket(
                    ticket_number=f"TKT-{uuid4().hex[:8].upper()}",
                    conversation_id=conversation.id,
                    assigned_team=assigned_team,
                    priority=ticket_priority,
                    status="open",
                    summary=(
                        f"Customer: {customer.name}\n"
                        f"Intent: ticket_request\n"
                        f"Reason: {reason}\n"
                        f"Conversation history:\n"
                        + "\n".join(
                            f"{item['sender']}: {item['content']}"
                            for item in history
                        )
                        + f"\ncustomer: {message}"
                    )
                )

                db.add(ticket)

                answer = (
                    f"Your support ticket has been created and assigned to "
                    f"{assigned_team}. Your ticket reference is "
                    f"{ticket.ticket_number}. Our team will review your "
                    f"conversation history and follow up shortly."
                )

            db.add(Message(
                conversation_id=conversation.id,
                sender_type="human",
                sender_name="human",
                content=answer
            ))

            db.commit()
            db.refresh(conversation)

            return {
                "conversation_id": conversation.id,
                "customer": customer.name,
                "agent": "human",
                "intent": "ticket_request",
                "confidence": 1.0,
                "priority": conversation.priority,
                "response": answer
            }

        # 5. Ask router to classify the conversation
        decision = route_conversation(
            message=message,
            conversation_history=history
        )

        target_agent = decision.target_agent
        previous_agent = conversation.current_agent

        conversation.priority = decision.priority

        # 6. Record handoff when agent changes
        if target_agent != previous_agent:

            summary = (
                f"Customer: {customer.name}. "
                f"Previous agent: {previous_agent}. "
                f"New intent: {decision.intent}. "
                f"Reason: {decision.reason}. "
                f"Latest message: {message}"
            )

            db.add(Handoff(
                conversation_id=conversation.id,
                from_agent=previous_agent,
                to_agent=target_agent,
                reason=decision.reason,
                summary=summary
            ))

        conversation.current_agent = target_agent

        # 7. Handle human escalation
        if target_agent == "human":

            existing_ticket = (
                db.query(Ticket)
                .filter_by(conversation_id=conversation.id, status="open")
                .first()
            )

            if existing_ticket:
                answer = (
                    f"Your request is already escalated to our human "
                    f"support team under ticket {existing_ticket.ticket_number}. "
                    f"Our team has your updated conversation history."
                )
            else:
                ticket = Ticket(
                    ticket_number=f"TKT-{uuid4().hex[:8].upper()}",
                    conversation_id=conversation.id,
                    assigned_team="human_support",
                    priority=decision.priority,
                    status="open",
                    summary=(
                        f"Customer: {customer.name}\n"
                        f"Intent: {decision.intent}\n"
                        f"Reason: {decision.reason}\n"
                        f"Conversation history:\n"
                        + "\n".join(
                            f"{item['sender']}: {item['content']}"
                            for item in history
                        )
                        + f"\ncustomer: {message}"
                    )
                )

                db.add(ticket)

                answer = (
                    f"Your request has been escalated to our human "
                    f"support team. Your ticket reference is "
                    f"{ticket.ticket_number}. Our team can review "
                    f"your conversation history."
                )

        # 8. Dispatch to appropriate specialist
        elif target_agent == "billing":

            answer = billing_agent(
                db=db,
                customer_id=customer_id,
                message=message,
                invoice_number=_extract_invoice_number(message)
            )

        elif target_agent == "technical":

            answer = technical_agent(
                db=db,
                customer_id=customer_id,
                message=message,
                domain=_extract_domain(message)
            )

        elif target_agent == "sales":

            sales_result = sales_agent(
                db=db,
                customer_id=customer_id,
                conversation_id=conversation.id,
                message=message,
                scheduled_at=_extract_scheduled_at(message)
            )

            answer = sales_result["message"]

        else:
            raise ValueError(
                f"Unsupported agent: {target_agent}"
            )

        # 9. Persist agent response and state changes
        db.add(Message(
            conversation_id=conversation.id,
            sender_type="human" if target_agent == "human" else "agent",
            sender_name=target_agent,
            content=answer
        ))

        db.commit()
        db.refresh(conversation)

        return {
            "conversation_id": conversation.id,
            "customer": customer.name,
            "agent": target_agent,
            "intent": decision.intent,
            "confidence": decision.confidence,
            "priority": decision.priority,
            "response": answer
        }
    except Exception:
        db.rollback()
        raise
