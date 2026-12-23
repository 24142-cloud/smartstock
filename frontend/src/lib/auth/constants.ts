/** Session cookie names (endpoints.md § 14). Both are httpOnly: client JavaScript never sees them. */
export const ACCESS_COOKIE = "ss_access";
export const REFRESH_COOKIE = "ss_refresh";
/**
 * One-shot notice set by `proxy.ts` (« page réservée aux administrateurs »), read and
 * deleted by the shell to show a toast. Not a secret, so readable by the page.
 */
export const NOTICE_COOKIE = "ss_notice";

export const LOGIN_PATH = "/connexion";
/**
 * The login page told that Django refused the session (expired, revoked, account
 * deactivated): `proxy.ts` clears the cookies there instead of sending the user back.
 */
export const SESSION_ENDED_PARAM = "session";
export const SESSION_ENDED_VALUE = "expiree";
export const SESSION_ENDED_PATH = `${LOGIN_PATH}?${SESSION_ENDED_PARAM}=${SESSION_ENDED_VALUE}`;
