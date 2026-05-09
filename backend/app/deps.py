from collections.abc import Iterator
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .db import get_session
from .models import AdminUser
from .security import decode_admin_token

ADMIN_COOKIE = "proxyforge_session"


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

    admin = session.get(AdminUser, int(payload["sub"]))
    if admin is None or not admin.enabled:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session no longer valid")
    return admin


def require_platform_admin(
    admin: Annotated[AdminUser, Depends(current_admin)],
) -> AdminUser:
    if not admin.is_platform_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "platform admin required")
    return admin
