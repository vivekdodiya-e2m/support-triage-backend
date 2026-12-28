# SupportFlow AI — Backend (Project #22: Support Triage Team)

SupportFlow AI is a multi-agent customer support platform for a hosting and website maintenance service. It receives billing, technical, sales, and escalation enquiries in a single chat, classifies intent with an LLM router, dispatches to customer-scoped specialist agents backed by PostgreSQL tools, persists full handoff history, and escalates unresolved or explicit ticket requests to human support teams.

> **Live Backend (Railway):** https://support-triage-backend-production-3cee757b.up.railway.app  
> **Live Frontend (Vercel):** https://support-triage-frontend.vercel.app  
> **Frontend Repository:** https://github.com/vivekdodiya-e2m/support-triage-frontend  
> **Engineering Decisions & Architecture:** [DECISIONS.md](./DECISIONS.md)

---

## Key Features

- **Multi-Agent Orchestration**: Routes requests across `billing`, `technical`, `sales`, and `human` with persisted `Handoff` records whenever ownership changes.
- **Deterministic Fast-Paths**:
  - Pure greetings (`"hi"`, `"hiiii"`, `"hello"`, `"thanks"`) reply immediately without calling Groq or creating bogus human tickets.
  - Explicit ticket-creation requests (including typos like `"tickett"`) deterministically create a real PostgreSQL `Ticket`, record a `Handoff` to `human`, map `assigned_team` from the active specialist (`billing → billing_team`, `technical → tech_ops`, `sales → sales_team`, else `human_support`), and return the `TKT-XXXXXXXX` reference immediately.
- **Customer-Scoped Specialist Tools**:
  - **Billing** (`app/tools/billing_tools.py`): `lookup_invoice()` strictly scoped by `customer_id`.
  - **Technical** (`app/tools/technical_tools.py`): `check_site_status()` strictly scoped by `customer_id` (database-backed demo status).
  - **Sales** (`app/tools/sales_tools.py`): fixed demo hosting plan catalogue (`Starter`, `Business`, `Enterprise`) and `book_sales_call()` requiring a known customer and future timezone-aware timestamp.
- **Anti-Hallucination & Duplicate Escalation Protection**:
  - All specialist prompts explicitly forbid claiming a ticket was created.
  - Repeated human escalations or ticket requests in a conversation with an existing `open` ticket reuse the existing ticket reference instead of creating duplicates.
- **Centralized Rate-Limit Retry & Resilience**:
  - All agents (`router`, `billing`, `technical`, `sales`) call Groq through `call_chat_completion()` in `app/services/groq_client.py` with `max_retries=0` on the SDK client, bounded `Retry-After` parsing (`1–25s`), retries on `429`/timeout/connection/`5xx`, and HTTP `429`/`503` responses with exposed `Retry-After` headers.
- **JWT Authentication & Basic RBAC**:
  - HS256 JWT auth (`customer`, `agent`, `admin`) implemented with Python stdlib (`hmac`, `hashlib`, `base64`) in `app/services/auth.py`.
  - Customers can only access their own conversations; agents access the console and update ticket status/priority; admins assign tickets across predefined teams.
- **Ticket & Handoff Operations**:
  - Persistent status (`open`/`resolved` with `resolved_at`), priority (`low`/`normal`/`high`/`urgent`), team assignment (`human_support`, `billing_team`, `tech_ops`, `sales_team`), and cross-conversation handoff feed (`GET /api/handoffs`).
- **Measured Evaluation & Automated Tests**:
  - 20-case labeled routing evaluation suite (`eval/eval_cases.json`, `eval/run_eval.py`).
  - Automated `pytest` suite (`tests/test_api_and_tools.py`) using in-memory SQLite and FastAPI `TestClient`.

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| API Framework | Python 3.12+ (Docker) / 3.14 (local), FastAPI, Uvicorn |
| Database | PostgreSQL (Railway in production, `postgres:16-alpine` in Docker Compose) |
| ORM & Migrations | SQLAlchemy, Alembic (`migrations/`), psycopg |
| Validation | Pydantic v2 |
| LLM Provider | Groq SDK (`GROQ_MODEL=openai/gpt-oss-20b` by default) |
| Authentication | HS256 JWT (`app/services/auth.py`) |
| Testing & Eval | `pytest`, `httpx`, custom CLI routing evaluator |
| Containerization & CI | Docker, Docker Compose, GitHub Actions (`.github/workflows/ci.yml`) |

