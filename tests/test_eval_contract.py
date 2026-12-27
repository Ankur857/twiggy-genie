from __future__ import annotations

from datetime import datetime, timezone

from config import settings
from services.rate_limit import rate_limiter
from tests.conftest import register_and_login


OFFICIAL_PROFILE = {
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 500,
}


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
