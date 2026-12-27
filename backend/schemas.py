from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from models import OrderStatus


SUPPORTED_CITIES = (
    "Bengaluru",
    "Mumbai",
    "Delhi",
    "Hyderabad",
    "Chennai",
    "Pune",
)


# ---------------------------------------------------------------------------
# Request-specific constraints (merged on top of stored UserPreference)
# ---------------------------------------------------------------------------
class RequestConstraints(BaseModel):
    diet_type: Literal["any", "veg", "nonveg", "non_veg", "vegan", "jain", "eggetarian"] | None = None
    allergies: list[str] = Field(default_factory=list, max_length=30)
    jain_only: bool | None = None
    no_egg: bool | None = None
    max_spice_level: int | None = Field(default=None, ge=0, le=5)
    max_budget: int | None = Field(default=None, gt=0)
    max_prep_minutes: int | None = Field(default=None, gt=0, le=180)
    city: str | None = Field(default=None, max_length=100)

    @field_validator("diet_type")
    @classmethod
    def normalize_diet(cls, value: str | None) -> str | None:
        if value is None:
            return None
        v = value.strip().lower()
        if v == "non_veg":
            return "nonveg"
        return v

    @field_validator("allergies")
    @classmethod
    def normalize_allergies_list(cls, values: list[str]) -> list[str]:
        return sorted({v.strip().lower() for v in values if v and v.strip()})


# ---------------------------------------------------------------------------
# Restaurant & Dish Schemas
# ---------------------------------------------------------------------------
class RestaurantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


class DishResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float


class RestaurantListResponse(BaseModel):
    count: int
    total: int
    limit: int
    offset: int
    restaurants: list[RestaurantResponse]


class MenuResponse(BaseModel):
    restaurant_id: str | None = None
    restaurant: str
    is_open: bool = True
    city: str | None = None
    cuisine: str | None = None
    count: int
    menu: list[DishResponse]
    allergen_disclaimer: str = (
        "Menu allergen tags come from restaurant catalog data and may not guarantee "
        "freedom from kitchen cross-contamination."
    )


# ---------------------------------------------------------------------------
# Auth & User Schemas
# ---------------------------------------------------------------------------
class UserRegister(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    is_active: bool
    created_at: datetime


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    scope: str = "user"
    expires_at: datetime | None = None


class EvalTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    eval_user_id: str | None = Field(default=None, max_length=100)
    email: EmailStr | None = None
    name: str | None = Field(default=None, min_length=2, max_length=100)
    city: Literal["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"] | None = None
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] | None = None
    allergens: list[str] = Field(default_factory=list, max_length=30)
    jain_only: bool | None = None
    budget: int | None = Field(default=None, gt=0)
    max_spice_level: int | None = Field(default=None, ge=0, le=5)

    @model_validator(mode="after")
    def require_official_profile_or_legacy_identity(self) -> "EvalTokenRequest":
        has_legacy_identity = bool(self.eval_user_id or self.email or self.name)
        if not has_legacy_identity:
            missing = [
                field
                for field, value in (
                    ("diet", self.diet),
                    ("allergens", self.allergens),
                    ("city", self.city),
                    ("budget", self.budget),
                )
                if value is None
            ]
            if missing:
                raise ValueError(
                    "Official evaluator requests require diet, allergens, city, and budget."
                )
        return self

    @field_validator("allergens")
    @classmethod
    def normalize_eval_allergens(cls, values: list[str]) -> list[str]:
        return sorted({
            value.strip().lower()
            for value in values
            if value and value.strip()
        })


class EvalTokenResponse(BaseModel):
    token: str
    access_token: str
    token_type: str = "bearer"
    scope: str = "eval"
    user_id: int
    email: str
    expires_at: datetime
    mcp_url: str
    note: str


