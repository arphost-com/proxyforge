import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";

export default function Security({ me }) {
  const [status, setStatus] = useState(null);
  const [err, setErr] = useState(null);
  const [phase, setPhase] = useState("idle"); // idle | enrolling | confirming | disabling
  const [secret, setSecret] = useState("");
  const [otpUri, setOtpUri] = useState("");
  const [codes, setCodes] = useState([]);
  const [confirmCode, setConfirmCode] = useState("");
  const [disableForm, setDisableForm] = useState({ password: "", code: "", is_recovery: false });

  async function refresh() {
    try { setStatus(await api.totpStatus()); }
    catch (e) { setErr(e.detail || e.message); }
  }
  useEffect(() => { refresh(); }, []);

  async function begin() {
    setErr(null);
    try {
      const r = await api.totpBegin();
      setSecret(r.secret);
      setOtpUri(r.otpauth_uri);
      setCodes(r.recovery_codes);
      setPhase("confirming");
    } catch (e) { setErr(e.detail || e.message); }
  }
  async function confirm(e) {
    e.preventDefault();
    setErr(null);
    try {
      const s = await api.totpConfirm(confirmCode.trim());
      setStatus(s);
      setPhase("idle");
      setConfirmCode("");
      // Keep `codes` on screen — the user must record them before
      // navigating away. They're hashed in the DB now, so this is their
      // only chance. We clear them when they click "I saved them".
    } catch (e) { setErr(e.detail || e.message); }
  }
  function dismissCodes() { setCodes([]); setSecret(""); setOtpUri(""); }

  async function disable(e) {
    e.preventDefault();
    setErr(null);
    try {
      const s = await api.totpDisable(disableForm.password, disableForm.code.trim(), disableForm.is_recovery);
      setStatus(s);
      setDisableForm({ password: "", code: "", is_recovery: false });
      setPhase("idle");
    } catch (e) { setErr(e.detail || e.message); }
  }

  if (!status) return <div className="container"><span className="pill"><span className="dot" /> loading</span></div>;

  return (
    <div className="container stack fade-in">
      <div>
        <Link to="/" className="backlink">← back</Link>
        <h2 style={{ marginTop: "0.4rem" }}>Security</h2>
        <div className="muted" style={{ marginTop: "0.25rem", fontSize: "0.9rem" }}>
          Two-factor authentication for <code>{me.email}</code>.
        </div>
      </div>

      <div className="card hero stack">
        <div className="row between">
          <h3>Two-factor authentication</h3>
          {status.totp_enabled
            ? <span className="pill live"><span className="dot" /> enabled</span>
            : <span className="pill warn"><span className="dot" /> off</span>}
        </div>
        <div className="muted" style={{ fontSize: "0.9rem" }}>
          {status.totp_enabled
            ? `Enrolled ${new Date(status.totp_enrolled_at).toLocaleString()} · `
              + `${status.recovery_codes_remaining}/10 recovery codes remaining.`
            : "Sign-ins for this account only require a password. Enable an authenticator app to add a second factor."}
        </div>

        {!status.totp_enabled && phase === "idle" && (
          <button onClick={begin}>Enable 2FA</button>
        )}

        {phase === "confirming" && (
          <>
            <div className="grid-2" style={{ marginTop: "0.4rem" }}>
              <div className="stack tight">
                <h4>1 · Scan with your authenticator</h4>
                <div className="qr-frame">
                  <img src="/api/auth/2fa/qr" alt="TOTP QR code" />
                </div>
                <div className="muted" style={{ fontSize: "0.82rem" }}>
                  Or enter the secret manually:{" "}
                  <code style={{ wordBreak: "break-all" }}>{secret}</code>
                </div>
              </div>

              <div className="stack tight">
                <h4>2 · Confirm with a code</h4>
                <form className="stack tight" onSubmit={confirm}>
                  <label className="field">
                    6-digit code
                    <input
                      inputMode="numeric"
                      pattern="[0-9]*"
                      maxLength={6}
                      placeholder="123456"
                      value={confirmCode}
                      onChange={(e) => setConfirmCode(e.target.value)}
                      style={{ fontFamily: "var(--font-mono)", letterSpacing: "0.3em", fontSize: "1.05rem" }}
                      required
                    />
                  </label>
                  <button type="submit">Confirm enrolment</button>
                </form>
              </div>
            </div>

            {codes.length > 0 && (
              <div className="recovery-box stack tight">
                <h4>Recovery codes — save them now</h4>
                <div className="muted" style={{ fontSize: "0.85rem" }}>
                  Each code works once. If you lose your authenticator, these
                  are the only way back in. They are <strong>not</strong> shown
                  again.
                </div>
                <div className="recovery-grid">
                  {codes.map((c) => <code key={c}>{c}</code>)}
                </div>
                <div className="row">
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => {
                      navigator.clipboard?.writeText(codes.join("\n"));
                    }}
                  >Copy all</button>
                  <button type="button" className="ghost" onClick={dismissCodes}>
                    I saved them — hide
                  </button>
                </div>
              </div>
            )}
          </>
        )}

        {status.totp_enabled && phase !== "disabling" && (
          <button className="danger" onClick={() => setPhase("disabling")}>
            Disable 2FA
          </button>
        )}
        {status.totp_enabled && phase === "disabling" && (
          <form className="stack tight" onSubmit={disable}>
            <div className="muted" style={{ fontSize: "0.86rem" }}>
              Disabling 2FA requires your password and a fresh authenticator code (or a recovery code).
            </div>
            <label className="field">
              password
              <input type="password" value={disableForm.password}
                     onChange={(e) => setDisableForm({ ...disableForm, password: e.target.value })}
                     required />
            </label>
            <label className="field">
              {disableForm.is_recovery ? "recovery code" : "totp code"}
              <input
                inputMode={disableForm.is_recovery ? "text" : "numeric"}
                value={disableForm.code}
                onChange={(e) => setDisableForm({ ...disableForm, code: e.target.value })}
                required
                style={{ fontFamily: "var(--font-mono)" }}
              />
            </label>
            {err && <div className="error">{err}</div>}
            <div className="row">
              <button type="submit" className="danger">Confirm disable</button>
              <button type="button" className="ghost"
                      onClick={() => setDisableForm({ ...disableForm, is_recovery: !disableForm.is_recovery, code: "" })}>
                {disableForm.is_recovery ? "use TOTP instead" : "use recovery code instead"}
              </button>
              <button type="button" className="secondary"
                      onClick={() => { setPhase("idle"); setDisableForm({ password: "", code: "", is_recovery: false }); }}>
                Cancel
              </button>
            </div>
          </form>
        )}

        {err && phase !== "disabling" && <div className="error">{err}</div>}
      </div>
    </div>
  );
}
