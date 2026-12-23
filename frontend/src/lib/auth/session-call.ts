import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { ACCESS_COOKIE, REFRESH_COOKIE } from "./constants";
import { clearSession, refreshOnce, SESSION_EXPIRED, setSession, type TokenPair } from "./django";
import { isExpired } from "./jwt";

export type SessionCall = {
  /** Django's answer, or `null` when there is no session left (refresh failed). */
  response: Response | null;
  /** The new pair when the call had to rotate the tokens. */
  refreshed: TokenPair | null;
};

/**
 * Calls Django with the session's access token. An expired access token is rotated first;
 * a 401 rotates once and replays the call. Rotation is shared by concurrent requests.
 */
export async function callWithSession(
  send: (access: string) => Promise<Response>,
): Promise<SessionCall> {
  const store = await cookies();
  let access = store.get(ACCESS_COOKIE)?.value;
  const refresh = store.get(REFRESH_COOKIE)?.value;
  let refreshed: TokenPair | null = null;

  if (isExpired(access) && refresh) {
    refreshed = await refreshOnce(refresh);
    access = refreshed?.access;
  }
  if (!access) return { response: null, refreshed: null };

  let response = await send(access);
  if (response.status === 401 && refresh && !refreshed) {
    refreshed = await refreshOnce(refresh);
    if (!refreshed) return { response: null, refreshed: null };
    response = await send(refreshed.access);
  }
  return { response, refreshed };
}

/** Writes the rotated cookies on `result`, or ends the session when the call had none. */
export function finishSession(call: SessionCall, result: NextResponse): NextResponse {
  if (call.refreshed) setSession(result, call.refreshed);
  return result;
}

/** 401 in the standard format, with the cookies cleared (the page goes back to /connexion). */
export function sessionExpired(): NextResponse {
  const response = NextResponse.json(SESSION_EXPIRED, { status: 401 });
  clearSession(response);
  return response;
}
