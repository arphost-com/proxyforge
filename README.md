# proxyforge

> Multi-tenant web admin for SOCKS5 (Dante) **and** HTTP CONNECT (Squid)
> proxies. One credential, two protocols, hot-reloaded from a web UI.
> Sister product to ARPVPN / arpvpnpro.

A single sign-in lets you carve a SOCKS user namespace per customer, hand
them a PAC URL, and they're online. No SSH, no Linux user management, no
service restarts: every change is rendered into config + pwdfile and
applied with `SIGHUP` while connections stay open.

---

## Features

- **Multi-tenant** — every proxy user is scoped to a tenant. Usernames
  are globally unique across the whole install so clients can log in
  with the bare `<username>`, no tenant prefix.
- **Two protocols, one credential** — Dante (SOCKS5) and Squid (HTTP
  CONNECT) read the same bcrypt pwdfile. Tell a client `alice`, give
  them the password, and either proxy works.
- **PAC autoconfig** — `/pac/proxy.pac` is served unauthenticated so a
  browser or macOS Network settings can fetch it before the auth
  challenge. Falls back to SOCKS5 for the rare client that prefers it.
- **Hot reload** — `SIGHUP` to both daemons via a shared PID namespace.
  No connection drops.
- **IP allowlist per user** — comma-separated CIDRs enforced by both
  proxies. Leave blank for any-source.
- **Roles** — platform admins see everything, tenant admins see only
  their own tenant. Multiple admins per scope are managed from the UI
  itself; nobody can lock the install out (self-delete + last-platform-
  admin-delete are both refused).
- **Optional TOTP 2FA** — per-admin opt-in, with 10 single-use recovery
  codes minted at enrolment. Disable requires both password and a
  fresh code.
- **Per-user usage stats** — the backend tails squid's access.log,
  attributes events to proxy users, and rolls up bytes / connection
  count / last-seen / last source IP. Surfaced on the tenant detail
  page and on the client portal.
- **Client self-service portal** — at `/client`, proxy users sign in
  with their bare username + proxy password and see their own
  connection info, usage stats, and a rotate-password form. Separate
  cookie/JWT from the admin session.
- **State** — SQLite file mounted into `/data`, HMAC-JWT cookie auth
  (`Secure` + `HttpOnly` + `SameSite=Lax`).

---

## Architecture

Four containers in one compose stack:

```
                ┌────────────┐
   browser ───▶│  frontend  │──▶ /api  ──┐
   :8088       │  (nginx)   │             ▼
                └─────┬──────┘      ┌──────────┐
                      │             │  backend │
                      └─▶ /pac   ──▶│ (FastAPI)│
                                    └────┬─────┘
                                         │ renders
                                         ▼
                                ┌────────────────┐
                                │   /etc/dante   │── shared volume
                                │  danted.conf   │
                                │   squid.conf   │
                                │    pwdfile     │
                                └────┬───────────┘
                                     │ reads
                         ┌───────────┴───────────┐
                         ▼                       ▼
                 ┌──────────────┐       ┌──────────────┐
   :1080  ──────▶│    dante     │       │    squid     │◀──── :3128
   SOCKS5        └──────────────┘       └──────────────┘     HTTP CONNECT
```

The `backend`, `dante`, and `squid` containers share a PID namespace
(`pid: service:dante` in compose) so the backend can `kill -HUP` either
daemon to apply config changes without restart.

See [CLAUDE.md](./CLAUDE.md) for the multitenancy model.

---

## Install

### Prerequisites
- Docker + Docker Compose v2
- A host with ports `8088` (admin UI), `1080` (SOCKS5), and `3128` (HTTP)
  free, or override them in `.env`.

### Step-by-step

```bash
# 1. Clone the repo
git clone ssh://git@10.10.10.96:2424/arphost/proxyforge.git
cd proxyforge

# 2. Configure
cp .env.example .env
$EDITOR .env
#   - PROXYFORGE_JWT_SECRET=<openssl rand -hex 32>
#   - PROXYFORGE_BOOTSTRAP_ADMIN_EMAIL=admin@example.com  # default; rename in UI
#   - PROXYFORGE_BOOTSTRAP_ADMIN_PASSWORD=<a real password>
#   - PROXYFORGE_PUBLIC_PROXY_HOST=proxy.example.com   # optional, see below
#   - PROXYFORGE_COOKIE_SECURE=true                    # set true behind HTTPS

# 3. Build + launch
./start.sh up
```

