from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from groq import RateLimitError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import (
    CallBooking,
    Conversation,
    Customer,
    Invoice,
    Site,
    Ticket,
)
from app.schemas.agent import RouteDecision
from app.services.groq_client import LLMServiceBusyError, call_chat_completion
from app.services.orchestrator import (
    _extract_domain,
    _extract_invoice_number,
    _extract_scheduled_at,
    process_message,
)
from app.tools.billing_tools import lookup_invoice
from app.tools.technical_tools import check_site_status


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_customer_isolation_billing_and_technical(db_session):
    c1 = Customer(name="Alice", email="alice@example.com", company="Alice Co")
    c2 = Customer(name="Bob", email="bob@example.com", company="Bob Co")
    db_session.add_all([c1, c2])
    db_session.flush()

    inv = Invoice(
        customer_id=c1.id,
        invoice_number="INV-9001",
        amount=1500,
        status="pending",
        due_date=date(2027, 1, 15),
    )
    site = Site(
        customer_id=c1.id,
        domain="alice-shop.com",
        url="https://alice-shop.com",
        status="down",
    )
    db_session.add_all([inv, site])
    db_session.commit()

    # Owner can access their own records
    assert len(lookup_invoice(db_session, c1.id, "INV-9001")["invoices"]) == 1
    assert len(check_site_status(db_session, c1.id, "alice-shop.com")["sites"]) == 1

    # Another customer cannot access c1's records
    assert lookup_invoice(db_session, c2.id, "INV-9001")["invoices"] == []
    assert check_site_status(db_session, c2.id, "alice-shop.com")["sites"] == []


def test_ticket_status_and_assignment_endpoints(client, db_session):
    c = Customer(name="Alice", email="alice@example.com", company="Alice Co")
    db_session.add(c)
    db_session.flush()

    conv = Conversation(customer_id=c.id, current_agent="human", status="open", priority="high")
    db_session.add(conv)
    db_session.flush()

    ticket = Ticket(
        ticket_number="TKT-TEST0001",
        conversation_id=conv.id,
        assigned_team="human_support",
        priority="high",
        status="open",
        summary="Test escalation",
    )
    db_session.add(ticket)
    db_session.commit()

    # Unauthenticated request -> 401
    assert client.get("/api/tickets").status_code == 401

    # "agent" role is no longer valid -> 422
    assert client.post(
        "/api/auth/login",
        json={"email": "agent@supportflow.test", "password": "secret", "role": "agent"},
    ).status_code == 422

    # Login as customer and admin
    cust_res = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "secret", "role": "customer"})
    assert cust_res.status_code == 200
    cust_headers = {"Authorization": f"Bearer {cust_res.json()['access_token']}"}

    admin_res = client.post("/api/auth/login", json={"email": "admin@supportflow.test", "password": "secret", "role": "admin"})
    assert admin_res.status_code == 200
    admin_headers = {"Authorization": f"Bearer {admin_res.json()['access_token']}"}

    # Customer cannot access admin ticket endpoints -> 403
    assert client.get("/api/tickets", headers=cust_headers).status_code == 403
    assert client.patch(f"/api/tickets/{ticket.id}/status", json={"status": "resolved"}, headers=cust_headers).status_code == 403
    assert client.patch(f"/api/tickets/{ticket.id}/assign", json={"assigned_team": "billing_team"}, headers=cust_headers).status_code == 403

    # Resolve ticket (admin allowed) -> single ticket resolved => conversation becomes human_completed
    res = client.patch(f"/api/tickets/{ticket.id}/status", json={"status": "resolved"}, headers=admin_headers)
    assert res.status_code == 200
    assert res.json()["status"] == "resolved"
    assert res.json()["resolved_at"] is not None
    assert res.json()["conversation_status"] == "human_completed"

    # Reopen ticket (admin allowed) -> conversation returns to open
    res = client.patch(f"/api/tickets/{ticket.id}/status", json={"status": "open"}, headers=admin_headers)
    assert res.status_code == 200
    assert res.json()["status"] == "open"
    assert res.json()["resolved_at"] is None
    assert res.json()["conversation_status"] == "open"

    # Invalid status
    res = client.patch(f"/api/tickets/{ticket.id}/status", json={"status": "closed"}, headers=admin_headers)
    assert res.status_code == 422

    # Admin can assign ticket to billing_team
    res = client.patch(f"/api/tickets/{ticket.id}/assign", json={"assigned_team": "billing_team"}, headers=admin_headers)
    assert res.status_code == 200
    assert res.json()["assigned_team"] == "billing_team"

    # Invalid team
    res = client.patch(f"/api/tickets/{ticket.id}/assign", json={"assigned_team": "unknown_team"}, headers=admin_headers)
    assert res.status_code == 422

    # Filter tickets
    res = client.get("/api/tickets", params={"assigned_team": "billing_team", "priority": "high"}, headers=admin_headers)
    assert res.status_code == 200
    assert res.json()["total"] == 1

    # Missing ticket -> 404
    assert client.patch("/api/tickets/99999/status", json={"status": "resolved"}, headers=admin_headers).status_code == 404
    assert client.patch("/api/tickets/99999/assign", json={"assigned_team": "tech_ops"}, headers=admin_headers).status_code == 404


