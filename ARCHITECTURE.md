# Twiggy Genie — System Architecture

## Overall Architecture

```mermaid
flowchart LR
    U["User Browser (Next.js 15)"] -->|"HTTPS + JWT (scope=user)"| API["FastAPI Backend"]
    EXT["External MCP Client (GitHub Copilot / Inspector)"] -->|"Streamable HTTP /mcp + Bearer JWT (scope=mcp/eval)"| MCP["MCP Server (Official Python MCP SDK)"]
    EVAL["Competition Evaluator"] -->|"POST /api/eval/token"| API

    API --> R["REST Routers (auth, users, cart, orders, eval, chat)"]
    API --> AG["LangGraph AI Agent"]
    MCP --> SVC["Shared Business Service Layer"]
    R --> SVC
    AG --> SVC

    SVC --> G["Deterministic Guardrail Engine"]
    SVC --> DB[("PostgreSQL (SQLAlchemy + Alembic)")]
    AG -.->|"Optional tool calling"| LLM["Configurable LLM (Gemini / Groq / OpenAI)"]
```

## Key Architectural Principles

1. **Single Source of Truth**: REST routers, MCP tools, and the LangGraph agent call the same service functions (`restaurant_service`, `cart_service`, `order_service`, `guardrail_service`). This avoids duplicated commerce rules.
2. **Scoped Privilege Separation**:
   - `scope="user"` from `/auth/login` has trusted interactive approval access.
   - `scope="mcp"` and `scope="eval"` can browse, manage carts, preview, place already-approved orders, track, and cancel, but cannot self-approve.
3. **Consistent Row-Level Locking**: user rows serialize preference updates, cart mutations, previews, confirmations, placements, and cancellations.
4. **Trust Boundaries**: catalog descriptions are untrusted data, sanitized before MCP/agent use, and never allowed to modify permissions or preferences.

## Data Model

The PostgreSQL schema is managed through Alembic and contains:

| Model | Purpose | Key relationships |
|---|---|---|
| `User` | Authentication identity and active status | Owns preferences, carts, previews, orders, and chat sessions |
| `UserPreference` | Diet, allergens, Jain, spice, and budget preferences | One-to-one with `User` |
| `Restaurant` | Official restaurant catalog and open status | Has many `Dish` rows |
| `Dish` | Official menu item, diet/allergen/spice/prep metadata | Belongs to `Restaurant` |
| `Cart` | One active cart per user | Has many `CartItem` rows |
| `CartItem` | Dish quantity snapshot reference | Belongs to `Cart` and references a `Dish` |
| `OrderPreview` | Expiring cart/constraint fingerprint and approval state | Belongs to `User`; optionally links to the resulting `Order` |
| `Order` | Immutable placed-order price snapshot | Belongs to `User` and `Restaurant`; has many `OrderItem` rows |
| `OrderItem` | Dish name, quantity, unit price, and item total snapshot | Belongs to `Order` |
| `ChatSession` / `ChatMessage` | Multi-turn agent state and conversation history | Belongs to `User` |

The `OrderPreview` stores a SHA-256 token hash, cart and constraint fingerprints,
expiry, and approval timestamps. Placement consumes the preview and explicitly
links it to the created `Order` in the same database transaction.

## Order Confirmation & Placement Sequence

```mermaid
sequenceDiagram
    participant Client as Web / MCP Client
    participant API as FastAPI / MCP
    participant User as Trusted User Session
    participant DB as PostgreSQL

    Client->>API: preview_order (cart + constraints)
    API->>DB: Lock user, revalidate cart/DB prices/guardrails
    API->>DB: Store OrderPreview (SHA-256 token_hash, fingerprint, expires_at)
    API-->>Client: confirmation_token, total, requires_extra, approval_url

    Note over Client,User: MCP/eval tokens CANNOT approve orders

    User->>API: POST /orders/confirm (scope=user, token, confirm=true)
    API->>DB: Lock user + preview, verify owner/expiry/fingerprint/guardrails
    API->>DB: Set preview.approved_at

    opt total > Rs. 2,000
        User->>API: POST /orders/confirm-extra (scope=user, token, confirm=true)
        API->>DB: Set preview.extra_approved_at
    end

    Client->>API: place_order (token, idempotency_key)
    API->>DB: BEGIN TX: lock user, check idempotency, lock preview, revalidate availability & guardrails
    API->>DB: INSERT Order + OrderItems (price snapshots)
    API->>DB: UPDATE OrderPreview SET consumed_at, order_id = order.id
    API->>DB: DELETE cart_items
    API->>DB: COMMIT
    API-->>Client: Order (PLACED)
```

