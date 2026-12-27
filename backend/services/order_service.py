from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from config import settings
from models import (
    Cart,
    Order,
    OrderItem,
    OrderPreview,
    OrderStatus,
    Restaurant,
)
from services.cart_service import get_cart, lock_user, validate_cart
from services.confirmation_service import (
    generate_cart_fingerprint,
    generate_confirmation_token,
    generate_request_hash,
    hash_token,
)
from services.guardrail_service import (
    constraints_from_dict,
    merge_constraint_dicts,
)


PREVIEW_EXPIRY_MINUTES = settings.PREVIEW_EXPIRY_MINUTES
HIGH_VALUE_THRESHOLD = settings.HIGH_VALUE_THRESHOLD

# Deterministic lifecycle progression thresholds (seconds elapsed since placement)
PREPARING_AFTER_SEC = settings.ORDER_PREPARING_AFTER_SECONDS
OUT_FOR_DELIVERY_AFTER_SEC = settings.ORDER_OUT_FOR_DELIVERY_AFTER_SECONDS
DELIVERED_AFTER_SEC = settings.ORDER_DELIVERED_AFTER_SECONDS

# Allowed forward transitions in the deterministic state machine
ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PLACED: {OrderStatus.PREPARING, OrderStatus.CANCELLED},
    OrderStatus.PREPARING: {OrderStatus.OUT_FOR_DELIVERY},
    OrderStatus.OUT_FOR_DELIVERY: {OrderStatus.DELIVERED},
    OrderStatus.DELIVERED: set(),
    OrderStatus.CANCELLED: set(),
}


class OrderError(Exception):
    def __init__(self, message: str, status_code: int = 400, code: str = "ORDER_ERROR"):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _advance_order_status(order: Order, now: datetime | None = None) -> bool:
    """Deterministically advance order status based on elapsed time since placement.

    Never changes CANCELLED or DELIVERED orders, and never regresses status.
    Returns True if order state was updated.
    """
    if order.status in {OrderStatus.CANCELLED, OrderStatus.DELIVERED}:
        return False

    current_time = now or _utcnow()
    anchor = _as_utc(order.placed_at or order.created_at) or current_time
    elapsed = max(0.0, (current_time - anchor).total_seconds())
    changed = False

    if elapsed >= PREPARING_AFTER_SEC and order.status == OrderStatus.PLACED:
        if OrderStatus.PREPARING in ALLOWED_TRANSITIONS[order.status]:
            order.status = OrderStatus.PREPARING
            order.preparing_at = anchor + timedelta(seconds=PREPARING_AFTER_SEC)
            order.updated_at = current_time
            changed = True

    if elapsed >= OUT_FOR_DELIVERY_AFTER_SEC and order.status == OrderStatus.PREPARING:
        if OrderStatus.OUT_FOR_DELIVERY in ALLOWED_TRANSITIONS[order.status]:
            order.status = OrderStatus.OUT_FOR_DELIVERY
            order.out_for_delivery_at = anchor + timedelta(seconds=OUT_FOR_DELIVERY_AFTER_SEC)
            order.updated_at = current_time
            changed = True

    if elapsed >= DELIVERED_AFTER_SEC and order.status == OrderStatus.OUT_FOR_DELIVERY:
        if OrderStatus.DELIVERED in ALLOWED_TRANSITIONS[order.status]:
            order.status = OrderStatus.DELIVERED
            order.delivered_at = anchor + timedelta(seconds=DELIVERED_AFTER_SEC)
            order.updated_at = current_time
            changed = True

    return changed


def _serialize_order(order: Order) -> dict[str, Any]:
    return {
        "id": order.id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": order.restaurant_name,
        "status": order.status,
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "total": order.total,
        "estimated_prep_minutes": order.estimated_prep_minutes,
        "notes": order.notes,
        "created_at": order.created_at,
        "updated_at": order.updated_at,
        "placed_at": order.placed_at or order.created_at,
        "preparing_at": order.preparing_at,
        "out_for_delivery_at": order.out_for_delivery_at,
        "delivered_at": order.delivered_at,
        "cancelled_at": order.cancelled_at,
        "items": [
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "item_total": item.item_total,
            }
            for item in order.items
        ],
        "simulated": True,
    }


