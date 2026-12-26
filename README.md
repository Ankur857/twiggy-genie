# Twiggy Genie — AI-Powered Food Ordering Agent

An MCP-enabled, guardrail-enforced agentic AI food ordering platform built for the **India AI Open Round 2** competition.

## Overview

Twiggy Genie enables users to discover restaurants, filter menus, manage carts, preview and explicitly approve orders, track simulated deliveries, and cancel eligible orders through:
1. A responsive **Next.js + TypeScript + Tailwind CSS** web application
2. An integrated **LangGraph AI assistant** (`POST /api/chat` & `POST /api/chat/stream`)
3. A genuine **Streamable HTTP MCP server** at `/mcp` (official Python MCP SDK) with Bearer JWT authentication and all 8 required tools

All safety, dietary, allergy, Jain, vegan, spice, budget, availability, confirmation, and idempotency rules are enforced **deterministically in the backend service layer**, never solely by LLM prompts.

---

## Features

- **Official dataset intact**: 120 restaurants (`R001`–`R120`), 3,000 dishes (`D0001`–`D3000`), 6 cities, 40 evaluation intents
- **Authentication & Isolation**: Argon2 password hashing (`pwdlib`), scoped JWTs (`user`, `mcp`, `eval`) with `iss`/`aud`/`jti`, cross-user isolation
- **Deterministic Guardrails**: Allergen aliases, missing/unknown allergen refusal, veg/egg/Jain checks, vegan refusal (never falsely claims veg is vegan), spice limit, budget incl. ₹30 delivery fee, closed-restaurant blocking, prompt-injection sanitization & trust boundaries
- **Atomic Order Checkout**:
  - `POST /orders/preview` (CSPRNG token, SHA-256 hash stored, cart+constraints fingerprint, 5-min expiry)
  - `POST /orders/confirm` (trusted interactive user session only — MCP/eval tokens return `403`)
  - `POST /orders/confirm-extra` (mandatory extra approval for orders > ₹2,000)
  - `POST /orders/place` (atomic DB transaction, explicit `OrderPreview.order_id` FK, row-level locking, strict idempotency)
- **Order Lifecycle & Tracking**: `PLACED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` (deterministic elapsed-time simulation) + idempotent `CANCELLED` before preparation starts
- **Remote MCP Server (`/mcp`)**: Official Python MCP SDK (`mcp 2.4.1`) exposing all 8 mandatory tools with Bearer auth
- **Evaluation Auth (`POST /api/eval/token`)**: Isolated `@eval.twiggy.local` user tokens scoped to prevent self-approval
- **LangGraph Agent**: Multi-turn constraint persistence, ordinal resolution, clarifying questions, live provider support (Gemini/Groq/OpenAI) with transparent `deterministic-langgraph` offline fallback
- **Production Readiness**: Alembic migrations, Dockerfiles, `docker-compose.yml`, GitHub Actions CI, correlation IDs, rate limiting, restricted CORS, sanitized errors

---

## Technology Stack

- **Backend**: Python 3.12+/3.14, FastAPI, SQLAlchemy 2.x, Alembic, Pydantic v2, PostgreSQL (`psycopg` 3)
- **Auth**: PyJWT (`HS256` with `iss`/`aud`/`jti`/`scope`), Argon2 (`pwdlib`)
- **MCP**: Official Python MCP SDK (`mcp 2.4.1`, `MCPServer`, Streamable HTTP)
- **Agent**: LangGraph + LangChain Core (configurable Gemini / Groq / OpenAI-compatible / deterministic fallback)
- **Frontend**: Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, Lucide icons
- **Testing & Eval**: Pytest, Pytest-Asyncio, custom 40-intent + 6-adversarial evaluation runner

---

## Repository Structure

