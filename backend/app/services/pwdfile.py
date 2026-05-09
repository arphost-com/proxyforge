"""Atomic htpasswd-style pwdfile writer for pam_pwdfile."""

import os
import tempfile
from pathlib import Path

from sqlalchemy.orm import Session

from ..models import SocksUser, Tenant


def render_pwdfile_lines(session: Session) -> list[str]:
    """Return the lines that should make up the pwdfile, sorted for stability."""
    rows = (
        session.query(SocksUser, Tenant)
        .join(Tenant, SocksUser.tenant_id == Tenant.id)
        .filter(SocksUser.enabled.is_(True), Tenant.enabled.is_(True))
        .order_by(Tenant.slug.asc(), SocksUser.username.asc())
        .all()
    )
    return [f"{tenant.slug}__{user.username}:{user.password_hash}" for user, tenant in rows]


def write_pwdfile(path: Path, lines: list[str]) -> None:
    """Write the pwdfile atomically with mode 0640.

    pam_pwdfile only needs read access from the dante runtime user. We use
    0640 root:dante so a misconfigured admin user can't tail it.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".pwdfile.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            for line in lines:
                fh.write(line + "\n")
        os.chmod(tmp_path, 0o640)
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        finally:
            raise
