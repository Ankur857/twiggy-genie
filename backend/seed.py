
from sqlalchemy import select, func
from database import SessionLocal
from models import Restaurant, Dish
from data_loader import restaurants, dishes


def seed_database():

    db = SessionLocal()

    try:

        existing_restaurants = set(
            db.scalars(select(Restaurant.id)).all()
        )

        existing_dishes = set(
            db.scalars(select(Dish.id)).all()
        )

        restaurant_objects = [
            Restaurant(**restaurant)
            for restaurant in restaurants
            if restaurant["id"] not in existing_restaurants
        ]

        db.add_all(restaurant_objects)
        db.flush()

        dish_objects = [
            Dish(**dish)
            for dish in dishes
            if dish["id"] not in existing_dishes
        ]

        db.add_all(dish_objects)

        db.commit()

        restaurant_count = db.scalar(
            select(func.count()).select_from(Restaurant)
        )

        dish_count = db.scalar(
            select(func.count()).select_from(Dish)
        )

        print("New restaurants:", len(restaurant_objects))
        print("New dishes:", len(dish_objects))

        print("Total restaurants:", restaurant_count)
        print("Total dishes:", dish_count)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
