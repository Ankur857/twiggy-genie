import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from database import get_db
from models import User
from security import TokenClaims, decode_token_claims


bearer_scheme = HTTPBearer(auto_error=False)


def get_token_claims(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> TokenClaims:
    credentials_error = HTTPException(
        status_code=401,
        detail="Invalid or expired access token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or not credentials.credentials:
        raise credentials_error
    try:
        return decode_token_claims(credentials.credentials)
    except jwt.InvalidTokenError as exc:
        raise credentials_error from exc


def get_current_user(
    claims: TokenClaims = Depends(get_token_claims),
    db: Session = Depends(get_db),
) -> User:
    user = db.get(User, claims.user_id)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=403,
            detail="Account is inactive",
        )
    return user


def require_approval_capable_user(
    claims: TokenClaims = Depends(get_token_claims),
    current_user: User = Depends(get_current_user),
) -> User:
    """Enforces that order approval endpoints cannot be invoked by scoped MCP/eval tokens."""
    if not claims.can_approve_orders:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "APPROVAL_SCOPE_REQUIRED",
                "message": (
                    "Order approval requires a trusted interactive user session. "
                    "MCP/agent/eval tokens cannot self-approve orders."
                ),
            },
        )
    return current_user
