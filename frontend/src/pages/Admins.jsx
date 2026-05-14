import { Link } from "react-router-dom";
import AdminsPanel from "../components/AdminsPanel.jsx";

export default function Admins({ me }) {
  return (
    <div className="container stack fade-in">
      <div>
        <Link to="/" className="backlink">← back</Link>
        <h2 style={{ marginTop: "0.4rem" }}>Administrators</h2>
        <div className="muted" style={{ marginTop: "0.25rem", fontSize: "0.9rem" }}>
          Platform admins manage every operator; tenant admins manage only
          their own. Open a tenant to add admins scoped to it.
        </div>
      </div>
      <AdminsPanel me={me} tenantId={null} />
    </div>
  );
}
