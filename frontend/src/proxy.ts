import { NextResponse, type NextRequest } from "next/server";

import { isAdminOnly, landingPath } from "@/components/layout/nav";
import {
  ACCESS_COOKIE,
  LOGIN_PATH,
  NOTICE_COOKIE,
  REFRESH_COOKIE,
  SESSION_ENDED_PARAM,
  SESSION_ENDED_VALUE,
} from "@/lib/auth/constants";
import { clearSession, refreshOnce, setSession, type TokenPair } from "@/lib/auth/django";
import { isExpired, readClaims } from "@/lib/auth/jwt";

/**
 * Page routing by session (UX only — every API call is checked by Django):
 * - no session → /connexion?next=<page>;
 * - an expired access token is rotated here, so server components get a valid one;
 * - an administrator page asked by a gestionnaire → their landing page, with a toast;
 * - / and /connexion with a session → the user's landing page (or `next`);
 * - /connexion?session=expiree → the cookies are cleared (Django refused them).
 */
export async function proxy(request: NextRequest) {
  const { pathname, search, searchParams } = request.nextUrl;
  if (pathname === LOGIN_PATH && searchParams.get(SESSION_ENDED_PARAM) === SESSION_ENDED_VALUE) {
    // Django refused the session: forget it, and show the login form.
    return withSession(NextResponse.next(), "clear");
  }
  let access = request.cookies.get(ACCESS_COOKIE)?.value;
  const refresh = request.cookies.get(REFRESH_COOKIE)?.value;
  let refreshed: TokenPair | null = null;

  if (isExpired(access) && refresh) {
    refreshed = await refreshOnce(refresh);
    access = refreshed?.access;
  }
  const role = access ? readClaims(access)?.role : undefined;
  const isLogin = pathname === LOGIN_PATH;
  const stale = request.cookies.has(ACCESS_COOKIE) || request.cookies.has(REFRESH_COOKIE);

  if (!access || !role) {
    if (isLogin) return withSession(NextResponse.next(), stale ? "clear" : null);
    const login = new URL(LOGIN_PATH, request.url);
    if (pathname !== "/") login.searchParams.set("next", `${pathname}${search}`);
    return withSession(NextResponse.redirect(login), stale ? "clear" : null);
  }

  if (isLogin || pathname === "/") {
    const next = isLogin ? safeNext(searchParams.get("next")) : null;
    const target = next && !(isAdminOnly(next) && role !== "ADMIN") ? next : landingPath(role);
    return withSession(NextResponse.redirect(new URL(target, request.url)), refreshed);
  }

  if (isAdminOnly(pathname) && role !== "ADMIN") {
    const response = NextResponse.redirect(new URL(landingPath(role), request.url));
    response.cookies.set(NOTICE_COOKIE, "admin-only", { path: "/", maxAge: 60, sameSite: "lax" });
    return withSession(response, refreshed);
  }

  if (!refreshed) return NextResponse.next();
  // Hand the new access token to this render too (server components read the cookies).
  const headers = new Headers(request.headers);
  request.cookies.set(ACCESS_COOKIE, refreshed.access);
  request.cookies.set(REFRESH_COOKIE, refreshed.refresh);
  headers.set("cookie", request.cookies.toString());
  return withSession(NextResponse.next({ request: { headers } }), refreshed);
}

function withSession(response: NextResponse, session: TokenPair | "clear" | null): NextResponse {
  if (session === "clear") clearSession(response);
  else if (session) setSession(response, session);
  return response;
}

/** Only a path of this app (`/produits?x=1`), never another site (`//evil.com`, `https:`). */
export function safeNext(next: string | null): string | null {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) {
    return null;
  }
  return next === LOGIN_PATH || next.startsWith(`${LOGIN_PATH}?`) ? null : next;
}

export const config = {
  // Every page except the BFF routes, Next.js assets, files with an extension (icon.svg…)
  // and the development-only /design pages.
  matcher: ["/((?!api/|_next/|design(?:/|$)|.*\\.[a-z0-9]+$).*)"],
};
