"use client";

/* eslint-disable react-hooks/set-state-in-effect */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { loginRequest, logoutRequest, refreshSession } from "@/lib/api";
import type { AuthPayload, AuthUser } from "@/lib/types";

type AuthContextValue = {
  user: AuthUser | null;
  ready: boolean;
  login: (identifier: string, password: string) => Promise<AuthPayload>;
  logout: () => Promise<void>;
  reload: () => Promise<void>;
};
const AuthContext = createContext<AuthContextValue | null>(null);

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: { queries: { staleTime: 30_000, retry: 1 } },
      }),
  );
  const [user, setUser] = useState<AuthUser | null>(null);
  const [ready, setReady] = useState(false);
  const router = useRouter();
  const reload = async () => {
    const auth = await refreshSession();
    setUser(auth?.user || null);
    setReady(true);
  };
  useEffect(() => {
    void reload();
  }, []);
  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      ready,
      login: async (identifier, password) => {
        const auth = await loginRequest(identifier, password);
        setUser(auth.user);
        return auth;
      },
      logout: async () => {
        await logoutRequest();
        setUser(null);
        queryClient.clear();
        router.push("/login");
      },
      reload,
    }),
    [user, ready, queryClient, router],
  );
  return (
    <QueryClientProvider client={queryClient}>
      <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
    </QueryClientProvider>
  );
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("Auth provider tapılmadı");
  return value;
}
