import { Activity, Download, FolderOpen, Layers, Map, Menu, PlusCircle, X } from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate, useParams } from "react-router-dom";
import { api } from "../api/client";

export function Layout() {
  const { projectId } = useParams<{ projectId?: string }>();
  const location = useLocation();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    setMenuOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!menuOpen) return;
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape") setMenuOpen(false);
    }
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [menuOpen]);

  return (
    <div className="app-shell">
      <header className="mobile-header">
        <button
          type="button"
          className="btn btn-secondary"
          aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
          aria-controls="primary-navigation"
          aria-expanded={menuOpen}
          onClick={() => setMenuOpen((open) => !open)}
        >
          {menuOpen ? <X size={20} /> : <Menu size={20} />}
        </button>
        <div className="brand-mark" aria-hidden="true">
          <Map size={19} />
        </div>
        <div>
          <div className="brand-title">Drone Mapping and Photogrammetry</div>
          <div className="brand-sub">Local Government Platform</div>
        </div>
      </header>

      <button
        type="button"
        className={`sidebar-backdrop ${menuOpen ? "is-visible" : ""}`}
        aria-label="Close navigation menu"
        tabIndex={menuOpen ? 0 : -1}
        onClick={() => setMenuOpen(false)}
      />

      <aside
        id="primary-navigation"
        className={`sidebar ${menuOpen ? "is-open" : ""}`}
        aria-label="Primary navigation"
      >
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            <Map size={20} />
          </div>
          <div>
            <div className="brand-title">Drone Mapping and Photogrammetry</div>
            <div className="brand-sub">Local Government Platform</div>
          </div>
        </div>

        <div className="nav-group-label">Workspace</div>
        <NavLink
          to="/projects"
          className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
          aria-current={location.pathname === "/projects" ? "page" : undefined}
        >
          <FolderOpen size={18} />
          <span>Projects</span>
        </NavLink>
        <NavLink to="/new" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
          <PlusCircle size={18} />
          <span>New Project</span>
        </NavLink>

        {projectId && (
          <>
            <div className="nav-group-label">Current Project</div>
            <NavLink
              to={`/projects/${projectId}/processing`}
              className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
            >
              <Activity size={18} />
              <span>Processing Status</span>
            </NavLink>
            <NavLink
              to={`/projects/${projectId}/results`}
              className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
            >
              <Layers size={18} />
              <span>Results &amp; Map</span>
            </NavLink>
            <NavLink
              to={`/projects/${projectId}/downloads`}
              className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
            >
              <Download size={18} />
              <span>Downloads</span>
            </NavLink>
          </>
        )}

        <div className="sidebar-footer">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={async () => {
              try {
                await api.signOut();
              } finally {
                navigate("/", { replace: true });
              }
            }}
          >
            Sign Out
          </button>
        </div>
      </aside>

      <main id="main-content" className="main-area">
        <Outlet />
      </main>
    </div>
  );
}
