import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { Skeleton } from "@/components/ui/skeleton";

import { DesignShell } from "./_components/design-shell";

export const metadata: Metadata = { title: "Système de design" };

/**
 * Development-only design system pages (frontend/CLAUDE.md « Visual quality process »).
 * Production builds answer 404 for /design and everything under it.
 */
export default function DesignLayout({ children }: LayoutProps<"/design">) {
  if (process.env.NODE_ENV === "production") notFound();
  return (
    <DesignShell>
      {/* Streams the sample pages instead of prerendering them. */}
      <Suspense fallback={<Skeleton className="h-96 w-full" />}>{children}</Suspense>
    </DesignShell>
  );
}
