import hashlib
import json
import secrets
from typing import Any


def generate_confirmation_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_cart_fingerprint(
    cart_response: dict[str, Any],
    *,
    constraints_fingerprint: str | None = None,
) -> str:
    """Deterministic SHA-256 fingerprint binding cart items, quantities, prices & totals."""
    items = sorted(
        (
            {
                "dish_id": item["dish_id"],
                "restaurant_id": item["restaurant_id"],
                "quantity": item["quantity"],
                "unit_price": item["unit_price"],
                "item_total": item["item_total"],
            }
            for item in cart_response["items"]
        ),
        key=lambda item: item["dish_id"],
    )

    snapshot: dict[str, Any] = {
        "cart_id": cart_response["cart_id"],
        "items": items,
        "subtotal": cart_response["subtotal"],
        "delivery_fee": cart_response["delivery_fee"],
        "total": cart_response["total"],
    }
    if constraints_fingerprint:
        snapshot["constraints_fingerprint"] = constraints_fingerprint

    serialized = json.dumps(snapshot, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def generate_request_hash(
    confirmation_token_hash: str,
    notes: str | None = None,
    constraints_fingerprint: str | None = None,
) -> str:
    """Fingerprint of an order placement request for strict idempotency comparison."""
    payload = {
        "token_hash": confirmation_token_hash,
        "notes": (notes or "").strip(),
        "constraints_fingerprint": constraints_fingerprint or "",
    }
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()
