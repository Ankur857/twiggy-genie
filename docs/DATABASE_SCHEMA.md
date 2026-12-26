# Twiggy Genie — Database Schema

PostgreSQL database managed with **SQLAlchemy 2.x** ORM and **Alembic** migrations (`0001_complete_schema`). Existing user and catalog data are preserved across migrations.

## Entity-Relationship Diagram

```mermaid
erDiagram
    RESTAURANTS ||--o{ DISHES : serves
    RESTAURANTS ||--o{ ORDERS : fulfills
    USERS ||--|| USER_PREFERENCES : has
    USERS ||--o| CARTS : owns
    USERS ||--o{ ORDERS : places
    USERS ||--o{ ORDER_PREVIEWS : creates
    USERS ||--o{ CHAT_SESSIONS : owns
    CARTS ||--o{ CART_ITEMS : contains
    DISHES ||--o{ CART_ITEMS : referenced_by
    ORDERS ||--o{ ORDER_ITEMS : contains
    DISHES ||--o{ ORDER_ITEMS : snapshot_of
    ORDERS ||--o| ORDER_PREVIEWS : consumed_by
    CHAT_SESSIONS ||--o{ CHAT_MESSAGES : contains

    RESTAURANTS {
        varchar id PK "R001-R120"
        varchar name
        varchar city
        varchar cuisine
        text description
        float lat
        float lng
        float rating
        varchar open_hours
        bool is_open
        int price_band
    }

    DISHES {
        varchar id PK "D0001-D3000"
        varchar restaurant_id FK
        varchar name
        varchar veg_type "veg|egg|nonveg"
        bool jain_friendly
        int spice_level "0-5"
        json allergens
        int price
        int prep_minutes
        float rating
    }

    USERS {
        int id PK
        varchar name
        varchar email UK
        varchar password_hash "Argon2"
        bool is_active
        bool is_eval
        timestamptz created_at
    }

    USER_PREFERENCES {
        int user_id PK,FK
        varchar diet_type
        json allergies
        bool jain_only
        int max_spice_level
        varchar preferred_city
        int default_budget
        varchar preferred_cuisine
    }

    ORDERS {
        int id PK
        int user_id FK
        varchar restaurant_id FK
        varchar restaurant_name "Snapshot"
        enum status "PLACED|PREPARING|OUT_FOR_DELIVERY|DELIVERED|CANCELLED"
        int subtotal
        int delivery_fee
        int total
        varchar idempotency_key "UK with user_id"
        varchar request_hash
        json constraints_json
        int estimated_prep_minutes
        text notes
        timestamptz placed_at
        timestamptz preparing_at
        timestamptz out_for_delivery_at
        timestamptz delivered_at
        timestamptz cancelled_at
    }

    ORDER_PREVIEWS {
        int id PK
        int user_id FK
        int order_id FK,UK "Explicit association"
        varchar restaurant_id FK
        varchar token_hash UK "SHA-256"
        varchar cart_fingerprint "SHA-256"
        varchar preferences_fingerprint "SHA-256"
        json constraints_json
        int subtotal
        int delivery_fee
        int total
        bool requires_extra_confirmation
        timestamptz approved_at
        timestamptz extra_approved_at
        timestamptz consumed_at
        timestamptz expires_at
    }

    CHAT_SESSIONS {
        varchar id PK "UUID"
        int user_id FK
        varchar title
        json state_json
        timestamptz created_at
        timestamptz updated_at
    }

    CHAT_MESSAGES {
        int id PK
        varchar session_id FK
        varchar role
        text content
        json tool_calls_json
        json structured_data_json
        timestamptz created_at
    }
```

## Key Integrity Constraints
- `uq_cart_dish`: unique `(cart_id, dish_id)`
- `ck_cart_quantity` & `ck_order_item_quantity`: `1 <= quantity <= 20`
- `uq_user_order_idempotency`: unique `(user_id, idempotency_key)`
- `ck_order_amounts`: `subtotal >= 0 AND delivery_fee >= 0`
- `ck_order_total`: `total = subtotal + delivery_fee`
- `ck_order_item_total`: `item_total = unit_price * quantity`
- `uq_order_previews_order_id`: explicit 1:1 link between consumed `OrderPreview` and created `Order`
