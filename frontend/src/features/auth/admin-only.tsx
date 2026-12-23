"use client";

import { ForbiddenPage } from "@/components/states/error-page";
import { useSession } from "@/lib/auth/session";

/**
 * Renders its children for administrators, the 403 page otherwise. `proxy.ts` already
 * sends a gestionnaire away; this covers a role changed during the session. UX only:
 * Django refuses the calls anyway.
 */
export function AdminOnly({ children }: { children: React.ReactNode }) {
  const user = useSession();
  return user.role === "ADMIN" ? children : <ForbiddenPage />;
}
