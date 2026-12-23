/** An unsigned JWT with the claims the frontend reads (tests only: never verified here). */
export function makeToken(
  claims: { role?: "ADMIN" | "MANAGER"; expiresIn?: number; tokenType?: "access" | "refresh" } = {},
): string {
  const { role = "ADMIN", expiresIn = 900, tokenType = "access" } = claims;
  const encode = (value: object) =>
    btoa(JSON.stringify(value)).replace(/=+$/, "").replace(/\+/g, "-").replace(/\//g, "_");
  const payload = {
    token_type: tokenType,
    exp: Math.floor(Date.now() / 1000) + expiresIn,
    user_id: "1",
    role,
    jti: Math.random().toString(36).slice(2),
  };
  return `${encode({ alg: "HS256", typ: "JWT" })}.${encode(payload)}.signature`;
}
