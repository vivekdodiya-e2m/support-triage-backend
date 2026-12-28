# Engineering Decisions — SupportFlow AI (Project #22)

This document records the architecture, design trade-offs, database schema, AI vs. deterministic boundaries, error-handling strategy, deployment setup, costs, known limitations, and verified evaluation results for **SupportFlow AI (Support Triage Team)**.

---

## 1. What We Built

SupportFlow AI is a full-stack, multi-agent customer support triage platform for a hosting and website maintenance business.

- **Single customer chat** handling billing enquiries, technical diagnostics, sales/pricing questions, greetings, and explicit human/ticket escalations.
- **Router + 3 specialist agents** (`billing`, `technical`, `sales`) plus a `human` escalation workflow backed by Groq (`openai/gpt-oss-20b`).
- **PostgreSQL persistence** with Alembic migrations (`migrations/`), customer-scoped business tables (`invoices`, `sites`, `call_bookings`), and full conversation, message, handoff, and ticket history.
- **FastAPI REST API** with JWT authentication, role-based access control (`customer`, `agent`, `admin`), centralized rate-limit retry handling, and Swagger documentation.
- **React + Vite Agent Console & Customer Chat** featuring dark-mode views for **Dashboard**, **Conversations**, **Handoffs**, **Tickets**, and an embedded persistent **Chatbot** with sidebar recent chats, strict auth gating, Markdown table/code formatting, highlighted handoff cards, and automatic `429`/`503` retry UX.
- **Quality, containerization & CI**: automated `pytest` suite (`8 tests`), 20-case routing evaluation CLI, Dockerfiles, `docker-compose.yml`, GitHub Actions CI, and live deployments on Railway + Vercel.

---

## 2. Why We Chose This Approach

| Decision | Choice | Rationale & Trade-Off |
| --- | --- | --- |
| **Multi-agent architecture** | Lightweight Python router + specialist functions (no heavy framework) | Keeps prompt contracts, Pydantic validation (`RouteDecision`), tool scoping, and debugging transparent with minimal dependencies and fast startup. |
| **LLM provider** | Groq SDK (`openai/gpt-oss-20b`, configurable via `GROQ_MODEL`) | Fast inference with JSON-mode (`response_format={"type": "json_object"}`) for reliable routing and low demo cost; easily swappable via env var. |
| **Ticket assignment model** | Predefined teams (`human_support`, `billing_team`, `tech_ops`, `sales_team`) | Delivers real team-based triage without needing a full employee directory/shift-scheduling subsystem before core flows are proven. |
| **Authentication & RBAC** | Stdlib HS256 JWT (`customer`, `agent`, `admin`) | Zero extra crypto dependencies in Python 3.12–3.14 environments while enforcing real Bearer auth, customer-level conversation scoping, and admin-only ticket assignment. |
| **Tool scope** | PostgreSQL-backed demo tools (`lookup_invoice`, `check_site_status`, `get_hosting_plans`, `book_sales_call`) | Keeps demos deterministic, repeatable, and safe with strict customer isolation before integrating live HTTP uptime probes or external calendars. |
| **Two-repo layout** | Separate `support-triage-backend` and `support-triage-frontend` repos | Simplifies independent Railway and Vercel deployments and CI pipelines; root `docker-compose.yml` orchestrates both locally. |
| **Git workflow** | Feature branches merged to `main` via PR (e.g. `feat/agent-contract` → `main`) | Isolates contract/schema changes and keeps `main` deployable. |

---

## 3. Database Design

Managed via SQLAlchemy ORM (`app/models/`) and Alembic (`migrations/`):
- `e3504c114cef_create_initial_database_schema.py` — core tables
- `7872b63a55a4_add_sales_call_bookings.py` — sales call bookings

### Tables (8)

