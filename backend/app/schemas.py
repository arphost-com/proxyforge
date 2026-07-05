import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,30}[a-z0-9]$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,30}[a-z0-9]$")


class _ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Auth -------------------------------------------------------------------


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class LoginChallenge(BaseModel):
    """Returned by /login when the admin has TOTP enrolled — UI must
    follow up with /login-2fa carrying this token + the 6-digit code."""
    needs_2fa: bool = True
    challenge_token: str


class Login2FAIn(BaseModel):
    challenge_token: str
    code: str = Field(min_length=6, max_length=12)  # 6 digits OR recovery (10 hex)
    is_recovery: bool = False


class TotpBeginOut(BaseModel):
    secret: str
    otpauth_uri: str
    recovery_codes: list[str]


class TotpConfirmIn(BaseModel):
    code: str = Field(min_length=6, max_length=6)


class TotpDisableIn(BaseModel):
    password: str = Field(min_length=1, max_length=256)
    code: str = Field(min_length=6, max_length=12)
    is_recovery: bool = False


class SecurityStatusOut(BaseModel):
    totp_enabled: bool
    totp_enrolled_at: datetime | None
    recovery_codes_remaining: int


class MeOut(BaseModel):
    id: int
    email: EmailStr
    is_platform_admin: bool
    tenant_id: int | None
    tenant_slug: str | None


# --- Admin users ------------------------------------------------------------


class AdminUserIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=256)
    is_platform_admin: bool = False
    tenant_id: int | None = None


class AdminUserPatch(BaseModel):
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=10, max_length=256)
    enabled: bool | None = None


class AdminUserOut(_ORM):
    id: int
    email: EmailStr
    is_platform_admin: bool
    tenant_id: int | None
    enabled: bool
    created_at: datetime


# --- API tokens -------------------------------------------------------------


class ApiTokenIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)


class ApiTokenOut(_ORM):
    id: int
    name: str
    prefix: str
    enabled: bool
    created_at: datetime
    last_used_at: datetime | None


class ApiTokenCreatedOut(ApiTokenOut):
    """Returned exactly once at creation. Contains the plaintext token —
    after the response is sent we only keep its sha256 hash."""

    token: str


# --- Tenants ----------------------------------------------------------------


class TenantIn(BaseModel):
    slug: str = Field(min_length=3, max_length=32)
    name: str = Field(min_length=1, max_length=128)

    @field_validator("slug")
    @classmethod
    def _slug_ok(cls, v: str) -> str:
        if not SLUG_RE.fullmatch(v):
            raise ValueError("slug must be lowercase letters, digits, single dashes")
        return v


class TenantOut(_ORM):
    id: int
    slug: str
    name: str
    enabled: bool
    created_at: datetime


# --- SOCKS users ------------------------------------------------------------


class SocksUserIn(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=8, max_length=256)
    ip_allowlist: str = ""

    @field_validator("username")
    @classmethod
    def _username_ok(cls, v: str) -> str:
        if not USERNAME_RE.fullmatch(v):
            raise ValueError("username must be lowercase letters, digits, _ or -")
        return v


class SocksUserPatch(BaseModel):
    password: str | None = Field(default=None, min_length=8, max_length=256)
    enabled: bool | None = None
    ip_allowlist: str | None = None


class SocksUserOut(_ORM):
    id: int
    tenant_id: int
    username: str
    enabled: bool
    ip_allowlist: str
    created_at: datetime


# --- Usage / stats ----------------------------------------------------------


class UserUsageOut(BaseModel):
    user_id: int
    username: str
    bytes_total: int
    conn_count: int
    last_seen: datetime | None
    last_src_ip: str | None


class TenantUsageOut(BaseModel):
    tenant_id: int
    bytes_total: int
    conn_count: int
    users: list[UserUsageOut]


# --- Client portal ----------------------------------------------------------


class ClientLoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class ClientMeOut(BaseModel):
    id: int
    username: str
    tenant_slug: str
    tenant_name: str
    ip_allowlist: str
    bytes_total: int
    conn_count: int
    last_seen: datetime | None
    last_src_ip: str | None


class ClientRotateIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=8, max_length=256)
