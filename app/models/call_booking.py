
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    DateTime,
    ForeignKey,
    func
)

from app.database import Base


class CallBooking(Base):
    __tablename__ = "call_bookings"

    id = Column(Integer, primary_key=True, index=True)

    customer_id = Column(
        Integer,
        ForeignKey("customers.id"),
        nullable=False
    )

    conversation_id = Column(
        Integer,
        ForeignKey("conversations.id"),
        nullable=True
    )

    booking_number = Column(
        String(30),
        unique=True,
        nullable=False
    )

    scheduled_at = Column(
        DateTime(timezone=True),
        nullable=False
    )

    status = Column(
        String(30),
        default="requested",
        nullable=False
    )

    notes = Column(Text, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )
