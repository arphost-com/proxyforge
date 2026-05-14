from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..deps import db, require_platform_admin
from ..models import AdminUser
from ..services import proxies

router = APIRouter(prefix="/api/system", tags=["system"])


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
