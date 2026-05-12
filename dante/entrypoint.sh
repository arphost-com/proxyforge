#!/usr/bin/env bash
# proxyforge dante entrypoint.
#
# Responsibilities:
#   1. Make sure /etc/dante exists with a usable danted.conf and pwdfile.
#   2. Drop to the dante user and run danted in the foreground.
#
# Why drop to dante here instead of relying on `user.notprivileged`:
# danted's `user.notprivileged` only changes the *effective* UID — the real
# and saved UIDs remain root. That makes the backend container (which runs
# as UID 1001) unable to send SIGHUP for hot reloads (EPERM). By running
# danted as dante from PID 1, real UID == 1001 throughout and the backend's
# kill(SIGHUP) succeeds. Port 1080 is unprivileged, so root is not needed.

set -euo pipefail

CONF_DIR=/etc/dante
CONF=${CONF_DIR}/danted.conf
PWDFILE=${CONF_DIR}/pwdfile
PIDFILE=${CONF_DIR}/danted.pid
DEFAULT_CONF=/usr/local/share/proxyforge/default-danted.conf

mkdir -p "$CONF_DIR"
chown dante:dante "$CONF_DIR"

# First-boot bootstrap. Once the backend starts it will overwrite both files.
if [[ ! -f "$CONF" ]]; then
    echo "[entrypoint] no $CONF yet, installing default" >&2
    install -m 0644 -o dante -g dante "$DEFAULT_CONF" "$CONF"
fi
if [[ ! -f "$PWDFILE" ]]; then
    echo "[entrypoint] no $PWDFILE yet, creating empty one" >&2
    install -m 0640 -o dante -g dante /dev/null "$PWDFILE"
fi

# Pidfile is rewritten on every start; clear stale entries.
rm -f "$PIDFILE"

echo "[entrypoint] starting danted as dante" >&2
exec runuser -u dante -- /usr/sbin/danted -f "$CONF" -p "$PIDFILE"
