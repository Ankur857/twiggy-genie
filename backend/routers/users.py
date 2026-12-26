from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from dependencies import get_current_user
from models import User, UserPreference
from schemas import PreferenceResponse, PreferenceUpdate
from services.cart_service import lock_user


router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/preferences", response_model=PreferenceResponse)
def get_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    preferences = db.get(UserPreference, current_user.id)
    if preferences is None:
        return PreferenceResponse(user_id=current_user.id)
    return preferences


@router.put("/preferences", response_model=PreferenceResponse)
def update_preferences(
    payload: PreferenceUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update preferences while holding the user row lock so checkout/cart never race."""
    try:
        lock_user(db, current_user.id)
        values = payload.model_dump()
        preferences = db.get(UserPreference, current_user.id)
        if preferences is None:
            preferences = UserPreference(user_id=current_user.id, **values)
            db.add(preferences)
        else:
            for key, value in values.items():
                setattr(preferences, key, value)
        db.commit()
        db.refresh(preferences)
        return preferences
    except Exception:
        db.rollback()
        raise
