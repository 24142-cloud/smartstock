import { ApiError, type ApiErrorBody } from "@/lib/api/client";

/**
 * POST to a BFF route of this app (`/api/auth/*`) from the browser. Throws an `ApiError`
 * with the API's French message when the answer is not 2xx.
 */
export async function postBff(path: `/api/auth/${string}`, body?: unknown): Promise<Response> {
  const response = await fetch(new URL(path, window.location.origin), {
    method: "POST",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const error = (await response.json().catch(() => undefined)) as ApiErrorBody | undefined;
    throw new ApiError(response.status, error);
  }
  return response;
}
