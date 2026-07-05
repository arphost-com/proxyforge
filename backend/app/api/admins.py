"""CRUD for AdminUser. Visibility rules:

- Platform admins: see and manage every admin.
- Tenant admins:   see and manage admins of their own tenant only, and may
                   only create more tenant admins (never platform admins).

Nobody is allowed to delete themselves — losing the last platform admin
would lock the install.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import schemas
from ..deps import current_admin, db
from ..models import AdminUser, Tenant
from ..security import hash_admin_password

router = APIRouter(prefix="/api/admins", tags=["admins"])


def _can_manage(actor: AdminUser, target: AdminUser) -> bool:
    if actor.is_platform_admin:
        return True
    # Tenant admin: only manage admins in their own tenant, and never a
    # platform admin (even if one happens to also have a tenant_id).
    return (
        not target.is_platform_admin
        and target.tenant_id is not None
        and target.tenant_id == actor.tenant_id
    )


@router.get("", response_model=list[schemas.AdminUserOut])
def list_admins(
    actor: Annotated[AdminUser, Depends(current_admin)],
    session: Annotated[Session, Depends(db)],
) -> list[AdminUser]:
    q = session.query(AdminUser).order_by(AdminUser.created_at.asc())
    if not actor.is_platform_admin:
        q = q.filter(AdminUser.tenant_id == actor.tenant_id,
                     AdminUser.is_platform_admin.is_(False))
    return q.all()


@router.post("", response_model=schemas.AdminUserOut, status_code=status.HTTP_201_CREATED)
def create_admin(
    body: schemas.AdminUserIn,
    actor: Annotated[AdminUser, Depends(current_admin)],
    session: Annotated[Session, Depends(db)],
) -> AdminUser:
    # Tenant admins can only create tenant admins scoped to their own tenant.
    if not actor.is_platform_admin:
        if body.is_platform_admin:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "cannot create platform admins")
        if body.tenant_id is None:
            body.tenant_id = actor.tenant_id
        if body.tenant_id != actor.tenant_id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "cannot create admins outside your tenant")

    # Platform admins must explicitly be platform OR have a real tenant.
    if body.is_platform_admin and body.tenant_id is not None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "platform admins must not be tenant-scoped (set tenant_id=null)")
    if not body.is_platform_admin and body.tenant_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "tenant admins must have a tenant_id")

    if body.tenant_id is not None and session.get(Tenant, body.tenant_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "tenant not found")

    admin = AdminUser(
        email=body.email.lower(),
        password_hash=hash_admin_password(body.password),
        is_platform_admin=body.is_platform_admin,
        tenant_id=body.tenant_id,
    )
    session.add(admin)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "an admin with this email already exists") from exc
    session.refresh(admin)
    return admin


@router.patch("/{admin_id}", response_model=schemas.AdminUserOut)
def update_admin(
    admin_id: int,
    body: schemas.AdminUserPatch,
    actor: Annotated[AdminUser, Depends(current_admin)],
    session: Annotated[Session, Depends(db)],
) -> AdminUser:
    target = session.get(AdminUser, admin_id)
    if target is None or not _can_manage(actor, target):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "admin not found")
    # Disabling yourself is a foot-gun; block it.
    if body.enabled is False and target.id == actor.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "cannot disable yourself")
    if body.email is not None:
        target.email = body.email.lower()
    if body.password is not None:
        target.password_hash = hash_admin_password(body.password)
    if body.enabled is not None:
        target.enabled = body.enabled
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "an admin with this email already exists") from exc
    session.refresh(target)
    return target


@router.delete("/{admin_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_admin(
    admin_id: int,
    actor: Annotated[AdminUser, Depends(current_admin)],
    session: Annotated[Session, Depends(db)],
) -> Response:
    target = session.get(AdminUser, admin_id)
    if target is None or not _can_manage(actor, target):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "admin not found")
    if target.id == actor.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "cannot delete yourself")
    # Refuse to delete the last enabled platform admin — recoverable lockout
    # would require shell access to the data dir.
    if target.is_platform_admin:
        remaining = (
            session.query(AdminUser)
            .filter(AdminUser.is_platform_admin.is_(True),
                    AdminUser.enabled.is_(True),
                    AdminUser.id != target.id)
            .count()
        )
        if remaining == 0:
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                "cannot delete the last enabled platform admin")
    session.delete(target)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
