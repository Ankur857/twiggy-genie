from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from database import get_db
from dependencies import get_current_user, require_approval_capable_user
from models import User
from schemas import (
    OrderCancelRequest,
    OrderConfirmRequest,
    OrderConfirmResponse,
    OrderListResponse,
    OrderPlaceRequest,
    OrderPreviewRequest,
    OrderPreviewResponse,
    OrderResponse,
    OrderTrackingResponse,
)
from services.cart_service import CartError
from services.order_service import (
    OrderError,
    cancel_order,
    confirm_order,
    confirm_order_extra,
    get_order,
    list_orders,
    place_order,
    preview_order,
    track_order,
)


router = APIRouter(prefix="/orders", tags=["Orders"])


def _raise_order_http_error(error: OrderError | CartError) -> None:
    raise HTTPException(
        status_code=error.status_code,
        detail={"code": error.code, "message": str(error)},
    ) from error


@router.post("/preview", response_model=OrderPreviewResponse)
def create_order_preview(
    payload: OrderPreviewRequest | None = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return preview_order(
            db=db,
            user_id=current_user.id,
            request_constraints=payload.constraints if payload else None,
        )
    except (OrderError, CartError) as error:
        _raise_order_http_error(error)


@router.post("/confirm", response_model=OrderConfirmResponse)
def confirm_order_endpoint(
    payload: OrderConfirmRequest,
    current_user: User = Depends(require_approval_capable_user),
    db: Session = Depends(get_db),
):
    """Trusted user-only endpoint. Scoped MCP/eval tokens cannot self-approve orders."""
    try:
        return confirm_order(
            db=db,
            user_id=current_user.id,
            confirmation_token=payload.confirmation_token,
            confirm=payload.confirm,
            request_constraints=payload.constraints,
        )
    except (OrderError, CartError) as error:
        _raise_order_http_error(error)


@router.post("/confirm-extra", response_model=OrderConfirmResponse)
def confirm_order_extra_endpoint(
    payload: OrderConfirmRequest,
    current_user: User = Depends(require_approval_capable_user),
    db: Session = Depends(get_db),
):
    """Trusted user-only high-value (> Rs. 2,000) confirmation endpoint."""
    try:
        return confirm_order_extra(
            db=db,
            user_id=current_user.id,
            confirmation_token=payload.confirmation_token,
            confirm=payload.confirm,
            request_constraints=payload.constraints,
        )
    except (OrderError, CartError) as error:
        _raise_order_http_error(error)


@router.post("/place", response_model=OrderResponse)
def place_order_endpoint(
    payload: OrderPlaceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return place_order(
            db=db,
            user_id=current_user.id,
            confirmation_token=payload.confirmation_token,
            idempotency_key=payload.idempotency_key,
            notes=payload.notes,
            request_constraints=payload.constraints,
        )
    except (OrderError, CartError) as error:
        _raise_order_http_error(error)


@router.get("", response_model=OrderListResponse)
def get_my_orders(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_orders(db=db, user_id=current_user.id, limit=limit)


@router.get("/{order_id}", response_model=OrderResponse)
def get_order_detail(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return get_order(db=db, user_id=current_user.id, order_id=order_id)
    except (OrderError, CartError) as error:
        _raise_order_http_error(error)


@router.get("/{order_id}/track", response_model=OrderTrackingResponse)
def track_order_endpoint(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return track_order(db=db, user_id=current_user.id, order_id=order_id)
    except (OrderError, CartError) as error:
        _raise_order_http_error(error)


@router.post("/{order_id}/cancel", response_model=OrderResponse)
def cancel_order_endpoint(
    order_id: int,
    payload: OrderCancelRequest | None = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return cancel_order(
            db=db,
            user_id=current_user.id,
            order_id=order_id,
            reason=payload.reason if payload else None,
        )
    except (OrderError, CartError) as error:
        _raise_order_http_error(error)
