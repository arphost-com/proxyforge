import { useEffect, useState } from "react";
import { Link, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { api } from "./api.js";
import Login from "./pages/Login.jsx";
import Tenants from "./pages/Tenants.jsx";
import TenantDetail from "./pages/TenantDetail.jsx";
import Admins from "./pages/Admins.jsx";
import Security from "./pages/Security.jsx";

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

  useEffect(() => {
    api
      .me()
      .then(setMe)
      .catch((err) => {
        if (err.status === 401) setMe(null);
        else throw err;
      });
  }, []);

  if (me === undefined) {
    return (
      <div className="container">
        <span className="pill"><span className="dot" /> Booting</span>
      </div>
    );
  }

  return (
    <>
      {me && (
        <nav className="topbar">
          <Brand />
          <div className="userbox">
            {me.is_platform_admin && (
              <Link to="/admins" className="navlink">admins</Link>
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
          element={me ? <Tenants me={me} /> : <Navigate to="/login" replace />}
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
      </Routes>
    </>
  );
}
