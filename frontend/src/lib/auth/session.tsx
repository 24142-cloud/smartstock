"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { createContext, useContext } from "react";

import type { Schemas } from "@/lib/api/client";

import { postBff } from "./bff";
import { LOGIN_PATH } from "./constants";

export type SessionUser = Schemas["UserMe"];

const SessionContext = createContext<SessionUser | null>(null);

/** The signed-in user, loaded on the server by the `(app)` layout. */
export function SessionProvider({
  user,
  children,
}: {
  user: SessionUser;
  children: React.ReactNode;
}) {
  return <SessionContext.Provider value={user}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionUser {
  const user = useContext(SessionContext);
  if (!user) throw new Error("useSession must be used inside SessionProvider");
  return user;
}

/**
 * Ends the session (Django blacklists the refresh token), forgets every cached query of
 * the session and opens the login page.
 */
export function useLogout(): () => Promise<void> {
  const router = useRouter();
  const queryClient = useQueryClient();
  return async () => {
    try {
      await postBff("/api/auth/logout");
    } finally {
      queryClient.clear();
      router.replace(LOGIN_PATH);
      router.refresh();
    }
  };
}