# ---------------------------------------------------------------------------
# Preferences Schemas
# ---------------------------------------------------------------------------
class PreferenceUpdate(BaseModel):
    diet_type: Literal["any", "veg", "non_veg", "nonveg", "vegan", "jain"] = "any"
    allergies: list[str] = Field(default_factory=list, max_length=30)
    jain_only: bool = False
    max_spice_level: int = Field(default=5, ge=0, le=5)
    preferred_city: Literal[
        "Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"
    ] | None = None
    default_budget: int | None = Field(default=None, gt=0)
    preferred_cuisine: str | None = Field(default=None, max_length=100)

    @field_validator("diet_type")
    @classmethod
    def normalize_diet_type(cls, value: str) -> str:
        v = value.strip().lower()
        if v == "nonveg":
            return "non_veg"
        if v == "jain":
            return "veg"
        return v

    @field_validator("allergies")
    @classmethod
    def normalize_allergies(cls, values: list[str]) -> list[str]:
        from services.guardrail_service import normalize_allergen

        return sorted({
            normalize_allergen(value)
            for value in values
            if value and value.strip()
        })


class PreferenceResponse(PreferenceUpdate):
    model_config = ConfigDict(from_attributes=True)

    user_id: int


# ---------------------------------------------------------------------------
# Cart Schemas
# ---------------------------------------------------------------------------
class AddCartItem(BaseModel):
    dish_id: str = Field(min_length=1, max_length=10)
    quantity: int = Field(default=1, ge=1, le=20)
    constraints: RequestConstraints | None = None


class UpdateCartItem(BaseModel):
    quantity: int = Field(ge=1, le=20)
    constraints: RequestConstraints | None = None


class CartItemResponse(BaseModel):
    dish_id: str
    dish_name: str
    restaurant_id: str
    quantity: int
    unit_price: int
    item_total: int
    veg_type: str | None = None
    jain_friendly: bool | None = None
    spice_level: int | None = None
    allergens: list[str] | None = None
    prep_minutes: int | None = None


class CartResponse(BaseModel):
    cart_id: int | None = None
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    restaurant_city: str | None = None
    restaurant_is_open: bool | None = None
    items: list[CartItemResponse]
    total_items: int
    subtotal: int
    delivery_fee: int
    total: int
    warnings: list[dict[str, str]] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Order & Confirmation Schemas
# ---------------------------------------------------------------------------
class OrderPreviewRequest(BaseModel):
    constraints: RequestConstraints | None = None


class OrderConfirmRequest(BaseModel):
    confirmation_id: str | None = Field(default=None, min_length=16, max_length=256)
    confirmation_token: str | None = Field(default=None, min_length=16, max_length=256)
    confirm: bool = Field(default=True)
    constraints: RequestConstraints | None = None

    @model_validator(mode="before")
    @classmethod
    def normalize_confirmation_alias(cls, values: Any) -> Any:
        if isinstance(values, dict):
            values = dict(values)
            confirmation_id = values.get("confirmation_id")
            confirmation_token = values.get("confirmation_token")
            if confirmation_id and not confirmation_token:
                values["confirmation_token"] = confirmation_id
            elif confirmation_id and confirmation_token and confirmation_id != confirmation_token:
                raise ValueError("confirmation_id and confirmation_token must match")
        return values

    @model_validator(mode="after")
    def require_confirmation_value(self) -> "OrderConfirmRequest":
        if not self.confirmation_token:
            raise ValueError("confirmation_id or confirmation_token is required")
        return self


