"use client";

import "@/styles/globals.css";

import { ServerErrorPage } from "@/components/states/server-error";

/** Last resort, when the root layout itself fails: its own <html> and <body>. */
export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <html lang="fr">
      <body className="flex min-h-dvh items-center justify-center bg-background px-4 font-sans text-foreground">
        <ServerErrorPage onRetry={reset} digest={error.digest} />
      </body>
    </html>
  );
}
