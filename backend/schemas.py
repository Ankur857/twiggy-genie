
from pydantic import BaseModel, ConfigDict
from datetime import datetime
from pydantic import EmailStr, Field
from typing import Literal
from pydantic import field_validator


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

    restaurant: str
    count: int
    menu: list[DishResponse]

class UserRegister(BaseModel):

    name: str = Field(
        min_length=2,
        max_length=100
    )

    email: EmailStr

    password: str = Field(
        min_length=8,
        max_length=128
    )


class UserResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True
    )

    id: int
    name: str
    email: EmailStr
    is_active: bool
    created_at: datetime

class UserLogin(BaseModel):

    email: EmailStr

    password: str = Field(
        min_length=1,
        max_length=128
    )


class TokenResponse(BaseModel):

    access_token: str

    token_type: str = "bearer"



class PreferenceUpdate(BaseModel):

    diet_type: Literal[
        "any", "veg", "non_veg", "vegan"
    ] = "any"

    allergies: list[str] = Field(
        default_factory=list,
        max_length=30
    )

    jain_only: bool = False

    max_spice_level: int = Field(
        default=5,
        ge=0,
        le=5
    )

    preferred_city: Literal[
        "Bengaluru",
        "Mumbai",
        "Delhi",
        "Hyderabad",
        "Chennai",
        "Pune"
    ] | None = None

    default_budget: int | None = Field(
        default=None,
        gt=0
    )

    preferred_cuisine: str | None = Field(
        default=None,
        max_length=100
    )

    @field_validator("allergies")
    @classmethod
    def normalize_allergies(cls, values):

        return sorted({
            value.strip().lower()
            for value in values
            if value.strip()
        })


class PreferenceResponse(PreferenceUpdate):

    model_config = ConfigDict(
        from_attributes=True
    )

    user_id: int


class AddCartItem(BaseModel):

    dish_id: str = Field(
        min_length=1,
        max_length=10
    )

    quantity: int = Field(
        default=1,
        ge=1,
        le=20
    )


class CartItemResponse(BaseModel):

    dish_id: str
    dish_name: str
    restaurant_id: str

    quantity: int
    unit_price: int
    item_total: int


class CartResponse(BaseModel):

    cart_id: int | None = None

    items: list[CartItemResponse]

    total_items: int
    subtotal: int
    delivery_fee: int
    total: int