def _get_locked_preview(
    db: Session,
    user_id: int,
    confirmation_token: str,
) -> OrderPreview:
    token_hash = hash_token(confirmation_token)
    preview = db.scalar(
        select(OrderPreview)
        .where(OrderPreview.token_hash == token_hash)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if preview is None:
        raise OrderError("Invalid confirmation token", 404, code="INVALID_TOKEN")
    if preview.user_id != user_id:
        raise OrderError("Confirmation token does not belong to this user", 403, code="TOKEN_OWNER_MISMATCH")
    return preview


def preview_order(
    db: Session,
    user_id: int,
    *,
    request_constraints: dict[str, Any] | Any | None = None,
) -> dict[str, Any]:
    try:
        lock_user(db, user_id)
        cart = get_cart(db, user_id)
        if cart is None or not cart.items:
            raise OrderError("Cart is empty", 400, code="EMPTY_CART")

        req_dict = constraints_from_dict(request_constraints)
        cart_response, effective = validate_cart(
            db,
            user_id,
            cart,
            request_constraints=req_dict,
        )

        token = generate_confirmation_token()
        constraints_fp = effective.fingerprint()
        fingerprint = generate_cart_fingerprint(
            cart_response,
            constraints_fingerprint=constraints_fp,
        )

        now = _utcnow()
        expires_at = now + timedelta(minutes=PREVIEW_EXPIRY_MINUTES)
        requires_extra = cart_response["total"] > HIGH_VALUE_THRESHOLD

        preview = OrderPreview(
            user_id=user_id,
            restaurant_id=cart_response.get("restaurant_id"),
            token_hash=hash_token(token),
            cart_fingerprint=fingerprint,
            preferences_fingerprint=constraints_fp,
            constraints_json=req_dict or {},
            subtotal=cart_response["subtotal"],
            delivery_fee=cart_response["delivery_fee"],
            total=cart_response["total"],
            requires_extra_confirmation=requires_extra,
            created_at=now,
            expires_at=expires_at,
        )
        db.add(preview)
        db.commit()
        db.refresh(preview)

        approval_url = f"{settings.PUBLIC_FRONTEND_URL.rstrip('/')}/checkout?token={token}"
        msg = (
            f"High-value order (Rs. {cart_response['total']} > Rs. {HIGH_VALUE_THRESHOLD}). "
            "Standard confirmation AND extra high-value confirmation are required before placing."
            if requires_extra
            else f"Review your order totaling Rs. {cart_response['total']} and confirm before placing it."
        )

        return {
            "preview_id": preview.id,
            "confirmation_id": token,
            "confirmation_token": token,
            "cart": cart_response,
            "requires_confirmation": True,
            "requires_extra_confirmation": requires_extra,
            "approved": False,
            "extra_approved": False,
            "approved_at": None,
            "extra_approved_at": None,
            "consumed": False,
            "expires_at": expires_at,
            "approval_url": approval_url,
            "constraints_applied": effective.to_dict(),
            "message": msg,
        }
    except Exception:
        db.rollback()
        raise


def _verify_preview_still_valid(
    db: Session,
    user_id: int,
    preview: OrderPreview,
    request_constraints: dict[str, Any] | Any | None = None,
) -> tuple[Cart, dict[str, Any], dict[str, Any], str]:
    now = _utcnow()
    expires_at = _as_utc(preview.expires_at)
    if preview.consumed_at is not None:
        raise OrderError(
            "Confirmation token has already been consumed",
            409,
            code="TOKEN_CONSUMED",
        )
    if expires_at is not None and now >= expires_at:
        raise OrderError(
            "Order preview has expired. Please generate a new preview.",
            409,
            code="PREVIEW_EXPIRED",
        )

    cart = get_cart(db, user_id)
    if cart is None or not cart.items:
        raise OrderError("Cart is empty or has changed since preview", 409, code="CART_CHANGED")

    merged_req = merge_constraint_dicts(preview.constraints_json, request_constraints)
    cart_response, effective = validate_cart(
        db,
        user_id,
        cart,
        request_constraints=merged_req,
    )

    constraints_fp = effective.fingerprint()
    if preview.preferences_fingerprint is not None:
        current_fp = generate_cart_fingerprint(
            cart_response,
            constraints_fingerprint=constraints_fp,
        )
    else:
        current_fp = generate_cart_fingerprint(cart_response)

    if current_fp != preview.cart_fingerprint:
        raise OrderError(
            "Cart contents, prices, or preferences changed since preview. Please create a new preview.",
            409,
            code="PREVIEW_STALE",
        )

    return cart, cart_response, merged_req, constraints_fp


def confirm_order(
    db: Session,
    user_id: int,
    confirmation_token: str,
    *,
    confirm: bool = True,
    request_constraints: dict[str, Any] | Any | None = None,
) -> dict[str, Any]:
    if not confirm:
        raise OrderError("Explicit user approval (confirm=true) is required", 400, code="APPROVAL_DECLINED")
    try:
        lock_user(db, user_id)
        preview = _get_locked_preview(db, user_id, confirmation_token)
        _verify_preview_still_valid(db, user_id, preview, request_constraints)

        now = _utcnow()
        if preview.approved_at is None:
            preview.approved_at = now
        db.commit()
        db.refresh(preview)

        ready_to_place = (
            preview.approved_at is not None
            and (not preview.requires_extra_confirmation or preview.extra_approved_at is not None)
        )
        msg = (
            "Order confirmed and ready to place."
            if ready_to_place
            else (
                f"Standard confirmation recorded. This order exceeds Rs. {HIGH_VALUE_THRESHOLD}; "
                "please complete extra high-value confirmation before placing."
            )
        )

        return {
            "preview_id": preview.id,
            "approved": preview.approved_at is not None,
            "requires_extra_confirmation": preview.requires_extra_confirmation,
            "extra_approved": preview.extra_approved_at is not None,
            "approved_at": preview.approved_at,
            "extra_approved_at": preview.extra_approved_at,
            "expires_at": preview.expires_at,
            "total": preview.total,
            "ready_to_place": ready_to_place,
            "message": msg,
        }
    except Exception:
        db.rollback()
        raise


def confirm_order_extra(
    db: Session,
    user_id: int,
    confirmation_token: str,
    *,
    confirm: bool = True,
    request_constraints: dict[str, Any] | Any | None = None,
) -> dict[str, Any]:
    if not confirm:
        raise OrderError(
            "Explicit extra confirmation (confirm=true) is required for high-value orders",
            400,
            code="EXTRA_APPROVAL_DECLINED",
        )
    try:
        lock_user(db, user_id)
        preview = _get_locked_preview(db, user_id, confirmation_token)
        _verify_preview_still_valid(db, user_id, preview, request_constraints)

        if not preview.requires_extra_confirmation:
            raise OrderError(
                "This order does not require extra high-value confirmation",
                400,
                code="EXTRA_CONFIRMATION_NOT_REQUIRED",
            )
        if preview.approved_at is None:
            raise OrderError(
                "Complete standard order confirmation before extra high-value confirmation",
                409,
                code="CONFIRMATION_REQUIRED",
            )

        now = _utcnow()
        if preview.extra_approved_at is None:
            preview.extra_approved_at = now
        db.commit()
        db.refresh(preview)

        return {
            "preview_id": preview.id,
            "approved": True,
            "requires_extra_confirmation": True,
            "extra_approved": True,
            "approved_at": preview.approved_at,
            "extra_approved_at": preview.extra_approved_at,
            "expires_at": preview.expires_at,
            "total": preview.total,
            "ready_to_place": True,
            "message": "Extra high-value confirmation recorded. Order is ready to place.",
        }
    except Exception:
        db.rollback()
        raise


def place_order(
    db: Session,
    user_id: int,
    confirmation_token: str,
    idempotency_key: str,
    *,
    notes: str | None = None,
    request_constraints: dict[str, Any] | Any | None = None,
) -> dict[str, Any]:
    clean_key = idempotency_key.strip()
    if len(clean_key) < 8:
        raise OrderError("Idempotency key must be at least 8 characters", 400, code="INVALID_IDEMPOTENCY_KEY")

    token_hash = hash_token(confirmation_token)
    try:
        lock_user(db, user_id)

        # 1. Idempotency check BEFORE checking token consumption
        existing_order = db.scalar(
            select(Order).where(
                Order.user_id == user_id,
                Order.idempotency_key == clean_key,
            )
        )
        if existing_order is not None:
            preview_for_hash = db.scalar(
                select(OrderPreview).where(OrderPreview.token_hash == token_hash)
            )
            incoming_req_hash = generate_request_hash(
                token_hash,
                notes=notes,
                constraints_fingerprint=(
                    preview_for_hash.preferences_fingerprint
                    if preview_for_hash is not None
                    else ""
                ),
            )
            if existing_order.request_hash is not None and existing_order.request_hash != incoming_req_hash:
                raise OrderError(
                    "Idempotency key was already used with a different order request.",
                    409,
                    code="IDEMPOTENCY_KEY_CONFLICT",
                )
            # Also reject if same key used with a completely different token
            if (
                existing_order.preview is not None
                and existing_order.preview.token_hash != token_hash
            ):
                raise OrderError(
                    "Idempotency key was already used for a different preview token.",
                    409,
                    code="IDEMPOTENCY_KEY_CONFLICT",
                )
            _advance_order_status(existing_order)
            db.commit()
            return _serialize_order(existing_order)

        # 2. Validate & lock preview
        preview = _get_locked_preview(db, user_id, confirmation_token)
        cart, cart_response, merged_req, constraints_fp = _verify_preview_still_valid(
            db, user_id, preview, request_constraints
        )

        # 3. Verify explicit approvals
        if preview.approved_at is None:
            raise OrderError(
                "Order has not been explicitly approved by the user.",
                409,
                code="CONFIRMATION_REQUIRED",
            )
        if preview.requires_extra_confirmation and preview.extra_approved_at is None:
            raise OrderError(
                f"Orders above Rs. {HIGH_VALUE_THRESHOLD} require additional high-value confirmation.",
                409,
                code="EXTRA_CONFIRMATION_REQUIRED",
            )

        # 4. Lock & verify restaurant availability one final time
        rest_id = cart_response["restaurant_id"]
        restaurant = db.scalar(
            select(Restaurant)
            .where(Restaurant.id == rest_id)
            .execution_options(populate_existing=True)
        )
        if restaurant is None or not restaurant.is_open:
            raise OrderError(
                "Restaurant is currently closed and cannot accept orders.",
                409,
                code="RESTAURANT_CLOSED",
            )

        # 5. Atomic creation: Order + OrderItems + consume preview (explicit FK) + clear cart
        now = _utcnow()
        request_hash = generate_request_hash(
            token_hash,
            notes=notes,
            constraints_fingerprint=preview.preferences_fingerprint or constraints_fp,
        )
        est_prep = max((item["prep_minutes"] or 20) for item in cart_response["items"])

        order = Order(
            user_id=user_id,
            restaurant_id=restaurant.id,
            restaurant_name=restaurant.name,
            status=OrderStatus.PLACED,
            subtotal=cart_response["subtotal"],
            delivery_fee=cart_response["delivery_fee"],
            total=cart_response["total"],
            idempotency_key=clean_key,
            request_hash=request_hash,
            constraints_json=merged_req,
            estimated_prep_minutes=est_prep,
            notes=notes.strip() if notes else None,
            created_at=now,
            updated_at=now,
            placed_at=now,
        )
        db.add(order)
        db.flush()

        for item in cart_response["items"]:
            db.add(
                OrderItem(
                    order_id=order.id,
                    dish_id=item["dish_id"],
                    dish_name=item["dish_name"],
                    quantity=item["quantity"],
                    unit_price=item["unit_price"],
                    item_total=item["item_total"],
                )
            )

        preview.consumed_at = now
        preview.order_id = order.id

        cart.items.clear()
        cart.updated_at = now

        db.commit()
        db.refresh(order)
        return _serialize_order(order)
    except IntegrityError as exc:
        db.rollback()
        # Handle concurrent retry race cleanly by checking existing order
        existing = db.scalar(
            select(Order).where(
                Order.user_id == user_id,
                Order.idempotency_key == clean_key,
            )
        )
        if existing is not None:
            return _serialize_order(existing)
        raise OrderError(
            "Concurrent order conflict detected. Please retry with the same idempotency key.",
            409,
            code="ORDER_CONFLICT",
        ) from exc
    except Exception:
        db.rollback()
        raise


def list_orders(db: Session, user_id: int, *, limit: int = 50) -> dict[str, Any]:
    orders = list(
        db.scalars(
            select(Order)
            .where(Order.user_id == user_id)
            .order_by(Order.created_at.desc(), Order.id.desc())
            .limit(limit)
        ).all()
    )
    dirty = False
    now = _utcnow()
    for order in orders:
        if _advance_order_status(order, now):
            dirty = True
    if dirty:
        db.commit()
    return {
        "count": len(orders),
        "orders": [_serialize_order(o) for o in orders],
    }


def get_order(db: Session, user_id: int, order_id: int) -> dict[str, Any]:
    order = db.scalar(
        select(Order).where(
            Order.id == order_id,
            Order.user_id == user_id,
        )
    )
    if order is None:
        raise OrderError("Order not found", 404, code="ORDER_NOT_FOUND")
    if _advance_order_status(order):
        db.commit()
        db.refresh(order)
    return _serialize_order(order)


def track_order(db: Session, user_id: int, order_id: int) -> dict[str, Any]:
    order = db.scalar(
        select(Order).where(
            Order.id == order_id,
            Order.user_id == user_id,
        )
    )
    if order is None:
        raise OrderError("Order not found", 404, code="ORDER_NOT_FOUND")

    now = _utcnow()
    if _advance_order_status(order, now):
        db.commit()
        db.refresh(order)

    anchor = _as_utc(order.placed_at or order.created_at) or now
    elapsed_sec = int(max(0.0, (now - anchor).total_seconds()))
    prep_min = order.estimated_prep_minutes or 20
    est_delivery_min = prep_min + 15  # deterministic simulated travel time estimate

    status_rank = {
        OrderStatus.PLACED: 0,
        OrderStatus.PREPARING: 1,
        OrderStatus.OUT_FOR_DELIVERY: 2,
        OrderStatus.DELIVERED: 3,
        OrderStatus.CANCELLED: -1,
    }
    rank = status_rank[order.status]

    timeline = [
        {
            "status": OrderStatus.PLACED,
            "label": "Order Placed",
            "completed": order.status != OrderStatus.CANCELLED and rank >= 0,
            "timestamp": order.placed_at or order.created_at,
        },
        {
            "status": OrderStatus.PREPARING,
            "label": "Preparing Food",
            "completed": rank >= 1,
            "timestamp": order.preparing_at,
        },
        {
            "status": OrderStatus.OUT_FOR_DELIVERY,
            "label": "Out for Delivery (Simulated)",
            "completed": rank >= 2,
            "timestamp": order.out_for_delivery_at,
        },
        {
            "status": OrderStatus.DELIVERED,
            "label": "Delivered (Simulated)",
            "completed": rank >= 3,
            "timestamp": order.delivered_at,
        },
    ]
    if order.status == OrderStatus.CANCELLED:
        timeline.append({
            "status": OrderStatus.CANCELLED,
            "label": "Order Cancelled",
            "completed": True,
            "timestamp": order.cancelled_at,
        })

    return {
        "order_id": order.id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": order.restaurant_name,
        "status": order.status,
        "total": order.total,
        "estimated_prep_minutes": prep_min,
        "estimated_delivery_minutes": est_delivery_min,
        "elapsed_seconds": elapsed_sec,
        "can_cancel": order.status == OrderStatus.PLACED,
        "simulated": True,
        "simulation_note": (
            "Order progression and delivery tracking are deterministically simulated "
            "using elapsed time since placement. No real payment or delivery occurs."
        ),
        "timeline": timeline,
        "cancelled_at": order.cancelled_at,
        "created_at": order.created_at,
        "updated_at": order.updated_at,
    }


def _get_locked_preview_by_id(
    db: Session,
    user_id: int,
    preview_id: int,
) -> OrderPreview:
    preview = db.scalar(
        select(OrderPreview)
        .where(OrderPreview.id == preview_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if preview is None:
        raise OrderError("Pending order preview not found", 404, code="PREVIEW_NOT_FOUND")
    if preview.user_id != user_id:
        raise OrderError("Order preview does not belong to this user", 403, code="TOKEN_OWNER_MISMATCH")
    return preview


def get_preview_status_for_session(
    db: Session,
    user_id: int,
    preview_id: int,
) -> dict[str, Any] | None:
    """Return safe, token-free status metadata for a session's pending OrderPreview."""
    preview = db.scalar(
        select(OrderPreview)
        .where(OrderPreview.id == preview_id, OrderPreview.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    if preview is None:
        return None

    now = _utcnow()
    expires_at = _as_utc(preview.expires_at)
    expired = expires_at is not None and now >= expires_at
    consumed = preview.consumed_at is not None

    if consumed and preview.order_id is not None:
        checkout_state = "placed"
    elif consumed:
        checkout_state = "consumed"
    elif expired:
        checkout_state = "expired"
    elif preview.requires_extra_confirmation and preview.approved_at is not None and preview.extra_approved_at is None:
        checkout_state = "awaiting_extra_confirmation"
    elif preview.approved_at is not None and (not preview.requires_extra_confirmation or preview.extra_approved_at is not None):
        checkout_state = "approved"
    else:
        checkout_state = "awaiting_confirmation"

    return {
        "preview_id": preview.id,
        "restaurant_id": preview.restaurant_id,
        "cart_fingerprint": preview.cart_fingerprint,
        "subtotal": preview.subtotal,
        "delivery_fee": preview.delivery_fee,
        "total": preview.total,
        "requires_extra_confirmation": preview.requires_extra_confirmation,
        "approved": preview.approved_at is not None,
        "extra_approved": preview.extra_approved_at is not None,
        "approved_at": preview.approved_at,
        "extra_approved_at": preview.extra_approved_at,
        "consumed": consumed,
        "expired": expired,
        "order_id": preview.order_id,
        "expires_at": preview.expires_at,
        "checkout_state": checkout_state,
    }


def _build_preview_summary_without_token(
    db: Session,
    user_id: int,
    preview: OrderPreview,
) -> dict[str, Any]:
    """Serialize an existing preview for display WITHOUT exposing confirmation_token."""
    cart_resp = None
    cart = get_cart(db, user_id)
    if cart is not None and cart.items:
        from services.cart_service import build_cart_response
        cart_resp = build_cart_response(cart, db=db)
    return {
        "preview_id": preview.id,
        "confirmation_id": "",
        "confirmation_token": "",  # Never leak raw token into chat/LLM context
        "cart": cart_resp or {
            "cart_id": None,
            "restaurant_id": preview.restaurant_id,
            "restaurant_name": None,
            "restaurant_city": None,
            "restaurant_is_open": None,
            "items": [],
            "total_items": 0,
            "subtotal": preview.subtotal or 0,
            "delivery_fee": preview.delivery_fee or 0,
            "total": preview.total,
            "warnings": [],
        },
        "requires_confirmation": True,
        "requires_extra_confirmation": preview.requires_extra_confirmation,
        "approved": preview.approved_at is not None,
        "extra_approved": preview.extra_approved_at is not None,
        "approved_at": preview.approved_at,
        "extra_approved_at": preview.extra_approved_at,
        "consumed": preview.consumed_at is not None,
        "expires_at": preview.expires_at,
        "approval_url": None,
        "constraints_applied": preview.constraints_json or {},
        "message": (
            f"Pending Order Preview #{preview.id} for Rs. {preview.total} awaits explicit approval."
        ),
    }


def decline_preview_by_id(db: Session, user_id: int, preview_id: int) -> bool:
    """Invalidate a declined preview, including its original approval token."""
    try:
        lock_user(db, user_id)
        preview = _get_locked_preview_by_id(db, user_id, preview_id)
        if preview.consumed_at is not None:
            db.rollback()
            return False
        preview.consumed_at = _utcnow()
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise


def confirm_preview_by_id(
    db: Session,
    user_id: int,
    preview_id: int,
    *,
    confirm: bool = True,
    request_constraints: dict[str, Any] | Any | None = None,
) -> dict[str, Any]:
    """Trusted server-side approval path for authenticated interactive human chat sessions.

    Must ONLY be invoked when JWT claims confirm an interactive user session (scope == 'user').
    """
    if not confirm:
        raise OrderError("Explicit user approval (confirm=true) is required", 400, code="APPROVAL_DECLINED")
    try:
        lock_user(db, user_id)
        preview = _get_locked_preview_by_id(db, user_id, preview_id)
        _verify_preview_still_valid(db, user_id, preview, request_constraints)

        now = _utcnow()
        if preview.approved_at is None:
            preview.approved_at = now
        db.commit()
        db.refresh(preview)

        ready_to_place = (
            preview.approved_at is not None
            and (not preview.requires_extra_confirmation or preview.extra_approved_at is not None)
        )
        return {
            "preview_id": preview.id,
            "approved": True,
            "requires_extra_confirmation": preview.requires_extra_confirmation,
            "extra_approved": preview.extra_approved_at is not None,
            "approved_at": preview.approved_at,
            "extra_approved_at": preview.extra_approved_at,
            "expires_at": preview.expires_at,
            "total": preview.total,
            "ready_to_place": ready_to_place,
            "message": (
                "Order confirmed and ready to place."
                if ready_to_place
                else (
                    f"Standard confirmation recorded. This order exceeds Rs. {HIGH_VALUE_THRESHOLD}; "
                    "please provide additional high-value confirmation before placing."
                )
            ),
        }
    except Exception:
        db.rollback()
        raise


def confirm_preview_extra_by_id(
    db: Session,
    user_id: int,
    preview_id: int,
    *,
    confirm: bool = True,
    request_constraints: dict[str, Any] | Any | None = None,
) -> dict[str, Any]:
    """Trusted server-side extra high-value confirmation for authenticated human chat sessions."""
    if not confirm:
        raise OrderError(
            "Explicit extra confirmation (confirm=true) is required for high-value orders",
            400,
            code="EXTRA_APPROVAL_DECLINED",
        )
    try:
        lock_user(db, user_id)
        preview = _get_locked_preview_by_id(db, user_id, preview_id)
        _verify_preview_still_valid(db, user_id, preview, request_constraints)

        if not preview.requires_extra_confirmation:
            raise OrderError(
                "This order does not require extra high-value confirmation",
                400,
                code="EXTRA_CONFIRMATION_NOT_REQUIRED",
            )
        if preview.approved_at is None:
            raise OrderError(
                "Complete standard order confirmation before extra high-value confirmation",
                409,
                code="CONFIRMATION_REQUIRED",
            )

        now = _utcnow()
        if preview.extra_approved_at is None:
            preview.extra_approved_at = now
        db.commit()
        db.refresh(preview)

        return {
            "preview_id": preview.id,
            "approved": True,
            "requires_extra_confirmation": True,
            "extra_approved": True,
            "approved_at": preview.approved_at,
            "extra_approved_at": preview.extra_approved_at,
            "expires_at": preview.expires_at,
            "total": preview.total,
            "ready_to_place": True,
            "message": "Extra high-value confirmation recorded. Order is ready to place.",
        }
    except Exception:
        db.rollback()
        raise


def place_order_by_preview_id(
    db: Session,
    user_id: int,
    preview_id: int,
    idempotency_key: str,
    *,
    notes: str | None = None,
    request_constraints: dict[str, Any] | Any | None = None,
) -> dict[str, Any]:
    """Atomically place an already-approved order referenced by server-side preview_id."""
    clean_key = idempotency_key.strip()
    if len(clean_key) < 8:
        raise OrderError("Idempotency key must be at least 8 characters", 400, code="INVALID_IDEMPOTENCY_KEY")

    try:
        lock_user(db, user_id)

        preview = _get_locked_preview_by_id(db, user_id, preview_id)

        # Idempotent replay check: the key must belong to this same preview.
        existing_order = db.scalar(
            select(Order).where(
                Order.user_id == user_id,
                Order.idempotency_key == clean_key,
            )
        )
        if existing_order is not None:
            if preview.order_id != existing_order.id:
                raise OrderError("Idempotency key belongs to another preview", 409, code="IDEMPOTENCY_KEY_CONFLICT")
            _advance_order_status(existing_order)
            db.commit()
            return _serialize_order(existing_order)

        # If already consumed into a real order for this user, return existing order idempotently
        if preview.consumed_at is not None and preview.order_id is not None:
            linked_order = db.scalar(
                select(Order).where(Order.id == preview.order_id, Order.user_id == user_id)
            )
            if linked_order is not None:
                _advance_order_status(linked_order)
                db.commit()
                return _serialize_order(linked_order)

        cart, cart_response, merged_req, constraints_fp = _verify_preview_still_valid(
            db, user_id, preview, request_constraints
        )

        if preview.approved_at is None:
            raise OrderError(
                "Order has not been explicitly approved by the user.",
                409,
                code="CONFIRMATION_REQUIRED",
            )
        if preview.requires_extra_confirmation and preview.extra_approved_at is None:
            raise OrderError(
                f"Orders above Rs. {HIGH_VALUE_THRESHOLD} require additional high-value confirmation.",
                409,
                code="EXTRA_CONFIRMATION_REQUIRED",
            )

        rest_id = cart_response["restaurant_id"]
        restaurant = db.scalar(
            select(Restaurant)
            .where(Restaurant.id == rest_id)
            .execution_options(populate_existing=True)
        )
        if restaurant is None or not restaurant.is_open:
            raise OrderError(
                "Restaurant is currently closed and cannot accept orders.",
                409,
                code="RESTAURANT_CLOSED",
            )

        now = _utcnow()
        request_hash = generate_request_hash(
            preview.token_hash,
            notes=notes,
            constraints_fingerprint=preview.preferences_fingerprint or constraints_fp,
        )
        est_prep = max((item["prep_minutes"] or 20) for item in cart_response["items"])

        order = Order(
            user_id=user_id,
            restaurant_id=restaurant.id,
            restaurant_name=restaurant.name,
            status=OrderStatus.PLACED,
            subtotal=cart_response["subtotal"],
            delivery_fee=cart_response["delivery_fee"],
            total=cart_response["total"],
            idempotency_key=clean_key,
            request_hash=request_hash,
            constraints_json=merged_req,
            estimated_prep_minutes=est_prep,
            notes=notes.strip() if notes else None,
            created_at=now,
            updated_at=now,
            placed_at=now,
        )
        db.add(order)
        db.flush()

        for item in cart_response["items"]:
            db.add(
                OrderItem(
                    order_id=order.id,
                    dish_id=item["dish_id"],
                    dish_name=item["dish_name"],
                    quantity=item["quantity"],
                    unit_price=item["unit_price"],
                    item_total=item["item_total"],
                )
            )

        preview.consumed_at = now
        preview.order_id = order.id

        cart.items.clear()
        cart.updated_at = now

        db.commit()
        db.refresh(order)
        return _serialize_order(order)
    except IntegrityError as exc:
        db.rollback()
        existing = db.scalar(
            select(Order).where(
                Order.user_id == user_id,
                Order.idempotency_key == clean_key,
            )
        )
        if existing is not None:
            linked = db.get(OrderPreview, preview_id)
            if linked is not None and linked.user_id == user_id and linked.order_id == existing.id:
                return _serialize_order(existing)
            raise OrderError("Idempotency key belongs to another preview", 409, code="IDEMPOTENCY_KEY_CONFLICT") from exc
        raise OrderError(
            "Concurrent order conflict detected. Please retry with the same idempotency key.",
            409,
            code="ORDER_CONFLICT",
        ) from exc
    except Exception:
        db.rollback()
        raise


def cancel_order(
    db: Session,
    user_id: int,
    order_id: int,
    *,
    reason: str | None = None,
) -> dict[str, Any]:
    try:
        lock_user(db, user_id)
        order = db.scalar(
            select(Order)
            .where(Order.id == order_id, Order.user_id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if order is None:
            raise OrderError("Order not found", 404, code="ORDER_NOT_FOUND")

        now = _utcnow()
        _advance_order_status(order, now)

        # Idempotent cancellation
        if order.status == OrderStatus.CANCELLED:
            db.commit()
            return _serialize_order(order)

        if order.status != OrderStatus.PLACED:
            raise OrderError(
                f"Order cannot be cancelled once it has entered '{order.status.value}' status. "
                "Cancellation is permitted only while status is PLACED (before preparation starts).",
                409,
                code="CANNOT_CANCEL_ORDER",
            )

        order.status = OrderStatus.CANCELLED
        order.cancelled_at = now
        order.updated_at = now
        if reason:
            existing_notes = f"{order.notes}\n" if order.notes else ""
            order.notes = f"{existing_notes}Cancellation reason: {reason.strip()}".strip()

        db.commit()
        db.refresh(order)
        return _serialize_order(order)
    except Exception:
        db.rollback()
        raise
