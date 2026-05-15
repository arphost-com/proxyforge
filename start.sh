#!/usr/bin/env bash
# arpproxypro convenience launcher.
# Mirrors arpvpnpro's `up.sh` shape: pull, up, down, logs, restart.
set -euo pipefail

cd "$(dirname "$0")"

if [[ ! -f .env ]]; then
  echo "ERROR: .env not found. Copy .env.example to .env and fill it in." >&2
  exit 1
fi

mkdir -p "${DATA_FOLDER:-./data}"

cmd="${1:-up}"
shift || true

case "$cmd" in
  up)        docker compose up -d --build "$@" ;;
  pull)      docker compose pull "$@" ;;
  down)      docker compose down "$@" ;;
  restart)   docker compose restart "$@" ;;
  logs)      docker compose logs -f "$@" ;;
  ps)        docker compose ps "$@" ;;
  build)     docker compose build "$@" ;;
  reload)    docker compose exec backend python -m app.cli reload-proxies ;;
  cert)      exec ./bin/certs.sh "$@" ;;
  *)         docker compose "$cmd" "$@" ;;
esac
