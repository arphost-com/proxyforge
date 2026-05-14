from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from .. import schemas
from ..config import settings
from ..deps import ADMIN_COOKIE, current_admin, db
from ..models import AdminUser, Tenant
from ..security import issue_admin_token, verify_admin_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=schemas.MeOut)
def login(
    body: schemas.LoginIn,
    response: Response,
    session: Annotated[Session, Depends(db)],
) -> schemas.MeOut:
    admin = session.query(AdminUser).filter(AdminUser.email == body.email).one_or_none()
    if admin is None or not admin.enabled or not verify_admin_password(body.password, admin.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid email or password")

    token = issue_admin_token(
        sub=str(admin.id),
        tenant_id=admin.tenant_id,
        is_platform=admin.is_platform_admin,
    )
    # HttpOnly + SameSite=Lax + Secure (browser will only send back over HTTPS).
    response.set_cookie(
        key=ADMIN_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=12 * 60 * 60,
        path="/",
    )
    return _me_out(admin, session)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> Response:
    response.delete_cookie(ADMIN_COOKIE, path="/")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=schemas.MeOut)
def me(
    admin: Annotated[AdminUser, Depends(current_admin)],
    session: Annotated[Session, Depends(db)],
) -> schemas.MeOut:
    return _me_out(admin, session)


def _me_out(admin: AdminUser, session: Session) -> schemas.MeOut:
    tenant_slug: str | None = None
    if admin.tenant_id is not None:
        tenant = session.get(Tenant, admin.tenant_id)
        if tenant is not None:
            tenant_slug = tenant.slug
    return schemas.MeOut(
        id=admin.id,
        email=admin.email,
        is_platform_admin=admin.is_platform_admin,
        tenant_id=admin.tenant_id,
        tenant_slug=tenant_slug,
    )
