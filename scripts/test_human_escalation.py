
from app.database import SessionLocal

from app.models import (
    Customer,
    Conversation,
    Message,
    Handoff,
    Ticket
)

from app.services.orchestrator import process_message


def test_human_escalation():

    db = SessionLocal()

    try:
        customer = db.query(Customer).filter_by(
            email="aarav@example.com"
        ).first()

        if not customer:
            raise RuntimeError("Customer not found")

        print("\n===== HUMAN ESCALATION TEST =====")

        # First: Start with a billing conversation
        first = process_message(
            db=db,
            customer_id=customer.id,
            message="Can you explain invoice INV-1002?"
        )

        conversation_id = first["conversation_id"]

        assert first["agent"] == "billing"

        print("\nFirst agent:", first["agent"])

        # Second: Explicitly request human support
        second = process_message(
            db=db,
            customer_id=customer.id,
            conversation_id=conversation_id,
            message=(
                "I want to speak to a human support executive."
            )
        )

        print("\nEscalation response:")
        print(second["response"])

        assert second["agent"] == "human"

        # Verify conversation
        conversation = db.query(Conversation).filter_by(
            id=conversation_id
        ).first()

        assert conversation.current_agent == "human"

        # Verify ticket creation
        ticket = db.query(Ticket).filter_by(
            conversation_id=conversation_id
        ).first()

        assert ticket is not None
        assert ticket.status == "open"
        assert ticket.ticket_number.startswith("TKT-")

        # Verify full summary
        assert "INV-1002" in ticket.summary
        assert "human support executive" in ticket.summary.lower()

        # Verify messages and handoffs
        messages = db.query(Message).filter_by(
            conversation_id=conversation_id
        ).all()

        handoffs = (
            db.query(Handoff)
            .filter_by(conversation_id=conversation_id)
            .order_by(Handoff.id.asc())
            .all()
        )

        print("\n===== TICKET DETAILS =====")
        print("Ticket:", ticket.ticket_number)
        print("Status:", ticket.status)
        print("Priority:", ticket.priority)
        print("Assigned team:", ticket.assigned_team)
        print("\nSummary:")
        print(ticket.summary)

        print("\n===== HANDOFF TIMELINE =====")

        for handoff in handoffs:
            print(
                f"{handoff.from_agent} -> {handoff.to_agent}"
            )

        assert len(messages) == 4
        assert len(handoffs) == 2

        assert handoffs[0].to_agent == "billing"
        assert handoffs[1].from_agent == "billing"
        assert handoffs[1].to_agent == "human"

        print("\nMessages persisted:", len(messages))
        print("Handoffs persisted:", len(handoffs))
        print("Ticket creation: PASSED")
        print("Conversation summary: PASSED")
        print("Human escalation: PASSED")

    finally:
        db.close()


if __name__ == "__main__":
    test_human_escalation()
