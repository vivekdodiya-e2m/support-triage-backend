
from pydantic import BaseModel, Field
from typing import Literal, Optional
from datetime import datetime


class ConversationCreate(BaseModel):
    customer_id: int


class MessageCreate(BaseModel):
    content: str = Field(
        min_length=1,
        max_length=5000
    )


class MessageResponse(BaseModel):
    id: int
    sender_type: str
    sender_name: Optional[str] = None
    content: str
    created_at: Optional[datetime] = None


class ConversationResponse(BaseModel):
    conversation_id: int
    customer_id: int
    current_agent: str
    status: str
    priority: str


class AgentResponseSchema(BaseModel):
    conversation_id: int
    customer: str
    agent: str
    intent: str
    confidence: float
    priority: str
    response: str


class TimelineEvent(BaseModel):
    event_type: str
    id: int
    created_at: Optional[datetime] = None
    data: dict


class TicketResponse(BaseModel):
    id: int
    ticket_number: str
    conversation_id: int
    assigned_team: str
    priority: str
    status: str
    summary: str
    created_at: Optional[datetime] = None


class TicketStatusUpdate(BaseModel):
    status: Literal["open", "resolved"]


class TicketAssignUpdate(BaseModel):
    assigned_team: Literal[
        "human_support",
        "billing_team",
        "tech_ops",
        "sales_team"
    ]


class TicketPriorityUpdate(BaseModel):
    priority: Literal["low", "normal", "high", "urgent"]


class LoginRequest(BaseModel):
    email: str
    password: str = Field(min_length=1)
    role: Literal["customer", "agent", "admin"] = "customer"


class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=160)
    company: str = Field(default="Individual", max_length=160)
    phone: Optional[str] = None
    password: str = Field(min_length=1)


class ConversationRatingCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    feedback: Optional[str] = Field(default=None, max_length=500)
