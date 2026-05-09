import { useEffect, useState } from "react";
import { Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { api } from "./api.js";
import Login from "./pages/Login.jsx";
import Tenants from "./pages/Tenants.jsx";
import TenantDetail from "./pages/TenantDetail.jsx";

export default function App() {
  const [me, setMe] = useState(undefined);   // undefined = loading; null = anon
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
        <p className="muted">Loading…</p>
      </div>
    );
  }

  return (
    <>
      {me && (
        <nav className="topbar">
          <span className="brand">proxyforge</span>
          <span className="muted">
            {me.email} {me.is_platform_admin ? "(platform)" : `(tenant: ${me.tenant_slug})`}
            {"  "}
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
          </span>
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
      </Routes>
    </>
  );
}
