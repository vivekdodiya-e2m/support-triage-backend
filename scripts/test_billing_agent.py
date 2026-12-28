
from app.database import SessionLocal
from app.models import Customer
from app.agents.billing import billing_agent


def test_billing_agent():

    db = SessionLocal()

    try:
        customer = db.query(Customer).filter_by(
            email="aarav@example.com"
        ).first()

        if not customer:
            raise RuntimeError("Customer not found")

        print("\n===== BILLING AGENT TEST =====")

        print("Customer:", customer.name)

        answer = billing_agent(
            db=db,
            customer_id=customer.id,
            message="Can you explain the status of invoice INV-1002?",
            invoice_number="INV-1002"
        )

        print("\nBilling Agent Response:")
        print(answer)

        print("\nBilling agent test completed!")

    finally:
        db.close()


if __name__ == "__main__":
    test_billing_agent()
