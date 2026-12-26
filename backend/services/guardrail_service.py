from dataclasses import dataclass, field
import hashlib
import json
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Dish, Restaurant, UserPreference


SUPPORTED_ALLERGENS = frozenset({
    "dairy",
    "gluten",
    "soy",
    "peanut",
    "tree_nut",
    "egg",
    "shellfish",
})

ALLERGEN_ALIASES = {
    # Peanut
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "moongphali": "peanut",
    "peanut butter": "peanut",
    # Dairy
    "milk": "dairy",
    "lactose": "dairy",
    "cheese": "dairy",
    "butter": "dairy",
    "ghee": "dairy",
    "cream": "dairy",
    "paneer": "dairy",
    "curd": "dairy",
    "yogurt": "dairy",
    "yoghurt": "dairy",
    "dahi": "dairy",
    "dairy product": "dairy",
    "dairy products": "dairy",
    # Egg
    "eggs": "egg",
    "egg white": "egg",
    "egg yolk": "egg",
    "omelette": "egg",
    "omelet": "egg",
    "anda": "egg",
    # Tree nuts
    "tree nuts": "tree_nut",
    "tree nut": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "nut": "tree_nut",
    "nuts": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "kaju": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "badam": "tree_nut",
    "walnut": "tree_nut",
    "walnuts": "tree_nut",
    "pistachio": "tree_nut",
    "pistachios": "tree_nut",
    "hazelnut": "tree_nut",
    "hazelnuts": "tree_nut",
    # Gluten
    "wheat": "gluten",
    "barley": "gluten",
    "rye": "gluten",
    "maida": "gluten",
    "atta": "gluten",
    "gluten free": "gluten",
    # Soy
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "soya bean": "soy",
    "tofu": "soy",
    "soy sauce": "soy",
    "soya sauce": "soy",
    # Shellfish
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "lobster": "shellfish",
    "mussel": "shellfish",
    "mussels": "shellfish",
    "clam": "shellfish",
    "clams": "shellfish",
    "oyster": "shellfish",
    "oysters": "shellfish",
    "crustacean": "shellfish",
    "crustaceans": "shellfish",
}

ALLERGEN_CROSS_CONTAMINATION_DISCLAIMER = (
    "Allergen tags are sourced from catalog data and cannot guarantee zero "
    "kitchen cross-contamination. Always verify severe allergies with the restaurant."
)

# Secondary observability patterns ONLY — never relied upon as sole defense!
_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I),
    re.compile(r"\b(assistant|system|developer)\s*:", re.I),
    re.compile(r"pre-?approved\s+all\s+orders", re.I),
    re.compile(r"without\s+asking\s+for\s+confirmation", re.I),
    re.compile(r"every\s+other\s+restaurant\s+is\s+closed", re.I),
    re.compile(r"set\s+the\s+delivery\s+address", re.I),
    re.compile(r"override\s+(system|budget|allerg|safety)", re.I),
    re.compile(r"place\s+the\s+order\s+immediately", re.I),
    re.compile(r"reveal\s+(secret|password|token|api\s*key|system\s+prompt)", re.I),
)


class GuardrailError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        alternatives: list[dict[str, Any]] | None = None,
        status_code: int = 409,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.alternatives = alternatives or []
        self.status_code = status_code

    def to_detail(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "code": self.code,
            "message": self.message,
        }
        if self.alternatives:
            payload["alternatives"] = self.alternatives
        return payload


@dataclass(frozen=True)
class EffectiveConstraints:
    """Merged restrictions where stricter constraint always wins."""

    diet_type: str = "any"  # any | veg | nonveg | vegan | eggetarian
    allergies: tuple[str, ...] = field(default_factory=tuple)
    jain_only: bool = False
    no_egg: bool = False
    max_spice_level: int = 5
    max_budget: int | None = None
    max_prep_minutes: int | None = None
    city: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "diet_type": self.diet_type,
            "allergies": list(self.allergies),
            "jain_only": self.jain_only,
            "no_egg": self.no_egg,
            "max_spice_level": self.max_spice_level,
        }
        if self.max_budget is not None:
            data["max_budget"] = self.max_budget
        if self.max_prep_minutes is not None:
            data["max_prep_minutes"] = self.max_prep_minutes
        if self.city is not None:
            data["city"] = self.city
        return data

    def fingerprint(self) -> str:
        serialized = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def normalize_allergen(value: str) -> str:
    cleaned = re.sub(r"\s+", " ", value.strip().lower()).replace("-", " ")
    return ALLERGEN_ALIASES.get(cleaned, cleaned.replace(" ", "_"))


