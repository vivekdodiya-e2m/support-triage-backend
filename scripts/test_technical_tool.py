
from app.database import SessionLocal
from app.models import Customer
from app.tools.technical_tools import check_site_status


def test_technical_tool():

    db = SessionLocal()

    try:
        customer = db.query(Customer).filter_by(
            email="rohan@example.com"
        ).first()

        if not customer:
            raise RuntimeError("Customer not found")

        result = check_site_status(
            db=db,
            customer_id=customer.id,
            domain="rohan.example.com"
        )

        print("\n===== TECHNICAL TOOL TEST =====")
        print("Customer:", customer.name)
        print("Result:", result)

        assert result["success"] is True
        assert result["sites"][0]["status"] == "down"

        # Test customer isolation
        other_customer = db.query(Customer).filter_by(
            email="aarav@example.com"
        ).first()

        isolation_result = check_site_status(
            db=db,
            customer_id=other_customer.id,
            domain="rohan.example.com"
        )

        assert isolation_result["success"] is False

        print("\nCustomer isolation: PASSED")
        print("Technical tool: PASSED")

    finally:
        db.close()


if __name__ == "__main__":
    test_technical_tool()
