// Server components only (reads the httpOnly cookies).
import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";

import { ACCESS_COOKIE, SESSION_ENDED_PATH } from "@/lib/auth/constants";
import { apiUrl } from "@/lib/auth/django";

import type { Schemas } from "./client";

export type UserMe = Schemas["UserMe"];

/**
 * Server components call Django directly with the access cookie (`proxy.ts` has already
 * rotated it when it was expired). A 401 means the session is gone: back to /connexion.
 * Returns `null` on 404, so the page can call `notFound()`.
 */
async function serverGet<T>(path: string): Promise<T | null> {
  const access = (await cookies()).get(ACCESS_COOKIE)?.value;
  if (!access) redirect(SESSION_ENDED_PATH);
  const forwarded = (await headers()).get("x-forwarded-for")?.split(",")[0]?.trim();
  const response = await fetch(apiUrl(path), {
    headers: {
      Authorization: `Bearer ${access}`,
      Accept: "application/json",
      "Accept-Language": "fr",
      ...(forwarded ? { "X-Forwarded-For": forwarded } : {}),
    },
    cache: "no-store",
  });
  if (response.status === 401) redirect(SESSION_ENDED_PATH);
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`API ${path} : ${response.status}`);
  return (await response.json()) as T;
}

/** The signed-in user, fetched once per request. */
export const getCurrentUser = cache(async (): Promise<UserMe> => {
  const user = await serverGet<UserMe>("auth/me/");
  if (!user) redirect(SESSION_ENDED_PATH);
  return user;
});
