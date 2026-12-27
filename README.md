# Twiggy Genie — AI-Powered Food Ordering Agent

An MCP-enabled, guardrail-enforced agentic AI food ordering platform built for the **India AI Open Round 2** competition.

## Overview

Twiggy Genie enables users to discover restaurants, filter menus, manage carts, preview and explicitly approve orders, track simulated deliveries, and cancel eligible orders through:
1. A responsive **Next.js + TypeScript + Tailwind CSS** web application
2. An integrated **LangGraph AI assistant** (`POST /api/chat` & `POST /api/chat/stream`)
3. A genuine **Streamable HTTP MCP server** at `/mcp` (official Python MCP SDK) with Bearer JWT authentication and all 8 required tools

All safety, dietary, allergy, Jain, vegan, spice, budget, availability, confirmation, and idempotency rules are enforced **deterministically in the backend service layer**, never solely by LLM prompts.

---

## Live Deployments

| Component | URL |
|---|---|
| Frontend | https://twiggy-genie-lemon-zeta.vercel.app |
| Backend API | https://twiggy-genie-backend-i7z5.onrender.com |
| MCP endpoint | https://twiggy-genie-backend-i7z5.onrender.com/mcp |

Verified on 2026-12-27:
- Frontend: HTTP `200`
- Backend health: HTTP `200`
- MCP endpoint without a Bearer token: HTTP `401` (authentication enforced)

---

## Test Login

For a verified isolated test account, use the deployed frontend's
`/auth` page:

1. Open https://twiggy-genie-lemon-zeta.vercel.app/auth.
2. Select **Register**.
3. Enter a name, a unique email address, and a password of at least 8 characters.
4. Select **Create account**. The UI signs in the new account automatically.

The browser E2E flow was verified on 2026-12-27 against an isolated PostgreSQL
database: registration, login, search, cart, explicit confirmation, placement,
and tracking all passed. The temporary test account and database were removed
after verification.

No shared demo credentials are published. For a local isolated test, create
your own account through `/auth` after configuring a separate test database.
Do not reuse production credentials for test or evaluation.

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

## Architecture

The Next.js frontend and LangGraph agent call the FastAPI REST API. The remote
MCP server exposes the same eight tools through the official Python MCP SDK.
REST routers, MCP tools, and the agent delegate to the same backend service
layer, where database-backed guardrails, user isolation, confirmation, and
idempotency are enforced.

```text
Next.js frontend ──> FastAPI REST API ──> shared service layer ──> PostgreSQL
GitHub Copilot ────> /mcp (Bearer JWT) ──> shared service layer ──> PostgreSQL
LangGraph agent ───> REST/chat service ──> shared service layer ──> PostgreSQL
```

See [Architecture](ARCHITECTURE.md) for the detailed trust boundaries,
order sequence, MCP request flow, and guardrail flow.

---

## Installation & Local Setup

### 1. Environment Variables
Copy placeholders and configure real values (never commit `.env`):
```powershell
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env.local
```

### 2. Backend (PostgreSQL + Alembic + Seed + FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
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

## Production Deployment

The live frontend is hosted on Vercel and the backend/MCP service is hosted on
Render. For a new deployment:

1. Provision a managed PostgreSQL database.
2. Deploy `backend/Dockerfile` with `ENVIRONMENT=production`,
   `DATABASE_URL`, a strong `JWT_SECRET_KEY`, `EVAL_API_KEY`,
   `CORS_ORIGINS`, `PUBLIC_API_URL`, and `PUBLIC_FRONTEND_URL`.
3. Deploy `frontend` with `NEXT_PUBLIC_API_URL` set to the backend URL.
4. Run migrations and seed the official dataset.
5. Verify `/health`, `/ready`, and unauthenticated `/mcp` behavior.

See [Deployment Guide](docs/DEPLOYMENT.md) for the complete environment and
cloud checklist.

---

## GitHub Copilot MCP Integration

The repository root `.mcp.json` configures the deployed Streamable HTTP MCP
endpoint and reads the scoped token from `TWIGGY_MCP_TOKEN`. The MCP token
contains no `user_id` parameter and cannot approve orders.

Verified integration:
- GitHub Copilot / VS Code discovers `twiggy-genie`
- Exactly eight tools are exposed: `search_restaurants`, `get_menu`,
  `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`,
  and `cancel_order`
- `place_order` requires a human-approved preview token
- `preview_order` returns `confirmation_id` plus a compatible
  `confirmation_token`; `place_order` accepts either alias
- The server rejects missing/invalid Bearer tokens with HTTP `401`

See [MCP Setup Guide](docs/MCP_SETUP.md) for token setup and the complete
manual Copilot test flow.

---

## External Evaluator Contract

The public evaluation endpoint creates a fresh synthetic account and a
short-lived `scope="eval"` token. It requires no `X-Eval-Key` header.

```powershell
$body = @{
  diet = "veg"
  allergens = @("peanut")
  city = "Bengaluru"
  budget = 500
} | ConvertTo-Json

Invoke-RestMethod `
  -Uri "https://twiggy-genie-lemon-zeta.vercel.app/api/eval/token" `
  -Method Post `
  -ContentType "application/json" `
  -Body $body
```

