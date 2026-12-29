
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.schemas import (
    AgentResponseSchema,
    ConversationCreate,
    ConversationRatingCreate,
    LoginRequest,
    MessageCreate,
    SignupRequest,
    TicketAssignUpdate,
    TicketPriorityUpdate,
    TicketStatusUpdate,
)
from app.database import get_db
from app.models import Conversation, Customer, Handoff, Message, Ticket
from app.services.auth import create_access_token, get_current_user, require_roles
from app.services.groq_client import LLMServiceBusyError, get_llm_metrics
from app.services.orchestrator import process_message

router = APIRouter(prefix="/api", tags=["Support API"])


# --------------------------------------------------
# 0. AUTHENTICATION
# --------------------------------------------------

@router.post("/auth/signup")
def signup(
    payload: SignupRequest,
    db: Annotated[Session, Depends(get_db)],
):
    existing = db.query(Customer).filter_by(email=payload.email).first()
    if existing:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists"
        )

    customer = Customer(
        name=payload.name,
        email=payload.email,
        company=payload.company,
        phone=payload.phone,
    )

    try:
        db.add(customer)
        db.commit()
        db.refresh(customer)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not create customer account"
        ) from error

    token_data = {
        "sub": str(customer.id),
        "role": "customer",
        "customer_id": customer.id,
        "name": customer.name,
    }
    access_token = create_access_token(token_data)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        **token_data,
    }


@router.post("/auth/login")
def login(
    payload: LoginRequest,
    db: Annotated[Session, Depends(get_db)],
):
    if payload.role == "customer":
        customer = db.query(Customer).filter_by(email=payload.email).first()
        if not customer:
            raise HTTPException(
                status_code=401,
                detail="Invalid customer credentials"
            )
        token_data = {
            "sub": str(customer.id),
            "role": "customer",
            "customer_id": customer.id,
            "name": customer.name,
        }
    else:
        token_data = {
            "sub": payload.email,
            "role": payload.role,
            "customer_id": None,
            "name": payload.email.split("@")[0],
        }

    access_token = create_access_token(token_data)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        **token_data,
    }


@router.get("/auth/me")
def get_me(
    current_user: Annotated[dict, Depends(get_current_user)],
):
    return current_user


# --------------------------------------------------
# 1. CREATE CONVERSATION
# --------------------------------------------------

@router.post("/conversations")
def create_conversation(
    payload: ConversationCreate,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        dict,
        Depends(require_roles("customer", "admin")),
    ],
):
    if (
        current_user["role"] == "customer"
        and payload.customer_id != current_user.get("customer_id")
    ):
        raise HTTPException(
            status_code=403,
            detail="Customers can only create their own conversations"
        )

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
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[dict, Depends(require_roles("admin"))],
    status: str | None = None,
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
                "rating": conversation.rating,
                "rating_feedback": conversation.rating_feedback,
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
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        dict,
        Depends(require_roles("customer", "admin")),
    ],
):

    conversation = db.query(Conversation).filter_by(
        id=conversation_id
    ).first()

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    if (
        current_user["role"] == "customer"
        and conversation.customer_id != current_user.get("customer_id")
    ):
        raise HTTPException(
            status_code=403,
            detail="Customers can only access their own conversations"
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

    except LLMServiceBusyError as error:
        db.rollback()
        raise HTTPException(
            status_code=error.status_code,
            detail=error.message,
            headers={"Retry-After": str(error.retry_after)}
        ) from error

    except ValueError as error:
        db.rollback()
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

    except Exception as error:
        db.rollback()
        raise HTTPException(
            status_code=502,
            detail="Unable to process message right now. Please try again."
        ) from error


# --------------------------------------------------
# 3. GET CONVERSATION DETAILS
# --------------------------------------------------

@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: int,
    db: Annotated[Session, Depends(get_db)],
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
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        dict,
        Depends(require_roles("customer", "admin")),
    ],
):

    conversation = db.query(Conversation).filter_by(
        id=conversation_id
    ).first()

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    if (
        current_user["role"] == "customer"
        and conversation.customer_id != current_user.get("customer_id")
    ):
        raise HTTPException(
            status_code=403,
            detail="Customers can only access their own conversations"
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
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[dict, Depends(require_roles("admin"))],
    status: str | None = None,
    priority: str | None = None,
    assigned_team: str | None = None,
):

    query = (
        db.query(Ticket, Customer)
        .join(Conversation, Ticket.conversation_id == Conversation.id)
        .join(Customer, Conversation.customer_id == Customer.id)
    )

    if status:
        query = query.filter(
            Ticket.status == status
        )

    if priority:
        query = query.filter(
            Ticket.priority == priority
        )

    if assigned_team:
        query = query.filter(
            Ticket.assigned_team == assigned_team
        )

    rows = query.order_by(
        Ticket.created_at.desc()
    ).all()

    return {
        "total": len(rows),
        "tickets": [
            {
                "id": ticket.id,
                "ticket_number": ticket.ticket_number,
                "conversation_id": ticket.conversation_id,
                "customer_name": customer.name,
                "customer_email": customer.email,
                "assigned_team": ticket.assigned_team,
                "priority": ticket.priority,
                "status": ticket.status,
                "summary": ticket.summary,
                "created_at": ticket.created_at
            }
            for ticket, customer in rows
        ]
    }


