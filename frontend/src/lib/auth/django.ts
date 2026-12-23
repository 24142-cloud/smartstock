/**
 * Server-side helpers of the BFF: calling Django, refreshing tokens once for concurrent
 * requests, and writing the session cookies. Never imported by client components.
 */
import type { NextResponse } from "next/server";

import { ACCESS_COOKIE, REFRESH_COOKIE } from "./constants";
import { secondsLeft } from "./jwt";

export type TokenPair = { access: string; refresh: string };

/** Django's base URL as seen from the Next.js server (`http://backend:8000` in Docker). */
export function backendUrl(): string {
  return (process.env.BACKEND_URL ?? "http://localhost:8000").replace(/\/$/, "");
}

/** `/api/v1/<path>` on Django. `path` has no leading slash (`auth/login/`). */
export function apiUrl(path: string, search = ""): string {
  return `${backendUrl()}/api/v1/${path}${search}`;
}

/**
 * The headers that carry the browser's address to Django, so the login limit
 * (5 / minute / IP) and the audit log see the real client (Django `API_NUM_PROXIES=1`).
 */
export function forwardedHeaders(request: Request): Record<string, string> {
  // The last entry is the one added by the closest proxy (a reverse proxy appends the
  // address it saw); the entries before it are whatever the client sent.
  const forwarded = request.headers.get("x-forwarded-for")?.split(",").at(-1)?.trim();
  const realIp = request.headers.get("x-real-ip")?.trim();
  const client = forwarded || realIp;
  return client ? { "X-Forwarded-For": client } : {};
}

// Shared by every route handler and by proxy.ts in this Node process (globalThis, because
// proxy.ts is bundled apart from the routes). Keyed by the refresh token being rotated:
// concurrent requests carrying the same old cookie all get the same new pair, instead of
// replaying a token Django has already blacklisted.
type Rotation = { result: Promise<TokenPair | null>; startedAt: number };
const ROTATIONS_KEY = Symbol.for("smartstock.bff.rotations");
type Store = typeof globalThis & { [ROTATIONS_KEY]?: Map<string, Rotation> };

function rotations(): Map<string, Rotation> {
  const store = globalThis as Store;
  store[ROTATIONS_KEY] ??= new Map();
  return store[ROTATIONS_KEY];
}

/** How long a rotation result is reused for requests still sending the old cookie. */
const REUSE_MS = 30_000;

/** Rotates `refresh` once; concurrent and late callers with the same token share the result. */
export function refreshOnce(refresh: string, now = Date.now()): Promise<TokenPair | null> {
  const cache = rotations();
  for (const [key, rotation] of cache) {
    if (rotation.startedAt < now - REUSE_MS) cache.delete(key);
  }
  let rotation = cache.get(refresh);
  if (!rotation) {
    rotation = { result: rotate(refresh), startedAt: now };
    cache.set(refresh, rotation);
  }
  return rotation.result;
}

async function rotate(refresh: string): Promise<TokenPair | null> {
  try {
    const response = await fetch(apiUrl("auth/refresh/"), {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ refresh }),
      cache: "no-store",
    });
    if (!response.ok) return null;
    return (await response.json()) as TokenPair;
  } catch {
    return null;
  }
}

/** Test helper: forget every shared refresh. */
export function resetRefreshes(): void {
  rotations().clear();
}

function cookieOptions(maxAge: number) {
  return {
    httpOnly: true,
    // Secure behind HTTPS; `AUTH_COOKIE_SECURE=false` only for plain http://localhost.
    secure: process.env.AUTH_COOKIE_SECURE !== "false",
    sameSite: "lax" as const,
    path: "/",
    maxAge,
  };
}

/** Writes both session cookies, each living as long as its token. */
export function setSession(response: NextResponse, tokens: TokenPair): void {
  response.cookies.set(ACCESS_COOKIE, tokens.access, cookieOptions(secondsLeft(tokens.access)));
  response.cookies.set(REFRESH_COOKIE, tokens.refresh, cookieOptions(secondsLeft(tokens.refresh)));
}

export function clearSession(response: NextResponse): void {
  response.cookies.set(ACCESS_COOKIE, "", cookieOptions(0));
  response.cookies.set(REFRESH_COOKIE, "", cookieOptions(0));
}

/** The app's own origin (`APP_URL`), or the request's host when it is not configured. */
export function appOrigin(request: Request): string {
  if (process.env.APP_URL) return new URL(process.env.APP_URL).origin;
  const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  const proto =
    request.headers.get("x-forwarded-proto") ?? new URL(request.url).protocol.replace(":", "");
  return host ? `${proto}://${host}` : new URL(request.url).origin;
}

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

/**
 * CSRF guard of the cookie session: a write must come from the app's own pages, so its
 * `Origin` header (sent by every browser on POST / PATCH / DELETE) must be the app origin.
 */
export function hasTrustedOrigin(request: Request): boolean {
  if (SAFE_METHODS.has(request.method)) return true;
  const origin = request.headers.get("origin");
  return origin !== null && origin === appOrigin(request);
}

/** The standard error body of the API, for errors produced by the BFF itself. */
export function errorBody(type: string, detail: string) {
  return { type, detail, errors: {} };
}

export const FORBIDDEN_ORIGIN = errorBody(
  "permission_denied",
  "Requête refusée : elle ne provient pas de l'application SmartStock.",
);
export const SESSION_EXPIRED = errorBody(
  "not_authenticated",
  "Votre session a expiré. Reconnectez-vous.",
);
export const BACKEND_DOWN = errorBody(
  "service_unavailable",
  "Le serveur SmartStock ne répond pas. Réessayez dans un instant.",
);
