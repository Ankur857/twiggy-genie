from contextlib import asynccontextmanager
import logging
import time
import uuid

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from mcp_server import mcp_asgi_app, mcp_server
from routers.auth import router as auth_router
from routers.cart import router as cart_router
from routers.chat import router as chat_router
from routers.eval import router as eval_router
from routers.orders import router as orders_router
from routers.users import router as users_router
from schemas import (
    MenuResponse,
    RestaurantListResponse,
    RestaurantResponse,
    SUPPORTED_CITIES,
)
from services.guardrail_service import GuardrailError, SUPPORTED_ALLERGENS
from services.rate_limit import rate_limiter
from services.restaurant_service import (
    NotFoundError,
    get_restaurant_by_id,
    get_restaurant_menu as svc_get_restaurant_menu,
    search_restaurants as svc_search_restaurants,
)


logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("twiggy_genie")


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp_server.session_manager.run():
        logger.info("Twiggy Genie API and MCP server started (env=%s)", settings.ENVIRONMENT)
        yield
    logger.info("Twiggy Genie API stopped")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "AI-powered food ordering platform with deterministic guardrails, "
        "atomic order confirmation, LangGraph conversational agent, and "
        "authenticated Streamable HTTP MCP server at /mcp."
    ),
    lifespan=lifespan,
)


# ── Middleware: CORS, correlation IDs, security headers, rate limiting ──────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-Eval-Key", "Mcp-Session-Id"],
    expose_headers=["X-Request-ID", "Mcp-Session-Id"],
)


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = request_id
    start = time.perf_counter()

    # Route-level lightweight rate limiting
    if settings.RATE_LIMIT_ENABLED and request.url.path != "/health" and request.url.path != "/ready":
        client_ip = request.client.host if request.client else "unknown"
        path = request.url.path
        limit_max: int | None = None
        bucket_name = ""
        if path.startswith("/auth/") or path.startswith("/api/eval/"):
            limit_max = settings.RATE_LIMIT_AUTH_MAX
            bucket_name = "auth"
        elif path.startswith("/api/chat"):
            limit_max = settings.RATE_LIMIT_CHAT_MAX
            bucket_name = "chat"
        if limit_max is not None:
            allowed, retry_after = rate_limiter.allow(
                f"{bucket_name}:{client_ip}",
                limit_max,
                settings.RATE_LIMIT_WINDOW_SECONDS,
            )
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": {
                            "code": "RATE_LIMITED",
                            "message": "Too many requests. Please slow down and try again.",
                        }
                    },
                    headers={"Retry-After": str(retry_after), "X-Request-ID": request_id},
                )

    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    logger.info(
        "req_id=%s method=%s path=%s status=%s latency_ms=%s",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    return response


# ── Exception Handlers ──────────────────────────────────────────────────────
@app.exception_handler(GuardrailError)
async def guardrail_exception_handler(request: Request, exc: GuardrailError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.to_detail()},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    req_id = getattr(request.state, "request_id", "unknown")
    logger.exception("req_id=%s unhandled_error=%s", req_id, type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={
            "detail": {
                "code": "INTERNAL_SERVER_ERROR",
                "message": "An unexpected error occurred.",
                "request_id": req_id,
            }
        },
    )


# ── Health & Metadata ───────────────────────────────────────────────────────
@app.get("/")
def home():
    return {
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "message": "Welcome to Twiggy Genie",
        "mcp_endpoint": "/mcp",
        "docs": "/docs",
    }


@app.get("/health")
def health():
    return {"status": "healthy", "version": settings.APP_VERSION}


@app.get("/ready")
def readiness(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ready", "database": "connected"}
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "database": "unavailable"},
        )


