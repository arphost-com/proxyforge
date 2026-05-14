"""Tiny CLI for `start.sh reload`."""

import sys

from .db import SessionLocal
from .services import proxies


def reload_proxies() -> int:
    with SessionLocal() as session:
        result = proxies.apply_all(session)
    print(result)
    ok = result["dante"].get("reloaded") and result["squid"].get("reloaded")
    return 0 if ok else 1


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python -m app.cli <reload-proxies|reload-dante>", file=sys.stderr)
        return 2
    cmd = sys.argv[1]
    if cmd in ("reload-proxies", "reload-dante"):
        return reload_proxies()
    print(f"unknown command: {cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
