
from fastapi import (
    APIRouter,
    Depends,
    HTTPException
)

from sqlalchemy.orm import Session

from database import get_db
from dependencies import get_current_user

from models import User

from schemas import (
    AddCartItem,
    CartResponse
)

from services.cart_service import (
    add_to_cart,
    view_cart,
    CartError
)


router = APIRouter(
    prefix="/cart",
    tags=["Cart"]
)


@router.get(
    "",
    response_model=CartResponse
)
def get_my_cart(

    current_user: User = Depends(get_current_user),

    db: Session = Depends(get_db)

):

    return view_cart(
        db,
        current_user.id
    )


@router.post(
    "/items",
    response_model=CartResponse
)
def add_item(

    payload: AddCartItem,

    current_user: User = Depends(get_current_user),

    db: Session = Depends(get_db)

):

    try:

        return add_to_cart(
            db=db,
            user_id=current_user.id,
            dish_id=payload.dish_id,
            quantity=payload.quantity
        )

    except CartError as error:

        raise HTTPException(
            status_code=error.status_code,
            detail=str(error)
        )