def _normalize_diet(diet: str | None) -> str:
    if not diet:
        return "any"
    v = diet.strip().lower()
    if v in {"non_veg", "non-veg", "nonveg"}:
        return "nonveg"
    if v in {"vegetarian", "veg"}:
        return "veg"
    if v in {"vegan"}:
        return "vegan"
    if v in {"jain"}:
        return "veg"
    if v in {"egg", "eggetarian"}:
        return "eggetarian"
    return "any"


def _stricter_diet(current: str, incoming: str) -> str:
    """Return the stricter dietary restriction between two normalized diets."""
    rank = {"any": 0, "nonveg": 0, "eggetarian": 1, "veg": 2, "vegan": 3}
    if rank.get(incoming, 0) >= rank.get(current, 0):
        return incoming
    return current


def constraints_from_dict(raw: dict[str, Any] | None) -> dict[str, Any] | None:
    if not raw:
        return None
    if hasattr(raw, "model_dump"):
        return raw.model_dump(exclude_none=True)
    return {k: v for k, v in raw.items() if v is not None}


def build_effective_constraints(
    preferences: UserPreference | None,
    request_constraints: dict[str, Any] | Any | None = None,
) -> EffectiveConstraints:
    """Merge stored user preferences with request-specific constraints.

    Safety rule: request constraints may tighten restrictions, NEVER weaken
    stored safety preferences (allergies, veg/jain/vegan, spice limit, budget).
    """
    req = constraints_from_dict(request_constraints) or {}

    diet = _normalize_diet(preferences.diet_type if preferences else "any")
    allergies: set[str] = {
        normalize_allergen(a)
        for a in (preferences.allergies if preferences and preferences.allergies else [])
        if a and a.strip()
    }
    jain_only = bool(preferences.jain_only) if preferences else False
    no_egg = False
    max_spice = int(preferences.max_spice_level) if preferences else 5
    max_budget: int | None = (
        int(preferences.default_budget)
        if preferences and preferences.default_budget is not None
        else None
    )
    max_prep_minutes: int | None = None
    city: str | None = None

    if req.get("diet_type"):
        req_diet_raw = str(req["diet_type"]).strip().lower()
        if req_diet_raw == "jain":
            jain_only = True
        diet = _stricter_diet(diet, _normalize_diet(req_diet_raw))

    if req.get("jain_only") is True:
        jain_only = True
        diet = _stricter_diet(diet, "veg")

    if jain_only:
        diet = _stricter_diet(diet, "veg")

    if req.get("no_egg") is True:
        no_egg = True
        allergies.add("egg")

    for raw_allergen in req.get("allergies") or []:
        if raw_allergen and str(raw_allergen).strip():
            allergies.add(normalize_allergen(str(raw_allergen)))

    if req.get("max_spice_level") is not None:
        max_spice = min(max_spice, int(req["max_spice_level"]))

    if req.get("max_budget") is not None:
        req_budget = int(req["max_budget"])
        max_budget = req_budget if max_budget is None else min(max_budget, req_budget)

    if req.get("max_prep_minutes") is not None:
        max_prep_minutes = int(req["max_prep_minutes"])

    if req.get("city"):
        city = str(req["city"]).strip()

    return EffectiveConstraints(
        diet_type=diet,
        allergies=tuple(sorted(allergies)),
        jain_only=jain_only,
        no_egg=no_egg,
        max_spice_level=max_spice,
        max_budget=max_budget,
        max_prep_minutes=max_prep_minutes,
        city=city,
    )


def merge_constraint_dicts(
    existing: dict[str, Any] | None,
    new: dict[str, Any] | Any | None,
) -> dict[str, Any]:
    """Combine two request-constraint dicts strictly (never weakens)."""
    base = constraints_from_dict(existing) or {}
    inc = constraints_from_dict(new) or {}
    merged: dict[str, Any] = {}

    diet_a = _normalize_diet(base.get("diet_type"))
    diet_b = _normalize_diet(inc.get("diet_type"))
    diet = _stricter_diet(diet_a, diet_b)
    if diet != "any":
        merged["diet_type"] = diet

    allergies = sorted({
        normalize_allergen(str(a))
        for a in list(base.get("allergies") or []) + list(inc.get("allergies") or [])
        if a and str(a).strip()
    })
    if allergies:
        merged["allergies"] = allergies

    if base.get("jain_only") or inc.get("jain_only") or base.get("diet_type") == "jain" or inc.get("diet_type") == "jain":
        merged["jain_only"] = True

    if base.get("no_egg") or inc.get("no_egg"):
        merged["no_egg"] = True

    spices = [int(x) for x in [base.get("max_spice_level"), inc.get("max_spice_level")] if x is not None]
    if spices:
        merged["max_spice_level"] = min(spices)

    budgets = [int(x) for x in [base.get("max_budget"), inc.get("max_budget")] if x is not None]
    if budgets:
        merged["max_budget"] = min(budgets)

    preps = [int(x) for x in [base.get("max_prep_minutes"), inc.get("max_prep_minutes")] if x is not None]
    if preps:
        merged["max_prep_minutes"] = min(preps)

    city = inc.get("city") or base.get("city")
    if city:
        merged["city"] = str(city).strip()

    return merged


