import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { ACCESS_COOKIE, REFRESH_COOKIE } from "@/lib/auth/constants";
import {
  apiUrl,
  clearSession,
  FORBIDDEN_ORIGIN,
  forwardedHeaders,
  hasTrustedOrigin,
  refreshOnce,
} from "@/lib/auth/django";
import { isExpired } from "@/lib/auth/jwt";

/**
 * POST /api/auth/logout — blacklists the refresh token in Django (journalised LOGOUT), then
 * clears the cookies. The cookies are cleared even when Django cannot be reached.
 */
export async function POST(request: Request) {
  if (!hasTrustedOrigin(request)) {
    return NextResponse.json(FORBIDDEN_ORIGIN, { status: 403 });
  }
  const store = await cookies();
  let access = store.get(ACCESS_COOKIE)?.value;
  let refresh = store.get(REFRESH_COOKIE)?.value;
  if (refresh && isExpired(access)) {
    // Django's logout needs a valid access token: rotate first, then blacklist the new pair.
    const tokens = await refreshOnce(refresh);
    access = tokens?.access;
    refresh = tokens?.refresh;
  }
  if (access && refresh) {
    try {
      await fetch(apiUrl("auth/logout/"), {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${access}`,
          ...forwardedHeaders(request),
        },
        body: JSON.stringify({ refresh }),
        cache: "no-store",
      });
    } catch {
      // The session ends in the browser anyway; the refresh token expires on its own.
    }
  }
  const response = new NextResponse(null, { status: 204 });
  clearSession(response);
  return response;
}
