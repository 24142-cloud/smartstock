// @vitest-environment node
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { resetRefreshes } from "@/lib/auth/django";
import { makeToken } from "@/test/jwt";
import { requestCookies, setCookies } from "@/test/next-headers";
import { server } from "@/test/server";

import { DELETE, GET, PATCH, POST } from "./[...path]/route";

vi.mock("next/headers", () => import("@/test/next-headers"));

const DJANGO = "http://localhost:8000/api/v1";
const APP = "http://localhost:3000";

function call(
  handler: typeof GET,
  path: string[],
  init: RequestInit & { origin?: string | null } = {},
) {
  const { origin = APP, ...rest } = init;
  const headers = new Headers(rest.headers);
  if (origin) headers.set("origin", origin);
  const request = new Request(`${APP}/api/backend/${path.join("/")}?page=2`, { ...rest, headers });
  return handler(request, { params: Promise.resolve({ path }) });
}

let access: string;
let refresh: string;

beforeEach(() => {
  vi.stubEnv("BACKEND_URL", "http://localhost:8000");
  vi.stubEnv("APP_URL", APP);
  access = makeToken();
  refresh = makeToken({ tokenType: "refresh", expiresIn: 7 * 86_400 });
  requestCookies.clear();
  requestCookies.set("ss_access", access);
  requestCookies.set("ss_refresh", refresh);
  resetRefreshes();
});

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("/api/backend proxy", () => {
  it("adds the Bearer token and relays status, body and download headers", async () => {
    let seen: Request | undefined;
    server.use(
      http.get(`${DJANGO}/reports/stock-state/`, ({ request }) => {
        seen = request;
        return new HttpResponse("pdf-bytes", {
          status: 200,
          headers: {
            "Content-Type": "application/pdf",
            "Content-Disposition": 'attachment; filename="etat-du-stock.pdf"',
          },
        });
      }),
    );

    const response = await call(GET, ["reports", "stock-state"]);

    expect(seen?.headers.get("authorization")).toBe(`Bearer ${access}`);
    expect(new URL(seen!.url).search).toBe("?page=2");
    expect(response.status).toBe(200);
    expect(response.headers.get("content-type")).toBe("application/pdf");
    expect(response.headers.get("content-disposition")).toContain("etat-du-stock.pdf");
    expect(await response.text()).toBe("pdf-bytes");
  });

  it("never sends a token to the browser", async () => {
    server.use(http.get(`${DJANGO}/users/`, () => HttpResponse.json({ count: 0, results: [] })));

    const response = await call(GET, ["users"]);
    const body = await response.text();

    expect(body).not.toContain(access);
    expect(body).not.toContain(refresh);
    expect(response.headers.get("authorization")).toBeNull();
    expect(response.headers.getSetCookie()).toEqual([]);
  });

  it("refuses the Django endpoints whose body carries tokens", async () => {
    for (const path of [
      ["auth", "login"],
      ["auth", "refresh"],
      ["auth", "logout"],
      ["auth", "change-password"],
    ]) {
      const response = await call(POST, path, { method: "POST", body: "{}" });
      expect(response.status).toBe(404);
    }
  });

  it("refreshes once on 401, replays the request and sets the new httpOnly cookies", async () => {
    const fresh = { access: makeToken(), refresh: makeToken({ tokenType: "refresh" }) };
    const seen: string[] = [];
    let refreshCalls = 0;
    server.use(
      http.patch(`${DJANGO}/auth/me/`, async ({ request }) => {
        seen.push(request.headers.get("authorization") ?? "");
        if (request.headers.get("authorization") === `Bearer ${access}`) {
          return HttpResponse.json({ type: "not_authenticated" }, { status: 401 });
        }
        return HttpResponse.json({
          first_name: ((await request.json()) as { first_name: string }).first_name,
        });
      }),
      http.post(`${DJANGO}/auth/refresh/`, async ({ request }) => {
        refreshCalls += 1;
        expect(await request.json()).toEqual({ refresh });
        return HttpResponse.json(fresh);
      }),
    );

    const response = await call(PATCH, ["auth", "me"], {
      method: "PATCH",
      body: JSON.stringify({ first_name: "Aïcha" }),
      headers: { "Content-Type": "application/json" },
    });

    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ first_name: "Aïcha" });
    expect(seen).toEqual([`Bearer ${access}`, `Bearer ${fresh.access}`]);
    expect(refreshCalls).toBe(1);
    const cookies = setCookies(response);
    expect(cookies.get("ss_access")).toContain(fresh.access);
    expect(cookies.get("ss_access")).toMatch(/HttpOnly/i);
    expect(cookies.get("ss_access")).toMatch(/SameSite=lax/i);
    expect(cookies.get("ss_refresh")).toContain(fresh.refresh);
  });

  it("shares one refresh between concurrent requests", async () => {
    let refreshCalls = 0;
    server.use(
      http.get(`${DJANGO}/users/`, ({ request }) =>
        request.headers.get("authorization") === `Bearer ${access}`
          ? HttpResponse.json({}, { status: 401 })
          : HttpResponse.json({ count: 0, results: [] }),
      ),
      http.post(`${DJANGO}/auth/refresh/`, async () => {
        refreshCalls += 1;
        await new Promise((resolve) => setTimeout(resolve, 20));
        return HttpResponse.json({
          access: makeToken(),
          refresh: makeToken({ tokenType: "refresh" }),
        });
      }),
    );

    const responses = await Promise.all([
      call(GET, ["users"]),
      call(GET, ["users"]),
      call(GET, ["users"]),
    ]);

    expect(responses.map((response) => response.status)).toEqual([200, 200, 200]);
    expect(refreshCalls).toBe(1);
  });

  it("rotates an expired access token before calling Django", async () => {
    requestCookies.set("ss_access", makeToken({ expiresIn: -60 }));
    const fresh = makeToken();
    server.use(
      http.post(`${DJANGO}/auth/refresh/`, () =>
        HttpResponse.json({ access: fresh, refresh: makeToken({ tokenType: "refresh" }) }),
      ),
      http.get(`${DJANGO}/users/`, ({ request }) =>
        request.headers.get("authorization") === `Bearer ${fresh}`
          ? HttpResponse.json({ count: 0, results: [] })
          : HttpResponse.json({}, { status: 401 }),
      ),
    );

    const response = await call(GET, ["users"]);

    expect(response.status).toBe(200);
    expect(setCookies(response).get("ss_access")).toContain(fresh);
  });

  it("answers 401 and clears the cookies when the refresh fails", async () => {
    server.use(
      http.get(`${DJANGO}/users/`, () => HttpResponse.json({}, { status: 401 })),
      http.post(`${DJANGO}/auth/refresh/`, () => HttpResponse.json({}, { status: 401 })),
    );

    const response = await call(GET, ["users"]);

    expect(response.status).toBe(401);
    expect((await response.json()).type).toBe("not_authenticated");
    const cookies = setCookies(response);
    expect(cookies.get("ss_access")).toMatch(/Max-Age=0/);
    expect(cookies.get("ss_refresh")).toMatch(/Max-Age=0/);
  });

  it("refuses a write from another origin, or without Origin, before calling Django", async () => {
    let called = false;
    server.use(
      http.delete(`${DJANGO}/users/4/`, () => {
        called = true;
        return new HttpResponse(null, { status: 204 });
      }),
    );

    const foreign = await call(DELETE, ["users", "4"], {
      method: "DELETE",
      origin: "https://evil.example",
    });
    const missing = await call(DELETE, ["users", "4"], { method: "DELETE", origin: null });

    expect(foreign.status).toBe(403);
    expect(missing.status).toBe(403);
    expect((await foreign.json()).type).toBe("permission_denied");
    expect(called).toBe(false);

    const same = await call(DELETE, ["users", "4"], { method: "DELETE" });
    expect(same.status).toBe(204);
    expect(called).toBe(true);
  });

  it("answers 503 in the standard format when Django is down", async () => {
    server.use(http.get(`${DJANGO}/users/`, () => HttpResponse.error()));

    const response = await call(GET, ["users"]);

    expect(response.status).toBe(503);
    expect((await response.json()).type).toBe("service_unavailable");
  });
});
