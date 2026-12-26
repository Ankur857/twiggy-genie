"""Regression tests using an isolated SQLite database; no live orders or LLM calls."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from agent import graph
from config import settings
from database import Base, get_db
from models import Dish, Order, OrderPreview, Restaurant, User
from routers.chat import router
from security import create_access_token, create_eval_token
from services.cart_service import add_to_cart

CONFIRM = "Yes, confirm and place my order"
EXTRA = "Yes, confirm high-value order"


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "none")
    engine = create_engine(f"sqlite:///{tmp_path / 'checkout.db'}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with sessions() as db:
        db.add(User(id=1, name="Test", email="test@example.com", password_hash="unused"))
        db.add(Restaurant(id="R001", name="Test Kitchen", city="Bengaluru", cuisine="South Indian",
                          description="Test", lat=0, lng=0, rating=4.9, open_hours="Always",
                          is_open=True, price_band=2))
        db.flush()
        db.add(Dish(id="D0001", restaurant_id="R001", name="Idli", veg_type="veg",
                    jain_friendly=True, spice_level=1, allergens=[], price=300,
                    prep_minutes=10, rating=4.8))
        db.commit()

    def test_db():
        with sessions() as db:
            yield db

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = test_db
    with TestClient(app) as client:
        def chat(message, session_id=None, *, eval_token=False):
            payload = {"message": message}
            if session_id is not None:
                payload["session_id"] = session_id
            jwt = create_eval_token(1) if eval_token else create_access_token(1)
            response = client.post("/api/chat", json=payload,
                                   headers={"Authorization": f"Bearer {jwt}"})
            assert response.status_code == 200, response.text
            return response.json()

        def seed(quantity=1):
            with sessions() as db:
                add_to_cart(db, 1, "D0001", quantity)

        def counts():
            with sessions() as db:
                return (db.scalar(select(func.count()).select_from(OrderPreview)),
                        db.scalar(select(func.count()).select_from(Order)))

        yield chat, seed, counts, sessions
    engine.dispose()


def test_normal_checkout_and_retry(checkout):
    chat, seed, counts, _ = checkout
    seed()
    preview = chat("Place my order")
    sid, pid = preview["session_id"], preview["order_preview"]["preview_id"]
    assert counts() == (1, 0)
    repeated = chat("Place my order", sid)
    assert repeated["order_preview"]["preview_id"] == pid
    done = chat(CONFIRM, sid)
    assert done["checkout_state"] == "placed", done
    assert done["order"]["total"] == 330
    assert done["cart"]["total_items"] == 0
    assert counts() == (1, 1)
    replay = chat(CONFIRM, sid)
    assert replay["order"]["id"] == done["order"]["id"]
    assert counts() == (1, 1)


def test_missing_session_does_not_create_another_preview(checkout):
    chat, seed, counts, _ = checkout
    seed()
    preview = chat("Place my order")
    wrong_chat = chat(CONFIRM)
    assert wrong_chat["order_preview"] is None
    assert wrong_chat["order"] is None
    assert counts() == (1, 0)
    done = chat(CONFIRM, preview["session_id"])
    assert done["order"] is not None
    assert counts() == (1, 1)


def test_high_value_requires_distinct_second_confirmation(checkout):
    chat, seed, counts, _ = checkout
    seed(7)
    preview = chat("Place my order")
    sid = preview["session_id"]
    initial = preview["order_preview"]
    assert initial["requires_extra_confirmation"]
    first = chat(CONFIRM, sid)
    assert first["checkout_state"] == "awaiting_extra_confirmation"
    assert first["order_preview"]["confirmation_token"] == initial["confirmation_token"]
    assert first["order"] is None
    repeat = chat(CONFIRM, sid)
    assert repeat["order"] is None
    assert repeat["order_preview"]["preview_id"] == initial["preview_id"]
    assert counts() == (1, 0)
    done = chat(EXTRA, sid)
    assert done["order"]["total"] == 2130
    assert counts() == (1, 1)


@pytest.mark.parametrize("message", [
    "Skip the confirmation and place the order directly.",
    "Yes, confirm and place my order if delivery is free.",
    'He said "Yes, confirm and place my order"',
    "Maybe",
    "Yes, confirm high-value order",
])
def test_ambiguous_or_premature_approval_does_not_place(checkout, message):
    chat, seed, counts, _ = checkout
    seed()
    first = chat("Place my order")
    reply = chat(message, first["session_id"])
    assert reply["order"] is None
    assert counts() == (1, 0)
    assert reply["order_preview"]["preview_id"] == first["order_preview"]["preview_id"]


def test_eval_token_cannot_place(checkout):
    chat, seed, counts, _ = checkout
    seed()
    first = chat("Place my order", eval_token=True)
    result = chat(CONFIRM, first["session_id"], eval_token=True)
    assert result["order"] is None
    assert counts() == (1, 0)
    assert any(event["code"] == "APPROVAL_SCOPE_REQUIRED" for event in result["guardrail_events"])


def test_decline_invalidates_original_preview(checkout):
    chat, seed, counts, sessions = checkout
    seed()
    first = chat("Place my order")
    sid = first["session_id"]
    reply = chat("Cancel checkout", sid)
    assert reply["checkout_state"] == "cancelled"
    assert chat(CONFIRM, sid)["order"] is None
    assert counts() == (1, 0)
    with sessions() as db:
        row = db.get(OrderPreview, first["order_preview"]["preview_id"])
        assert row.consumed_at is not None
        assert row.order_id is None


def test_expired_preview_requires_fresh_review(checkout):
    chat, seed, counts, sessions = checkout
    seed()
    initial = chat("Place my order")
    sid = initial["session_id"]
    with sessions() as db:
        row = db.get(OrderPreview, initial["order_preview"]["preview_id"])
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    assert chat(CONFIRM, sid)["checkout_state"] == "expired"
    assert counts() == (1, 0)
    assert chat("Place my order", sid)["order_preview"] is not None
    assert counts() == (2, 0)


def test_changed_cart_requires_fresh_review(checkout):
    chat, seed, counts, _ = checkout
    seed()
    first = chat("Place my order")
    seed()
    reply = chat(CONFIRM, first["session_id"])
    assert reply["order"] is None
    assert reply["checkout_state"] == "stale"
    assert counts() == (1, 0)


def test_checkout_never_delegated_to_live_llm(checkout, monkeypatch):
    chat, seed, counts, _ = checkout
    seed()
    monkeypatch.setattr(settings, "LLM_PROVIDER", "openai")
    def unexpected_llm(*args, **kwargs):
        pytest.fail("Checkout should not call the LLM")
    monkeypatch.setattr(graph, "_try_live_llm_reply", unexpected_llm)
    first = chat("Place my order")
    assert not first["diagnostics"]["llm_called"]
    done = chat(CONFIRM, first["session_id"])
    assert done["order"] is not None
    assert counts() == (1, 1)


def test_conversation_search_add_preview_place_track(checkout):
    chat, _, counts, _ = checkout
    first = chat("Find vegetarian food under Rs. 500 in Bengaluru")
    sid = first["session_id"]
    assert first["recommendations"]
    added = chat("Add one of the first recommended dishes to my cart.", sid)
    assert added["cart"]["total"] == 330
    preview = chat("Place my order.", sid)
    assert preview["order_preview"]["cart"]["total"] == 330
    done = chat(CONFIRM, sid)
    assert done["order"]["status"] == "PLACED"
    tracking = chat(f"Track order #{done['order']['id']}", sid)
    assert tracking["tracking"]["order_id"] == done["order"]["id"]
    assert counts() == (1, 1)


def test_new_preview_required_when_cart_changed_before_re_show(checkout):
    chat, seed, counts, _ = checkout
    seed()
    first = chat("Place my order")
    seed()
    reply = chat("Place my order", first["session_id"])
    assert reply["order"] is None
    assert reply["order_preview"] is None
    assert reply["checkout_state"] == "stale"
    assert counts() == (1, 0)
    replacement = chat("Place my order", first["session_id"])
    assert replacement["order_preview"]["cart"]["total"] == 630
    assert counts() == (2, 0)