def test_duplicate_open_ticket_protection(db_session):
    c = Customer(name="Alice", email="alice@example.com", company="Alice Co")
    db_session.add(c)
    db_session.commit()

    human_decision = RouteDecision(
        target_agent="human",
        intent="human_escalation",
        confidence=0.99,
        priority="high",
        reason="Customer requested human agent",
    )

    with patch("app.services.orchestrator.route_conversation", return_value=human_decision):
        r1 = process_message(db_session, c.id, "Connect me to a human")
        r2 = process_message(db_session, c.id, "Still waiting for a human!", conversation_id=r1["conversation_id"])

    tickets = db_session.query(Ticket).filter_by(conversation_id=r1["conversation_id"]).all()
    assert len(tickets) == 1
    assert tickets[0].ticket_number in r2["response"]


def test_greeting_skips_llm_and_avoids_human_escalation(db_session):
    c = Customer(name="Alice", email="alice@example.com", company="Alice Co")
    db_session.add(c)
    db_session.commit()

    with patch("app.services.orchestrator.route_conversation") as mock_route:
        result = process_message(db_session, c.id, "hiiii")

    mock_route.assert_not_called()
    assert result["agent"] == "assistant"
    assert db_session.query(Ticket).filter_by(conversation_id=result["conversation_id"]).count() == 0


def test_call_chat_completion_retries_on_rate_limit():
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    resp = httpx.Response(429, headers={"retry-after": "1"}, request=req)
    rate_err = RateLimitError("Rate limit exceeded", response=resp, body=None)
    ok_resp = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="Recovered response"))]
    )

    with (
        patch("app.services.groq_client.nvidia_client", None),
        patch("app.services.groq_client.groq_client.chat.completions.create", side_effect=[rate_err, ok_resp]) as mock_create,
        patch("app.services.groq_client.time.sleep") as mock_sleep,
    ):
        output = call_chat_completion([{"role": "user", "content": "hi"}], max_attempts=3)

    assert output == "Recovered response"
    assert mock_create.call_count == 2
    mock_sleep.assert_called_once_with(1.0)


def test_call_chat_completion_failover_groq_to_nvidia_on_rate_limit():
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    resp = httpx.Response(429, headers={"retry-after": "5"}, request=req)
    rate_err = RateLimitError("Rate limit exceeded", response=resp, body=None)
    nvidia_resp = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="NVIDIA fallback response"))]
    )

    fake_nvidia = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(create=lambda **_kwargs: nvidia_resp)
        )
    )

    with (
        patch("app.services.groq_client.nvidia_client", fake_nvidia),
        patch("app.services.groq_client.groq_client.chat.completions.create", side_effect=rate_err) as mock_groq,
        patch("app.services.groq_client.time.sleep") as mock_sleep,
    ):
        output = call_chat_completion([{"role": "user", "content": "hi"}], max_attempts=3)

    assert output == "NVIDIA fallback response"
    assert mock_groq.call_count == 1
    mock_sleep.assert_not_called()


