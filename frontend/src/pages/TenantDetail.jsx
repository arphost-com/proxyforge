import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";
import AdminsPanel from "../components/AdminsPanel.jsx";

function CopyChip({ label, value }) {
  const [ok, setOk] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setOk(true);
      setTimeout(() => setOk(false), 1400);
    } catch {
      /* ignored — fallback would require a hidden textarea */
    }
  }
  return (
    <div className="conn">
      <span className="label">→ {label}</span>
      <span className="value">{value}</span>
      <button className={`copy${ok ? " ok" : ""}`} onClick={copy} type="button">
        {ok ? "copied" : "copy"}
      </button>
    </div>
  );
}

function formatBytes(n) {
  if (n == null) return "—";
  if (n < 1024) return `${n} B`;
  const units = ["KiB", "MiB", "GiB", "TiB"];
  let v = n / 1024;
  for (const u of units) {
    if (v < 1024) return `${v.toFixed(v < 10 ? 2 : 1)} ${u}`;
    v /= 1024;
  }
  return `${v.toFixed(1)} PiB`;
}

function formatRelative(iso) {
  if (!iso) return "never";
  const t = new Date(iso).getTime();
  const diff = Date.now() - t;
  if (diff < 60_000) return "just now";
  if (diff < 3600_000) return `${Math.round(diff / 60_000)}m ago`;
  if (diff < 86_400_000) return `${Math.round(diff / 3600_000)}h ago`;
  return `${Math.round(diff / 86_400_000)}d ago`;
}

