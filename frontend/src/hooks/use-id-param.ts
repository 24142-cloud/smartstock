"use client";

import { useParams } from "next/navigation";

/** The `[id]` segment of the URL as a number (`/produits/12` → 12), or null (404 page). */
export function useIdParam(): number | null {
  const { id } = useParams<{ id: string }>();
  return /^\d+$/.test(id) ? Number(id) : null;
}
