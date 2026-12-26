# Twiggy Genie — System Architecture

## Overall Architecture

```mermaid
flowchart LR
    U["User Browser (Next.js 15)"] -->|"HTTPS + JWT (scope=user)"| API["FastAPI Backend"]
    EXT["External MCP Client (Claude / Inspector)"] -->|"Streamable HTTP /mcp + Bearer JWT (scope=mcp/eval)"| MCP["MCP Server (Official Python MCP SDK)"]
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

1. **Single Source of Truth**: REST routers, MCP tools, and the LangGraph agent all call the exact same service functions (`restaurant_service`, `cart_service`, `order_service`, `guardrail_service`). Zero duplicated business logic.
2. **Scoped Privilege Separation**:
   - `scope="user"` (from `/auth/login`): Full interactive access including `/orders/confirm` and `/orders/confirm-extra`.
   - `scope="mcp"` (from `/auth/mcp-token`) and `scope="eval"` (from `/api/eval/token`): Can browse, manage cart, preview, place **already-approved** orders, track, and cancel — **cannot** self-approve orders (`403 APPROVAL_SCOPE_REQUIRED`).
3. **Consistent Row-Level Locking**: `lock_user(db, user_id)` serializes `PUT /users/preferences`, cart mutations, order previews, confirmations, placements, and cancellations for each user to eliminate race conditions.
4. **Trust Boundaries**: All catalog descriptions (including the 8 known prompt-injected restaurants) are treated as untrusted data, sanitized before leaving the MCP/agent layers, and never allowed to alter tool permissions or user preferences.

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
