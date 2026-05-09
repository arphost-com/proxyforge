"""Tiny CLI for `start.sh reload`."""

import sys

from .db import SessionLocal
from .services import dante


def reload_dante() -> int:
    with SessionLocal() as session:
        result = dante.apply(session)
    print(result)
    return 0 if result.get("reloaded") else 1


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python -m app.cli <reload-dante>", file=sys.stderr)
        return 2
    cmd = sys.argv[1]
    if cmd == "reload-dante":
        return reload_dante()
    print(f"unknown command: {cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
