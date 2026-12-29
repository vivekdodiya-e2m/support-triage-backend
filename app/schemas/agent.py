
from typing import Any, Literal

from pydantic import BaseModel, Field

AgentName = Literal[
    "router",
    "billing",
    "technical",
    "sales",
    "human"
]

Priority = Literal[
    "low",
    "normal",
    "high",
    "urgent"
]

AssignedTeam = Literal[
    "billing_team",
    "tech_ops",
    "sales_team",
    "human_support"
]


class RouteDecision(BaseModel):
    intent: str

    target_agent: Literal[
        "billing",
        "technical",
        "sales",
        "human"
    ]

    assigned_team: AssignedTeam = "human_support"

    assigned_teams: list[AssignedTeam] = Field(default_factory=list)

    create_ticket: bool = False

    confidence: float = Field(ge=0, le=1)

    priority: Priority = "normal"

    reason: str

    requires_handoff: bool = True


class HandoffContract(BaseModel):
    conversation_id: int

    customer_id: int

    from_agent: AgentName

    to_agent: AgentName

    intent: str

    priority: Priority

    summary: str

    context: dict[str, Any] = Field(default_factory=dict)

    confidence: float = Field(ge=0, le=1)


class AgentResponse(BaseModel):
    agent_name: AgentName

    message: str

    intent: str

    requires_handoff: bool = False

    handoff: HandoffContract | None = None