---

## Repository Structure

```text
support-triage-backend/
├── .github/workflows/ci.yml   # Runs pytest on push/PR to main
├── app/
│   ├── agents/
│   │   ├── router.py          # Structured JSON intent routing (RouteDecision)
│   │   ├── billing.py         # Billing specialist agent
│   │   ├── technical.py       # Technical support specialist agent
│   │   └── sales.py           # Sales specialist agent
│   ├── api/
│   │   ├── routes.py          # Auth, conversations, timeline, handoffs, tickets
│   │   └── schemas.py         # Pydantic request/response schemas
│   ├── models/                # 8 SQLAlchemy ORM models
│   ├── schemas/
│   │   └── agent.py           # RouteDecision, HandoffContract, AgentResponse
│   ├── services/
│   │   ├── auth.py            # HS256 JWT & require_roles() RBAC dependencies
│   │   ├── groq_client.py     # Shared Groq client + Retry-After retry loop
│   │   └── orchestrator.py    # Fast-paths, routing, handoffs, tickets, commit/rollback
│   ├── tools/
│   │   ├── billing_tools.py   # lookup_invoice()
│   │   ├── technical_tools.py # check_site_status()
│   │   └── sales_tools.py     # get_hosting_plans(), book_sales_call()
│   ├── database.py            # SQLAlchemy engine & get_db session dependency
│   └── main.py                # FastAPI app, CORS (incl. Retry-After expose), health checks
├── eval/
│   ├── eval_cases.json        # 20 labeled routing test cases
│   └── run_eval.py            # Accuracy, precision/recall, confusion matrix runner
├── migrations/                # Alembic migrations & version scripts
├── scripts/                   # Seed, verification, and manual smoke scripts
├── tests/
│   └── test_api_and_tools.py  # Automated unit & API integration tests (8 tests)
├── alembic.ini
├── Dockerfile
├── requirements.txt
├── .env.example
├── DECISIONS.md
└── README.md
```

---

## Environment Variables

Copy `.env.example` to `.env` (never commit `.env` to GitHub):

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `DATABASE_URL` | Yes | — | SQLAlchemy URL, e.g. `postgresql+psycopg://user:pass@host:5432/db` |
| `GROQ_API_KEY` | Yes | — | Groq API key used by router and specialist agents |
| `GROQ_MODEL` | No | `openai/gpt-oss-20b` | Groq chat completion model identifier |
| `JWT_SECRET` | Recommended | `dev-supportflow-secret-change-in-prod` | Secret key for signing HS256 JWTs (set a strong random value in production) |
| `JWT_EXPIRY_SECONDS` | No | `86400` | JWT lifetime in seconds |
| `PORT` | No (Railway sets it) | `8000` | Listening port used by the Dockerfile entrypoint |

---

## Quick Start

### Option 1: Docker Compose (full stack from workspace root)

From the parent workspace directory containing `docker-compose.yml`, `support-triage-backend/`, and `support-triage-frontend/`:

```bash
# 1. Ensure support-triage-backend/.env contains GROQ_API_KEY, GROQ_MODEL, and JWT_SECRET
# 2. Start PostgreSQL, backend, and frontend
docker compose up --build

# 3. Apply migrations and load seed data in another terminal
docker compose exec backend alembic upgrade head
docker compose exec backend python -m scripts.seed
```

Local URLs:
- **Frontend:** http://localhost:5173
- **Backend API:** http://localhost:8000
- **Swagger Docs:** http://localhost:8000/docs

### Option 2: Run Backend Locally

```powershell
cd support-triage-backend
pip install -r requirements.txt
copy .env.example .env
# Edit .env with DATABASE_URL, GROQ_API_KEY, GROQ_MODEL, JWT_SECRET

alembic upgrade head
python -m scripts.seed
python -m scripts.verify_seed

python -m uvicorn app.main:app --reload
```

---

## API Reference

