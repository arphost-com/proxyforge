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
    password: str | None = Field(default=None, min_length=10, max_length=256)
    enabled: bool | None = None


class AdminUserOut(_ORM):
    id: int
    email: EmailStr
    is_platform_admin: bool
    tenant_id: int | None
    enabled: bool
    created_at: datetime


# --- Tenants ----------------------------------------------------------------


class TenantIn(BaseModel):
    slug: str = Field(min_length=3, max_length=32)
    name: str = Field(min_length=1, max_length=128)

    @field_validator("slug")
    @classmethod
    def _slug_ok(cls, v: str) -> str:
        if not SLUG_RE.fullmatch(v):
            raise ValueError("slug must be lowercase letters, digits, single dashes")
        if "__" in v:
            raise ValueError("slug must not contain '__' (reserved as namespace separator)")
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
        if "__" in v:
            raise ValueError("username must not contain '__' (reserved as namespace separator)")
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
