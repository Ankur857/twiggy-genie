
from pydantic import BaseModel, ConfigDict
from datetime import datetime
from pydantic import EmailStr, Field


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