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
    if (!confirm(`Delete tenant "${t.slug}" and all its proxy users?`)) return;
    await api.deleteTenant(t.id);
    await refresh();
  }

  const enabledCount = tenants.filter((t) => t.enabled).length;

  return (
    <div className="container stack fade-in">
      <div className="row between">
        <div>
          <h2>Tenants</h2>
          <div className="muted" style={{ marginTop: "0.25rem", fontSize: "0.9rem" }}>
            Isolated namespaces — each tenant's proxy users never collide with another's.
          </div>
        </div>
        <span className="pill live"><span className="dot" /> proxies online</span>
      </div>

      <div className="stats">
        <div className="stat">
          <span className="k">Tenants</span>
          <span className="v">{tenants.length}</span>
        </div>
        <div className="stat">
          <span className="k">Enabled</span>
          <span className="v">{enabledCount}</span>
        </div>
        <div className="stat">
          <span className="k">Your role</span>
          <span className="v" style={{ fontSize: "1.05rem", letterSpacing: 0 }}>
            {me.is_platform_admin ? "platform" : me.tenant_slug}
          </span>
        </div>
      </div>

      {me.is_platform_admin && (
        <div className="card stack tight">
          <h3>Create tenant</h3>
          <form className="form-row" onSubmit={createTenant}>
            <label className="field">
              slug
              <input
                placeholder="acme"
                value={slug}
                onChange={(e) => setSlug(e.target.value)}
                pattern="[a-z0-9][a-z0-9_-]*"
                required
              />
            </label>
            <label className="field">
              display name
              <input
                placeholder="Acme Corp"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </label>
            <button type="submit" disabled={pending}>
              {pending ? "Creating…" : "Create tenant"}
            </button>
          </form>
        </div>
      )}

      {err && <div className="error">{err}</div>}

      <div className="card tablewrap">
        <table>
          <thead>
            <tr>
              <th>Slug</th>
              <th>Display name</th>
              <th>Status</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {tenants.map((t) => (
              <tr key={t.id}>
                <td>
                  <Link to={`/tenants/${t.id}`} className="mono" style={{ fontWeight: 500 }}>
                    {t.slug}
                  </Link>
                </td>
                <td>{t.name}</td>
                <td>
                  {t.enabled
                    ? <span className="pill live"><span className="dot" /> enabled</span>
                    : <span className="pill off"><span className="dot" /> disabled</span>}
                </td>
                <td>
                  <Link to={`/tenants/${t.id}`}>
                    <button className="secondary">Manage →</button>
                  </Link>
                  {me.is_platform_admin && (
                    <>
                      {" "}
                      <button className="danger" onClick={() => destroy(t)}>Delete</button>
                    </>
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
