# Twiggy Genie — Test Report

> All numbers below are from actual executed commands on 2026-12-27.

## 1. Automated Pytest Suite

Command:
```powershell
backend\.venv\Scripts\python.exe -m pytest -v --tb=short
```

Result: **36 passed, 0 failed, 0 skipped** (28.15s) against an isolated temporary SQLite database seeded with the full official dataset (120 restaurants, 3,000 dishes). Development PostgreSQL data was never modified or reset.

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
| `test_official_eval_contract_returns_fresh_isolated_token` | Official profile without custom header returns top-level `token`, alias, fresh user IDs | ✅ PASS |
| `test_eval_contract_rejects_unsupported_diet_and_extra_fields` | Unsupported `vegan` diet and unknown fields return `422` | ✅ PASS |
| `test_eggetarian_profile_allows_egg_and_rejects_meat` | Eggetarian profile allows `D0056` and rejects `D0061` | ✅ PASS |
| `test_eval_contract_cannot_access_existing_real_account` | Legacy email cannot access an existing real account; fresh eval user created | ✅ PASS |
| `test_eval_contract_rate_limits_public_requests` | Public evaluator requests are rate-limited without a secret header | ✅ PASS |
| `test_fresh_eval_token_completes_all_eight_mcp_tools` | Fresh eval token discovers exact eight tools, confirms, places, duplicates, tracks, and cancels | ✅ PASS |
| `test_eval_confirmation_ownership_expiry_and_high_value` | Invalid, expired, and cross-user confirmation IDs fail | ✅ PASS |
| `test_eval_high_value_requires_extra_confirmation` | Standard confirmation alone cannot place; extra confirmation enables placement | ✅ PASS |
| `test_real_user_cannot_use_eval_confirmation_endpoint` | Normal real-user token cannot invoke evaluator confirmation | ✅ PASS |
| `test_eval_budget_guardrail_remains_enforced` | Budget guardrail remains enforced for eval users | ✅ PASS |
| `test_normal_checkout_and_retry` | Normal conversational preview, confirmation, placement, and retry behavior | ✅ PASS |
| `test_missing_session_does_not_create_another_preview` | Missing chat session does not create a replacement preview | ✅ PASS |
| `test_high_value_requires_distinct_second_confirmation` | High-value checkout requires a separate second confirmation | ✅ PASS |
| `test_ambiguous_or_premature_approval_does_not_place` | Five ambiguous/premature approval prompts remain blocked | ✅ PASS |
| `test_eval_token_cannot_place` | Eval-scoped token cannot place a conversational order | ✅ PASS |
| `test_decline_invalidates_original_preview` | Declining checkout invalidates the original preview | ✅ PASS |
| `test_expired_preview_requires_fresh_review` | Expired preview requires a fresh review | ✅ PASS |
| `test_changed_cart_requires_fresh_review` | Cart changes invalidate the existing preview | ✅ PASS |
| `test_checkout_never_delegated_to_live_llm` | Checkout remains deterministic and never delegates to a live LLM | ✅ PASS |
| `test_conversation_search_add_preview_place_track` | Conversation flow covers search, add, preview, place, and track | ✅ PASS |
| `test_new_preview_required_when_cart_changed_before_re_show` | Re-showing a changed cart requires a new preview | ✅ PASS |
| `test_mcp_auth_discovery_and_all_8_tools` | 401 unauth, `initialize`, `tools/list` (exact 8 tools, no `user_id`, no `confirm_order`), all 8 tools end-to-end, R007 injection sanitization, unsupported allergen refusal, cross-user isolation, MCP token blocked from `/orders/confirm` | ✅ PASS |
| `test_langgraph_agent_multiturn_guardrails_and_chat_sessions` | Multi-turn discovery + constraint persistence + ordinal add + preview gate + prompt injection refusal + session CRUD & isolation | ✅ PASS |
| `test_agent_ambiguous_and_inconsistent_intent_disambiguation` | `"something nice"`, `"make it two"`, `"Spice House 7"` disambiguation without fabrication | ✅ PASS |

## 2. Live PostgreSQL & Deployment Verification

- Current local PostgreSQL query:
  - database: `twiggy_genie`
  - restaurants: `120`
  - dishes: `3000`
- Live deployment HTTP checks on 2026-12-27:
  - Frontend → `200`
  - Backend `GET /health` → `200`
  - MCP endpoint without a Bearer token → `401`
- Public Vercel proxy check on 2026-12-27:
  - `POST /api/eval/token` on the submitted Vercel URL → `200`
  - Authenticated `POST /mcp` on the submitted Vercel URL → `405`
  - The public evaluator route is live, but the current deployment still
    serves the frontend `/mcp` page for POST requests. The repository now
    contains middleware to proxy POST `/mcp` to Render.
- Direct public backend check on 2026-12-27:
  - `POST /api/eval/token` with the official body → `200`
  - The direct Render deployment already accepts the public contract without
    a custom secret header.

## 2.1 Public Live Smoke

Command:
```powershell
$env:TWIGGY_PUBLIC_URL = "https://twiggy-genie-backend-i7z5.onrender.com"
backend\.venv\Scripts\python.exe evaluation\live_smoke.py
```

