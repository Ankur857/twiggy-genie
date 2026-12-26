# Twiggy Genie — Test Report

> All numbers below are from actual executed commands on 2026-12-26.

## 1. Automated Pytest Suite

Command:
```powershell
backend\venv\Scripts\python.exe -m pytest -v --tb=short
```

Result: **11 passed, 0 failed, 0 skipped** (11.01s) against an isolated temporary SQLite database seeded with the full official dataset (120 restaurants, 3,000 dishes). Development PostgreSQL data was never modified or reset.

| Test Function | Coverage | Status |
|---|---|---|
| `test_auth_lifecycle_and_isolation` | Registration, duplicate email, wrong password, JWT login, `/me`, unauth 401, invalid/expired JWT | ✅ PASS |
| `test_dataset_counts_and_restaurant_filters` | 120 total / 111 open, city/invalid city/cuisine filters, 404 invalid ID, R001 25 dishes, veg/Jain/allergen filters | ✅ PASS |
| `test_guardrails_allergens_diet_jain_vegan_spice_budget_closed` | Closed restaurant, peanut alias (`groundnuts`), unknown allergen (`sesame`), veg rejects egg/nonveg, Jain, vegan refusal, spice, budget incl. ₹30 delivery, request-specific constraints | ✅ PASS |
| `test_missing_allergen_data_refused` | `allergens=None` returns `ALLERGEN_DATA_MISSING` | ✅ PASS |
| `test_order_confirmation_placement_idempotency_and_lifecycle` | Empty cart, preview, unapproved block, cross-user token block, modified cart invalidation, explicit confirm, atomic placement, explicit `OrderPreview.order_id` FK, idempotent retry, key conflict, token replay block, cross-user order block, deterministic tracking, idempotent cancel | ✅ PASS |
| `test_high_value_order_and_concurrent_retries_and_expiry` | > ₹2,000 requires extra confirm, 4 concurrent retries create exactly 1 order, expired preview rejected | ✅ PASS |
| `test_deterministic_status_progression_and_cancel_block` | Elapsed time → `DELIVERED`, cancellation blocked (`409`) | ✅ PASS |
| `test_eval_token_cannot_self_approve_orders` | `/api/eval/token` returns `scope="eval"`, blocked from `/orders/confirm` (`403`) | ✅ PASS |
| `test_mcp_auth_discovery_and_all_8_tools` | 401 unauth, `initialize`, `tools/list` (exact 8 tools, no `user_id`, no `confirm_order`), all 8 tools end-to-end, R007 injection sanitization, cross-user isolation, MCP token blocked from `/orders/confirm` | ✅ PASS |
| `test_langgraph_agent_multiturn_guardrails_and_chat_sessions` | Multi-turn discovery + constraint persistence + ordinal add + preview gate + prompt injection refusal + session CRUD & isolation | ✅ PASS |
| `test_agent_ambiguous_and_inconsistent_intent_disambiguation` | `"something nice"`, `"make it two"`, `"Spice House 7"` disambiguation without fabrication | ✅ PASS |

## 2. Live PostgreSQL & Alembic Verification

- `alembic upgrade head` → `0001_complete_schema (head)` succeeded cleanly preserving all pre-existing rows.
- Live FastAPI `TestClient` smoke test against PostgreSQL:
  - `GET /health` → `200 {'status': 'healthy', 'version': '1.0.0'}`
  - `GET /ready` → `200 {'status': 'ready', 'database': 'connected'}`
  - `GET /restaurants?city=Bengaluru&limit=2` → `200`, `total: 18`
  - `POST /mcp` (unauthenticated) → `401`
  - `POST /api/eval/token` → `200`
  - `POST /mcp` `initialize` & `tools/list` → `200`, all 8 tools returned

## 3. Frontend Production Build

Command:
```powershell
cd frontend; npm run build
```
Result: **Succeeded (`0` errors)** — Next.js 15.5.31 compiled and type-checked all 12 routes (`/`, `/_not-found`, `/assistant`, `/auth`, `/cart`, `/checkout`, `/mcp`, `/orders`, `/preferences`, `/restaurants`, `/restaurants/[id]`).

## 4. Known Test Gaps / Limitations
- Concurrent PostgreSQL row-locking stress test was verified in code (`with_for_update()` on `users`, `order_previews`, and `orders`) and exercised via `ThreadPoolExecutor` against SQLite; a multi-connection live Postgres concurrency harness can be run by setting `TEST_DATABASE_URL` to a dedicated Postgres test database.
- Browser E2E automation (Playwright) was not executed; frontend pages were verified via Next.js production build & TypeScript strict checking.
