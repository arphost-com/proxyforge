import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";

// ----------------------------------------------------------------------------
// Generic settings card — renders one input per DEFS entry the backend
// returned. Editable inline; "Save" persists the dirty diff.
// ----------------------------------------------------------------------------

function GeneralSettingsCard() {
  const [defs, setDefs] = useState(null);
  const [draft, setDraft] = useState({});
  const [err, setErr] = useState(null);
  const [flash, setFlash] = useState(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      const list = await api.listSettings();
      setDefs(list);
      const d = {};
      for (const it of list) d[it.key] = it.value;
      setDraft(d);
    } catch (e) { setErr(e.detail || e.message); }
  }
  useEffect(() => { load(); }, []);

  if (!defs) return null;

  const dirty = defs.some((d) => (draft[d.key] ?? "") !== (d.value ?? ""));

  async function save(e) {
    e.preventDefault();
    setBusy(true); setErr(null); setFlash(null);
    const updates = {};
    for (const d of defs) {
      if ((draft[d.key] ?? "") !== (d.value ?? "")) updates[d.key] = draft[d.key] ?? "";
    }
    try {
      const r = await api.patchSettings(updates);
      setDefs(r.settings);
      const d = {};
      for (const it of r.settings) d[it.key] = it.value;
      setDraft(d);
      setFlash(
        r.changed.length === 0
          ? "Nothing changed."
          : `Saved · ${r.changed.length} setting${r.changed.length === 1 ? "" : "s"} updated.`,
      );
    } catch (e) { setErr(e.detail || e.message); }
    finally { setBusy(false); }
  }

  return (
    <form className="card hero stack" onSubmit={save}>
      <div className="row between">
        <h3>General</h3>
        {dirty && <span className="pill warn"><span className="dot" /> unsaved</span>}
      </div>

      {defs.map((d) => (
        <label key={d.key} className="field" style={{ display: "block" }}>
          <div className="row between" style={{ alignItems: "baseline" }}>
            <span>{d.label}</span>
            <code className="muted" style={{ fontSize: "0.75rem" }}>{d.key}</code>
          </div>
          {d.kind === "choice" ? (
            <select
              value={draft[d.key] ?? ""}
              onChange={(e) => setDraft({ ...draft, [d.key]: e.target.value })}
            >
              {d.choices.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          ) : (
            <input
              value={draft[d.key] ?? ""}
              onChange={(e) => setDraft({ ...draft, [d.key]: e.target.value })}
              placeholder={d.env_default || "—"}
              maxLength={4096}
            />
          )}
          <div className="muted" style={{ fontSize: "0.82rem", marginTop: "0.2rem" }}>
            {d.description}
            {d.env_default && (
              <> · default: <code>{d.env_default}</code></>
            )}
          </div>
        </label>
      ))}

      {err && <div className="error">{err}</div>}
      {flash && <div className="pill live" style={{ alignSelf: "flex-start" }}>{flash}</div>}

      <div className="row">
        <button type="submit" disabled={!dirty || busy}>
          {busy ? "saving…" : "Save changes"}
        </button>
        {dirty && (
          <button type="button" className="ghost" onClick={() => {
            const d = {}; for (const it of defs) d[it.key] = it.value;
            setDraft(d);
          }}>
            Discard
          </button>
        )}
      </div>
    </form>
  );
}

// ----------------------------------------------------------------------------
// TLS card — current cert + self-signed regen + Let's Encrypt
// ----------------------------------------------------------------------------

