
from sqlalchemy import (
    Column, Integer, String, Text, DateTime,
    ForeignKey, func
)
from sqlalchemy.orm import relationship

from app.database import Base


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)

    customer_id = Column(
        Integer,
        ForeignKey("customers.id"),
        nullable=False
    )

    current_agent = Column(
        String(50),
        default="router",
        nullable=False
    )

    status = Column(
        String(30),
        default="open",
        nullable=False
    )

    priority = Column(
        String(20),
        default="normal",
        nullable=False
    )

    rating = Column(
        Integer,
        nullable=True
    )

    rating_feedback = Column(
        Text,
        nullable=True
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )

    customer = relationship(
        "Customer",
        back_populates="conversations"
    )

    messages = relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan"
    )

    handoffs = relationship(
        "Handoff",
        back_populates="conversation",
        cascade="all, delete-orphan"
    )

    tickets = relationship(
        "Ticket",
        back_populates="conversation"
    )
