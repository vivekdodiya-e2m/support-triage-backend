
import json

from sqlalchemy.orm import Session

from app.tools.billing_tools import lookup_invoice
from app.services.groq_client import groq_client, GROQ_MODEL


BILLING_SYSTEM_PROMPT = """
You are the Billing Specialist for a hosting and
website maintenance company.

Your responsibilities:
- Explain invoice amounts.
- Explain payment status.
- Answer invoice due-date questions.
- Help customers understand their billing records.

STRICT RULES:

1. Only use the invoice information provided in the
   database tool results.
2. Never invent invoice numbers, amounts or dates.
3. Never claim a payment was completed unless the
   database explicitly says paid.
4. If no invoice is found, explain that clearly.
5. Do not provide technical troubleshooting or sales advice.
6. Be professional, concise and helpful.
7. If the customer needs another specialist, indicate
   that the router should handle the transfer.

Return a helpful customer-facing response.
"""


def billing_agent(
    db: Session,
    customer_id: int,
    message: str,
    invoice_number: str | None = None
) -> str:

    # Step 1: Retrieve actual invoice data
    invoice_data = lookup_invoice(
        db=db,
        customer_id=customer_id,
        invoice_number=invoice_number
    )

    # Step 2: Give retrieved data to Groq
    response = groq_client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {
                "role": "system",
                "content": BILLING_SYSTEM_PROMPT
            },
            {
                "role": "user",
                "content": json.dumps({
                    "customer_message": message,
                    "database_results": invoice_data
                })
            }
        ],
        temperature=0.2,
        max_completion_tokens=300
    )

    answer = response.choices[0].message.content

    return answer or "I couldn't generate a billing response."
