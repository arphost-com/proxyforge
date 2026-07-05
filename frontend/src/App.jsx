import { useEffect, useState } from "react";
import { Link, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { api } from "./api.js";
import Login from "./pages/Login.jsx";
import Tenants from "./pages/Tenants.jsx";
import TenantDetail from "./pages/TenantDetail.jsx";
import Admins from "./pages/Admins.jsx";
import Security from "./pages/Security.jsx";
import Settings from "./pages/Settings.jsx";
import ClientPortal from "./pages/ClientPortal.jsx";
import Landing from "./pages/Landing.jsx";
import Footer from "./components/Footer.jsx";

function Brand() {
  return (
    <Link to="/" className="brandmark" style={{ color: "inherit" }}>
      <span className="glyph">P</span>
      <span>proxy<span className="forge">forge</span></span>
    </Link>
  );
}

export default function App() {
  const [me, setMe] = useState(undefined); // undefined = loading; null = anon
  const navigate = useNavigate();

  // The /client/* surface is entirely independent of admin auth. Don't
  // probe /api/auth/me when a visitor is heading there — saves a 401
  // round-trip and avoids racing the ClientPortal's own auth probe.
  const isClient = typeof window !== "undefined" && window.location.pathname.startsWith("/client");

  useEffect(() => {
    if (isClient) { setMe(null); return; }
    api
      .me()
      .then(setMe)
      .catch((err) => {
        if (err.status === 401) setMe(null);
        else throw err;
      });
  }, [isClient]);

  if (isClient) {
    return (
      <>
        <Routes>
          <Route path="/client/*" element={<ClientPortal />} />
        </Routes>
        <Footer />
      </>
    );
  }

  if (me === undefined) {
    return (
      <>
        <div className="container">
          <span className="pill"><span className="dot" /> Booting</span>
        </div>
        <Footer />
      </>
    );
  }

  return (
    <>
      {me && (
        <nav className="topbar">
          <Brand />
          <div className="userbox">
            {me.is_platform_admin && (
              <>
                <Link to="/admins" className="navlink">admins</Link>
                <Link to="/settings" className="navlink">settings</Link>
              </>
            )}
            <Link to="/security" className="navlink">security</Link>
            <span className="pill role">
              {me.is_platform_admin ? "platform admin" : `tenant · ${me.tenant_slug}`}
            </span>
            <span className="email">{me.email}</span>
            <button
              className="secondary"
              onClick={async () => {
                await api.logout();
                setMe(null);
                navigate("/login", { replace: true });
              }}
            >
              Sign out
            </button>
          </div>
        </nav>
      )}
      <Routes>
        <Route
          path="/login"
          element={me ? <Navigate to="/" replace /> : <Login onLogin={setMe} />}
        />
        <Route
          path="/"
          element={me ? <Tenants me={me} /> : <Landing />}
        />
        <Route
          path="/tenants/:tenantId"
          element={me ? <TenantDetail me={me} /> : <Navigate to="/login" replace />}
        />
        <Route
          path="/admins"
          element={
            me && me.is_platform_admin
              ? <Admins me={me} />
              : <Navigate to={me ? "/" : "/login"} replace />
          }
        />
        <Route
          path="/security"
          element={me ? <Security me={me} /> : <Navigate to="/login" replace />}
        />
        <Route
          path="/settings"
          element={
            me && me.is_platform_admin
              ? <Settings />
              : <Navigate to={me ? "/" : "/login"} replace />
          }
        />
      </Routes>
      <Footer />
    </>
  );
}
