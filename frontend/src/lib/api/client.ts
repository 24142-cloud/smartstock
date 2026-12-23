import createClient, { type Middleware } from "openapi-fetch";

import { SESSION_ENDED_PATH } from "@/lib/auth/constants";

import type { components, paths } from "./schema";

export type Schemas = components["schemas"];

/** The standard error body of the API (`{type, detail, errors}`). */
export type ApiErrorBody = {
  type: string;
  detail: string;
  errors: Record<string, unknown>;
};

/** A failed API call, carrying the standard error body. */
export class ApiError extends Error {
  readonly status: number;
  readonly type: string;
  readonly errors: Record<string, unknown>;

  constructor(status: number, body: Partial<ApiErrorBody> | undefined) {
    super(body?.detail ?? "Une erreur inattendue est survenue. Réessayez.");
    this.name = "ApiError";
    this.status = status;
    this.type = body?.type ?? "server_error";
    this.errors = body?.errors ?? {};
  }
}

/**
 * The schema's paths are Django's (`/api/v1/users/`); in the browser every call goes to
 * the BFF proxy (`/api/backend/users`), which adds the token. No trailing slash: Next.js
 * would redirect it; the proxy adds it back for Django.
 */
export function toBffUrl(url: string): string {
  const parsed = new URL(url);
  parsed.pathname = parsed.pathname.replace(/^\/api\/v1\//, "/api/backend/").replace(/\/$/, "");
  return parsed.toString();
}

async function bffFetch(request: Request): Promise<Response> {
  const hasBody = !["GET", "HEAD"].includes(request.method);
  return globalThis.fetch(toBffUrl(request.url), {
    method: request.method,
    headers: request.headers,
    body: hasBody ? await request.arrayBuffer() : undefined,
    signal: request.signal,
    credentials: "same-origin",
  });
}

/** The session is over (refresh refused): back to the login page, then here again. */
const sessionGuard: Middleware = {
  onResponse({ response }) {
    if (response.status === 401 && typeof window !== "undefined") {
      const next = `${window.location.pathname}${window.location.search}`;
      // Outside React (no router here); a full load also drops the session's state.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.assign(`${SESSION_ENDED_PATH}&next=${encodeURIComponent(next)}`);
    }
    return response;
  },
};

function origin(): string {
  return typeof window === "undefined" ? "http://localhost" : window.location.origin;
}

/** Typed client for client components (TanStack Query). */
export const api = createClient<paths>({
  baseUrl: origin(),
  fetch: bffFetch,
  // Several values of a filter are comma separated (`?category=1,4`), as DRF expects.
  querySerializer: { array: { style: "form", explode: false } },
});
api.use(sessionGuard);

/** Returns `data`, or throws an `ApiError` with the API's French message. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.error !== undefined || !result.response.ok) {
    throw new ApiError(result.response.status, result.error as Partial<ApiErrorBody>);
  }
  return result.data as T;
}

/** First message of a field in the standard error format (`errors.<field>`). */
export function fieldError(errors: Record<string, unknown>, field: string): string | undefined {
  const value = errors[field];
  if (Array.isArray(value)) return typeof value[0] === "string" ? value[0] : undefined;
  return typeof value === "string" ? value : undefined;
}

/** The message to show for a failed call: the API's French message, or a generic one. */
export function messageOf(error: unknown): string {
  return error instanceof ApiError
    ? error.message
    : "Une erreur inattendue est survenue. Réessayez.";
}
