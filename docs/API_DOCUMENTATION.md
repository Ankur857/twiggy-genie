# Twiggy Genie — API Documentation

Base URL (local): `http://127.0.0.1:8000`  
Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

## Health & Metadata

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/` | Public | Service banner and endpoint pointers |
| `GET` | `/health` | Public | Liveness probe |
| `GET` | `/ready` | Public | Readiness probe (verifies PostgreSQL `SELECT 1`) |
| `GET` | `/api/meta` | Public | Cities, cuisines, allergens, fees, MCP URL, tool list, active LLM provider |

## Authentication

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/auth/register` | Public | Register user (Argon2 hash) |
| `POST` | `/auth/login` | Public | Returns JWT (`scope: "user"`) |
| `POST` | `/auth/mcp-token` | `scope: "user"` | Mint scoped non-approval JWT (`scope: "mcp"`) |
| `GET` | `/auth/me` | Bearer JWT | Current authenticated user profile |

## Evaluation Authentication

### `POST /api/eval/token`
Issues a fresh isolated evaluation Bearer token (`scope: "eval"`,
`@eval.twiggy.local` user). The official evaluator contract requires no custom
secret header and creates a new synthetic account for every request.
- Disabled only if `EVAL_AUTH_ENABLED=false`.
- Official diets: `veg`, `jain`, `eggetarian`, `nonveg`.
- Unsupported diets are rejected with HTTP `422`; they never fall back to an
  unrestricted diet.

**Example Request**
```json
{
  "city": "Bengaluru",
  "diet": "veg",
  "allergens": ["peanut"],
  "budget": 500
}
```

### `POST /api/eval/confirm`

Explicitly confirms a preview owned by the evaluation token's synthetic user.
The evaluation token must be sent as a Bearer token. This endpoint is
separate from the normal trusted-user `/orders/confirm` endpoint.

```json
{
  "confirmation_id": "<preview confirmation ID>",
  "confirm": true
}
```

### `POST /api/eval/confirm-extra`

Completes the required second confirmation for a preview whose total exceeds
₹2,000. The standard `/api/eval/confirm` step must already have succeeded.

**Example Response**
```json
{
  "token": "<JWT>",
  "access_token": "<JWT>",
  "token_type": "bearer",
  "scope": "eval",
  "user_id": 42,
  "email": "eval-<random>@eval.twiggy.local",
  "expires_at": "2026-12-26T18:00:00Z",
  "mcp_url": "http://127.0.0.1:8000/mcp",
  "note": "Scoped evaluation token for isolated test user. Compatible with /mcp and REST ordering APIs. Cannot invoke user-only approval endpoints (/orders/confirm, /orders/confirm-extra)."
}
```

## Restaurants & Menus

| Method | Path | Auth | Query Filters |
|---|---|---|---|
| `GET` | `/restaurants` | Public | `city`, `cuisine`, `q`, `min_rating`, `max_price_band`, `open_only`, `veg_only`, `jain_only`, `max_budget`, `exclude_allergens`, `limit`, `offset` |
| `GET` | `/restaurants/{restaurant_id}` | Public | Single restaurant details |
| `GET` | `/restaurants/{restaurant_id}/menu` | Public | `veg_type`, `veg_only`, `jain_only`, `exclude_allergens`, `max_price`, `max_spice`, `max_prep_minutes`, `q` |

## User Preferences

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/users/preferences` | Bearer JWT | Get stored safety & dining preferences |
| `PUT` | `/users/preferences` | Bearer JWT | Update preferences under `lock_user` row lock |

## Cart

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/cart` | Bearer JWT | View cart with totals & live guardrail warnings |
| `POST` | `/cart/items` | Bearer JWT | Add dish (`dish_id`, `quantity`, optional `constraints`) |
| `PATCH` | `/cart/items/{dish_id}` | Bearer JWT | Update quantity |
| `DELETE` | `/cart/items/{dish_id}` | Bearer JWT | Remove dish |
| `DELETE` | `/cart` | Bearer JWT | Clear cart |

## Orders (Phase 6.3 & 6.4)

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/orders/preview` | Bearer JWT | Create expiring preview (`confirmation_id`, compatible `confirmation_token`, fingerprint, `requires_extra_confirmation`) |
| `POST` | `/orders/confirm` | **`scope: "user"` only** | Explicit standard approval (403 for MCP/eval tokens) |
| `POST` | `/orders/confirm-extra` | **`scope: "user"` only** | Extra approval for orders > ₹2,000 |
| `POST` | `/orders/place` | Bearer JWT | Atomic order placement (`confirmation_id` or compatible `confirmation_token`, `idempotency_key`, optional `notes`) |
| `GET` | `/orders` | Bearer JWT | Order history (newest first) |
| `GET` | `/orders/{order_id}` | Bearer JWT | Single order details (owner only) |
| `GET` | `/orders/{order_id}/track` | Bearer JWT | Deterministic simulated tracking timeline |
| `POST` | `/orders/{order_id}/cancel` | Bearer JWT | Idempotent cancel while status is `PLACED` |

## AI Chat API

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/chat` | Bearer JWT | Multi-turn LangGraph conversation turn |
| `POST` | `/api/chat/stream` | Bearer JWT | SSE streaming (`tool`, `token`, `done` events) |
| `GET` | `/api/chat/sessions` | Bearer JWT | List user's chat sessions |
| `GET` | `/api/chat/sessions/{session_id}` | Bearer JWT | Get session messages (owner only) |
| `DELETE` | `/api/chat/sessions/{session_id}` | Bearer JWT | Delete session (owner only) |

## Remote MCP Endpoint

- `POST /mcp` (and `/mcp/`) — Official Python MCP SDK Streamable HTTP transport, Bearer JWT required on every request.
