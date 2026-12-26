"""Evaluation authentication endpoint: POST /api/eval/token.

Assumption Note:
No official competition brief specifying the exact request/response schema for
POST /api/eval/token was present in the repository. This implementation provides
a configurable, isolated evaluation token issuer with strict safety boundaries:
- Disabled if EVAL_AUTH_ENABLED=false.
- Requires X-Eval-Key header matching EVAL_API_KEY in production (and whenever
  EVAL_API_KEY is configured).
- In local development/test only, allows unauthenticated calls only if
  EVAL_ALLOW_UNAUTHENTICATED_LOCAL=true AND EVAL_API_KEY is empty.
- Issues scoped JWTs (scope="eval", is_eval=true) compatible with /mcp and
  REST commerce endpoints, while preventing self-approval of orders via
  /orders/confirm or /orders/confirm-extra.
- Creates isolated per-evaluator user records (@eval.twiggy.local) with
  random unusable Argon2 password hashes.
"""

import hashlib
import hmac
import re
import secrets

from fastapi import APIRouter, Body, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from models import User, UserPreference
from schemas import EvalTokenRequest, EvalTokenResponse, SUPPORTED_CITIES
from security import create_eval_token, decode_token_claims, hash_password
from services.guardrail_service import normalize_allergen


router = APIRouter(prefix="/api/eval", tags=["Evaluation"])

_SAFE_ID_RE = re.compile(r"[^a-z0-9._-]+")


def _verify_eval_access(x_eval_key: str | None) -> None:
    if not settings.EVAL_AUTH_ENABLED:
        raise HTTPException(
            status_code=403,
            detail={"code": "EVAL_AUTH_DISABLED", "message": "Evaluation token endpoint is disabled."},
        )

    configured_key = settings.EVAL_API_KEY
    if configured_key:
        if not x_eval_key or not hmac.compare_digest(x_eval_key, configured_key):
            raise HTTPException(
                status_code=401,
                detail={"code": "INVALID_EVAL_KEY", "message": "Valid X-Eval-Key header is required."},
            )
        return

    # No key configured: only allowed outside production when explicitly enabled
    if settings.is_production or not settings.EVAL_ALLOW_UNAUTHENTICATED_LOCAL:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "EVAL_KEY_NOT_CONFIGURED",
                "message": "EVAL_API_KEY must be configured to issue evaluation tokens.",
            },
        )


def _normalize_eval_email(payload: EvalTokenRequest) -> tuple[str, str]:
    if payload.email:
        email = payload.email.lower().strip()
        if not email.endswith("@eval.twiggy.local"):
            # Isolate evaluation tokens from real user accounts!
            slug = hashlib.sha256(email.encode("utf-8")).hexdigest()[:16]
            email = f"eval-{slug}@eval.twiggy.local"
        name = payload.name or "Eval User"
        return email, name

    if payload.eval_user_id:
        slug = _SAFE_ID_RE.sub("-", payload.eval_user_id.strip().lower()).strip("-")
        if not slug:
            slug = secrets.token_hex(6)
        return f"eval-{slug[:64]}@eval.twiggy.local", payload.name or f"Eval {slug[:24]}"

    random_id = secrets.token_hex(8)
    return f"eval-{random_id}@eval.twiggy.local", payload.name or f"Eval User {random_id[:6]}"


@router.post("/token", response_model=EvalTokenResponse)
def issue_eval_token(
    payload: EvalTokenRequest | None = Body(default=None),
    x_eval_key: str | None = Header(default=None, alias="X-Eval-Key"),
    db: Session = Depends(get_db),
):
    _verify_eval_access(x_eval_key)
    req = payload or EvalTokenRequest()

    email, display_name = _normalize_eval_email(req)
    user = db.scalar(select(User).where(User.email == email))

    if user is None:
        user = User(
            name=display_name,
            email=email,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            is_active=True,
            is_eval=True,
        )
        db.add(user)
        db.flush()
    elif not user.is_eval:
        # Never issue an eval token for a real non-eval user account
        raise HTTPException(
            status_code=403,
            detail={"code": "EVAL_USER_CONFLICT", "message": "Cannot issue eval token for a non-evaluation account."},
        )

    # Apply optional requested eval profile preferences
    if any(
        x is not None
        for x in (req.city, req.diet, req.jain_only, req.budget, req.max_spice_level)
    ) or req.allergens:
        diet_raw = (req.diet or "any").strip().lower()
        jain_flag = bool(req.jain_only) or diet_raw == "jain"
        if diet_raw == "nonveg":
            diet_norm = "non_veg"
        elif diet_raw == "jain":
            diet_norm = "veg"
        elif diet_raw in {"any", "veg", "non_veg", "vegan"}:
            diet_norm = diet_raw
        else:
            diet_norm = "any"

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

    token = create_eval_token(user.id)
    claims = decode_token_claims(token)
    mcp_url = f"{settings.PUBLIC_API_URL.rstrip('/')}/mcp"

    return EvalTokenResponse(
        access_token=token,
        token_type="bearer",
        scope=claims.scope,
        user_id=user.id,
        email=user.email,
        expires_at=claims.expires_at,
        mcp_url=mcp_url,
        note=(
            "Scoped evaluation token for isolated test user. Compatible with /mcp and REST "
            "ordering APIs. Cannot invoke user-only approval endpoints (/orders/confirm, /orders/confirm-extra)."
        ),
    )
