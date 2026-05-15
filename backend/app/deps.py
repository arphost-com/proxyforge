from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from .db import get_session
from .models import AdminUser, ApiToken, SocksUser
from .security import (
    decode_admin_token,
    decode_client_token,
    parse_api_token,
    verify_api_token,
)

ADMIN_COOKIE = "proxyforge_session"
CLIENT_COOKIE = "proxyforge_client_session"


def db() -> Iterator[Session]:
    yield from get_session()


def _admin_from_bearer(session: Session, authorization: str) -> AdminUser | None:
    """Resolve `Authorization: Bearer pfk_...` → AdminUser, or None on miss.

    Returns None for syntactically invalid headers so the cookie path can
    still try. Raises 401 only when the token is well-formed but rejected,
    to give the caller a clear signal that *this* token is bad.
    """
    scheme, _, value = authorization.partition(" ")
    if scheme.lower() != "bearer" or not value:
        return None

    parsed = parse_api_token(value.strip())
    if parsed is None:
        return None
    prefix, _digest = parsed

    token = session.query(ApiToken).filter(ApiToken.prefix == prefix).one_or_none()
    if token is None or not token.enabled:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid api token")
    if not verify_api_token(value.strip(), token.secret_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid api token")

    admin = session.get(AdminUser, token.admin_id)
    if admin is None or not admin.enabled:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "owning admin disabled")

    token.last_used_at = datetime.now(timezone.utc)
    session.commit()
    return admin


def current_admin(
    session: Annotated[Session, Depends(db)],
    proxyforge_session: Annotated[str | None, Cookie(alias=ADMIN_COOKIE)] = None,
    authorization: Annotated[str | None, Header()] = None,
) -> AdminUser:
    # Bearer wins when present — it's the explicit programmatic path.
    if authorization:
        admin = _admin_from_bearer(session, authorization)
        if admin is not None:
            return admin

    if not proxyforge_session:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")
    try:
        payload = decode_admin_token(proxyforge_session)
    except ValueError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid session") from None
    if payload.get("cl"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not an admin session")

    admin = session.get(AdminUser, int(payload["sub"]))
    if admin is None or not admin.enabled:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session no longer valid")
    return admin


def current_client(
    session: Annotated[Session, Depends(db)],
    proxyforge_client_session: Annotated[str | None, Cookie(alias=CLIENT_COOKIE)] = None,
) -> SocksUser:
    if not proxyforge_client_session:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")
    try:
        payload = decode_client_token(proxyforge_client_session)
    except ValueError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid session") from None
    user = session.get(SocksUser, int(payload["sub"]))
    if user is None or not user.enabled:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session no longer valid")
    return user


def require_platform_admin(
    admin: Annotated[AdminUser, Depends(current_admin)],
) -> AdminUser:
    if not admin.is_platform_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "platform admin required")
    return admin
