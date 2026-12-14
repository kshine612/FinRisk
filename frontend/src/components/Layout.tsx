import { Link, NavLink, Outlet } from "react-router-dom";

import { BrandMark } from "./BrandMark";
import { useAuth } from "../auth/AuthContext";

export function Layout() {
  const { user, signOut } = useAuth();
  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <Link className="brand" to="/dashboard" aria-label="FinRisk dashboard">
            <BrandMark />
            FinRisk
          </Link>
          <nav aria-label="Main">
            <NavLink to="/invest">Invest</NavLink>
            <NavLink to="/assets">Assets</NavLink>
            <NavLink to="/portfolios">Portfolios</NavLink>
            {user?.is_admin && <NavLink to="/jobs">Jobs</NavLink>}
            <Link to="/dashboard#about">About</Link>
            <Link to="/dashboard#contact">Contact</Link>
          </nav>
          <span className="spacer" />
          <span className="muted small">{user?.email}</span>
          <button type="button" className="button ghost" onClick={signOut}>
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