The response contains top-level `token` and backward-compatible `access_token`.
The evaluation token can use all eight MCP tools, but it cannot invoke the
normal user-only `/orders/confirm` or `/orders/confirm-extra` endpoints.

For an external evaluator without a website login:

1. Call `preview_order` through `/mcp` and retain `confirmation_id`.
2. Explicitly confirm the preview:

   ```text
   POST /api/eval/confirm
   Authorization: Bearer <evaluation token>
   {"confirmation_id":"...", "confirm":true}
   ```

3. For a total above ₹2,000, explicitly complete:

   ```text
   POST /api/eval/confirm-extra
   Authorization: Bearer <evaluation token>
   {"confirmation_id":"...", "confirm":true}
   ```

4. Call MCP `place_order` with the same `confirmation_id` and a unique
   `idempotency_key`.

This is a documented evaluator-only confirmation flow. It still enforces
ownership, expiry, cart revalidation, guardrails, explicit confirmation,
high-value extra confirmation, and idempotency. It does not grant normal
user approval capability or bypass the normal `/orders/confirm` endpoints.

Run the reproducible public smoke test:

```powershell
backend\.venv\Scripts\python.exe evaluation\live_smoke.py
```

The smoke test uses the public Vercel URL, creates fresh synthetic users,
uses all eight MCP tools, confirms and places a simulated order, verifies
duplicate prevention, and tests high-value extra confirmation.

---

## Testing & Evaluation

```powershell
# Isolated pytest suite (never modifies dev PostgreSQL DB)
backend\.venv\Scripts\python.exe -m pytest -v --tb=short

# 40 official intents + 6 independent adversarial checks
backend\.venv\Scripts\python.exe evaluation\run_eval.py
```

Latest verified results (2026-12-27, offline deterministic LangGraph mode):
- **Pytest**: `36/36 passed (100%)`
- **Evaluation**: `46/46 passed (100.0%)` — `40/40` official intents,
  `6/6` adversarial checks, average latency `340.2 ms`, maximum `750.5 ms`
- **Frontend type check**: `npx tsc --noEmit` passed
- **Frontend production build**: `npm run build` passed
- **Evaluator contract**: 10/10 contract tests passed
- **PostgreSQL concurrency**: separate test database; 4 concurrent placement
  attempts created one order, and replay/key-conflict checks passed
- **Alembic empty database**: `upgrade head` created the complete schema
- **Browser E2E**: registration, login, Bengaluru vegetarian search, cart,
  explicit confirmation, placement, and simulated tracking passed locally
- **Next.js workspace-root warning**: fixed via `outputFileTracingRoot`

No live LLM provider API key was configured in the backend `.env` or process
environment, so provider end-to-end testing was not available. The system
continued to use deterministic offline orchestration. Claude integration was
not end-to-end tested and is not claimed as passed.

---

## AI Usage Log

This log covers the entire project development lifecycle and distinguishes
documented assistance from claims that were verified in this repository.

| Assistant | Development lifecycle contribution | Verification status |
|---|---|---|
| ChatGPT | Architecture planning, step-by-step development guidance, code review, debugging, conversational checkout fixes, deployment troubleshooting, MCP integration guidance, and submission review. | Documented project assistance; repository contribution was not independently reconstructed from chat transcripts |
| Claude Code | MCP connection configuration and authentication diagnostics. Full end-to-end ordering could not be verified because authentication issues prevented a complete run. | MCP configuration/authentication assistance documented; full ordering not claimed |
| GitHub Copilot | Implementation assistance, debugging, documentation, automated testing, PostgreSQL concurrency testing, repository audits, and successful external MCP-based ordering. | Verified in this worktree and recorded test/browser/MCP evidence |

AI assistance did not replace validation. Test output, build output, database
queries, browser observations, live endpoint checks, and secret-history scans
are recorded separately in the test report.

---

## Documentation Index

- [Root Architecture](ARCHITECTURE.md)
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
- [Final Submission Checklist](docs/SUBMISSION_CHECKLIST.md)

---

## Known Limitations

- No separate official competition PDF rubric was included in the repository; requirements are traced against `data/twiggy_genie_v1/README.md`, `intents.json`, and the engineering brief.
- Order payment and delivery tracking are deterministically simulated (no real payment gateway or courier dispatch).
- Delivery ETA is currently `prep_minutes + 15` simulated minutes. The
  original dataset describes restaurant-to-user travel time, but the application
  does not collect a user address or perform geocoding, so a real travel-time
  calculation is not implemented.
- Payment is simulated only: no charge, refund, or payment-provider callback
  occurs. Delivery tracking is deterministic simulation, not courier dispatch.
- The official dataset does not include vegan flags or cross-contamination certifications; vegan requests are honestly refused rather than falsely labelled safe.
- Live LLM providers (Gemini/Groq/OpenAI) require user-supplied API keys; without keys, the system transparently runs `deterministic-langgraph` orchestration.
