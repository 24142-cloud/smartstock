import { NextResponse } from "next/server";

import {
  apiUrl,
  FORBIDDEN_ORIGIN,
  forwardedHeaders,
  hasTrustedOrigin,
  setSession,
  type TokenPair,
} from "@/lib/auth/django";
import { backendDown, relay } from "@/lib/auth/relay";
import { callWithSession, finishSession, sessionExpired } from "@/lib/auth/session-call";

/**
 * POST /api/auth/change-password — Django revokes every refresh token of the user after a
 * change, so the BFF signs the current session in again with the new password: the user
 * stays connected here and every other device is signed out.
 */
export async function POST(request: Request) {
  if (!hasTrustedOrigin(request)) {
    return NextResponse.json(FORBIDDEN_ORIGIN, { status: 403 });
  }
  const body = await request.text();
  const headers = {
    "Content-Type": "application/json",
    Accept: "application/json",
    "Accept-Language": "fr",
    ...forwardedHeaders(request),
  };

  let email: string | undefined;
  let call;
  try {
    call = await callWithSession(async (access) => {
      const auth = { ...headers, Authorization: `Bearer ${access}` };
      const me = await fetch(apiUrl("auth/me/"), { headers: auth, cache: "no-store" });
      if (!me.ok) return me;
      email = ((await me.json()) as { email: string }).email;
      return fetch(apiUrl("auth/change-password/"), {
        method: "POST",
        headers: auth,
        body,
        cache: "no-store",
      });
    });
  } catch {
    return backendDown();
  }
  if (!call.response) return sessionExpired();
  if (call.response.status !== 204 || !email) {
    return finishSession(call, await relay(call.response));
  }

  const { new_password: password } = JSON.parse(body) as { new_password: string };
  const login = await fetch(apiUrl("auth/login/"), {
    method: "POST",
    headers,
    body: JSON.stringify({ email, password }),
    cache: "no-store",
  });
  if (!login.ok) return sessionExpired();
  const tokens = (await login.json()) as TokenPair;
  const response = new NextResponse(null, { status: 204 });
  setSession(response, { access: tokens.access, refresh: tokens.refresh });
  return response;
}
