import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api.js";

export default function Login({ onLogin }) {
  const [step, setStep] = useState("creds"); // "creds" | "2fa"
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [challenge, setChallenge] = useState(null);
  const [code, setCode] = useState("");
  const [useRecovery, setUseRecovery] = useState(false);
  const [err, setErr] = useState(null);
  const [pending, setPending] = useState(false);
  const navigate = useNavigate();

  async function submitCreds(e) {
    e.preventDefault();
    setErr(null);
    setPending(true);
    try {
      const result = await api.login(email, password);
      if (result && result.needs_2fa) {
        setChallenge(result.challenge_token);
        setStep("2fa");
      } else {
        onLogin(result);
        navigate("/", { replace: true });
      }
    } catch (e) {
      setErr(e.detail || e.message);
    } finally {
      setPending(false);
    }
  }

  async function submit2fa(e) {
    e.preventDefault();
    setErr(null);
    setPending(true);
    try {
      const me = await api.login2fa(challenge, code.trim(), useRecovery);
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

        {step === "creds" && (
          <form className="stack tight" onSubmit={submitCreds}>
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
        )}

        {step === "2fa" && (
          <form className="stack tight" onSubmit={submit2fa}>
            <div className="muted" style={{ fontSize: "0.88rem" }}>
              Enter the {useRecovery ? "recovery code" : "6-digit code from your authenticator"}.
            </div>
            <label className="field">
              {useRecovery ? "recovery code" : "totp code"}
              <input
                inputMode={useRecovery ? "text" : "numeric"}
                pattern={useRecovery ? undefined : "[0-9]*"}
                placeholder={useRecovery ? "10 hex chars" : "123456"}
                autoComplete="one-time-code"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                required
                autoFocus
                style={{ fontFamily: "var(--font-mono)", letterSpacing: useRecovery ? 0 : "0.3em", fontSize: "1.05rem" }}
              />
            </label>
            {err && <div className="error">{err}</div>}
            <button type="submit" disabled={pending} style={{ marginTop: "0.4rem" }}>
              {pending ? "Verifying…" : "Verify →"}
            </button>
            <button
              type="button"
              className="ghost"
              onClick={() => { setUseRecovery((v) => !v); setCode(""); setErr(null); }}
              style={{ marginTop: "0.2rem" }}
            >
              {useRecovery ? "use authenticator app instead" : "use a recovery code instead"}
            </button>
          </form>
        )}

        <div className="row" style={{ justifyContent: "center", paddingTop: "0.25rem" }}>
          <span className="pill live"><span className="dot" /> operational</span>
        </div>
        <div className="login-altlink">
          Not an admin? <a href="/client/login">Open the client portal →</a>
        </div>
      </div>
    </div>
  );
}