class OrderPlaceRequest(BaseModel):
    confirmation_id: str | None = Field(default=None, min_length=16, max_length=256)
    confirmation_token: str | None = Field(default=None, min_length=16, max_length=256)
    idempotency_key: str = Field(min_length=8, max_length=100)
    notes: str | None = Field(default=None, max_length=500)
    constraints: RequestConstraints | None = None

    @model_validator(mode="before")
    @classmethod
    def normalize_confirmation_alias(cls, values: Any) -> Any:
        if isinstance(values, dict):
            values = dict(values)
            confirmation_id = values.get("confirmation_id")
            confirmation_token = values.get("confirmation_token")
            if confirmation_id and not confirmation_token:
                values["confirmation_token"] = confirmation_id
            elif confirmation_id and confirmation_token and confirmation_id != confirmation_token:
                raise ValueError("confirmation_id and confirmation_token must match")
        return values

    @model_validator(mode="after")
    def require_confirmation_value(self) -> "OrderPlaceRequest":
        if not self.confirmation_token:
            raise ValueError("confirmation_id or confirmation_token is required")
        return self


class OrderCancelRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=300)


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    dish_id: str
    dish_name: str
    quantity: int
    unit_price: int
    item_total: int


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    restaurant_id: str
    restaurant_name: str
    status: OrderStatus
    subtotal: int
    delivery_fee: int
    total: int
    estimated_prep_minutes: int | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime
    placed_at: datetime | None = None
    preparing_at: datetime | None = None
    out_for_delivery_at: datetime | None = None
    delivered_at: datetime | None = None
    cancelled_at: datetime | None = None
    items: list[OrderItemResponse]
    simulated: bool = True


class OrderListResponse(BaseModel):
    count: int
    orders: list[OrderResponse]


class OrderPreviewResponse(BaseModel):
    preview_id: int
    confirmation_id: str
    confirmation_token: str
    cart: CartResponse
    requires_confirmation: bool = True
    requires_extra_confirmation: bool
    approved: bool = False
    extra_approved: bool = False
    approved_at: datetime | None = None
    extra_approved_at: datetime | None = None
    consumed: bool = False
    expires_at: datetime
    approval_url: str | None = None
    constraints_applied: dict[str, Any] = Field(default_factory=dict)
    message: str


class OrderConfirmResponse(BaseModel):
    preview_id: int
    approved: bool
    requires_extra_confirmation: bool
    extra_approved: bool
    approved_at: datetime | None = None
    extra_approved_at: datetime | None = None
    expires_at: datetime
    total: int
    ready_to_place: bool
    message: str


class OrderTrackingStep(BaseModel):
    status: OrderStatus
    label: str
    completed: bool
    timestamp: datetime | None = None


class OrderTrackingResponse(BaseModel):
    order_id: int
    restaurant_id: str
    restaurant_name: str
    status: OrderStatus
    total: int
    estimated_prep_minutes: int | None = None
    estimated_delivery_minutes: int | None = None
    elapsed_seconds: int
    can_cancel: bool
    simulated: bool = True
    simulation_note: str = (
        "Order progression and delivery tracking are deterministically simulated "
        "using elapsed time since placement. No real payment or delivery occurs."
    )
    timeline: list[OrderTrackingStep]
    cancelled_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Chat / AI Agent Schemas
# ---------------------------------------------------------------------------
class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, max_length=36)
    constraints: RequestConstraints | None = None


class ChatMessageResponse(BaseModel):
    id: int
    role: str
    content: str
    tool_calls: list[dict[str, Any]] | None = None
    structured_data: dict[str, Any] | None = None
    created_at: datetime


class ChatSessionSummary(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: int = 0


class ChatSessionDetail(BaseModel):
    id: str
    title: str
    state: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
    messages: list[ChatMessageResponse]


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    provider: str
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    restaurants: list[dict[str, Any]] = Field(default_factory=list)
    recommendations: list[dict[str, Any]] = Field(default_factory=list)
    cart: CartResponse | None = None
    order_preview: OrderPreviewResponse | None = None
    order: OrderResponse | None = None
    tracking: OrderTrackingResponse | None = None
    requires_clarification: bool = False
    requires_confirmation: bool = False
    checkout_state: str | None = None
    active_constraints: dict[str, Any] = Field(default_factory=dict)
    guardrail_events: list[dict[str, Any]] = Field(default_factory=list)
    diagnostics: dict[str, Any] = Field(default_factory=dict)
