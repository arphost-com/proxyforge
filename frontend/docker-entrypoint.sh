#!/bin/sh
# Render /etc/nginx/nginx.conf from nginx.conf.template based on
# PROXYFORGE_SSL_MODE (disabled|enabled). When enabled, expects
# /etc/proxyforge/certs/{fullchain,privkey}.pem to exist (mounted from
# the host's ./certs/).
set -eu

TEMPLATE=/etc/nginx/nginx.conf.template
OUT=/etc/nginx/nginx.conf
CERT_DIR=/etc/proxyforge/certs
MODE="${PROXYFORGE_SSL_MODE:-disabled}"

# Shared "app" location body — what the SPA + API proxy block looks like.
# Reused by the plain-HTTP server and the HTTPS server.
APP_BODY=$(cat <<'EOF'
location /api/ {
    proxy_pass         http://backend;
    proxy_http_version 1.1;
    proxy_set_header   Host              $host;
    proxy_set_header   X-Real-IP         $remote_addr;
    proxy_set_header   X-Forwarded-For   $proxy_add_x_forwarded_for;
    proxy_set_header   X-Forwarded-Proto $scheme;
    proxy_read_timeout 30s;
}

location /pac/ {
    proxy_pass         http://backend;
    proxy_http_version 1.1;
    proxy_set_header   Host              $host;
    proxy_set_header   X-Real-IP         $remote_addr;
    proxy_set_header   X-Forwarded-For   $proxy_add_x_forwarded_for;
}

location / {
    root /usr/share/nginx/html;
    try_files $uri $uri/ /index.html;
}
EOF
)

REDIRECT_BODY='location / { return 301 https://$host$request_uri; }'

if [ "${MODE}" = "enabled" ]; then
  if [ ! -s "${CERT_DIR}/fullchain.pem" ] || [ ! -s "${CERT_DIR}/privkey.pem" ]; then
    echo "PROXYFORGE_SSL_MODE=enabled but no cert at ${CERT_DIR}/." >&2
    echo "Run ./start.sh cert self-signed [hostname]  OR" >&2
    echo "    ./start.sh cert letsencrypt <domain> <email>" >&2
    exit 1
  fi

  SSL_SERVER=$(cat <<EOF
server {
    listen 8443 ssl;
    http2  on;
    server_name _;

    ssl_certificate     ${CERT_DIR}/fullchain.pem;
    ssl_certificate_key ${CERT_DIR}/privkey.pem;
    ssl_protocols       TLSv1.2 TLSv1.3;
    ssl_ciphers         HIGH:!aNULL:!MD5;
    ssl_session_cache   shared:SSL:10m;
    ssl_session_timeout 1d;

    add_header Strict-Transport-Security "max-age=15552000; includeSubDomains" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-Frame-Options "DENY" always;
    add_header Referrer-Policy "same-origin" always;

    location = /healthz {
        access_log off;
        return 200 "ok\n";
    }

${APP_BODY}
}
EOF
)
  HTTP_BODY="${REDIRECT_BODY}"
else
  SSL_SERVER=""
  HTTP_BODY="${APP_BODY}"
fi

# Substitute. We pipe through three perl invocations to keep multiline
# replacement readable and avoid sed escaping nightmares.
export APP_BODY SSL_SERVER HTTP_BODY
perl -0777 -pe '
  s|__HTTP_BODY__|$ENV{HTTP_BODY}|g;
  s|__SSL_SERVER__|$ENV{SSL_SERVER}|g;
' "${TEMPLATE}" > "${OUT}"

# Make sure the acme webroot exists even when unused so nginx -t passes.
mkdir -p /var/www/acme

echo "[entrypoint] PROXYFORGE_SSL_MODE=${MODE}"
nginx -t

exec "$@"
