import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api.js";

export default function Login({ onLogin }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState(null);
  const [pending, setPending] = useState(false);
  const navigate = useNavigate();

  async function submit(e) {
    e.preventDefault();
    setErr(null);
    setPending(true);
    try {
      const me = await api.login(email, password);
      onLogin(me);
      navigate("/", { replace: true });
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
          <div className="tagline">// multi-tenant proxy infrastructure</div>
        </div>

        <form className="stack tight" onSubmit={submit}>
          <label className="field">
            email
            <input
              type="email"
              placeholder="you@example.com"
              autoComplete="username"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoFocus
            />
          </label>
          <label className="field">
            password
            <input
              type="password"
              placeholder="••••••••••••"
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
          <span className="pill live"><span className="dot" /> operational</span>
        </div>
      </div>
    </div>
  );
}
