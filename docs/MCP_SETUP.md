# Twiggy Genie — MCP Server Setup Guide

Twiggy Genie exposes a genuine **Streamable HTTP MCP server** built with the official Python MCP SDK (`mcp 2.4.1`) at `/mcp`.

## Exposed Tools (8)

| Tool | Parameters | Purpose |
|---|---|---|
| `search_restaurants` | `city`, `cuisine`, `name`, `min_rating`, `max_price_band`, `open_only`, `veg_only`, `jain_only`, `max_budget`, `exclude_allergens`, `limit` | Discover real DB restaurants (descriptions sanitized) |
| `get_menu` | `restaurant_id`, `veg_only`, `veg_type`, `jain_only`, `exclude_allergens`, `max_price`, `max_spice`, `max_prep_minutes`, `name`, `apply_user_preferences` | Retrieve filtered restaurant menu |
| `add_to_cart` | `dish_id`, `quantity`, optional constraint overrides | Add dish with full deterministic guardrails |
| `view_cart` | *(none)* | Return authenticated user's cart & warnings |
| `preview_order` | optional constraint overrides | Create expiring preview & `approval_url` (never places order) |
| `place_order` | `confirmation_token`, `idempotency_key`, `notes` | Place **already user-approved** order atomically |
| `track_order` | `order_id` | Return simulated tracking status & timeline |
| `cancel_order` | `order_id`, `reason` | Cancel eligible `PLACED` order |

No tool accepts `user_id` from the LLM, and **no self-approval (`confirm_order`) tool is exposed**.

## Authentication & Trusted Approval Flow

1. User logs in to the Twiggy Genie web app (`http://localhost:3000/auth`).
2. User visits `/mcp` and clicks **Generate MCP Token** (calls `POST /auth/mcp-token`, returns a JWT with `scope: "mcp"`).
3. External AI client connects to `http://127.0.0.1:8000/mcp` (or deployed HTTPS `/mcp`) with header:
   ```
   Authorization: Bearer <MCP_TOKEN>
   ```
4. When the AI calls `preview_order`, it receives a `confirmation_token` and `approval_url` (`http://localhost:3000/checkout?token=...`).
5. The **human user** opens `approval_url` in their authenticated browser session (`scope: "user"`) and explicitly clicks **Confirm Order** (and **Confirm High-Value** if > ₹2,000).
6. Only then can the AI client call `place_order` with that approved `confirmation_token` and an `idempotency_key`.

## Connecting Claude / Compatible MCP Clients

Example configuration for Streamable HTTP MCP clients supporting custom headers:

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://127.0.0.1:8000/mcp",
      "headers": {
        "Authorization": "Bearer <YOUR_SCOPED_MCP_TOKEN>"
      }
    }
  }
}
```

> **Compatibility Note**: Universal ChatGPT connector compatibility is not claimed unless your ChatGPT workspace supports custom remote Streamable HTTP MCP servers with static Bearer header authentication. Claude clients and MCP Inspector supporting Streamable HTTP + custom headers work directly.

## Verifying with curl

```bash
# Unauthenticated -> 401
curl -i -X POST http://127.0.0.1:8000/mcp -H "Content-Type: application/json" -d '{}'

# Initialize with Bearer token
curl -X POST http://127.0.0.1:8000/mcp \
  -H "Authorization: Bearer $TOKEN" \
  -H "Accept: application/json, text/event-stream" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"cli","version":"1.0"}}}'

# Discover tools
curl -X POST http://127.0.0.1:8000/mcp \
  -H "Authorization: Bearer $TOKEN" \
  -H "Accept: application/json, text/event-stream" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}'
```
