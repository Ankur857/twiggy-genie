from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from dependencies import get_current_user
from models import User
from schemas import AddCartItem, CartResponse, UpdateCartItem
from services.cart_service import (
    CartError,
    add_to_cart,
    clear_cart,
    remove_cart_item,
    update_cart_item,
    view_cart,
)


router = APIRouter(prefix="/cart", tags=["Cart"])


@router.get("", response_model=CartResponse)
def get_my_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return view_cart(db, current_user.id)


@router.post("/items", response_model=CartResponse)
def add_item(
    payload: AddCartItem,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return add_to_cart(
            db=db,
            user_id=current_user.id,
            dish_id=payload.dish_id,
            quantity=payload.quantity,
            request_constraints=payload.constraints,
        )
    except CartError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail={"code": error.code, "message": str(error)},
        ) from error


@router.patch("/items/{dish_id}", response_model=CartResponse)
def update_item(
    dish_id: str,
    payload: UpdateCartItem,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return update_cart_item(
            db=db,
            user_id=current_user.id,
            dish_id=dish_id,
            quantity=payload.quantity,
            request_constraints=payload.constraints,
        )
    except CartError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail={"code": error.code, "message": str(error)},
        ) from error


@router.delete("/items/{dish_id}", response_model=CartResponse)
def remove_item(
    dish_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return remove_cart_item(db, current_user.id, dish_id)
    except CartError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail={"code": error.code, "message": str(error)},
        ) from error


@router.delete("", response_model=CartResponse)
def delete_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return clear_cart(db, current_user.id)
    except CartError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail={"code": error.code, "message": str(error)},
        ) from error
