from data_loader import restaurants,dishes
from fastapi import FastAPI

app = FastAPI(
    title="Twiggy Genie API",
    version="1.0.0"
)


@app.get("/")
def home():
    return {
        "message": "Welcome to Twiggy Genie"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "twiggy-backend"
    }


    
@app.get("/restaurants")
def get_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = None,
    open_only: bool = True
):
    results = restaurants.copy()

    if city:
        results = [
            r for r in results
            if r["city"].lower() == city.lower()
        ]

    if cuisine:
        results = [
            r for r in results
            if r["cuisine"].lower() == cuisine.lower()
        ]

    if min_rating is not None:
        results = [
            r for r in results
            if r["rating"] >= min_rating
        ]

    if open_only:
        results = [
            r for r in results
            if r["is_open"]
        ]

    return {
        "count": len(results),
        "restaurants": results
    }

@app.get("/restaurants/{restaurant_id}/menu")
def get_menu(restaurant_id: str):

    restaurant = next(
        (r for r in restaurants
         if r["id"] == restaurant_id),
        None
    )

    if restaurant is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    menu = [
        dish for dish in dishes
        if dish["restaurant_id"] == restaurant_id
    ]

    return {
        "restaurant": restaurant["name"],
        "count": len(menu),
        "menu": menu
    }