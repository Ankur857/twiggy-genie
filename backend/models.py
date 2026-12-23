
from sqlalchemy import (
    String,
    Integer,
    Float,
    Boolean,
    Text,
    ForeignKey,
    JSON
)

from datetime import datetime, timezone
from sqlalchemy import DateTime

from sqlalchemy.orm import Mapped, mapped_column, relationship
from database import Base
from sqlalchemy import UniqueConstraint, CheckConstraint


class Restaurant(Base):

    __tablename__ = "restaurants"

    id: Mapped[str] = mapped_column(
        String(10), primary_key=True
    )

    name: Mapped[str] = mapped_column(String(200))
    city: Mapped[str] = mapped_column(String(100), index=True)
    cuisine: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)

    lat: Mapped[float] = mapped_column(Float)
    lng: Mapped[float] = mapped_column(Float)

    rating: Mapped[float] = mapped_column(Float)
    open_hours: Mapped[str] = mapped_column(String(50))
    is_open: Mapped[bool] = mapped_column(Boolean)
    price_band: Mapped[int] = mapped_column(Integer)

    dishes: Mapped[list["Dish"]] = relationship(
        back_populates="restaurant"
    )


class Cart(Base):

    __tablename__ = "carts"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    items: Mapped[list["CartItem"]] = relationship(
        back_populates="cart",
        cascade="all, delete-orphan"
    )


class CartItem(Base):

    __tablename__ = "cart_items"

    __table_args__ = (
        UniqueConstraint(
            "cart_id",
            "dish_id",
            name="uq_cart_dish"
        ),
        CheckConstraint(
            "quantity >= 1 AND quantity <= 20",
            name="ck_cart_quantity"
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    cart_id: Mapped[int] = mapped_column(
        ForeignKey("carts.id", ondelete="CASCADE")
    )

    dish_id: Mapped[str] = mapped_column(
        ForeignKey("dishes.id")
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        default=1
    )

    cart: Mapped["Cart"] = relationship(
        back_populates="items"
    )

    dish: Mapped["Dish"] = relationship()


class Dish(Base):

    __tablename__ = "dishes"

    id: Mapped[str] = mapped_column(
        String(10), primary_key=True
    )

    restaurant_id: Mapped[str] = mapped_column(
        ForeignKey("restaurants.id"),
        index=True
    )

    name: Mapped[str] = mapped_column(String(200))
    veg_type: Mapped[str] = mapped_column(String(50))
    jain_friendly: Mapped[bool] = mapped_column(Boolean)
    spice_level: Mapped[int] = mapped_column(Integer)

    allergens: Mapped[list[str]] = mapped_column(JSON)

    price: Mapped[int] = mapped_column(Integer)
    prep_minutes: Mapped[int] = mapped_column(Integer)
    rating: Mapped[float] = mapped_column(Float)

    restaurant: Mapped["Restaurant"] = relationship(
        back_populates="dishes"
    )


class User(Base):

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    name: Mapped[str] = mapped_column(
        String(100)
    )

    email: Mapped[str] = mapped_column(
        String(254),
        unique=True
    )

    password_hash: Mapped[str] = mapped_column(
        String(255)
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc)
    )

    preferences: Mapped["UserPreference | None"] = relationship(
    back_populates="user",
    uselist=False,
    cascade="all, delete-orphan"
    )


class UserPreference(Base):

    __tablename__ = "user_preferences"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True
    )

    diet_type: Mapped[str] = mapped_column(
        String(30),
        default="any"
    )

    allergies: Mapped[list[str]] = mapped_column(
        JSON,
        default=list
    )

    jain_only: Mapped[bool] = mapped_column(
        Boolean,
        default=False
    )

    max_spice_level: Mapped[int] = mapped_column(
        Integer,
        default=5
    )

    preferred_city: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    default_budget: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    preferred_cuisine: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    user: Mapped["User"] = relationship(
        back_populates="preferences"
    )