@app.get("/api/meta")
def metadata():
    return {
        "cities": list(SUPPORTED_CITIES),
        "cuisines": [
            "Biryani",
            "Chinese",
            "Desserts",
            "Healthy",
            "North Indian",
            "Seafood",
            "South Indian",
            "Street Food",
        ],
        "supported_allergens": sorted(SUPPORTED_ALLERGENS),
        "delivery_fee": settings.DELIVERY_FEE,
        "high_value_threshold": settings.HIGH_VALUE_THRESHOLD,
        "preview_expiry_minutes": settings.PREVIEW_EXPIRY_MINUTES,
        "mcp_url": f"{settings.PUBLIC_API_URL.rstrip('/')}/mcp",
        "mcp_tools": [
            "search_restaurants",
            "get_menu",
            "add_to_cart",
            "view_cart",
            "preview_order",
            "place_order",
            "track_order",
            "cancel_order",
        ],
        "llm_provider": settings.resolved_llm_provider(),
    }


# ── Restaurant & Menu APIs ──────────────────────────────────────────────────
@app.get("/restaurants", response_model=RestaurantListResponse)
def get_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    q: str | None = Query(default=None, description="Search by restaurant name"),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_price_band: int | None = Query(default=None, ge=1, le=4),
    open_only: bool = True,
    veg_only: bool = False,
    jain_only: bool = False,
    max_budget: int | None = Query(default=None, gt=0),
    exclude_allergens: str | None = Query(
        default=None,
        description="Comma-separated allergens to exclude",
    ),
    limit: int = Query(default=20, ge=1, le=120),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    allergens = (
        [a.strip() for a in exclude_allergens.split(",") if a.strip()]
        if exclude_allergens
        else None
    )
    return svc_search_restaurants(
        db,
        city=city,
        cuisine=cuisine,
        name=q,
        min_rating=min_rating,
        max_price_band=max_price_band,
        open_only=open_only,
        veg_only=veg_only,
        jain_only=jain_only,
        max_budget=max_budget,
        exclude_allergens=allergens,
        limit=limit,
        offset=offset,
    )


@app.get("/restaurants/{restaurant_id}", response_model=RestaurantResponse)
def get_restaurant(restaurant_id: str, db: Session = Depends(get_db)):
    try:
        return get_restaurant_by_id(db, restaurant_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/restaurants/{restaurant_id}/menu", response_model=MenuResponse)
def get_menu(
    restaurant_id: str,
    veg_type: str | None = None,
    veg_only: bool = False,
    jain_only: bool = False,
    exclude_allergens: str | None = None,
    max_price: int | None = Query(default=None, gt=0),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    max_prep_minutes: int | None = Query(default=None, gt=0, le=180),
    q: str | None = Query(default=None, description="Search by dish name"),
    db: Session = Depends(get_db),
):
    allergens = (
        [a.strip() for a in exclude_allergens.split(",") if a.strip()]
        if exclude_allergens
        else None
    )
    try:
        return svc_get_restaurant_menu(
            db,
            restaurant_id=restaurant_id,
            veg_type=veg_type,
            veg_only=veg_only,
            jain_only=jain_only,
            exclude_allergens=allergens,
            max_price=max_price,
            max_spice=max_spice,
            max_prep_minutes=max_prep_minutes,
            name=q,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ── Routers ─────────────────────────────────────────────────────────────────
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(cart_router)
app.include_router(orders_router)
app.include_router(eval_router)
app.include_router(chat_router)

# ── Remote Streamable HTTP MCP Endpoint (/mcp, no 307 trailing-slash redirect)
class _ExactASGIRoute:
    def __init__(self, paths: set[str], asgi_app):
        self.paths = paths
        self.asgi_app = asgi_app

    def matches(self, scope):
        from starlette.routing import Match
        if scope["type"] == "http" and scope.get("path") in self.paths:
            return Match.FULL, {}
        return Match.NONE, {}

    async def handle(self, scope, receive, send):
        await self.asgi_app(scope, receive, send)


app.router.routes.append(_ExactASGIRoute({"/mcp", "/mcp/"}, mcp_asgi_app))
