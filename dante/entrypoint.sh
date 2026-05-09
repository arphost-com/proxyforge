#!/usr/bin/env bash
# proxyforge dante entrypoint.
#
# Responsibilities:
#   1. Make sure /etc/dante exists with a usable danted.conf and pwdfile.
#   2. Run danted in the foreground so docker can supervise it.
#
# Note: danted itself drops privileges to `user.notprivileged` (dante) once
# it has bound the SOCKS port and opened the pwdfile, so we start as root.

set -euo pipefail

CONF_DIR=/etc/dante
CONF=${CONF_DIR}/danted.conf
PWDFILE=${CONF_DIR}/pwdfile
PIDFILE=${CONF_DIR}/danted.pid
DEFAULT_CONF=/usr/local/share/proxyforge/default-danted.conf

mkdir -p "$CONF_DIR"

# First-boot bootstrap. Once the backend starts it will overwrite both files.
if [[ ! -f "$CONF" ]]; then
    echo "[entrypoint] no $CONF yet, installing default" >&2
    install -m 0644 -o root -g root "$DEFAULT_CONF" "$CONF"
fi
if [[ ! -f "$PWDFILE" ]]; then
    echo "[entrypoint] no $PWDFILE yet, creating empty one" >&2
    install -m 0640 -o root -g dante /dev/null "$PWDFILE"
fi

# Pidfile is rewritten on every start; clear stale entries.
rm -f "$PIDFILE"

echo "[entrypoint] starting danted" >&2
# -D would daemonise; we want foreground for docker.
# -p writes the pidfile that the backend reads to send SIGHUP.
exec /usr/sbin/danted -f "$CONF" -p "$PIDFILE"
