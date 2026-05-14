"""Render squid.conf and signal the running squid process.

Squid does HTTP CONNECT + Basic auth — the protocol every browser, CLI tool,
and OS proxy stack supports natively. We reuse the same bcrypt pwdfile that
dante's pam_pwdfile reads, so the SOCKS and HTTP proxies always agree on
who exists with what password.
"""

import logging
import os
import signal
from dataclasses import dataclass

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy.orm import Session

from ..config import settings
from ..models import SocksUser, Tenant
from .dante import _TEMPLATE_DIR, _write_atomic  # reuse, identical pattern

log = logging.getLogger(__name__)

_jinja = Environment(
    loader=FileSystemLoader(_TEMPLATE_DIR),
    autoescape=select_autoescape(disabled_extensions=("j2",), default=False),
    keep_trailing_newline=True,
)


@dataclass(frozen=True)
class _UserView:
    pwdfile_username: str
    cidrs: list[str]  # empty list = any source allowed


def _user_views(session: Session) -> list[_UserView]:
    rows = (
        session.query(SocksUser, Tenant)
        .join(Tenant, SocksUser.tenant_id == Tenant.id)
        .filter(SocksUser.enabled.is_(True), Tenant.enabled.is_(True))
        .order_by(Tenant.slug.asc(), SocksUser.username.asc())
        .all()
    )
    out: list[_UserView] = []
    for user, tenant in rows:
        cidrs = [c.strip() for c in user.ip_allowlist.split(",") if c.strip()]
        # 0.0.0.0/0 means "any" — skip emitting an ACL so squid's allow-rule
        # doesn't unnecessarily require a src match.
        if cidrs == ["0.0.0.0/0"]:
            cidrs = []
        out.append(
            _UserView(
                pwdfile_username=f"{tenant.slug}__{user.username}",
                cidrs=cidrs,
            )
        )
    return out


def render_config(session: Session) -> str:
    template = _jinja.get_template("squid.conf.j2")
    return template.render(
        http_port=settings.squid_http_port,
        pidfile=str(settings.squid_pidfile),
        enabled_users=_user_views(session),
    )


def apply(session: Session) -> dict[str, int | bool]:
    """Render squid.conf and SIGHUP squid. Returns a small status dict.

    The pwdfile itself is written by `dante.apply()` — both proxies read the
    same file, so we never duplicate that work here.
    """
    conf_path = settings.dante_dir / "squid.conf"
    conf_body = render_config(session)
    _write_atomic(conf_path, conf_body, mode=0o644)
    reloaded = _signal_squid()
    return {"reloaded": reloaded}


def _signal_squid() -> bool:
    """Send SIGHUP to the running squid; return True if signalled."""
    try:
        pid_text = settings.squid_pidfile.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        log.warning("squid pidfile %s not found; skipping reload", settings.squid_pidfile)
        return False
    try:
        pid = int(pid_text)
    except ValueError:
        log.warning("squid pidfile %s not numeric: %r", settings.squid_pidfile, pid_text)
        return False
    try:
        os.kill(pid, signal.SIGHUP)
    except ProcessLookupError:
        log.warning("squid pid %d not running", pid)
        return False
    except PermissionError:
        log.warning("not allowed to signal squid pid %d (PID namespace mismatch?)", pid)
        return False
    log.info("sent SIGHUP to squid pid %d", pid)
    return True
