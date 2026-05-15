#!/usr/bin/env bash
# proxyforge cert helper.
#
# Generates the TLS material the frontend nginx serves on PROXYFORGE_HTTPS_PORT.
# Two modes:
#   self-signed    fast, offline, anything goes — browsers will warn.
#   letsencrypt    real cert. Needs a public DNS name pointing at this host
#                  and port 80 reachable from the internet during issuance.
#
# Writes:
#   certs/fullchain.pem   public cert chain (or self-signed leaf)
#   certs/privkey.pem     private key, mode 0600
#   certs/.mode           one of: self-signed | letsencrypt (bookkeeping)
#
# Renewal: `./start.sh cert renew` runs certbot in standalone mode against the
# stored config and restarts the frontend.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CERT_DIR="${REPO_ROOT}/certs"
LE_DIR="${CERT_DIR}/letsencrypt"
FULLCHAIN="${CERT_DIR}/fullchain.pem"
PRIVKEY="${CERT_DIR}/privkey.pem"
MODE_FILE="${CERT_DIR}/.mode"

mkdir -p "${CERT_DIR}"

usage() {
  cat >&2 <<EOF
Usage:
  ./start.sh cert self-signed [hostname]
  ./start.sh cert letsencrypt <domain> <email> [--staging]
  ./start.sh cert renew
  ./start.sh cert status

self-signed:
  hostname defaults to the system hostname. Cert is valid for 825 days,
  with hostname + 'localhost' + 127.0.0.1 in SANs.

letsencrypt:
  Uses certbot standalone on port 80. The frontend container is stopped
  for the duration of the run and restarted afterwards. Port 80 on this
  host must be free and reachable from the internet (DNS for <domain>
  must point at this host).

  --staging hits the Let's Encrypt staging CA — use for testing so you
  don't burn rate limits. Drop the flag for the real cert.

renew:
  Runs 'certbot renew' against the persisted LE config. Safe to schedule
  from cron.
EOF
  exit 2
}

# Stop / start the frontend so certbot standalone can grab :80.
# Idempotent — no-op if compose isn't running.
frontend_down() {
  if docker compose -f "${REPO_ROOT}/docker-compose.yml" ps --status running --services 2>/dev/null | grep -qx frontend; then
    echo "[cert] stopping frontend so certbot can bind :80"
    docker compose -f "${REPO_ROOT}/docker-compose.yml" stop frontend >/dev/null
    FRONTEND_WAS_UP=1
  fi
}
frontend_up_if_needed() {
  if [[ "${FRONTEND_WAS_UP:-0}" == "1" ]]; then
    echo "[cert] starting frontend back up"
    docker compose -f "${REPO_ROOT}/docker-compose.yml" start frontend >/dev/null
  fi
}

# Drop the rendered fullchain/privkey from the LE live dir into ./certs/.
# Certbot writes symlinks; we copy the resolved files so the nginx container
# (read-only mount) sees real files, not dangling symlinks.
publish_le_cert() {
  local domain="$1"
  local live="${LE_DIR}/live/${domain}"
  if [[ ! -f "${live}/fullchain.pem" || ! -f "${live}/privkey.pem" ]]; then
    echo "[cert] ERROR: expected ${live}/{fullchain,privkey}.pem after certbot run" >&2
    return 1
  fi
  install -m 0644 "${live}/fullchain.pem" "${FULLCHAIN}"
  install -m 0600 "${live}/privkey.pem"   "${PRIVKEY}"
  echo "letsencrypt ${domain}" > "${MODE_FILE}"
  echo "[cert] published Let's Encrypt cert for ${domain} → ${CERT_DIR}/"
}

cmd_self_signed() {
  local hostname="${1:-$(hostname -f 2>/dev/null || hostname)}"
  echo "[cert] generating self-signed cert for CN=${hostname}"

  # Use the official alpine/openssl image so we don't depend on host openssl.
  docker run --rm \
    -v "${CERT_DIR}:/out" \
    -e CN="${hostname}" \
    alpine:3 sh -c '
      apk add --no-cache openssl >/dev/null
      cat > /tmp/openssl.cnf <<EOF
[req]
default_bits       = 2048
prompt             = no
default_md         = sha256
distinguished_name = dn
req_extensions     = req_ext

[dn]
CN = ${CN}
O  = proxyforge

[req_ext]
subjectAltName = @alt_names
keyUsage       = critical, digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth

[alt_names]
DNS.1 = ${CN}
DNS.2 = localhost
IP.1  = 127.0.0.1
EOF
      openssl req -x509 -nodes -newkey rsa:2048 -days 825 \
        -keyout /out/privkey.pem \
        -out    /out/fullchain.pem \
        -config /tmp/openssl.cnf \
        -extensions req_ext
      chmod 0644 /out/fullchain.pem
      chmod 0600 /out/privkey.pem
    '

  echo "self-signed ${hostname}" > "${MODE_FILE}"
  echo "[cert] wrote ${FULLCHAIN} and ${PRIVKEY} (valid 825d)"
  echo "[cert] set PROXYFORGE_SSL_MODE=enabled in .env and run ./start.sh up"
}