def test_send_message_returns_429_with_retry_after_when_llm_busy(client, db_session):
    c = Customer(name="Alice", email="alice@example.com", company="Alice Co")
    db_session.add(c)
    db_session.flush()
    conv = Conversation(customer_id=c.id, current_agent="router", status="open", priority="normal")
    db_session.add(conv)
    db_session.commit()

    login_res = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "secret", "role": "customer"},
    )
    headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    busy_err = LLMServiceBusyError("AI support is busy. Please wait 4s.", retry_after=4, status_code=429)
    with patch("app.services.orchestrator.route_conversation", side_effect=busy_err):
        res = client.post(
            f"/api/conversations/{conv.id}/messages",
            json={"content": "Check my invoice INV-1001"},
            headers=headers,
        )

    assert res.status_code == 429
    assert res.headers.get("retry-after") == "4"
    assert "busy" in res.json()["detail"].lower()


def test_llm_decides_ticket_team_and_deduplicates_per_team(db_session):
    c = Customer(name="Aarav", email="aarav@example.com", company="Aarav Co")
    db_session.add(c)
    db_session.flush()
    conv = Conversation(
        customer_id=c.id,
        current_agent="technical",
        status="open",
        priority="urgent",
    )
    db_session.add(conv)
    db_session.commit()

    tech_decision = RouteDecision(
        target_agent="human",
        assigned_team="tech_ops",
        intent="ticket_request",
        confidence=0.98,
        priority="urgent",
        reason="Customer requested a ticket for their technical issue",
    )

    with patch("app.services.orchestrator.route_conversation", side_effect=[tech_decision, tech_decision]):
        r1 = process_message(db_session, c.id, "create a ticket for this", conversation_id=conv.id)
        r2 = process_message(db_session, c.id, "still need that tech ticket", conversation_id=conv.id)

    tickets = db_session.query(Ticket).filter_by(conversation_id=conv.id).all()
    assert len(tickets) == 1
    assert tickets[0].assigned_team == "tech_ops"
    assert tickets[0].ticket_number in r1["response"]
    assert tickets[0].ticket_number in r2["response"]


def test_entity_extraction_and_sales_booking(db_session):
    assert _extract_invoice_number("Check inv-1002 please") == "INV-1002"
    assert _extract_domain("Why is rohan.example.com down?") == "rohan.example.com"
    assert _extract_scheduled_at("Book a call tomorrow at 3 PM") is not None

    c = Customer(name="Kabir", email="kabir@example.com", company="Joshi Networks")
    db_session.add(c)
    db_session.commit()

    sales_decision = RouteDecision(
        target_agent="sales",
        intent="sales_booking",
        confidence=0.95,
        priority="normal",
        reason="Customer requested a sales call",
    )

    with (
        patch("app.services.orchestrator.route_conversation", return_value=sales_decision),
        patch("app.agents.sales.call_chat_completion", return_value="Your sales call is requested."),
    ):
        res = process_message(db_session, c.id, "Book a sales call tomorrow at 3 PM")

    assert res["agent"] == "sales"
    bookings = db_session.query(CallBooking).filter_by(customer_id=c.id).all()
    assert len(bookings) == 1
    assert bookings[0].status == "requested"


def test_conversation_csat_rating_and_isolation(client, db_session):
    c1 = Customer(name="Alice", email="alice@example.com", company="Alice Co")
    c2 = Customer(name="Bob", email="bob@example.com", company="Bob Co")
    db_session.add_all([c1, c2])
    db_session.flush()
    conv = Conversation(customer_id=c1.id, current_agent="billing", status="open", priority="normal")
    db_session.add(conv)
    db_session.commit()

    c1_token = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "pw", "role": "customer"},
    ).json()["access_token"]
    c2_token = client.post(
        "/api/auth/login",
        json={"email": "bob@example.com", "password": "pw", "role": "customer"},
    ).json()["access_token"]

    # Another customer cannot rate c1's conversation
    forbidden = client.post(
        f"/api/conversations/{conv.id}/rating",
        json={"rating": 1},
        headers={"Authorization": f"Bearer {c2_token}"},
    )
    assert forbidden.status_code == 403

    # Owner can rate 1-5
    ok = client.post(
        f"/api/conversations/{conv.id}/rating",
        json={"rating": 5, "feedback": "Quick and helpful!"},
        headers={"Authorization": f"Bearer {c1_token}"},
    )
    assert ok.status_code == 200
    assert ok.json()["rating"] == 5
    assert ok.json()["rating_feedback"] == "Quick and helpful!"


