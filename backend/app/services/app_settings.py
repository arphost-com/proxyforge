"""Typed accessors for the runtime-editable AppSetting store.

Each setting has:
  - a DB key,
  - an env-derived default (so a fresh install reads from `.env` until
    the operator overrides via the UI),
  - and an enum-style allowed-value check where appropriate.

Call sites should use `get_<name>(session)` rather than reading
`settings.<field>` directly so a UI edit takes effect on the very next
request.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from sqlalchemy.orm import Session

from ..config import settings as env_settings
from ..models import AppSetting

DANTE_LOG_LEVELS = ("error", "warning", "info", "debug", "iooperation")


@dataclass(frozen=True)
class SettingDef:
    key: str
    env_default: str
    label: str
    description: str
    kind: str = "string"   # string | choice | csv | host
    choices: tuple[str, ...] = ()


# Declarative catalogue — the UI renders one form input per entry.
DEFS: dict[str, SettingDef] = {
    "public_proxy_host": SettingDef(
        key="public_proxy_host",
        env_default=env_settings.public_proxy_host or "",
        label="Public proxy host",
        description=(
            "Hostname or IP your clients should use in PAC files and proxy "
            "configs. Leave blank to infer from the inbound Host header."
        ),
        kind="host",
    ),
    "dante_external": SettingDef(
        key="dante_external",
        env_default=env_settings.dante_external,
        label="Dante external interface",
        description=(
            "Outbound interface dante egresses through. Usually `eth0`."
        ),
    ),
    "dante_log_level": SettingDef(
        key="dante_log_level",
        env_default=env_settings.dante_log_level,
        label="Dante log level",
        description="Verbosity for the SOCKS daemon.",
        kind="choice",
        choices=DANTE_LOG_LEVELS,
    ),
    "cors_origins": SettingDef(
        key="cors_origins",
        env_default=env_settings.cors_origins or "",
        label="CORS origins",
        description=(
            "Comma-separated list of origins allowed to call the API "
            "cross-origin. Empty = same-origin only. Backend restart "
            "required for changes to take effect."
        ),
        kind="csv",
    ),
}


# ---------- read --------------------------------------------------------------


def _row(session: Session, key: str) -> AppSetting | None:
    return session.get(AppSetting, key)


def get_value(session: Session, key: str) -> str:
    if key not in DEFS:
        raise KeyError(f"unknown setting: {key}")
    row = _row(session, key)
    if row is None:
        return DEFS[key].env_default
    return row.value


def get_public_proxy_host(session: Session) -> str:
    return get_value(session, "public_proxy_host")


def get_dante_external(session: Session) -> str:
    return get_value(session, "dante_external")


def get_dante_log_level(session: Session) -> str:
    return get_value(session, "dante_log_level")


def get_cors_origins(session: Session) -> list[str]:
    raw = get_value(session, "cors_origins")
    return [o.strip() for o in raw.split(",") if o.strip()]


def snapshot(session: Session) -> list[dict[str, str | tuple[str, ...]]]:
    """All settings + metadata for the Settings UI."""
    out: list[dict[str, str | tuple[str, ...]]] = []
    for d in DEFS.values():
        out.append({
            "key": d.key,
            "label": d.label,
            "description": d.description,
            "kind": d.kind,
            "choices": d.choices,
            "value": get_value(session, d.key),
            "env_default": d.env_default,
        })
    return out


# ---------- write -------------------------------------------------------------


def _validate(key: str, value: str) -> str:
    d = DEFS[key]
    value = value.strip()
    if d.kind == "choice" and value and value not in d.choices:
        raise ValueError(f"{key}: must be one of {', '.join(d.choices)}")
    if d.kind == "host":
        if value and any(c.isspace() for c in value):
            raise ValueError(f"{key}: cannot contain whitespace")
    return value


def set_values(session: Session, updates: dict[str, str]) -> list[str]:
    """Apply a batch of updates. Returns the list of keys that changed."""
    changed: list[str] = []
    for k, v in updates.items():
        if k not in DEFS:
            raise KeyError(f"unknown setting: {k}")
        v = _validate(k, v)
        existing = _row(session, k)
        if existing is None:
            session.add(AppSetting(key=k, value=v))
            changed.append(k)
        elif existing.value != v:
            existing.value = v
            changed.append(k)
    if changed:
        session.commit()
    return changed


def keys() -> Iterable[str]:
    return DEFS.keys()
