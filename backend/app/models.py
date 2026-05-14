from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint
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


class SocksUser(Base):
    """A SOCKS-proxy credential. NOT a Linux user."""

    __tablename__ = "socks_users"
    __table_args__ = (UniqueConstraint("tenant_id", "username", name="uq_socks_users_tenant_username"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    username: Mapped[str] = mapped_column(String(64), nullable=False)
    # bcrypt hash, htpasswd-compatible — written verbatim into the pwdfile.
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Comma-separated CIDRs. Empty = any source allowed.
    ip_allowlist: Mapped[str] = mapped_column(String(1024), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    tenant: Mapped[Tenant] = relationship(back_populates="socks_users")

    @property
    def pwdfile_username(self) -> str:
        # Namespaced so two tenants can both have a user named "alice".
        # `__` is illegal in bare usernames per our validation.
        return f"{self.tenant.slug}__{self.username}"
