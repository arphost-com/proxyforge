import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api.js";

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
  const diff = Date.now() - new Date(iso).getTime();
  if (diff < 60_000) return "just now";
  if (diff < 3600_000) return `${Math.round(diff / 60_000)}m ago`;
  if (diff < 86_400_000) return `${Math.round(diff / 3600_000)}h ago`;
  return `${Math.round(diff / 86_400_000)}d ago`;
}

function CopyChip({ label, value }) {
  const [ok, setOk] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setOk(true);
      setTimeout(() => setOk(false), 1400);
    } catch { /* ignored */ }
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

function LoginForm({ onLogin }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState(null);
  const [pending, setPending] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setErr(null);
    setPending(true);
    try {
      const me = await api.clientLogin(username.trim(), password);
      onLogin(me);
    } catch (e) {
      setErr(e.detail || e.message);
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="login-stage">
      <div className="login-card stack">
        <div>
          <div className="brand-display">
            proxy<span className="forge">forge</span>
          </div>
          <div className="tagline">// client portal · sign in with your proxy credentials</div>
        </div>
        <form className="stack tight" onSubmit={submit}>
          <label className="field">
            username
            <input
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
              autoFocus
              style={{ fontFamily: "var(--font-mono)" }}
            />
          </label>
          <label className="field">
            password
            <input
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </label>
          {err && <div className="error">{err}</div>}
          <button type="submit" disabled={pending} style={{ marginTop: "0.4rem" }}>
            {pending ? "Authenticating…" : "Sign in →"}
          </button>
        </form>
        <div className="row" style={{ justifyContent: "center", paddingTop: "0.25rem" }}>
          <span className="muted mono" style={{ fontSize: "0.78rem" }}>
            admins → <a href="/login">/login</a>
          </span>
        </div>
      </div>
    </div>
  );
}

function Dashboard({ me, setMe }) {
  const [err, setErr] = useState(null);
  const [showRotate, setShowRotate] = useState(false);
  const [rotate, setRotate] = useState({ current: "", next: "", confirm: "" });
  const [rotating, setRotating] = useState(false);
  const navigate = useNavigate();

  useEffect(() => {
    const t = setInterval(() => {
      api.clientMe().then(setMe).catch(() => {});
    }, 8000);
    return () => clearInterval(t);
  }, []);

  const conn = useMemo(() => {
    const host = window.location.hostname;
    const proto = window.location.protocol;
    return {
      host,
      http: `${host}:3128`,
      socks: `${host}:1080`,
      pac: `${proto}//${window.location.host}/pac/proxy.pac`,
    };
  }, []);

  async function submitRotate(e) {
    e.preventDefault();
    setErr(null);
    if (rotate.next !== rotate.confirm) {
      setErr("new password and confirmation don't match");
      return;
    }
    setRotating(true);
    try {
      const fresh = await api.clientRotate(rotate.current, rotate.next);
      setMe(fresh);
      setRotate({ current: "", next: "", confirm: "" });
      setShowRotate(false);
    } catch (e) {
      setErr(e.detail || e.message);
    } finally {
      setRotating(false);
    }
  }

  async function logout() {
    await api.clientLogout();
    setMe(null);
    navigate("/client/login", { replace: true });
  }

  return (
    <>
      <nav className="topbar">
        <span className="brandmark">
          <span className="glyph">P</span>
          <span>proxy<span className="forge">forge</span></span>
        </span>
        <div className="userbox">
          <span className="pill role">client · {me.tenant_slug}</span>
          <span className="email">{me.username}</span>
          <button className="secondary" onClick={logout}>Sign out</button>
        </div>
      </nav>

      <div className="container stack fade-in">
        <div>
          <h2>Welcome, <span className="mono">{me.username}</span></h2>
          <div className="muted" style={{ marginTop: "0.25rem", fontSize: "0.9rem" }}>
            You're a proxy user on <strong>{me.tenant_name}</strong>. These are your connection details and your usage so far.
          </div>
        </div>

        <div className="stats">
          <div className="stat">
            <span className="k">Data through proxy</span>
            <span className="v" style={{ fontSize: "1.2rem", letterSpacing: 0 }}>
              {formatBytes(me.bytes_total)}
            </span>
          </div>
          <div className="stat">
            <span className="k">Connections</span>
            <span className="v">{me.conn_count}</span>
          </div>
          <div className="stat">
            <span className="k">Last activity</span>
            <span className="v" style={{ fontSize: "1.05rem", letterSpacing: 0 }}>
              {formatRelative(me.last_seen)}
            </span>
          </div>
        </div>

        <div className="card hero stack">
          <div className="row between">
            <h3>Your connection info</h3>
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
            Username <code>{me.username}</code> · password as set by your administrator.
            {me.ip_allowlist && (
              <> · Allowed from <code className="mono">{me.ip_allowlist}</code> only.</>
            )}
          </div>
          {me.last_src_ip && (
            <div className="dim mono" style={{ fontSize: "0.8rem" }}>
              last seen from {me.last_src_ip}
            </div>
          )}
        </div>

        <div className="card stack tight">
          <div className="row between">
            <h3>Change password</h3>
            {!showRotate && (
              <button className="secondary" onClick={() => setShowRotate(true)}>
                Rotate password
              </button>
            )}
          </div>
          {showRotate && (
            <form className="stack tight" onSubmit={submitRotate}>
              <label className="field">
                current password
                <input type="password" value={rotate.current}
                       onChange={(e) => setRotate({ ...rotate, current: e.target.value })}
                       required />
              </label>
              <label className="field">
                new password (min. 8)
                <input type="password" value={rotate.next}
                       onChange={(e) => setRotate({ ...rotate, next: e.target.value })}
                       required minLength={8} />
              </label>
              <label className="field">
                confirm new password
                <input type="password" value={rotate.confirm}
                       onChange={(e) => setRotate({ ...rotate, confirm: e.target.value })}
                       required minLength={8} />
              </label>
              {err && <div className="error">{err}</div>}
              <div className="row">
                <button type="submit" disabled={rotating}>
                  {rotating ? "Rotating…" : "Confirm rotation"}
                </button>
                <button type="button" className="ghost"
                        onClick={() => { setShowRotate(false); setRotate({ current: "", next: "", confirm: "" }); setErr(null); }}>
                  Cancel
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </>
  );
}

export default function ClientPortal() {
  const [me, setMe] = useState(undefined); // undefined = loading, null = anon

  useEffect(() => {
    api.clientMe().then(setMe).catch((err) => {
      if (err.status === 401) setMe(null); else throw err;
    });
  }, []);

  if (me === undefined) {
    return <div className="container"><span className="pill"><span className="dot" /> Booting</span></div>;
  }
  if (!me) return <LoginForm onLogin={setMe} />;
  return <Dashboard me={me} setMe={setMe} />;
}
