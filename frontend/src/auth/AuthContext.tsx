import { useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { getToken, request, setToken, setUnauthorizedHandler } from "../api/client";
import type { User } from "../api/types";

type Status = "loading" | "authenticated" | "anonymous";

interface AuthValue {
  status: Status;
  user: User | null;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => void;
  /** The person chose to sign out (as opposed to a session that expired). */
  signedOut: boolean;
  signOut: () => void;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [status, setStatus] = useState<Status>(getToken() ? "loading" : "anonymous");
  const [signedOut, setSignedOut] = useState(false);

  const logout = useCallback(() => {
    setToken(null);
    setUser(null);
    setStatus("anonymous");
    queryClient.clear();
  }, [queryClient]);

  useEffect(() => {
    setUnauthorizedHandler(logout);
    return () => setUnauthorizedHandler(null);
  }, [logout]);

  useEffect(() => {
    if (!getToken()) return;
    let cancelled = false;
    request<User>("/auth/me")
      .then((me) => {
        if (cancelled) return;
        setUser(me);
        setStatus("authenticated");
      })
      .catch(() => {
        if (!cancelled) logout();
      });
    return () => {
      cancelled = true;
    };
  }, [logout]);

  const login = useCallback(async (email: string, password: string) => {
    const result = await request<{ access_token: string }>("/auth/login", {
      method: "POST",
      form: { username: email, password },
      skipAuthRedirect: true,
    });
    setToken(result.access_token);
    setUser(await request<User>("/auth/me"));
    setStatus("authenticated");
    setSignedOut(false);
  }, []);

  const register = useCallback(
    async (email: string, password: string) => {
      await request<User>("/auth/register", {
        method: "POST",
        json: { email, password },
        skipAuthRedirect: true,
      });
      await login(email, password);
    },
    [login],
  );

  const signOut = useCallback(() => {
    setSignedOut(true);
    logout();
  }, [logout]);

  const value = useMemo(
    () => ({ status, user, login, register, logout, signedOut, signOut }),
    [status, user, login, register, logout, signedOut, signOut],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