Result: **PASS** against the direct Render backend:
- Fresh evaluation token without a custom header
- Exact eight MCP tools
- Explicit standard confirmation
- High-value extra confirmation
- Duplicate placement with the same idempotency key
- Tracking and cancellation

Submitted Vercel URL smoke:
- `POST /api/eval/token` → `200`
- Authenticated `POST /mcp` initialize → `405`
- Result: **FAIL** for the current public Vercel deployment. The repository
  contains middleware to proxy POST `/mcp`, but the submitted Vercel URL still
  serves the old frontend behavior. A Vercel deployment/credential action is
  required outside this repository change.
- `alembic upgrade head` and the previously documented FastAPI/PostgreSQL
  smoke test were not re-run in this audit; their earlier evidence remains
  separate from the current results above.

## 3. Separate PostgreSQL Concurrency Test

An isolated database named `twiggy_genie_concurrency_20261227` was created
without changing the development or production database.

Commands:
```powershell
TEST_DATABASE_URL=<isolated-postgres-url> backend\.venv\Scripts\python.exe -m pytest tests/test_commerce_and_guardrails.py::test_high_value_order_and_concurrent_retries_and_expiry -q
TEST_DATABASE_URL=<isolated-postgres-url> backend\.venv\Scripts\python.exe -m pytest tests/test_commerce_and_guardrails.py::test_order_confirmation_placement_idempotency_and_lifecycle -q
```

Results:
- Concurrent placement test: **1 passed**
- Idempotency/replay/conflict test: **1 passed**
- Four concurrent attempts for the same request created exactly one order.
- Database verification showed one row for `idem-hv-0001` and one row for
  `idem-valid-order-001`.

## 4. Empty PostgreSQL Alembic Migration

An isolated empty database named `twiggy_genie_migration_20261227` was created.
`alembic upgrade head` completed successfully and created the complete schema.

Verified:
- Alembic head: `0001_complete_schema`
- Tables: `alembic_version`, `cart_items`, `carts`, `chat_messages`,
  `chat_sessions`, `dishes`, `order_items`, `order_previews`, `orders`,
  `restaurants`, `user_preferences`, and `users`

## 5. Browser End-to-End Test

A local frontend/backend pair was run against an isolated PostgreSQL database
containing the official 120 restaurants and 3,000 dishes.

Verified browser flow:
- Registration and authenticated session
- Logout and login
- Bengaluru city filter plus vegetarian filter (`18` matching restaurants)
- Restaurant `R001` menu
- Add `D0001` to cart
- Cart subtotal ₹343, delivery ₹30, total ₹373
- Generate order preview
- Explicit confirmation
- Place order
- Order `#1` status `PLACED`
- Live tracking panel with elapsed time and simulated ETA

No real payment or delivery occurred.

## 6. MCP Configuration and Next.js Warning

- `.mcp.json` parsed successfully.
- Authorization is exactly `Bearer ${TWIGGY_MCP_TOKEN}`.
- No actual authentication token was present.
- `frontend/next.config.mjs` now sets `outputFileTracingRoot` to the frontend
  directory.
- `npm run build` completed without the previous workspace-root warning.

## 6.1 Complete Git History Secret Scan

A targeted scan covered every commit reachable from all refs and every Git
object present in the repository:

- Commits scanned: `17`
- File snapshots scanned: `728`
- All Git blobs scanned: `185`
- Unreachable blobs also scanned: `34`
- Actual secret candidates: `0`
- Committed `.env` files found in reachable history: `0`
- Only `backend/.env.example` and `frontend/.env.example` appeared as
  environment files, and their values are placeholders.
- No actual bearer token, private key, database credential, JWT secret,
  provider API key, or evaluation API key was found.

The scan reported paths and classifications only; secret values were never
printed.

## 7. Frontend Production Build

Command:
```powershell
cd frontend; npm run build
```
Result: **Succeeded (`0` errors)** — Next.js 15.5.31 compiled and type-checked all 12 routes (`/`, `/_not-found`, `/assistant`, `/auth`, `/cart`, `/checkout`, `/mcp`, `/orders`, `/preferences`, `/restaurants`, `/restaurants/[id]`).

## 8. Frontend Type Check

Command:
```powershell
cd frontend; npx tsc --noEmit
```

Result: **Succeeded (`0` errors)**.

## 9. Evaluation Script

Command:
```powershell
backend\.venv\Scripts\python.exe evaluation\run_eval.py
```

Result: **46/46 passed (100.0%)**:
- Official intents: `40/40`
- Independent adversarial checks: `6/6`
- Average latency: `340.2 ms`
- Maximum latency: `750.5 ms`
- Execution mode: deterministic offline LangGraph; live LLM token usage is N/A

## 10. Known Test Gaps / Limitations
- PostgreSQL concurrency was verified on a separate test database with four
  concurrent placement attempts. A larger multi-process stress harness was not
  run.
- Browser E2E was executed against a local frontend/backend pair using an
  isolated PostgreSQL database.
- Live provider integration (Gemini/Groq/OpenAI) was not end-to-end tested
  because no provider key was configured.
- Claude integration was not end-to-end tested and is not claimed as passed.
- Delivery ETA is fixed at prep time + 15 simulated minutes; no user address
  or geocoding is used.
