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

/**
 * POST /api/auth/login — checks the credentials with Django, keeps the tokens in httpOnly
 * cookies and returns only `{user}`. Django's errors (400, 401, 429) are relayed as is.
 */
export async function POST(request: Request) {
  if (!hasTrustedOrigin(request)) {
    return NextResponse.json(FORBIDDEN_ORIGIN, { status: 403 });
  }
  let response: Response;
  try {
    response = await fetch(apiUrl("auth/login/"), {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
        "Accept-Language": "fr",
        ...forwardedHeaders(request),
      },
      body: await request.text(),
      cache: "no-store",
    });
  } catch {
    return backendDown();
  }
  if (!response.ok) return relay(response);

  const { access, refresh, user } = (await response.json()) as TokenPair & { user: unknown };
  const result = NextResponse.json({ user });
  setSession(result, { access, refresh });
  return result;
}
