// @vitest-environment node
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeToken } from "@/test/jwt";
import { setCookies } from "@/test/next-headers";
import { server } from "@/test/server";

import { POST } from "./route";

const DJANGO = "http://localhost:8000/api/v1";
const USER = { id: 1, email: "admin@smartstock.mr", role: "ADMIN", full_name: "Mariem Sidi" };

function login(body: object, origin: string | null = "http://localhost:3000") {
  const headers = new Headers({
    "Content-Type": "application/json",
    "X-Forwarded-For": "41.188.10.2",
  });
  if (origin) headers.set("origin", origin);
  return POST(
    new Request("http://localhost:3000/api/auth/login", {
      method: "POST",
      headers,
      body: JSON.stringify(body),
    }),
  );
}

beforeEach(() => {
  vi.stubEnv("BACKEND_URL", "http://localhost:8000");
  vi.stubEnv("APP_URL", "http://localhost:3000");
});
afterEach(() => vi.unstubAllEnvs());

describe("POST /api/auth/login", () => {
  it("keeps the tokens in httpOnly cookies and returns only the user", async () => {
    const tokens = {
      access: makeToken(),
      refresh: makeToken({ tokenType: "refresh", expiresIn: 604_800 }),
    };
    let forwarded: string | null = null;
    server.use(
      http.post(`${DJANGO}/auth/login/`, ({ request }) => {
        forwarded = request.headers.get("x-forwarded-for");
        return HttpResponse.json({ ...tokens, user: USER });
      }),
    );

    const response = await login({ email: "admin@smartstock.mr", password: "secret" });
    const text = await response.text();

    expect(response.status).toBe(200);
    expect(JSON.parse(text)).toEqual({ user: USER });
    expect(text).not.toContain(tokens.access);
    expect(text).not.toContain(tokens.refresh);
    expect(forwarded).toBe("41.188.10.2");
    const cookies = setCookies(response);
    for (const [name, token] of [
      ["ss_access", tokens.access],
      ["ss_refresh", tokens.refresh],
    ] as const) {
      const line = cookies.get(name)!;
      expect(line).toContain(token);
      expect(line).toMatch(/HttpOnly/i);
      expect(line).toMatch(/Secure/i);
      expect(line).toMatch(/SameSite=lax/i);
      expect(line).toMatch(/Path=\//);
    }
    // Each cookie lives as long as its token.
    expect(cookies.get("ss_refresh")).toMatch(/Max-Age=60479\d/);
  });

  it("drops Secure only when AUTH_COOKIE_SECURE=false (plain http://localhost)", async () => {
    vi.stubEnv("AUTH_COOKIE_SECURE", "false");
    server.use(
      http.post(`${DJANGO}/auth/login/`, () =>
        HttpResponse.json({ access: makeToken(), refresh: makeToken(), user: USER }),
      ),
    );

    const response = await login({ email: "a@b.mr", password: "x" });

    expect(setCookies(response).get("ss_access")).not.toMatch(/Secure/i);
  });

  it("relays Django's 401 and 429 without setting cookies", async () => {
    server.use(
      http.post(`${DJANGO}/auth/login/`, () =>
        HttpResponse.json(
          { type: "authentication_failed", detail: "Email ou mot de passe incorrect.", errors: {} },
          { status: 401 },
        ),
      ),
    );
    const wrong = await login({ email: "a@b.mr", password: "faux" });
    expect(wrong.status).toBe(401);
    expect((await wrong.json()).detail).toBe("Email ou mot de passe incorrect.");
    expect(wrong.headers.getSetCookie()).toEqual([]);

    server.use(
      http.post(`${DJANGO}/auth/login/`, () =>
        HttpResponse.json(
          { type: "throttled", detail: "Trop de requêtes.", errors: {} },
          { status: 429, headers: { "Retry-After": "42" } },
        ),
      ),
    );
    const throttled = await login({ email: "a@b.mr", password: "faux" });
    expect(throttled.status).toBe(429);
    expect(throttled.headers.get("retry-after")).toBe("42");
  });

  it("refuses a login posted from another site", async () => {
    const response = await login({ email: "a@b.mr", password: "x" }, "https://evil.example");

    expect(response.status).toBe(403);
  });
});
