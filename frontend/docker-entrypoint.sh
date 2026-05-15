#!/bin/sh
# proxyforge frontend entrypoint.
#
# What this does, in order:
#   1. If no TLS cert is in /etc/proxyforge/certs/, generate a self-signed
#      one so HTTPS just works on first boot (no .env editing required).
#   2. Render /etc/nginx/nginx.conf from the template with both an HTTP
#      server (PROXYFORGE_HTTP_PORT) and an HTTPS server (PROXYFORGE_HTTPS_PORT).
#      HTTP does NOT redirect to HTTPS unless PROXYFORGE_TLS_REDIRECT=1.
#   3. Start a background watcher that runs `nginx -s reload` whenever the
#      cert files change — lets the backend swap certs in without a restart.
#   4. exec nginx in the foreground.
set -eu

CERT_DIR=/etc/proxyforge/certs
FULLCHAIN="${CERT_DIR}/fullchain.pem"
PRIVKEY="${CERT_DIR}/privkey.pem"
TEMPLATE=/etc/nginx/nginx.conf.template
OUT=/etc/nginx/nginx.conf
REDIRECT="${PROXYFORGE_TLS_REDIRECT:-0}"

mkdir -p /var/www/acme "${CERT_DIR}"

# ---------- 1. bootstrap self-signed if missing -----------------------------
if [ ! -s "${FULLCHAIN}" ] || [ ! -s "${PRIVKEY}" ]; then
  HOSTNAME="${PROXYFORGE_PUBLIC_PROXY_HOST:-$(hostname -f 2>/dev/null || hostname)}"
  echo "[entrypoint] no TLS cert found — generating self-signed for CN=${HOSTNAME}"
  cat > /tmp/openssl.cnf <<EOF
[req]
default_bits       = 2048
prompt             = no
default_md         = sha256
distinguished_name = dn
req_extensions     = req_ext

[dn]
CN = ${HOSTNAME}
O  = proxyforge (self-signed)

[req_ext]
subjectAltName   = @alt_names
keyUsage         = critical, digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth

[alt_names]
DNS.1 = ${HOSTNAME}
DNS.2 = localhost
IP.1  = 127.0.0.1
EOF
  openssl req -x509 -nodes -newkey rsa:2048 -days 825 \
    -keyout "${PRIVKEY}" \
    -out    "${FULLCHAIN}" \
    -config /tmp/openssl.cnf \
    -extensions req_ext 2>/dev/null
  chmod 0644 "${FULLCHAIN}"
  chmod 0600 "${PRIVKEY}"
  printf 'self-signed %s\n' "${HOSTNAME}" > "${CERT_DIR}/.mode" 2>/dev/null || true
fi

# ---------- 2. render nginx.conf -------------------------------------------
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

if [ "${REDIRECT}" = "1" ]; then
  HTTP_BODY='location / { return 301 https://$host$request_uri; }'
else
  HTTP_BODY="${APP_BODY}"
fi

SSL_SERVER=$(cat <<EOF
server {
    listen 8443 ssl;
    http2  on;
    server_name _;

    ssl_certificate     ${FULLCHAIN};
    ssl_certificate_key ${PRIVKEY};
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

export HTTP_BODY SSL_SERVER
perl -0777 -pe '
  s|__HTTP_BODY__|$ENV{HTTP_BODY}|g;
  s|__SSL_SERVER__|$ENV{SSL_SERVER}|g;
' "${TEMPLATE}" > "${OUT}"

echo "[entrypoint] redirect_http_to_https=${REDIRECT}"
nginx -t

# ---------- 3. background cert-change watcher ------------------------------
# Reload nginx whenever the backend (or the operator) replaces the cert.
# inotifywait is in inotify-tools; we install it in the Dockerfile.
(
  # Wait briefly so nginx has a master pid before our first reload signal.
  while ! pgrep -x nginx >/dev/null 2>&1; do sleep 0.5; done
  while inotifywait -qq -e close_write -e moved_to -e create "${CERT_DIR}"; do
    if [ -s "${FULLCHAIN}" ] && [ -s "${PRIVKEY}" ]; then
      echo "[cert-watch] cert files changed — reloading nginx"
      nginx -s reload 2>/dev/null || true
    fi
  done
) &

# ---------- 4. exec nginx in foreground ------------------------------------
exec "$@"