cmd_letsencrypt() {
  local domain="${1:-}"
  local email="${2:-}"
  local staging_flag=""
  shift || true
  shift || true
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --staging) staging_flag="--staging" ;;
      *)         echo "unknown arg: $1" >&2; usage ;;
    esac
    shift
  done

  [[ -z "${domain}" || -z "${email}" ]] && usage

  mkdir -p "${LE_DIR}/etc" "${LE_DIR}/lib" "${LE_DIR}/log"
  # Friendly symlink so publish_le_cert/renew can find the live dir at a
  # predictable path regardless of which inner dir certbot picks.
  ln -snf etc/letsencrypt "${LE_DIR}/_etc" 2>/dev/null || true

  trap frontend_up_if_needed EXIT
  FRONTEND_WAS_UP=0
  frontend_down

  echo "[cert] running certbot for ${domain} (email=${email}) ${staging_flag:+[staging]}"
  docker run --rm \
    -p 80:80 \
    -v "${LE_DIR}/etc:/etc/letsencrypt" \
    -v "${LE_DIR}/lib:/var/lib/letsencrypt" \
    -v "${LE_DIR}/log:/var/log/letsencrypt" \
    certbot/certbot:latest \
    certonly --standalone --non-interactive --agree-tos \
      --email "${email}" \
      -d "${domain}" \
      --preferred-challenges http \
      ${staging_flag}

  # certbot's live dir is /etc/letsencrypt/live/<domain>/ which maps to
  # ${LE_DIR}/etc/live/<domain>/ on the host.
  ln -snf "etc/live/${domain}" "${LE_DIR}/live" 2>/dev/null || true
  # Fall back to the actual path if the symlink trick races.
  if [[ ! -d "${LE_DIR}/live" ]]; then
    LE_DIR_LIVE="${LE_DIR}/etc/live"
  fi

  # publish copies through the symlink chain
  publish_le_cert "${domain}" || {
    # Direct path fallback.
    install -m 0644 "${LE_DIR}/etc/live/${domain}/fullchain.pem" "${FULLCHAIN}"
    install -m 0600 "${LE_DIR}/etc/live/${domain}/privkey.pem"   "${PRIVKEY}"
    echo "letsencrypt ${domain}" > "${MODE_FILE}"
  }

  echo "[cert] set PROXYFORGE_SSL_MODE=enabled and PROXYFORGE_PUBLIC_PROXY_HOST=${domain} in .env"
  echo "[cert] then run ./start.sh up"
}

cmd_renew() {
  if [[ ! -d "${LE_DIR}/etc" ]]; then
    echo "[cert] no Let's Encrypt config found at ${LE_DIR}/etc" >&2
    echo "[cert] run './start.sh cert letsencrypt <domain> <email>' first" >&2
    exit 1
  fi
  local domain
  domain="$(awk '$1=="letsencrypt"{print $2}' "${MODE_FILE}" 2>/dev/null || true)"

  trap frontend_up_if_needed EXIT
  FRONTEND_WAS_UP=0
  frontend_down

  echo "[cert] running certbot renew"
  docker run --rm \
    -p 80:80 \
    -v "${LE_DIR}/etc:/etc/letsencrypt" \
    -v "${LE_DIR}/lib:/var/lib/letsencrypt" \
    -v "${LE_DIR}/log:/var/log/letsencrypt" \
    certbot/certbot:latest \
    renew --standalone --non-interactive

  if [[ -n "${domain}" ]]; then
    publish_le_cert "${domain}" || true
  fi

  # Hot-reload nginx so it picks up the new cert without dropping the stack.
  if docker compose -f "${REPO_ROOT}/docker-compose.yml" ps --status running --services 2>/dev/null | grep -qx frontend; then
    docker compose -f "${REPO_ROOT}/docker-compose.yml" exec -T frontend nginx -s reload || true
  fi
}

cmd_status() {
  if [[ ! -f "${FULLCHAIN}" ]]; then
    echo "no cert installed at ${CERT_DIR}/"
    exit 1
  fi
  echo "cert dir:  ${CERT_DIR}"
  echo "mode:      $(cat "${MODE_FILE}" 2>/dev/null || echo unknown)"
  docker run --rm -v "${CERT_DIR}:/c:ro" alpine:3 sh -c \
    'apk add --no-cache openssl >/dev/null && openssl x509 -in /c/fullchain.pem -noout -subject -issuer -dates'
}

sub="${1:-}"
shift || true
case "${sub}" in
  self-signed)   cmd_self_signed "$@" ;;
  letsencrypt)   cmd_letsencrypt "$@" ;;
  renew)         cmd_renew "$@" ;;
  status)        cmd_status "$@" ;;
  ""|-h|--help)  usage ;;
  *)             echo "unknown cert subcommand: ${sub}" >&2; usage ;;
esac
