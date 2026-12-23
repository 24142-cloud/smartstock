import type { Role } from "@/components/layout/nav";

/** The claims SmartStock reads from a SimpleJWT token (UX only: Django verifies them). */
export type TokenClaims = { exp: number; user_id: string; role?: Role; token_type?: string };

/**
 * Reads a JWT payload **without** checking its signature. Used only to route pages and to
 * size cookie lifetimes; every API call is still verified by Django.
 */
export function readClaims(token: string | undefined): TokenClaims | null {
  if (!token) return null;
  const payload = token.split(".")[1];
  if (!payload) return null;
  try {
    const json = atob(payload.replace(/-/g, "+").replace(/_/g, "/"));
    const claims = JSON.parse(json) as Partial<TokenClaims>;
    return typeof claims.exp === "number" ? (claims as TokenClaims) : null;
  } catch {
    return null;
  }
}

/** True when the token is missing, unreadable or expires within `marginSeconds`. */
export function isExpired(
  token: string | undefined,
  marginSeconds = 10,
  now = Date.now(),
): boolean {
  const claims = readClaims(token);
  return !claims || claims.exp * 1000 <= now + marginSeconds * 1000;
}

/** Seconds until expiry (at least 0), for a cookie's Max-Age. */
export function secondsLeft(token: string, now = Date.now()): number {
  const claims = readClaims(token);
  return claims ? Math.max(0, Math.floor(claims.exp - now / 1000)) : 0;
}
