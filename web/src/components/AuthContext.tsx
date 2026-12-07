import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api, getStoredToken, setStoredToken, UserInfo } from "../api/client";

interface AuthContextValue {
  user: UserInfo | null;
  loading: boolean;
  loginWithDemoRole: (role: string) => Promise<void>;
  loginWithPassword: (email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  hasRole: (...roles: string[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserInfo | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const hydrate = useCallback(async () => {
    const token = getStoredToken();
    if (!token) {
      setLoading(false);
      return;
    }
    try {
      const res = await api.me();
      setUser(res.user);
    } catch {
      setStoredToken(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void hydrate();
  }, [hydrate]);

  const loginWithDemoRole = async (role: string) => {
    const res = await api.demoLogin(role);
    setStoredToken(res.access_token);
    setUser(res.user);
  };

  const loginWithPassword = async (email: string, password: string) => {
    const res = await api.login(email, password);
    setStoredToken(res.access_token);
    setUser(res.user);
  };

  const signOut = async () => {
    try {
      await api.logout();
    } catch {
      // ignore network error on logout
    }
    setStoredToken(null);
    setUser(null);
  };

  const hasRole = (...roles: string[]) => {
    if (!user) return false;
    if (user.roles.includes("admin")) return true;
    return roles.some((r) => user.roles.includes(r));
  };

  return (
    <AuthContext.Provider value={{ user, loading, loginWithDemoRole, loginWithPassword, signOut, hasRole }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
