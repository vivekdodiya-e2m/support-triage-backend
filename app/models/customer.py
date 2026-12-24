
from sqlalchemy import Column, Integer, String, DateTime, func
from sqlalchemy.orm import relationship

from app.database import Base


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(150), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    company = Column(String(150), nullable=False)

    phone = Column(String(30), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    invoices = relationship(
        "Invoice",
        back_populates="customer",
        cascade="all, delete-orphan"
    )

    sites = relationship(
        "Site",
        back_populates="customer",
        cascade="all, delete-orphan"
    )
    conversations = relationship(
        "Conversation",
        back_populates="customer"
    )

    def __repr__(self):
        return f"<Customer id={self.id} name={self.name}>"
