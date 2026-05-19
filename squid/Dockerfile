# proxyforge — HTTP CONNECT proxy (squid)
#
# Why squid: gives us HTTP CONNECT + Basic auth, which is the lingua franca
# every browser/OS/CLI tool already supports natively. We reuse the same
# bcrypt htpasswd-style pwdfile dante uses — squid's basic_ncsa_auth helper
# auto-detects bcrypt entries (`$2b$...`).
#
# Runtime model mirrors dante: launched as the proxy user (UID 1001) from
# PID 1 so the backend container (also UID 1001) can SIGHUP for reloads.

FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        squid \
        netcat-openbsd \
        tini \
 && rm -rf /var/lib/apt/lists/*

# The squid package creates a `proxy` user/group with an arbitrary UID. Force
# it to 1001 so it can read the shared pwdfile (which the backend writes as
# UID 1001) and write its own pidfile into the shared /etc/dante volume.
RUN groupmod -g 1001 proxy \
 && usermod -u 1001 -g 1001 proxy

# Squid wants writable cache + log dirs even when caching is disabled. Pre-
# create them with correct ownership; we don't actually cache anything.
# Real files (not symlinks) — squid's start-up privilege check follows
# symlinks and stat()s their target's parent, which fails for /dev/stdout.
# The entrypoint tails them in the background so `docker compose logs squid`
# still streams everything.
RUN mkdir -p /var/spool/squid /var/log/squid /var/run/squid \
 && chown -R proxy:proxy /var/spool/squid /var/log/squid /var/run/squid

COPY --chown=root:root --chmod=0755 entrypoint.sh    /usr/local/bin/entrypoint.sh
COPY --chown=root:root --chmod=0755 healthcheck.sh   /usr/local/bin/healthcheck.sh
COPY --chown=root:root default-squid.conf            /usr/local/share/proxyforge/default-squid.conf

EXPOSE 3128

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD /usr/local/bin/healthcheck.sh

# No trailing `USER` directive on purpose: entrypoint.sh drops to UID 1001
# via `runuser -u proxy --` before exec-ing squid. Root is needed at start so
# entrypoint.sh can chown the shared /etc/dante and /var/log/proxyforge
# volumes on first boot.
# nosemgrep: dockerfile.security.last-user-is-root.last-user-is-root
# nosemgrep: dockerfile.security.missing-user-entrypoint.missing-user-entrypoint
# trivy:ignore:DS002 — see README "Security scan suppressions".
# Tini reaps the squid helper processes (basic_ncsa_auth fork pool).
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/entrypoint.sh"]
