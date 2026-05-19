# proxyforge — Dante SOCKS server image
#
# - Built from Debian slim because dante-server + libpam-pwdfile are packaged.
# - Runs as a non-root user with a HEALTHCHECK (per arphost-com/CLAUDE.md).
# - Reads /etc/dante/danted.conf and /etc/dante/pwdfile from a shared volume
#   that the backend container also mounts and writes.
# - Writes its pid to /etc/dante/danted.pid so the backend (sharing the PID
#   namespace) can `kill -HUP` for hot reloads.

FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        dante-server \
        libpam-pwdfile \
        netcat-openbsd \
        tini \
 && rm -rf /var/lib/apt/lists/*

# Non-root runtime user.
RUN groupadd --system --gid 1001 dante \
 && useradd  --system --uid 1001 --gid 1001 --no-create-home \
        --shell /usr/sbin/nologin dante

# Shared config dir. The backend writes here; we read.
RUN mkdir -p /etc/dante \
 && chown dante:dante /etc/dante \
 && chmod 0755 /etc/dante

# PAM stack used by `socksmethod: pam`. Reads /etc/dante/pwdfile (htpasswd
# format) which the backend manages atomically.
COPY --chown=root:root pam.d/sockd /etc/pam.d/sockd

COPY --chown=root:root --chmod=0755 entrypoint.sh    /usr/local/bin/entrypoint.sh
COPY --chown=root:root --chmod=0755 healthcheck.sh   /usr/local/bin/healthcheck.sh
COPY --chown=root:root --chmod=0755 default-danted.conf /usr/local/share/proxyforge/default-danted.conf

EXPOSE 1080

# `USER root` is intentional: entrypoint.sh drops to UID 1001 via
# `runuser -u dante --` before exec-ing danted. We need root briefly so
# entrypoint.sh can chown the shared /etc/dante volume on first boot.
# nosemgrep: dockerfile.security.last-user-is-root.last-user-is-root
# nosemgrep: dockerfile.security.missing-user-entrypoint.missing-user-entrypoint
# trivy:ignore:DS002 — see README "Security scan suppressions".
USER root

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD /usr/local/bin/healthcheck.sh

ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/entrypoint.sh"]
