
from datetime import datetime, timedelta, timezone

from app.database import SessionLocal
from app.models import Customer, CallBooking

from app.tools.sales_tools import (
    get_hosting_plans,
    book_sales_call
)


def test_sales_tools():

    db = SessionLocal()

    try:
        # Test 1: Hosting plans
        plans = get_hosting_plans()

        print("\n===== HOSTING PLANS =====")

        for plan in plans["plans"]:
            print(plan["name"], plan["monthly_price"])

        assert plans["success"] is True
        assert len(plans["plans"]) == 3

        # Test 2: Create booking
        customer = db.query(Customer).filter_by(
            email="aarav@example.com"
        ).first()

        assert customer is not None

        scheduled_at = (
            datetime.now(timezone.utc) + timedelta(days=2)
        )

        result = book_sales_call(
            db=db,
            customer_id=customer.id,
            scheduled_at=scheduled_at,
            notes="Interested in upgrading hosting."
        )

        print("\n===== BOOKING RESULT =====")
        print(result)

        assert result["success"] is True

        # Verify actual database record
        booking = db.query(CallBooking).filter_by(
            booking_number=result["booking_number"]
        ).first()

        assert booking is not None
        assert booking.customer_id == customer.id

        print("\nDatabase booking verification: PASSED")
        print("Sales tools: PASSED")

    finally:
        db.close()


if __name__ == "__main__":
    test_sales_tools()
