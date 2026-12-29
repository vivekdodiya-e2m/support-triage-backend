
import json
from datetime import datetime

from sqlalchemy.orm import Session

from app.services.groq_client import call_chat_completion
from app.tools.sales_tools import book_sales_call, get_hosting_plans

SALES_SYSTEM_PROMPT = """
You are the Sales Specialist for a hosting and
website maintenance company.

Your responsibilities:
- Explain available hosting plans.
- Compare hosting packages.
- Understand customer requirements.
- Help customers choose appropriate plans.
- Handle upgrade enquiries.
- Explain how to request a sales consultation.

STRICT RULES:

1. Only recommend plans present in the supplied catalogue.
2. Never invent prices or package features.
3. Do not claim a booking is confirmed unless the
   booking tool explicitly confirms it.
4. Do not provide technical troubleshooting.
5. Do not provide invoice or payment information.
6. Do not pressure customers into purchasing.
7. Be professional, helpful and concise.
8. NEVER claim that you have created, opened, submitted, or
   logged a support ticket, or that you have forwarded/escalated
   the message to the sales team or human team, or that a team
   member will reach out — you have NO ticket-creation or
   forwarding tool. If no booking was created in booking_result
   and the customer wants a ticket or human follow-up, clearly
   state that no ticket has been created yet and ask them to
   confirm they want to open a support ticket.

Use the customer's requirements to make relevant
recommendations.
"""


def sales_agent(
    message: str,
    db: Session,
    customer_id: int,
    conversation_id: int | None = None,
    scheduled_at: datetime | None = None
) -> dict:

    # Tool 1: Retrieve actual hosting catalogue
    plans_data = get_hosting_plans()

    booking_result = None

    # Tool 2: Book only when valid appointment details
    # have explicitly been supplied by the application.
    if scheduled_at is not None:

        booking_result = book_sales_call(
            db=db,
            customer_id=customer_id,
            conversation_id=conversation_id,
            scheduled_at=scheduled_at,
            notes=message
        )

    # Send trusted tool results to Groq
    answer = call_chat_completion(
        messages=[
            {
                "role": "system",
                "content": SALES_SYSTEM_PROMPT
            },
            {
                "role": "user",
                "content": json.dumps({
                    "customer_message": message,
                    "available_plans": plans_data,
                    "booking_result": booking_result
                })
            }
        ],
        temperature=0.2,
        max_completion_tokens=400
    )

    return {
        "agent": "sales",
        "message": answer or "I couldn't generate a sales response.",
        "booking": booking_result
    }
