"""Client portal — login, /me, and self-service password rotation for a
SocksUser. The session lives in a separate `proxyforge_client_session`
cookie so a single browser can hold an admin session and a client
session at the same time (operators testing against their own account).

Auth boundary: an admin session is rejected here, and a client session
is rejected by the admin guard. They share a JWT secret but the `cl`
claim is a hard fence.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from .. import schemas
from ..config import settings
from ..deps import CLIENT_COOKIE, current_client, db
from ..models import SocksUser, Tenant, UserUsage
from ..security import (
    hash_socks_password,
    issue_client_token,
    verify_socks_password,
)
from ..services import proxies

router = APIRouter(prefix="/api/client", tags=["client"])


@router.post("/login", response_model=schemas.ClientMeOut)
def login(
    body: schemas.ClientLoginIn,
    response: Response,
    session: Annotated[Session, Depends(db)],
) -> schemas.ClientMeOut:
    user = (
        session.query(SocksUser)
        .filter(SocksUser.username == body.username.strip())
        .one_or_none()
    )
    if (
        user is None
        or not user.enabled
        or not verify_socks_password(body.password, user.password_hash)
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid username or password")

    response.set_cookie(
        key=CLIENT_COOKIE,
        value=issue_client_token(sub=str(user.id), tenant_id=user.tenant_id),
        httponly=True,
        samesite="lax",
        secure=settings.cookies_must_be_secure,
        max_age=12 * 60 * 60,
        path="/",
    )
    return _me_out(session, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> Response:
    response.delete_cookie(CLIENT_COOKIE, path="/")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=schemas.ClientMeOut)
def me(
    user: Annotated[SocksUser, Depends(current_client)],
    session: Annotated[Session, Depends(db)],
) -> schemas.ClientMeOut:
    return _me_out(session, user)


@router.post("/rotate-password", response_model=schemas.ClientMeOut)
def rotate_password(
    body: schemas.ClientRotateIn,
    user: Annotated[SocksUser, Depends(current_client)],
    session: Annotated[Session, Depends(db)],
) -> schemas.ClientMeOut:
    if not verify_socks_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "current password is incorrect")
    user.password_hash = hash_socks_password(body.new_password)
    session.commit()
    session.refresh(user)
    # The pwdfile now needs to be re-rendered or proxy auth keeps the
    # stale hash for both Squid (basic_ncsa_auth re-reads on each
    # auth_param TTL window, but better safe) and Dante (pam_pwdfile).
    proxies.apply_all(session)
    return _me_out(session, user)


def _me_out(session: Session, user: SocksUser) -> schemas.ClientMeOut:
    tenant = session.get(Tenant, user.tenant_id)
    usage = session.get(UserUsage, user.id)
    return schemas.ClientMeOut(
        id=user.id,
        username=user.username,
        tenant_slug=tenant.slug if tenant else "",
        tenant_name=tenant.name if tenant else "",
        ip_allowlist=user.ip_allowlist,
        bytes_total=usage.bytes_total if usage else 0,
        conn_count=usage.conn_count if usage else 0,
        last_seen=usage.last_seen if usage else None,
        last_src_ip=usage.last_src_ip if usage else None,
    )
