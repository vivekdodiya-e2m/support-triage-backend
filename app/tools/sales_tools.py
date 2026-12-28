
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import Customer, CallBooking


# Fixed demo catalogue
HOSTING_PLANS = [
    {
        "id": "starter",
        "name": "Starter",
        "monthly_price": 499,
        "features": [
            "1 website",
            "10 GB storage",
            "Basic support"
        ]
    },
    {
        "id": "business",
        "name": "Business",
        "monthly_price": 999,
        "features": [
            "5 websites",
            "50 GB storage",
            "Priority support"
        ]
    },
    {
        "id": "enterprise",
        "name": "Enterprise",
        "monthly_price": 2499,
        "features": [
            "Unlimited websites",
            "200 GB storage",
            "Dedicated support"
        ]
    }
]


def get_hosting_plans() -> dict:
    """Return the available hosting plans."""

    return {
        "success": True,
        "plans": HOSTING_PLANS
    }


def book_sales_call(
    db: Session,
    customer_id: int,
    scheduled_at: datetime,
    notes: str = "",
    conversation_id: int | None = None
) -> dict:
    """Create a real sales-call booking."""

    customer = db.query(Customer).filter_by(
        id=customer_id
    ).first()

    if not customer:
        return {
            "success": False,
            "message": "Customer not found."
        }

    if scheduled_at.tzinfo is None:
        return {
            "success": False,
            "message": "Please provide a timezone-aware date and time."
        }

    scheduled_at = scheduled_at.astimezone(timezone.utc)

    if scheduled_at <= datetime.now(timezone.utc):
        return {
            "success": False,
            "message": "Please choose a future appointment."
        }

    booking = CallBooking(
        customer_id=customer_id,
        conversation_id=conversation_id,
        booking_number=f"CALL-{uuid4().hex[:8].upper()}",
        scheduled_at=scheduled_at,
        status="requested",
        notes=notes
    )

    try:
        db.add(booking)
        db.commit()
        db.refresh(booking)

        return {
            "success": True,
            "booking_number": booking.booking_number,
            "scheduled_at": booking.scheduled_at.isoformat(),
            "status": booking.status,
            "message": "Sales call booking request created."
        }

    except Exception:
        db.rollback()
        raise
