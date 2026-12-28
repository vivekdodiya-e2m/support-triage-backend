
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from app.database import get_db

from app.models import (
    Customer,
    Conversation,
    Message,
    Handoff,
    Ticket
)

from app.api.schemas import (
    ConversationCreate,
    MessageCreate,
    AgentResponseSchema
)

from app.services.orchestrator import process_message


router = APIRouter(prefix="/api", tags=["Support API"])


# --------------------------------------------------
# 1. CREATE CONVERSATION
# --------------------------------------------------

@router.post("/conversations")
def create_conversation(
    payload: ConversationCreate,
    db: Session = Depends(get_db)
):

    customer = db.query(Customer).filter_by(
        id=payload.customer_id
    ).first()

    if not customer:
        raise HTTPException(
            status_code=404,
            detail="Customer not found"
        )

    conversation = Conversation(
        customer_id=customer.id,
        current_agent="router",
        status="open",
        priority="normal"
    )

    try:
        db.add(conversation)
        db.commit()
        db.refresh(conversation)

        return {
            "conversation_id": conversation.id,
            "customer_id": customer.id,
            "customer_name": customer.name,
            "current_agent": conversation.current_agent,
            "status": conversation.status,
            "message": "Conversation created successfully."
        }

    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not create conversation"
        ) from error



# --------------------------------------------------
# 2. LIST ALL CONVERSATIONS
# --------------------------------------------------

@router.get("/conversations")
def list_conversations(
    status: str | None = None,
    db: Session = Depends(get_db)
):
    query = (
        db.query(Conversation, Customer)
        .join(Customer, Conversation.customer_id == Customer.id)
    )

    if status:
        query = query.filter(Conversation.status == status)

    conversations = query.order_by(
        Conversation.created_at.desc()
    ).all()

    return {
        "total": len(conversations),
        "conversations": [
            {
                "conversation_id": conversation.id,
                "customer_id": customer.id,
                "customer_name": customer.name,
                "current_agent": conversation.current_agent,
                "status": conversation.status,
                "priority": conversation.priority,
                "created_at": conversation.created_at
            }
            for conversation, customer in conversations
        ]
    }



# --------------------------------------------------
# 2. SEND CUSTOMER MESSAGE
# --------------------------------------------------

@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=AgentResponseSchema
)
def send_message(
    conversation_id: int,
    payload: MessageCreate,
    db: Session = Depends(get_db)
):

    conversation = db.query(Conversation).filter_by(
        id=conversation_id
    ).first()

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    if conversation.status != "open":
        raise HTTPException(
            status_code=409,
            detail="Conversation is not open"
        )

    try:
        result = process_message(
            db=db,
            customer_id=conversation.customer_id,
            conversation_id=conversation.id,
            message=payload.content.strip()
        )

        return result

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error

    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Database operation failed"
        ) from error


# --------------------------------------------------
# 3. GET CONVERSATION DETAILS
# --------------------------------------------------

@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: int,
    db: Session = Depends(get_db)
):

    conversation = db.query(Conversation).filter_by(
        id=conversation_id
    ).first()

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    return {
        "conversation_id": conversation.id,
        "customer_id": conversation.customer_id,
        "current_agent": conversation.current_agent,
        "status": conversation.status,
        "priority": conversation.priority,
        "created_at": conversation.created_at
    }


# --------------------------------------------------
# 4. GET COMPLETE CONVERSATION TIMELINE
# --------------------------------------------------

@router.get("/conversations/{conversation_id}/timeline")
def get_conversation_timeline(
    conversation_id: int,
    db: Session = Depends(get_db)
):

    conversation = db.query(Conversation).filter_by(
        id=conversation_id
    ).first()

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    messages = db.query(Message).filter_by(
        conversation_id=conversation_id
    ).all()

    handoffs = db.query(Handoff).filter_by(
        conversation_id=conversation_id
    ).all()

    events = []

    for message in messages:
        events.append({
            "event_type": "message",
            "id": message.id,
            "created_at": message.created_at,
            "data": {
                "sender_type": message.sender_type,
                "sender_name": message.sender_name,
                "content": message.content
            }
        })

    for handoff in handoffs:
        events.append({
            "event_type": "handoff",
            "id": handoff.id,
            "created_at": handoff.created_at,
            "data": {
                "from_agent": handoff.from_agent,
                "to_agent": handoff.to_agent,
                "reason": handoff.reason,
                "summary": handoff.summary
            }
        })

    events.sort(
        key=lambda event: (
            event["created_at"] is not None,
            event["created_at"],
            event["id"]
        )
    )

    return {
        "conversation_id": conversation.id,
        "current_agent": conversation.current_agent,
        "status": conversation.status,
        "priority": conversation.priority,
        "timeline": events
    }


# --------------------------------------------------
# 5. LIST HUMAN ESCALATION TICKETS
# --------------------------------------------------

@router.get("/tickets")
def list_tickets(
    status: str | None = None,
    db: Session = Depends(get_db)
):

    query = db.query(Ticket)

    if status:
        query = query.filter(
            Ticket.status == status
        )

    tickets = query.order_by(
        Ticket.created_at.desc()
    ).all()

    return {
        "total": len(tickets),
        "tickets": [
            {
                "id": ticket.id,
                "ticket_number": ticket.ticket_number,
                "conversation_id": ticket.conversation_id,
                "assigned_team": ticket.assigned_team,
                "priority": ticket.priority,
                "status": ticket.status,
                "summary": ticket.summary,
                "created_at": ticket.created_at
            }
            for ticket in tickets
        ]
    }
