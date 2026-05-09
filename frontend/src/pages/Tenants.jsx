import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";

export default function Tenants({ me }) {
  const [tenants, setTenants] = useState([]);
  const [err, setErr] = useState(null);
  const [slug, setSlug] = useState("");
  const [name, setName] = useState("");
  const [pending, setPending] = useState(false);

  async function refresh() {
    try {
      setTenants(await api.listTenants());
    } catch (e) {
      setErr(e.detail || e.message);
    }
  }

  useEffect(() => { refresh(); }, []);

  async function createTenant(e) {
    e.preventDefault();
    setErr(null);
    setPending(true);
    try {
      await api.createTenant(slug, name);
      setSlug(""); setName("");
      await refresh();
    } catch (e) {
      setErr(e.detail || e.message);
    } finally {
      setPending(false);
    }
  }

  async function destroy(t) {
    if (!confirm(`Delete tenant "${t.slug}" and all its SOCKS users?`)) return;
    await api.deleteTenant(t.id);
    await refresh();
  }

  return (
    <div className="container stack">
      <h2 style={{ marginBottom: 0 }}>Tenants</h2>

      {me.is_platform_admin && (
        <div className="card stack">
          <h3 style={{ margin: 0 }}>Create tenant</h3>
          <form className="row" onSubmit={createTenant}>
            <input
              placeholder="slug (e.g. acme)"
              value={slug}
              onChange={(e) => setSlug(e.target.value)}
              required
            />
            <input
              placeholder="name (e.g. Acme Corp)"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
            <button type="submit" disabled={pending}>Create</button>
          </form>
        </div>
      )}

      {err && <div className="error">{err}</div>}

      <div className="card">
        <table>
          <thead>
            <tr><th>Slug</th><th>Name</th><th>Status</th><th></th></tr>
          </thead>
          <tbody>
            {tenants.map((t) => (
              <tr key={t.id}>
                <td><Link to={`/tenants/${t.id}`}>{t.slug}</Link></td>
                <td>{t.name}</td>
                <td>{t.enabled ? "enabled" : "disabled"}</td>
                <td style={{ textAlign: "right" }}>
                  {me.is_platform_admin && (
                    <button className="danger" onClick={() => destroy(t)}>Delete</button>
                  )}
                </td>
              </tr>
            ))}
            {tenants.length === 0 && (
              <tr><td colSpan={4} className="muted">No tenants yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
