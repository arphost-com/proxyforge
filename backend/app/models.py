from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    socks_users: Mapped[list["SocksUser"]] = relationship(back_populates="tenant", cascade="all, delete-orphan")
    admins: Mapped[list["AdminUser"]] = relationship(back_populates="tenant")


class AdminUser(Base):
    """A human who can sign into the admin UI.

    `tenant_id IS NULL` ⇒ platform admin (sees everything).
    `tenant_id` set ⇒ tenant admin scoped to one tenant.
    """

    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_platform_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    # TOTP — null until the admin enrols.
    totp_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)
    totp_enrolled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    tenant: Mapped[Tenant | None] = relationship(back_populates="admins")
    recovery_codes: Mapped[list["RecoveryCode"]] = relationship(
        back_populates="admin", cascade="all, delete-orphan"
    )

    @property
    def totp_enabled(self) -> bool:
        return self.totp_secret is not None and self.totp_enrolled_at is not None


class RecoveryCode(Base):
    """Single-use TOTP recovery codes. Stored bcrypt-hashed; marked
    `used_at` the moment one is consumed.
    """

    __tablename__ = "recovery_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    admin_id: Mapped[int] = mapped_column(ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False)
    code_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    admin: Mapped[AdminUser] = relationship(back_populates="recovery_codes")


class ApiToken(Base):
    """Bearer token for programmatic /api/* access.

    Issued to an AdminUser; inherits that admin's authz scope (platform
    vs tenant). The plaintext token is shown to the operator exactly once
    at creation — we keep only `prefix` (visible identifier) and
    `secret_hash` (sha256 of the full token).
    """

    __tablename__ = "api_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    admin_id: Mapped[int] = mapped_column(
        ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    prefix: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    secret_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    admin: Mapped["AdminUser"] = relationship()


class SocksUser(Base):
    """A SOCKS-proxy credential. NOT a Linux user."""

    __tablename__ = "socks_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    # Globally unique. Clients log into the proxy with this bare value —
    # no tenant prefix, no namespace separator.
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    # bcrypt hash, htpasswd-compatible — written verbatim into the pwdfile.
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Comma-separated CIDRs. Empty = any source allowed.
    ip_allowlist: Mapped[str] = mapped_column(String(1024), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    tenant: Mapped[Tenant] = relationship(back_populates="socks_users")
    usage: Mapped["UserUsage"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class ConnectionEvent(Base):
    """One row per parsed squid access.log line that we attribute to a
    known SocksUser. Kept lean — sparkline + recent-activity queries hit
    this table; long-term totals come from UserUsage."""

    __tablename__ = "connection_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("socks_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    proxy_kind: Mapped[str] = mapped_column(String(8), nullable=False)  # "http" or "socks"
    src_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dst: Mapped[str | None] = mapped_column(String(255), nullable=True)
    bytes_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)


class UserUsage(Base):
    """Per-user rollup, updated synchronously with every parsed event so
    the UI can render usage without scanning ConnectionEvent."""

    __tablename__ = "user_usage"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("socks_users.id", ondelete="CASCADE"), primary_key=True
    )
    bytes_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    conn_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_src_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)

    user: Mapped[SocksUser] = relationship(back_populates="usage")


class AppSetting(Base):
    """Operational config the platform admin edits from the UI.

    Each row shadows a single env-default. If a key is absent, the
    accessor in `services/app_settings.py` falls back to the env value
    so legacy `.env`-only deployments keep working.
    """

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(4096), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class LogCursor(Base):
    """Where the tailer left off in a given log file. Persisted so we
    don't double-count after a backend restart."""

    __tablename__ = "log_cursors"

    path: Mapped[str] = mapped_column(String(255), primary_key=True)
    inode: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    offset: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )
