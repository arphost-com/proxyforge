# proxyforge

Multitenant web admin UI for the [Dante SOCKS server](https://www.inet.no/dante/).
Sister product to ARPVPN/arpvpnpro.

## Features (v0.1)

- Multi-tenant admin UI (platform admins + per-tenant admins)
- Per-tenant SOCKS user management (create / disable / change password / IP allow-list)
- Auto-renders `danted.conf` and a PAM-readable pwdfile from the database
- Hot-reloads `danted` on every change via `SIGHUP` — no connection drops
- SQLite for state, JWT cookie auth for the admin UI

## Quick start

```bash
git clone <gitlab-url> proxyforge && cd proxyforge
cp .env.example .env
$EDITOR .env   # set PROXYFORGE_JWT_SECRET (openssl rand -hex 32) + bootstrap admin
./start.sh up
```

| Service | Default URL |
|---------|-------------|
| Admin UI | http://localhost:8088 |
| SOCKS proxy | localhost:1080 |

Sign in with the bootstrap admin you set in `.env`.

## Architecture

Three containers in one compose stack:

```
   ┌─────────────┐         ┌─────────────┐         ┌─────────────┐
   │   browser   │◀────────│  frontend   │────────▶│   backend   │
   └─────────────┘  :8088  │   (nginx)   │  /api   │  (FastAPI)  │
                           └─────────────┘         └──────┬──────┘
                                                          │ writes
                                                          ▼
                                                   ┌─────────────┐
                                                   │  /etc/dante │ ◀── shared volume
                                                   │ danted.conf │
                                                   │   pwdfile   │
                                                   └──────┬──────┘
                                                          │ reads
                                                          ▼
   ┌─────────────┐  :1080  ┌─────────────┐
   │SOCKS client │────────▶│    dante    │
   └─────────────┘         └─────────────┘
```

The `backend` and `dante` containers share a PID namespace so the backend can
`kill -HUP` Dante's pid to reload the rendered config in place.

See [CLAUDE.md](./CLAUDE.md) for the full design doc and the multitenancy model.

## Development

```bash
./start.sh up        # build + start the stack
./start.sh logs      # tail all logs
./start.sh logs dante
./start.sh reload    # force a Dante config re-render + SIGHUP
./start.sh down      # stop everything
```

Backend tests:

```bash
cd backend
pip install -r requirements.txt -r requirements-dev.txt
pytest -q
```

Frontend dev server (talks to the running backend):

```bash
cd frontend
npm install
npm run dev
```

## Production deploy

The GitLab CI pipeline (`.gitlab-ci.yml`) publishes three images to the
arphost GitLab registry on every commit to the default branch:

- `10.10.10.96:5050/arphost/proxyforge/backend:latest`
- `10.10.10.96:5050/arphost/proxyforge/frontend:latest`
- `10.10.10.96:5050/arphost/proxyforge/dante:latest`

On the production host, set the `PROXYFORGE_*_IMAGE` vars in `.env` to the
published tags and run `./start.sh pull && ./start.sh up`.

## Security notes

- All containers run as a non-root user with a HEALTHCHECK.
- The pwdfile is bcrypt-hashed (htpasswd format), `0600`, owned by the
  Dante process user only.
- SOCKS users are **not** real Linux users. Auth happens via PAM →
  `pam_pwdfile` → flat file managed by the backend.
- Admin sessions use HMAC-signed JWT cookies, `Secure` + `HttpOnly` +
  `SameSite=Lax`.
- All SQL goes through SQLAlchemy parameterised queries (no f-string SQL).
