"use client";

import { useEffect } from "react";
import { toast } from "sonner";

import { AppShell } from "@/components/layout/app-shell";
import { NOTICE_COOKIE } from "@/lib/auth/constants";
import { SessionProvider, useLogout, type SessionUser } from "@/lib/auth/session";

const NOTICES: Record<string, string> = {
  "admin-only": "Cette page est réservée aux administrateurs.",
};

/** Reads and deletes the one-shot notice left by `proxy.ts`, then shows it as a toast. */
function useProxyNotice() {
  useEffect(() => {
    const match = document.cookie.match(new RegExp(`(?:^|; )${NOTICE_COOKIE}=([^;]*)`));
    if (!match) return;
    document.cookie = `${NOTICE_COOKIE}=; Max-Age=0; Path=/; SameSite=Lax`;
    const message = NOTICES[decodeURIComponent(match[1] ?? "")];
    if (message) toast.error(message, { id: NOTICE_COOKIE });
  }, []);
}

/** The app shell wired to the real session: name, role, logout, ⌘K pages of the role. */
export function SignedInShell({
  user,
  children,
}: {
  user: SessionUser;
  children: React.ReactNode;
}) {
  useProxyNotice();
  const logout = useLogout();
  return (
    <SessionProvider user={user}>
      <AppShell
        user={{ fullName: user.full_name || user.email, email: user.email, role: user.role }}
        // Alert counts, notifications and product search arrive with Phase 5 data.
        alertCount={0}
        products={[]}
        actions={[]}
        onLogout={() => void logout()}
      >
        {children}
      </AppShell>
    </SessionProvider>
  );
}