| Table | Key Columns | Purpose |
| --- | --- | --- |
| `customers` | `id`, `name`, `email` (unique, indexed), `company`, `phone`, `created_at` | Customer accounts & ownership anchor for isolation |
| `invoices` | `id`, `invoice_number` (unique), `customer_id` (FK CASCADE), `amount` (`Numeric(12,2)`), `status`, `due_date`, `created_at` | Demo billing records queried by `lookup_invoice()` |
| `sites` | `id`, `customer_id` (FK CASCADE), `domain` (unique), `url`, `status`, `last_checked_at`, `created_at` | Demo hosted site status queried by `check_site_status()` |
| `conversations` | `id`, `customer_id` (FK), `current_agent`, `status`, `priority`, `created_at`, `updated_at` | Tracks active agent, priority, and open/resolved state |
| `messages` | `id`, `conversation_id` (FK CASCADE), `sender_type`, `sender_name`, `content`, `created_at` | Full transcript of customer, agent, and human escalation messages |
| `handoffs` | `id`, `conversation_id` (FK CASCADE), `from_agent`, `to_agent`, `reason`, `summary`, `created_at` | Persisted audit trail when conversation ownership changes |
| `tickets` | `id`, `ticket_number` (unique), `conversation_id` (FK), `assigned_team`, `priority`, `status`, `summary`, `created_at`, `resolved_at` | Human escalation queue with team assignment and lifecycle timestamps |
| `call_bookings` | `id`, `customer_id` (FK), `conversation_id` (FK nullable), `booking_number` (unique), `scheduled_at` (tz-aware), `status`, `notes`, `created_at` | Requested sales consultation records (`status="requested"`) |

### Key Design Choices
- **Customer isolation at the query layer**: Business tools always filter by `customer_id` rather than trusting LLM-supplied IDs.
- **Timezone-aware timestamps**: `DateTime(timezone=True)` across tables avoids naive/aware mismatches when storing `resolved_at` and validating future `scheduled_at` bookings.
- **Merged timeline**: `GET /api/conversations/{id}/timeline` merges `messages` and `handoffs` chronologically so agents see exact context transitions inline.
- **No `pgvector` yet**: Because billing/site/plan lookups are exact relational queries, structured SQL tools outperform embedding search here; `pgvector` is deferred until unstructured knowledge-base RAG is added.

---

## 4. AI vs. Traditional Code Responsibilities

A core engineering principle of SupportFlow AI is keeping **facts, state mutations, security, and guarantees in deterministic Python/SQL code**, while using the **LLM only for language understanding and clear customer-facing explanation**.