@router.get("/handoffs")
def list_handoffs(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[dict, Depends(require_roles("admin"))],
):
    rows = (
        db.query(Handoff, Customer)
        .join(Conversation, Handoff.conversation_id == Conversation.id)
        .join(Customer, Conversation.customer_id == Customer.id)
        .order_by(Handoff.created_at.desc())
        .all()
    )

    return {
        "total": len(rows),
        "handoffs": [
            {
                "id": handoff.id,
                "conversation_id": handoff.conversation_id,
                "customer_name": customer.name,
                "from_agent": handoff.from_agent,
                "to_agent": handoff.to_agent,
                "reason": handoff.reason,
                "summary": handoff.summary,
                "created_at": handoff.created_at,
            }
            for handoff, customer in rows
        ],
    }


# --------------------------------------------------
# 6. UPDATE TICKET STATUS
# --------------------------------------------------

@router.patch("/tickets/{ticket_id}/status")
def update_ticket_status(
    ticket_id: int,
    payload: TicketStatusUpdate,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[dict, Depends(require_roles("admin"))],
):
    ticket = db.query(Ticket).filter_by(id=ticket_id).first()

    if not ticket:
        raise HTTPException(
            status_code=404,
            detail="Ticket not found"
        )

    ticket.status = payload.status
    ticket.resolved_at = (
        datetime.now(UTC)
        if payload.status == "resolved"
        else None
    )

    conversation = db.query(Conversation).filter_by(id=ticket.conversation_id).first()
    if conversation:
        if payload.status == "resolved":
            remaining_open = (
                db.query(Ticket)
                .filter(
                    Ticket.conversation_id == ticket.conversation_id,
                    Ticket.status == "open",
                    Ticket.id != ticket.id,
                )
                .count()
            )
            if remaining_open == 0:
                conversation.status = "human_completed"
        elif conversation.status == "human_completed":
            conversation.status = "open"

    try:
        db.commit()
        db.refresh(ticket)
        return {
            "id": ticket.id,
            "ticket_number": ticket.ticket_number,
            "conversation_id": ticket.conversation_id,
            "conversation_status": conversation.status if conversation else None,
            "assigned_team": ticket.assigned_team,
            "priority": ticket.priority,
            "status": ticket.status,
            "summary": ticket.summary,
            "created_at": ticket.created_at,
            "resolved_at": ticket.resolved_at
        }
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not update ticket status"
        ) from error


# --------------------------------------------------
# 7. ASSIGN TICKET TO TEAM
# --------------------------------------------------

