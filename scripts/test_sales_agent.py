
from app.database import SessionLocal
from app.models import Customer
from app.agents.sales import sales_agent


def test_sales_agent():

    db = SessionLocal()

    try:
        customer = db.query(Customer).filter_by(
            email="aarav@example.com"
        ).first()

        if not customer:
            raise RuntimeError("Customer not found")

        print("\n===== SALES AGENT TEST =====")
        print("Customer:", customer.name)

        result = sales_agent(
            message=(
                "I currently need hosting for one website. "
                "Which plan would you recommend?"
            ),
            db=db,
            customer_id=customer.id
        )

        print("\nSales Agent Response:")
        print(result["message"])

        print("\nBooking created:", result["booking"])

        assert result["agent"] == "sales"
        assert result["message"]

        # No appointment was supplied, so no booking
        # should have been created.
        assert result["booking"] is None

        print("\nSales agent test: PASSED")

    finally:
        db.close()

        


if __name__ == "__main__":
    test_sales_agent()
