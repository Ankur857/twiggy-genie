from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from dependencies import get_current_user, require_approval_capable_user
from models import User
from schemas import TokenResponse, UserLogin, UserRegister, UserResponse
from security import (
    create_access_token,
    create_mcp_token,
    decode_token_claims,
    hash_password,
    verify_password,
)


router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    existing_user = db.scalar(select(User).where(User.email == email))
    if existing_user:
        raise HTTPException(status_code=409, detail="Email already registered")

    user = User(
        name=payload.name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        is_eval=False,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Unable to register with this email") from exc

    db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is inactive")

    access_token = create_access_token(user.id)
    claims = decode_token_claims(access_token)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "scope": claims.scope,
        "expires_at": claims.expires_at,
    }


@router.post("/mcp-token", response_model=TokenResponse)
def issue_mcp_token(
    current_user: User = Depends(require_approval_capable_user),
):
    """Issue a scoped MCP Bearer token for external AI clients (Claude, inspectors).

    This token can discover restaurants, read menus, manage the user's cart,
    preview orders, place ALREADY-APPROVED orders, track and cancel orders.
    It CANNOT self-approve orders via /orders/confirm or /orders/confirm-extra.
    """
    token = create_mcp_token(current_user.id)
    claims = decode_token_claims(token)
    return {
        "access_token": token,
        "token_type": "bearer",
        "scope": claims.scope,
        "expires_at": claims.expires_at,
    }


@router.get("/me", response_model=UserResponse)
def get_my_profile(current_user: User = Depends(get_current_user)):
    return current_user
