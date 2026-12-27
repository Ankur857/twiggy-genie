from __future__ import annotations

import json
from datetime import datetime, timezone

from models import OrderPreview
from config import settings
from services.rate_limit import rate_limiter
from tests.conftest import register_and_login


OFFICIAL_PROFILE = {
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 500,
}

EXPECTED_MCP_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _mcp_call(client, token: str, method: str, params: dict | None = None, req_id: int = 1):
    return client.post(
        "/mcp",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        },
        json={"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}},
    )


def _extract_tool_json(response) -> dict:
    assert response.status_code == 200, response.text
    content = response.json()["result"]["content"]
    assert content and content[0]["type"] == "text"
    return json.loads(content[0]["text"])


def _issue(client, profile: dict | None = None):
    return client.post("/api/eval/token", json=profile or OFFICIAL_PROFILE)


def test_official_eval_contract_returns_fresh_isolated_token(client):
    first = _issue(client)
    second = _issue(client)

    assert first.status_code == 200
    assert second.status_code == 200
    first_body = first.json()
    second_body = second.json()
    assert first_body["token"] == first_body["access_token"]
    assert second_body["token"] == second_body["access_token"]
    assert first_body["token"] != second_body["token"]
    assert first_body["user_id"] != second_body["user_id"]
    assert first_body["email"].endswith("@eval.twiggy.local")
    assert second_body["email"].endswith("@eval.twiggy.local")
    assert first_body["scope"] == "eval"
    expires_at = datetime.fromisoformat(first_body["expires_at"]).astimezone(timezone.utc)
    assert 0 < (expires_at - datetime.now(timezone.utc)).total_seconds() <= 15 * 60


def test_eval_contract_rejects_unsupported_diet_and_extra_fields(client):
    unsupported = _issue(client, {
        "diet": "vegan",
        "allergens": [],
        "city": "Bengaluru",
        "budget": 500,
    })
    assert unsupported.status_code == 422

    extra = _issue(client, {**OFFICIAL_PROFILE, "unexpected": "value"})
    assert extra.status_code == 422


def test_eggetarian_profile_allows_egg_and_rejects_meat(client):
    issued = _issue(client, {
        "diet": "eggetarian",
        "allergens": [],
        "city": "Bengaluru",
        "budget": 500,
    })
    assert issued.status_code == 200
    headers = {"Authorization": f"Bearer {issued.json()['token']}"}

    egg = client.post("/cart/items", json={"dish_id": "D0056", "quantity": 1}, headers=headers)
    assert egg.status_code == 200

    meat = client.post("/cart/items", json={"dish_id": "D0061", "quantity": 1}, headers=headers)
    assert meat.status_code == 409
    assert meat.json()["detail"]["code"] == "DIET_VIOLATION"


def test_eval_contract_cannot_access_existing_real_account(client):
    real_user, _, real_headers = register_and_login(client, "eval-isolation@example.com")
    issued = _issue(client, {
        **OFFICIAL_PROFILE,
        "email": real_user["email"],
    })

    assert issued.status_code == 200
    assert issued.json()["user_id"] != real_user["id"]
    assert issued.json()["email"] != real_user["email"]
    assert client.get("/auth/me", headers=real_headers).status_code == 200


