import { NavLink, Outlet } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";

export function Layout() {
  const { user, logout } = useAuth();
  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <span className="brand">FinRisk</span>
          <nav aria-label="Main">
            <NavLink to="/dashboard">Dashboard</NavLink>
            <NavLink to="/invest">Invest</NavLink>
            <NavLink to="/assets">Assets</NavLink>
            <NavLink to="/portfolios">Portfolios</NavLink>
            {user?.is_admin && <NavLink to="/jobs">Jobs</NavLink>}
          </nav>
          <span className="spacer" />
          <span className="muted small">{user?.email}</span>
          <button type="button" className="button ghost" onClick={logout}>
            Sign out
          </button>
        </div>
      </header>
      <main className="page">
        <Outlet />
      </main>
    </>
  );
}
