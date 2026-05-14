"""Tiny in-place migrator for additive SQLite schema changes.

We don't use Alembic — the app is small and `Base.metadata.create_all`
covers new tables. The one thing it doesn't handle is adding columns to
existing tables, which is what this module is for.

Pattern: declare each additive change as a `(table, column, ddl)` tuple
and apply it iff the column doesn't already exist. Idempotent.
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


def _columns(engine: Engine, table: str) -> set[str]:
    with engine.begin() as conn:
        rows = conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
    return {r[1] for r in rows}


def run(engine: Engine) -> None:
    for table, column, ddl in _ADDITIONS:
        if column in _columns(engine, table):
            continue
        log.warning("migration: adding %s.%s", table, column)
        with engine.begin() as conn:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {ddl}"))
