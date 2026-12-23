
from fastapi import (
    FastAPI,
    Depends,
    HTTPException,
    Query
)

from sqlalchemy import select, func
from sqlalchemy.orm import Session

from database import get_db
from models import Restaurant, Dish

from routers.auth import router as auth_router
from routers.users import router as users_router
from routers.cart import router as cart_router

from schemas import (
    RestaurantListResponse,
    MenuResponse
)


app = FastAPI(
    title="Twiggy Genie API",
    version="1.0.0"
)


@app.get("/")
def home():
    return {"message": "Welcome to Twiggy Genie"}


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get(
    "/restaurants",
    response_model=RestaurantListResponse
)
def get_restaurants(

    city: str | None = None,
    cuisine: str | None = None,

    min_rating: float | None = Query(
        default=None, ge=0, le=5
    ),

    open_only: bool = True,

    limit: int = Query(
        default=20, ge=1, le=100
    ),

    offset: int = Query(
        default=0, ge=0
    ),

    db: Session = Depends(get_db)

):

    stmt = select(Restaurant)

    if city:
        stmt = stmt.where(
            func.lower(Restaurant.city) == city.lower()
        )

    if cuisine:
        stmt = stmt.where(
            func.lower(Restaurant.cuisine) == cuisine.lower()
        )

    if min_rating is not None:
        stmt = stmt.where(
            Restaurant.rating >= min_rating
        )

    if open_only:
        stmt = stmt.where(
            Restaurant.is_open.is_(True)
        )

    total = db.scalar(
        select(func.count()).select_from(
            stmt.subquery()
        )
    )

    stmt = (
        stmt.order_by(Restaurant.id)
        .limit(limit)
        .offset(offset)
    )

    results = db.scalars(stmt).all()

    return {
        "count": len(results),
        "total": total,
        "limit": limit,
        "offset": offset,
        "restaurants": results
    }


@app.get(
    "/restaurants/{restaurant_id}/menu",
    response_model=MenuResponse
)
def get_menu(

    restaurant_id: str,
    db: Session = Depends(get_db)

):

    restaurant = db.get(
        Restaurant, restaurant_id
    )

    if restaurant is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    stmt = (
        select(Dish)
        .where(
            Dish.restaurant_id == restaurant_id
        )
        .order_by(Dish.id)
    )

    menu = db.scalars(stmt).all()

    return {
        "restaurant": restaurant.name,
        "count": len(menu),
        "menu": menu
    }


app.include_router(auth_router)
app.include_router(users_router)
app.include_router(cart_router)