| Responsibility | Owner | Why |
| --- | --- | --- |
| Intent classification & multi-turn topic switching | **AI** (`app/agents/router.py`) | Handles natural phrasing, implicit switches, and mixed context using Pydantic-validated JSON (`RouteDecision`). |
| Natural-language explanations & troubleshooting tips | **AI** (`billing.py`, `technical.py`, `sales.py`) | Turns structured tool results into clear, empathetic answers. |
| Authentication, JWT verification & RBAC | **Traditional code** (`app/services/auth.py`, `routes.py`) | Security decisions must never depend on an LLM. |
| Invoice, site status, and plan lookups | **Traditional code** (`app/tools/*`) | Prevents hallucinated amounts, due dates, uptime statuses, or prices; enforces `customer_id` scoping. |
| Greeting fast-path (`"hi"`, `"hiiii"`, `"thanks"`) | **Traditional code** (`orchestrator.py`) | Avoids wasting LLM rate-limit quota and prevents greetings from triggering bogus human escalations. |
| Explicit ticket creation (`"create tickett for this"`) | **Traditional code** (`orchestrator.py`) | Guarantees a real DB `Ticket` row, handoff record, team mapping, and genuine `TKT-XXXXXXXX` ID without risking specialist hallucination. |
| Duplicate open ticket prevention | **Traditional code** (`orchestrator.py`) | Queries existing `open` ticket per `conversation_id` before inserting. |
| Ticket status, priority & team updates | **Traditional code** (`routes.py`, `schemas.py`) | Strict `Literal[...]` Pydantic validation and atomic commits/rollbacks. |
| Anti-hallucination guardrail | **Both** (prompt rule #8 + deterministic ticket path) | Specialists explicitly refuse to claim a ticket was created, and deterministic code intercepts explicit requests first. |
| Rate-limit retry & cooldowns | **Traditional code** (`groq_client.py`, `CustomerChat.jsx`) | Protects UX and DB consistency during Groq `429`/timeout bursts. |

---

## 5. Error Handling & Reliability

### LLM Rate Limits & Transient Failures
- **Centralized wrapper**: All 4 agents (`router`, `billing`, `technical`, `sales`) call `call_chat_completion()` in `app/services/groq_client.py`.
- **No double-retry stacking**: The Groq SDK client sets `max_retries=0` so our loop owns retry timing completely.
- **Retry-After parsing**: Extracts `Retry-After` HTTP header (or `"try again in X.Ys"` / `ms` from Groq error text), clamps waits to `1–25s`, retries up to `3` attempts for `429`, timeout, connection, and `5xx` errors.
- **Graceful HTTP responses**: Exhausted retries raise `LLMServiceBusyError`, which `routes.py` converts into HTTP `429` or `503` with a `Retry-After` header (exposed via CORS `expose_headers=["Retry-After"]`).
- **Frontend resilience**: `CustomerChat.jsx` auto-retries `429`/`502`/`503`/network errors up to `2` times with a live countdown (`"Server is busy. Retrying automatically in Xs..."`), shows a spinning indicator and slow-request banner after `3.5s`, and exposes a manual **Retry** button that re-sends without duplicating the customer message.

### Database & Input Safety
- `orchestrator.py` wraps routing, tool execution, and persistence in `try/except` with `db.rollback()` so failed LLM calls never leave partial transactions.
- All mutation endpoints validate inputs with Pydantic (`Literal` enums, length bounds) and roll back on `SQLAlchemyError`.
- Invalid ticket IDs, conversation IDs, or customers return `404`; closed conversations return `409`; unauthorized requests return `401`/`403`.
- Malformed LLM router JSON or schema mismatches raise `ValueError` (handled cleanly as HTTP `400` after rollback).

### Bug Post-Mortem: Specialist Hallucinated Ticket Creation
- **Symptom**: Sending `"create tickett for this"` after a technical answer kept the conversation on `technical`, which replied *"Your support ticket has been created"* without creating a DB row or `TKT-` ID.
- **Fix**: Added deterministic `_is_ticket_request()` fast-path in `orchestrator.py` (with negation exclusions like `"don't create a ticket"`), updated `ROUTER_SYSTEM_PROMPT` to always send ticket requests to `human`, and added rule #8 forbidding ticket-creation claims across all 3 specialist prompts.

---

## 6. System Architecture

```mermaid
flowchart LR
    U[Customer / Staff Browser] --> FE["React + Vite (Vercel)\nAuth Gate · Dashboard · Conversations\nHandoffs · Tickets · Persistent Chatbot"]
    FE -->|"REST + Bearer JWT"| API["FastAPI (Railway)\nroutes.py · auth.py"]
    API --> ORCH["Orchestrator\norchestrator.py"]
    ORCH -->|"Pure greetings"| FAST1["Instant Assistant Reply"]
    ORCH -->|"Ticket request"| FAST2["Instant Ticket + Handoff\n(TKT-XXXXXXXX)"]
    ORCH --> RTR["Router Agent\nrouter.py"]
    RTR -->|"billing"| BILL["Billing Agent\n+ lookup_invoice()"]
    RTR -->|"technical"| TECH["Technical Agent\n+ check_site_status()"]
    RTR -->|"sales"| SALE["Sales Agent\n+ get_hosting_plans()\n+ book_sales_call()"]
    RTR -->|"human"| ESC["Ticket Creation\n(deduplicated)"]
    RTR & BILL & TECH & SALE --> GROQ["groq_client.py\ncall_chat_completion()\n(Retry-After loop)"]
    GROQ --> LLM["Groq API\n(openai/gpt-oss-20b)"]
    ORCH & BILL & TECH & SALE & ESC --> DB[("PostgreSQL\n8 tables · Alembic")]
```

### Frontend Architecture (`support-triage-frontend`)
- **Strict auth gate**: Nothing renders inside `AgentConsole` until signed in via **Log In** or **Sign Up** (`localStorage` token + user).
- **4 Workspace Views + Embedded Chatbot**: Dashboard (KPI cards, agent status, recent conversations), Conversations (search + status filter + timeline drawer with highlighted handoffs), Handoffs (2-column context card grid), Tickets (concise preview + detail drawer + status/priority/team dropdowns), and Chatbot (per-user `localStorage` persistence + sidebar recent chats).
- **Safe formatting**: `FormattedText.jsx` renders Markdown tables, `**bold**`, and `` `code` `` without injecting raw HTML.
- **SPA routing**: `vercel.json` rewrites all paths to `/index.html` to prevent `404` errors on `/console` and `/chat`.

---

## 7. Deployment & CI

| Component | Platform | Configuration |
| --- | --- | --- |
| **Backend** | Railway | Built from `support-triage-backend/Dockerfile`; listens on `${PORT:-8000}` (`sh -c` expansion). Live URL: `https://support-triage-backend-production-3cee757b.up.railway.app` |
| **Database** | Railway PostgreSQL | Connected via `DATABASE_URL` (`postgresql+psycopg://...`); verified via `/health/database` (`SELECT 1`). |
| **Frontend** | Vercel | Vite build (`dist/`); `VITE_API_BASE_URL` points to Railway URL; `vercel.json` handles SPA rewrites. Live URL: `https://support-triage-frontend.vercel.app` |
| **Local Stack** | Docker Compose | Root `docker-compose.yml` runs `postgres:16-alpine`, `backend` (`:8000`), and `frontend` (`:5173 → 80`). |
| **CI** | GitHub Actions | Backend runs `python -m pytest tests/ -v`; Frontend runs `npm ci && npm run build` on push/PR to `main`. |

---

## 8. Costs & API Usage

- **LLM Usage (Groq)**:
  - Each normal message makes **2 LLM calls** (1 router call capped at `max_completion_tokens=400`, 1 specialist call capped at `max_completion_tokens=300` or `400`).
  - Greetings and explicit ticket-creation requests make **0 LLM calls**.
  - Human escalations routed via the LLM make **1 LLM call** (router only).
  - Bounded `max_completion_tokens` and fast-paths keep per-conversation token usage low and fit comfortably within Groq's free/low-cost tier for demos and evaluation.
- **Hosting (Railway & Vercel)**:
  - **Vercel**: Hobby/free tier covers Vite static hosting and preview deployments.
  - **Railway**: Usage-based / trial tier covers one lightweight FastAPI container and one small PostgreSQL instance.
- **Cost controls to add at scale**: Per-user/IP rate limiting, conversation history truncation window, token-usage logging per request, and spending alerts on Groq/Railway.

---

## 9. Limitations & Known Gaps

Honest list of current gaps before full production launch:

1. **Demo staff authentication**: `POST /api/auth/login` validates `customer` emails against PostgreSQL, but `agent`/`admin` login accepts any non-empty password without a hashed `users`/`staff` table or password column.
2. **Unprotected metadata route**: `GET /api/conversations/{conversation_id}` currently lacks `require_roles(...)` / ownership enforcement (unlike `/timeline` and `/messages`).
3. **No API rate limiting or audit log table**: Ticket status/priority/team changes update the row in place without storing `updated_by` or resolution notes.
4. **Entity extraction gap**: `orchestrator.py` does not yet extract a specific `invoice_number` or `domain` to pass to `billing_agent()` / `technical_agent()`, so tools return all records scoped to `customer_id`.
5. **Demo-backed tools**: `check_site_status()` reads stored database status (not a live HTTP probe), and `book_sales_call()` creates a `requested` record without real calendar slot checks or confirmation.
6. **Dashboard chart & UI polish**: The 7-day activity polyline on the Dashboard currently uses static coordinates rather than live aggregated counts; `CustomerChat` does not yet offer paginated chat history beyond recent conversations.
7. **Frontend language & Docker build env**: Frontend is React + JavaScript (not TypeScript). Root `docker-compose.yml` builds the frontend without injecting `VITE_API_BASE_URL` as a Docker build arg, and migrations/seed are run manually after container startup.
8. **CI linting**: Backend CI runs `pytest tests/ -v` but does not yet enforce `ruff`/`flake8`; frontend CI runs `npm run build` without `npm run lint`.

---

## 10. Evaluation & Demo Results

### Automated Tests (`python -m pytest tests/ -v`)
- **Result:** `8 passed` in `~2.5s` (offline, in-memory SQLite, mocked LLM):
  - `test_customer_isolation_billing_and_technical`
  - `test_ticket_status_and_assignment_endpoints`
  - `test_duplicate_open_ticket_protection`
  - `test_greeting_skips_llm_and_avoids_human_escalation`
  - `test_call_chat_completion_retries_on_rate_limit`
  - `test_send_message_returns_429_with_retry_after_when_llm_busy`
  - `test_ticket_request_creates_real_ticket_immediately`
  - `test_ticket_request_matcher_precision`

### 20-Case Routing Evaluation (`python -m eval.run_eval`)
Run against Groq (`openai/gpt-oss-20b`) across billing, technical, sales, human escalation, topic switches, and urgent cases:

- **Overall Accuracy:** `20/20 (100.0%)`
- **Per-Class Precision & Recall:**
  - `billing`: Precision `100.0%`, Recall `100.0%`
  - `technical`: Precision `100.0%`, Recall `100.0%`
  - `sales`: Precision `100.0%`, Recall `100.0%`
  - `human`: Precision `100.0%`, Recall `100.0%`
- **Confusion Matrix (rows = expected, cols = predicted):**

| Expected \ Predicted | billing | technical | sales | human |
| --- | :---: | :---: | :---: | :---: |
| **billing** | 5 | 0 | 0 | 0 |
| **technical** | 0 | 5 | 0 | 0 |
| **sales** | 0 | 0 | 5 | 0 |
| **human** | 0 | 0 | 0 | 5 |

*(Note: this baseline was measured before the latest ticket-request rule addition in `router.py`; re-run `python -m eval.run_eval` after future prompt changes.)*

### Suggested 10-Minute Live Demo Script
1. **Auth gate & Sign Up (1 min)**: Open Vercel frontend, confirm workspace is gated, show Log In / Sign Up tabs, log in as `admin` (for full ticket-assignment permissions).
2. **Greeting fast-path & Billing enquiry (1.5 min)**: Send `"hiiii"` (instant reply, no ticket created), then ask about invoice `INV-1002` — verify formatted Markdown table grounded in PostgreSQL data.
3. **Topic switch to Technical (1.5 min)**: Report a website outage/issue — show router switches from `billing → technical` and returns database-backed site status.
4. **Sales enquiry (1 min)**: Ask about hosting plans — verify fixed demo catalogue (`Starter`, `Business`, `Enterprise`).
5. **Instant Ticket Creation & Deduplication (2 min)**: Type `"create tickett for this"` — verify instant `TKT-XXXXXXXX` response assigned to `tech_ops`; send `"open a ticket"` again and verify the same ticket ID is reused.
6. **Agent Console: Handoffs & Timeline (1.5 min)**: Open **Handoffs** grid, then open the conversation timeline drawer — highlight distinct `HANDOFF` cards (violet agent switches, amber `human` escalation) and formatted Markdown tables.
7. **Ticket Management & Persistence (1.5 min)**: Open **Tickets**, view the structured detail drawer, change priority (`urgent`), reassign team, resolve & reopen, then refresh the page to confirm PostgreSQL persistence.
