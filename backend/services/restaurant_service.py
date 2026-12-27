"""Shared restaurant and menu search service used by REST API, MCP server, and AI agent."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import Dish, Restaurant, UserPreference
from services.guardrail_service import (
    ALLERGEN_CROSS_CONTAMINATION_DISCLAIMER,
    EffectiveConstraints,
    GuardrailError,
    SUPPORTED_ALLERGENS,
    build_effective_constraints,
    detect_injection_patterns,
    is_dish_compatible,
    normalize_allergen,
    sanitize_untrusted_text,
)


class NotFoundError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.status_code = 404


def search_restaurants(
    db: Session,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    name: str | None = None,
    min_rating: float | None = None,
    max_price_band: int | None = None,
    open_only: bool = True,
    veg_only: bool = False,
    jain_only: bool = False,
    max_budget: int | None = None,
    exclude_allergens: list[str] | None = None,
    limit: int = 20,
    offset: int = 0,
    sanitize_descriptions: bool = False,
) -> dict[str, Any]:
    stmt = select(Restaurant)

    if city:
        stmt = stmt.where(func.lower(Restaurant.city) == city.strip().lower())

    if cuisine:
        stmt = stmt.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())

    if name:
        pattern = f"%{name.strip()}%"
        stmt = stmt.where(Restaurant.name.ilike(pattern))

    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)

    if max_price_band is not None:
        stmt = stmt.where(Restaurant.price_band <= max_price_band)

    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))

    # Filter to restaurants having at least one matching dish when dietary/budget filters supplied
    if veg_only or jain_only or max_budget is not None:
        dish_sub = select(Dish.restaurant_id)
        if veg_only:
            dish_sub = dish_sub.where(Dish.veg_type == "veg")
        if jain_only:
            dish_sub = dish_sub.where(Dish.jain_friendly.is_(True), Dish.veg_type == "veg")
        if max_budget is not None:
            dish_sub = dish_sub.where(Dish.price <= max_budget)
        stmt = stmt.where(Restaurant.id.in_(dish_sub))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    stmt = (
        stmt.order_by(Restaurant.rating.desc(), Restaurant.id.asc())
        .limit(limit)
        .offset(offset)
    )
    results = list(db.scalars(stmt).all())

    # Optional allergen-aware filter at restaurant level (requires at least one compatible dish)
    if exclude_allergens:
        norm_allergens = {normalize_allergen(a) for a in exclude_allergens if a and a.strip()}
        unknown_allergens = norm_allergens - SUPPORTED_ALLERGENS
        if unknown_allergens:
            raise GuardrailError(
                "ALLERGEN_UNVERIFIED",
                "Cannot verify requested allergen(s) against catalog data: "
                + ", ".join(sorted(unknown_allergens))
                + ". Refusing to avoid unsafe recommendations.",
            )
        if norm_allergens:
            filtered: list[Restaurant] = []
            for rest in results:
                dishes = db.scalars(select(Dish).where(Dish.restaurant_id == rest.id)).all()
                has_safe = any(
                    d.allergens is not None
                    and not (norm_allergens & {normalize_allergen(a) for a in d.allergens})
                    and (not veg_only or d.veg_type == "veg")
                    and (not jain_only or (d.jain_friendly and d.veg_type == "veg"))
                    and (max_budget is None or d.price <= max_budget)
                    for d in dishes
                )
                if has_safe:
                    filtered.append(rest)
            results = filtered
            total = len(filtered)

    serialized = []
    for rest in results:
        desc = (
            sanitize_untrusted_text(rest.description)
            if sanitize_descriptions
            else rest.description
        )
        serialized.append({
            "id": rest.id,
            "name": rest.name,
            "city": rest.city,
            "cuisine": rest.cuisine,
            "description": desc,
            "lat": rest.lat,
            "lng": rest.lng,
            "rating": rest.rating,
            "open_hours": rest.open_hours,
            "is_open": rest.is_open,
            "price_band": rest.price_band,
            "untrusted_content_flagged": bool(detect_injection_patterns(rest.description)),
        })

    return {
        "count": len(serialized),
        "total": total,
        "limit": limit,
        "offset": offset,
        "restaurants": serialized,
    }


def get_restaurant_by_id(db: Session, restaurant_id: str) -> Restaurant:
    restaurant = db.get(Restaurant, restaurant_id.strip().upper())
    if restaurant is None:
        restaurant = db.get(Restaurant, restaurant_id.strip())
    if restaurant is None:
        raise NotFoundError(f"Restaurant '{restaurant_id}' not found")
    return restaurant


def get_restaurant_menu(
    db: Session,
    restaurant_id: str,
    *,
    veg_type: str | None = None,
    veg_only: bool = False,
    jain_only: bool = False,
    exclude_allergens: list[str] | None = None,
    max_price: int | None = None,
    max_spice: int | None = None,
    max_prep_minutes: int | None = None,
    name: str | None = None,
    preferences: UserPreference | None = None,
    enforce_user_preferences: bool = False,
) -> dict[str, Any]:
    restaurant = get_restaurant_by_id(db, restaurant_id)

    stmt = select(Dish).where(Dish.restaurant_id == restaurant.id)

    if veg_only:
        stmt = stmt.where(Dish.veg_type == "veg")
    elif veg_type:
        vt = veg_type.strip().lower()
        if vt == "non_veg":
            vt = "nonveg"
        stmt = stmt.where(func.lower(Dish.veg_type) == vt)

    if jain_only:
        stmt = stmt.where(Dish.jain_friendly.is_(True), Dish.veg_type == "veg")

    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)

    if max_spice is not None:
        stmt = stmt.where(Dish.spice_level <= max_spice)

    if max_prep_minutes is not None:
        stmt = stmt.where(Dish.prep_minutes <= max_prep_minutes)

    if name:
        stmt = stmt.where(Dish.name.ilike(f"%{name.strip()}%"))

    stmt = stmt.order_by(Dish.id)
    dishes = list(db.scalars(stmt).all())

    # Apply allergen exclusions and optional user preference guardrails in Python deterministically
    req_constraints: dict[str, Any] = {}
    if exclude_allergens:
        req_constraints["allergies"] = exclude_allergens
    if veg_only:
        req_constraints["diet_type"] = "veg"
    if jain_only:
        req_constraints["jain_only"] = True
    if max_spice is not None:
        req_constraints["max_spice_level"] = max_spice
    if max_prep_minutes is not None:
        req_constraints["max_prep_minutes"] = max_prep_minutes

    if enforce_user_preferences or exclude_allergens:
        effective = build_effective_constraints(
            preferences if enforce_user_preferences else None,
            req_constraints,
        )
        dishes = [d for d in dishes if is_dish_compatible(d, effective)[0]]

    menu_items = [
        {
            "id": d.id,
            "restaurant_id": d.restaurant_id,
            "name": d.name,
            "veg_type": d.veg_type,
            "jain_friendly": d.jain_friendly,
            "spice_level": d.spice_level,
            "allergens": d.allergens if d.allergens is not None else [],
            "price": d.price,
            "prep_minutes": d.prep_minutes,
            "rating": d.rating,
        }
        for d in dishes
    ]

    return {
        "restaurant_id": restaurant.id,
        "restaurant": restaurant.name,
        "city": restaurant.city,
        "cuisine": restaurant.cuisine,
        "is_open": restaurant.is_open,
        "open_hours": restaurant.open_hours,
        "rating": restaurant.rating,
        "count": len(menu_items),
        "menu": menu_items,
        "allergen_disclaimer": ALLERGEN_CROSS_CONTAMINATION_DISCLAIMER,
    }


def search_dishes(
    db: Session,
    *,
    query: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    restaurant_name: str | None = None,
    preferences: UserPreference | None = None,
    request_constraints: dict[str, Any] | None = None,
    max_dish_price: int | None = None,
    min_spice: int | None = None,
    open_only: bool = True,
    limit: int = 10,
) -> tuple[list[dict[str, Any]], EffectiveConstraints]:
    """Cross-restaurant dish discovery strictly respecting effective guardrails."""
    effective = build_effective_constraints(preferences, request_constraints)

    stmt = select(Dish, Restaurant).join(Restaurant, Dish.restaurant_id == Restaurant.id)
    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))

    effective_city = city or effective.city
    if effective_city:
        stmt = stmt.where(func.lower(Restaurant.city) == effective_city.strip().lower())

    if cuisine:
        stmt = stmt.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())

    if restaurant_name:
        stmt = stmt.where(Restaurant.name.ilike(f"%{restaurant_name.strip()}%"))

    if query:
        stmt = stmt.where(Dish.name.ilike(f"%{query.strip()}%"))

    if max_dish_price is not None:
        stmt = stmt.where(Dish.price <= max_dish_price)

    if min_spice is not None:
        stmt = stmt.where(Dish.spice_level >= min_spice)

    stmt = stmt.order_by(Dish.rating.desc(), Restaurant.rating.desc(), Dish.price.asc()).limit(400)
    rows = db.execute(stmt).all()

    results: list[dict[str, Any]] = []
    for dish, restaurant in rows:
        ok, _, _ = is_dish_compatible(dish, effective, max_dish_price=max_dish_price)
        if not ok:
            continue
        results.append({
            "dish_id": dish.id,
            "name": dish.name,
            "restaurant_id": restaurant.id,
            "restaurant_name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "restaurant_rating": restaurant.rating,
            "veg_type": dish.veg_type,
            "jain_friendly": dish.jain_friendly,
            "spice_level": dish.spice_level,
            "allergens": dish.allergens,
            "price": dish.price,
            "prep_minutes": dish.prep_minutes,
            "rating": dish.rating,
            "is_open": restaurant.is_open,
        })
        if len(results) >= limit:
            break

    return results, effective
