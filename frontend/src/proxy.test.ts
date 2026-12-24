// @vitest-environment node
import { http, HttpResponse } from "msw";
import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { resetRefreshes } from "@/lib/auth/django";
import { makeToken } from "@/test/jwt";
import { setCookies } from "@/test/next-headers";
import { server } from "@/test/server";

import { safeNext } from "@/lib/auth/safe-next";

import { proxy } from "./proxy";

function request(path: string, cookies: Record<string, string> = {}) {
  const headers = new Headers();
  const cookie = Object.entries(cookies)
    .map(([name, value]) => `${name}=${value}`)
    .join("; ");
  if (cookie) headers.set("cookie", cookie);
  return new NextRequest(`http://localhost:3000${path}`, { headers });
}

function session(role: "ADMIN" | "MANAGER") {
  return { ss_access: makeToken({ role }), ss_refresh: makeToken({ role, tokenType: "refresh" }) };
}

beforeEach(() => {
  vi.stubEnv("BACKEND_URL", "http://localhost:8000");
  resetRefreshes();
});
afterEach(() => vi.unstubAllEnvs());

describe("proxy.ts", () => {
  it("sends a visitor without session to /connexion?next=…", async () => {
    const response = await proxy(request("/utilisateurs?role=ADMIN"));

    expect(response.status).toBe(307);
    const location = new URL(response.headers.get("location")!);
    expect(location.pathname).toBe("/connexion");
    expect(location.searchParams.get("next")).toBe("/utilisateurs?role=ADMIN");
  });

  it("lets an administrator open an administrator page", async () => {
    const response = await proxy(request("/utilisateurs", session("ADMIN")));

    expect(response.headers.get("location")).toBeNull();
    expect(response.headers.get("x-middleware-next")).toBe("1");
  });

  it("sends a gestionnaire from an administrator page to their landing page, with a notice", async () => {
    const response = await proxy(request("/utilisateurs/3/modifier", session("MANAGER")));
    const form = await proxy(request("/produits/nouveau", session("MANAGER")));
    const list = await proxy(request("/produits", session("MANAGER")));

    expect(new URL(response.headers.get("location")!).pathname).toBe("/tableau-de-bord");
    expect(new URL(form.headers.get("location")!).pathname).toBe("/tableau-de-bord");
    expect(list.headers.get("x-middleware-next")).toBe("1");
    expect(setCookies(response).get("ss_notice")).toContain("admin-only");
  });

  it("sends / and /connexion to the landing page of a signed-in user", async () => {
    const admin = await proxy(request("/", session("ADMIN")));
    const manager = await proxy(request("/connexion", session("MANAGER")));
    const next = await proxy(request("/connexion?next=%2Fcompte", session("ADMIN")));

    expect(new URL(admin.headers.get("location")!).pathname).toBe("/tableau-de-bord");
    expect(new URL(manager.headers.get("location")!).pathname).toBe("/tableau-de-bord");
    expect(new URL(next.headers.get("location")!).pathname).toBe("/compte");
  });

  it("rotates an expired access token and hands it to this render", async () => {
    const fresh = makeToken({ role: "ADMIN" });
    server.use(
      http.post("http://localhost:8000/api/v1/auth/refresh/", () =>
        HttpResponse.json({ access: fresh, refresh: makeToken({ tokenType: "refresh" }) }),
      ),
    );

    const response = await proxy(
      request("/compte", {
        ss_access: makeToken({ expiresIn: -10 }),
        ss_refresh: makeToken({ tokenType: "refresh" }),
      }),
    );

    expect(response.headers.get("x-middleware-next")).toBe("1");
    expect(setCookies(response).get("ss_access")).toContain(fresh);
    expect(response.headers.get("x-middleware-request-cookie")).toContain(fresh);
  });

  it("clears the cookies and asks to sign in when the refresh is refused", async () => {
    server.use(
      http.post("http://localhost:8000/api/v1/auth/refresh/", () =>
        HttpResponse.json({}, { status: 401 }),
      ),
    );

    const response = await proxy(
      request("/compte", { ss_access: makeToken({ expiresIn: -10 }), ss_refresh: "revoked" }),
    );

    expect(new URL(response.headers.get("location")!).pathname).toBe("/connexion");
    expect(setCookies(response).get("ss_refresh")).toMatch(/Max-Age=0/);
  });

  it("clears the cookies on /connexion?session=expiree instead of redirecting", async () => {
    const response = await proxy(request("/connexion?session=expiree", session("ADMIN")));

    expect(response.headers.get("location")).toBeNull();
    expect(setCookies(response).get("ss_access")).toMatch(/Max-Age=0/);
  });
});

describe("safeNext", () => {
  it.each([
    ["/produits?x=1", "/produits?x=1"],
    ["/compte#mot-de-passe", "/compte#mot-de-passe"],
    ["//evil.example", null],
    ["/\t/evil.example", null],
    ["/\n/evil.example", null],
    ["/.//evil.example", null],
    ["/connexion?next=%2F", null],
    ["/\\evil.example", null],
    ["https://evil.example", null],
    ["/connexion", null],
    [null, null],
  ])("%s → %s", (next, expected) => {
    expect(safeNext(next)).toBe(expected);
  });
});