That's it. The four containers come up, the backend seeds the bootstrap
admin into SQLite, and the proxies pick up an empty config and listen.

The default bootstrap admin is `admin@example.com`. After first sign-in,
open **Security** in the topbar to rename it and rotate the password
(see [Your account](#your-account) below) — the `.env` values are only
used on first boot to seed the DB.

| Service | Default URL |
|---------|-------------|
| Admin UI | <http://localhost:8088> |
| SOCKS5 proxy | `localhost:1080` |
| HTTP CONNECT proxy | `localhost:3128` |
| PAC autoconfig | <http://localhost:8088/pac/proxy.pac> |

Sign in with the bootstrap admin credentials from `.env`.

### Important `.env` knobs

| Variable | Purpose |
|---|---|
| `PROXYFORGE_HTTP_PORT` | Host port for the admin UI (default `8088`). |
| `PROXYFORGE_HTTPS_PORT` | Host port for the admin UI over TLS (default `8443`). Only bound when `PROXYFORGE_SSL_MODE=enabled`. |
| `PROXYFORGE_SOCKS_PORT` | Host port for SOCKS5 (default `1080`). |
| `PROXYFORGE_SQUID_HTTP_PORT` | Host port for HTTP CONNECT (default `3128`). |
| `PROXYFORGE_PUBLIC_PROXY_HOST` | Hostname clients should use in the PAC and as the proxy address. If empty, the PAC handler infers it from the inbound `Host` header — fine for LAN testing, set explicitly in production. |
| `PROXYFORGE_SSL_MODE` | `disabled` (HTTP only) or `enabled` (terminate TLS in the frontend container — see **TLS** below). |
| `PROXYFORGE_DANTE_EXTERNAL` | Outbound interface name dante binds to (default `eth0`). |
| `PROXYFORGE_DATA_DIR` (`DATA_FOLDER`) | Host path mounted at `/data` for the SQLite DB. |
| `PROXYFORGE_COOKIE_SECURE` | Set `true` once you're behind HTTPS so session cookies get the `Secure` flag. The built-in TLS mode does this automatically once you flip `PROXYFORGE_SSL_MODE=enabled`. |

---

## TLS

proxyforge ships with a built-in TLS path so you can put HTTPS on the
admin UI without standing up a separate reverse proxy. Two flavours:

- **Self-signed** — instant, offline. Browsers will warn, fine for
  internal/LAN use.
- **Let's Encrypt** — real CA-signed cert. Needs a public DNS name
  pointing at this host and TCP `80` reachable from the internet for the
  HTTP-01 challenge.

Either way the certs land in `./certs/{fullchain,privkey}.pem` and are
mounted read-only into the frontend container. nginx redirects
`:PROXYFORGE_HTTP_PORT` → `:PROXYFORGE_HTTPS_PORT` once you flip the
mode on.

### Self-signed

```bash
./start.sh cert self-signed                     # CN = system hostname
./start.sh cert self-signed proxy.lan.local     # explicit CN
# then:
sed -i 's/^PROXYFORGE_SSL_MODE=.*/PROXYFORGE_SSL_MODE=enabled/' .env
./start.sh up
```

The cert is valid for 825 days and lists `localhost` + `127.0.0.1` in
SANs so curl `-k` to `https://localhost:8443/` works out of the box.

### Let's Encrypt

```bash
# Optional: dry-run against staging first to make sure DNS + :80 are ok.
./start.sh cert letsencrypt proxy.example.com you@example.com --staging

# Real issue
./start.sh cert letsencrypt proxy.example.com you@example.com

# Flip the switch
sed -i 's/^PROXYFORGE_SSL_MODE=.*/PROXYFORGE_SSL_MODE=enabled/' .env
echo 'PROXYFORGE_PUBLIC_PROXY_HOST=proxy.example.com' >> .env
echo 'PROXYFORGE_COOKIE_SECURE=true'                  >> .env
./start.sh up
```

The cert command briefly stops the `frontend` container so certbot's
standalone mode can grab `:80`, then restarts it. Certbot state lives in
`./certs/letsencrypt/` so renewals find their config.

### Renewals

```bash
./start.sh cert renew
```

Stops `frontend`, renews via standalone HTTP-01, copies the refreshed
chain into `./certs/`, restarts `frontend`, and hot-reloads nginx so
existing sessions don't drop. Wire to cron:

```cron
17 3 * * * cd /opt/proxyforge && ./start.sh cert renew >> /var/log/proxyforge-renew.log 2>&1
```

### Status

```bash
./start.sh cert status
# mode:      letsencrypt proxy.example.com
# subject=   CN = proxy.example.com
# issuer=    C = US, O = Let's Encrypt, CN = R3
# notBefore= May 15 12:00:00 2026 GMT
# notAfter=  Aug 13 12:00:00 2026 GMT
```

---

## Use

### 1. Create a tenant

Platform admins land on the **Tenants** page after login. Use the
**Create tenant** card — `slug` is the wire-level identifier (lowercase,
no spaces), `display name` is what shows in the UI.

### 2. Create proxy users for that tenant

Click `manage` on a tenant row. The **Client connection info** card at
the top shows the three addresses your clients will need:

| Field | Example | Notes |
|---|---|---|
| HTTP CONNECT | `proxy.example.com:3128` | Browsers, macOS, curl, most CLIs. |
| SOCKS5 | `proxy.example.com:1080` | SSH dynamic-forward style clients. |
| PAC URL | `https://proxy.example.com/pac/proxy.pac` | One-line setup for browsers + OS. |

Click `copy` on any chip to copy it to the clipboard.

Use **Create proxy user** to add a user. The username they get is what
they type into the proxy auth dialog verbatim. Usernames are unique
across the whole install — pick a fresh one if the form 409s.

### 3. Configure a client

#### Browser (Firefox, Chrome) — easiest
Network settings → Proxy → "Automatic proxy configuration URL" → paste
the PAC URL. The browser fetches the PAC, picks HTTP CONNECT, and
prompts for credentials on the first request.

#### macOS — system-wide
System Settings → Network → your interface → **Details…** → Proxies →
turn on **Automatic Proxy Configuration**, paste the PAC URL. Done.

#### curl
```bash
# HTTP CONNECT
curl -x http://alice:hunter2@proxy.example.com:3128 https://example.com/

# SOCKS5 (same credentials)
curl --socks5 alice:hunter2@proxy.example.com:1080 https://example.com/
```

#### SSH dynamic SOCKS forward through proxyforge
```bash
# Use proxyforge as a SOCKS5 bouncer
ssh -D 9000 -o ProxyCommand='nc -X 5 -x proxy.example.com:1080 %h %p' bastion.internal
```

### 4. Rotate, disable, delete

The user table has `Rotate`, `Disable`/`Enable`, and `Delete`. Every
action re-renders the pwdfile + both proxy configs and SIGHUPs the
daemons. Existing connections survive; new auth attempts pick up the
new state immediately.

> Note: Squid caches authentication results for 5 minutes
> (`credentialsttl`). A disabled user is **denied** in seconds (squid's
> access ACL re-renders and removes their `allow` rule), but the
> 407→403 transition is a side effect, not a bug.

### 5. Usage stats

The admin tenant page shows live per-user usage — bytes through the
proxy, connection count, last-seen timestamp, and the last source IP
that authenticated. Numbers come from the backend's squid access.log
tailer; the table polls every 5 seconds.

Squid HTTP CONNECT is fully covered today. Dante SOCKS5 traffic is not
yet attributed to users in the UI (dante's log format needs
configuration work first) — those connections still show up in dante's
container logs and at the OS level.

### 6. Admins and 2FA

Topbar links:
- **admins** (platform admins only) — `/admins`, manage every operator.
  Platform admins can create more platform admins or tenant-scoped
  admins; tenant admins can manage admins inside their own tenant only.
  Every row has `Rename`, `Rotate` (password), `Disable`/`Enable`, and
  `Delete`.
- **security** (every admin) — `/security`. See [Your account](#your-account)
  below, plus TOTP enrolment and API tokens.

#### Your account

The **Your account** card at the top of `/security` lets the currently
signed-in admin rename their own email and rotate their own password
without touching `.env` or the admins list. This is how you migrate the
`admin@example.com` bootstrap account to a real email — sign in, open
Security, change the email, save.

Changes take effect immediately; you keep your session.

#### 2FA

Opt in to TOTP: scan the QR with any authenticator app, confirm with a
6-digit code, then save the 10 recovery codes that are shown **once**.
Disabling 2FA requires both the current password and a fresh code (or
one recovery code).

> Note: nobody can disable or delete themselves, and proxyforge refuses
> to delete the last enabled platform admin. The bootstrap admin is the
> only one created automatically — create at least one more before
> retiring the bootstrap email.

### 7. The client portal (`/client`)

Proxy users can sign into <https://your-proxy.example.com/client> with
their bare username + their proxy password — the same credentials they
use to actually talk to the proxy. There they see:

- Their own connection info (HTTP / SOCKS / PAC URL, with copy buttons).
- Their own usage so far (bytes, connection count, last activity, last
  source IP).
- A rotate-password form. The new password is bcrypt-hashed, written
  into the shared pwdfile, and SIGHUPed live to both proxies — the user
  is connected to a new proxy password by the time the page returns.

Cookies and JWTs for the client portal are namespaced separately from
the admin session, so an operator can hold both at once in the same
browser.

---

## REST API

Every `/api/*` route is reachable with either the session cookie (what
the web UI uses) or an `Authorization: Bearer <token>` header. Tokens
are per-admin and inherit the issuing admin's authz scope — a platform
admin's token can see everything, a tenant admin's token only the
tenant they own.

### Mint a token

`POST /api/tokens` with `{"name": "ci-runner"}`. The response includes a
`token` field — `pfk_<prefix>_<secret>` — shown **exactly once**. After
that, only the prefix and a `sha256` hash are kept server-side, so a
lost token has to be revoked and reissued, not recovered.

```bash
# From the UI session cookie, mint a token for curl:
curl -b cookies.txt -X POST http://localhost:8088/api/tokens \
  -H 'Content-Type: application/json' \
  -d '{"name":"ci-runner"}'
# → {"id":1,"name":"ci-runner","prefix":"3Vk9aZqL",...,"token":"pfk_3Vk9aZqL_..."}
```

### Use it

```bash
TOKEN='pfk_3Vk9aZqL_…'

# List tenants
curl -H "Authorization: Bearer $TOKEN" http://localhost:8088/api/tenants

# Create a SOCKS user
curl -H "Authorization: Bearer $TOKEN" \
     -H 'Content-Type: application/json' \
     -X POST http://localhost:8088/api/tenants/1/users \
     -d '{"username":"alice","password":"hunter2hunter2"}'
```

### Manage tokens

```bash
GET    /api/tokens          # list your own tokens
POST   /api/tokens          # mint (returns the plaintext once)
DELETE /api/tokens/{id}     # revoke
```

OpenAPI / Swagger docs live at `/docs` on the backend (proxied through
the frontend as `/api/docs` is **not** wired — hit the backend
container directly during local dev, or expose a temporary route in
front of it if you need it in prod).

---

## Operations

```bash
./start.sh up        # build + start (or rebuild a changed image)
./start.sh pull      # pull published images from the registry
./start.sh logs      # follow all four containers
./start.sh logs squid
./start.sh reload    # force a config re-render + SIGHUP both daemons
./start.sh ps
./start.sh down
```

Status pages worth bookmarking:
- `GET /healthz` (backend internal, 200/204 if alive)
- `POST /api/system/reload-proxies` — platform admin only, returns
  `{"dante": {"users": N, "reloaded": true}, "squid": {"reloaded": true}}`

### Backups
- `${DATA_FOLDER}/proxyforge.sqlite3` is the only stateful file.
- `/etc/dante/{danted.conf,squid.conf,pwdfile}` are **derived** — never
  hand-edit them, they're overwritten on the next change.

### Updating
```bash
git pull
./start.sh up        # rebuilds only the images whose context changed
```

---

## Development

### Backend (FastAPI + SQLAlchemy + SQLite)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
pytest -q
```

### Frontend (Vite + React)

```bash
cd frontend
npm install
npm run dev      # serves on :5173, proxies /api → http://localhost:8000
```

### Layout

```
proxyforge/
├── backend/
│   └── app/
│       ├── api/          FastAPI routers (auth, tenants, users, pac, system)
│       ├── services/     dante.py, squid.py, proxies.py, pwdfile.py
│       ├── templates/    danted.conf.j2, squid.conf.j2
│       ├── cli.py        `python -m app.cli reload-proxies`
│       └── ...
├── frontend/
│   └── src/              Vite + React (no UI lib — pure CSS, ~600 LOC)
├── dante/                Custom dante-server image (Debian, pam_pwdfile)
├── squid/                Custom squid image (Debian, basic_ncsa_auth)
├── docker-compose.yml
├── start.sh
└── .env.example
```

---

## Production deploy

The GitLab CI pipeline (`.gitlab-ci.yml`) publishes four images to the
arphost registry on every `main` commit:

- `10.10.10.96:5050/arphost/proxyforge/backend:latest`
- `10.10.10.96:5050/arphost/proxyforge/frontend:latest`
- `10.10.10.96:5050/arphost/proxyforge/dante:latest`
- `10.10.10.96:5050/arphost/proxyforge/squid:latest`

On the production host:

```bash
# Point .env at the registry tags
PROXYFORGE_BACKEND_IMAGE=10.10.10.96:5050/arphost/proxyforge/backend:latest
PROXYFORGE_FRONTEND_IMAGE=10.10.10.96:5050/arphost/proxyforge/frontend:latest
PROXYFORGE_DANTE_IMAGE=10.10.10.96:5050/arphost/proxyforge/dante:latest
PROXYFORGE_SQUID_IMAGE=10.10.10.96:5050/arphost/proxyforge/squid:latest

./start.sh pull && ./start.sh up -d
```

Put nginx/Caddy in front of `:8088` and terminate TLS there. Then set
`PROXYFORGE_COOKIE_SECURE=true` and restart.

---

## Security

- All four containers run as a non-root user with a `HEALTHCHECK`.
- The pwdfile is bcrypt-hashed (htpasswd format), `0600`, owned by the
  proxy daemons' UID (1001) — same UID the backend writes it as.
- Proxy users are **not** Linux users. Dante uses PAM →
  `pam_pwdfile`; Squid uses `basic_ncsa_auth` directly. Both read the
  same flat file the backend renders.
- Admin sessions use HMAC-signed JWT cookies — `Secure` (when
  `PROXYFORGE_COOKIE_SECURE=true`) + `HttpOnly` + `SameSite=Lax`.
- All SQL goes through SQLAlchemy parameterised queries; no f-string
  SQL.
- Atomic config writes: render → tmp file in same dir → `os.replace`.
  The proxies never see a half-written config.
- PAC endpoint is intentionally unauthenticated (browsers fetch it
  before they can prompt for credentials). Auth happens at the proxy
  itself.

### Security scan suppressions

`.bandit`, `.semgrep.yml`, and `.trivyignore` live at the repo root and
suppress a handful of known-false-positive findings. Each entry is
justified below so a future reviewer can re-evaluate without re-deriving
the analysis.

#### Bandit (Python static analyser)

| Finding | Location | Why it's a false positive |
|---|---|---|
| **B104** *possible binding to all interfaces* | `backend/app/config.py` — `dante_internal = "0.0.0.0"` | Not a Python socket bind. It's a config knob the operator can override that the backend writes verbatim into the generated `danted.conf` as the `internal:` directive. Dante does the bind, not Python. |
| **B105** *possible hardcoded password: `'pfk'`* | `backend/app/security.py` — `API_TOKEN_SCHEME = "pfk"` | Token *prefix* literal ("proxyforge key"), the public scheme tag in `pfk_<prefix>_<secret>`. Equivalent to the `Bearer` keyword — never a secret. |
| **B404** *import subprocess* | `backend/app/services/tls.py` | Used only to invoke `certbot` with a fixed argv list. No shell, no untrusted input. |
| **B603** *subprocess call — check for untrusted input* | `backend/app/services/tls.py` (issue + renew) | argv is built from `_certbot_args()` after `_DOMAIN_RE` / `_EMAIL_RE` validation. No user-controlled tokens reach the child process. |
| **B607** *starting a process with a partial executable path* | `backend/app/services/tls.py` (renew) | `certbot` is intentionally invoked by basename so the container's `$PATH` (which *we* control) resolves it. Hard-coding `/usr/bin/certbot` would break across base images. |
| **B101** *use of assert detected* | `backend/tests/test_smoke.py` (every line) | pytest is built on the `assert` statement. Suppressed at config level via `.bandit` (`exclude_dirs: ./backend/tests`). |
| **B105** *possible hardcoded password: `'test-password-123'` / `'correcthorsebattery'`* | `backend/tests/test_smoke.py` | Fixed test fixtures matching the conftest bootstrap admin. Same `.bandit` exclusion. |

#### Semgrep

| Finding | Location | Why it's a false positive |
|---|---|---|
| `python.sqlalchemy.security.audit.avoid-sqlalchemy-text` | `backend/app/migrate.py` — `PRAGMA table_info(...)` and `ALTER TABLE ... ADD COLUMN ...` | Both call sites take their table/column identifiers from the module-level `_ADDITIONS` / `_INDEXES` constants — never from request data. SQLite does **not** allow bound parameters for identifiers in `PRAGMA` or `ALTER TABLE`, so `text(f"...")` is the only way to build the statement. |
| `dockerfile.security.last-user-is-root` | `dante/Dockerfile:44` | The image's `ENTRYPOINT` is `entrypoint.sh`, which does `exec runuser -u dante -- /usr/sbin/danted ...`. Root is held only long enough to `chown` the shared `/etc/dante` bind-mount on first boot, which would otherwise come up root-owned and break the daemon's pidfile write. |
| `dockerfile.security.missing-user-entrypoint` | `squid/Dockerfile` | Same pattern: `entrypoint.sh` exec's squid via `runuser -u proxy --` after a startup `chown` of `/etc/dante` and `/var/log/proxyforge`. |

#### Trivy

| CVE / Check | Asset | Why it's a false positive (or non-exploitable here) |
|---|---|---|
| **CVE-2025-27516** | `jinja2` | Sandbox-breakout in `SandboxedEnvironment`. proxyforge does not use the jinja sandbox — our only templates are static files in `backend/app/templates/` rendered against server-controlled config. No user-supplied template strings ever reach jinja. |
| **CVE-2024-33663** | `python-jose` | Algorithm confusion against OpenSSH ECDSA keys. We mint and verify **HS256** tokens only, using a server-side secret, and always pass `algorithms=[JWT_ALG]` to `jwt.decode` — the confusion vector requires asymmetric key material we never accept. |
| **CVE-2024-33664** | `python-jose` | DoS via crafted JWK input. We never parse untrusted JWKs; the only key in play is our own HS256 secret loaded from env. |
| **CVE-2026-40347**, **CVE-2026-42561** | `python-multipart` | DoS via crafted multipart bodies. All multipart endpoints (only one — TLS cert upload) are gated behind platform-admin auth, and uvicorn caps request body size at the ingress. Will revisit when an upstream fix ships. |
| **DS-0002 / AVD-DS-0002** *image user should not be `root`* | `dante/Dockerfile`, `squid/Dockerfile` | Same answer as the matching semgrep rules above: `entrypoint.sh` drops to UID 1001 via `runuser` before exec-ing the daemon. The `USER root` declaration is intentional and load-bearing. |

If you add a new suppression, append the justification here in the same
shape — terse, specific, auditable. Don't silently expand `.trivyignore`
or `# nosec` annotations without a paired entry above.
