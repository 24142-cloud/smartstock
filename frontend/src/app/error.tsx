"use client";

import { SmartStockWordmark } from "@/components/brand/logo";
import { ServerErrorPage } from "@/components/states/server-error";

/** 500 outside the shell (login page, root). */
export default function RootError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-8 px-4 py-16">
      <SmartStockWordmark />
      <ServerErrorPage onRetry={reset} digest={error.digest} />
    </main>
  );
}
