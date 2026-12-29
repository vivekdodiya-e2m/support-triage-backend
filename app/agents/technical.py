
import json

from sqlalchemy.orm import Session

from app.services.groq_client import call_chat_completion
from app.tools.technical_tools import check_site_status

TECHNICAL_SYSTEM_PROMPT = """
You are the Technical Support Specialist for a hosting
and website maintenance company.

Your responsibilities:
- Explain website operational status.
- Help customers understand website availability.
- Explain known technical issues.
- Provide safe and relevant troubleshooting guidance.

STRICT RULES:

1. Only use website information provided by the database tool.
2. Never invent website status or diagnostic results.
3. If a website is marked down, clearly communicate this.
4. Do not claim that an issue has been fixed unless
   a tool explicitly confirms it.
5. Do not provide billing or sales advice.
6. Be professional, clear and reassuring.
7. If the issue requires human intervention, indicate
   that the router should handle escalation.
8. NEVER claim that you have created, opened, submitted, or
   logged a support ticket, or that you have forwarded/escalated
   the message to a team or that someone will reach out — you
   do not have a ticket-creation or forwarding tool. If the
   customer wants a ticket or human follow-up, state clearly that
   no ticket has been created yet and ask them to confirm they
   want to open a support ticket.

Return a concise customer-facing response.
"""


def technical_agent(
    db: Session,
    customer_id: int,
    message: str,
    domain: str | None = None
) -> str:

    # Retrieve actual website information
    site_data = check_site_status(
        db=db,
        customer_id=customer_id,
        domain=domain
    )

    # Ask Groq to explain the retrieved information
    answer = call_chat_completion(
        messages=[
            {
                "role": "system",
                "content": TECHNICAL_SYSTEM_PROMPT
            },
            {
                "role": "user",
                "content": json.dumps({
                    "customer_message": message,
                    "database_results": site_data
                })
            }
        ],
        temperature=0.2,
        max_completion_tokens=300
    )

    return answer or "I couldn't generate a technical response."
