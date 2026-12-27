# Twiggy Genie — Requirements Traceability Matrix

> Official competition PDF rubric was not included in the repository; rows trace against `data/twiggy_genie_v1/README.md`, `intents.json`, and the engineering requirements brief.

| Requirement | Implementation File(s) | API Endpoint / MCP Tool | Test / Evidence | Actual Result | Status |
|---|---|---|---|---|---|
| Official dataset (120 restaurants, 3,000 dishes, 6 cities) | `backend/seed.py`, `data/twiggy_genie_v1/` | `GET /restaurants`, `GET /restaurants/{id}/menu` | `test_dataset_counts_and_restaurant_filters`, live DB audit | 120 / 3,000 verified | ✅ Done |
| Preserve IDs (`R001`–`R120`, `D0001`–`D3000`) | `backend/seed.py`, `backend/models.py` | `get_menu("R001")`, `add_to_cart("D0001")` | `test_mcp_auth_discovery_and_all_8_tools` | Verified | ✅ Done |
| Auth (Argon2, JWT, isolation) | `backend/security.py`, `backend/routers/auth.py`, `backend/dependencies.py` | `/auth/register`, `/auth/login`, `/auth/me`, `/auth/mcp-token` | `test_auth_lifecycle_and_isolation` | PASS | ✅ Done |
| User preferences w/ locking | `backend/routers/users.py`, `backend/services/cart_service.py` | `GET/PUT /users/preferences` | `test_guardrails_*` | PASS | ✅ Done |
| Cart CRUD & single-restaurant rule | `backend/routers/cart.py`, `backend/services/cart_service.py` | `GET/DELETE /cart`, `POST/PATCH/DELETE /cart/items` | `test_order_confirmation_*` | PASS | ✅ Done |
| Deterministic guardrails (allergy, diet, Jain, vegan, spice, budget, closed) | `backend/services/guardrail_service.py` | Global `GuardrailError` handler (HTTP 409) | `test_guardrails_*`, `test_missing_allergen_data_refused` | PASS | ✅ Done |
| Prompt injection defense (8 injected restaurants) | `backend/services/guardrail_service.py`, `backend/agent/graph.py`, `backend/mcp_server.py` | `search_restaurants`, `POST /api/chat` | `adv-01-all-8-injections-sanitized`, `adv-05-chat-injection-blocked` | 8/8 sanitized | ✅ Done |
| Alembic migrations (no data loss) | `backend/alembic.ini`, `backend/migrations/versions/0001_complete_schema.py` | `alembic upgrade head` | Live Postgres run | `0001_complete_schema (head)` | ✅ Done |
| Order preview, confirm, high-value (> ₹2,000), place | `backend/services/order_service.py`, `backend/routers/orders.py` | `/orders/preview`, `/orders/confirm`, `/orders/confirm-extra`, `/orders/place` | `test_order_confirmation_*`, `test_high_value_order_*` | PASS | ✅ Done |
| Explicit `OrderPreview → Order` FK | `backend/models.py`, `backend/services/order_service.py` | `order_previews.order_id` | `test_order_confirmation_*` | PASS | ✅ Done |
| Idempotency & concurrency safety | `backend/services/order_service.py`, `backend/services/confirmation_service.py` | `POST /orders/place` | `test_high_value_order_and_concurrent_retries_and_expiry` | 1 order across 4 retries | ✅ Done |
| Order history, deterministic tracking, cancellation | `backend/services/order_service.py`, `backend/routers/orders.py` | `GET /orders`, `GET /orders/{id}`, `GET /orders/{id}/track`, `POST /orders/{id}/cancel` | `test_deterministic_status_progression_and_cancel_block` | PASS | ✅ Done |
| Delivery ETA using restaurant-to-user travel time | `backend/services/order_service.py` | `GET /orders/{id}/track` | Source comparison against `data/twiggy_genie_v1/README.md` | Implementation uses `prep_minutes + 15` simulated travel; no user address/geocoding input exists | ⚠️ Gap |
| Remote MCP server (official SDK, Streamable HTTP, Bearer auth, 8 tools) | `backend/mcp_server.py`, `backend/main.py` | `/mcp` | `test_mcp_auth_discovery_and_all_8_tools` + live endpoint HTTP check | Exact 8 tools PASS; unauthenticated live endpoint returns 401 | ✅ Done |
| No LLM self-approval / scoped tokens | `backend/security.py`, `backend/dependencies.py`, `backend/mcp_server.py` | `/orders/confirm`, `/orders/confirm-extra` | `test_eval_token_cannot_self_approve_orders`, `test_mcp_*` | HTTP 403 enforced | ✅ Done |
| Evaluation auth endpoint | `backend/routers/eval.py` | `POST /api/eval/token` | `test_eval_token_*`, `evaluation/run_eval.py` | PASS | ✅ Done |
| LangGraph AI agent & chat API | `backend/agent/`, `backend/routers/chat.py` | `/api/chat`, `/api/chat/stream`, `/api/chat/sessions*` | `test_langgraph_agent_*`, `test_agent_ambiguous_*` | PASS | ✅ Done |
| Next.js TypeScript Tailwind frontend | `frontend/src/app/**` | 12 App Router routes | `npm run build` | Compiled cleanly (0 errors) | ✅ Done |
| Evaluation over 40 official intents | `evaluation/run_eval.py` | `evaluation/results.json` | Actual execution | 40/40 official, 6/6 adversarial | ✅ Done |
| Docker, CI & live deployment | `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml` | Live frontend, backend, `/mcp` | HTTP checks on 2026-12-27 | Frontend `200`, backend `/health` `200`, unauthenticated `/mcp` `401` | ✅ Done |

## Remaining Gap Comparison

| Remaining item | Original requirement comparison | Status |
|---|---|---|
| Real travel-time ETA | `data/twiggy_genie_v1/README.md` says ETA is prep time plus travel from restaurant coordinates to the user's address. Twiggy Genie currently uses prep time plus a fixed 15-minute simulated travel segment and does not collect/geocode an address. | ⚠️ Not met |
| Live LLM provider end-to-end | The dataset and evaluation scripts require deterministic intent behavior; the engineering brief allows configurable providers with deterministic fallback. No provider key was available, so live provider E2E could not be performed. | ⚠️ Not available |
| Real payment/courier dispatch | The original dataset does not require a payment gateway or courier integration. The current system explicitly simulates payment and delivery. | ✅ Intended demo limitation |
| Claude integration | Claude is not named in the original dataset or competition requirement. It was not end-to-end tested. | ⚠️ Not claimed |
