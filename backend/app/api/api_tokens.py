"""Per-admin API tokens for programmatic /api/* access.

Each token inherits its owning admin's authz scope (platform admin vs
tenant admin), so callers don't need a separate permission model — the
existing role checks on every endpoint handle it. Bearer auth is wired
in `deps.current_admin`; this module just manages the lifecycle.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..deps import current_admin, db
from ..models import AdminUser, ApiToken
from ..schemas import ApiTokenCreatedOut, ApiTokenIn, ApiTokenOut
from ..security import new_api_token

router = APIRouter(prefix="/api/tokens", tags=["api-tokens"])


@router.get("", response_model=list[ApiTokenOut])
def list_tokens(
    session: Annotated[Session, Depends(db)],
    admin: Annotated[AdminUser, Depends(current_admin)],
) -> list[ApiToken]:
    return (
        session.query(ApiToken)
        .filter(ApiToken.admin_id == admin.id)
        .order_by(ApiToken.created_at.desc())
        .all()
    )


@router.post("", response_model=ApiTokenCreatedOut, status_code=status.HTTP_201_CREATED)
def create_token(
    body: ApiTokenIn,
    session: Annotated[Session, Depends(db)],
    admin: Annotated[AdminUser, Depends(current_admin)],
) -> ApiTokenCreatedOut:
    full, prefix, secret_hash = new_api_token()
    token = ApiToken(
        admin_id=admin.id,
        name=body.name.strip(),
        prefix=prefix,
        secret_hash=secret_hash,
        enabled=True,
    )
    session.add(token)
    session.commit()
    session.refresh(token)
    return ApiTokenCreatedOut(
        id=token.id,
        name=token.name,
        prefix=token.prefix,
        enabled=token.enabled,
        created_at=token.created_at,
        last_used_at=token.last_used_at,
        token=full,
    )


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_token(
    token_id: int,
    session: Annotated[Session, Depends(db)],
    admin: Annotated[AdminUser, Depends(current_admin)],
) -> None:
    token = session.get(ApiToken, token_id)
    if token is None or token.admin_id != admin.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "token not found")
    session.delete(token)
    session.commit()
