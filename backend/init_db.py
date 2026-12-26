"""Bootstrap helper for brand-new empty databases.

For existing databases, always use Alembic migrations:
    alembic upgrade head
"""

from database import engine, Base
from models import (  # noqa: F401
    Restaurant,
    Dish,
    User,
    UserPreference,
    Cart,
    CartItem,
    Order,
    OrderItem,
    OrderPreview,
    ChatSession,
    ChatMessage,
)


def init_db():
    Base.metadata.create_all(bind=engine)
    print("Database tables created successfully")


if __name__ == "__main__":
    init_db()
