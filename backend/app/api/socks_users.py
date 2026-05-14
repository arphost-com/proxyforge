from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import schemas
from ..deps import current_admin, db
from ..models import AdminUser, SocksUser, Tenant
from ..security import hash_socks_password
from ..services import proxies

router = APIRouter(prefix="/api/tenants/{tenant_id}/socks-users", tags=["socks-users"])


def _resolve_tenant(session: Session, admin: AdminUser, tenant_id: int) -> Tenant:
    tenant = session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "tenant not found")
    if not admin.is_platform_admin and admin.tenant_id != tenant.id:
        # Hide existence of other tenants from non-platform admins.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "tenant not found")
    return tenant


@router.get("", response_model=list[schemas.SocksUserOut])
def list_socks_users(
    tenant_id: int,
    admin: Annotated[AdminUser, Depends(current_admin)],
    session: Annotated[Session, Depends(db)],
) -> list[SocksUser]:
    _resolve_tenant(session, admin, tenant_id)
    return (
        session.query(SocksUser)
        .filter(SocksUser.tenant_id == tenant_id)
        .order_by(SocksUser.username.asc())
        .all()
    )


@router.post("", response_model=schemas.SocksUserOut, status_code=status.HTTP_201_CREATED)
def create_socks_user(
    tenant_id: int,
    body: schemas.SocksUserIn,
    admin: Annotated[AdminUser, Depends(current_admin)],
    session: Annotated[Session, Depends(db)],
) -> SocksUser:
    _resolve_tenant(session, admin, tenant_id)

    user = SocksUser(
        tenant_id=tenant_id,
        username=body.username,
        password_hash=hash_socks_password(body.password),
        ip_allowlist=body.ip_allowlist,
        enabled=True,
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "username already exists for this tenant") from exc
    session.refresh(user)
    proxies.apply_all(session)
    return user


@router.patch("/{user_id}", response_model=schemas.SocksUserOut)
def update_socks_user(
    tenant_id: int,
    user_id: int,
    body: schemas.SocksUserPatch,
    admin: Annotated[AdminUser, Depends(current_admin)],
    session: Annotated[Session, Depends(db)],
) -> SocksUser:
    _resolve_tenant(session, admin, tenant_id)
    user = session.get(SocksUser, user_id)
    if user is None or user.tenant_id != tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")

    if body.password is not None:
        user.password_hash = hash_socks_password(body.password)
    if body.enabled is not None:
        user.enabled = body.enabled
    if body.ip_allowlist is not None:
        user.ip_allowlist = body.ip_allowlist

    session.commit()
    session.refresh(user)
    proxies.apply_all(session)
    return user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_socks_user(
    tenant_id: int,
    user_id: int,
    admin: Annotated[AdminUser, Depends(current_admin)],
    session: Annotated[Session, Depends(db)],
) -> None:
    _resolve_tenant(session, admin, tenant_id)
    user = session.get(SocksUser, user_id)
    if user is None or user.tenant_id != tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
    session.delete(user)
    session.commit()
    proxies.apply_all(session)
