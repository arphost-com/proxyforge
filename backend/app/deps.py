from collections.abc import Iterator
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .db import get_session
from .models import AdminUser, SocksUser
from .security import decode_admin_token, decode_client_token

ADMIN_COOKIE = "proxyforge_session"
CLIENT_COOKIE = "proxyforge_client_session"


def db() -> Iterator[Session]:
    yield from get_session()


def current_admin(
    session: Annotated[Session, Depends(db)],
    proxyforge_session: Annotated[str | None, Cookie(alias=ADMIN_COOKIE)] = None,
) -> AdminUser:
    if not proxyforge_session:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")
    try:
        payload = decode_admin_token(proxyforge_session)
    except ValueError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid session") from None
    # Refuse client tokens even though they're signed with the same secret.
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
