import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";

export default function TenantDetail() {
  const { tenantId } = useParams();
  const [users, setUsers] = useState([]);
  const [err, setErr] = useState(null);
  const [form, setForm] = useState({ username: "", password: "", ip_allowlist: "" });
  const [pending, setPending] = useState(false);

  async function refresh() {
    try {
      setUsers(await api.listUsers(tenantId));
    } catch (e) {
      setErr(e.detail || e.message);
    }
  }

  useEffect(() => { refresh(); }, [tenantId]);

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
    if (!confirm(`Delete SOCKS user "${u.username}"?`)) return;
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

  // Build connection info from the current page URL — the same host the user
  // is hitting the UI on is the host their PAC + proxies are reachable on.
  const host = typeof window !== "undefined" ? window.location.hostname : "";
  const pacUrl =
    typeof window !== "undefined"
      ? `${window.location.protocol}//${window.location.host}/pac/proxy.pac`
      : "";

  return (
    <div className="container stack">
      <div className="row between">
        <h2 style={{ margin: 0 }}>Proxy users</h2>
        <Link to="/">← back to tenants</Link>
      </div>

      <div className="card stack">
        <h3 style={{ margin: 0 }}>Client connection info</h3>
        <div className="muted">
          Same credentials work on both proxies. Username in the pwdfile is
          <code> {`<tenant_slug>__<username>`}</code>.
        </div>
        <table>
          <tbody>
            <tr>
              <td>HTTP CONNECT (browsers, macOS, curl)</td>
              <td><code>{host}:3128</code></td>
            </tr>
            <tr>
              <td>SOCKS5</td>
              <td><code>{host}:1080</code></td>
            </tr>
            <tr>
              <td>PAC URL</td>
              <td><code>{pacUrl}</code></td>
            </tr>
          </tbody>
        </table>
      </div>

      <div className="card stack">
        <h3 style={{ margin: 0 }}>Create user</h3>
        <form className="row" onSubmit={createUser}>
          <input
            placeholder="username"
            value={form.username}
            onChange={(e) => setForm({ ...form, username: e.target.value })}
            required
          />
          <input
            type="password"
            placeholder="password"
            value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })}
            required
            minLength={8}
          />
          <input
            placeholder="IP allowlist (CIDRs, comma-separated, optional)"
            value={form.ip_allowlist}
            onChange={(e) => setForm({ ...form, ip_allowlist: e.target.value })}
            style={{ flex: 1 }}
          />
          <button type="submit" disabled={pending}>Create</button>
        </form>
      </div>

      {err && <div className="error">{err}</div>}

      <div className="card">
        <table>
          <thead>
            <tr><th>Username</th><th>IP allowlist</th><th>Status</th><th></th></tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id}>
                <td>{u.username}</td>
                <td className="muted">{u.ip_allowlist || "any"}</td>
                <td>{u.enabled ? "enabled" : "disabled"}</td>
                <td style={{ textAlign: "right" }}>
                  <button className="secondary" onClick={() => rotate(u)}>Rotate password</button>{" "}
                  <button className="secondary" onClick={() => toggle(u)}>
                    {u.enabled ? "Disable" : "Enable"}
                  </button>{" "}
                  <button className="danger" onClick={() => destroy(u)}>Delete</button>
                </td>
              </tr>
            ))}
            {users.length === 0 && (
              <tr><td colSpan={4} className="muted">No proxy users yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