def test_customer_can_close_own_conversation(client, db_session):
    c1 = Customer(name="Alice", email="alice@example.com", company="Alice Co")
    c2 = Customer(name="Bob", email="bob@example.com", company="Bob Co")
    db_session.add_all([c1, c2])
    db_session.flush()
    conv = Conversation(customer_id=c1.id, current_agent="billing", status="open", priority="normal")
    db_session.add(conv)
    db_session.commit()

    c1_token = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "pw", "role": "customer"},
    ).json()["access_token"]
    c2_token = client.post(
        "/api/auth/login",
        json={"email": "bob@example.com", "password": "pw", "role": "customer"},
    ).json()["access_token"]

    # Other customer cannot close c1's conversation -> 403
    assert client.post(
        f"/api/conversations/{conv.id}/close",
        headers={"Authorization": f"Bearer {c2_token}"},
    ).status_code == 403

    # Owner can close -> status becomes resolved
    close_res = client.post(
        f"/api/conversations/{conv.id}/close",
        headers={"Authorization": f"Bearer {c1_token}"},
    )
    assert close_res.status_code == 200
    assert close_res.json()["status"] == "resolved"

    # Subsequent messages are blocked -> 409
    msg_res = client.post(
        f"/api/conversations/{conv.id}/messages",
        json={"content": "One more thing"},
        headers={"Authorization": f"Bearer {c1_token}"},
    )
    assert msg_res.status_code == 409


def test_multiple_department_tickets_in_same_conversation(db_session):
    c = Customer(name="Aarav", email="aarav@example.com", company="Aarav Co")
    db_session.add(c)
    db_session.flush()
    conv = Conversation(customer_id=c.id, current_agent="router", status="open", priority="normal")
    db_session.add(conv)
    db_session.commit()

    decisions = [
        RouteDecision(target_agent="human", assigned_team="tech_ops", intent="ticket_request", confidence=0.95, priority="high", reason="Tech issue"),
        RouteDecision(target_agent="human", assigned_team="billing_team", intent="ticket_request", confidence=0.95, priority="high", reason="Billing issue"),
        RouteDecision(target_agent="human", assigned_team="sales_team", intent="ticket_request", confidence=0.95, priority="normal", reason="Sales issue"),
        RouteDecision(target_agent="human", assigned_team="human_support", intent="human_escalation", confidence=0.95, priority="high", reason="General human request"),
    ]

    with patch("app.services.orchestrator.route_conversation", side_effect=decisions):
        r_tech = process_message(db_session, c.id, "create a ticket for my site", conversation_id=conv.id)
        r_bill = process_message(db_session, c.id, "open a ticket for my invoice", conversation_id=conv.id)
        r_sales = process_message(db_session, c.id, "create a ticket for plan upgrade", conversation_id=conv.id)
        r_human = process_message(db_session, c.id, "connect me to human support", conversation_id=conv.id)

    tickets = db_session.query(Ticket).filter_by(conversation_id=conv.id).all()
    assert len(tickets) == 4
    teams = {t.assigned_team for t in tickets}
    assert teams == {"tech_ops", "billing_team", "sales_team", "human_support"}
    assert len({t.ticket_number for t in tickets}) == 4

    by_team = {t.assigned_team: t.ticket_number for t in tickets}
    assert by_team["tech_ops"] in r_tech["response"]
    assert by_team["billing_team"] in r_bill["response"]
    assert by_team["sales_team"] in r_sales["response"]
    assert by_team["human_support"] in r_human["response"]


