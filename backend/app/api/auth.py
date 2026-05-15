"""Login, logout, /me, and TOTP enrolment.

Login is two-step when the admin has TOTP enrolled:

  POST /api/auth/login         → if enrolled, returns {needs_2fa, challenge_token}
                                  with NO session cookie; otherwise sets the
                                  session cookie and returns MeOut.
  POST /api/auth/login-2fa     → exchanges {challenge_token, code} for a
                                  session cookie + MeOut.

The challenge token is a short-lived (5 min) JWT carrying only the admin
id and a `pf2fa: true` marker — never accepted by the normal session
guard.
"""

from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from .. import schemas
from ..config import settings
from ..deps import ADMIN_COOKIE, current_admin, db
from ..models import AdminUser, RecoveryCode
from ..security import (
    decode_challenge_token,
    hash_recovery_code,
    issue_admin_token,
    issue_challenge_token,
    new_recovery_codes,
    new_totp_secret,
    totp_uri,
    verify_admin_password,
    verify_recovery_code,
    verify_totp,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_session_cookie(response: Response, admin: AdminUser) -> None:
    token = issue_admin_token(
        sub=str(admin.id),
        tenant_id=admin.tenant_id,
        is_platform=admin.is_platform_admin,
    )
    response.set_cookie(
        key=ADMIN_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.cookies_must_be_secure,
        max_age=12 * 60 * 60,
        path="/",
    )


@router.post("/login")
def login(
    body: schemas.LoginIn,
    response: Response,
    session: Annotated[Session, Depends(db)],
) -> schemas.MeOut | schemas.LoginChallenge:
    admin = session.query(AdminUser).filter(AdminUser.email == body.email.lower()).one_or_none()
    if admin is None or not admin.enabled or not verify_admin_password(body.password, admin.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid email or password")

    if admin.totp_enabled:
        # Don't set a session cookie yet — issue a short-lived challenge
        # token instead. The client posts it back with the TOTP code.
        return schemas.LoginChallenge(
            needs_2fa=True,
            challenge_token=issue_challenge_token(sub=str(admin.id)),
        )

    _set_session_cookie(response, admin)
    return _me_out(admin, session)


@router.post("/login-2fa", response_model=schemas.MeOut)
def login_2fa(
    body: schemas.Login2FAIn,
    response: Response,
    session: Annotated[Session, Depends(db)],
) -> schemas.MeOut:
    try:
        payload = decode_challenge_token(body.challenge_token)
    except ValueError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired challenge") from None

    admin = session.get(AdminUser, int(payload["sub"]))
    if admin is None or not admin.enabled or not admin.totp_enabled:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired challenge")

    if body.is_recovery:
        if not _consume_recovery_code(session, admin, body.code):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid recovery code")
    else:
        if not verify_totp(admin.totp_secret, body.code):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid TOTP code")

    _set_session_cookie(response, admin)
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


# --- TOTP enrolment ---------------------------------------------------------


@router.get("/2fa/qr")
def totp_qr(
    admin: Annotated[AdminUser, Depends(current_admin)],
) -> Response:
    """Return an SVG QR code of the pending TOTP otpauth URI. SVG so we
    don't need Pillow and the image stays crisp at any size. Secret must
    already exist (call /2fa/begin first)."""
    import io
    import qrcode  # local import — keeps module import-time cheap
    from qrcode.image.svg import SvgPathImage

    if admin.totp_secret is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "no pending TOTP enrolment")
    uri = totp_uri(secret=admin.totp_secret, account_email=admin.email)
    img = qrcode.make(uri, image_factory=SvgPathImage, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return Response(content=buf.getvalue(), media_type="image/svg+xml",
                    headers={"Cache-Control": "no-store"})


@router.get("/2fa/status", response_model=schemas.SecurityStatusOut)
def totp_status(
    admin: Annotated[AdminUser, Depends(current_admin)],
    session: Annotated[Session, Depends(db)],
) -> schemas.SecurityStatusOut:
    remaining = (
        session.query(RecoveryCode)
        .filter(RecoveryCode.admin_id == admin.id, RecoveryCode.used_at.is_(None))
        .count()
    )
    return schemas.SecurityStatusOut(
        totp_enabled=admin.totp_enabled,
        totp_enrolled_at=admin.totp_enrolled_at,
        recovery_codes_remaining=remaining,
    )


@router.post("/2fa/begin", response_model=schemas.TotpBeginOut)
def totp_begin(
    admin: Annotated[AdminUser, Depends(current_admin)],
    session: Annotated[Session, Depends(db)],
) -> schemas.TotpBeginOut:
    """Generate (or replace, if not yet confirmed) a TOTP secret + 10
    recovery codes. The secret only becomes 'enrolled' after /2fa/confirm.
    Recovery codes are returned in plaintext exactly once here, hashed
    in the DB.
    """
    if admin.totp_enabled:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "TOTP already enrolled — disable first")

    admin.totp_secret = new_totp_secret()
    admin.totp_enrolled_at = None
    # Wipe any leftover pending codes, then mint fresh ones.
    session.query(RecoveryCode).filter(RecoveryCode.admin_id == admin.id).delete()
    plain_codes = new_recovery_codes(10)
    for c in plain_codes:
        session.add(RecoveryCode(admin_id=admin.id, code_hash=hash_recovery_code(c)))
    session.commit()
    return schemas.TotpBeginOut(
        secret=admin.totp_secret,
        otpauth_uri=totp_uri(secret=admin.totp_secret, account_email=admin.email),
        recovery_codes=plain_codes,
    )


@router.post("/2fa/confirm", response_model=schemas.SecurityStatusOut)
def totp_confirm(
    body: schemas.TotpConfirmIn,
    admin: Annotated[AdminUser, Depends(current_admin)],
    session: Annotated[Session, Depends(db)],
) -> schemas.SecurityStatusOut:
    if admin.totp_secret is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "no pending TOTP enrolment — call /2fa/begin first")
    if admin.totp_enabled:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "TOTP already enrolled")
    if not verify_totp(admin.totp_secret, body.code):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "code did not match — check the authenticator app")
    admin.totp_enrolled_at = datetime.now(timezone.utc)
    session.commit()
    return totp_status(admin, session)