```text
twiggy-genie-ai-open/
├── backend/
│   ├── agent/                  # LangGraph state graph & constraint extractor
│   ├── migrations/             # Alembic migrations (0001_complete_schema)
│   ├── routers/                # auth, users, cart, orders, eval, chat
│   ├── services/               # restaurant, cart, guardrail, confirmation, order, rate_limit
│   ├── alembic.ini
│   ├── config.py               # Centralized Pydantic settings
│   ├── database.py             # SQLAlchemy engine & pooling
│   ├── dependencies.py         # JWT auth & approval-scope enforcement
│   ├── mcp_server.py           # Official MCP SDK Streamable HTTP server (/mcp)
│   ├── main.py                 # FastAPI app, middleware, /mcp mount
│   ├── models.py               # ORM models
│   ├── schemas.py              # Pydantic request/response contracts
│   ├── security.py             # Argon2 hashing & scoped JWTs
│   ├── seed.py                 # Repeatable dataset seeder
│   ├── .env.example
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/app/                # /, /auth, /restaurants, /restaurants/[id], /cart, /checkout, /orders, /preferences, /assistant, /mcp
│   ├── src/components/         # AuthContext, Navbar
│   ├── src/lib/                # Typed API client & domain types
│   ├── .env.example
│   ├── Dockerfile
│   └── package.json
├── data/twiggy_genie_v1/       # Official dataset (restaurants, dishes, intents)
├── evaluation/                 # run_eval.py & results.json
├── tests/                      # Isolated pytest suite
├── docs/                       # Complete competition documentation
├── .github/workflows/ci.yml    # GitHub Actions CI
├── docker-compose.yml
└── pytest.ini
```

---

## Local Setup & Startup

### 1. Environment Variables
Copy placeholders and configure real values (never commit `.env`):
```powershell
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env.local
```

### 2. Backend (PostgreSQL + Alembic + Seed + FastAPI)
```powershell
cd backend
.\venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
python seed.py
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```
- API Docs: `http://127.0.0.1:8000/docs`
- Health: `http://127.0.0.1:8000/health`
- Readiness: `http://127.0.0.1:8000/ready`
- MCP Endpoint: `http://127.0.0.1:8000/mcp`

### 3. Frontend (Next.js)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000`.

### 4. Docker Compose (Full Stack)
```bash
docker compose up --build
```

---

## Testing & Evaluation

```powershell
# Isolated pytest suite (never modifies dev PostgreSQL DB)
backend\venv\Scripts\python.exe -m pytest -v --tb=short

# 40 official intents + 6 independent adversarial checks
backend\venv\Scripts\python.exe evaluation\run_eval.py
```

Latest verified results (offline deterministic LangGraph mode):
- **Pytest**: `11/11 passed (100%)`
- **Evaluation**: `46/46 passed (100.0%)` — `40/40` official intents, `6/6` adversarial checks

---

## Documentation Index

- [Architecture](docs/ARCHITECTURE.md)
- [API Documentation](docs/API_DOCUMENTATION.md)
- [MCP Setup Guide](docs/MCP_SETUP.md)
- [Agent Workflow](docs/AGENT_WORKFLOW.md)
- [Guardrails](docs/GUARDRAILS.md)
- [Database Schema](docs/DATABASE_SCHEMA.md)
- [Implementation Status](docs/IMPLEMENTATION_STATUS.md)
- [Evaluation Report](docs/EVALUATION_REPORT.md)
- [Test Report](docs/TEST_REPORT.md)
- [Deployment Guide](docs/DEPLOYMENT.md)
- [Requirements Traceability](docs/REQUIREMENTS_TRACEABILITY.md)
- [Demo Script & Interview Q&A](docs/DEMO_SCRIPT.md)

---

## Known Limitations

- No separate official competition PDF rubric was included in the repository; requirements are traced against `data/twiggy_genie_v1/README.md`, `intents.json`, and the engineering brief.
- Order payment and delivery tracking are deterministically simulated (no real payment gateway or courier dispatch).
- The official dataset does not include vegan flags or cross-contamination certifications; vegan requests are honestly refused rather than falsely labelled safe.
- Live LLM providers (Gemini/Groq/OpenAI) require user-supplied API keys; without keys, the system transparently runs `deterministic-langgraph` orchestration.
