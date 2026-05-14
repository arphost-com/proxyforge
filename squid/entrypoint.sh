#!/usr/bin/env bash
# proxyforge squid entrypoint.
#
# Drops to the proxy user (UID 1001) so SIGHUP from the backend container
# (also UID 1001) reaches us — same pattern as dante/entrypoint.sh.

set -euo pipefail

CONF_DIR=/etc/dante
CONF=${CONF_DIR}/squid.conf
PIDFILE=${CONF_DIR}/squid.pid
DEFAULT_CONF=/usr/local/share/proxyforge/default-squid.conf
SHARED_LOG_DIR=/var/log/proxyforge

mkdir -p "$CONF_DIR"
chown proxy:proxy "$CONF_DIR" 2>/dev/null || true

# Shared logs volume — fresh volumes come up root-owned. proxy needs to
# write here so the backend (also UID 1001) can tail the access log.
mkdir -p "$SHARED_LOG_DIR"
chown proxy:proxy "$SHARED_LOG_DIR" 2>/dev/null || true
chmod 0755 "$SHARED_LOG_DIR" 2>/dev/null || true

# First-boot bootstrap. Backend overwrites this on its own startup.
if [[ ! -f "$CONF" ]]; then
    echo "[entrypoint] no $CONF yet, installing default" >&2
    install -m 0644 -o proxy -g proxy "$DEFAULT_CONF" "$CONF"
fi

rm -f "$PIDFILE"

# Forward log files to the container's stdout/stderr so `docker compose logs`
# shows them. We can't symlink the files into /dev/{stdout,stderr} because
# squid resolves symlinks during its pre-flight privilege check and stat()s
# /dev, which isn't writable by `proxy`. Tail in the background instead; the
# tail processes are reaped by tini when squid exits.
LOG_DIR=/var/log/squid
install -m 0640 -o proxy -g proxy /dev/null "${LOG_DIR}/access.log"
install -m 0640 -o proxy -g proxy /dev/null "${LOG_DIR}/cache.log"
tail -F -n 0 "${LOG_DIR}/access.log" &
tail -F -n 0 "${LOG_DIR}/cache.log" >&2 &

echo "[entrypoint] starting squid as proxy" >&2
# -N = no daemon (foreground); -f = config; -YC = quiet startup
exec runuser -u proxy -- /usr/sbin/squid -N -f "$CONF" -YC