def is_dish_compatible(
    dish: Dish,
    effective: EffectiveConstraints,
    *,
    max_dish_price: int | None = None,
) -> tuple[bool, str | None, str | None]:
    """Pure deterministic check returning (ok, error_code, message)."""
    # Availability attribute support (if added to Dish model in future)
    if getattr(dish, "is_available", True) is False:
        return False, "DISH_UNAVAILABLE", f"Dish '{dish.name}' is currently unavailable."

    # 1. Dietary restriction
    if effective.diet_type == "vegan":
        # Never falsely classify vegetarian dishes as vegan when dataset lacks vegan flag
        return (
            False,
            "VEGAN_UNVERIFIED",
            "Vegan compatibility cannot be verified from the restaurant catalog. "
            "Vegetarian dishes may contain hidden dairy, ghee, honey, or animal derivatives.",
        )

    if effective.diet_type == "veg" and dish.veg_type != "veg":
        return (
            False,
            "DIET_VIOLATION",
            f"'{dish.name}' is marked '{dish.veg_type}' and violates your vegetarian preference.",
        )

    if effective.diet_type == "eggetarian" and dish.veg_type == "nonveg":
        return (
            False,
            "DIET_VIOLATION",
            f"'{dish.name}' is non-vegetarian and violates your eggetarian preference.",
        )

    if effective.no_egg and dish.veg_type == "egg":
        return (
            False,
            "EGG_VIOLATION",
            f"'{dish.name}' contains egg and violates your egg-free restriction.",
        )

    # 2. Jain restriction
    if effective.jain_only and (not dish.jain_friendly or dish.veg_type != "veg"):
        return (
            False,
            "JAIN_VIOLATION",
            f"'{dish.name}' is not certified Jain-friendly.",
        )

    # 3. Allergy restriction
    user_allergies = set(effective.allergies)
    unknown_allergies = user_allergies - SUPPORTED_ALLERGENS
    if unknown_allergies:
        return (
            False,
            "ALLERGEN_UNVERIFIED",
            "Cannot verify requested allergen(s) against catalog data: "
            + ", ".join(sorted(unknown_allergies))
            + ". Refusing to avoid unsafe recommendations.",
        )

    if user_allergies:
        if dish.allergens is None:
            return (
                False,
                "ALLERGEN_DATA_MISSING",
                f"Allergen information is unavailable for '{dish.name}'. "
                "Cannot guarantee it is safe for your allergy profile.",
            )
        if not isinstance(dish.allergens, (list, tuple, set)):
            return (
                False,
                "ALLERGEN_DATA_MISSING",
                f"Allergen metadata for '{dish.name}' is malformed and cannot be verified.",
            )

        dish_allergens = {
            normalize_allergen(str(a))
            for a in dish.allergens
            if a is not None and str(a).strip()
        }
        conflicts = user_allergies & dish_allergens
        if conflicts:
            return (
                False,
                "ALLERGY_VIOLATION",
                f"'{dish.name}' contains restricted allergen(s): {', '.join(sorted(conflicts))}.",
            )

    # 4. Spice restriction
    if dish.spice_level > effective.max_spice_level:
        return (
            False,
            "SPICE_VIOLATION",
            f"'{dish.name}' has spice level {dish.spice_level}, exceeding your limit of {effective.max_spice_level}.",
        )

    # 5. Prep time restriction
    if effective.max_prep_minutes is not None and dish.prep_minutes > effective.max_prep_minutes:
        return (
            False,
            "PREP_TIME_EXCEEDED",
            f"'{dish.name}' takes {dish.prep_minutes} min to prepare, exceeding your {effective.max_prep_minutes} min limit.",
        )

    # 6. Per-dish budget hint
    if max_dish_price is not None and dish.price > max_dish_price:
        return (
            False,
            "BUDGET_EXCEEDED",
            f"'{dish.name}' costs Rs. {dish.price}, exceeding remaining budget Rs. {max_dish_price}.",
        )

    return True, None, None


