from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from config import settings
from models import Cart, CartItem, Dish, Restaurant, User, UserPreference
from services.guardrail_service import (
    EffectiveConstraints,
    GuardrailError,
    build_effective_constraints,
    constraints_from_dict,
    is_dish_compatible,
    validate_budget,
    validate_dish,
)

DELIVERY_FEE = settings.DELIVERY_FEE
MAX_QUANTITY = settings.MAX_CART_QUANTITY


class CartError(Exception):
    def __init__(self, message: str, status_code: int = 400, code: str = "CART_ERROR"):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


def lock_user(db: Session, user_id: int) -> User:
    """Acquire a consistent row-level lock on the user row to serialize preference updates, cart mutations, and checkout."""
    user = db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None or not user.is_active:
        raise CartError("Invalid or inactive user", 403, code="INVALID_USER")
    return user


def get_cart(db: Session, user_id: int) -> Cart | None:
    return db.scalar(
        select(Cart)
        .where(Cart.user_id == user_id)
        .execution_options(populate_existing=True)
    )


def get_or_create_cart(db: Session, user_id: int) -> Cart:
    cart = get_cart(db, user_id)
    if cart is None:
        cart = Cart(user_id=user_id)
        db.add(cart)
        db.flush()
    return cart


def get_cart_item(db: Session, cart_id: int, dish_id: str) -> CartItem | None:
    return db.scalar(
        select(CartItem).where(
            CartItem.cart_id == cart_id,
            CartItem.dish_id == dish_id,
        )
    )


def _compute_warnings(
    db: Session,
    user_id: int,
    cart: Cart | None,
    cart_response: dict[str, Any],
    request_constraints: dict[str, Any] | Any | None = None,
) -> list[dict[str, str]]:
    if cart is None or not cart.items:
        return []
    preferences = db.get(UserPreference, user_id)
    effective = build_effective_constraints(preferences, request_constraints)
    warnings: list[dict[str, str]] = []

    seen_restaurants: set[str] = set()
    for item in cart.items:
        ok, code, msg = is_dish_compatible(item.dish, effective)
        if not ok:
            warnings.append({
                "code": code or "GUARDRAIL_WARNING",
                "dish_id": item.dish.id,
                "message": msg or "Dish violates current preferences.",
            })
        if item.dish.restaurant_id not in seen_restaurants:
            seen_restaurants.add(item.dish.restaurant_id)
            restaurant = db.scalar(
                select(Restaurant)
                .where(Restaurant.id == item.dish.restaurant_id)
                .execution_options(populate_existing=True)
            )
            if restaurant is None or not restaurant.is_open:
                warnings.append({
                    "code": "RESTAURANT_CLOSED",
                    "dish_id": item.dish.id,
                    "message": "This restaurant is currently closed and cannot accept orders.",
                })

    if effective.max_budget is not None and cart_response["total"] > effective.max_budget:
        warnings.append({
            "code": "BUDGET_EXCEEDED",
            "message": (
                f"Cart total Rs. {cart_response['total']} (including Rs. {cart_response['delivery_fee']} delivery) "
                f"exceeds budget Rs. {effective.max_budget}."
            ),
        })

    return warnings


