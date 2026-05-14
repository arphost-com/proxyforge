"""Coordinated reload of every proxy daemon proxyforge controls.

Both dante (SOCKS5) and squid (HTTP CONNECT) read the same bcrypt pwdfile
that dante.apply() writes, so this is the single place that knows the right
order: render configs, write pwdfile, signal each daemon.
"""

from sqlalchemy.orm import Session

from . import dante, squid


def apply_all(session: Session) -> dict[str, dict[str, int | bool]]:
    """Re-render both proxies and SIGHUP each. Never raises."""
    return {
        "dante": dante.apply(session),
        "squid": squid.apply(session),
    }
