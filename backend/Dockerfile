# proxyforge backend image
#
# - python:3.13-slim, non-root, HEALTHCHECK (per arphost-com/CLAUDE.md).
# - Mounts two volumes at runtime:
#     /data       — sqlite database lives here
#     /etc/dante  — shared with the dante container; we render danted.conf
#                   and pwdfile here, then SIGHUP danted's pid.

FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# procps gives us `kill` (SIGHUP); curl is handy in healthchecks.
# certbot lets the platform admin issue/renew Let's Encrypt certs from
# the UI using HTTP-01 webroot challenges served by the frontend nginx.
RUN apt-get update \
 && apt-get install -y --no-install-recommends procps curl certbot \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install -r /app/requirements.txt

# Non-root runtime user. UID matches dante's so files written into the shared
# volume are owned consistently across containers.
RUN groupadd --system --gid 1001 proxyforge \
 && useradd  --system --uid 1001 --gid 1001 --no-create-home \
        --shell /usr/sbin/nologin proxyforge

COPY --chown=proxyforge:proxyforge app /app/app

USER proxyforge

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/healthz || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
