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
    <div className="container" style={{ maxWidth: 360, marginTop: "10vh" }}>
      <div className="card stack">
        <h2 style={{ margin: 0 }}>proxyforge</h2>
        <p className="muted" style={{ marginTop: 0 }}>Sign in to continue.</p>
        <form className="stack" onSubmit={submit}>
          <input
            type="email"
            placeholder="email"
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
          <input
            type="password"
            placeholder="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
          {err && <div className="error">{err}</div>}
          <button type="submit" disabled={pending}>
            {pending ? "Signing in…" : "Sign in"}
          </button>
        </form>
      </div>
    </div>
  );
}