def build_cart_response(
    cart: Cart | None,
    *,
    db: Session | None = None,
    warnings: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    subtotal = 0
    total_items = 0
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    restaurant_city: str | None = None
    restaurant_is_open: bool | None = None

    if cart is not None and cart.items:
        sorted_items = sorted(cart.items, key=lambda ci: ci.dish.id)
        for item in sorted_items:
            dish = item.dish
            item_total = dish.price * item.quantity
            subtotal += item_total
            total_items += item.quantity
            if restaurant_id is None:
                restaurant_id = dish.restaurant_id
            items.append({
                "dish_id": dish.id,
                "dish_name": dish.name,
                "restaurant_id": dish.restaurant_id,
                "quantity": item.quantity,
                "unit_price": dish.price,
                "item_total": item_total,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": dish.allergens if dish.allergens is not None else [],
                "prep_minutes": dish.prep_minutes,
            })

        if db is not None and restaurant_id is not None:
            restaurant = db.scalar(
                select(Restaurant)
                .where(Restaurant.id == restaurant_id)
                .execution_options(populate_existing=True)
            )
            if restaurant is not None:
                restaurant_name = restaurant.name
                restaurant_city = restaurant.city
                restaurant_is_open = restaurant.is_open

    delivery_fee = DELIVERY_FEE if items else 0
    return {
        "cart_id": cart.id if cart else None,
        "restaurant_id": restaurant_id,
        "restaurant_name": restaurant_name,
        "restaurant_city": restaurant_city,
        "restaurant_is_open": restaurant_is_open,
        "items": items,
        "total_items": total_items,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "total": subtotal + delivery_fee,
        "warnings": warnings or [],
    }


def view_cart(
    db: Session,
    user_id: int,
    *,
    request_constraints: dict[str, Any] | Any | None = None,
) -> dict[str, Any]:
    cart = get_cart(db, user_id)
    response = build_cart_response(cart, db=db)
    response["warnings"] = _compute_warnings(db, user_id, cart, response, request_constraints)
    return response


def validate_cart(
    db: Session,
    user_id: int,
    cart: Cart,
    *,
    request_constraints: dict[str, Any] | Any | None = None,
) -> tuple[dict[str, Any], EffectiveConstraints]:
    preferences = db.scalar(
        select(UserPreference)
        .where(UserPreference.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    effective = build_effective_constraints(preferences, request_constraints)
    req_dict = constraints_from_dict(request_constraints)

    restaurant_ids: set[str] = set()
    for item in cart.items:
        # Refresh dish price/metadata directly from DB
        dish = db.scalar(
            select(Dish)
            .where(Dish.id == item.dish_id)
            .execution_options(populate_existing=True)
        )
        if dish is None:
            raise CartError(f"Dish '{item.dish_id}' is no longer available", 404, code="DISH_NOT_FOUND")
        item.dish = dish
        restaurant_ids.add(dish.restaurant_id)

        validate_dish(
            dish,
            preferences,
            request_constraints=req_dict,
            db=db,
            include_alternatives=True,
        )

    if len(restaurant_ids) > 1:
        raise CartError(
            "Cart contains dishes from multiple restaurants",
            409,
            code="MULTIPLE_RESTAURANTS",
        )

    rest_id = next(iter(restaurant_ids)) if restaurant_ids else None
    if rest_id is not None:
        restaurant = db.scalar(
            select(Restaurant)
            .where(Restaurant.id == rest_id)
            .execution_options(populate_existing=True)
        )
        if restaurant is None or not restaurant.is_open:
            raise GuardrailError(
                "RESTAURANT_CLOSED",
                f"Restaurant '{restaurant.name if restaurant else rest_id}' is currently closed.",
            )

    response = build_cart_response(cart, db=db)

    validate_budget(
        response["total"],
        preferences,
        request_constraints=req_dict,
        db=db,
        restaurant_id=rest_id,
        delivery_fee=DELIVERY_FEE,
    )

    return response, effective


def add_to_cart(
    db: Session,
    user_id: int,
    dish_id: str,
    quantity: int,
    *,
    request_constraints: dict[str, Any] | Any | None = None,
) -> dict[str, Any]:
    if not 1 <= quantity <= MAX_QUANTITY:
        raise CartError(
            f"Quantity must be between 1 and {MAX_QUANTITY}",
            400,
            code="INVALID_QUANTITY",
        )

    norm_dish_id = dish_id.strip().upper()
    try:
        lock_user(db, user_id)

        dish = db.scalar(
            select(Dish)
            .where(Dish.id == norm_dish_id)
            .execution_options(populate_existing=True)
        )
        if dish is None:
            raise CartError(f"Dish '{dish_id}' not found", 404, code="DISH_NOT_FOUND")

        restaurant = db.scalar(
            select(Restaurant)
            .where(Restaurant.id == dish.restaurant_id)
            .execution_options(populate_existing=True)
        )
        if restaurant is None or not restaurant.is_open:
            raise GuardrailError(
                "RESTAURANT_CLOSED",
                f"Restaurant '{restaurant.name if restaurant else dish.restaurant_id}' is currently closed and cannot accept orders.",
            )

        preferences = db.scalar(
            select(UserPreference)
            .where(UserPreference.user_id == user_id)
            .execution_options(populate_existing=True)
        )
        req_dict = constraints_from_dict(request_constraints)

        # Validate the dish BEFORE mutating cart
        validate_dish(
            dish,
            preferences,
            request_constraints=req_dict,
            db=db,
            include_alternatives=True,
        )

        cart = get_or_create_cart(db, user_id)

        for item in cart.items:
            if item.dish.restaurant_id != dish.restaurant_id:
                raise CartError(
                    "Cart contains dishes from another restaurant. Clear your cart first to order from a different restaurant.",
                    409,
                    code="DIFFERENT_RESTAURANT",
                )

        existing_item = get_cart_item(db, cart.id, dish.id)
        if existing_item:
            new_quantity = existing_item.quantity + quantity
            if new_quantity > MAX_QUANTITY:
                raise CartError(
                    f"Maximum quantity per dish is {MAX_QUANTITY}",
                    400,
                    code="MAX_QUANTITY_EXCEEDED",
                )
            existing_item.quantity = new_quantity
        else:
            db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity))

        cart.updated_at = datetime.now(timezone.utc)
        db.flush()
        db.expire(cart, ["items"])

        response, _ = validate_cart(
            db,
            user_id,
            cart,
            request_constraints=req_dict,
        )
        db.commit()
        return response
    except Exception:
        db.rollback()
        raise


def update_cart_item(
    db: Session,
    user_id: int,
    dish_id: str,
    quantity: int,
    *,
    request_constraints: dict[str, Any] | Any | None = None,
) -> dict[str, Any]:
    if not 1 <= quantity <= MAX_QUANTITY:
        raise CartError(
            f"Quantity must be between 1 and {MAX_QUANTITY}",
            400,
            code="INVALID_QUANTITY",
        )

    norm_dish_id = dish_id.strip().upper()
    try:
        lock_user(db, user_id)
        cart = get_cart(db, user_id)
        if cart is None:
            raise CartError("Cart not found", 404, code="CART_NOT_FOUND")

        item = get_cart_item(db, cart.id, norm_dish_id)
        if item is None:
            raise CartError("Dish not found in cart", 404, code="ITEM_NOT_FOUND")

        old_quantity = item.quantity
        item.quantity = quantity
        cart.updated_at = datetime.now(timezone.utc)
        db.flush()
        db.expire(cart, ["items"])

        if quantity > old_quantity:
            response, _ = validate_cart(
                db,
                user_id,
                cart,
                request_constraints=request_constraints,
            )
        else:
            response = build_cart_response(cart, db=db)
            response["warnings"] = _compute_warnings(
                db, user_id, cart, response, request_constraints
            )

        db.commit()
        return response
    except Exception:
        db.rollback()
        raise


def remove_cart_item(db: Session, user_id: int, dish_id: str) -> dict[str, Any]:
    norm_dish_id = dish_id.strip().upper()
    try:
        lock_user(db, user_id)
        cart = get_cart(db, user_id)
        if cart is None:
            response = build_cart_response(None)
            db.commit()
            return response

        item = get_cart_item(db, cart.id, norm_dish_id)
        if item is not None:
            db.delete(item)
            cart.updated_at = datetime.now(timezone.utc)
            db.flush()
            db.expire(cart, ["items"])

        response = build_cart_response(cart, db=db)
        response["warnings"] = _compute_warnings(db, user_id, cart, response)
        db.commit()
        return response
    except Exception:
        db.rollback()
        raise


def clear_cart(db: Session, user_id: int) -> dict[str, Any]:
    try:
        lock_user(db, user_id)
        cart = get_cart(db, user_id)
        if cart is None:
            response = build_cart_response(None)
            db.commit()
            return response

        cart.items.clear()
        cart.updated_at = datetime.now(timezone.utc)
        db.flush()

        response = build_cart_response(cart)
        db.commit()
        return response
    except Exception:
        db.rollback()
        raise
