
import jwt

from fastapi import Depends, HTTPException
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials
)

from sqlalchemy.orm import Session

from database import get_db
from models import User
from security import decode_access_token


bearer_scheme = HTTPBearer(
    auto_error=False
)


def get_current_user(

    credentials: HTTPAuthorizationCredentials | None
        = Depends(bearer_scheme),

    db: Session = Depends(get_db)

) -> User:

    credentials_error = HTTPException(
        status_code=401,
        detail="Invalid or expired access token",
        headers={
            "WWW-Authenticate": "Bearer"
        }
    )

    if credentials is None:
        raise credentials_error

    token = credentials.credentials

    try:
        user_id = decode_access_token(token)

    except jwt.InvalidTokenError:
        raise credentials_error

    user = db.get(User, user_id)

    if user is None:
        raise credentials_error

    if not user.is_active:
        raise HTTPException(
            status_code=403,
            detail="Account is inactive"
        )

    return user
