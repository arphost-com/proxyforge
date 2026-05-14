"""Read-only usage stats for the admin UI.

Reads from the UserUsage rollup that the stats tailer keeps current.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import schemas
from ..deps import current_admin, db
from ..models import AdminUser, SocksUser, Tenant, UserUsage

router = APIRouter(tags=["stats"])


def _scope_check(actor: AdminUser, tenant: Tenant) -> None:
    if actor.is_platform_admin:
        return
    if actor.tenant_id != tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "tenant not found")


@router.get("/api/tenants/{tenant_id}/usage", response_model=schemas.TenantUsageOut)
def tenant_usage(
    tenant_id: int,
    actor: Annotated[AdminUser, Depends(current_admin)],
    session: Annotated[Session, Depends(db)],
) -> schemas.TenantUsageOut:
    tenant = session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "tenant not found")
    _scope_check(actor, tenant)

    rows = (
        session.query(SocksUser, UserUsage)
        .outerjoin(UserUsage, UserUsage.user_id == SocksUser.id)
        .filter(SocksUser.tenant_id == tenant_id)
        .order_by(SocksUser.username.asc())
        .all()
    )
    users: list[schemas.UserUsageOut] = []
    bytes_total = 0
    conn_count = 0
    for user, usage in rows:
        b = usage.bytes_total if usage else 0
        c = usage.conn_count if usage else 0
        bytes_total += b
        conn_count += c
        users.append(schemas.UserUsageOut(
            user_id=user.id,
            username=user.username,
            bytes_total=b,
            conn_count=c,
            last_seen=usage.last_seen if usage else None,
            last_src_ip=usage.last_src_ip if usage else None,
        ))
    return schemas.TenantUsageOut(
        tenant_id=tenant_id,
        bytes_total=bytes_total,
        conn_count=conn_count,
        users=users,
    )
