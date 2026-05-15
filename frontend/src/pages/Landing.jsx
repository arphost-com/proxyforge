import { Link } from "react-router-dom";

/**
 * Unauthenticated landing page — the front door.
 *
 * Two roles can sign into proxyforge:
 *   • administrators (the people who manage tenants + users)
 *   • proxy users    (the people who actually USE the proxy day to day)
 *
 * Both can land here without knowing the URL of their own portal.
 */
export default function Landing() {
  return (
    <div className="login-stage">
      <div className="landing-card stack">
        <div>
          <div className="brand-display">
            proxy<span className="forge">forge</span>
          </div>
          <div className="tagline">// multi-tenant proxy infrastructure</div>
        </div>

        <p className="landing-lead">
          Welcome. Pick the door that fits — administrators run the show
          from the dashboard; proxy users get their own connection details
          and password from the client portal.
        </p>

        <div className="landing-doors">
          <Link to="/login" className="door">
            <div className="door-eyebrow">→ administrator</div>
            <div className="door-title">Dashboard</div>
            <div className="door-body">
              Sign in to manage tenants, proxy users, admins, security, and
              reports.
            </div>
            <div className="door-cta">Admin sign-in →</div>
          </Link>

          <Link to="/client/login" className="door">
            <div className="door-eyebrow">→ proxy user</div>
            <div className="door-title">Client portal</div>
            <div className="door-body">
              See your own connection info, watch your usage, and change
              your proxy password — no admin needed.
            </div>
            <div className="door-cta">Open client portal →</div>
          </Link>
        </div>

        <div className="row" style={{ justifyContent: "center", paddingTop: "0.25rem" }}>
          <span className="pill live"><span className="dot" /> operational</span>
        </div>
      </div>
    </div>
  );
}