export default function TenantDetail({ me }) {
  const { tenantId } = useParams();
  const [tenant, setTenant] = useState(null);
  const [users, setUsers] = useState([]);
  const [usage, setUsage] = useState({ bytes_total: 0, conn_count: 0, users: [] });
  const [err, setErr] = useState(null);
  const [form, setForm] = useState({ username: "", password: "", ip_allowlist: "" });
  const [pending, setPending] = useState(false);

  async function refresh() {
    try {
      const [t, u, usg] = await Promise.all([
        api.listTenants().then((all) => all.find((x) => String(x.id) === String(tenantId))),
        api.listUsers(tenantId),
        api.tenantUsage(tenantId).catch(() => null),
      ]);
      setTenant(t || null);
      setUsers(u);
      if (usg) setUsage(usg);
    } catch (e) {
      setErr(e.detail || e.message);
    }
  }

  useEffect(() => { refresh(); }, [tenantId]);
  useEffect(() => {
    // Light auto-refresh so freshly-attributed events show up without
    // the admin having to reload. Polling-only, ~5s. Cheap.
    const t = setInterval(() => {
      api.tenantUsage(tenantId).then(setUsage).catch(() => {});
    }, 5000);
    return () => clearInterval(t);
  }, [tenantId]);

  const usageByUser = Object.fromEntries(usage.users.map((u) => [u.user_id, u]));

  async function createUser(e) {
    e.preventDefault();
    setErr(null);
    setPending(true);
    try {
      await api.createUser(tenantId, form);
      setForm({ username: "", password: "", ip_allowlist: "" });
      await refresh();
    } catch (e) {
      setErr(e.detail || e.message);
    } finally {
      setPending(false);
    }
  }

  async function toggle(u) {
    await api.updateUser(tenantId, u.id, { enabled: !u.enabled });
    await refresh();
  }

  async function destroy(u) {
    if (!confirm(`Delete proxy user "${u.username}"?`)) return;
    await api.deleteUser(tenantId, u.id);
    await refresh();
  }

  async function rotate(u) {
    const next = prompt(`New password for ${u.username} (8+ chars):`);
    if (!next) return;
    try {
      await api.updateUser(tenantId, u.id, { password: next });
      await refresh();
    } catch (e) {
      setErr(e.detail || e.message);
    }
  }

  const conn = useMemo(() => {
    if (typeof window === "undefined") return { host: "", http: "", socks: "", pac: "" };
    const host = window.location.hostname;
    const proto = window.location.protocol;
    return {
      host,
      http: `${host}:3128`,
      socks: `${host}:1080`,
      pac: `${proto}//${window.location.host}/pac/proxy.pac`,
    };
  }, []);

  return (
    <div className="container stack fade-in">
      <div className="row between">
        <div>
          <Link to="/" className="backlink">← all tenants</Link>
          <h2 style={{ marginTop: "0.4rem" }}>
            {tenant ? tenant.name : "Tenant"}{" "}
            {tenant && <span className="mono dim" style={{ fontSize: "0.95rem", fontWeight: 400 }}>· {tenant.slug}</span>}
          </h2>
        </div>
        {tenant && (
          tenant.enabled
            ? <span className="pill live"><span className="dot" /> enabled</span>
            : <span className="pill off"><span className="dot" /> disabled</span>
        )}
      </div>

      <div className="card hero stack">
        <div className="row between">
          <h3>Client connection info</h3>
          <span className="muted mono" style={{ fontSize: "0.78rem" }}>
            same credentials work on both proxies
          </span>
        </div>
        <div className="conn-grid">
          <CopyChip label="HTTP CONNECT" value={conn.http} />
          <CopyChip label="SOCKS5" value={conn.socks} />
          <CopyChip label="PAC URL" value={conn.pac} />
        </div>
        <div className="muted" style={{ fontSize: "0.86rem" }}>
          Clients log in with their bare username and password.
          Point a browser at the <code>PAC URL</code> and you're done.
        </div>
      </div>

      <div className="stats">
        <div className="stat">
          <span className="k">Active users</span>
          <span className="v">{users.filter((u) => u.enabled).length}</span>
        </div>
        <div className="stat">
          <span className="k">Total connections</span>
          <span className="v">{usage.conn_count}</span>
        </div>
        <div className="stat">
          <span className="k">Data through proxy</span>
          <span className="v" style={{ fontSize: "1.2rem", letterSpacing: 0 }}>
            {formatBytes(usage.bytes_total)}
          </span>
        </div>
      </div>

      <div className="card stack tight">
        <h3>Create proxy user</h3>
        <form className="form-row" onSubmit={createUser}>
          <label className="field">
            username
            <input
              placeholder="alice"
              value={form.username}
              onChange={(e) => setForm({ ...form, username: e.target.value })}
              pattern="[a-zA-Z0-9][a-zA-Z0-9_-]*"
              required
            />
          </label>
          <label className="field">
            password
            <input
              type="password"
              placeholder="min. 8 characters"
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              required
              minLength={8}
            />
          </label>
          <label className="field" style={{ gridColumn: "span 2" }}>
            ip allowlist (cidrs, optional)
            <input
              placeholder="e.g. 198.51.100.0/24, 203.0.113.10/32"
              value={form.ip_allowlist}
              onChange={(e) => setForm({ ...form, ip_allowlist: e.target.value })}
            />
          </label>
          <button type="submit" disabled={pending}>
            {pending ? "Creating…" : "Create user"}
          </button>
        </form>
      </div>

      {err && <div className="error">{err}</div>}

      <div className="card tablewrap">
        <table>
          <thead>
            <tr>
              <th>Username</th>
              <th>IP allowlist</th>
              <th>Usage</th>
              <th>Status</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => {
              const us = usageByUser[u.id];
              return (
              <tr key={u.id}>
                <td className="mono" style={{ fontWeight: 500 }}>{u.username}</td>
                <td className="mono muted">{u.ip_allowlist || "any"}</td>
                <td>
                  <div className="mono" style={{ fontSize: "0.85rem" }}>
                    <span style={{ color: "var(--teal-strong)" }}>{formatBytes(us?.bytes_total || 0)}</span>
                    <span className="dim"> · {us?.conn_count || 0} conn</span>
                  </div>
                  <div className="dim" style={{ fontSize: "0.78rem" }}>
                    {us?.last_seen ? `last ${formatRelative(us.last_seen)}` : "never used"}
                    {us?.last_src_ip && <span className="mono"> · {us.last_src_ip}</span>}
                  </div>
                </td>
                <td>
                  {u.enabled
                    ? <span className="pill live"><span className="dot" /> enabled</span>
                    : <span className="pill off"><span className="dot" /> disabled</span>}
                </td>
                <td>
                  <button className="secondary" onClick={() => rotate(u)}>Rotate</button>{" "}
                  <button className="secondary" onClick={() => toggle(u)}>
                    {u.enabled ? "Disable" : "Enable"}
                  </button>{" "}
                  <button className="danger" onClick={() => destroy(u)}>Delete</button>
                </td>
              </tr>
              );
            })}
            {users.length === 0 && (
              <tr><td colSpan={5} className="muted">No proxy users yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>

      <div>
        <h3 style={{ marginTop: "0.5rem", marginBottom: "0.8rem" }}>Tenant administrators</h3>
        <AdminsPanel me={me} tenantId={tenantId} tenantSlug={tenant?.slug} />
      </div>
    </div>
  );
}