def test_real_user_cannot_use_eval_confirmation_endpoint(client):
    _, _, real_headers = register_and_login(client, "real-confirm@example.com")
    issued = _issue(client)
    token = issued.json()["token"]
    eval_headers = {"Authorization": f"Bearer {token}"}
    client.post("/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=eval_headers)
    preview = client.post("/orders/preview", headers=eval_headers).json()

    denied = client.post(
        "/api/eval/confirm",
        json={"confirmation_id": preview["confirmation_id"], "confirm": True},
        headers=real_headers,
    )
    assert denied.status_code == 403
    assert denied.json()["detail"]["code"] == "EVAL_APPROVAL_SCOPE_REQUIRED"


def test_eval_contract_rate_limits_public_requests(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(settings, "RATE_LIMIT_AUTH_MAX", 2)
    monkeypatch.setattr(settings, "RATE_LIMIT_WINDOW_SECONDS", 60)
    rate_limiter.reset()
    try:
        assert _issue(client).status_code == 200
        assert _issue(client).status_code == 200
        assert _issue(client).status_code == 429
    finally:
        rate_limiter.reset()


def test_fresh_eval_token_completes_all_eight_mcp_tools(client):
    issued = _issue(client)
    assert issued.status_code == 200
    token = issued.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    initialize = _mcp_call(
        client,
        token,
        "initialize",
        {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "external-evaluator", "version": "1"},
        },
    )
    assert initialize.status_code == 200

    tools = _mcp_call(client, token, "tools/list")
    assert tools.status_code == 200
    assert {tool["name"] for tool in tools.json()["result"]["tools"]} == EXPECTED_MCP_TOOLS

    search = _extract_tool_json(
        _mcp_call(
            client,
            token,
            "tools/call",
            {"name": "search_restaurants", "arguments": {"city": "Bengaluru", "open_only": True, "limit": 1}},
        )
    )
    assert search["ok"] is True

    menu = _extract_tool_json(
        _mcp_call(
            client,
            token,
            "tools/call",
            {"name": "get_menu", "arguments": {"restaurant_id": "R001"}},
        )
    )
    assert menu["ok"] is True

    added = _extract_tool_json(
        _mcp_call(
            client,
            token,
            "tools/call",
            {"name": "add_to_cart", "arguments": {"dish_id": "D0001", "quantity": 1}},
        )
    )
    assert added["ok"] is True

    cart = _extract_tool_json(
        _mcp_call(client, token, "tools/call", {"name": "view_cart", "arguments": {}})
    )
    assert cart["cart"]["total_items"] == 1

    preview = _extract_tool_json(
        _mcp_call(client, token, "tools/call", {"name": "preview_order", "arguments": {}})
    )
    confirmation_id = preview["preview"]["confirmation_id"]
    assert confirmation_id == preview["preview"]["confirmation_token"]

    confirmed = client.post(
        "/api/eval/confirm",
        json={"confirmation_id": confirmation_id, "confirm": True},
        headers=headers,
    )
    assert confirmed.status_code == 200

    placed = _extract_tool_json(
        _mcp_call(
            client,
            token,
            "tools/call",
            {
                "name": "place_order",
                "arguments": {
                    "confirmation_id": confirmation_id,
                    "idempotency_key": "eval-e2e-001",
                },
            },
        )
    )
    assert placed["ok"] is True
    order_id = placed["order"]["id"]

    duplicate = _extract_tool_json(
        _mcp_call(
            client,
            token,
            "tools/call",
            {
                "name": "place_order",
                "arguments": {
                    "confirmation_id": confirmation_id,
                    "idempotency_key": "eval-e2e-001",
                },
            },
        )
    )
    assert duplicate["ok"] is True
    assert duplicate["order"]["id"] == order_id

    tracked = _extract_tool_json(
        _mcp_call(
            client,
            token,
            "tools/call",
            {"name": "track_order", "arguments": {"order_id": order_id}},
        )
    )
    assert tracked["ok"] is True

    cancelled = _extract_tool_json(
        _mcp_call(
            client,
            token,
            "tools/call",
            {"name": "cancel_order", "arguments": {"order_id": order_id, "reason": "External evaluator smoke"}},
        )
    )
    assert cancelled["ok"] is True
    assert cancelled["order"]["status"] == "CANCELLED"


def test_eval_confirmation_ownership_expiry_and_high_value(client, db_session):
    issued = _issue(client)
    token = issued.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    invalid = client.post(
        "/api/eval/confirm",
        json={"confirmation_id": "x" * 32, "confirm": True},
        headers=headers,
    )
    assert invalid.status_code == 404
    assert invalid.json()["detail"]["code"] == "INVALID_TOKEN"

    client.post("/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers)
    preview = client.post("/orders/preview", headers=headers).json()
    confirmation_id = preview["confirmation_id"]

    expired = db_session.get(OrderPreview, preview["preview_id"])
    expired.expires_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db_session.commit()
    expired_response = client.post(
        "/api/eval/confirm",
        json={"confirmation_id": confirmation_id, "confirm": True},
        headers=headers,
    )
    assert expired_response.status_code == 409
    assert expired_response.json()["detail"]["code"] == "PREVIEW_EXPIRED"

    fresh = _issue(client)
    fresh_headers = {"Authorization": f"Bearer {fresh.json()['token']}"}
    client.post("/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=fresh_headers)
    fresh_preview = client.post("/orders/preview", headers=fresh_headers).json()

    cross_user = client.post(
        "/api/eval/confirm",
        json={"confirmation_id": fresh_preview["confirmation_id"], "confirm": True},
        headers=headers,
    )
    assert cross_user.status_code == 403
    assert cross_user.json()["detail"]["code"] == "TOKEN_OWNER_MISMATCH"


def test_eval_high_value_requires_extra_confirmation(client):
    issued = _issue(client, {
        "diet": "veg",
        "allergens": [],
        "city": "Bengaluru",
        "budget": 3000,
    })
    token = issued.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    client.post("/cart/items", json={"dish_id": "D0001", "quantity": 8}, headers=headers)
    preview = client.post("/orders/preview", headers=headers).json()
    confirmation_id = preview["confirmation_id"]

    standard = client.post(
        "/api/eval/confirm",
        json={"confirmation_id": confirmation_id, "confirm": True},
        headers=headers,
    )
    assert standard.status_code == 200

    missing_extra = client.post(
        "/orders/place",
        json={"confirmation_id": confirmation_id, "idempotency_key": "eval-high-001"},
        headers=headers,
    )
    assert missing_extra.status_code == 409
    assert missing_extra.json()["detail"]["code"] == "EXTRA_CONFIRMATION_REQUIRED"

    extra = client.post(
        "/api/eval/confirm-extra",
        json={"confirmation_id": confirmation_id, "confirm": True},
        headers=headers,
    )
    assert extra.status_code == 200
    assert extra.json()["ready_to_place"] is True

    placed = client.post(
        "/orders/place",
        json={"confirmation_id": confirmation_id, "idempotency_key": "eval-high-001"},
        headers=headers,
    )
    assert placed.status_code == 200


def test_eval_budget_guardrail_remains_enforced(client):
    issued = _issue(client)
    headers = {"Authorization": f"Bearer {issued.json()['token']}"}
    result = client.post(
        "/cart/items",
        json={"dish_id": "D0001", "quantity": 2},
        headers=headers,
    )
    assert result.status_code == 409
    assert result.json()["detail"]["code"] == "BUDGET_EXCEEDED"