@router.post("/2fa/disable", response_model=schemas.SecurityStatusOut)
def totp_disable(
    body: schemas.TotpDisableIn,
    admin: Annotated[AdminUser, Depends(current_admin)],
    session: Annotated[Session, Depends(db)],
) -> schemas.SecurityStatusOut:
    """Require both the current password and a fresh TOTP code (or a
    recovery code) so a hijacked session can't unlock the account."""
    if not verify_admin_password(body.password, admin.password_hash):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "password did not match")
    if not admin.totp_enabled:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "TOTP not enrolled")

    if body.is_recovery:
        if not _consume_recovery_code(session, admin, body.code):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "invalid recovery code")
    else:
        if not verify_totp(admin.totp_secret, body.code):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "invalid TOTP code")

    admin.totp_secret = None
    admin.totp_enrolled_at = None
    session.query(RecoveryCode).filter(RecoveryCode.admin_id == admin.id).delete()
    session.commit()
    return totp_status(admin, session)


def _consume_recovery_code(session: Session, admin: AdminUser, code: str) -> bool:
    """Mark exactly one matching unused recovery code as used. O(n) over
    the admin's codes; n ≤ 10 so it's fine."""
    candidates = (
        session.query(RecoveryCode)
        .filter(RecoveryCode.admin_id == admin.id, RecoveryCode.used_at.is_(None))
        .all()
    )
    for rc in candidates:
        if verify_recovery_code(code, rc.code_hash):
            rc.used_at = datetime.now(timezone.utc)
            session.commit()
            return True
    return False


def _me_out(admin: AdminUser, session: Session) -> schemas.MeOut:
    tenant_slug: str | None = None
    if admin.tenant_id is not None:
        from ..models import Tenant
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
