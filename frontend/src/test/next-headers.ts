/**
 * Stand-in for `next/headers` in route handler tests:
 * `vi.mock("next/headers", () => import("@/test/next-headers"))`, then fill
 * `requestCookies` before calling the handler.
 */
export const requestCookies = new Map<string, string>();

export async function cookies() {
  return {
    get: (name: string) =>
      requestCookies.has(name) ? { name, value: requestCookies.get(name)! } : undefined,
  };
}

export async function headers() {
  return new Headers();
}

/** The `Set-Cookie` lines of a response, by cookie name. */
export function setCookies(response: Response): Map<string, string> {
  return new Map(response.headers.getSetCookie().map((line) => [line.split("=")[0]!, line]));
}
