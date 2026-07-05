import { useEffect, useState } from "react";
import { api } from "../api.js";

/**
 * AdminsPanel — renders both the create-admin form and the admins table.
 *
 * Props:
 *   me            current admin (for self-row detection)
 *   tenantId      if set, scopes the panel to a single tenant (tenant
 *                 admins always pass this; platform admins pass null on
 *                 the global page).
 *   tenantSlug    cosmetic — displayed in the panel header.
 */
export default function AdminsPanel({ me, tenantId = null, tenantSlug = null }) {
  const [admins, setAdmins] = useState([]);
  const [err, setErr] = useState(null);
  const [form, setForm] = useState({ email: "", password: "" });
  const [pending, setPending] = useState(false);

  // Platform admins on the global page can create platform admins; in every
  // other context the form creates tenant admins for `tenantId`.
  const canCreatePlatform = me.is_platform_admin && tenantId === null;
  const [makePlatform, setMakePlatform] = useState(canCreatePlatform);

  async function refresh() {
    try {
      const all = await api.listAdmins();
      setAdmins(
        tenantId === null
          ? all
          : all.filter((a) => a.tenant_id === Number(tenantId)),
      );
    } catch (e) {
      setErr(e.detail || e.message);
    }
  }
  useEffect(() => { refresh(); }, [tenantId]);

  async function create(e) {
    e.preventDefault();
    setErr(null);
    setPending(true);
    try {
      const payload = {
        email: form.email,
        password: form.password,
        is_platform_admin: makePlatform,
        tenant_id: makePlatform ? null : (tenantId !== null ? Number(tenantId) : null),
      };
      // Platform admins creating tenant admins on the global page need to
      // know which tenant — we don't currently surface that here, so we
      // restrict the global form to platform admins only.
      if (!makePlatform && tenantId === null) {
        throw new Error("pick a tenant first to create a tenant admin");
      }
      await api.createAdmin(payload);
      setForm({ email: "", password: "" });
      await refresh();
    } catch (e) {
      setErr(e.detail || e.message);
    } finally {
      setPending(false);
    }
  }

  async function toggle(a) {
    if (a.id === me.id) return;
    await api.updateAdmin(a.id, { enabled: !a.enabled });
    await refresh();
  }
  async function rotate(a) {
    const next = prompt(`New password for ${a.email} (10+ chars):`);
    if (!next) return;
    try {
      await api.updateAdmin(a.id, { password: next });
      await refresh();
    } catch (e) { setErr(e.detail || e.message); }
  }
  async function rename(a) {
    const next = prompt(`New email for ${a.email}:`, a.email);
    if (!next || next.trim() === a.email) return;
    try {
      await api.updateAdmin(a.id, { email: next.trim() });
      await refresh();
    } catch (e) { setErr(e.detail || e.message); }
  }
  async function destroy(a) {
    if (a.id === me.id) return;
    if (!confirm(`Delete admin "${a.email}"?`)) return;
    try {
      await api.deleteAdmin(a.id);
      await refresh();
    } catch (e) { setErr(e.detail || e.message); }
  }

  return (
    <div className="stack">
      <div className="card stack tight">
        <h3>
          {tenantId === null
            ? "Create admin"
            : `Create tenant admin · ${tenantSlug || ""}`}
        </h3>
        <form className="form-row" onSubmit={create}>
          <label className="field">
            email
            <input
              type="email"
              placeholder="ops@example.com"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              required
            />
          </label>
          <label className="field">
            password
            <input
              type="password"
              placeholder="min. 10 characters"
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              required
              minLength={10}
            />
          </label>
          {canCreatePlatform && (
            <label className="field">
              scope
              <select
                value={makePlatform ? "platform" : "tenant"}
                onChange={(e) => setMakePlatform(e.target.value === "platform")}
              >
                <option value="platform">platform admin</option>
                <option value="tenant" disabled={tenantId === null}>
                  tenant admin {tenantId === null ? "(open a tenant)" : ""}
                </option>
              </select>
            </label>
          )}
          <button type="submit" disabled={pending}>
            {pending ? "Creating…" : "Create admin"}
          </button>
        </form>
      </div>

      {err && <div className="error">{err}</div>}

      <div className="card tablewrap">
        <table>
          <thead>
            <tr>
              <th>Email</th>
              <th>Scope</th>
              <th>Status</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {admins.map((a) => {
              const self = a.id === me.id;
              return (
                <tr key={a.id}>
                  <td className="mono" style={{ fontWeight: 500 }}>
                    {a.email}
                    {self && <span className="pill" style={{ marginLeft: "0.55rem" }}>you</span>}
                  </td>
                  <td>
                    {a.is_platform_admin
                      ? <span className="pill role">platform</span>
                      : <span className="pill">tenant · {a.tenant_id}</span>}
                  </td>
                  <td>
                    {a.enabled
                      ? <span className="pill live"><span className="dot" /> enabled</span>
                      : <span className="pill off"><span className="dot" /> disabled</span>}
                  </td>
                  <td>
                    <button className="secondary" onClick={() => rename(a)}>Rename</button>{" "}
                    <button className="secondary" onClick={() => rotate(a)}>Rotate</button>{" "}
                    <button className="secondary" disabled={self} onClick={() => toggle(a)}>
                      {a.enabled ? "Disable" : "Enable"}
                    </button>{" "}
                    <button className="danger" disabled={self} onClick={() => destroy(a)}>Delete</button>
                  </td>
                </tr>
              );
            })}
            {admins.length === 0 && (
              <tr><td colSpan={4} className="muted">No admins yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