function TlsCard() {
  const [info, setInfo] = useState(null);
  const [hostname, setHostname] = useState("");
  const [le, setLe] = useState({ domain: "", email: "", staging: false });
  const [tab, setTab] = useState("self");   // self | le
  const [err, setErr] = useState(null);
  const [flash, setFlash] = useState(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      const r = await api.systemInfo();
      setInfo(r);
      const t = r.tls || {};
      if (!hostname) {
        setHostname(t.sans ? t.sans.split(",")[0] : (r.public_proxy_host || window.location.hostname));
      }
      if (!le.domain && r.public_proxy_host) setLe((l) => ({ ...l, domain: r.public_proxy_host }));
    } catch (e) { setErr(e.detail || e.message); }
  }
  useEffect(() => { load(); /* eslint-disable-next-line */ }, []);

  if (!info) return null;
  const tls = info.tls || {};
  const installed = tls.installed === "true";
  const expiresAt = tls.not_after ? new Date(tls.not_after) : null;
  const daysLeft = expiresAt ? Math.round((expiresAt - new Date()) / 86400000) : null;
  const mode = (tls.mode || "").startsWith("letsencrypt") ? "letsencrypt" : "self-signed";

  async function withBusy(fn) {
    setBusy(true); setErr(null); setFlash(null);
    try { return await fn(); }
    catch (e) { setErr(e.detail || e.message); }
    finally { setBusy(false); }
  }

  async function regen(e) {
    e.preventDefault();
    if (!hostname.trim()) return;
    await withBusy(async () => {
      const r = await api.regenSelfSignedTls(hostname.trim());
      setInfo({ ...info, tls: r });
      setFlash("Self-signed cert installed. nginx reloaded.");
    });
  }
  async function issueLe(e) {
    e.preventDefault();
    if (!le.domain.trim() || !le.email.trim()) return;
    await withBusy(async () => {
      const r = await api.requestLetsEncrypt(le.domain.trim(), le.email.trim(), le.staging);
      setInfo({ ...info, tls: r });
      setFlash(`Let's Encrypt cert installed for ${le.domain.trim()}.`);
    });
  }
  async function renewLe() {
    await withBusy(async () => {
      const r = await api.renewLetsEncrypt();
      setInfo({ ...info, tls: r });
      setFlash("Renewal check complete.");
    });
  }

  return (
    <div className="card hero stack">
      <div className="row between">
        <h3>HTTPS / TLS</h3>
        {installed
          ? <span className="pill live"><span className="dot" /> {mode}</span>
          : <span className="pill warn"><span className="dot" /> no cert</span>}
      </div>

      {installed && (
        <table className="data" style={{ fontSize: "0.88rem" }}>
          <tbody>
            <tr><td className="muted">subject</td><td><code>{tls.subject}</code></td></tr>
            <tr><td className="muted">issuer</td><td><code>{tls.issuer}</code></td></tr>
            <tr><td className="muted">SANs</td><td><code>{tls.sans || "—"}</code></td></tr>
            <tr>
              <td className="muted">expires</td>
              <td>
                {expiresAt?.toLocaleString()}
                {daysLeft !== null && <span className="muted"> · {daysLeft} days left</span>}
              </td>
            </tr>
          </tbody>
        </table>
      )}

      <div className="row" style={{ borderBottom: "1px solid var(--border)", paddingBottom: "0.4rem" }}>
        <button
          type="button"
          className={tab === "self" ? "" : "ghost"}
          onClick={() => setTab("self")}
        >Self-signed</button>
        <button
          type="button"
          className={tab === "le" ? "" : "ghost"}
          onClick={() => setTab("le")}
        >Let's Encrypt</button>
        {mode === "letsencrypt" && (
          <button type="button" className="secondary" disabled={busy} onClick={renewLe}>
            {busy ? "running…" : "Renew now"}
          </button>
        )}
      </div>

      {tab === "self" && (
        <form className="row" onSubmit={regen} style={{ gap: "0.5rem", flexWrap: "wrap" }}>
          <input
            placeholder="hostname or IP for the cert"
            value={hostname}
            onChange={(e) => setHostname(e.target.value)}
            style={{ flex: "1 1 18rem", minWidth: "14rem" }}
            maxLength={253}
          />
          <button type="submit" disabled={busy || !hostname.trim()}>
            {busy ? "generating…" : "Generate self-signed"}
          </button>
        </form>
      )}

      {tab === "le" && (
        <form className="stack tight" onSubmit={issueLe}>
          <label className="field">
            domain
            <input
              placeholder="proxy.example.com"
              value={le.domain}
              onChange={(e) => setLe({ ...le, domain: e.target.value })}
              maxLength={253}
              required
            />
          </label>
          <label className="field">
            contact email
            <input
              type="email"
              placeholder="you@example.com"
              value={le.email}
              onChange={(e) => setLe({ ...le, email: e.target.value })}
              maxLength={254}
              required
            />
          </label>
          <label className="row" style={{ gap: "0.5rem", alignItems: "center" }}>
            <input
              type="checkbox"
              checked={le.staging}
              onChange={(e) => setLe({ ...le, staging: e.target.checked })}
            />
            <span className="muted" style={{ fontSize: "0.86rem" }}>
              Use Let's Encrypt <strong>staging</strong> CA (no rate limits, browsers warn — try this first)
            </span>
          </label>
          <div className="muted" style={{ fontSize: "0.82rem" }}>
            Requires: <strong>{le.domain || "your domain"}</strong> must resolve to this host,
            and this host's TCP port 80 must be reachable from the public internet.
            The challenge response is served by the frontend nginx at
            <code> /.well-known/acme-challenge/</code>.
          </div>
          <div className="row">
            <button type="submit" disabled={busy || !le.domain.trim() || !le.email.trim()}>
              {busy ? "requesting…" : "Get Let's Encrypt cert"}
            </button>
          </div>
        </form>
      )}

      {flash && <div className="pill live" style={{ alignSelf: "flex-start" }}>{flash}</div>}
      {err && <div className="error" style={{ whiteSpace: "pre-wrap" }}>{err}</div>}
    </div>
  );
}

// ----------------------------------------------------------------------------
// Page
// ----------------------------------------------------------------------------

export default function Settings() {
  return (
    <div className="container stack fade-in">
      <div>
        <Link to="/" className="backlink">← back</Link>
        <h2 style={{ marginTop: "0.4rem" }}>Settings</h2>
        <div className="muted" style={{ marginTop: "0.25rem", fontSize: "0.9rem" }}>
          Platform-wide configuration. Changes apply on save — no restart needed
          for runtime settings; TLS reloads nginx automatically.
        </div>
      </div>

      <GeneralSettingsCard />
      <TlsCard />
    </div>
  );
}