## MCP Request Flow

```mermaid
flowchart TD
    REQ["HTTP POST /mcp"] --> AUTH["MCPBearerAuthMiddleware"]
    AUTH -->|"Missing/Invalid JWT"| R401["401 Unauthorized"]
    AUTH -->|"Valid JWT"| CTX["Set ContextVar(mcp_user_id, mcp_token_scope)"]
    CTX --> SDK["MCPServer Streamable HTTP (stateless_http=true, json_response=true)"]
    SDK --> TOOL["One of 8 Registered Tools (no user_id arg)"]
    TOOL --> SVC["Shared Service Layer + Guardrails"]
    SVC --> DB[("PostgreSQL")]
    SVC --> JSON["Structured JSON Tool Result / Error"]
```

## Guardrail Enforcement Flow

```mermaid
flowchart TD
    IN["Dish / Cart / Preview / Place Request"] --> MERGE["Merge UserPreference + RequestConstraints (stricter wins)"]
    MERGE --> AVAIL{"Restaurant open?"}
    AVAIL -->|No| ERR1["409 RESTAURANT_CLOSED"]
    AVAIL -->|Yes| VEGAN{"diet == vegan?"}
    VEGAN -->|Yes| ERR2["409 VEGAN_UNVERIFIED"]
    VEGAN -->|No| DIET{"veg / egg / jain check"}
    DIET -->|Fail| ERR3["409 DIET/EGG/JAIN_VIOLATION + alternatives"]
    DIET -->|Pass| ALG{"Known & safe allergens?"}
    ALG -->|Unknown| ERR4["409 ALLERGEN_UNVERIFIED"]
    ALG -->|Missing data| ERR5["409 ALLERGEN_DATA_MISSING"]
    ALG -->|Conflict| ERR6["409 ALLERGY_VIOLATION + alternatives"]
    ALG -->|Pass| SPICE{"spice_level & prep_minutes OK?"}
    SPICE -->|Fail| ERR7["409 SPICE_VIOLATION / PREP_TIME_EXCEEDED"]
    SPICE -->|Pass| BUD{"subtotal + Rs. 30 delivery <= budget?"}
    BUD -->|Fail| ERR8["409 BUDGET_EXCEEDED + affordable alternatives"]
    BUD -->|Pass| OK["Allow Mutation"]
```

## Architectural Trade-offs

- **Shared service layer vs. independent adapters**: REST, MCP, and LangGraph use
  the same business functions, which keeps guardrails consistent but couples
  adapters to the backend's Python model and database session.
- **PostgreSQL row locks vs. optimistic retries**: row locks serialize mutations
  per user and simplify checkout correctness, but they reduce parallelism for
  the same user's actions.
- **Deterministic guardrails vs. LLM flexibility**: safety decisions are
  database-backed Python code, while the optional LLM only assists
  interpretation. This is safer and repeatable, but less conversationally
  flexible than a fully LLM-driven agent.
- **Stateless MCP HTTP vs. persistent MCP sessions**: `stateless_http=true`
  simplifies cloud proxy behavior and concurrency, while the authenticated
  user identity is carried by the Bearer token on every request.
- **Simulation vs. real external services**: payment, courier dispatch, and
  real travel-time routing are deliberately simulated. The platform records
  deterministic order lifecycle timestamps but does not charge, refund, or
  dispatch a courier.
- **Fixed travel estimate vs. geocoded routing**: the current ETA is
  `prep_minutes + 15` simulated minutes. The original dataset describes
  restaurant-to-user travel, but the application does not collect or geocode a
  user address, so a real route calculation is not implemented.
