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

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import pyotp
from jose import JWTError, jwt
from passlib.context import CryptContext

from .config import settings

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

ADMIN_TOKEN_TTL = timedelta(hours=12)
CHALLENGE_TOKEN_TTL = timedelta(minutes=5)
JWT_ALG = "HS256"


def hash_admin_password(plaintext: str) -> str:
    return _pwd_context.hash(plaintext)


def verify_admin_password(plaintext: str, hashed: str) -> bool:
    return _pwd_context.verify(plaintext, hashed)


def hash_socks_password(plaintext: str) -> str:
    """Return a bcrypt hash suitable for writing into the pam_pwdfile."""
    return _pwd_context.hash(plaintext)


def verify_socks_password(plaintext: str, hashed: str) -> bool:
    """Verify a proxy user's password against the stored bcrypt hash."""
    return _pwd_context.verify(plaintext, hashed)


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


def issue_client_token(*, sub: str, tenant_id: int) -> str:
    """Session token for a SocksUser signed into the client portal.
    Carries `cl: True` so the admin guard rejects it outright."""
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": sub,
        "tid": tenant_id,
        "cl": True,
        "iat": int(now.timestamp()),
        "exp": int((now + ADMIN_TOKEN_TTL).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=JWT_ALG)


def decode_client_token(token: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[JWT_ALG])
    except JWTError as exc:
        raise ValueError("invalid token") from exc
    if not payload.get("cl"):
        raise ValueError("not a client token")
    return payload


def decode_admin_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[JWT_ALG])
    except JWTError as exc:
        raise ValueError("invalid token") from exc


# --- TOTP / 2FA -------------------------------------------------------------


def new_totp_secret() -> str:
    """Fresh base32 TOTP secret. 160 bits per RFC 6238 §5.1 recommendation."""
    return pyotp.random_base32(length=32)


def totp_uri(*, secret: str, account_email: str) -> str:
    """otpauth:// URI you embed in a QR code for authenticator apps."""
    return pyotp.TOTP(secret).provisioning_uri(name=account_email, issuer_name="proxyforge")


def verify_totp(secret: str, code: str) -> bool:
    """6-digit TOTP check with a ±1 step (≈30s) drift window."""
    if not code or not code.isdigit():
        return False
    return pyotp.TOTP(secret).verify(code, valid_window=1)


def new_recovery_codes(n: int = 10) -> list[str]:
    """Plaintext recovery codes shown to the user exactly once at enrolment."""
    return [secrets.token_hex(5) for _ in range(n)]  # e.g. "a1b2c3d4e5"


def hash_recovery_code(plaintext: str) -> str:
    return _pwd_context.hash(plaintext.replace("-", "").strip().lower())


def verify_recovery_code(plaintext: str, hashed: str) -> bool:
    return _pwd_context.verify(plaintext.replace("-", "").strip().lower(), hashed)


def issue_challenge_token(*, sub: str) -> str:
    """Short-lived token issued between step 1 (password OK) and step 2 (TOTP).
    Carries the admin id and a marker so it can't be used as a real session.
    """
    now = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "pf2fa": True,
        "iat": int(now.timestamp()),
        "exp": int((now + CHALLENGE_TOKEN_TTL).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=JWT_ALG)


def decode_challenge_token(token: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[JWT_ALG])
    except JWTError as exc:
        raise ValueError("invalid challenge") from exc
    if not payload.get("pf2fa"):
        raise ValueError("not a challenge token")
    return payload
