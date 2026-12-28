
from app.database import SessionLocal
from app.models import Customer
from app.agents.technical import technical_agent


def test_technical_agent():

    db = SessionLocal()

    try:
        customer = db.query(Customer).filter_by(
            email="rohan@example.com"
        ).first()

        if not customer:
            raise RuntimeError("Customer not found")

        print("\n===== TECHNICAL AGENT TEST =====")
        print("Customer:", customer.name)

        answer = technical_agent(
            db=db,
            customer_id=customer.id,
            message="My website is down. Please check it.",
            domain="rohan.example.com"
        )

        print("\nTechnical Agent Response:")
        print(answer)

        print("\nTechnical agent test completed!")

    finally:
        db.close()


if __name__ == "__main__":
    test_technical_agent()
