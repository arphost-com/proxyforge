"""Render danted.conf + pwdfile and signal the running dante process."""

import logging
import os
import signal
import tempfile
from dataclasses import dataclass
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy.orm import Session

from ..config import settings
from ..models import SocksUser, Tenant
from . import pwdfile

log = logging.getLogger(__name__)

_TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates"
_jinja = Environment(
    loader=FileSystemLoader(_TEMPLATE_DIR),
    autoescape=select_autoescape(disabled_extensions=("j2",), default=False),
    keep_trailing_newline=True,
)


@dataclass(frozen=True)
class _UserView:
    username: str          # also the on-the-wire and pwdfile username
    pwdfile_username: str  # kept distinct for clarity; equal to username now
    from_cidrs: str        # space-separated CIDRs that Dante will accept


def _user_views(session: Session) -> list[_UserView]:
    rows = (
        session.query(SocksUser, Tenant)
        .join(Tenant, SocksUser.tenant_id == Tenant.id)
        .filter(SocksUser.enabled.is_(True), Tenant.enabled.is_(True))
        .order_by(SocksUser.username.asc())
        .all()
    )
    out: list[_UserView] = []
    for user, _tenant in rows:
        cidrs = [c.strip() for c in user.ip_allowlist.split(",") if c.strip()]
        from_cidrs = " ".join(cidrs) if cidrs else "0.0.0.0/0"
        out.append(
            _UserView(
                username=user.username,
                pwdfile_username=user.username,
                from_cidrs=from_cidrs,
            )
        )
    return out


def render_config(session: Session) -> str:
    from . import app_settings as _app_settings

    template = _jinja.get_template("danted.conf.j2")
    return template.render(
        internal=settings.dante_internal,
        external=_app_settings.get_dante_external(session),
        log_level=_app_settings.get_dante_log_level(session),
        enabled_users=_user_views(session),
    )


def _write_atomic(path: Path, body: str, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(body)
        os.chmod(tmp_path, mode)
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        finally:
            raise


def apply(session: Session) -> dict[str, int | bool]:
    """Render config + pwdfile and SIGHUP danted. Returns a small status dict."""
    conf_path = settings.dante_dir / "danted.conf"
    pwd_path = settings.dante_dir / "pwdfile"

    conf_body = render_config(session)
    _write_atomic(conf_path, conf_body, mode=0o644)

    pwd_lines = pwdfile.render_pwdfile_lines(session)
    pwdfile.write_pwdfile(pwd_path, pwd_lines)

    reloaded = _signal_dante()
    return {"users": len(pwd_lines), "reloaded": reloaded}


def _signal_dante() -> bool:
    """Send SIGHUP to the running danted; return True if signalled."""
    try:
        pid_text = settings.dante_pidfile.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        log.warning("danted pidfile %s not found; skipping reload", settings.dante_pidfile)
        return False
    try:
        pid = int(pid_text)
    except ValueError:
        log.warning("danted pidfile %s not numeric: %r", settings.dante_pidfile, pid_text)
        return False
    try:
        os.kill(pid, signal.SIGHUP)
    except ProcessLookupError:
        log.warning("danted pid %d not running", pid)
        return False
    except PermissionError:
        log.warning("not allowed to signal pid %d (PID namespace mismatch?)", pid)
        return False
    log.info("sent SIGHUP to danted pid %d", pid)
    return True