| Method | Endpoint | Auth / Roles | Purpose |
| --- | --- | --- | --- |
| `GET` | `/` | Public | Service status banner |
| `GET` | `/health` | Public | Liveness probe |
| `GET` | `/health/database` | Public | PostgreSQL `SELECT 1` connectivity check |
| `POST` | `/api/auth/signup` | Public | Register a new customer and return a JWT |
| `POST` | `/api/auth/login` | Public | Authenticate and return a JWT (`customer`, `agent`, `admin`) |
| `GET` | `/api/auth/me` | Any authenticated | Return current JWT user claims |
| `POST` | `/api/conversations` | `customer` (own), `agent`, `admin` | Create a new conversation |
| `GET` | `/api/conversations` | `agent`, `admin` | List conversations (optional `?status=`) |
| `GET` | `/api/conversations/{id}` | Public (see Limitations) | Fetch conversation metadata |
| `POST` | `/api/conversations/{id}/messages` | `customer` (own), `agent`, `admin` | Process message through fast-paths, router, and specialist |
| `GET` | `/api/conversations/{id}/timeline` | `customer` (own), `agent`, `admin` | Merged chronological messages and handoffs |
| `GET` | `/api/handoffs` | `agent`, `admin` | List all handoffs joined with customer metadata |
| `GET` | `/api/tickets` | `agent`, `admin` | List tickets (optional `?status=`, `?priority=`, `?assigned_team=`) |
| `PATCH` | `/api/tickets/{ticket_id}/status` | `agent`, `admin` | Update status (`open` / `resolved`) and `resolved_at` |
| `PATCH` | `/api/tickets/{ticket_id}/priority` | `agent`, `admin` | Update priority (`low` / `normal` / `high` / `urgent`) |
| `PATCH` | `/api/tickets/{ticket_id}/assign` | `admin` | Assign team (`human_support`, `billing_team`, `tech_ops`, `sales_team`) |

---

## Testing & Evaluation

### Automated Unit & API Tests

Uses in-memory SQLite and mocked LLM calls (no Railway or Groq credentials required):

```bash
python -m pytest tests/ -v
```

Current result: **8 passed** (customer isolation, ticket status/priority/assignment & RBAC, duplicate escalation protection, greeting fast-path, Groq `429` retry with `Retry-After`, API `429` response handling, instant ticket creation, and ticket-request matcher precision).

*(Note: `scripts/test_*.py` are manual live smoke scripts requiring PostgreSQL and Groq access — always target `tests/` for CI and offline runs.)*

### 20-Case Routing Evaluation

Requires a valid `GROQ_API_KEY`:

```bash
python -m eval.run_eval
```

Measured baseline (prior to the latest ticket-routing prompt update):
- **Overall Accuracy:** `20/20 (100.0%)`
- **Precision & Recall:** `100.0%` across all 4 classes (`billing`, `technical`, `sales`, `human`)
- **Confusion Matrix:** `5/5` on the diagonal for every class, `0` misclassifications

---

## Deployment

- **Backend & Database (Railway)**:
  - Builds from [Dockerfile](./Dockerfile) (`uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`).
  - Required variables: `DATABASE_URL`, `GROQ_API_KEY`, `GROQ_MODEL`, `JWT_SECRET`.
  - Public domain target port matches Railway's injected `PORT` (e.g. `8080`).
  - CORS allows `http://localhost:5173`, `http://127.0.0.1:5173`, `https://support-triage-frontend.vercel.app`, and `https://*.vercel.app` preview URLs, with `Retry-After` exposed.
- **Frontend (Vercel)**:
  - Built with Vite (`npm run build` → `dist/`) and `vercel.json` SPA rewrites for `/console` and `/chat`.
  - Set `VITE_API_BASE_URL` to the Railway backend URL (no trailing slash).
- **CI (GitHub Actions)**:
  - Runs `python -m pytest tests/ -v` on every push and pull request to `main`.

---

## Security Note

Do not commit `.env`, API keys, database URLs, or production `JWT_SECRET` values. Note that the current login flow for `agent`/`admin` roles is demo-scoped without a hashed staff `users` table; see [DECISIONS.md](./DECISIONS.md#9-limitations--known-gaps) for full production hardening details.
