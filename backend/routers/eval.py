"""Public evaluation-token issuer for fresh, isolated synthetic accounts.

The official request contract is diet/allergens/city/budget. The endpoint
does not require a custom secret header. Each request creates a fresh
@eval.twiggy.local user and a short-lived scope="eval" token.
"""

import secrets

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from dependencies import get_current_user, get_token_claims
from models import User, UserPreference
from schemas import (
    EvalTokenRequest,
    EvalTokenResponse,
    OrderConfirmRequest,
    OrderConfirmResponse,
    SUPPORTED_CITIES,
)
from security import (
    SCOPE_EVAL,
    TokenClaims,
    create_eval_token,
    decode_token_claims,
    hash_password,
)
from services.cart_service import CartError
from services.guardrail_service import normalize_allergen
from services.order_service import (
    OrderError,
    confirm_order,
    confirm_order_extra,
)


router = APIRouter(prefix="/api/eval", tags=["Evaluation"])

def _verify_eval_access() -> None:
    if not settings.EVAL_AUTH_ENABLED:
        raise HTTPException(
            status_code=403,
            detail={"code": "EVAL_AUTH_DISABLED", "message": "Evaluation token endpoint is disabled."},
        )

def _fresh_eval_identity() -> tuple[str, str]:
    random_id = secrets.token_hex(12)
    return f"eval-{random_id}@eval.twiggy.local", f"Eval User {random_id[:6]}"


def _require_eval_user(
    claims: TokenClaims = Depends(get_token_claims),
    current_user: User = Depends(get_current_user),
) -> User:
    if claims.scope != SCOPE_EVAL or not claims.is_eval or not current_user.is_eval:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "EVAL_APPROVAL_SCOPE_REQUIRED",
                "message": "Explicit evaluation confirmation requires a fresh evaluation token.",
            },
        )
    return current_user


def _raise_order_http_error(error: OrderError | CartError) -> None:
    raise HTTPException(
        status_code=error.status_code,
        detail={"code": error.code, "message": str(error)},
    ) from error


@router.post("/token", response_model=EvalTokenResponse)
def issue_eval_token(
    payload: EvalTokenRequest | None = Body(default=None),
    db: Session = Depends(get_db),
):
    _verify_eval_access()
    req = payload
    if req is None:
        raise HTTPException(
            status_code=422,
            detail={"code": "INVALID_EVAL_PROFILE", "message": "An evaluation profile is required."},
        )

    email, display_name = _fresh_eval_identity()
    user = User(
        name=display_name,
        email=email,
        password_hash=hash_password(secrets.token_urlsafe(32)),
        is_active=True,
        is_eval=True,
    )
    db.add(user)
    db.flush()

    # Apply optional requested eval profile preferences
    if any(
        x is not None
        for x in (req.city, req.diet, req.jain_only, req.budget, req.max_spice_level)
    ) or req.allergens:
        diet_raw = (req.diet or "veg").strip().lower()
        jain_flag = bool(req.jain_only) or diet_raw == "jain"
        if diet_raw == "nonveg":
            diet_norm = "non_veg"
        elif diet_raw == "jain":
            diet_norm = "veg"
        elif diet_raw in {"veg", "eggetarian", "non_veg"}:
            diet_norm = diet_raw
        else:
            raise HTTPException(
                status_code=422,
                detail={"code": "INVALID_DIET", "message": "Unsupported evaluation diet."},
            )

        pref_city = None
        if req.city:
            match = next((c for c in SUPPORTED_CITIES if c.lower() == req.city.strip().lower()), None)
            pref_city = match

        allergies = sorted({
            normalize_allergen(a)
            for a in req.allergens
            if a and a.strip()
        })

        pref = db.get(UserPreference, user.id)
        if pref is None:
            pref = UserPreference(
                user_id=user.id,
                diet_type=diet_norm,
                allergies=allergies,
                jain_only=jain_flag,
                max_spice_level=req.max_spice_level if req.max_spice_level is not None else 5,
                preferred_city=pref_city,
                default_budget=req.budget,
            )
            db.add(pref)
        else:
            pref.diet_type = diet_norm
            pref.allergies = allergies
            pref.jain_only = jain_flag
            if req.max_spice_level is not None:
                pref.max_spice_level = req.max_spice_level
            if pref_city is not None:
                pref.preferred_city = pref_city
            if req.budget is not None:
                pref.default_budget = req.budget

    db.commit()
    db.refresh(user)

    token = create_eval_token(user.id, expires_minutes=15)
    claims = decode_token_claims(token)
    mcp_url = f"{settings.PUBLIC_API_URL.rstrip('/')}/mcp"

    return EvalTokenResponse(
        token=token,
        access_token=token,
        token_type="bearer",
        scope=claims.scope,
        user_id=user.id,
        email=user.email,
        expires_at=claims.expires_at,
        mcp_url=mcp_url,
        note=(
            "Scoped evaluation token for isolated test user. Compatible with /mcp and REST "
            "ordering APIs. Use /api/eval/confirm for explicit confirmation and "
            "/api/eval/confirm-extra for high-value confirmation."
        ),
    )


@router.post("/confirm", response_model=OrderConfirmResponse)
def confirm_eval_order(
    payload: OrderConfirmRequest,
    current_user: User = Depends(_require_eval_user),
    db: Session = Depends(get_db),
):
    """Explicitly confirm an evaluation account's own preview."""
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
def confirm_eval_order_extra(
    payload: OrderConfirmRequest,
    current_user: User = Depends(_require_eval_user),
    db: Session = Depends(get_db),
):
    """Explicitly complete the extra confirmation for an evaluation order."""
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
