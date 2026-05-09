# proxyforge

Multitenant web admin UI for the [Dante SOCKS server](https://www.inet.no/dante/).
Sister product to ARPVPN/arpvpnpro: same shape, but for SOCKS proxies instead
of WireGuard.

The root `arphost-com/CLAUDE.md` rules apply (Docker security, semgrep
guidance, BarryBot commit co-author, etc.) — this file only covers what's
specific to this repo.

## Architecture

Three containers, one compose stack:

| Container | Image | Job |
|---|---|---|
| `dante`    | `proxyforge-dante`    | Runs `danted`. Reads `/etc/dante/danted.conf` + pwdfile. |
| `backend`  | `proxyforge-backend`  | FastAPI + SQLite. Renders Dante config, signals reload. |
| `frontend` | `proxyforge-frontend` | nginx serving the React build, reverse-proxying `/api → backend`. |

`backend` and `dante` share PID namespace (`pid: service:dante` in compose) so
the backend can `kill -HUP <pidfile>` to trigger a config reload. They also
share a named volume `dante-config` mounted at `/etc/dante` for the rendered
`danted.conf` and `pwdfile`.

## Multitenancy model (v0.1)

- One shared `danted` instance.
- Every SOCKS user belongs to a tenant. Pwdfile usernames are namespaced
  `<tenant_slug>__<username>` so collisions across tenants are impossible.
- Tenant admins only see their own users; platform admins see everything.
- One-Dante-per-tenant is a future option, not in v0.1.

## SOCKS auth

- Dante uses `socksmethod: pam`.
- PAM stack: `auth required pam_pwdfile.so pwdfile=/etc/dante/pwdfile`
- The pwdfile is htpasswd-format (bcrypt). Backend writes it atomically:
  render → tmp file in same dir → `os.replace`. Mode `0600`, owned by the
  user dante runs as.
- **Never** create real Linux users for SOCKS users.

## Reload flow

1. UI mutates DB.
2. Backend re-renders `/etc/dante/danted.conf` and `/etc/dante/pwdfile`.
3. Backend reads `/etc/dante/danted.pid` and `os.kill(pid, SIGHUP)`.
4. `danted` reloads in place — no dropped connections.

## Local dev

```bash
cp .env.example .env
# generate PROXYFORGE_JWT_SECRET, set bootstrap admin password
./start.sh up
# UI:    http://localhost:8088
# SOCKS: localhost:1080
```

## Repo layout

```
proxyui/
├── backend/         FastAPI + SQLAlchemy + SQLite
├── frontend/        Vite + React (served by nginx)
├── dante/           Custom dante-server image (Debian-based, pam_pwdfile)
├── docker-compose.yml
├── start.sh
├── .env.example
└── .gitlab-ci.yml
```
