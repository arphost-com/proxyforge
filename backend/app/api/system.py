from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..deps import db, require_platform_admin
from ..models import AdminUser
from ..services import dante

router = APIRouter(prefix="/api/system", tags=["system"])


@router.post("/reload-dante")
def reload_dante(
    _: Annotated[AdminUser, Depends(require_platform_admin)],
    session: Annotated[Session, Depends(db)],
) -> dict[str, int | bool]:
    """Force a config + pwdfile re-render and SIGHUP danted."""
    return dante.apply(session)
