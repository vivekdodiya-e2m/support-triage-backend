
import json

from pydantic import ValidationError

from app.services.groq_client import call_chat_completion

from app.schemas.agent import RouteDecision


ROUTER_SYSTEM_PROMPT = """
You are the Router Agent for a hosting and website maintenance
support company.

Your responsibility is to understand customer intent and route
each conversation to the correct specialist.

AVAILABLE AGENTS:

1. billing
   - Invoice questions
   - Payment status
   - Refunds
   - Duplicate charges
   - Billing disputes

2. technical
   - Website downtime
   - Server errors
   - Domain problems
   - Hosting issues
   - Website performance

3. sales
   - Hosting plans
   - Pricing enquiries
   - Upgrades
   - New purchases
   - Sales consultations

4. human
   - Explicit requests for human support
   - Explicit requests to create, open, raise, file, log, or submit
     a support ticket (including typos like "tickett" or follow-ups
     such as "create a ticket for this")
   - Issues requiring human intervention
   - Sensitive or unresolved disputes

ROUTING RULES:

- Consider the entire conversation, not just isolated keywords.
- If the customer explicitly requests a human OR asks to create,
  open, raise, file, log, or submit a support ticket, ALWAYS select
  human — even when referring to a billing, technical, or sales issue.
- If a conversation changes topic, route according to the
  customer's latest unresolved request.
- Do not route based on greetings alone.
- Choose the most appropriate specialist.
- Use urgent priority for critical service disruptions.
- Use high priority for significant unresolved issues.
- Otherwise use normal priority.
- Never invent customer information.

Return ONLY a valid JSON object with these fields:

{
    "intent": "short_intent_name",
    "target_agent": "billing",
    "confidence": 0.95,
    "priority": "normal",
    "reason": "Brief explanation",
    "requires_handoff": true
}

Confidence must be between 0 and 1.

If the customer is only greeting or asking a general
clarification that does not need specialist handling,
use the most appropriate available specialist rather
than inventing a fifth agent.
"""


def route_conversation(
    message: str,
    conversation_history: list[dict] | None = None
) -> RouteDecision:

    history = conversation_history or []

    payload = {
        "latest_message": message,
        "conversation_history": history
    }

    raw_response = call_chat_completion(
        messages=[
            {
                "role": "system",
                "content": ROUTER_SYSTEM_PROMPT
            },
            {
                "role": "user",
                "content": json.dumps(payload)
            }
        ],
        response_format={"type": "json_object"},
        temperature=0.1,
        max_completion_tokens=400
    )

    if not raw_response:
        raise ValueError("Router received an empty LLM response")

    try:
        decision_data = json.loads(raw_response)

        decision = RouteDecision.model_validate(
            decision_data
        )

    except (json.JSONDecodeError, ValidationError) as error:
        raise ValueError(
            f"Router returned invalid structured output: {error}"
        ) from error

    return decision
