from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PROXYFORGE_", extra="ignore")

    jwt_secret: str = Field(min_length=16)
    bootstrap_admin_email: str = "admin@example.com"
    bootstrap_admin_password: str = Field(min_length=8)

    cors_origins: str = ""

    # Set true once a TLS-terminating reverse proxy is in front. Default off
    # so a plain `./start.sh up` on localhost:8088 still works for dev.
    # When ssl_mode == "enabled" the frontend terminates TLS itself and we
    # auto-promote this to True (see `cookies_must_be_secure`).
    cookie_secure: bool = False

    # disabled | enabled — mirrors the frontend container's
    # PROXYFORGE_SSL_MODE knob so the backend knows whether the public-facing
    # URL is https.
    ssl_mode: str = "disabled"

    data_dir: Path = Path("/data")
    dante_dir: Path = Path("/etc/dante")
    dante_pidfile: Path = Path("/etc/dante/danted.pid")

    # Not a socket bind — this is a config knob the operator copies into the
    # generated danted.conf as `internal: <addr>`. Dante itself does the bind.
    # See README "Security scan suppressions" for the bandit B104 justification.
    dante_internal: str = "0.0.0.0"  # nosec B104
    dante_external: str = "eth0"
    dante_log_level: str = "info"

    # squid (HTTP CONNECT proxy) shares the same /etc/dante volume for
    # config + pwdfile; only its pidfile lives separately.
    squid_pidfile: Path = Path("/etc/dante/squid.pid")
    squid_http_port: int = 3128

    # Public URL the backend advertises in generated PAC files. If empty,
    # the PAC handler infers it from the inbound request host header. Set
    # this once you have a stable LAN address or DNS name pointed at the
    # frontend container.
    public_proxy_host: str = ""

    @property
    def cookies_must_be_secure(self) -> bool:
        # SSL_MODE=enabled means the frontend container terminates TLS, so
        # browser-issued cookies travel over HTTPS regardless of what the
        # operator put in PROXYFORGE_COOKIE_SECURE. Promote silently.
        return self.cookie_secure or self.ssl_mode == "enabled"

    @property
    def db_url(self) -> str:
        return f"sqlite:///{self.data_dir}/proxyforge.sqlite3"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()  # type: ignore[call-arg]
