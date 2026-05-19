"""Tiny in-place migrator for additive SQLite schema changes.

We don't use Alembic — the app is small and `Base.metadata.create_all`
covers new tables. The two things it doesn't handle are:

  1. Adding columns to existing tables → handled by `_ADDITIONS`.
  2. Adding indexes that didn't exist when the table was first created
     → handled by `_INDEXES` (idempotent CREATE INDEX IF NOT EXISTS).

Both lists are append-only. Each entry runs at most once per DB.
"""

import logging

from sqlalchemy import text
from sqlalchemy.engine import Engine

log = logging.getLogger(__name__)

# Each entry: (table, column, full DDL fragment after `ADD COLUMN`).
_ADDITIONS: list[tuple[str, str, str]] = [
    ("admin_users", "totp_secret",      "totp_secret VARCHAR(64)"),
    ("admin_users", "totp_enrolled_at", "totp_enrolled_at DATETIME"),
]

# (index_name, full DDL — must include IF NOT EXISTS so it's safe to re-run).
_INDEXES: list[tuple[str, str]] = [
    ("uq_socks_users_username_global",
     "CREATE UNIQUE INDEX IF NOT EXISTS uq_socks_users_username_global "
     "ON socks_users(username)"),
]


def _columns(engine: Engine, table: str) -> set[str]:
    with engine.begin() as conn:
        # nosemgrep: python.sqlalchemy.security.audit.avoid-sqlalchemy-text.avoid-sqlalchemy-text
        # `table` is always a literal from the _ADDITIONS module-level constant
        # below — never user input. SQLite's PRAGMA does not accept bound
        # parameters for the table name, so f-string is the only option.
        rows = conn.execute(text(f"PRAGMA table_info({table})")).fetchall()  # nosec B608
    return {r[1] for r in rows}


def run(engine: Engine) -> None:
    for table, column, ddl in _ADDITIONS:
        if column in _columns(engine, table):
            continue
        log.warning("migration: adding %s.%s", table, column)
        with engine.begin() as conn:
            # nosemgrep: python.sqlalchemy.security.audit.avoid-sqlalchemy-text.avoid-sqlalchemy-text
            # `table` / `ddl` come from the static _ADDITIONS list above. SQLite
            # ALTER TABLE does not accept bound parameters for identifiers.
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {ddl}"))  # nosec B608

    for name, ddl in _INDEXES:
        log.info("migration: ensuring index %s", name)
        with engine.begin() as conn:
            conn.execute(text(ddl))
