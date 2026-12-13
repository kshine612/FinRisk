import { Navigate, Outlet, useLocation } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { Loading } from "./ui";

export function RequireAuth() {
  const { status, signedOut } = useAuth();
  const location = useLocation();
  if (status === "loading") return <Loading label="Checking your session" />;
  if (status === "anonymous" && signedOut) return <Navigate to="/" replace />;
  if (status === "anonymous") return <Navigate to="/login" replace state={{ from: `${location.pathname}${location.search}` }} />;
  return <Outlet />;
}
