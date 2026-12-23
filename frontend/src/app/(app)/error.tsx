"use client";

import { ServerErrorPage } from "@/components/states/server-error";

/** 500 inside the shell: the sidebar and the top bar stay usable. */
export default function SignedInError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return <ServerErrorPage onRetry={reset} digest={error.digest} />;
}
