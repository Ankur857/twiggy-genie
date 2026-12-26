import os
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
from dotenv import load_dotenv
from pwdlib import PasswordHash

from config import settings


load_dotenv(Path(__file__).with_name(".env"))


SECRET_KEY = os.getenv("JWT_SECRET_KEY") or settings.JWT_SECRET_KEY

if not SECRET_KEY or len(SECRET_KEY) < 32:
    raise RuntimeError("Configure a strong JWT_SECRET_KEY (at least 32 characters)")


ALGORITHM = settings.JWT_ALGORITHM
JWT_ISSUER = settings.JWT_ISSUER
JWT_AUDIENCE = settings.JWT_AUDIENCE
ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", str(settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES))
)

# Token scopes for privilege separation:
# - "user": interactive user session (login); allowed to approve order previews.
# - "mcp": scoped token for external MCP clients; CANNOT self-approve orders.
# - "eval": scoped token issued by POST /api/eval/token; CANNOT self-approve orders.
SCOPE_USER = "user"
SCOPE_MCP = "mcp"
SCOPE_EVAL = "eval"

# Approval-capable scopes
APPROVAL_ALLOWED_SCOPES = frozenset({SCOPE_USER})

password_hasher = PasswordHash.recommended()


@dataclass(frozen=True)
class TokenClaims:
    user_id: int
    scope: str
    token_type: str
    jti: str
    expires_at: datetime
    is_eval: bool = False

    @property
    def can_approve_orders(self) -> bool:
        return self.scope in APPROVAL_ALLOWED_SCOPES


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return password_hasher.verify(plain_password, hashed_password)


def create_access_token(
    user_id: int,
    *,
    scope: str = SCOPE_USER,
    expires_minutes: int | None = None,
    is_eval: bool = False,
) -> str:
    now = datetime.now(timezone.utc)
    ttl = expires_minutes if expires_minutes is not None else ACCESS_TOKEN_EXPIRE_MINUTES
    expire = now + timedelta(minutes=ttl)

    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": expire,
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "jti": secrets.token_hex(16),
        "type": "access",
        "scope": scope,
        "is_eval": is_eval,
    }

    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def create_mcp_token(user_id: int, expires_minutes: int | None = None) -> str:
    return create_access_token(
        user_id,
        scope=SCOPE_MCP,
        expires_minutes=expires_minutes or settings.MCP_TOKEN_EXPIRE_MINUTES,
        is_eval=False,
    )


def create_eval_token(user_id: int, expires_minutes: int | None = None) -> str:
    return create_access_token(
        user_id,
        scope=SCOPE_EVAL,
        expires_minutes=expires_minutes or settings.EVAL_TOKEN_EXPIRE_MINUTES,
        is_eval=True,
    )


def decode_token_claims(token: str) -> TokenClaims:
    payload = jwt.decode(
        token,
        SECRET_KEY,
        algorithms=[ALGORITHM],
        audience=JWT_AUDIENCE,
        issuer=JWT_ISSUER,
        options={"require": ["sub", "iat", "exp", "type"]},
    )

    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Invalid token type")

    try:
        user_id = int(payload["sub"])
        if user_id <= 0:
            raise ValueError("User ID must be positive")
    except (ValueError, TypeError) as exc:
        raise jwt.InvalidTokenError("Invalid user identity") from exc

    scope = str(payload.get("scope", SCOPE_USER))
    if scope not in {SCOPE_USER, SCOPE_MCP, SCOPE_EVAL}:
        raise jwt.InvalidTokenError("Invalid token scope")

    expires_at = datetime.fromtimestamp(float(payload["exp"]), tz=timezone.utc)
    return TokenClaims(
        user_id=user_id,
        scope=scope,
        token_type=str(payload["type"]),
        jti=str(payload.get("jti", "")),
        expires_at=expires_at,
        is_eval=bool(payload.get("is_eval", False)),
    )


def decode_access_token(token: str) -> int:
    return decode_token_claims(token).user_id
