from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import settings
from ..deps import current_admin, db, require_platform_admin
from ..models import AdminUser
from ..services import proxies, tls

router = APIRouter(prefix="/api/system", tags=["system"])


@router.get("/info")
def system_info(
    _: Annotated[AdminUser, Depends(current_admin)],
) -> dict[str, object]:
    """Operational state the UI surfaces — TLS, public proxy host, etc."""
    return {
        "ssl_mode": settings.ssl_mode,
        "cookies_secure": settings.cookies_must_be_secure,
        "public_proxy_host": settings.public_proxy_host,
        "tls": tls.status(),
    }


class SelfSignedIn(BaseModel):
    hostname: str = Field(min_length=1, max_length=253)


@router.post("/tls/self-signed")
def regenerate_self_signed(
    body: SelfSignedIn,
    _: Annotated[AdminUser, Depends(require_platform_admin)],
) -> dict[str, str]:
    """Mint a fresh self-signed cert for `hostname` and drop it into the
    cert volume. The frontend's inotify watcher reloads nginx within a
    second — existing connections are not dropped."""
    try:
        return tls.generate_self_signed(body.hostname)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(500, f"failed to write cert: {exc}") from exc


@router.post("/reload-proxies")
def reload_proxies(
    _: Annotated[AdminUser, Depends(require_platform_admin)],
    session: Annotated[Session, Depends(db)],
) -> dict[str, dict[str, int | bool]]:
    """Force a re-render of every proxy config + SIGHUP each daemon."""
    return proxies.apply_all(session)


# Back-compat: the original endpoint only reloaded dante. We keep it so
# existing scripts don't break, but it now triggers both proxies — dante
# and squid share the pwdfile so reloading them together is the only sane
# operation.
@router.post("/reload-dante")
def reload_dante(
    _: Annotated[AdminUser, Depends(require_platform_admin)],
    session: Annotated[Session, Depends(db)],
) -> dict[str, dict[str, int | bool]]:
    return proxies.apply_all(session)