@router.patch("/tickets/{ticket_id}/assign")
def assign_ticket(
    ticket_id: int,
    payload: TicketAssignUpdate,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[dict, Depends(require_roles("admin"))],
):
    ticket = db.query(Ticket).filter_by(id=ticket_id).first()

    if not ticket:
        raise HTTPException(
            status_code=404,
            detail="Ticket not found"
        )

    ticket.assigned_team = payload.assigned_team

    try:
        db.commit()
        db.refresh(ticket)
        return {
            "id": ticket.id,
            "ticket_number": ticket.ticket_number,
            "conversation_id": ticket.conversation_id,
            "assigned_team": ticket.assigned_team,
            "priority": ticket.priority,
            "status": ticket.status,
            "summary": ticket.summary,
            "created_at": ticket.created_at,
            "resolved_at": ticket.resolved_at
        }
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not assign ticket"
        ) from error


# --------------------------------------------------
# 8. UPDATE TICKET PRIORITY
# --------------------------------------------------

@router.patch("/tickets/{ticket_id}/priority")
def update_ticket_priority(
    ticket_id: int,
    payload: TicketPriorityUpdate,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[dict, Depends(require_roles("admin"))],
):
    ticket = db.query(Ticket).filter_by(id=ticket_id).first()

    if not ticket:
        raise HTTPException(
            status_code=404,
            detail="Ticket not found"
        )

    ticket.priority = payload.priority

    try:
        db.commit()
        db.refresh(ticket)
        return {
            "id": ticket.id,
            "ticket_number": ticket.ticket_number,
            "conversation_id": ticket.conversation_id,
            "assigned_team": ticket.assigned_team,
            "priority": ticket.priority,
            "status": ticket.status,
            "summary": ticket.summary,
            "created_at": ticket.created_at,
            "resolved_at": ticket.resolved_at
        }
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not update ticket priority"
        ) from error


# --------------------------------------------------
# 9. SUBMIT CONVERSATION CSAT RATING
# --------------------------------------------------

@router.post("/conversations/{conversation_id}/rating")
def rate_conversation(
    conversation_id: int,
    payload: ConversationRatingCreate,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        dict,
        Depends(require_roles("customer", "admin")),
    ],
):
    conversation = db.query(Conversation).filter_by(id=conversation_id).first()

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    if (
        current_user["role"] == "customer"
        and conversation.customer_id != current_user.get("customer_id")
    ):
        raise HTTPException(
            status_code=403,
            detail="Customers can only rate their own conversations"
        )

    conversation.rating = payload.rating
    conversation.rating_feedback = (payload.feedback or "").strip() or None

    try:
        db.commit()
        db.refresh(conversation)
        return {
            "conversation_id": conversation.id,
            "rating": conversation.rating,
            "rating_feedback": conversation.rating_feedback,
        }
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not save rating"
        ) from error


# --------------------------------------------------
# 10. CLOSE / RESOLVE CONVERSATION
# --------------------------------------------------

@router.post("/conversations/{conversation_id}/close")
def close_conversation(
    conversation_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        dict,
        Depends(require_roles("customer", "admin")),
    ],
):
    conversation = db.query(Conversation).filter_by(id=conversation_id).first()

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    if (
        current_user["role"] == "customer"
        and conversation.customer_id != current_user.get("customer_id")
    ):
        raise HTTPException(
            status_code=403,
            detail="Customers can only close their own conversations"
        )

    if conversation.status != "resolved":
        conversation.status = "resolved"
        db.add(Message(
            conversation_id=conversation.id,
            sender_type="system",
            sender_name="system",
            content="Conversation marked as resolved and closed by customer."
        ))

    try:
        db.commit()
        db.refresh(conversation)
        return {
            "conversation_id": conversation.id,
            "status": conversation.status,
        }
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not close conversation"
        ) from error


# --------------------------------------------------
# 11. LLM PROVIDER METRICS (GROQ VS NVIDIA)
# --------------------------------------------------

@router.get("/metrics/llm")
def llm_metrics(
    current_user: Annotated[dict, Depends(require_roles("admin"))],
):
    return get_llm_metrics()
