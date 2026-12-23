
from fastapi import APIRouter, Depends

from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert

from database import get_db
from dependencies import get_current_user

from models import User, UserPreference

from schemas import (
    PreferenceUpdate,
    PreferenceResponse
)


router = APIRouter(
    prefix="/users",
    tags=["Users"]
)


@router.get(
    "/preferences",
    response_model=PreferenceResponse
)
def get_preferences(

    current_user: User = Depends(get_current_user),

    db: Session = Depends(get_db)

):

    preferences = db.get(
        UserPreference,
        current_user.id
    )

    if preferences is None:

        return PreferenceResponse(
            user_id=current_user.id
        )

    return preferences


@router.put(
    "/preferences",
    response_model=PreferenceResponse
)
def update_preferences(

    payload: PreferenceUpdate,

    current_user: User = Depends(get_current_user),

    db: Session = Depends(get_db)

):

    values = payload.model_dump()

    stmt = insert(UserPreference).values(
        user_id=current_user.id,
        **values
    )

    stmt = stmt.on_conflict_do_update(
        index_elements=[UserPreference.user_id],
        set_=values
    )

    db.execute(stmt)

    db.commit()

    return db.get(
        UserPreference,
        current_user.id
    )
