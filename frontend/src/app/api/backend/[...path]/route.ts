import { NextResponse } from "next/server";

import {
  apiUrl,
  errorBody,
  FORBIDDEN_ORIGIN,
  forwardedHeaders,
  hasTrustedOrigin,
} from "@/lib/auth/django";
import { backendDown, relay } from "@/lib/auth/relay";
import { callWithSession, finishSession, sessionExpired } from "@/lib/auth/session-call";

/**
 * /api/backend/<path> → Django /api/v1/<path>, with `Authorization: Bearer <ss_access>`.
 * The browser never holds a token: endpoints whose body carries tokens have their own BFF
 * routes (/api/auth/*) and are refused here.
 */

/** Django endpoints that read or return tokens: only the /api/auth/* routes may call them. */
const TOKEN_ENDPOINTS = new Set([
  "auth/login/",
  "auth/refresh/",
  "auth/logout/",
  "auth/change-password/",
]);

/** Request headers passed on to Django. */
const FORWARDED_REQUEST_HEADERS = ["content-type", "accept"];

async function proxy(request: Request, context: RouteContext<"/api/backend/[...path]">) {
  const { path: segments } = await context.params;
  // Django URLs end with a slash; the client may omit it.
  const path = `${segments.map(encodeURIComponent).join("/")}/`;

  if (TOKEN_ENDPOINTS.has(path)) {
    return NextResponse.json(errorBody("not_found", "Ressource introuvable."), { status: 404 });
  }
  if (!hasTrustedOrigin(request)) {
    return NextResponse.json(FORBIDDEN_ORIGIN, { status: 403 });
  }

  const headers: Record<string, string> = { "Accept-Language": "fr", ...forwardedHeaders(request) };
  for (const name of FORWARDED_REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value) headers[name] = value;
  }
  const hasBody = !["GET", "HEAD"].includes(request.method);
  // Read once: the call may be replayed after a token refresh.
  const body = hasBody ? await request.arrayBuffer() : undefined;
  const url = apiUrl(path, new URL(request.url).search);

  let call;
  try {
    call = await callWithSession((access) =>
      fetch(url, {
        method: request.method,
        headers: { ...headers, Authorization: `Bearer ${access}` },
        body,
        cache: "no-store",
        redirect: "manual",
      }),
    );
  } catch {
    return backendDown();
  }
  // No session left, or Django still refuses the fresh token (account deactivated).
  if (!call.response || call.response.status === 401) return sessionExpired();
  return finishSession(call, await relay(call.response));
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
