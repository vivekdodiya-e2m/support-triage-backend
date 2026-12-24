
from sqlalchemy import (
    Column, Integer, String,
    Text, DateTime, ForeignKey, func
)
from sqlalchemy.orm import relationship

from app.database import Base


class Handoff(Base):
    __tablename__ = "handoffs"

    id = Column(Integer, primary_key=True, index=True)

    conversation_id = Column(
        Integer,
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False
    )

    from_agent = Column(
        String(50),
        nullable=False
    )

    to_agent = Column(
        String(50),
        nullable=False
    )

    reason = Column(
        String(255),
        nullable=False
    )

    summary = Column(
        Text,
        nullable=False
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    conversation = relationship(
        "Conversation",
        back_populates="handoffs"
    )