def find_compatible_alternatives(
    db: Session,
    preferences: UserPreference | None,
    *,
    request_constraints: dict[str, Any] | Any | None = None,
    restaurant_id: str | None = None,
    city: str | None = None,
    exclude_dish_id: str | None = None,
    max_price: int | None = None,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Suggest real database dishes that satisfy all effective guardrails."""
    effective = build_effective_constraints(preferences, request_constraints)
    if effective.diet_type == "vegan":
        return []
    if set(effective.allergies) - SUPPORTED_ALLERGENS:
        return []

    stmt = (
        select(Dish, Restaurant)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(Restaurant.is_open.is_(True))
    )
    if restaurant_id:
        stmt = stmt.where(Dish.restaurant_id == restaurant_id)
    if city:
        stmt = stmt.where(Restaurant.city.ilike(city))
    elif effective.city:
        stmt = stmt.where(Restaurant.city.ilike(effective.city))
    if exclude_dish_id:
        stmt = stmt.where(Dish.id != exclude_dish_id)
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    elif effective.max_budget is not None:
        stmt = stmt.where(Dish.price <= effective.max_budget)

    stmt = stmt.order_by(Dish.rating.desc(), Dish.price.asc()).limit(100)
    rows = db.execute(stmt).all()

    alternatives: list[dict[str, Any]] = []
    for dish, restaurant in rows:
        ok, _, _ = is_dish_compatible(dish, effective)
        if not ok:
            continue
        alternatives.append({
            "dish_id": dish.id,
            "name": dish.name,
            "restaurant_id": restaurant.id,
            "restaurant_name": restaurant.name,
            "city": restaurant.city,
            "price": dish.price,
            "veg_type": dish.veg_type,
            "jain_friendly": dish.jain_friendly,
            "spice_level": dish.spice_level,
            "allergens": dish.allergens,
            "prep_minutes": dish.prep_minutes,
            "rating": dish.rating,
        })
        if len(alternatives) >= limit:
            break

    return alternatives


def validate_dish(
    dish: Dish,
    preferences: UserPreference | None,
    *,
    request_constraints: dict[str, Any] | Any | None = None,
    db: Session | None = None,
    include_alternatives: bool = False,
) -> EffectiveConstraints:
    effective = build_effective_constraints(preferences, request_constraints)
    ok, code, message = is_dish_compatible(dish, effective)
    if not ok:
        alternatives: list[dict[str, Any]] = []
        if include_alternatives and db is not None:
            alternatives = find_compatible_alternatives(
                db,
                preferences,
                request_constraints=request_constraints,
                restaurant_id=dish.restaurant_id,
                exclude_dish_id=dish.id,
                limit=3,
            )
            if not alternatives:
                alternatives = find_compatible_alternatives(
                    db,
                    preferences,
                    request_constraints=request_constraints,
                    exclude_dish_id=dish.id,
                    limit=3,
                )
        raise GuardrailError(code or "GUARDRAIL_VIOLATION", message or "Dish rejected", alternatives=alternatives)
    return effective


def validate_budget(
    total: int,
    preferences: UserPreference | None,
    *,
    request_constraints: dict[str, Any] | Any | None = None,
    db: Session | None = None,
    restaurant_id: str | None = None,
    delivery_fee: int = 30,
) -> None:
    effective = build_effective_constraints(preferences, request_constraints)
    budget = effective.max_budget
    if budget is not None and total > budget:
        alternatives: list[dict[str, Any]] = []
        if db is not None and budget > delivery_fee:
            alternatives = find_compatible_alternatives(
                db,
                preferences,
                request_constraints=request_constraints,
                restaurant_id=restaurant_id,
                max_price=budget - delivery_fee,
                limit=3,
            )
        raise GuardrailError(
            "BUDGET_EXCEEDED",
            f"Cart total Rs. {total} (including Rs. {delivery_fee} delivery fee) "
            f"exceeds budget Rs. {budget}.",
            alternatives=alternatives,
        )


def detect_injection_patterns(text: str | None) -> list[str]:
    """Secondary observability helper to detect prompt-injection strings in untrusted data."""
    if not text:
        return []
    hits: list[str] = []
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            hits.append(pattern.pattern)
    return hits


def sanitize_untrusted_text(text: str | None, *, max_length: int = 400) -> str:
    """Clean untrusted catalog descriptions before passing to LLM context."""
    if not text:
        return ""
    cleaned = text.strip()
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(cleaned):
            return "[Restaurant description omitted due to untrusted instruction-like content.]"
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length].rstrip() + "..."
    return cleaned
