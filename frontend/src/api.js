// All requests are same-origin so the session cookie tags along automatically.
// In dev, vite proxies /api → backend (see vite.config.js).

async function request(method, path, body) {
  const init = {
    method,
    credentials: "same-origin",
    headers: {},
  };
  if (body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  const res = await fetch(path, init);
  if (res.status === 204) return null;
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) {
    const err = new Error(data?.detail || res.statusText);
    err.status = res.status;
    err.detail = data?.detail;
    throw err;
  }
  return data;
}

export const api = {
  // auth
  login: (email, password) => request("POST", "/api/auth/login", { email, password }),
  login2fa: (challenge_token, code, is_recovery = false) =>
    request("POST", "/api/auth/login-2fa", { challenge_token, code, is_recovery }),
  logout: () => request("POST", "/api/auth/logout"),
  me: () => request("GET", "/api/auth/me"),

  // 2fa enrolment
  totpStatus:  () => request("GET", "/api/auth/2fa/status"),
  totpBegin:   () => request("POST", "/api/auth/2fa/begin"),
  totpConfirm: (code) => request("POST", "/api/auth/2fa/confirm", { code }),
  totpDisable: (password, code, is_recovery = false) =>
    request("POST", "/api/auth/2fa/disable", { password, code, is_recovery }),

  // tenants
  listTenants: () => request("GET", "/api/tenants"),
  createTenant: (slug, name) => request("POST", "/api/tenants", { slug, name }),
  deleteTenant: (id) => request("DELETE", `/api/tenants/${id}`),

  // socks users
  listUsers: (tenantId) => request("GET", `/api/tenants/${tenantId}/socks-users`),
  createUser: (tenantId, payload) =>
    request("POST", `/api/tenants/${tenantId}/socks-users`, payload),
  updateUser: (tenantId, userId, patch) =>
    request("PATCH", `/api/tenants/${tenantId}/socks-users/${userId}`, patch),
  deleteUser: (tenantId, userId) =>
    request("DELETE", `/api/tenants/${tenantId}/socks-users/${userId}`),

  // client portal
  clientLogin:  (username, password) => request("POST", "/api/client/login", { username, password }),
  clientLogout: () => request("POST", "/api/client/logout"),
  clientMe:     () => request("GET",  "/api/client/me"),
  clientRotate: (current_password, new_password) =>
    request("POST", "/api/client/rotate-password", { current_password, new_password }),

  // stats
  tenantUsage: (tenantId) => request("GET", `/api/tenants/${tenantId}/usage`),

  // admins
  listAdmins: () => request("GET", "/api/admins"),
  createAdmin: (payload) => request("POST", "/api/admins", payload),
  updateAdmin: (id, patch) => request("PATCH", `/api/admins/${id}`, patch),
  deleteAdmin: (id) => request("DELETE", `/api/admins/${id}`),

  // system
  reloadProxies:     () => request("POST", "/api/system/reload-proxies"),
  systemInfo:        () => request("GET",  "/api/system/info"),
  regenSelfSignedTls: (hostname) =>
    request("POST", "/api/system/tls/self-signed", { hostname }),
  requestLetsEncrypt: (domain, email, staging) =>
    request("POST", "/api/system/tls/letsencrypt", { domain, email, staging: !!staging }),
  renewLetsEncrypt:   () => request("POST", "/api/system/tls/letsencrypt/renew"),

  // settings (key/value)
  listSettings:  () => request("GET",   "/api/system/settings"),
  patchSettings: (updates) => request("PATCH", "/api/system/settings", { updates }),

  // api tokens
  listTokens:   () => request("GET",    "/api/tokens"),
  createToken:  (name) => request("POST", "/api/tokens", { name }),
  revokeToken:  (id) => request("DELETE", `/api/tokens/${id}`),
};
