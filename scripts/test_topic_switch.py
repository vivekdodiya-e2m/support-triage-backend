
from app.database import SessionLocal
from app.models import Customer, Conversation, Handoff

from app.services.orchestrator import process_message


def test_topic_switch():

    db = SessionLocal()

    try:
        customer = db.query(Customer).filter_by(
            email="rohan@example.com"
        ).first()

        if not customer:
            raise RuntimeError("Customer not found")

        print("\n===== TOPIC SWITCH TEST =====")

        # FIRST MESSAGE: Billing
        first = process_message(
            db=db,
            customer_id=customer.id,
            message="Can you explain invoice INV-1005?"
        )

        conversation_id = first["conversation_id"]

        print("\nFirst interaction:")
        print("Agent:", first["agent"])
        print("Response:", first["response"])

        assert first["agent"] == "billing"

        # SECOND MESSAGE: Technical
        # Same conversation, different topic.
        second = process_message(
            db=db,
            customer_id=customer.id,
            conversation_id=conversation_id,
            message=(
                "Actually, my website is also down. "
                "Can you check it?"
            )
        )

        print("\nSecond interaction:")
        print("Agent:", second["agent"])
        print("Response:", second["response"])

        assert second["agent"] == "technical"

        # Verify actual database state
        conversation = db.query(Conversation).filter_by(
            id=conversation_id
        ).first()

        handoffs = (
            db.query(Handoff)
            .filter_by(conversation_id=conversation_id)
            .order_by(Handoff.id.asc())
            .all()
        )

        print("\n===== HANDOFF TIMELINE =====")

        for handoff in handoffs:
            print(
                f"{handoff.from_agent} -> {handoff.to_agent}"
            )

        assert conversation.current_agent == "technical"

        assert len(handoffs) == 2

        assert handoffs[0].from_agent == "router"
        assert handoffs[0].to_agent == "billing"

        assert handoffs[1].from_agent == "billing"
        assert handoffs[1].to_agent == "technical"

        print("\nConversation ID:", conversation_id)
        print("Topic switching: PASSED")
        print("Handoff timeline: PASSED")

    finally:
        db.close()


if __name__ == "__main__":
    test_topic_switch()
