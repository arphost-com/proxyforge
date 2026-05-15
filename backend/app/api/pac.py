"""PAC (Proxy Auto-Config) endpoint.

Browsers and OS proxy stacks fetch a `.pac` URL without credentials before
they pick a proxy. We expose one that points at our HTTP CONNECT proxy with
the SOCKS5 instance as a fallback for the few clients (older curl, ssh) that
prefer SOCKS. The auth challenge happens at the proxy itself, not in the PAC.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ..config import settings
from ..deps import db
from ..services import app_settings

router = APIRouter(prefix="/pac", tags=["pac"])


_PAC_TEMPLATE = """\
// proxyforge auto-config — fetched by browsers before any traffic flows.
// Authentication happens at the proxy, not here.
function FindProxyForURL(url, host) {{
    // Send local addresses direct so RFC1918 / link-local don't bounce off
    // the proxy.
    if (isPlainHostName(host)
            || shExpMatch(host, "*.local")
            || isInNet(host, "10.0.0.0", "255.0.0.0")
            || isInNet(host, "172.16.0.0", "255.240.0.0")
            || isInNet(host, "192.168.0.0", "255.255.0.0")
            || isInNet(host, "127.0.0.0", "255.0.0.0")) {{
        return "DIRECT";
    }}
    return "PROXY {proxy_host}:{http_port}; "
         + "SOCKS5 {proxy_host}:{socks_port}; "
         + "DIRECT";
}}
"""


def _proxy_host(request: Request, session: Session) -> str:
    configured = app_settings.get_public_proxy_host(session)
    if configured:
        return configured
    # Fall back to the inbound host header (minus any port). Works for the
    # common case where the user pastes `http://<docker02>:8088/pac/...` into
    # their browser — the PAC will then point right back at the same host.
    host = request.headers.get("host", "").split(":")[0]
    return host or "proxy.local"


@router.get("/proxy.pac")
def proxy_pac(
    request: Request,
    session: Annotated[Session, Depends(db)],
) -> Response:
    body = _PAC_TEMPLATE.format(
        proxy_host=_proxy_host(request, session),
        http_port=settings.squid_http_port,
        socks_port=1080,
    )
    return Response(
        content=body,
        media_type="application/x-ns-proxy-autoconfig",
        headers={"Cache-Control": "no-store"},
    )
