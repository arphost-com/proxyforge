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

# Dante's `user.privileged` directive needs to start as root and drop privs
# itself, so we keep root entrypoint and let danted handle the drop.
USER root

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD /usr/local/bin/healthcheck.sh

ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/entrypoint.sh"]
