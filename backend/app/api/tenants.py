from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import schemas
from ..deps import current_admin, db, require_platform_admin
from ..models import AdminUser, Tenant
from ..services import proxies

router = APIRouter(prefix="/api/tenants", tags=["tenants"])


@router.get("", response_model=list[schemas.TenantOut])
def list_tenants(
    admin: Annotated[AdminUser, Depends(current_admin)],
    session: Annotated[Session, Depends(db)],
) -> list[Tenant]:
    q = session.query(Tenant)
    if not admin.is_platform_admin:
        # Tenant admins only see their own tenant.
        q = q.filter(Tenant.id == admin.tenant_id)
    return q.order_by(Tenant.slug.asc()).all()


@router.post("", response_model=schemas.TenantOut, status_code=status.HTTP_201_CREATED)
def create_tenant(
    body: schemas.TenantIn,
    _: Annotated[AdminUser, Depends(require_platform_admin)],
    session: Annotated[Session, Depends(db)],
) -> Tenant:
    tenant = Tenant(slug=body.slug, name=body.name, enabled=True)
    session.add(tenant)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "tenant slug already exists") from exc
    session.refresh(tenant)
    # No SOCKS users yet; render anyway so the config drops any stale state.
    proxies.apply_all(session)
    return tenant


@router.delete("/{tenant_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tenant(
    tenant_id: int,
    _: Annotated[AdminUser, Depends(require_platform_admin)],
    session: Annotated[Session, Depends(db)],
) -> None:
    tenant = session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "tenant not found")
    session.delete(tenant)
    session.commit()
    proxies.apply_all(session)
