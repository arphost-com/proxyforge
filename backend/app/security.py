"""Password hashing + JWT tokens for the admin UI.

Two distinct password worlds live here:

  1. AdminUser passwords        → bcrypt via passlib's CryptContext.
                                   Used to authenticate the admin UI session.

  2. SocksUser passwords        → bcrypt via passlib's `bcrypt` scheme,
                                   formatted as htpasswd entries for
                                   pam_pwdfile. Same hash family but the
                                   string is what gets written into the
                                   pwdfile, not stored as a verifier here.

Keep both in this module so password-handling stays in one place.
"""

from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt
from passlib.context import CryptContext

from .config import settings

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

ADMIN_TOKEN_TTL = timedelta(hours=12)
JWT_ALG = "HS256"


def hash_admin_password(plaintext: str) -> str:
    return _pwd_context.hash(plaintext)


def verify_admin_password(plaintext: str, hashed: str) -> bool:
    return _pwd_context.verify(plaintext, hashed)


def hash_socks_password(plaintext: str) -> str:
    """Return a bcrypt hash suitable for writing into the pam_pwdfile."""
    return _pwd_context.hash(plaintext)


def issue_admin_token(*, sub: str, tenant_id: int | None, is_platform: bool) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": sub,
        "tid": tenant_id,
        "pf": is_platform,
        "iat": int(now.timestamp()),
        "exp": int((now + ADMIN_TOKEN_TTL).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=JWT_ALG)


def decode_admin_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[JWT_ALG])
    except JWTError as exc:
        raise ValueError("invalid token") from exc
