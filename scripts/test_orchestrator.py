
from app.database import SessionLocal
from app.models import Customer, Conversation, Message, Handoff

from app.services.orchestrator import process_message


def test_orchestrator():

    db = SessionLocal()

    try:
        customer = db.query(Customer).filter_by(
            email="aarav@example.com"
        ).first()

        if not customer:
            raise RuntimeError("Customer not found")

        print("\n===== ORCHESTRATOR TEST =====")

        result = process_message(
            db=db,
            customer_id=customer.id,
            message="Can you explain invoice INV-1002?"
        )

        print("\nOrchestrator response:")
        print(result)

        conversation_id = result["conversation_id"]

        conversation = db.query(Conversation).filter_by(
            id=conversation_id
        ).first()

        messages = db.query(Message).filter_by(
            conversation_id=conversation_id
        ).all()

        handoffs = db.query(Handoff).filter_by(
            conversation_id=conversation_id
        ).all()

        assert result["agent"] == "billing"
        assert conversation.current_agent == "billing"
        assert len(messages) == 2
        assert len(handoffs) == 1

        print("\nConversation ID:", conversation_id)
        print("Messages persisted:", len(messages))
        print("Handoffs persisted:", len(handoffs))
        print("Billing dispatch: PASSED")
        print("Orchestrator: PASSED")

    finally:
        db.close()


if __name__ == "__main__":
    test_orchestrator()
