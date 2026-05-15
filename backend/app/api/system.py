from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import settings
from ..deps import current_admin, db, require_platform_admin
from ..models import AdminUser
from ..services import app_settings as svc_settings
from ..services import proxies, tls

router = APIRouter(prefix="/api/system", tags=["system"])


@router.get("/info")
def system_info(
    _: Annotated[AdminUser, Depends(current_admin)],
    session: Annotated[Session, Depends(db)],
) -> dict[str, object]:
    """Operational state the UI surfaces — TLS, public proxy host, etc."""
    return {
        "ssl_mode": settings.ssl_mode,
        "cookies_secure": settings.cookies_must_be_secure,
        "public_proxy_host": svc_settings.get_public_proxy_host(session),
        "ports": {
            "http":  settings.squid_http_port,
            "socks": 1080,
        },
        "tls": tls.status(),
    }


# ---- Settings (key/value) -------------------------------------------------


@router.get("/settings")
def list_settings(
    _: Annotated[AdminUser, Depends(require_platform_admin)],
    session: Annotated[Session, Depends(db)],
) -> list[dict[str, object]]:
    return svc_settings.snapshot(session)


class SettingsPatchIn(BaseModel):
    updates: dict[str, str]


@router.patch("/settings")
def patch_settings(
    body: SettingsPatchIn,
    _: Annotated[AdminUser, Depends(require_platform_admin)],
    session: Annotated[Session, Depends(db)],
) -> dict[str, object]:
    try:
        changed = svc_settings.set_values(session, body.updates)
    except KeyError as exc:
        raise HTTPException(400, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    # Re-render proxy configs immediately — log level / external iface
    # changes only take effect after a SIGHUP.
    if any(k.startswith("dante_") for k in changed):
        proxies.apply_all(session)

    return {"changed": changed, "settings": svc_settings.snapshot(session)}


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


class LetsEncryptIn(BaseModel):
    domain: str = Field(min_length=3, max_length=253)
    email: str = Field(min_length=3, max_length=254)
    staging: bool = False


@router.post("/tls/letsencrypt")
def request_letsencrypt(
    body: LetsEncryptIn,
    _: Annotated[AdminUser, Depends(require_platform_admin)],
) -> dict[str, str]:
    """Issue a Let's Encrypt cert for `domain` via HTTP-01 webroot.
    `staging=true` uses the staging CA (no rate limits, browser warns)."""
    try:
        return tls.request_letsencrypt(body.domain, body.email, body.staging)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc


@router.post("/tls/letsencrypt/renew")
def renew_letsencrypt(
    _: Annotated[AdminUser, Depends(require_platform_admin)],
) -> dict[str, str]:
    """Run `certbot renew` for whichever LE cert is currently installed."""
    try:
        return tls.renew_letsencrypt()
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc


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
