import { LOGIN_PATH } from "./constants";

const BASE = "http://smartstock.invalid";

/**
 * The page to open after signing in: a path of this app (`/produits?x=1`), never another
 * site. The value is parsed the way the browser will parse it, so `//evil.example`,
 * `/\evil.example` or `/\t/evil.example` (tabs and newlines are dropped by URL parsing)
 * are all refused. Returns `null` for anything else, and for the login page itself.
 */
export function safeNext(next: string | null | undefined): string | null {
  if (!next || !next.startsWith("/") || /[\u0000-\u001f\u007f\\]/.test(next)) return null;
  let url: URL;
  try {
    url = new URL(next, BASE);
  } catch {
    return null;
  }
  if (url.origin !== BASE || url.pathname.startsWith("//")) return null;
  if (url.pathname === LOGIN_PATH) return null;
  return `${url.pathname}${url.search}${url.hash}`;
}
