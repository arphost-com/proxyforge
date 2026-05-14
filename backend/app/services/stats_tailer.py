"""Tails squid's access.log, parses each line, and rolls up usage stats
per SocksUser.

Runs in a daemon thread started from the FastAPI lifespan handler. We
deliberately use blocking IO with a `time.sleep` poll loop — the log
file rate is tiny (one line per CONNECT) and asyncio adds nothing here.

Position-tracking:
  - The (inode, offset) pair is checkpointed every ~5 seconds into the
    LogCursor table so a restart resumes where we left off.
  - If the inode changes (rotation, fresh container) we restart from
    offset 0 of the new file.

Squid 'squid' native log format (from access_log ... squid):
  <ts.ms> <elapsed> <client_ip> <action/status> <bytes> <method> <url>
  <ident> <hier/peer> <mime>

We attribute a line to a SocksUser iff `ident` is a known bare username
and `bytes` > 0 (we skip 407 challenge replies and bare denials).
"""

from __future__ import annotations

import logging
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..models import ConnectionEvent, LogCursor, SocksUser, UserUsage

log = logging.getLogger(__name__)

SQUID_LOG_PATH = Path("/var/log/proxyforge/squid-access.log")
POLL_SECONDS = 1.0
CHECKPOINT_EVERY = 5.0  # write the cursor at most this often
MAX_BATCH_LINES = 500   # don't hold a transaction longer than this


def _resolve_username_map(session: Session) -> dict[str, int]:
    """username → user_id for every enabled SocksUser. Cheap to recompute."""
    rows = session.execute(select(SocksUser.username, SocksUser.id)).all()
    return {u: i for u, i in rows}


def _parse_squid_line(line: str) -> dict | None:
    """Squid native format. Returns None if the line is malformed or has
    no authenticated user. Whitespace-delimited; URL doesn't contain
    spaces in CONNECT/HTTP.
    """
    parts = line.strip().split()
    if len(parts) < 10:
        return None
    try:
        ts_s, elapsed_s, client_ip, action_status, bytes_s, method, url, ident, _hier, _mime = parts[:10]
    except ValueError:
        return None
    if ident in ("-", "", None):
        return None
    # action_status is like "TCP_TUNNEL/200" or "TCP_DENIED/407".
    status_code: int | None = None
    if "/" in action_status:
        try: status_code = int(action_status.rsplit("/", 1)[1])
        except ValueError: status_code = None
    try:
        ts = datetime.fromtimestamp(float(ts_s), tz=timezone.utc)
    except (ValueError, OSError):
        return None
    try:
        bytes_total = int(bytes_s)
    except ValueError:
        bytes_total = 0
    try:
        duration_ms = int(elapsed_s)
    except ValueError:
        duration_ms = 0

    return {
        "username": ident,
        "ts": ts,
        "src_ip": client_ip if client_ip != "-" else None,
        "dst": url if url != "-" else None,
        "method": method,
        "bytes_total": bytes_total,
        "duration_ms": duration_ms,
        "status_code": status_code,
    }


def _apply_events(session: Session, parsed: list[dict]) -> int:
    """Insert events + bump rollups for known users. Unknown users are
    silently dropped — they're 407s from invalid auth attempts."""
    if not parsed:
        return 0
    name_to_id = _resolve_username_map(session)
    attributed = 0
    bump: dict[int, dict] = {}  # user_id → {bytes, count, last_seen, last_src_ip}
    for ev in parsed:
        uid = name_to_id.get(ev["username"])
        if uid is None:
            continue
        # Only credit "successful" responses — drop 407 challenge replies and
        # 400/403 denials that don't represent a real session.
        if ev["status_code"] is None or ev["status_code"] >= 400:
            continue
        session.add(ConnectionEvent(
            user_id=uid,
            ts=ev["ts"],
            proxy_kind="http",
            src_ip=ev["src_ip"],
            dst=ev["dst"],
            bytes_total=max(0, ev["bytes_total"]),
            duration_ms=max(0, ev["duration_ms"]),
            status_code=ev["status_code"],
        ))
        b = bump.setdefault(uid, {"bytes": 0, "count": 0, "last_seen": ev["ts"], "last_src_ip": ev["src_ip"]})
        b["bytes"] += max(0, ev["bytes_total"])
        b["count"] += 1
        if ev["ts"] > b["last_seen"]:
            b["last_seen"] = ev["ts"]
            b["last_src_ip"] = ev["src_ip"]
        attributed += 1

    for uid, delta in bump.items():
        usage = session.get(UserUsage, uid)
        if usage is None:
            usage = UserUsage(user_id=uid, bytes_total=0, conn_count=0)
            session.add(usage)
        usage.bytes_total += delta["bytes"]
        usage.conn_count += delta["count"]
        if usage.last_seen is None or delta["last_seen"] > usage.last_seen:
            usage.last_seen = delta["last_seen"]
            usage.last_src_ip = delta["last_src_ip"]
    return attributed


def _load_cursor(session: Session, path: str) -> LogCursor:
    cur = session.get(LogCursor, path)
    if cur is None:
        cur = LogCursor(path=path, inode=0, offset=0)
        session.add(cur)
        session.commit()
    return cur


def _file_inode(path: Path) -> int | None:
    try:
        return os.stat(path).st_ino
    except FileNotFoundError:
        return None


def _read_new_lines(fh, max_lines: int) -> Iterator[str]:
    for _ in range(max_lines):
        line = fh.readline()
        if not line:
            break
        yield line


def _run_once(stop: threading.Event) -> None:
    """One iteration of the tail loop. Opens the file, reads up to
    MAX_BATCH_LINES, parses, commits, returns."""
    path = SQUID_LOG_PATH
    inode = _file_inode(path)
    if inode is None:
        return  # squid hasn't started yet, or the volume isn't mounted

    with SessionLocal() as session:
        cur = _load_cursor(session, str(path))

        if cur.inode != inode:
            # New file (first run or rotation). Start at end so we don't
            # double-count history we may have already ingested.
            with path.open("rb") as fh:
                fh.seek(0, os.SEEK_END)
                cur.inode = inode
                cur.offset = fh.tell()
            session.commit()
            return

        try:
            fh = path.open("r", encoding="utf-8", errors="replace")
        except FileNotFoundError:
            return
        try:
            fh.seek(cur.offset)
            lines = list(_read_new_lines(fh, MAX_BATCH_LINES))
            new_offset = fh.tell()
        finally:
            fh.close()
        if stop.is_set():
            return
        parsed = [p for p in (_parse_squid_line(l) for l in lines) if p]
        if parsed:
            attributed = _apply_events(session, parsed)
            if attributed:
                log.debug("stats_tailer: attributed %d events", attributed)
        cur.offset = new_offset
        session.commit()


_stop_event = threading.Event()
_thread: threading.Thread | None = None


def _loop() -> None:
    log.info("stats_tailer: started, watching %s", SQUID_LOG_PATH)
    while not _stop_event.is_set():
        try:
            _run_once(_stop_event)
        except Exception:  # noqa: BLE001 — never let the tailer die
            log.exception("stats_tailer: iteration failed")
        _stop_event.wait(POLL_SECONDS)
    log.info("stats_tailer: stopped")


def start() -> None:
    """Idempotent — only spawn the thread once per process."""
    global _thread
    if _thread is not None and _thread.is_alive():
        return
    _stop_event.clear()
    _thread = threading.Thread(target=_loop, name="stats-tailer", daemon=True)
    _thread.start()


def stop() -> None:
    _stop_event.set()