def test_conversation_becomes_human_completed_only_when_all_tickets_resolved(client, db_session):
    c = Customer(name="Aarav", email="aarav@example.com", company="Aarav Co")
    db_session.add(c)
    db_session.flush()
    conv = Conversation(customer_id=c.id, current_agent="human", status="open", priority="high")
    db_session.add(conv)
    db_session.flush()

    t1 = Ticket(
        ticket_number="TKT-MULTI01",
        conversation_id=conv.id,
        assigned_team="tech_ops",
        priority="high",
        status="open",
        summary="Tech issue",
    )
    t2 = Ticket(
        ticket_number="TKT-MULTI02",
        conversation_id=conv.id,
        assigned_team="billing_team",
        priority="high",
        status="open",
        summary="Billing issue",
    )
    db_session.add_all([t1, t2])
    db_session.commit()

    admin_token = client.post(
        "/api/auth/login",
        json={"email": "admin@supportflow.test", "password": "pw", "role": "admin"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {admin_token}"}

    # Resolve first ticket -> t2 is still open, so conversation remains open
    r1 = client.patch(f"/api/tickets/{t1.id}/status", json={"status": "resolved"}, headers=headers)
    assert r1.status_code == 200
    assert r1.json()["conversation_status"] == "open"

    # Resolve second ticket -> all tickets resolved, so conversation turns human_completed
    r2 = client.patch(f"/api/tickets/{t2.id}/status", json={"status": "resolved"}, headers=headers)
    assert r2.status_code == 200
    assert r2.json()["conversation_status"] == "human_completed"


def test_llm_metrics_endpoint_admin_only(client):
    assert client.get("/api/metrics/llm").status_code == 401
    admin_token = client.post(
        "/api/auth/login",
        json={"email": "admin@supportflow.test", "password": "pw", "role": "admin"},
    ).json()["access_token"]
    res = client.get("/api/metrics/llm", headers={"Authorization": f"Bearer {admin_token}"})
    assert res.status_code == 200
    data = res.json()
    assert "groq" in data and "nvidia" in data and "failovers" in data and "recent" in data


def test_single_call_multi_team_tickets_and_update_existing(db_session):
    c = Customer(name="Aarav", email="aarav@example.com", company="Aarav Co")
    db_session.add(c)
    db_session.flush()
    conv = Conversation(customer_id=c.id, current_agent="router", status="open", priority="normal")
    db_session.add(conv)
    db_session.commit()

    multi_decision = RouteDecision(
        target_agent="human",
        assigned_team="sales_team",
        assigned_teams=["sales_team", "tech_ops", "billing_team"],
        create_ticket=True,
        intent="multi_team_ticket_request",
        confidence=0.98,
        priority="high",
        reason="Customer requested tickets for sales, tech, and billing",
    )

    repeat_tech_and_new_human = RouteDecision(
        target_agent="human",
        assigned_team="tech_ops",
        assigned_teams=["tech_ops", "human_support"],
        create_ticket=True,
        intent="ticket_update_and_new_team",
        confidence=0.97,
        priority="urgent",
        reason="Update tech ticket and create human_support ticket",
    )

    with patch(
        "app.services.orchestrator.route_conversation",
        side_effect=[multi_decision, repeat_tech_and_new_human],
    ):
        r1 = process_message(
            db_session,
            c.id,
            "raise ticket to sales, tech and billing",
            conversation_id=conv.id,
        )
        # Simulate tech_ops ticket was resolved, then user requests tech_ops again + human_support
        tech_tkt = (
            db_session.query(Ticket)
            .filter_by(conversation_id=conv.id, assigned_team="tech_ops")
            .first()
        )
        tech_tkt.status = "resolved"
        db_session.commit()

        r2 = process_message(
            db_session,
            c.id,
            "update my tech ticket and also raise one for human support",
            conversation_id=conv.id,
        )

    tickets = db_session.query(Ticket).filter_by(conversation_id=conv.id).all()
    # Strictly 1 ticket per team: 3 from first call + 1 new (human_support) from second call
    assert len(tickets) == 4
    assert {t.assigned_team for t in tickets} == {
        "sales_team",
        "tech_ops",
        "billing_team",
        "human_support",
    }

    by_team = {t.assigned_team: t for t in tickets}
    assert by_team["sales_team"].ticket_number in r1["response"]
    assert by_team["tech_ops"].ticket_number in r1["response"]
    assert by_team["billing_team"].ticket_number in r1["response"]

    # Existing tech_ops ticket was updated & reopened (same ticket_number, updated priority/summary)
    assert by_team["tech_ops"].ticket_number == tech_tkt.ticket_number
    assert by_team["tech_ops"].status == "open"
    assert by_team["tech_ops"].priority == "urgent"
    assert "update my tech ticket" in by_team["tech_ops"].summary
    assert by_team["tech_ops"].ticket_number in r2["response"]
    assert by_team["human_support"].ticket_number in r2["response"]
