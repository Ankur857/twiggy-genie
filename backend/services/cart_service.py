
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import (
    User,
    Cart,
    CartItem,
    Dish,
    Restaurant
)


DELIVERY_FEE = 30
MAX_QUANTITY = 20


class CartError(Exception):

    def __init__(self, message, status_code=400):

        super().__init__(message)

        self.status_code = status_code


def get_cart(db: Session, user_id: int):

    return db.scalar(
        select(Cart).where(
            Cart.user_id == user_id
        )
    )


def get_or_create_cart(
    db: Session,
    user_id: int
):

    cart = get_cart(db, user_id)

    if cart is None:

        cart = Cart(user_id=user_id)

        db.add(cart)
        db.flush()

    return cart


def build_cart_response(cart):

    items = []
    subtotal = 0
    total_items = 0

    if cart is not None:

        for item in cart.items:

            item_total = (
                item.dish.price * item.quantity
            )

            subtotal += item_total
            total_items += item.quantity

            items.append({
                "dish_id": item.dish.id,
                "dish_name": item.dish.name,
                "restaurant_id": item.dish.restaurant_id,
                "quantity": item.quantity,
                "unit_price": item.dish.price,
                "item_total": item_total
            })

    delivery_fee = DELIVERY_FEE if items else 0

    return {
        "cart_id": cart.id if cart else None,
        "items": items,
        "total_items": total_items,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "total": subtotal + delivery_fee
    }


def view_cart(db: Session, user_id: int):

    cart = get_cart(db, user_id)

    return build_cart_response(cart)


def add_to_cart(
    db: Session,
    user_id: int,
    dish_id: str,
    quantity: int
):

    if not 1 <= quantity <= MAX_QUANTITY:

        raise CartError("Invalid quantity")

    try:

        # Serialize cart modifications for this user
        user = db.scalar(
            select(User)
            .where(User.id == user_id)
            .with_for_update()
        )

        if user is None or not user.is_active:

            raise CartError("Invalid user", 403)

        dish = db.get(Dish, dish_id)

        if dish is None:

            raise CartError("Dish not found", 404)

        restaurant = db.get(
            Restaurant,
            dish.restaurant_id
        )

        if restaurant is None or not restaurant.is_open:

            raise CartError("Restaurant is closed", 409)

        cart = get_or_create_cart(db, user_id)

        # Enforce single-restaurant cart
        for item in cart.items:

            if (
                item.dish.restaurant_id
                != dish.restaurant_id
            ):

                raise CartError(
                    "Cart contains dishes from another restaurant",
                    409
                )

        existing_item = db.scalar(
            select(CartItem).where(
                CartItem.cart_id == cart.id,
                CartItem.dish_id == dish_id
            )
        )

        if existing_item:

            new_quantity = (
                existing_item.quantity + quantity
            )

            if new_quantity > MAX_QUANTITY:

                raise CartError(
                    "Maximum quantity is 20"
                )

            existing_item.quantity = new_quantity

        else:

            new_item = CartItem(
                cart_id=cart.id,
                dish_id=dish_id,
                quantity=quantity
            )

            db.add(new_item)

        cart.updated_at = datetime.now(timezone.utc)

        db.flush()

        # Reload relationships before building response
        db.expire(cart, ["items"])

        response = build_cart_response(cart)

        db.commit()

        return response

    except Exception:

        db.rollback()

        raise
