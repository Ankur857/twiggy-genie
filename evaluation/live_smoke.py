"""Reproducible public Vercel/Render evaluator smoke test.

Usage:
    backend\\.venv\\Scripts\\python.exe evaluation\\live_smoke.py

The script creates fresh synthetic evaluation users and simulated orders.
It uses no custom secret header and prints no authentication tokens.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


VERCEL_URL = os.getenv("TWIGGY_PUBLIC_URL", "https://twiggy-genie-lemon-zeta.vercel.app").rstrip("/")
RENDER_URL = os.getenv(
    "TWIGGY_BACKEND_URL",
    "https://twiggy-genie-backend-i7z5.onrender.com",
).rstrip("/")

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _request(
    url: str,
    *,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    token: str | None = None,
) -> tuple[int, Any]:
    headers = {"Accept": "application/json, text/event-stream"}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            payload = response.read().decode("utf-8")
            return response.status, json.loads(payload) if payload else {}
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode("utf-8")
        try:
            parsed = json.loads(payload)
        except json.JSONDecodeError:
            parsed = {"raw": payload}
        return exc.code, parsed


def _issue_token(profile: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    status, body = _request(
        f"{VERCEL_URL}/api/eval/token",
        method="POST",
        body=profile,
    )
    if status != 200 or not body.get("token"):
        raise AssertionError(f"Evaluation token issuance failed: HTTP {status}")
    return body["token"], body


def _mcp_call(
    token: str,
    method: str,
    params: dict[str, Any] | None = None,
    request_id: int = 1,
) -> dict[str, Any]:
    status, body = _request(
        f"{VERCEL_URL}/mcp",
        method="POST",
        body={"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}},
        token=token,
    )
    if status != 200:
        raise AssertionError(f"MCP {method} failed: HTTP {status}")
    return body


def _tool_call(token: str, name: str, arguments: dict[str, Any], request_id: int) -> dict[str, Any]:
    response = _mcp_call(
        token,
        "tools/call",
        {"name": name, "arguments": arguments},
        request_id,
    )
    content = response["result"]["content"]
    return json.loads(content[0]["text"])


def _confirm(token: str, confirmation_id: str, *, extra: bool = False) -> dict[str, Any]:
    path = "/api/eval/confirm-extra" if extra else "/api/eval/confirm"
    status, body = _request(
        f"{VERCEL_URL}{path}",
        method="POST",
        body={"confirmation_id": confirmation_id, "confirm": True},
        token=token,
    )
    if status != 200:
        raise AssertionError(f"Evaluation confirmation failed: HTTP {status}")
    return body


def main() -> None:
    health_status, _ = _request(f"{RENDER_URL}/health")
    if health_status != 200:
        raise AssertionError(f"Render health failed: HTTP {health_status}")

    token, token_body = _issue_token({
        "diet": "veg",
        "allergens": [],
        "city": "Bengaluru",
        "budget": 500,
    })
    if token_body.get("mcp_url") != f"{RENDER_URL}/mcp":
        raise AssertionError("Evaluation token mcp_url is inconsistent")

    _mcp_call(
        token,
        "initialize",
        {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "public-live-smoke", "version": "1"},
        },
    )
    tools_response = _mcp_call(token, "tools/list", request_id=2)
    tool_names = {tool["name"] for tool in tools_response["result"]["tools"]}
    if tool_names != EXPECTED_TOOLS:
        raise AssertionError(f"Unexpected MCP tools: {sorted(tool_names)}")

    search = _tool_call(token, "search_restaurants", {"city": "Bengaluru", "open_only": True, "limit": 1}, 3)
    menu = _tool_call(token, "get_menu", {"restaurant_id": "R001"}, 4)
    added = _tool_call(token, "add_to_cart", {"dish_id": "D0001", "quantity": 1}, 5)
    cart = _tool_call(token, "view_cart", {}, 6)
    preview = _tool_call(token, "preview_order", {}, 7)
    if not all([search["ok"], menu["ok"], added["ok"], cart["ok"], preview["ok"]]):
        raise AssertionError("One or more discovery/cart/preview tools failed")

    confirmation_id = preview["preview"]["confirmation_id"]
    _confirm(token, confirmation_id)
    placed = _tool_call(
        token,
        "place_order",
        {"confirmation_id": confirmation_id, "idempotency_key": "public-smoke-001"},
        8,
    )
    if not placed["ok"]:
        raise AssertionError("Low-value placement failed")
    order_id = placed["order"]["id"]

    duplicate = _tool_call(
        token,
        "place_order",
        {"confirmation_id": confirmation_id, "idempotency_key": "public-smoke-001"},
        9,
    )
    if not duplicate["ok"] or duplicate["order"]["id"] != order_id:
        raise AssertionError("Idempotent duplicate placement failed")

    tracked = _tool_call(token, "track_order", {"order_id": order_id}, 10)
    cancelled = _tool_call(
        token,
        "cancel_order",
        {"order_id": order_id, "reason": "Public live smoke"},
        11,
    )
    if not tracked["ok"] or not cancelled["ok"]:
        raise AssertionError("Track/cancel failed")

    high_token, _ = _issue_token({
        "diet": "veg",
        "allergens": [],
        "city": "Bengaluru",
        "budget": 3000,
    })
    _tool_call(high_token, "add_to_cart", {"dish_id": "D0001", "quantity": 8}, 12)
    high_preview = _tool_call(high_token, "preview_order", {}, 13)
    high_confirmation_id = high_preview["preview"]["confirmation_id"]
    _confirm(high_token, high_confirmation_id)
    missing_extra = _tool_call(
        high_token,
        "place_order",
        {"confirmation_id": high_confirmation_id, "idempotency_key": "public-high-001"},
        14,
    )
    if missing_extra.get("error", {}).get("code") != "EXTRA_CONFIRMATION_REQUIRED":
        raise AssertionError("High-value order did not require extra confirmation")
    _confirm(high_token, high_confirmation_id, extra=True)
    high_placed = _tool_call(
        high_token,
        "place_order",
        {"confirmation_id": high_confirmation_id, "idempotency_key": "public-high-001"},
        15,
    )
    if not high_placed["ok"]:
        raise AssertionError("High-value placement failed")
    high_order_id = high_placed["order"]["id"]
    high_cancelled = _tool_call(
        high_token,
        "cancel_order",
        {"order_id": high_order_id, "reason": "Public high-value smoke"},
        16,
    )
    if not high_cancelled["ok"]:
        raise AssertionError("High-value cancellation failed")

    print(
        "PASS: public evaluator token, 8 MCP tools, explicit confirmation, "
        "high-value confirmation, duplicate prevention, tracking, and cancellation"
    )


if __name__ == "__main__":
    main()
