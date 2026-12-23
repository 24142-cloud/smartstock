import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { REFRESH_COOKIE } from "@/lib/auth/constants";
import {
  clearSession,
  FORBIDDEN_ORIGIN,
  hasTrustedOrigin,
  refreshOnce,
  SESSION_EXPIRED,
  setSession,
} from "@/lib/auth/django";

/** POST /api/auth/refresh — rotates the refresh cookie; 401 (cookies cleared) when it fails. */
export async function POST(request: Request) {
  if (!hasTrustedOrigin(request)) {
    return NextResponse.json(FORBIDDEN_ORIGIN, { status: 403 });
  }
  const refresh = (await cookies()).get(REFRESH_COOKIE)?.value;
  const tokens = refresh ? await refreshOnce(refresh) : null;
  if (!tokens) {
    const response = NextResponse.json(SESSION_EXPIRED, { status: 401 });
    clearSession(response);
    return response;
  }
  const response = NextResponse.json({ ok: true });
  setSession(response, tokens);
  return response;
}
