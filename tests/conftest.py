"""Isolated pytest fixtures for Twiggy Genie.

Uses TEST_DATABASE_URL if provided, otherwise uses a dedicated temporary SQLite
database file seeded with the official Twiggy Genie v1 dataset (120 restaurants,
3,000 dishes). Never modifies or drops the development/production database.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
DATA_DIR = REPO_ROOT / "data" / "twiggy_genie_v1"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Configure isolated test environment BEFORE importing backend modules
_TEST_TMP_DIR = tempfile.TemporaryDirectory(prefix="twiggy_test_")
_TEST_DB_PATH = Path(_TEST_TMP_DIR.name) / "twiggy_genie_test.db"
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    f"sqlite:///{_TEST_DB_PATH.as_posix()}",
)
TEST_JWT_SECRET = "test-secret-key-for-twiggy-genie-pytest-suite-min-32-chars!"

os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["JWT_SECRET_KEY"] = TEST_JWT_SECRET
os.environ["ENVIRONMENT"] = "test"
os.environ["EVAL_AUTH_ENABLED"] = "true"
os.environ["EVAL_API_KEY"] = ""
os.environ["EVAL_ALLOW_UNAUTHENTICATED_LOCAL"] = "true"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["LLM_PROVIDER"] = "none"

# Ensure backend modules pick up test settings cleanly
import config  # noqa: E402
config.get_settings.cache_clear()
config.settings = config.get_settings()

import database  # noqa: E402
import models  # noqa: E402
import security  # noqa: E402
import mcp_server  # noqa: E402
import main  # noqa: E402
from services.rate_limit import rate_limiter  # noqa: E402


# Rebuild isolated engine & SessionLocal
_engine_kwargs = {}
if TEST_DATABASE_URL.startswith("sqlite"):
    _engine_kwargs["connect_args"] = {"check_same_thread": False}

test_engine = create_engine(TEST_DATABASE_URL, **_engine_kwargs)
if TEST_DATABASE_URL.startswith("sqlite"):
    @event.listens_for(test_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

TestSessionLocal = sessionmaker(
    bind=test_engine,
    autoflush=False,
    expire_on_commit=False,
)

# Route all backend modules & MCP server to the isolated test DB
database.engine = test_engine
database.SessionLocal = TestSessionLocal
mcp_server.SessionLocal = TestSessionLocal
security.SECRET_KEY = TEST_JWT_SECRET


def _override_get_db():
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


main.app.dependency_overrides[database.get_db] = _override_get_db


def _seed_official_dataset() -> None:
    restaurants = json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))
    with TestSessionLocal() as db:
        if db.query(models.Restaurant).count() == 0:
            db.add_all([models.Restaurant(**r) for r in restaurants])
            db.flush()
        if db.query(models.Dish).count() == 0:
            db.add_all([models.Dish(**d) for d in dishes])
        db.commit()


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    models.Base.metadata.create_all(bind=test_engine)
    _seed_official_dataset()
    yield
    test_engine.dispose()
    _TEST_TMP_DIR.cleanup()


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    rate_limiter.reset()
    yield


@pytest.fixture(scope="session")
def client():
    with TestClient(main.app) as c:
        yield c


@pytest.fixture()
def db_session():
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


def register_and_login(client: TestClient, email: str, password: str = "StrongPass123!", name: str = "Test User") -> tuple[dict, str, dict[str, str]]:
    """Register (if new) and log in a user, returning (user_json, token, auth_headers)."""
    r_reg = client.post("/auth/register", json={"name": name, "email": email, "password": password})
    if r_reg.status_code == 201:
        user_json = r_reg.json()
    else:
        user_json = {}
    r_login = client.post("/auth/login", json={"email": email, "password": password})
    assert r_login.status_code == 200, r_login.text
    token = r_login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    if not user_json:
        user_json = client.get("/auth/me", headers=headers).json()
    return user_json, token, headers
