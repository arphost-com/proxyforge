"""Test bootstrap.

Sets the env vars Settings requires *before* importing the app, so each test
session boots against a temp dir.
"""

import os
import secrets
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="proxyforge-test-"))
os.environ.setdefault("PROXYFORGE_JWT_SECRET", secrets.token_hex(32))
os.environ.setdefault("PROXYFORGE_BOOTSTRAP_ADMIN_PASSWORD", "test-password-123")
os.environ.setdefault("PROXYFORGE_BOOTSTRAP_ADMIN_EMAIL", "test-admin@example.com")
os.environ.setdefault("PROXYFORGE_DATA_DIR", str(_tmp / "data"))
os.environ.setdefault("PROXYFORGE_DANTE_DIR", str(_tmp / "etc-dante"))
os.environ.setdefault("PROXYFORGE_DANTE_PIDFILE", str(_tmp / "etc-dante" / "danted.pid"))
