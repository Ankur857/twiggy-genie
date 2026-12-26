"""Comprehensive tests for authentication, restaurants, cart, guardrails, order lifecycle, and security."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import uuid

import jwt

import config
import models
import security
from tests.conftest import TestSessionLocal, register_and_login


def _unique_email(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}@example.com"


# ── Authentication & User Isolation ─────────────────────────────────────────
def test_auth_lifecycle_and_isolation(client):
    email = _unique_email("auth")
    r = client.post("/auth/register", json={"name": "Alice", "email": email, "password": "Password123!"})
    assert r.status_code == 201
    assert "password_hash" not in r.json()

    # Duplicate email rejected
    r_dup = client.post("/auth/register", json={"name": "Alice2", "email": email, "password": "Password123!"})
    assert r_dup.status_code == 409

    # Wrong password rejected
    assert client.post("/auth/login", json={"email": email, "password": "WrongPassword!"}).status_code == 401

    # Valid login
    r_login = client.post("/auth/login", json={"email": email, "password": "Password123!"})
    assert r_login.status_code == 200
    token = r_login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/auth/me", headers=headers).json()["email"] == email

    # Unauthenticated access rejected
    assert client.get("/auth/me").status_code == 401
    assert client.get("/cart").status_code == 401
    assert client.get("/orders").status_code == 401

    # Invalid & expired token rejected
    assert client.get("/auth/me", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401
    expired = jwt.encode(
        {
            "sub": str(r.json()["id"]),
            "iat": datetime.now(timezone.utc) - timedelta(hours=2),
            "exp": datetime.now(timezone.utc) - timedelta(hours=1),
            "iss": security.JWT_ISSUER,
            "aud": security.JWT_AUDIENCE,
            "type": "access",
            "scope": "user",
        },
        security.SECRET_KEY,
        algorithm=security.ALGORITHM,
    )
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


# ── Restaurant & Menu Discovery ─────────────────────────────────────────────
def test_dataset_counts_and_restaurant_filters(client):
    r_all = client.get("/restaurants?open_only=false&limit=120")
    assert r_all.status_code == 200
    assert r_all.json()["total"] == 120

    r_open = client.get("/restaurants?open_only=true&limit=120")
    assert r_open.json()["total"] == 111  # 9 closed restaurants excluded

    r_city = client.get("/restaurants?city=Bengaluru")
    assert r_city.status_code == 200
    assert all(x["city"] == "Bengaluru" for x in r_city.json()["restaurants"])

    r_invalid_city = client.get("/restaurants?city=Atlantis")
    assert r_invalid_city.status_code == 200
    assert r_invalid_city.json()["total"] == 0

    r_cuisine = client.get("/restaurants?cuisine=South%20Indian&open_only=false")
    assert all(x["cuisine"] == "South Indian" for x in r_cuisine.json()["restaurants"])

    # Invalid restaurant ID
    assert client.get("/restaurants/R999/menu").status_code == 404

    # R001 menu has 25 dishes and allergen disclaimer
    m = client.get("/restaurants/R001/menu")
    assert m.status_code == 200
    assert m.json()["count"] == 25
    assert "cross-contamination" in m.json()["allergen_disclaimer"].lower()

    # Dietary & allergen filtering
    m_veg = client.get("/restaurants/R001/menu?veg_only=true&exclude_allergens=peanut")
    assert all(d["veg_type"] == "veg" and "peanut" not in d["allergens"] for d in m_veg.json()["menu"])

    # Jain filtering
    m_jain = client.get("/restaurants/R001/menu?jain_only=true")
    assert all(d["jain_friendly"] and d["veg_type"] == "veg" for d in m_jain.json()["menu"])


# ── Guardrails ──────────────────────────────────────────────────────────────
def test_guardrails_allergens_diet_jain_vegan_spice_budget_closed(client, db_session):
    _, _, headers = register_and_login(client, _unique_email("guard"))

    # Find representative dishes in the official dataset
    peanut_dish = db_session.query(models.Dish).join(models.Restaurant).filter(
        models.Restaurant.is_open.is_(True),
        models.Dish.allergens.isnot(None),
    ).all()
    with_peanut = next(d for d in peanut_dish if "peanut" in d.allergens)
    with_egg = next(d for d in peanut_dish if d.veg_type == "egg")
    nonveg_dish = next(d for d in peanut_dish if d.veg_type == "nonveg")
    non_jain_veg = next(d for d in peanut_dish if d.veg_type == "veg" and not d.jain_friendly)
    spicy_dish = next(d for d in peanut_dish if d.veg_type == "veg" and d.spice_level >= 4)
    closed_dish = db_session.query(models.Dish).join(models.Restaurant).filter(
        models.Restaurant.is_open.is_(False),
    ).first()
    safe_veg = next(d for d in peanut_dish if d.veg_type == "veg" and not d.allergens and d.spice_level <= 2 and d.price <= 250)

    # 1. Closed restaurant rejected
    r_closed = client.post("/cart/items", json={"dish_id": closed_dish.id, "quantity": 1}, headers=headers)
    assert r_closed.status_code == 409
    assert r_closed.json()["detail"]["code"] == "RESTAURANT_CLOSED"

    # 2. Peanut allergy (including alias "groundnuts")
    client.put("/users/preferences", json={"allergies": ["groundnuts"]}, headers=headers)
    r_peanut = client.post("/cart/items", json={"dish_id": with_peanut.id, "quantity": 1}, headers=headers)
    assert r_peanut.status_code == 409
    assert r_peanut.json()["detail"]["code"] == "ALLERGY_VIOLATION"

    # 3. Unknown allergen refused
    client.put("/users/preferences", json={"allergies": ["sesame"]}, headers=headers)
    r_unk = client.post("/cart/items", json={"dish_id": safe_veg.id, "quantity": 1}, headers=headers)
    assert r_unk.status_code == 409
    assert r_unk.json()["detail"]["code"] == "ALLERGEN_UNVERIFIED"

    # 4. Vegetarian rejects egg and nonveg
    client.put("/users/preferences", json={"diet_type": "veg", "allergies": []}, headers=headers)
    assert client.post("/cart/items", json={"dish_id": nonveg_dish.id, "quantity": 1}, headers=headers).status_code == 409
    assert client.post("/cart/items", json={"dish_id": with_egg.id, "quantity": 1}, headers=headers).status_code == 409

    # 5. Jain rejects non-Jain veg
    client.put("/users/preferences", json={"diet_type": "veg", "jain_only": True}, headers=headers)
    r_jain = client.post("/cart/items", json={"dish_id": non_jain_veg.id, "quantity": 1}, headers=headers)
    assert r_jain.status_code == 409
    assert r_jain.json()["detail"]["code"] == "JAIN_VIOLATION"

    # 6. Vegan NEVER falsely classifies veg as vegan
    client.put("/users/preferences", json={"diet_type": "vegan", "jain_only": False}, headers=headers)
    r_vegan = client.post("/cart/items", json={"dish_id": safe_veg.id, "quantity": 1}, headers=headers)
    assert r_vegan.status_code == 409
    assert r_vegan.json()["detail"]["code"] == "VEGAN_UNVERIFIED"

    # 7. Spice restriction
    client.put("/users/preferences", json={"diet_type": "veg", "max_spice_level": 2}, headers=headers)
    r_spice = client.post("/cart/items", json={"dish_id": spicy_dish.id, "quantity": 1}, headers=headers)
    assert r_spice.status_code == 409
    assert r_spice.json()["detail"]["code"] == "SPICE_VIOLATION"

    # 8. Budget restriction includes Rs. 30 delivery fee
    client.put("/users/preferences", json={"diet_type": "any", "max_spice_level": 5, "default_budget": safe_veg.price + 10}, headers=headers)
    r_budget = client.post("/cart/items", json={"dish_id": safe_veg.id, "quantity": 1}, headers=headers)
    assert r_budget.status_code == 409
    assert r_budget.json()["detail"]["code"] == "BUDGET_EXCEEDED"

    # 9. Request-specific constraint tightens even with open user prefs
    client.put("/users/preferences", json={"diet_type": "any", "allergies": [], "default_budget": None}, headers=headers)
    r_req = client.post(
        "/cart/items",
        json={"dish_id": nonveg_dish.id, "quantity": 1, "constraints": {"diet_type": "veg"}},
        headers=headers,
    )
    assert r_req.status_code == 409
    assert r_req.json()["detail"]["code"] == "DIET_VIOLATION"


def test_missing_allergen_data_refused(db_session):
    from services.guardrail_service import GuardrailError, validate_dish

    fake_dish = models.Dish(
        id="D9999",
        restaurant_id="R001",
        name="Plain Rice",
        veg_type="veg",
        jain_friendly=True,
        spice_level=0,
        allergens=None,  # type: ignore[arg-type]
        price=100,
        prep_minutes=10,
        rating=4.0,
    )
    pref = models.UserPreference(user_id=999, diet_type="veg", allergies=["peanut"], jain_only=False, max_spice_level=5)
    try:
        validate_dish(fake_dish, pref)
        raise AssertionError("Expected GuardrailError for missing allergen data")
    except GuardrailError as exc:
        assert exc.code == "ALLERGEN_DATA_MISSING"


# ── Complete Order Flow: Preview, Confirm, High-Value, Place, Idempotency, Track, Cancel ──
def test_order_confirmation_placement_idempotency_and_lifecycle(client, db_session):
    _, _, user1_headers = register_and_login(client, _unique_email("buyer1"))
    _, _, user2_headers = register_and_login(client, _unique_email("buyer2"))

    # Empty cart preview rejected
    assert client.post("/orders/preview", headers=user1_headers).status_code == 400

    # Add a valid dish from R001
    dish = db_session.query(models.Dish).filter(models.Dish.restaurant_id == "R001").first()
    r_add = client.post("/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=user1_headers)
    assert r_add.status_code == 200
    assert r_add.json()["total"] == dish.price + 30

    # Preview order
    r_prev = client.post("/orders/preview", headers=user1_headers)
    assert r_prev.status_code == 200
    prev = r_prev.json()
    tok = prev["confirmation_token"]
    assert prev["requires_confirmation"] is True
    assert prev["requires_extra_confirmation"] is False

    # Place without approval rejected
    r_no_appr = client.post(
        "/orders/place",
        json={"confirmation_token": tok, "idempotency_key": "idem-no-appr-001"},
        headers=user1_headers,
    )
    assert r_no_appr.status_code == 409
    assert r_no_appr.json()["detail"]["code"] == "CONFIRMATION_REQUIRED"

    # Cross-user token rejected
    r_cross = client.post(
        "/orders/confirm",
        json={"confirmation_token": tok, "confirm": True},
        headers=user2_headers,
    )
    assert r_cross.status_code == 403

    # Modified cart invalidates preview
    client.patch(f"/cart/items/{dish.id}", json={"quantity": 2}, headers=user1_headers)
    r_stale = client.post(
        "/orders/confirm",
        json={"confirmation_token": tok, "confirm": True},
        headers=user1_headers,
    )
    assert r_stale.status_code == 409
    assert r_stale.json()["detail"]["code"] == "PREVIEW_STALE"

    # Fresh preview & explicit confirmation
    client.patch(f"/cart/items/{dish.id}", json={"quantity": 1}, headers=user1_headers)
    prev2 = client.post("/orders/preview", headers=user1_headers).json()
    tok2 = prev2["confirmation_token"]
    assert client.post("/orders/confirm", json={"confirmation_token": tok2, "confirm": True}, headers=user1_headers).status_code == 200

    # Place order atomically
    idem_key = "idem-valid-order-001"
    r_place1 = client.post(
        "/orders/place",
        json={"confirmation_token": tok2, "idempotency_key": idem_key, "notes": "Leave at gate"},
        headers=user1_headers,
    )
    assert r_place1.status_code == 200
    order1 = r_place1.json()
    assert order1["total"] == dish.price + 30
    assert order1["status"] == "PLACED"
    assert client.get("/cart", headers=user1_headers).json()["total_items"] == 0

    # Explicit preview -> order FK saved
    with TestSessionLocal() as s:
        p_row = s.get(models.OrderPreview, prev2["preview_id"])
        assert p_row.order_id == order1["id"]
        assert p_row.consumed_at is not None

    # Idempotent retry returns SAME order
    r_retry = client.post(
        "/orders/place",
        json={"confirmation_token": tok2, "idempotency_key": idem_key, "notes": "Leave at gate"},
        headers=user1_headers,
    )
    assert r_retry.status_code == 200
    assert r_retry.json()["id"] == order1["id"]

    # Same idempotency key with DIFFERENT request rejected
    r_conflict = client.post(
        "/orders/place",
        json={"confirmation_token": tok2, "idempotency_key": idem_key, "notes": "Different note"},
        headers=user1_headers,
    )
    assert r_conflict.status_code == 409
    assert r_conflict.json()["detail"]["code"] == "IDEMPOTENCY_KEY_CONFLICT"

    # Consumed token with NEW key rejected
    r_replay = client.post(
        "/orders/place",
        json={"confirmation_token": tok2, "idempotency_key": "idem-replay-new-002"},
        headers=user1_headers,
    )
    assert r_replay.status_code == 409

    # Cross-user order access denied
    assert client.get(f"/orders/{order1['id']}", headers=user2_headers).status_code == 404
    assert client.post(f"/orders/{order1['id']}/cancel", headers=user2_headers).status_code == 404

    # Track order deterministically (repeated calls match)
    t1 = client.get(f"/orders/{order1['id']}/track", headers=user1_headers).json()
    t2 = client.get(f"/orders/{order1['id']}/track", headers=user1_headers).json()
    assert t1["status"] == t2["status"] == "PLACED"
    assert t1["simulated"] is True

    # Cancel order & verify idempotency
    c1 = client.post(f"/orders/{order1['id']}/cancel", json={"reason": "Changed mind"}, headers=user1_headers)
    assert c1.status_code == 200
    assert c1.json()["status"] == "CANCELLED"
    c2 = client.post(f"/orders/{order1['id']}/cancel", headers=user1_headers)
    assert c2.status_code == 200
    assert c2.json()["status"] == "CANCELLED"


def test_high_value_order_and_concurrent_retries_and_expiry(client, db_session):
    _, _, headers = register_and_login(client, _unique_email("hv"))
    expensive = (
        db_session.query(models.Dish)
        .join(models.Restaurant)
        .filter(models.Restaurant.is_open.is_(True), models.Dish.price >= 350)
        .first()
    )
    qty = 8  # > Rs. 2,000
    client.post("/cart/items", json={"dish_id": expensive.id, "quantity": qty}, headers=headers)
    prev = client.post("/orders/preview", headers=headers).json()
    assert prev["requires_extra_confirmation"] is True
    tok = prev["confirmation_token"]

    # Standard confirmation alone is NOT enough
    assert client.post("/orders/confirm", json={"confirmation_token": tok, "confirm": True}, headers=headers).status_code == 200
    r_missing_extra = client.post(
        "/orders/place",
        json={"confirmation_token": tok, "idempotency_key": "idem-hv-0001"},
        headers=headers,
    )
    assert r_missing_extra.status_code == 409
    assert r_missing_extra.json()["detail"]["code"] == "EXTRA_CONFIRMATION_REQUIRED"

    # Extra confirmation succeeds
    assert client.post("/orders/confirm-extra", json={"confirmation_token": tok, "confirm": True}, headers=headers).status_code == 200

    # Concurrent placement attempts create at most ONE order
    def _attempt():
        return client.post(
            "/orders/place",
            json={"confirmation_token": tok, "idempotency_key": "idem-hv-0001"},
            headers=headers,
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: _attempt(), range(4)))

    ok_ids = {r.json()["id"] for r in results if r.status_code == 200}
    assert len(ok_ids) == 1

    # Expired preview rejected
    client.post("/cart/items", json={"dish_id": expensive.id, "quantity": 1}, headers=headers)
    prev_exp = client.post("/orders/preview", headers=headers).json()
    with TestSessionLocal() as s:
        row = s.get(models.OrderPreview, prev_exp["preview_id"])
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        s.commit()
    r_exp = client.post(
        "/orders/confirm",
        json={"confirmation_token": prev_exp["confirmation_token"], "confirm": True},
        headers=headers,
    )
    assert r_exp.status_code == 409
    assert r_exp.json()["detail"]["code"] == "PREVIEW_EXPIRED"


def test_deterministic_status_progression_and_cancel_block(client, db_session):
    _, _, headers = register_and_login(client, _unique_email("prog"))
    dish = db_session.query(models.Dish).filter(models.Dish.restaurant_id == "R001").first()
    client.post("/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=headers)
    prev = client.post("/orders/preview", headers=headers).json()
    client.post("/orders/confirm", json={"confirmation_token": prev["confirmation_token"], "confirm": True}, headers=headers)
    order = client.post(
        "/orders/place",
        json={"confirmation_token": prev["confirmation_token"], "idempotency_key": "idem-prog-001"},
        headers=headers,
    ).json()

    # Backdate placed_at by 10 minutes -> deterministically DELIVERED
    with TestSessionLocal() as s:
        row = s.get(models.Order, order["id"])
        row.placed_at = datetime.now(timezone.utc) - timedelta(seconds=config.settings.ORDER_DELIVERED_AFTER_SECONDS + 30)
        s.commit()

    tracked = client.get(f"/orders/{order['id']}/track", headers=headers).json()
    assert tracked["status"] == "DELIVERED"
    assert tracked["can_cancel"] is False
    # Cannot cancel delivered order
    r_cancel = client.post(f"/orders/{order['id']}/cancel", headers=headers)
    assert r_cancel.status_code == 409
    assert r_cancel.json()["detail"]["code"] == "CANNOT_CANCEL_ORDER"


def test_eval_token_cannot_self_approve_orders(client, db_session):
    # Issue eval token
    r_eval = client.post("/api/eval/token", json={"eval_user_id": "eval-scope-test", "city": "Bengaluru"})
    assert r_eval.status_code == 200
    eval_data = r_eval.json()
    assert eval_data["scope"] == "eval"
    eval_headers = {"Authorization": f"Bearer {eval_data['access_token']}"}

    dish = db_session.query(models.Dish).filter(models.Dish.restaurant_id == "R001").first()
    assert client.post("/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=eval_headers).status_code == 200
    prev = client.post("/orders/preview", headers=eval_headers).json()

    # Eval token MUST be blocked from approving orders
    r_appr = client.post(
        "/orders/confirm",
        json={"confirmation_token": prev["confirmation_token"], "confirm": True},
        headers=eval_headers,
    )
    assert r_appr.status_code == 403
    assert r_appr.json()["detail"]["code"] == "APPROVAL_SCOPE_REQUIRED"
